import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import JiraIssue, Run, Standup
from app.services.codebase import clear_stale_git_locks
from app.services.evaluate import evaluate_standup
from app.services.ingest import ingest_jira
from app.services.jobs import ORPHAN_ERROR, enqueue, get_job, reap_orphaned_jobs, worker_pid


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def _now():
    return datetime.utcnow()


def test_section_refresh_endpoint_queues_only_that_section(monkeypatch):
    from app.api.routers import platform

    queued = []
    monkeypatch.setattr(platform, "enqueue", lambda session, kind, task="": queued.append((kind, task)) or kind)
    monkeypatch.setattr(platform, "job_out", lambda kind: {"kind": kind})
    monkeypatch.setattr(platform.marketing_mode, "is_on", lambda *a, **k: False)  # no database here
    from app.auth import Principal

    member = Principal(7, "m@x", "M", 1, "ws", "member")
    response = platform.refresh_section("jira", member, None)
    # The member's own run (their keys, their board): one active per member, not per workspace.
    assert response.status_code == 202 and json.loads(response.body) == {"kind": "refresh-jira:u7"}
    assert queued == [("refresh-jira:u7", "refresh-jira")]
    with pytest.raises(Exception, match="Unknown refresh section"):
        platform.refresh_section("everything", member, None)
    with pytest.raises(Exception, match="cannot refresh"):
        platform.refresh_section("codebase", member, None)  # a workspace job, not the member's own data


def test_jira_section_task_does_not_ingest_other_sources(monkeypatch):
    from app.pipelines.tasks import TASKS
    from app.services import ingest

    db = _db()
    calls = []
    monkeypatch.setattr(ingest, "ingest_jira", lambda session, start: calls.append("jira") or 7)

    def unexpected(*args, **kwargs):
        pytest.fail("A section refresh must not run unrelated integrations")

    monkeypatch.setattr(ingest, "ingest_cliq", unexpected)
    monkeypatch.setattr("app.services.refresh.refresh_platform", unexpected)
    monkeypatch.setattr("app.services.pipeline.run_pipeline", unexpected)
    payload = TASKS["refresh-jira"](db, lambda *args: None, {})
    assert payload["steps"]["jira"]["jira_count"] == 7
    assert calls == ["jira"]
    db.close()


def test_competitors_section_task_does_not_ingest_other_sources(monkeypatch):
    from app.pipelines.tasks import TASKS
    from app.services import ingest

    db = _db()
    news = []

    def unexpected(*args, **kwargs):
        pytest.fail("A section refresh must not run unrelated integrations")

    monkeypatch.setattr(ingest, "ingest_jira", unexpected)
    monkeypatch.setattr(ingest, "ingest_cliq", unexpected)
    monkeypatch.setattr("app.services.refresh.refresh_platform", unexpected)
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda session, include_ai=True: news.append(include_ai) or {"ok": True, "created": 3})
    payload = TASKS["refresh-competitors"](db, lambda *args: None, {})
    assert payload["steps"]["competitors"]["count"] == 3
    assert news == [False]
    db.close()


def _issue(db, key="AC-1", archived=None):
    row = JiraIssue(
        issue_key=key,
        summary="keep me",
        status="In Progress",
        issue_type="Task",
        comments_json=[],
        changelog_json=[],
        extra_json={},
        archived_at=archived,
    )
    db.add(row)
    db.commit()
    return row


def test_reap_fails_pre_lease_run_from_another_process():
    db = _db()
    row = Run(kind="refresh", status="running", worker_pid=1, steps={"jira": {"ok": True, "status": "running"}}, result={})
    db.add(row)
    db.commit()
    assert reap_orphaned_jobs(db) == 1
    db.refresh(row)
    assert row.status == "failed"
    assert row.error == ORPHAN_ERROR


def test_reap_keeps_run_with_live_lease():
    db = _db()
    row = Run(kind="refresh", task="refresh", status="running", worker_pid=1, lease_owner="other-host",
              lease_expires_at=_now() + timedelta(minutes=2), steps={}, result={})
    db.add(row)
    db.commit()
    assert reap_orphaned_jobs(db) == 0
    db.refresh(row)
    assert row.status == "running"


