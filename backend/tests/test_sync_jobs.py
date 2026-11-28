"""Sync everything's job list (docs/sync-pipeline.md): a workspace adds or removes jobs and switches each one's
Included on or off, apart from the job's own Off / Manual only / schedule. Loop keeps the run order. The components
run inside the Sync everything run; Sales sync and Storage cleanup start as their own linked runs."""

import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import context
from app.database import SessionLocal
from app.models import AuditEvent, PipelineConfig, Run, Workspace
from app.pipelines import registry
from app.services import refresh
from app.workspaces import create_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

REPOS = [SimpleNamespace(id=1, name="web"), SimpleNamespace(id=2, name="api")]


class FakeDb:
    def rollback(self):
        pass


@pytest.fixture
def two_repositories(monkeypatch):
    from app.services import repos

    monkeypatch.setattr(repos, "work_targets", lambda db: list(REPOS))
    monkeypatch.setattr(repos, "use_repository", lambda repo: nullcontext(repo))
    return REPOS


@pytest.fixture
def workspace():
    """A new workspace (its pipeline rows seeded as at sign-up), entered for the test."""
    db = SessionLocal()
    with context.system():
        ws = create_workspace(db, f"Sync {uuid.uuid4().hex[:6]}")
        db.commit()
    ctx = context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, role="owner", user_id=1)
    with context.use(ctx):
        yield db, ctx
    db.close()


def _save_list(db, jobs: dict[str, bool]) -> None:
    row = registry.sync_everything_row(db)
    row.settings = {**(row.settings or {}), registry.SYNC_JOBS_KEY: jobs}
    db.commit()


def _set_enabled(db, pipeline_id: str, enabled: bool) -> None:
    row = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == pipeline_id).one()
    row.enabled = enabled
    db.commit()


# --- the list ----------------------------------------------------------------------------------------------------

def test_without_a_saved_list_sync_everything_runs_the_five_components():
    assert registry.saved_sync_jobs(None) == {job: True for job in registry.SYNC_COMPONENTS}
    assert registry.SYNC_JOBS == (*registry.SYNC_COMPONENTS, "sales-sync", "storage-cleanup")
    # Only workspace-wide pipelines with a background job can join: never a personal one, a page-only one or itself.
    for job in registry.SYNC_JOBS:
        pipeline = registry.get_pipeline(job)
        assert pipeline.task and not pipeline.interactive and job not in registry.PERSONAL_PIPELINES, job
    assert registry.SYNC_EVERYTHING not in registry.SYNC_JOBS


def test_every_inline_workspace_job_has_a_runner_and_the_rest_start_their_own_run():
    inline_workspace = registry.SYNC_INLINE_JOBS - registry.SYNC_REPOSITORY_JOBS
    assert set(refresh.INLINE_RUNNERS) == inline_workspace == {"market-watch"}
    assert [job for job in registry.SYNC_JOBS if job not in registry.SYNC_INLINE_JOBS] == ["sales-sync", "storage-cleanup"]


def test_the_saved_list_keeps_loops_order_and_ignores_bad_entries():
    row = SimpleNamespace(settings={registry.SYNC_JOBS_KEY: {"storage-cleanup": True, "codebase": False, "jira-sync": True,
                                                             "market-watch": "yes", "release-notes": True}})
    assert registry.sync_jobs(None, row) == [{"id": "codebase", "included": False}, {"id": "release-notes", "included": True},
                                             {"id": "storage-cleanup", "included": True}]
    empty = SimpleNamespace(settings={registry.SYNC_JOBS_KEY: {}})
    assert registry.sync_jobs(None, empty) == []        # everything removed is not the same as never saved


