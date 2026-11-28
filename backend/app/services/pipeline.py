from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import os
import threading
import time

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.cliq import CliqClient
from app.config import settings
from app.errors import error_detail
from app.models import Run, Standup
from app.services.evaluate import evaluate_standup
from app.models import CliqMessage, JiraIssue
from app.services.filter import classify_message
from app.services.ingest import ingest_cliq, ingest_jira
from app.services.intelligence import build_insights, correlate, detect_changes
from app.services.standup import generate_standup
from app.services.time_window import briefing_window, tz

log = logging.getLogger(__name__)


BRIEFING_KIND = "briefing-run"


def briefing_kind() -> str:
    """Each member's briefing is their own run (`briefing-run:u<id>`), so members never wait on each other."""
    from app import context

    uid = getattr(context.current(), "user_id", None)
    if not uid:
        raise RuntimeError("A briefing is built for a signed-in member, from their own Jira and Cliq.")
    return f"{BRIEFING_KIND}:u{uid}"
# A running briefing renews its lease every jobs.HEARTBEAT_SECONDS (30 s). A lease that has expired
# means the process went away (crash, deploy): the reaper or the next start fails that run.
BRIEFING_LEASE = timedelta(seconds=120)
STALE_BRIEFING = "This briefing stopped (its process went away); a new one was started."
COUNTS = ("jira_count", "cliq_count", "relevant_cliq_count", "change_count", "insight_count")


@dataclass
class BriefingRun:
    """One briefing pipeline run, stored as a `runs` row (kind briefing-run); window and counts are in its result."""

    id: int
    status: str
    error: str
    window_start: datetime | None
    window_end: datetime | None
    jira_count: int = 0
    cliq_count: int = 0
    relevant_cliq_count: int = 0
    change_count: int = 0
    insight_count: int = 0

    @classmethod
    def of(cls, row: Run) -> "BriefingRun":
        result = row.result or {}

        def when(key):
            try:
                return datetime.fromisoformat(result[key]) if result.get(key) else None
            except ValueError:
                return None

        return cls(row.id, row.status, row.error or "", when("window_start"), when("window_end"),
                   **{key: int(result.get(key) or 0) for key in COUNTS})


def latest_briefing(db: Session, status: str | None = None) -> BriefingRun | None:
    try:
        kind = briefing_kind()
    except RuntimeError:
        return None
    query = db.query(Run).filter(Run.kind == kind)
    if status:
        query = query.filter(Run.status == status)
    row = query.order_by(Run.id.desc()).first()
    return BriefingRun.of(row) if row else None


def run_pipeline(db: Session, trigger: str = "manual", ingest: bool = True) -> BriefingRun:
    from app import context
    from app.services import jobs

    kind = briefing_kind()
    existing = db.query(Run).filter(Run.kind == kind, Run.status == "running").order_by(Run.id.desc()).first()
    # Alive = its heartbeat still renews the lease, however long it has been running (LLM steps take minutes).
    if existing and existing.lease_expires_at and existing.lease_expires_at > datetime.utcnow():
        return _wait_for_run(db, existing.id)
    if existing:
        existing.status = "failed"
        existing.error = existing.error or STALE_BRIEFING
        existing.finished_at = datetime.utcnow()
        existing.lease_owner = ""
        existing.lease_expires_at = None
        db.commit()

    window = briefing_window()
    window_start, window_end = window.as_naive()
    now = datetime.utcnow()
    run = Run(kind=kind, task="", trigger=trigger, status="running", started_by=trigger, attempts=1,
              started_at=now, lease_owner=jobs.WORKER_ID, lease_expires_at=now + BRIEFING_LEASE, heartbeat_at=now,
              worker_pid=os.getpid(), result={"window_start": window_start.isoformat(), "window_end": window_end.isoformat()})
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        # Another briefing started at the same moment (one active run per kind): wait for it.
        db.rollback()
        other = db.query(Run).filter(Run.kind == kind, Run.status == "running").order_by(Run.id.desc()).first()
        if other is None:
            raise
        return _wait_for_run(db, other.id)
    db.refresh(run)
    # Same heartbeat as worker runs: renews the lease (owner jobs.WORKER_ID) until the briefing ends.
    stop = threading.Event()
    context.spawn(jobs._heartbeat, run.id, stop, threading.Event(), name=f"briefing-{run.id}-heartbeat")
    try:
        cliq_error = ""
        if ingest:
            jira_count = ingest_jira(db, window_start)
            db.commit()
            cliq_count, relevant_count, cliq_error = ingest_cliq(db, window_start, window_end)
            db.commit()
        else:
            from app.repositories.issues import list_active

            jira_count = len(list_active(db))
            cliq_count = db.query(CliqMessage).count()
            relevant_count = 0
        relevant_count = refresh_message_metadata(db)
        db.commit()
        change_count = detect_changes(db, window_start, window_end)
        db.commit()
        correlate(db, window_start, window_end)
        db.commit()
        insights = build_insights(db, run.id, window_start, window_end)
        db.commit()
        standup = generate_standup(db, run.id, window_start, window_end, insights, period=window.period, headline=window.headline)
        try:
            evaluate_standup(db, standup, insights)
        except Exception:
            log.exception("standup evaluation failed; keeping ingest")
        run.result = {**(run.result or {}), "jira_count": jira_count, "cliq_count": cliq_count, "relevant_cliq_count": relevant_count,
                      "change_count": change_count, "insight_count": len(insights)}
        run.status = "completed"
        run.error = f"cliq: {cliq_error}" if cliq_error else ""
        run.finished_at = datetime.utcnow()
        db.commit()
    except Exception as exc:
        run.status = "failed"
        run.error = error_detail(exc, 2000)
        run.finished_at = datetime.utcnow()
        db.commit()
        raise
    finally:
        stop.set()
    db.refresh(run)
    return BriefingRun.of(run)


