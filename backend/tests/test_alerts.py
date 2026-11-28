"""Failure alerts to the chat webhook (services/alerts.py, AC-4475 item 8)."""

import logging
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import PipelineConfig, Run
from app.services import alerts, jobs

URL = "https://cliq.zoho.in/api/v2/channelsbyname/looppipelinefailurealert/message?zapikey=test-only-token"


@pytest.fixture
def webhook(monkeypatch):
    """Alerts on, sent synchronously, every queued text recorded."""
    monkeypatch.setattr(settings._base, "alert_webhook_url", URL)
    monkeypatch.setattr(settings._base, "alert_cooldown_minutes", 30)
    monkeypatch.setattr(settings._base, "public_app_url", "https://marketing.example.com")
    alerts._last_sent.clear()
    alerts._missed_sent.clear()
    alerts._claimed_here.clear()
    monkeypatch.setattr("app.rate_limit._client", lambda: None)   # markers in memory, never a developer's Redis
    queued = []
    monkeypatch.setattr(alerts, "_deliver", lambda text, background: queued.append(text))
    return queued


def _run(**fields) -> int:
    db = SessionLocal()
    row = Run(kind=fields.pop("kind", "refresh"), task="", steps={}, result={}, **{"status": "failed", **fields})
    db.add(row); db.commit()
    run_id = row.id
    db.close()
    return run_id


def _cleanup(*run_ids):
    db = SessionLocal()
    db.query(Run).filter(Run.id.in_(run_ids)).delete(); db.commit(); db.close()


def test_a_failed_watched_run_sends_one_alert_with_a_link(webhook):
    run_id = _run(pipeline_id="daily-sync", error="marketing: Google Sheet sync failed (HttpError 400)", finished_at=datetime.utcnow())
    try:
        assert alerts.run_failed(run_id)
        text = webhook[0]
        assert "*Sync everything failed*" in text and "Google Sheet sync failed" in text and f"Run #{run_id}" in text
        assert f"https://marketing.example.com/workspace/" in text and f"/settings/pipelines/daily-sync?run={run_id}" in text
        assert "zapikey" not in text
    finally:
        _cleanup(run_id)


def test_unwatched_or_successful_runs_send_nothing(webhook):
    other = _run(pipeline_id="storage-cleanup")
    done = _run(pipeline_id="daily-sync", status="completed")
    try:
        assert not alerts.run_failed(other) and not alerts.run_failed(done)
        assert webhook == []
    finally:
        _cleanup(other, done)


def test_kinds_without_a_pipeline_can_be_watched(webhook, monkeypatch):
    monkeypatch.setattr(settings._base, "alert_pipelines", "artifact,release-job")
    artifact = _run(kind="artifact", pipeline_id="")
    try:
        assert alerts.run_failed(artifact) and len(webhook) == 1
    finally:
        _cleanup(artifact)


def test_the_cooldown_sends_one_alert_per_pipeline(webhook):
    first, second = _run(pipeline_id="campaigns"), _run(pipeline_id="campaigns")
    try:
        assert alerts.run_failed(first) and not alerts.run_failed(second)
        assert len(webhook) == 1
    finally:
        _cleanup(first, second)


def test_no_url_means_no_alerts(webhook, monkeypatch):
    monkeypatch.setattr(settings._base, "alert_webhook_url", "")
    run_id = _run(pipeline_id="daily-sync")
    try:
        assert not alerts.run_failed(run_id) and webhook == []
    finally:
        _cleanup(run_id)


def test_a_run_whose_result_is_not_ok_alerts_through_execute(webhook):
    db = SessionLocal()
    row = Run(kind="refresh", pipeline_id="daily-sync", task="", status="running", lease_owner=jobs.WORKER_ID, steps={}, result={},
              lease_expires_at=datetime.utcnow() + timedelta(minutes=5))
    db.add(row); db.commit(); run_id = row.id; db.close()
    try:
        jobs.execute(run_id, lambda session, set_step: {"ok": False, "error": "codebase: remote_blocked"})
        assert len(webhook) == 1 and "remote_blocked" in webhook[0]
    finally:
        _cleanup(run_id)


def test_a_run_that_raises_alerts_through_execute(webhook):
    db = SessionLocal()
    row = Run(kind="refresh", pipeline_id="daily-sync", task="", status="running", lease_owner=jobs.WORKER_ID, steps={}, result={},
              lease_expires_at=datetime.utcnow() + timedelta(minutes=5))
    db.add(row); db.commit(); run_id = row.id; db.close()

    def boom(session, set_step):
        raise RuntimeError("LLM quota exceeded")
    try:
        jobs.execute(run_id, boom)
        assert len(webhook) == 1 and "LLM quota exceeded" in webhook[0]
    finally:
        _cleanup(run_id)


def test_a_run_whose_worker_went_away_alerts(webhook):
    run_id = _run(pipeline_id="release-notes", kind="release-job-99", status="running", worker_pid=1)
    db = SessionLocal()
    try:
        assert jobs.reap_orphaned_jobs(db) >= 1
        assert any("worker went away" in text for text in webhook)
    finally:
        db.close()
        _cleanup(run_id)


