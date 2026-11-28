"""Pipeline failures (app/failures.py, docs/pipeline-failures.md): people see a short polished message, the team gets
the raw error (runs.diagnostics and the chat alert)."""

import errno
from datetime import datetime, timedelta

import httpx
import pytest

from app import failures
from app.config import settings
from app.database import SessionLocal
from app.failures import PLATFORM_MESSAGE, classify
from app.models import Run
from app.pipelines.tasks import TASKS
from app.services import alerts, jobs


def _http_error(status: int, host: str, body: str = "") -> httpx.HTTPStatusError:
    request = httpx.Request("POST", f"https://{host}/v1/chat/completions")
    return httpx.HTTPStatusError("boom", request=request, response=httpx.Response(status, request=request, text=body))


def _raise_from(outer: Exception, cause: Exception) -> Exception:
    try:
        try:
            raise cause
        except Exception as inner:
            raise outer from inner
    except Exception as exc:
        return exc


# --- classification --------------------------------------------------------------------------------------------

def test_setup_problems_say_what_to_fix_and_link_to_it():
    from app.clients.llm import AiNotConfigured

    assert classify(AiNotConfigured("no models")).category == "setup"
    key = classify(_http_error(401, "api.openai.com"))
    assert (key.category, key.code, key.action_href) == ("setup", "key_rejected", failures.AI_MODELS)
    credit = classify(_http_error(429, "api.anthropic.com", '{"error": "insufficient_quota"}'))
    assert credit.code == "no_credit" and credit.category == "setup"
    custom = classify(failures.SetupRequired("Connect HubSpot first.", code="hubspot", action_label="Open HubSpot",
                                             action_href="/settings/connections?provider=hubspot"))
    assert custom.message == "Connect HubSpot first." and custom.action_label == "Open HubSpot"


def test_outside_services_are_retryable_and_name_the_service():
    busy = classify(_http_error(503, "api.openai.com"))
    assert busy.category == "service" and busy.retryable and "OpenAI" in busy.message
    timeout = classify(httpx.ReadTimeout("read timed out", request=httpx.Request("GET", "https://api.cartesia.ai/x")))
    assert timeout.category == "service" and timeout.retryable


def test_a_wrapped_ai_error_is_judged_by_its_cause():
    from app.clients.llm import LLMJsonError

    wrapped = _raise_from(LLMJsonError("final failure"), _http_error(404, "api.openai.com", '{"error": "model not found"}'))
    found = classify(wrapped)
    assert found.code == "model_unavailable" and found.action_href == failures.AI_MODELS
    text_only = classify(LLMJsonError("Client error '403 Forbidden' for url 'https://api.openai.com/v1/chat/completions'"))
    assert text_only.code == "key_rejected"


def test_our_own_errors_get_the_apology_and_keep_the_detail_for_the_team():
    found = classify(KeyError("feature_id"))
    assert (found.category, found.message) == ("platform", PLATFORM_MESSAGE)
    assert found.detail == "KeyError: 'feature_id'" and "detail" not in found.public()
    disk = classify(OSError(errno.ENOSPC, "No space left on device"))
    assert disk.code == "disk_full" and disk.category == "platform"


def test_google_access_and_credentials_are_setup():
    from googleapiclient.errors import HttpError
    from httplib2 import Response

    assert classify(HttpError(Response({"status": 403}), b"{}")).code == "google_access"
    assert classify(HttpError(Response({"status": 503}), b"{}")).retryable
    assert classify(RuntimeError("invalid_grant: account not found")).code == "google_credentials"


def test_a_broken_matcher_never_hides_the_error(monkeypatch):
    def broken(exc):
        raise ZeroDivisionError
    monkeypatch.setattr(failures, "MATCHERS", [broken, *failures.MATCHERS])
    assert classify(_http_error(401, "api.openai.com")).code == "key_rejected"


# --- incidents, sanitizing and the guard ------------------------------------------------------------------------

def test_capture_keeps_redacted_incidents_with_a_trace_for_our_bugs():
    token = failures.start_incidents()
    try:
        try:
            raise RuntimeError("POST https://user:s3cret@api.example.com failed")
        except RuntimeError as exc:
            failures.capture(exc, where="step x")
        failures.capture(_http_error(401, "api.openai.com"), where="step y")
    finally:
        found = failures.stop_incidents(token)
    bug, setup = found
    assert bug["category"] == "platform" and bug["where"] == "step x" and "Traceback" in bug["trace"]
    assert "s3cret" not in bug["detail"] and "s3cret" not in bug["trace"]
    assert setup["category"] == "setup" and setup["trace"] == ""
    assert failures.incidents() == []


def test_sanitize_replaces_error_dumps_and_keeps_plain_messages():
    assert failures.sanitize("Connect Google Drive first.") == "Connect Google Drive first."
    assert failures.sanitize("Traceback (most recent call last): ...") == PLATFORM_MESSAGE
    assert failures.sanitize("KeyError: 'x' in /srv/app/x.py") == PLATFORM_MESSAGE
    payload = failures.sanitize_payload({"repo": {"codebase": {"error": "OSError: [Errno 2] /tmp/x", "count": 3}}})
    assert payload == {"repo": {"codebase": {"error": PLATFORM_MESSAGE, "count": 3}}}


