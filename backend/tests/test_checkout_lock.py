"""Every run that switches or reads the shared product checkout holds `checkout_lock` while it does."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.services import codebase, release_worker, repos


@pytest.fixture
def lock_log(monkeypatch):
    events = []

    @contextmanager
    def fake_lock():
        events.append("lock")
        try:
            yield
        finally:
            events.append("unlock")

    monkeypatch.setattr(codebase, "checkout_lock", fake_lock)
    monkeypatch.setattr(release_worker, "checkout_lock", fake_lock)
    return events


def test_index_task_switches_the_checkout_only_under_the_lock(lock_log, monkeypatch):
    from app.pipelines.tasks import TASKS

    monkeypatch.setattr(codebase, "update_index", lambda db, pull, branch: lock_log.append("index") or {"indexed_branch": branch})
    TASKS["index"](None, lambda *a: None, {"branch": "release/x"})
    assert lock_log == ["lock", "index", "unlock"]


def test_repo_sync_switches_the_worktree_only_under_the_lock(lock_log, monkeypatch):
    repo = SimpleNamespace(mode="managed", remote_url="https://bitbucket.org/acme/app.git", default_branch="main", id=1)
    ok = SimpleNamespace(returncode=0, stdout="", stderr="")

    @contextmanager
    def no_auth(db, repo):
        yield {}, repo.remote_url

    monkeypatch.setattr(repos, "ensure_mirror", lambda db, repo: "/tmp/mirror")
    monkeypatch.setattr(repos, "git_auth", no_auth)
    monkeypatch.setattr(repos, "run_git", lambda *a, **k: ok)
    monkeypatch.setattr(repos, "_record_fetch", lambda *a: None)
    monkeypatch.setattr(repos, "sync_product_worktree", lambda repo: lock_log.append("checkout") or {"ok": True})
    lock_log.append("start")
    repos.fetch(None, repo)
    assert lock_log == ["start", "lock", "checkout", "unlock"]


def test_recapture_holds_the_lock_for_the_capture_only(lock_log, monkeypatch):
    job = SimpleNamespace(id=7, extraction={"checked": ["A"]})

    class Query:
        def filter(self, *a):
            return self

        def one_or_none(self):
            return job

    class FakeSession:
        def query(self, *a):
            return Query()

        def close(self):
            pass

    monkeypatch.setattr(release_worker, "SessionLocal", FakeSession)
    monkeypatch.setattr(release_worker, "_selected", lambda extraction, checked: [{"name": "A"}])
    monkeypatch.setattr(release_worker, "_capture", lambda job, selected: lock_log.append("capture") or [])
    monkeypatch.setattr(release_worker, "_touch", lambda *a, **k: None)
    monkeypatch.setattr(release_worker, "run_job", lambda job_id, from_stage=None: lock_log.append("run_job"))
    release_worker.recapture_shots(7, ["A"])
    assert lock_log == ["lock", "capture", "unlock", "run_job"]   # run_job takes the lock itself


def test_codebase_update_route_queues_an_index_run(monkeypatch):
    from app.api.routers import codebase as route

    queued = []
    monkeypatch.setattr(route, "enqueue", lambda db, kind, **k: queued.append((kind, k)) or SimpleNamespace(id=5))
    monkeypatch.setattr(route, "job_out", lambda job: {"id": job.id, "status": "queued"})
    response = route.codebase_update(pull=True, db=None)
    assert response.status_code == 202
    assert queued == [("index", {"task": "index", "params": {"branch": "", "pull": True}})]