def test_a_job_runs_only_when_listed_included_on_and_shown(workspace, monkeypatch):
    db, _ = workspace
    _save_list(db, {"codebase": True, "release-notes": False, "market-watch": True, "sales-sync": True, "storage-cleanup": True})
    _set_enabled(db, "market-watch", False)
    monkeypatch.setattr("app.sales_mode.is_on", lambda db: False)
    plan = refresh.sync_plan(db)
    assert list(plan) == ["codebase", "release-notes", "feature-discovery", "sheet-sync", "market-watch", "sales-sync", "storage-cleanup"]
    assert plan["codebase"] == "" and plan["storage-cleanup"] == ""
    assert plan["release-notes"] == plan["feature-discovery"] == plan["sheet-sync"] == refresh.NOT_INCLUDED
    assert plan["market-watch"] == refresh.OFF                     # its own Off switch still wins
    assert plan["sales-sync"] == refresh.SALES_OFF
    _save_list(db, {"codebase": True})
    assert "sales-sync" not in refresh.sync_plan(db)               # not in the list: no row at all


# --- the run -----------------------------------------------------------------------------------------------------

def _plan(**reasons):
    """A plan where every component runs unless `reasons` says why not."""
    return {job: reasons.get(job.replace("-", "_"), "") for job in registry.SYNC_COMPONENTS} | {
        job: reasons[job.replace("-", "_")] for job in ("sales-sync", "storage-cleanup") if job.replace("-", "_") in reasons}


def test_release_notes_fetch_first_when_code_and_branches_is_not_included(monkeypatch, two_repositories):
    calls = []
    monkeypatch.setattr(refresh, "sync_plan", lambda db: _plan(codebase=refresh.NOT_INCLUDED, feature_discovery=refresh.NOT_INCLUDED,
                                                                sheet_sync=refresh.NOT_INCLUDED, market_watch=refresh.NOT_INCLUDED))
    monkeypatch.setattr(refresh, "_code_steps", lambda *a: pytest.fail("Code and branches is not included"))
    monkeypatch.setattr(refresh, "list_recent_branches", lambda fetch=False: (calls.append(("fetch", fetch)), {"fetched": True})[1])
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue",
                        lambda db, *, triggered_by, repository: (calls.append(("release", repository.id)), [])[1])
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    result = refresh.refresh_platform(FakeDb())
    steps = result["steps"]
    assert calls == [("fetch", True), ("release", 1), ("fetch", True), ("release", 2)]
    assert list(steps["repository:1"]["steps"]) == ["codebase", "branches", "fetch", "releases", "marketing"]
    assert steps["repository:1"]["steps"]["codebase"] == {"status": "skipped", "reason": refresh.NOT_INCLUDED}
    assert steps["competitors"] == {"status": "skipped", "reason": refresh.NOT_INCLUDED}
    assert result["ok"] and result["sync_jobs"] == ["release-notes"]


@pytest.mark.parametrize("job, fetches", [("feature-discovery", True), ("sheet-sync", False)])
def test_discovery_alone_also_fetches_first_and_the_sheet_alone_never_does(monkeypatch, two_repositories, job, fetches):
    fetched = []
    monkeypatch.setattr(refresh, "sync_plan", lambda db: {j: "" if j == job else refresh.NOT_INCLUDED for j in registry.SYNC_COMPONENTS})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda fetch=False: (fetched.append(fetch), {"fetched": True})[1])
    monkeypatch.setattr("app.services.marketing_manager.refresh_marketing_repository", lambda db, seed=False: {"ok": True})
    monkeypatch.setattr(refresh, "sheet_pass", lambda db: {"ok": True})
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    steps = refresh.refresh_platform(FakeDb())["steps"]
    assert fetched == ([True, True] if fetches else [])
    assert ("fetch" in steps["repository:1"]["steps"]) is fetches