def test_the_guard_keeps_raw_text_out_of_error_columns_and_with_the_run():
    db = SessionLocal()
    try:
        row = Run(kind="probe", task="", status="failed", steps={"a": {"error": "ValueError: bad /srv/x"}}, result={},
                  error="psycopg.errors.UniqueViolation: duplicate key")
        db.add(row); db.commit(); db.refresh(row)
        assert row.error == PLATFORM_MESSAGE and row.steps["a"]["error"] == PLATFORM_MESSAGE
        assert any("UniqueViolation" in item["detail"] for item in row.diagnostics)
    finally:
        db.query(Run).filter(Run.kind == "probe").delete(); db.commit(); db.close()


# --- runs --------------------------------------------------------------------------------------------------------

def _leased_run(task: str, kind: str = "") -> int:
    db = SessionLocal()
    row = Run(kind=kind or task, task=task, status="running", lease_owner=jobs.WORKER_ID, steps={}, result={}, attempts=1, max_attempts=1,
              lease_expires_at=datetime.utcnow() + timedelta(minutes=5))
    db.add(row); db.commit(); run_id = row.id; db.close()
    return run_id


def _row(run_id: int) -> Run:
    db = SessionLocal()
    try:
        row = db.get(Run, run_id)
        db.expunge(row)
        return row
    finally:
        db.close()


def _drop(run_id: int) -> None:
    db = SessionLocal(); db.query(Run).filter(Run.id == run_id).delete(); db.commit(); db.close()


def test_an_outside_service_failure_is_retried_and_a_setup_failure_is_not(monkeypatch):
    monkeypatch.setitem(TASKS, "probe_task", lambda db, set_step, params: None)
    busy = _leased_run("probe_task", "probe-busy")
    setup = _leased_run("probe_task", "probe-setup")
    try:
        jobs.execute(busy, lambda s, step: (_ for _ in ()).throw(_http_error(503, "api.openai.com")))
        row = _row(busy)
        assert row.status == "queued" and row.max_attempts == jobs.RETRYABLE_ATTEMPTS and "OpenAI" in row.error
        jobs.execute(setup, lambda s, step: (_ for _ in ()).throw(_http_error(401, "api.openai.com")))
        row = _row(setup)
        assert row.status == "failed" and row.result["failure"]["code"] == "key_rejected"
        assert row.result["failure"]["action_href"] == failures.AI_MODELS and "detail" not in row.result["failure"]
        assert row.diagnostics and row.diagnostics[-1]["code"] == "key_rejected"
    finally:
        _drop(busy); _drop(setup)


def test_a_bug_shows_the_apology_and_keeps_the_raw_error_for_the_team():
    run_id = _leased_run("probe")
    try:
        def boom(session, set_step):
            set_step("first", {"status": "done", "error": "KeyError: 'x' at /srv/app/y.py"})
            raise KeyError("feature_id")
        jobs.execute(run_id, boom)
        row = _row(run_id)
        assert row.status == "failed" and row.error == PLATFORM_MESSAGE
        assert row.steps["first"]["error"] == PLATFORM_MESSAGE
        assert any("feature_id" in item["detail"] for item in row.diagnostics)
        logs = [{"level": "error", "message": "KeyError: 'feature_id'"}, {"level": "info", "message": "Started"}]
        row.logs = logs
        hidden = jobs.run_detail(row)["logs"]
        assert hidden[0]["message"] == jobs.HIDDEN_LOG and hidden[1]["message"] == "Started"
        assert jobs.run_detail(row, staff=True)["logs"][0]["message"] == "KeyError: 'feature_id'"
        assert "diagnostics" not in jobs.run_detail(row, staff=True)
    finally:
        _drop(run_id)


# --- the team's alert --------------------------------------------------------------------------------------------

@pytest.fixture
def webhook(monkeypatch):
    monkeypatch.setattr(settings._base, "alert_webhook_url", "https://cliq.example.com/hook?zapikey=test-only")
    monkeypatch.setattr(settings._base, "alert_pipelines", "daily-sync")
    monkeypatch.setattr(settings._base, "alert_cooldown_minutes", 0)
    alerts._last_sent.clear()
    sent = []
    monkeypatch.setattr(alerts, "_deliver", lambda text, background: sent.append(text))
    return sent


def test_the_alert_carries_the_cause_and_the_raw_error(webhook):
    run_id = _leased_run("probe")
    try:
        jobs.execute(run_id, lambda s, step: (_ for _ in ()).throw(KeyError("feature_id")))
        assert len(webhook) == 1   # a bug is reported for any pipeline, watched or not
        text = webhook[0]
        assert "Our side" in text and f"Shown to people: {PLATFORM_MESSAGE}" in text
        assert "KeyError: 'feature_id'" in text and "```" in text and "zapikey" not in text
    finally:
        _drop(run_id)


def test_a_customer_setup_failure_of_an_unwatched_pipeline_sends_nothing(webhook):
    run_id = _leased_run("probe")
    try:
        jobs.execute(run_id, lambda s, step: (_ for _ in ()).throw(_http_error(401, "api.openai.com")))
        assert webhook == []
    finally:
        _drop(run_id)


def test_a_completed_run_with_a_bug_inside_is_reported(webhook):
    run_id = _leased_run("probe")
    try:
        def partly(session, set_step):
            try:
                raise KeyError("evidence_path")
            except KeyError as exc:
                failures.capture(exc, where="campaign 7")
            return {"ok": True}
        jobs.execute(run_id, partly)
        assert _row(run_id).status == "completed"
        assert len(webhook) == 1 and "completed with problems" in webhook[0] and "campaign 7" in webhook[0]
    finally:
        _drop(run_id)