def test_send_never_logs_the_url_and_stops_on_a_rejected_token(monkeypatch, caplog):
    monkeypatch.setattr(settings._base, "alert_webhook_url", URL)
    monkeypatch.setattr(alerts, "RETRY_DELAYS", (0, 0))
    calls = []

    def rejected(url, **kwargs):
        calls.append(kwargs["json"])
        return SimpleNamespace(status_code=401)
    monkeypatch.setattr("app.clients.http.post", rejected)
    with caplog.at_level(logging.WARNING):
        assert alerts.send("hello") is False
    assert len(calls) == 1                                    # a wrong token is not retried
    assert "test-only-token" not in caplog.text and "zapikey" not in caplog.text

    def down(url, **kwargs):
        calls.append(kwargs["json"])
        raise ConnectionError(f"could not reach {url}")       # exception text that contains the URL
    calls.clear()
    monkeypatch.setattr("app.clients.http.post", down)
    with caplog.at_level(logging.WARNING):
        assert alerts.send("hello") is False
    assert len(calls) == 3 and "test-only-token" not in caplog.text   # first try + two retries


def test_send_posts_text_json(monkeypatch):
    monkeypatch.setattr(settings._base, "alert_webhook_url", URL)
    sent = {}
    monkeypatch.setattr("app.clients.http.post", lambda url, **kw: sent.update(url=url, **kw) or SimpleNamespace(status_code=204))
    assert alerts.send("Daily sync failed") is True
    assert sent["url"] == URL and sent["json"] == {"text": "Daily sync failed"} and sent["timeout"] == alerts.TIMEOUT_SECONDS


def test_a_missed_sync_component_is_reported_once(webhook):
    # Each scheduled sync component is watched on its own (AC-4626).
    db = SessionLocal()
    config = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "codebase").one()
    before = (config.enabled, config.schedule_enabled, config.schedule)
    config.enabled, config.schedule_enabled, config.schedule = True, True, "0 8 * * *"
    from app.connections import store

    ws = store.workspace_row(db)
    zone_before, ws.timezone = ws.timezone, "Asia/Kolkata"   # this workspace runs on India time (test data)
    db.commit()
    # 09:30 in that zone on a day with no run of it (the test database has none from that morning).
    now = datetime(2030, 1, 15, 4, 0)
    try:
        assert alerts.check_missed_sync(db, now)
        assert "Code and branches did not run" in webhook[0] and "15 Jan 2030, 08:00" in webhook[0]
        assert not alerts.check_missed_sync(db, now + timedelta(minutes=10))   # once per due time
        alerts._missed_sent.clear()                                                  # a restart: memory is gone
        assert not alerts.check_missed_sync(db, now + timedelta(minutes=20))   # the claimed marker remembers it
        early = datetime(2030, 1, 16, 2, 50)                                           # 08:20 IST: still within the grace
        assert not alerts.check_missed_sync(db, early)
    finally:
        config.enabled, config.schedule_enabled, config.schedule = before
        store.workspace_row(db).timezone = zone_before
        db.commit(); db.close()


def test_a_sync_component_that_ran_is_not_reported(webhook):
    db = SessionLocal()
    config = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "codebase").one()
    before = (config.enabled, config.schedule_enabled, config.schedule)
    config.enabled, config.schedule_enabled, config.schedule = True, True, "0 8 * * *"
    db.commit()
    ran = _run(pipeline_id="codebase", status="completed", created_at=datetime(2030, 2, 1, 2, 31))  # 08:01 IST
    try:
        assert not alerts.check_missed_sync(db, datetime(2030, 2, 1, 5, 0)) and webhook == []
    finally:
        _cleanup(ran)
        config.enabled, config.schedule_enabled, config.schedule = before
        db.commit(); db.close()


def test_alert_test_command_reports_without_printing_the_url(monkeypatch, capsys):
    from app import cli

    # cli.main sets up console logging on the captured stream; keep that out of later tests.
    monkeypatch.setattr("app.logging_setup.configure_logging", lambda: None)
    monkeypatch.setattr(settings._base, "alert_webhook_url", URL)
    monkeypatch.setattr(alerts, "send", lambda text: True)
    with pytest.raises(SystemExit) as done:
        cli.main(["alert-test"])
    out = capsys.readouterr().out
    assert done.value.code == 0 and '"sent"' in out and "zapikey" not in out
    monkeypatch.setattr(settings._base, "alert_webhook_url", "")
    with pytest.raises(SystemExit) as done:
        cli.main(["alert-test"])
    assert done.value.code == 2


def _codebase_schedule(db, schedule="0 8 * * *", updated_at=None):
    config = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "codebase").one()
    before = (config.enabled, config.schedule_enabled, config.schedule, config.updated_at)
    config.enabled, config.schedule_enabled, config.schedule = True, True, schedule
    db.commit()
    if updated_at is not None:
        db.query(PipelineConfig).filter(PipelineConfig.id == config.id).update({"updated_at": updated_at}); db.commit()
    return config, before


def _restore(db, config, before):
    config.enabled, config.schedule_enabled, config.schedule, config.updated_at = before
    db.commit()