def test_only_workspace_jobs_never_walk_the_repositories(monkeypatch):
    from app.services import repos

    monkeypatch.setattr(refresh, "sync_plan", lambda db: {**{job: refresh.NOT_INCLUDED for job in registry.SYNC_COMPONENTS}, "sales-sync": ""})
    monkeypatch.setattr(repos, "work_targets", lambda db: pytest.fail("no repository job runs"))
    started = []
    monkeypatch.setattr(refresh, "_start_own_run", lambda job, emit: (started.append(job), emit(job, {"status": "done", "ok": True}))[1])
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    result = refresh.refresh_platform(FakeDb())
    assert started == ["sales-sync"] and result["ok"]
    assert result["steps"]["repositories"] == {"status": "skipped", "reason": refresh.NOT_INCLUDED}


def test_a_failed_workspace_job_never_stops_the_next(monkeypatch):
    from app.pipelines import registry as reg

    monkeypatch.setattr(refresh, "sync_plan", lambda db: {**{job: refresh.NOT_INCLUDED for job in reg.SYNC_REPOSITORY_JOBS},
                                                          "market-watch": "", "sales-sync": "", "storage-cleanup": ""})
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: (_ for _ in ()).throw(KeyError("feed")))

    def start(db, job, **kw):
        if job == "sales-sync":
            raise RuntimeError("enqueue broke")
        return SimpleNamespace(id=77, trigger="chained", parent_run_id=kw["parent_run_id"])
    monkeypatch.setattr(reg, "start_pipeline", start)
    monkeypatch.setattr("app.database.SessionLocal", lambda: FakeSession())
    monkeypatch.setattr("app.marketing_mode.is_on", lambda db: True)
    result = refresh.refresh_platform(FakeDb())
    steps = result["steps"]
    assert steps["competitors"]["ok"] is False and steps["sales-sync"]["ok"] is False
    assert "enqueue broke" not in steps["sales-sync"]["error"]          # people read the polished message
    assert steps["storage-cleanup"] == {"status": "done", "ok": True, "run_id": 77, "note": "Started as run #77."}
    assert not result["ok"] and "market watch" in result["error"] and "Sales sync" in result["error"]


class FakeSession:
    def rollback(self):
        pass

    def close(self):
        pass


# --- own runs ----------------------------------------------------------------------------------------------------

def test_storage_cleanup_starts_as_its_own_linked_run_with_its_own_settings(workspace):
    from app.pipelines import scheduler

    db, ctx = workspace
    row = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "storage-cleanup").one()
    row.settings = {**(row.settings or {}), "retention_days": 45, "dry_run": True}
    db.commit()
    seen = []
    with context.use(ctx.child(run_id=4242)):
        refresh._start_own_run("storage-cleanup", lambda name, payload: seen.append((name, payload)))
        child = db.query(Run).filter(Run.pipeline_id == "storage-cleanup").one()
        assert seen == [("storage-cleanup", {"status": "done", "ok": True, "run_id": child.id, "note": f"Started as run #{child.id}."})]
        assert (child.trigger, child.parent_run_id, child.status) == ("chained", 4242, "queued")
        assert child.params["retention_days"] == 45 and child.params["dry_run"] is True   # its own saved settings
    # Never doubled: the next Sync everything run that wants it while it is still active reports that run.
    with context.use(ctx.child(run_id=5151)):
        refresh._start_own_run("storage-cleanup", lambda name, payload: seen.append((name, payload)))
    assert seen[-1][1] == {"status": "done", "ok": True, "run_id": child.id, "note": f"Already running as run #{child.id}."}
    assert db.query(Run).filter(Run.pipeline_id == "storage-cleanup").count() == 1
    # The day's maintenance sweep counts it, also once it has finished: no second cleanup the same day.
    child.status, child.finished_at = "completed", datetime.utcnow()
    db.commit()
    scheduler._daily_storage_cleanup(db, datetime.utcnow())
    assert db.query(Run).filter(Run.pipeline_id == "storage-cleanup").count() == 1


def test_a_job_that_is_off_is_skipped_with_its_reason(workspace):
    db, ctx = workspace
    _set_enabled(db, "storage-cleanup", False)
    seen = []
    refresh._start_own_run("storage-cleanup", lambda name, payload: seen.append(payload))
    assert seen == [{"status": "skipped", "reason": "Storage cleanup is turned off for this workspace."}]
    assert db.query(Run).filter(Run.pipeline_id == "storage-cleanup").count() == 0


