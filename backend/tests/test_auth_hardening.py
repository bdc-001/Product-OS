"""Role changes, workspace selection, operator-trusted repositories and run params (AUTH_MODE=native)."""

import uuid

import pytest

from app import context
from app.config import settings
from app.database import SessionLocal
from app.models import Repository
from app.workspaces import create_workspace, unique_slug
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _me(client, who, workspace=""):
    return client.get("/api/me", headers=_headers(who, workspace))


def test_a_role_change_by_an_owner_applies_on_the_next_request(native, client):
    owner = signed_in(role="owner")
    member = signed_in(owner.slug, "admin")
    assert _me(client, member).json()["role"] == "admin"
    row = next(m for m in client.get("/api/members", headers=_headers(owner)).json()["members"] if m["user_id"] == member.user_id)
    assert client.patch(f"/api/members/{row['id']}", headers=_headers(owner), json={"role": "member"}).status_code == 200
    assert _me(client, member).json()["role"] == "member"


def test_a_session_opens_only_the_workspace_it_entered(native, client):
    """Belonging to two workspaces does not let a request pick the other one (?workspace=, X-Workspace)."""
    first = signed_in(role="member")
    other = signed_in(role="admin", email=first.email)  # same person, second workspace, second session
    assert _me(client, first).json()["workspace"]["slug"] == first.slug
    assert _me(client, first, workspace=other.slug).status_code == 409
    assert client.get(f"/api/me?workspace={other.slug}", headers=_headers(first)).json()["workspace"]["slug"] == first.slug
    assert client.get("/api/me", headers={**_headers(first), "X-Workspace": other.slug}).json()["workspace"]["slug"] == first.slug


def test_unique_slugs_stay_within_the_folder_name_limit():
    """Two long names sharing their first 60 characters get distinct addresses (folders are by id)."""

    base = f"acme-{uuid.uuid4().hex[:8]}-global-logistics-and-supply-chain-management-solutions"
    with context.system():
        db = SessionLocal()
        try:
            first = create_workspace(db, base + "-north")
            second = create_workspace(db, base + "-south")
            assert len(first.slug) <= 60 and len(second.slug) <= 60
            assert second.slug.endswith("-2") and first.slug != second.slug
            assert len(unique_slug(db, first.slug)) <= 60
        finally:
            db.close()


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(settings._base, "auth_mode", "native")
    monkeypatch.setattr(settings._base, "trusted_repo_prefixes", "https://bitbucket.org/acme/")


def test_only_listed_repositories_are_operator_trusted(hosted):
    from app.services.repos import operator_trusted

    assert operator_trusted("https://bitbucket.org/acme/web-app.git")
    assert operator_trusted("git@bitbucket.org:acme/web-app.git")
    assert not operator_trusted("https://bitbucket.org/acme-evil/repo.git")
    assert not operator_trusted("https://bitbucket.org/other/repo.git")
    assert not operator_trusted("")


def test_local_mode_trusts_every_repository(monkeypatch):
    from app.services.repos import operator_trusted

    monkeypatch.setattr(settings._base, "auth_mode", "local")
    assert operator_trusted("https://bitbucket.org/other/repo.git")


def test_the_platform_git_token_is_not_lent_to_unlisted_repositories(hosted, monkeypatch):
    from app.services import repos

    monkeypatch.setenv("GIT_HTTPS_TOKEN", "tok-operator")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setattr(repos, "connection_for", lambda db, repo: None)
    monkeypatch.setattr(repos, "repo_dir", lambda repo: __import__("pathlib").Path("/tmp") / f"repo-test-{uuid.uuid4().hex[:6]}")
    other = Repository(id=1, name="x", provider="bitbucket", mode="managed", remote_url="https://bitbucket.org/other/private.git")
    with repos.git_auth(object(), other) as (env, _url):
        assert "GIT_HTTPS_TOKEN" not in env and "GIT_CONFIG_COUNT" not in env
    ours = Repository(id=2, name="y", provider="bitbucket", mode="managed", remote_url="https://bitbucket.org/acme/web-app.git")
    with repos.git_auth(object(), ours) as (env, _url):
        assert env.get("GIT_HTTPS_TOKEN") == "tok-operator"


def test_screenshots_never_run_an_unlisted_repositorys_code(hosted, monkeypatch):
    from app.services import release_shots

    monkeypatch.setattr(settings._base, "release_shots_enabled", True)
    ctx = context.WorkspaceContext(id=1, slug="t", name="t", values={
        "repository_id": 5, "repo_mode": "managed", "repo_remote_url": "https://bitbucket.org/other/app.git"})
    with context.use(ctx):
        assert release_shots.repo_code_allowed() is False
        assert release_shots.readiness(install=True) == {"ok": False, "reason": release_shots.UNTRUSTED_REPO}
        assert release_shots.ensure_frontend_dependencies(__import__("pathlib").Path("/nonexistent")) == release_shots.UNTRUSTED_REPO
    trusted = context.WorkspaceContext(id=1, slug="t", name="t", values={
        "repository_id": 5, "repo_mode": "managed", "repo_remote_url": "https://bitbucket.org/acme/web-app.git"})
    with context.use(trusted):
        assert release_shots.repo_code_allowed() is True


def test_members_cannot_override_pipeline_settings_when_running(native, client, monkeypatch):
    from app.api.routers import pipelines

    seen = []
    monkeypatch.setattr(pipelines, "start_pipeline", lambda db, pid, **kw: seen.append(kw["params"]) or (_ for _ in ()).throw(pipelines.PipelineNotReady("stop")))
    admin = signed_in(role="admin")
    member = signed_in(admin.slug, "member")
    denied = client.post("/api/pipelines/storage-cleanup/run", headers=_headers(member), json={"params": {"retention_days": 1}})
    assert denied.status_code == 403  # members cannot run workspace pipelines at all
    client.post("/api/pipelines/storage-cleanup/run", headers=_headers(admin), json={"params": {"retention_days": 1}})
    assert seen == [{"retention_days": 1}]