def test_a_schedule_set_after_its_due_time_was_not_missed(webhook):
    """Dev, 2026-11-20: the component schedules were created at 10:27 by a migration; their 08:00 slot never existed."""
    db = SessionLocal()
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 3, 1, 4, 57))   # set at 10:27 IST, after 08:00 IST
    try:
        assert not alerts.check_missed_sync(db, datetime(2030, 3, 1, 5, 30)) and webhook == []
    finally:
        _restore(db, config, before); db.close()


def test_a_sync_everything_run_counts_for_each_component(webhook):
    db = SessionLocal()
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 1, 1))
    ran = _run(pipeline_id="daily-sync", status="completed", created_at=datetime(2030, 3, 2, 2, 30))
    try:
        assert not alerts.check_missed_sync(db, datetime(2030, 3, 2, 5, 0)) and webhook == []
    finally:
        _cleanup(ran); _restore(db, config, before); db.close()


def test_an_old_miss_is_not_reported_after_a_restart_later_in_the_day(webhook):
    db = SessionLocal()
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 1, 1))
    try:
        assert not alerts.check_missed_sync(db, datetime(2030, 3, 3, 20, 0)) and webhook == []   # 12 hours after its 08:00 slot
    finally:
        _restore(db, config, before); db.close()



# --- Sync everything's job list (tests/test_sync_jobs.py) ----------------------------------------------------------

DUE = datetime(2030, 3, 10, 8, 0)          # 08:00 in the workspace zone (UTC here)
CHECK = datetime(2030, 3, 10, 9, 30)


@pytest.fixture
def utc_workspace():
    from app.connections import store

    db = SessionLocal()
    ws = store.workspace_row(db)
    zone, ws.timezone = ws.timezone, "UTC"
    db.commit()
    yield db
    store.workspace_row(db).timezone = zone
    db.commit()
    db.close()


def _add_run(db, **fields) -> int:
    row = Run(kind=fields.pop("kind", f"probe-{uuid.uuid4().hex[:6]}"), task="", steps={}, params={},
              **{"status": "completed", "result": {}, **fields})
    db.add(row); db.commit()
    return row.id


def test_a_sync_everything_run_without_the_component_does_not_cover_its_miss(webhook, utc_workspace):
    db = utc_workspace
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 1, 1))
    ran = _add_run(db, pipeline_id="daily-sync", created_at=DUE - timedelta(minutes=5), result={"sync_jobs": ["market-watch"]})
    try:
        assert alerts.check_missed_sync(db, CHECK) and "Code and branches did not run" in webhook[0]
    finally:
        _cleanup(ran); _restore(db, config, before)


def test_a_sync_everything_run_with_the_component_covers_it(webhook, utc_workspace):
    db = utc_workspace
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 1, 1))
    ran = _add_run(db, pipeline_id="daily-sync", created_at=DUE - timedelta(minutes=5), result={"sync_jobs": ["codebase", "market-watch"]})
    try:
        assert not alerts.check_missed_sync(db, CHECK) and webhook == []
    finally:
        _cleanup(ran); _restore(db, config, before)


def test_a_run_still_going_at_its_due_time_is_not_a_miss(webhook, utc_workspace):
    """The scheduler starts nothing while a run of that kind is active (a Sync everything may have started it)."""
    db = utc_workspace
    config, before = _codebase_schedule(db, updated_at=datetime(2030, 1, 1))
    busy = _add_run(db, pipeline_id="codebase", status="running", created_at=DUE - timedelta(minutes=20))
    stale = None
    try:
        assert not alerts.check_missed_sync(db, CHECK) and webhook == []
        _cleanup(busy); busy = None
        # A run stuck since long before the window does not hide a miss.
        stale = _add_run(db, pipeline_id="codebase", status="running", created_at=DUE - timedelta(hours=9))
        assert alerts.check_missed_sync(db, CHECK)
    finally:
        _cleanup(*[r for r in (busy, stale) if r]); _restore(db, config, before)


def test_a_sales_pipeline_is_not_watched_while_the_sales_section_is_off(webhook, utc_workspace, monkeypatch):
    db = utc_workspace
    monkeypatch.setattr(settings._base, "alert_pipelines", "sales-sync")
    monkeypatch.setattr("app.sales_mode.is_on", lambda db: False)
    config = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "sales-sync").one()
    before = (config.enabled, config.schedule_enabled, config.schedule, config.updated_at)
    config.enabled, config.schedule_enabled, config.schedule = True, True, "0 8 * * *"
    db.commit()
    db.query(PipelineConfig).filter(PipelineConfig.id == config.id).update({"updated_at": datetime(2030, 1, 1)}); db.commit()
    try:
        assert not alerts.check_missed_sync(db, CHECK) and webhook == []
        monkeypatch.setattr("app.sales_mode.is_on", lambda db: True)      # shown: a real miss is reported
        assert alerts.check_missed_sync(db, CHECK) and "Sales sync did not run" in webhook[0]
    finally:
        config.enabled, config.schedule_enabled, config.schedule, config.updated_at = before
        db.commit()