def test_expired_lease_requeues_a_named_task_with_attempts_left():
    db = _db()
    row = Run(kind="refresh", task="refresh", status="running", attempts=1, max_attempts=3, lease_owner="dead-host",
              lease_expires_at=_now() - timedelta(seconds=5), steps={}, result={})
    db.add(row)
    db.commit()
    assert reap_orphaned_jobs(db) == 1
    db.refresh(row)
    assert (row.status, row.lease_owner) == ("queued", "")
    assert row.lease_expires_at > _now()


def test_expired_lease_fails_once_attempts_are_used():
    db = _db()
    row = Run(kind="refresh", task="refresh", status="running", attempts=1, max_attempts=1, lease_owner="dead-host",
              lease_expires_at=_now() - timedelta(seconds=5), steps={}, result={})
    db.add(row)
    db.commit()
    assert reap_orphaned_jobs(db) == 1
    db.refresh(row)
    assert (row.status, row.error) == ("failed", ORPHAN_ERROR)


def test_enqueue_closure_starts_new_run_after_orphan(monkeypatch, ai_ready):
    db = _db()
    zombie = Run(kind="refresh", status="running", worker_pid=1, steps={}, result={})
    db.add(zombie)
    db.commit()
    started = []
    monkeypatch.setattr("app.services.jobs.context.spawn", lambda target, *args, **kwargs: started.append(kwargs.get("name")))
    job = enqueue(db, "refresh", lambda session, set_step: {"ok": True})
    db.refresh(zombie)
    assert zombie.status == "failed"
    assert job.id != zombie.id
    assert (job.status, job.worker_pid, job.attempts) == ("running", worker_pid(), 1)
    assert job.lease_expires_at > _now()
    assert started == [f"run-refresh-{job.id}"]


def test_enqueue_named_task_queues_for_the_worker(monkeypatch):
    db = _db()
    woke = []
    monkeypatch.setattr("app.pipelines.worker.notify", lambda: woke.append(True))
    job = enqueue(db, "refresh-jira", params={"source": "test"}, trigger="schedule")
    assert (job.status, job.task, job.trigger, job.params) == ("queued", "refresh-jira", "schedule", {"source": "test"})
    assert woke == [True]
    assert enqueue(db, "refresh-jira").id == job.id
    with pytest.raises(KeyError, match="Unknown task"):
        enqueue(db, "not-a-task")


def test_get_job_reaps_stale_queued_run():
    db = _db()
    row = Run(kind="refresh", status="queued", worker_pid=999999, created_at=_now() - timedelta(hours=7), steps={}, result={})
    db.add(row)
    db.commit()
    found = get_job(db, row.id)
    assert found.status == "failed"
    assert found.error == ORPHAN_ERROR


def test_empty_jira_fetch_does_not_archive_board(monkeypatch):
    db = _db()
    _issue(db, "AC-9")

    class FakeJira:
        configured = True

        def fetch_open_board_issues(self):
            raise RuntimeError("Jira HTTP 500")

        def fetch_pm_issues(self, updated_since=None):
            return []

        def fetch_pm_workflow_issues(self):
            return []

        def fetch_by_keys(self, keys, scoped=False):
            return []

        def fetch_summary_matches(self, phrase):
            return []

        def normalize(self, raw):
            return raw

    monkeypatch.setattr("app.services.ingest.JiraClient", lambda: FakeJira())
    monkeypatch.setattr("app.services.ingest.planned_tasks_from_db", lambda db, start: {"tasks": []})
    monkeypatch.setattr("app.services.ingest.unmatched_search_phrases", lambda plan: [])
    with pytest.raises(RuntimeError, match="Jira pulled nothing"):
        ingest_jira(db, datetime(2026, 9, 3, 9, 0))
    kept = db.query(JiraIssue).filter(JiraIssue.issue_key == "AC-9").one()
    assert kept.archived_at is None


def test_zero_issues_without_error_leaves_board(monkeypatch):
    db = _db()
    _issue(db, "AC-9")

    class FakeJira:
        configured = True

        def fetch_open_board_issues(self):
            return []

        def fetch_pm_issues(self, updated_since=None):
            return []

        def fetch_pm_workflow_issues(self):
            return []

        def fetch_by_keys(self, keys, scoped=False):
            return []

        def fetch_summary_matches(self, phrase):
            return []

        def normalize(self, raw):
            return raw

    monkeypatch.setattr("app.services.ingest.JiraClient", lambda: FakeJira())
    monkeypatch.setattr("app.services.ingest.planned_tasks_from_db", lambda db, start: {"tasks": []})
    monkeypatch.setattr("app.services.ingest.unmatched_search_phrases", lambda plan: [])
    count = ingest_jira(db, datetime(2026, 9, 3, 9, 0))
    assert count == 1
    kept = db.query(JiraIssue).filter(JiraIssue.issue_key == "AC-9").one()
    assert kept.archived_at is None


