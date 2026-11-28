"""Codebase questions: the index flow per repository branch, projects, plain answers and who may do what."""

import subprocess
import uuid

import pytest

from app.database import SessionLocal
from app.models import CodeIndex, Repository, RepositoryProject
from app.services import code_ask, code_index, repos
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def product_repo(tmp_path):
    root = tmp_path / "product"
    (root / "dialer").mkdir(parents=True)
    (root / "billing").mkdir()
    (root / "dialer" / "retry.go").write_text(
        "package dialer\n\n// RetryUnansweredCalls calls a lead again when nobody picked up.\n"
        "const maxRetryAttempts = 3\n\nfunc RetryUnansweredCalls() {}\n")
    (root / "dialer" / "README.md").write_text("# Dialer\nPlaces outbound calls and retries unanswered ones.\n")
    (root / "billing" / "invoice.go").write_text("package billing\n\n// retry a failed payment once\nfunc CreateInvoice() {}\n")
    _git(tmp_path, "init", "-q", "-b", "main", str(root))
    _git(root, "-c", "user.email=t@example.com", "-c", "user.name=T", "add", ".")
    _git(root, "-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-q", "-m", "first")
    db = SessionLocal()
    repo = Repository(name=f"ask-{uuid.uuid4().hex[:6]}", mode="local", local_path=str(root), default_branch="main", product_branch="main",
                      indexed_branches=[])
    db.add(repo)
    db.commit()
    try:
        yield db, repo
    finally:
        db.query(CodeIndex).filter(CodeIndex.repository_id == repo.id).delete()
        db.query(RepositoryProject).filter(RepositoryProject.repository_id == repo.id).delete()
        db.delete(repo)
        db.commit()
        db.close()


def _index(db, repo, branch="main"):
    with repos.use_repository(repo):
        return code_index.run_index(db, lambda *a, **k: None, {"repository_id": repo.id, "branch": branch})


def test_index_flow_project_scope_and_plain_answer(product_repo, monkeypatch):
    db, repo = product_repo
    row = code_index.ensure_product_branch(db, repo)
    db.commit()
    assert row.keep_fresh and row.status == "queued"
    with pytest.raises(code_ask.NotReady):
        code_ask.ask(db, question="How do retries work?", repository_id=repo.id)

    result = _index(db, repo)
    db.refresh(row)
    assert result["ok"] and row.status == "ready" and row.file_count == 3 and len(row.sha) == 40 and row.indexed_at

    project = RepositoryProject(repository_id=repo.id, name="Dialer", path="dialer/")
    db.add(project)
    db.commit()

    from app.clients import llm

    seen = []

    def fake_chat(surface, system, payload, **kwargs):
        seen.append((system, payload))
        if "help search the source code" in system:
            return {"terms": ["retry", "attempts", "unanswered"], "parts": ["dialer", "nonexistent"]}
        return {"answer": "When nobody picks up, the lead is called again, up to 3 times.",
                "steps": ["A call goes unanswered", "The lead is called again later"], "where": [],
                "limits": "The code does not show how long it waits between calls.",
                "sources": [{"path": "dialer/retry.go", "note": "Sets the number of tries"}, {"path": "made/up.go", "note": "invented"}],
                "follow_ups": ["Can the number of tries be changed?"]}

    monkeypatch.setattr(llm, "chat_json", fake_chat)
    monkeypatch.setattr(llm.LLMClient, "configured", property(lambda self: True))
    asked = code_ask.ask(db, question="If a lead doesn't pick up, how many times do we call again?", repository_id=repo.id, project_id=project.id)
    answer_payload = seen[-1][1]
    # The project limits the code read; only retrieved files can be cited.
    assert answer_payload["code"] and all(c["path"].startswith("dialer/") for c in answer_payload["code"])
    assert "Never name files" in seen[-1][0]
    assert asked.llm_used and "3 times" in asked.answer and asked.project_id == project.id and asked.branch == "main"
    assert [s["path"] for s in asked.citations] == ["dialer/retry.go"]
    assert asked.details["steps"] and asked.details["limits"] and asked.details["follow_ups"]

    follow = code_ask.ask(db, question="Can that be changed?", repository_id=repo.id, parent_id=asked.id)
    assert follow.parent_id == asked.id
    assert seen[-1][1]["earlier"][0]["question"].startswith("If a lead")

    with pytest.raises(code_ask.NotReady):
        code_ask.ask(db, question="Anything?", repository_id=repo.id, branch="feature/x")
    with pytest.raises(ValueError):
        code_index.remove(db, row)  # the product branch is always indexed


