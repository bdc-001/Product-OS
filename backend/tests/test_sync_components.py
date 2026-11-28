"""AC-4626: the workspace sync is five components, each its own pipeline with its own schedule; "Sync everything"
(pipeline `daily-sync`) runs the workspace's chosen jobs that are not off, in order, and has no schedule of its own
(the job list itself: tests/test_sync_jobs.py)."""

import uuid
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.pipelines import registry, tasks
from app.services import refresh
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

REPOS = [SimpleNamespace(id=1, name="web"), SimpleNamespace(id=2, name="api")]


@pytest.fixture
def two_repositories(monkeypatch):
    from app.services import repos

    from contextlib import nullcontext

    monkeypatch.setattr(repos, "work_targets", lambda db: list(REPOS))
    monkeypatch.setattr(repos, "use_repository", lambda repo: nullcontext(repo))   # stand-in repositories
    return REPOS


class FakeDb:
    def rollback(self):
        pass


def plan(*on, reason=refresh.OFF):
    """A Sync everything plan: the components in `on` run, the others are skipped with `reason`."""
    return {job: "" if job in on else reason for job in registry.SYNC_COMPONENTS}


def test_the_components_are_pipelines_with_their_own_schedules():
    for pipeline_id in registry.SYNC_COMPONENTS:
        pipeline = registry.get_pipeline(pipeline_id)
        assert pipeline.task and pipeline.schedule, pipeline_id
    everything = registry.get_pipeline("daily-sync")
    assert everything.chain == registry.SYNC_COMPONENTS and everything.schedule == ""
    assert "llm" not in registry.get_pipeline("sheet-sync").requires   # the Sheet needs no AI models


def test_sync_everything_skips_components_that_are_off(monkeypatch, two_repositories):
    calls = []
    monkeypatch.setattr(refresh, "sync_plan", lambda db: plan("codebase", "feature-discovery"))
    monkeypatch.setattr(refresh, "_code_steps", lambda db, repo, step: (calls.append(("code", repo.id)), step("codebase", {"ok": True})))
    monkeypatch.setattr("app.services.marketing_manager.refresh_marketing_repository",
                        lambda db, seed=False: (calls.append(("discovery", seed)), {"ok": True})[1])
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda *a, **k: pytest.fail("releases are off"))
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: pytest.fail("market watch is off"))
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    result = refresh.refresh_platform(FakeDb())
    steps = result["steps"]
    assert result["ok"] and calls == [("code", 1), ("discovery", True), ("code", 2), ("discovery", False)]
    assert steps["repository:1"]["steps"]["releases"] == {"status": "skipped", "reason": refresh.OFF}
    assert steps["competitors"] == {"status": "skipped", "reason": refresh.OFF}


def test_the_sheet_alone_runs_when_discovery_is_off(monkeypatch, two_repositories):
    monkeypatch.setattr(refresh, "sync_plan", lambda db: plan("sheet-sync"))
    monkeypatch.setattr(refresh, "sheet_pass", lambda db: {"ok": True, "written": 3})
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    steps = refresh.refresh_platform(FakeDb())["steps"]
    assert steps["repository:2"]["steps"]["sheet"] == {"ok": True, "written": 3}
    assert steps["repository:2"]["steps"]["codebase"]["status"] == "skipped"


def test_releases_fetch_each_repository_and_one_failure_never_stops_the_next(monkeypatch, two_repositories):
    fetched, released = [], []
    monkeypatch.setattr(refresh, "list_recent_branches", lambda fetch=False: (fetched.append(fetch), {"fetched": True, "branches": []})[1])

    def detect(db, *, triggered_by, force, repository):
        if repository.id == 1:
            raise RuntimeError("history unavailable")
        released.append((repository.id, triggered_by, force))
        return [{"id": 9}]

    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", detect)
    result = refresh.sync_releases(FakeDb(), trigger="manual")
    assert fetched == [True, True] and released == [(2, "manual", True)]
    assert not result["ok"] and result["queued"] == 1
    assert [(r["repository"], r["status"]) for r in result["repositories"]] == [("web", "failed"), ("api", "passed")]