def _wait_for_run(db: Session, run_id: int, timeout: int = 150) -> BriefingRun:
    deadline = time.time() + timeout
    while time.time() < deadline:
        db.expire_all()
        run = db.query(Run).filter(Run.id == run_id).one()
        if run.status != "running":
            return BriefingRun.of(run)
        time.sleep(1)
    raise RuntimeError("Another refresh is still running. Wait a few seconds and click Refresh again.")


def refresh_message_metadata(db: Session) -> int:
    relevant = 0
    for message in db.query(CliqMessage).all():
        relevance = classify_message(message.message, message.chat_name, sender_id=message.sender_id, sender=message.sender)
        message.relevant = relevance["relevant"]
        message.relevance_reasons = relevance["reasons"]
        message.ticket_keys = relevance["ticket_keys"]
        if message.relevant:
            relevant += 1
    db.commit()
    return relevant


def email_standup(db: Session, standup: Standup | None = None, *, nudge: bool = False) -> dict:
    from app.services.mail import send_text_email, smtp_ready

    if standup is None:
        standup = db.query(Standup).order_by(Standup.id.desc()).first()
    if standup is None:
        return {"ok": False, "error": "No standup to email"}
    if not smtp_ready():
        return {"ok": False, "error": "Connect your email (SMTP) first"}
    # From your own mailbox, to you (Settings → Your briefing can name another address).
    to = (settings.briefing_email_to or settings.smtp_from or settings.smtp_user or "").strip()
    if not to:
        return {"ok": False, "error": "No standup email recipient"}
    if nudge:
        subject = "Standup ready in 5 minutes"
        body = (
            f"The 09:00 standup job ({tz().key}) is about to run.\n\n"
            f"Last briefing ({standup.window_end}):\n\n"
            f"{standup.raw_markdown or '(empty)'}"
        )
    else:
        subject = "Today's standup"
        body = standup.raw_markdown or ""
        if not standup.llm_used:
            body = "Standup built from rules — LLM was unavailable.\n\n" + body
    try:
        send_text_email(to=to, subject=subject, body=body)
        return {"ok": True, "emailed_to": to}
    except Exception as exc:
        log.warning("Standup %s email failed: %s", standup.id, error_detail(exc))
        return {"ok": False, "error": error_detail(exc, 400)}


def deliver_standup(db: Session, standup: Standup | None = None, *, email: bool = True) -> dict:
    if standup is None:
        standup = db.query(Standup).order_by(Standup.id.desc()).first()
    if standup is None:
        return {"ok": False, "error": "No standup to deliver"}
    mailed = email_standup(db, standup) if email else {"ok": False, "error": "Email delivery is off"}
    client = CliqClient()
    if not client.configured:
        standup.delivery_status = "skipped_unconfigured" if not mailed.get("ok") else "emailed"
        db.commit()
        return {"ok": mailed.get("ok"), "error": mailed.get("error") or "Cliq is not configured", "email": mailed}
    text = standup.raw_markdown
    try:
        if settings.cliq_pm_chat_id:
            client.send_message(settings.cliq_pm_chat_id, text)
        elif settings.cliq_pm_email:
            client.send_to_email(settings.cliq_pm_email, text)
        else:
            standup.delivery_status = "emailed" if mailed.get("ok") else "skipped_no_recipient"
            db.commit()
            return {"ok": mailed.get("ok"), "error": mailed.get("error") or "Set CLIQ_PM_CHAT_ID or CLIQ_PM_EMAIL", "email": mailed}
        standup.delivered_at = datetime.utcnow()
        standup.delivery_status = "sent"
        db.commit()
        return {"ok": True, "standup_id": standup.id, "email": mailed}
    except Exception as exc:
        log.warning("Standup %s Cliq delivery failed: %s", standup.id, error_detail(exc))
        standup.delivery_status = "failed"
        db.commit()
        return {"ok": False, "error": error_detail(exc, 800), "email": mailed}