def test_without_a_model_the_answer_says_so_and_lists_sources(product_repo, monkeypatch):
    db, repo = product_repo
    code_index.ensure_product_branch(db, repo)
    db.commit()
    _index(db, repo)
    from app.clients import llm

    monkeypatch.setattr(llm.LLMClient, "configured", property(lambda self: False))
    asked = code_ask.ask(db, question="How does invoice creation work?", repository_id=repo.id)
    assert not asked.llm_used and "No AI model" in asked.answer
    assert any(s["path"] == "billing/invoice.go" for s in asked.citations)


def test_kept_branches_are_never_evicted(product_repo):
    db, repo = product_repo
    _git(repo.local_path, "branch", "feature/keep")
    kept = code_index.get_or_create(db, repo, "feature/keep")
    kept.keep_fresh = True
    db.commit()
    repos.mark_indexed(db, repo, "main", keep=1)
    repos.mark_indexed(db, repo, "feature/keep", keep=1)
    for name in ("a", "b", "c"):
        evicted = repos.mark_indexed(db, repo, f"tmp/{name}", keep=1)
    assert repo.indexed_branches == ["tmp/c", "feature/keep", "main"] and evicted == ["tmp/b"]


@pytest.fixture
def team(native, client):
    slug = f"code-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "marketing")}


def test_marketing_can_ask_but_not_index_or_set_up(team, client, ai_ready):
    owner, marketer = _headers(team["owner"]), _headers(team["marketing"])
    created = client.post("/api/repositories", headers=owner, json={"name": "Product", "mode": "managed",
                                                                     "remote_url": "https://example.com/acme/product.git", "provider": "github"})
    assert created.status_code == 201, created.text
    repo_id = created.json()["id"]
    home = client.get("/api/codebase/home", headers=marketer).json()
    assert [r["name"] for r in home["repositories"]] == ["Product"] and not home["can_index"] and not home["can_setup"]
    # Asking needs only view: the branch is not indexed yet, so the answer is "not ready" (409), not "forbidden".
    asked = client.post("/api/codebase/questions", headers=marketer, json={"question": "How do refunds work?", "repository_id": repo_id})
    assert asked.status_code == 409 and "not ready" in asked.json()["detail"]
    assert client.post("/api/codebase/indexes", headers=marketer, json={"repository_id": repo_id, "branch": "main"}).status_code == 403
    assert client.post(f"/api/repositories/{repo_id}/projects", headers=marketer, json={"name": "Web", "path": "web"}).status_code == 403

    setup = client.post(f"/api/repositories/{repo_id}/projects", headers=owner, json={"name": "Web app", "path": "/web/src/", "description": "The app"})
    assert setup.status_code == 201 and setup.json()["projects"][0]["path"] == "web/src/"
    assert client.post(f"/api/repositories/{repo_id}/projects", headers=owner, json={"name": "Bad", "path": "../etc"}).status_code == 422
    assert client.post(f"/api/repositories/{repo_id}/projects", headers=owner, json={"name": "Web app", "path": "web"}).status_code == 409
    kept = client.post(f"/api/repositories/{repo_id}/indexes", headers=owner, json={"branch": "develop"})
    assert kept.status_code == 202 and any(i["branch"] == "develop" and i["keep_fresh"] and i["status"] == "queued" for i in kept.json()["indexes"])
    assert client.post(f"/api/repositories/{repo_id}/indexes", headers=owner, json={"branch": "bad..name"}).status_code == 422
    assert client.get("/api/codebase/questions", headers=marketer).json() == {"questions": [], "next_offset": None}