def test_the_sheet_is_never_written_after_a_failed_read(monkeypatch, two_repositories):
    from app.services import gsheets

    pushed = []
    monkeypatch.setattr(gsheets, "pull_into", lambda db: {"ok": False, "error": "403"})
    monkeypatch.setattr(gsheets, "push_from", lambda db: pushed.append(1) or {"ok": True})
    result = refresh.sync_sheet(FakeDb())
    assert pushed == [] and not result["ok"]
    monkeypatch.setattr(gsheets, "pull_into", lambda db: {"ok": True, "skipped": True})
    assert refresh.sync_sheet(FakeDb())["repositories"][0]["status"] == "passed"   # no Sheet set up: nothing to do


def test_code_and_branches_covers_every_repository_unless_one_branch_is_asked(monkeypatch):
    monkeypatch.setattr(refresh, "sync_code", lambda db, set_step: {"ok": True, "all": True})
    assert tasks.codebase_index(FakeDb(), lambda *a: None, {"pull": True}) == {"ok": True, "all": True}
    monkeypatch.setattr("app.services.codebase.update_index", lambda db, pull, branch: {"indexed_branch": branch})

    class Lock:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr("app.services.codebase.checkout_lock", lambda: Lock())
    assert tasks.codebase_index(FakeDb(), lambda *a: None, {"branch": "release/x"})["indexed_branch"] == "release/x"


def test_sync_everything_has_no_schedule_and_components_do(native, client):
    owner = signed_in(f"sync-{uuid.uuid4().hex[:6]}", "owner")
    listing = client.get("/api/pipelines", headers=_headers(owner)).json()
    assert listing["sync_components"] == list(registry.SYNC_COMPONENTS)
    refused = client.patch("/api/pipelines/daily-sync", headers=_headers(owner), json={"schedule_enabled": True})
    assert refused.status_code == 400 and "own schedule" in refused.json()["detail"]
    saved = client.patch("/api/pipelines/sheet-sync", headers=_headers(owner), json={"schedule": "0 * * * *", "schedule_enabled": True})
    assert saved.status_code == 200 and saved.json()["schedule_enabled"] is True and saved.json()["next_run_at"]
    off = client.patch("/api/pipelines/market-watch", headers=_headers(owner), json={"enabled": False})
    assert off.status_code == 200 and off.json()["enabled"] is False


def test_the_scheduler_never_fires_sync_everything(monkeypatch):
    from app import context
    from app.database import SessionLocal
    from app.models import PipelineConfig
    from app.pipelines import scheduler

    db = SessionLocal()
    with context.system():
        rows = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "daily-sync").all()
        before = [(r.id, r.schedule, r.schedule_enabled, r.next_fire_at) for r in rows]
        for row in rows:
            row.schedule, row.schedule_enabled, row.next_fire_at, row.last_fired_at = "* * * * *", True, None, None
        db.commit()
        try:
            assert not [due for due in scheduler.due_configs(datetime(2031, 1, 1)) if due[2] == "daily-sync"]
        finally:
            for (rid, schedule, enabled, nxt) in before:
                row = db.get(PipelineConfig, rid)
                row.schedule, row.schedule_enabled, row.next_fire_at = schedule, enabled, nxt
            db.commit()
            db.close()


def test_the_catalog_lists_the_steps_each_sync_run_reports():
    """The pipeline page lists a pipeline's catalog steps; they are the names its run writes, in run order."""
    from app.pipelines.registry import get_pipeline as get

    assert get("codebase").steps == ("codebase", "branches")                            # refresh._code_steps
    assert get("release-notes").steps == ("fetch", "releases")                          # refresh.sync_releases
    assert get("feature-discovery").steps == ("marketing",)
    assert get("sheet-sync").steps == ("sheet",)                                        # refresh.sync_sheet
    assert get("market-watch").steps == ("competitive",)                                # tasks.competitive_refresh
    assert get("daily-sync").steps == ("codebase", "branches", "fetch", "releases", "marketing", "sheet", "competitors",
                                       "sales-sync", "storage-cleanup")                 # refresh.refresh_platform