def test_sync_everything_counts_for_a_missed_component_only_when_it_ran_it(workspace):
    from app.services import alerts

    db, _ = workspace
    since = datetime.utcnow() - timedelta(minutes=5)
    db.add(Run(kind="refresh", task="refresh", pipeline_id="daily-sync", status="completed", steps={}, params={},
               result={"sync_jobs": ["release-notes", "market-watch"]}))
    db.commit()
    assert alerts._ran_in_sync_everything(db, "release-notes", since)
    assert not alerts._ran_in_sync_everything(db, "codebase", since)          # not in that run
    assert not alerts._ran_in_sync_everything(db, "sales-sync", since)        # its own run is the evidence
    running = Run(kind="refresh-2", task="refresh", pipeline_id="daily-sync", status="running", steps={}, params={}, result={})
    db.add(running)
    db.commit()
    assert alerts._ran_in_sync_everything(db, "codebase", since)              # still running: the list now decides
    _save_list(db, {"release-notes": True})
    assert not alerts._ran_in_sync_everything(db, "codebase", since)


# --- the API -----------------------------------------------------------------------------------------------------

def _listing(client, who):
    return client.get("/api/pipelines", headers=_headers(who)).json()


def test_the_owner_adds_switches_and_removes_jobs(native, client):
    owner = signed_in(f"jobs-{uuid.uuid4().hex[:6]}", "owner")
    listing = _listing(client, owner)
    assert listing["sync_everything"] == {"jobs": [{"id": job, "included": True} for job in registry.SYNC_COMPONENTS],
                                          "addable": ["sales-sync", "storage-cleanup"], "order": list(registry.SYNC_JOBS)}
    assert listing["sync_components"] == list(registry.SYNC_COMPONENTS)
    by_id = {item["id"]: item for item in listing["pipelines"]}
    assert by_id["storage-cleanup"]["auto_daily"] is True and by_id["codebase"]["auto_daily"] is False

    added = client.put("/api/pipelines/daily-sync/jobs/storage-cleanup", headers=_headers(owner), json={"included": True})
    assert added.status_code == 200
    assert added.json()["sync_everything"]["jobs"][-1] == {"id": "storage-cleanup", "included": True}
    assert added.json()["sync_everything"]["addable"] == ["sales-sync"]
    skipped = client.put("/api/pipelines/daily-sync/jobs/codebase", headers=_headers(owner), json={"included": False}).json()
    assert skipped["sync_everything"]["jobs"][0] == {"id": "codebase", "included": False}
    removed = client.delete("/api/pipelines/daily-sync/jobs/market-watch", headers=_headers(owner)).json()["sync_everything"]
    assert [job["id"] for job in removed["jobs"]] == ["codebase", "release-notes", "feature-discovery", "sheet-sync", "storage-cleanup"]
    assert removed["addable"] == ["market-watch", "sales-sync"]                  # Loop's order, never the click order

    listing = _listing(client, owner)
    by_id = {item["id"]: item for item in listing["pipelines"]}
    assert by_id["daily-sync"]["chain"] == ["release-notes", "feature-discovery", "sheet-sync", "storage-cleanup"]
    assert by_id["codebase"]["enabled"] is True and by_id["market-watch"]["enabled"] is True   # own switches untouched
    assert client.delete("/api/pipelines/daily-sync/jobs/market-watch", headers=_headers(owner)).status_code == 200   # no-op
    again = client.put("/api/pipelines/daily-sync/jobs/storage-cleanup", headers=_headers(owner), json={"included": True})
    assert again.status_code == 200                                              # already so: no change, no audit row

    db = SessionLocal()
    with context.use(None), context.system():
        actions = db.query(AuditEvent).filter(AuditEvent.workspace_id == owner.workspace_id, AuditEvent.action == "pipeline.sync_job").all()
        assert sorted(a.target for a in actions) == ["codebase", "market-watch", "storage-cleanup"]
    db.close()