def test_evaluate_standup_persists():
    db = _db()
    standup = Standup(run_id=1, needs_attention=[], todays_actions=[], week_actions=[])
    db.add(standup)
    db.commit()
    row = evaluate_standup(db, standup, [])
    assert row.standup_id == standup.id
    assert row.overall >= 0


def test_clear_stale_git_locks(tmp_path: Path):
    git = tmp_path / ".git"
    git.mkdir()
    lock = git / "index.lock"
    lock.write_text("stale")
    leftover = git / "HEAD.lock"
    leftover.write_text("stale")
    fresh = git / "config.lock"
    fresh.write_text("fresh")
    import os
    import time

    old = time.time() - 120
    os.utime(lock, (old, old))
    os.utime(leftover, (old, old))
    removed = clear_stale_git_locks(tmp_path, max_age_s=20)
    assert "index.lock" in removed
    assert "HEAD.lock" in removed
    assert not lock.exists()
    assert fresh.exists()


def test_cancel_stops_daily_sync_even_through_its_error_handling(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app.services import marketing_manager, refresh
    from app.services.jobs import RunCancelled

    calls = []
    monkeypatch.setattr(refresh, "codebase_root", lambda: tmp_path)
    monkeypatch.setattr(refresh, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(refresh, "update_index", lambda *a, **k: calls.append("index") or {})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda **k: calls.append("fetch") or {"branches": []})
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda *a, **k: calls.append("releases") or [])
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: calls.append("competitors") or {"ok": True})
    monkeypatch.setattr(marketing_manager, "refresh_marketing_repository", lambda *a, **k: calls.append("marketing") or {"ok": True})
    steps = []
    def set_step(name, payload):
        steps.append(name)
        if name.startswith("repository:"):
            raise RunCancelled()  # what set_step does once a cancel is requested (first repository step)
    with pytest.raises(RunCancelled):
        refresh.refresh_platform(_db(), set_step)
    assert "fetch" not in calls and "releases" not in calls and "marketing" not in calls


def _platform_run(kind, **fields):
    from app.database import SessionLocal
    from app.services.jobs import WORKER_ID
    session = SessionLocal()
    row = Run(kind=kind, task="", status="running", lease_owner=WORKER_ID, steps={}, result={},
              lease_expires_at=_now() + timedelta(minutes=5), **fields)
    session.add(row); session.commit()
    run_id = row.id
    session.close()
    return run_id


def _platform_status(run_id):
    from app.database import SessionLocal
    session = SessionLocal()
    try:
        row = session.get(Run, run_id)
        return row.status, row.error
    finally:
        session.query(Run).filter(Run.id == run_id).delete(); session.commit(); session.close()


def test_cancelled_run_ends_cancelled_even_if_the_task_catches_exceptions(monkeypatch):
    import time
    from app.services import jobs

    monkeypatch.setattr(jobs, "HEARTBEAT_SECONDS", 0.02)
    run_id = _platform_run("test-cancel-swallow", cancel_requested=True)
    def work(session, set_step):
        for i in range(400):            # a task that records failures and carries on, like Daily sync
            try:
                set_step(f"step-{i}", {"status": "running"})
            except Exception:
                pass
            time.sleep(0.01)
        return {"ok": True}
    jobs.execute(run_id, work)
    assert _platform_status(run_id) == ("cancelled", jobs.CANCELLED)


def test_cancel_that_arrives_after_the_last_step_is_reported(monkeypatch):
    from app.services import jobs
    run_id = _platform_run("test-cancel-late", cancel_requested=True)
    jobs.execute(run_id, lambda session, set_step: {"ok": True})   # finished before any checkpoint
    status, error = _platform_status(run_id)
    assert status == "completed" and jobs.LATE_CANCEL in error


