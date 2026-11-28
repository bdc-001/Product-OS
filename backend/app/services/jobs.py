"""Runs: leased, heartbeated executions of pipeline tasks.

Two ways to start work:

* `enqueue(db, "refresh")` with a registered task name (see `app.pipelines.tasks`). The run is
  queued in the database and any worker process claims it, so it survives deploys and scales out.
* `enqueue(db, "artifact", work)` with a closure. It runs in this process (the closure cannot be
  serialized) but still holds a lease, so a crash or deploy marks it failed instead of leaving it
  "running" forever.

A run's lease is extended by a heartbeat while it executes. When a lease expires the run is
retried (named tasks with attempts left) or failed with `ORPHAN_ERROR`.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import traceback
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Any, Callable

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app import context
from app.errors import error_detail
from app.database import SessionLocal, engine
from app.models import Run

log = logging.getLogger(__name__)

ORPHAN_ERROR = "This run stopped because its worker went away (restart or deploy). Retrying is safe."
CANCELLED = "Cancelled"
LATE_CANCEL = "Cancel was requested after the last step; the run had already finished."
ACTIVE = ("queued", "running")
LEASE_SECONDS = 120
HEARTBEAT_SECONDS = 30
STALE_QUEUED = timedelta(hours=6)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
MAX_LOG_LINES = 400

StepFn = Callable[[str, dict], None]


class RunCancelled(BaseException):
    """Raised by `set_step` once a cancel is requested.

    A BaseException, like asyncio.CancelledError: task code is full of `except Exception` blocks that
    record a failed step and carry on (Daily sync's step reporting, discovery's per-window loops), and
    those swallowed the cancel, so a cancelled run kept going and never ended as cancelled.
    """


def worker_pid() -> int:
    return os.getpid()


def _now() -> datetime:
    return datetime.utcnow()


def ordered_steps(steps: dict | None) -> dict:
    """Steps in the order they started (their stored `seq`, which is dropped), whatever order the
    database returns keys in."""
    items = sorted((steps or {}).items(), key=lambda kv: kv[1].get("seq", 10**6) if isinstance(kv[1], dict) else 10**6)
    return {name: ({k: v for k, v in step.items() if k != "seq"} if isinstance(step, dict) else step) for name, step in items}


def job_out(row: Run | None) -> dict | None:
    if not row:
        return None
    duration = None
    if row.started_at:
        duration = int(((row.finished_at or _now()) - row.started_at).total_seconds())
    return {
        "id": row.id,
        "kind": row.kind,
        "pipeline_id": row.pipeline_id or "",
        "task": row.task or "",
        "status": row.status,
        "trigger": row.trigger or "manual",
        "started_by": row.started_by or "",
        "params": row.params or {},
        "steps": ordered_steps(row.steps),
        "result": row.result or {},
        "error": row.error or "",
        "attempts": row.attempts or 0,
        "cancel_requested": bool(row.cancel_requested),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "duration_s": duration,
    }


HIDDEN_LOG = "A problem was recorded here. The team has the details."


def run_detail(row: Run, *, staff: bool = False) -> dict:
    """The run with its log. Raw error lines and tracebacks are for Loop staff (`staff`) only; others see that a
    problem was recorded (app/failures.py)."""
    logs = list(row.logs or [])[-MAX_LOG_LINES:]
    if not staff:
        from app.failures import is_raw

        logs = [line if not isinstance(line, dict) or (line.get("level") not in ("error", "critical", "warning") and not is_raw(str(line.get("message") or "")))
                else {**{k: v for k, v in line.items() if k not in ("message", "trace", "exc")}, "message": HIDDEN_LOG}
                for line in logs]
    return {**job_out(row), "logs": logs, "cost": row.cost or {}}


# Per-run log capture: records emitted while a run's context is active land in `runs.logs`.

_LOG_BUFFERS: dict[int, deque] = defaultdict(lambda: deque(maxlen=MAX_LOG_LINES))
TRACE_CHARS = 3000
TRACE_FRAMES = 4
TRACE_ERROR_CHARS = 600
_LOG_GUARD = threading.Lock()


def _trace_tail(exc_info) -> str:
    """The last frames and the error line of a traceback, so a run's log shows the cause.

    The error line comes last and its message is shortened first, so a huge exception message
    can never push the error type out of the TRACE_CHARS budget.
    """
    exc_type, exc, tb = exc_info
    error = f"{getattr(exc_type, '__name__', 'Error')}: {error_detail(exc, TRACE_ERROR_CHARS)}"[:TRACE_ERROR_CHARS]
    frames = "".join(traceback.format_tb(tb)[-TRACE_FRAMES:]) if tb else ""
    room = TRACE_CHARS - len(error)
    return (frames[-room:] if room > 0 else "") + error


class RunLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        ctx = context.current()
        if ctx is None or not ctx.run_id:
            return
        try:
            message = record.getMessage()[:1000]
            if record.exc_info:
                message += "\n" + _trace_tail(record.exc_info)
            line = {"at": datetime.utcfromtimestamp(record.created).isoformat(timespec="seconds"), "level": record.levelname.lower(), "message": message}
        except Exception:
            return
        with _LOG_GUARD:
            _LOG_BUFFERS[ctx.run_id].append(line)


_handler = RunLogHandler(level=logging.INFO)
if not any(isinstance(h, RunLogHandler) for h in logging.getLogger().handlers):
    logging.getLogger().addHandler(_handler)
    if logging.getLogger().level > logging.INFO or logging.getLogger().level == logging.NOTSET:
        logging.getLogger().setLevel(logging.INFO)


def _drain_logs(run_id: int) -> list[dict]:
    with _LOG_GUARD:
        buffer = _LOG_BUFFERS.pop(run_id, None)
    return list(buffer or [])


def _flush_logs(job: Run) -> None:
    fresh = _drain_logs(job.id)
    if fresh:
        job.logs = (list(job.logs or []) + fresh)[-MAX_LOG_LINES:]
        flag_modified(job, "logs")


# Lease bookkeeping


def _take_lease(row: Run) -> None:
    now = _now()
    row.lease_owner = WORKER_ID
    row.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    row.heartbeat_at = now
    row.worker_pid = os.getpid()


def _alert_failed(run_id: int) -> None:
    """Report a failed run to the alert webhook (services/alerts.py). Never raises into the caller."""
    try:
        from app.services.alerts import run_failed

        run_failed(run_id)
    except Exception:
        log.exception("failure alert for run %s was not sent", run_id)


def _alert_problems(run_id: int) -> None:
    """Report a completed run in which a bug on our side failed a part (services/alerts.py). Never raises."""
    try:
        from app.services.alerts import run_incidents

        run_incidents(run_id)
    except Exception:
        log.exception("problem alert for run %s was not sent", run_id)


def _fail(row: Run, error: str) -> None:
    row.status = "failed"
    row.error = (error or ORPHAN_ERROR)[:800]
    row.finished_at = _now()
    row.lease_owner = ""
    row.lease_expires_at = None


def _requeue(row: Run, delay_seconds: int = 0) -> None:
    row.status = "queued"
    row.lease_owner = ""
    row.lease_expires_at = _now() + timedelta(seconds=delay_seconds) if delay_seconds else None


def _is_orphan(row: Run, now: datetime) -> bool:
    if row.status == "running":
        if row.lease_expires_at is None:
            # Rows from before leases: owned by a process id.
            return int(row.worker_pid or 0) != os.getpid()
        return row.lease_expires_at < now
    if row.status == "queued":
        if row.lease_owner:
            return bool(row.lease_expires_at and row.lease_expires_at < now)
        return bool(row.created_at and row.created_at < now - STALE_QUEUED)
    return False


def reap_orphaned_jobs(db: Session, kind: str | None = None) -> int:
    """Retry or fail runs whose lease expired (crash, deploy, `--reload`)."""
    from app.pipelines.tasks import TASKS

    query = db.query(Run).filter(Run.status.in_(ACTIVE))
    if kind:
        query = query.filter(Run.kind == kind)
    now = _now()
    n = 0
    failed: list[int] = []
    for row in query.all():
        if not _is_orphan(row, now):
            continue
        if row.status == "running" and row.task in TASKS and (row.attempts or 0) < (row.max_attempts or 1):
            _requeue(row, delay_seconds=30 * (row.attempts or 1))
        else:
            _fail(row, ORPHAN_ERROR)
            failed.append(row.id)
        n += 1
    if n:
        db.commit()
        log.warning("reaped %s orphaned run(s)", n)
        for run_id in failed:
            _alert_failed(run_id)
    return n


def get_job(db: Session, job_id: int) -> Run | None:
    row = db.query(Run).filter(Run.id == job_id).one_or_none()
    if row is not None and row.status in ACTIVE and _is_orphan(row, _now()):
        reap_orphaned_jobs(db, row.kind)
        db.refresh(row)
    return row


def active_run(db: Session, kind: str) -> Run | None:
    return db.query(Run).filter(Run.kind == kind, Run.status.in_(ACTIVE)).order_by(Run.id.desc()).first()


# Work queued straight from a page (not a catalog task) that calls AI models.
AI_WORK_KINDS = frozenset({"artifact", "ai-news"})
AI_WORK_PREFIXES = ("prototype-", "sales-prepare:", "sales-check:", "sales-learning:")


def needs_ai(kind: str, task: str = "", pipeline_id: str = "") -> bool:
    """Does this run call AI models? Its pipeline requires them, or it is page work that does."""
    from app.pipelines.registry import BY_ID, TASK_PIPELINE

    pid = pipeline_id or TASK_PIPELINE.get(task or "", "") or TASK_PIPELINE.get((kind or "").split(":")[0], "")
    if pid in BY_ID and "llm" in BY_ID[pid].requires:
        return True
    return kind in AI_WORK_KINDS or (kind or "").startswith(AI_WORK_PREFIXES)


def enqueue(
    db: Session,
    kind: str,
    work: Callable[[Session, StepFn], Any] | None = None,
    *,
    task: str = "",
    params: dict | None = None,
    pipeline_id: str = "",
    trigger: str = "manual",
    started_by: str = "",
    max_attempts: int = 1,
    parent_run_id: int | None = None,
) -> Run:
    from app.pipelines.registry import TASK_PIPELINE
    from app.pipelines.tasks import TASKS

    task = task or ("" if work is not None else kind)
    if work is None and task not in TASKS:
        raise KeyError(f"Unknown task: {task}")
    if needs_ai(kind, task, pipeline_id):
        # Pages that queue AI work directly (not through Run now) are refused here too: no half-run without AI.
        from app.clients.llm import AiNotConfigured
        from app.services.workspace import ai_status

        ready, why = ai_status()
        if not ready:
            raise AiNotConfigured(why)
    reap_orphaned_jobs(db, kind)
    existing = active_run(db, kind)
    if existing is not None:
        return existing
    ctx = context.current()
    row = Run(
        kind=kind,
        task=task,
        pipeline_id=pipeline_id or TASK_PIPELINE.get(task or kind, ""),
        params=dict(params or {}),
        trigger=trigger,
        started_by=started_by or (ctx.user_email if ctx else ""),
        parent_run_id=parent_run_id,
        status="queued",
        steps={},
        logs=[],
        result={},
        cost={},
        error="",
        attempts=0,
        max_attempts=max(1, max_attempts),
        created_at=_now(),
    )
    if work is not None:
        _take_lease(row)
        row.status = "running"
        row.started_at = _now()
        row.attempts = 1
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # Another request inserted an active run of this kind between the check above and this commit
        # (double click, schedule firing during a manual run). The one-active-run index rejected ours:
        # answer with that run, exactly as if the check had seen it.
        db.rollback()
        existing = active_run(db, kind)
        if existing is None:
            raise
        return existing
    db.refresh(row)
    if work is None:
        from app.pipelines import worker

        worker.notify()
        return row
    run_id = row.id
    context.spawn(execute, run_id, work, name=f"run-{kind}-{run_id}")
    return row


def request_cancel(db: Session, row: Run) -> Run:
    if row.status == "queued":
        row.status = "cancelled"
        row.error = CANCELLED
        row.finished_at = _now()
        row.lease_owner = ""
        row.lease_expires_at = None
    elif row.status == "running":
        row.cancel_requested = True
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def retry_run(db: Session, row: Run) -> Run:
    from app.pipelines.tasks import TASKS

    if row.task not in TASKS:
        raise ValueError("This run was started from a page; start it again there.")
    return enqueue(db, row.kind, task=row.task, params=row.params or {}, pipeline_id=row.pipeline_id, trigger="retry", max_attempts=row.max_attempts or 1, parent_run_id=row.id)


def _heartbeat(run_id: int, stop: threading.Event, cancel: threading.Event) -> None:
    table = Run.__table__
    while not stop.wait(HEARTBEAT_SECONDS):
        try:
            now = _now()
            with engine.begin() as conn:
                conn.execute(
                    update(table)
                    .where(table.c.id == run_id, table.c.lease_owner == WORKER_ID)
                    .values(lease_expires_at=now + timedelta(seconds=LEASE_SECONDS), heartbeat_at=now)
                )
                flag = conn.execute(select(table.c.cancel_requested).where(table.c.id == run_id)).scalar()
            if flag:
                cancel.set()
        except Exception:
            log.debug("heartbeat for run %s failed", run_id, exc_info=True)


RETRYABLE_ATTEMPTS = 3  # an outside service that failed (app/failures.py "service") is tried this often, any trigger


def _store_diagnostics(job: Run, found: list[dict]) -> None:
    """Keep the raw errors behind a failure for the team (never returned by the API)."""
    if found:
        job.diagnostics = (list(job.diagnostics or []) + found)[-25:]
        flag_modified(job, "diagnostics")


def execute(run_id: int, work: Callable[[Session, StepFn], Any]) -> None:
    """Run `work` for an already-leased run inside the current workspace context. People see polished messages only
    (app/failures.py); the raw errors are kept in `runs.diagnostics` and reach the team's failure alert."""
    from app import failures

    ctx = context.require()
    with context.use(ctx.child(run_id=run_id)):
        token = failures.start_incidents()
        session = SessionLocal()
        stop, cancel = threading.Event(), threading.Event()
        beat = context.spawn(_heartbeat, run_id, stop, cancel, name=f"run-{run_id}-heartbeat")
        try:
            job = session.query(Run).filter(Run.id == run_id).one()
            job.status = "running"
            job.started_at = job.started_at or _now()
            session.commit()

            def set_step(name: str, payload: dict) -> None:
                if cancel.is_set():
                    raise RunCancelled()
                current = dict(job.steps or {})
                # People read the steps: error text is made safe (app/failures.py), the raw text becomes an incident.
                payload = failures.sanitize_payload(payload, where=f"step {name}")
                # Postgres JSONB does not keep key order: remember when each step first appeared.
                seq = (current.get(name) or {}).get("seq") or len(current) + 1
                current[name] = {**payload, "seq": seq} if isinstance(payload, dict) else payload
                job.steps = current
                flag_modified(job, "steps")
                _flush_logs(job)
                session.add(job)
                session.commit()

            result = work(session, set_step) or {}
            session.expire_all()
            job = session.query(Run).filter(Run.id == run_id).one()
            job.result = result if isinstance(result, dict) else {"ok": True}
            job.status = "completed" if (job.result or {}).get("ok", True) else "failed"
            job.error = failures.sanitize(str((job.result or {}).get("error") or ""), where="run")[:2000]
            job.result = failures.sanitize_payload(job.result or {}, where="run result")
            _store_diagnostics(job, failures.incidents())
            if job.cancel_requested or cancel.is_set():
                # The work reached its end before another step checkpoint saw the cancel.
                job.error = (job.error + " " if job.error else "") + LATE_CANCEL
            job.finished_at = _now()
            job.lease_owner = ""
            job.lease_expires_at = None
            _flush_logs(job)
            session.commit()
            if job.status == "failed":
                _alert_failed(run_id)
            elif job.diagnostics:
                _alert_problems(run_id)
        except (Exception, RunCancelled) as exc:
            session.rollback()
            cancelled = isinstance(exc, RunCancelled)
            failure = None if cancelled else failures.capture(exc, where=f"run {run_id}")
            try:
                job = session.query(Run).filter(Run.id == run_id).one_or_none()
                if job is not None:
                    from app.pipelines.tasks import TASKS

                    _store_diagnostics(job, failures.incidents())
                    # Scheduled runs get their attempts; an outside service that failed is retried whatever started the run.
                    limit = max(job.max_attempts or 1, RETRYABLE_ATTEMPTS if failure is not None and failure.retryable else 1)
                    if failure is not None and job.task in TASKS and (job.attempts or 0) < limit and failure.category != failures.SETUP:
                        job.max_attempts = limit
                        _requeue(job, delay_seconds=20 * (job.attempts or 1))
                        job.error = failure.message
                    else:
                        job.status = "cancelled" if cancelled else "failed"
                        job.error = CANCELLED if cancelled else failure.message
                        if failure is not None:
                            job.result = {**(job.result or {}), "ok": False, "failure": failure.public()}
                        job.finished_at = _now()
                        job.lease_owner = ""
                        job.lease_expires_at = None
                    _flush_logs(job)
                    session.commit()
                    if job.status == "failed":
                        _alert_failed(run_id)
            except Exception:
                log.exception("could not record failure state for run %s", run_id)
                session.rollback()
        finally:
            failures.stop_incidents(token)
            stop.set()
            session.close()
            beat.join(timeout=1)
            _drain_logs(run_id)


def run_named(run_id: int) -> None:
    """Execute a claimed run of a registered task (called by the worker inside its workspace)."""
    from app.pipelines.tasks import TASKS

    db = SessionLocal()
    try:
        row = db.query(Run).filter(Run.id == run_id).one()
        task, params = row.task, dict(row.params or {})
        params["trigger"] = row.trigger or "manual"  # the run's own trigger, never one from request params
    finally:
        db.close()
    fn = TASKS[task]

    def work(session, set_step):
        # A run started for one repository (params["repository_id"]: a repository sync, a branch index, a
        # codebase question) works on that repository's checkout, index and settings.
        if not params.get("repository_id"):
            return fn(session, set_step, params)
        from app.services import repos
        with repos.use_repository(repos.get_repository(session, params["repository_id"])):
            return fn(session, set_step, params)

    execute(run_id, work)


def recover_after_restart() -> None:
    """Kept for callers from before the worker; the worker reaps expired leases itself."""
    from app.pipelines import worker

    worker.recover()
