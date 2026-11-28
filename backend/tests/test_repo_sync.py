"""A repository sync whose product branch cannot be checked out fails, and says why (not "completed" / "Fetched")."""

from contextlib import contextmanager
from types import SimpleNamespace

from app.pipelines.tasks import TASKS
from app.services import repos


def _repo():
    return SimpleNamespace(id=3, name="deployments", mode="managed", remote_url="https://bitbucket.org/acme/deployments",
                           default_branch="master", product_branch="main", last_fetch_status="never", last_fetch_error="")


def _offline(monkeypatch, checkout):
    """fetch() without git: the mirror update succeeds, the checkout returns `checkout`."""
    ok = SimpleNamespace(returncode=0, stdout="", stderr="")

    @contextmanager
    def no_auth(db, repo):
        yield {}, repo.remote_url

    @contextmanager
    def no_lock():
        yield

    recorded = []
    monkeypatch.setattr(repos, "ensure_mirror", lambda db, repo: "/tmp/mirror")
    monkeypatch.setattr(repos, "git_auth", no_auth)
    monkeypatch.setattr(repos, "run_git", lambda *a, **k: ok)
    monkeypatch.setattr(repos, "detect_default_branch", lambda repo: "master")
    monkeypatch.setattr("app.services.codebase.checkout_lock", no_lock)
    monkeypatch.setattr(repos, "sync_product_worktree", lambda repo: checkout)
    monkeypatch.setattr(repos, "_record_fetch", lambda db, repo, status, error: recorded.append((status, error)))
    return recorded


def test_a_missing_product_branch_fails_the_fetch_and_names_the_default_branch(monkeypatch):
    recorded = _offline(monkeypatch, {"ok": False, "error": "Branch main is not on the remote.", "missing_branch": "main"})
    result = repos.fetch(None, _repo())
    assert result["ok"] is False and result["status"] == "checkout_failed"
    assert "product branch main is not on the remote" in result["error"] and "default branch is master" in result["error"]
    # First the fetch is recorded as ok, then the checkout failure replaces it: the card shows the failure.
    assert [status for status, _ in recorded] == ["ok", "checkout_failed"]


def test_a_working_checkout_keeps_the_fetch_ok(monkeypatch):
    recorded = _offline(monkeypatch, {"ok": True, "branch": "master", "sha": "abc"})
    assert repos.fetch(None, _repo())["ok"] is True
    assert [status for status, _ in recorded] == ["ok"]


def test_the_sync_run_fails_with_the_reason(monkeypatch):
    repo = _repo()
    _offline(monkeypatch, {"ok": False, "error": "Branch main is not on the remote.", "missing_branch": "main"})
    monkeypatch.setattr(repos, "git_dir", lambda repo: "/tmp/mirror")
    monkeypatch.setattr(repos, "refresh_branch_cache", lambda db, repo: [{"name": "master"}])
    monkeypatch.setattr(repos, "prune_stale_worktrees", lambda repo: 0)
    steps = {}
    db = SimpleNamespace(get=lambda model, rid: repo)
    result = TASKS["repo-sync"](db, lambda name, payload: steps.update({name: payload}), {"repository_id": 3})
    assert result["ok"] is False and "default branch is master" in result["error"]
    assert steps["checkout"]["status"] == "failed" and "not on the remote" in steps["checkout"]["error"]