def test_two_requests_at_once_get_the_same_run(monkeypatch, tmp_path):
    """Both requests pass the "already running?" check before either commits; the database keeps one."""
    from sqlalchemy.exc import IntegrityError
    from app.services import jobs

    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}")
    Base.metadata.create_all(engine)
    first, second = sessionmaker(bind=engine)(), sessionmaker(bind=engine)()
    monkeypatch.setattr("app.pipelines.worker.notify", lambda: None)
    real_active = jobs.active_run
    calls = {"n": 0}
    def racing_check(db, kind):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_active(db, kind)   # the first check runs too early
    winner = jobs.enqueue(second, "refresh-jira", trigger="schedule")
    monkeypatch.setattr(jobs, "active_run", racing_check)
    loser = jobs.enqueue(first, "refresh-jira", trigger="manual")
    assert loser.id == winner.id
    assert first.query(Run).filter(Run.kind == "refresh-jira").count() == 1

    # Finished runs of the same kind are unlimited; only one may be queued or running.
    second.add(Run(kind="refresh-jira", status="completed", steps={}, result={}))
    second.add(Run(kind="refresh-jira", status="failed", steps={}, result={}))
    second.commit()
    second.add(Run(kind="refresh-jira", status="running", steps={}, result={}))
    with pytest.raises(IntegrityError):
        second.commit()


# The daily sync's outcome (summarize_steps): discovery windows left for later are a warning, a failed Sheet sync is not.

def _steps(marketing: dict) -> dict:
    ok = {"ok": True, "error": ""}
    return {"codebase": ok, "branches": ok, "releases": ok, "competitors": ok, "marketing": marketing,
            "jira": {"status": "skipped"}}


def test_discovery_paused_at_its_budget_is_only_a_warning():
    from app.services.refresh import summarize_steps
    result = summarize_steps(_steps({"ok": False, "error": "Discovery paused at its per-run budget", "failed_windows": 1,
                                     "sheet_pull": {"ok": True}, "sheet_push": {"ok": True}}))
    assert result["ok"] is True and result["warnings"] == ["marketing"]
    assert result["error"].startswith("Completed with warnings.")


def test_a_failed_sheet_push_fails_the_sync_even_with_paused_windows():
    from app.services.refresh import summarize_steps
    result = summarize_steps(_steps({"ok": False, "error": "Google Sheet sync failed. Check the Google credentials and the sheet sharing, then retry refresh.", "failed_windows": 1,
                                     "sheet_pull": {"ok": True}, "sheet_push": {"ok": False, "error": "HttpError 400"}}))
    assert result["ok"] is False and result["warnings"] == []
    assert "discovery: Google Sheet sync failed" in result["error"]


def test_a_failed_sheet_pull_fails_the_sync():
    from app.services.refresh import summarize_steps
    result = summarize_steps(_steps({"ok": False, "error": "Sheet read failed", "failed_windows": 0, "sheet_pull": {"ok": False}}))
    assert result["ok"] is False


def test_openai_reasoning_models_never_get_a_temperature():
    from app.clients.llm import _is_gpt5
    for model in ("gpt-5", "gpt-5.5", "gpt-5-mini", "gpt-6-sol", "gpt-6-luna", "GPT-6.1-Sol", "openai/gpt-6-sol", "o3", "o4-mini", "gpt-10"):
        assert _is_gpt5(model), model
    for model in ("gpt-4o-mini", "gpt-4.1", "claude-opus-5-5", "", "omni-moderation-latest"):
        assert not _is_gpt5(model), model


def test_daily_sync_clones_a_repository_that_was_never_synced(monkeypatch, tmp_path):
    """A repository added by a seed has no checkout; the Daily sync clones it instead of failing (AC-4640 self-serve)."""
    from types import SimpleNamespace

    from app.services import refresh, repos

    root = tmp_path / "product"
    fetched = []
    monkeypatch.setattr(refresh, "codebase_root", lambda: root)
    monkeypatch.setattr(refresh, "_product_branch", lambda db: "main")
    monkeypatch.setattr(refresh, "update_index", lambda db, **kw: {"indexed_branch": "main", "pulled": True})
    monkeypatch.setattr(repos, "fetch", lambda db, repo: (fetched.append(repo.id), root.mkdir())[0] and {"ok": True})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda **kw: {"branches": []})
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda db, **kw: [])
    monkeypatch.setattr("app.services.marketing_manager.refresh_marketing_repository", lambda db, **kw: {"ok": True})
    repo = SimpleNamespace(id=7, name="new", last_fetch_status="", last_fetch_error="")
    result = refresh._repository_pass(None, repo, lambda steps: None)
    assert fetched == [7] and result["codebase"]["ok"] is True and not result["codebase"].get("error")