def test_bad_requests_are_refused(native, client):
    owner = signed_in(f"jobs-{uuid.uuid4().hex[:6]}", "owner")
    for job in ("jira-sync", "daily-sync", "prd", "nope"):
        refused = client.put(f"/api/pipelines/daily-sync/jobs/{job}", headers=_headers(owner), json={"included": True})
        assert refused.status_code == 404 and "cannot run in Sync everything" in refused.json()["detail"], job
    assert client.put("/api/pipelines/daily-sync/jobs/codebase", headers=_headers(owner), json={"included": "false"}).status_code == 422
    assert client.put("/api/pipelines/daily-sync/jobs/codebase", headers=_headers(owner), json={"included": True, "order": 1}).status_code == 422
    assert client.delete("/api/pipelines/daily-sync/jobs/jira-sync", headers=_headers(owner)).status_code == 404


def test_sales_sync_cannot_join_while_the_sales_section_is_off(native, client):
    owner = signed_in(f"jobs-{uuid.uuid4().hex[:6]}", "owner")
    db = SessionLocal()
    with context.use(None), context.system():
        db.get(Workspace, owner.workspace_id).sales_enabled = False
        db.commit()
    db.close()
    refused = client.put("/api/pipelines/daily-sync/jobs/sales-sync", headers=_headers(owner), json={"included": True})
    assert refused.status_code == 409 and "Turn on the Sales section first" in refused.json()["detail"]
    assert _listing(client, owner)["sync_everything"]["addable"] == ["storage-cleanup"]
    assert client.get("/api/pipelines/sales-sync", headers=_headers(owner)).status_code == 404   # was a 500


def test_only_people_who_configure_pipelines_change_the_list(native, client):
    slug = f"jobs-{uuid.uuid4().hex[:6]}"
    signed_in(slug, "owner")
    for role in ("member", "marketing"):
        who = signed_in(slug, role)
        assert client.put("/api/pipelines/daily-sync/jobs/storage-cleanup", headers=_headers(who), json={"included": True}).status_code == 403
        assert client.delete("/api/pipelines/daily-sync/jobs/codebase", headers=_headers(who)).status_code == 403


def _sales(workspace_id: int, on: bool) -> None:
    db = SessionLocal()
    with context.use(None), context.system():
        db.get(Workspace, workspace_id).sales_enabled = on
        db.commit()
    db.close()


def test_a_saved_job_that_is_hidden_is_kept_on_save_and_comes_back(native, client):
    owner = signed_in(f"jobs-{uuid.uuid4().hex[:6]}", "owner")
    h = _headers(owner)
    assert client.put("/api/pipelines/daily-sync/jobs/sales-sync", headers=h, json={"included": True}).status_code == 200
    _sales(owner.workspace_id, False)
    hidden = _listing(client, owner)
    assert "sales-sync" not in [job["id"] for job in hidden["sync_everything"]["jobs"]]
    assert client.put("/api/pipelines/daily-sync/jobs/codebase", headers=h, json={"included": False}).status_code == 200
    assert client.delete("/api/pipelines/daily-sync/jobs/market-watch", headers=h).status_code == 200
    db = SessionLocal()
    with context.use(None), context.system():
        row = db.query(PipelineConfig).filter(PipelineConfig.workspace_id == owner.workspace_id,
                                              PipelineConfig.pipeline_id == "daily-sync").one()
        assert row.settings[registry.SYNC_JOBS_KEY]["sales-sync"] is True     # the workspace's choice is kept
    db.close()
    _sales(owner.workspace_id, True)
    shown = _listing(client, owner)
    assert {"id": "sales-sync", "included": True} in shown["sync_everything"]["jobs"]
    assert "sales-sync" in {p["id"]: p for p in shown["pipelines"]}["daily-sync"]["chain"]

