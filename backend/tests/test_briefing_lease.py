"""A running briefing is replaced only when its heartbeat stopped, never because it is slow."""

import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.database import SessionLocal
from app.models import Run
from app.services import jobs, pipeline


@pytest.fixture
def db():
    session = SessionLocal()
    kind = pipeline.briefing_kind()
    session.query(Run).filter(Run.kind == kind).delete()
    session.commit()
    yield session
    session.query(Run).filter(Run.kind == kind).delete()
    session.commit()
    session.close()


@pytest.fixture
def quick_steps(monkeypatch):
    """Replace the slow ingest/LLM steps; `pause` makes the insight step take that long."""
    state = SimpleNamespace(pause=0.0)

    def insights(db, run_id, start, end):
        time.sleep(state.pause)
        return []

    monkeypatch.setattr(pipeline, "refresh_message_metadata", lambda db: 0)
    monkeypatch.setattr(pipeline, "detect_changes", lambda db, start, end: 0)
    monkeypatch.setattr(pipeline, "correlate", lambda db, start, end: None)
    monkeypatch.setattr(pipeline, "build_insights", insights)
    monkeypatch.setattr(pipeline, "generate_standup", lambda *a, **k: SimpleNamespace(id=1))
    monkeypatch.setattr(pipeline, "evaluate_standup", lambda *a: None)
    return state


def _running(db, *, started_ago, lease_in):
    now = datetime.utcnow()
    row = Run(kind=pipeline.briefing_kind(), task="", status="running", started_at=now - started_ago,
              lease_owner="other", lease_expires_at=now + lease_in, result={})
    db.add(row)
    db.commit()
    return row


def test_a_slow_briefing_with_a_live_lease_is_not_replaced(db, monkeypatch):
    live = _running(db, started_ago=timedelta(minutes=10), lease_in=timedelta(seconds=60))
    waited = []
    monkeypatch.setattr(pipeline, "_wait_for_run", lambda db, run_id: waited.append(run_id) or "waited")
    assert pipeline.run_pipeline(db, ingest=False) == "waited"
    db.refresh(live)
    assert waited == [live.id] and live.status == "running"
    assert db.query(Run).filter(Run.kind == pipeline.briefing_kind()).count() == 1


def test_a_briefing_whose_lease_expired_is_failed_and_replaced(db, quick_steps):
    dead = _running(db, started_ago=timedelta(seconds=30), lease_in=timedelta(seconds=-1))
    result = pipeline.run_pipeline(db, ingest=False)
    db.refresh(dead)
    assert dead.status == "failed" and dead.error == pipeline.STALE_BRIEFING
    assert result.status == "completed" and result.id != dead.id


def test_a_running_briefing_renews_its_lease(db, quick_steps, monkeypatch):
    monkeypatch.setattr(jobs, "HEARTBEAT_SECONDS", 0.05)
    quick_steps.pause = 0.6
    seen = {}

    def insights(db_, run_id, start, end):
        first = db_.get(Run, run_id).lease_expires_at
        time.sleep(quick_steps.pause)
        check = SessionLocal()
        try:
            seen["before"], seen["after"] = first, check.get(Run, run_id).lease_expires_at
        finally:
            check.close()
        return []

    monkeypatch.setattr(pipeline, "build_insights", insights)
    result = pipeline.run_pipeline(db, ingest=False)
    assert result.status == "completed"
    assert seen["after"] > seen["before"]
