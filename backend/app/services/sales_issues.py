"""The Sales preparation issue log (the Deal Desk's EX tickets): a failed step of a deal's preparation is grouped by
deal, step and its message with times, ids and long numbers masked, so one recurring problem is one ticket with a
count, not a new row every run. A later success of the same step resolves the deal's open tickets for that step.
Messages are the polished, redacted text people see (`failures.capture`), never raw errors or secrets.

Besides Prepare deal's steps, the deal's other background runs open tickets when they end failed (`tracked`: Refresh
sources `recover`, the interaction check `check`, an upload's reading `extract`); each attempt keeps the run's step
progress. A HubSpot pull (`sales-import`) has no single deal: its tickets belong to the workspace (`deal_id` NULL,
shown as "HubSpot import"); a pull with a refused batch opens one too. The issue log also lists runs that died without
ending (their lease expired) and no ticket names, from `runs` (`unticketed`).
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Callable

from sqlalchemy.orm import Session

from app.models import SalesIssue

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 20
# Background sales runs (task name → issue step) whose failures open tickets, and the tasks the issue log lists.
TRACKED = {"sales-recover": "recover", "sales-check": "check", "sales-extract": "extract", "sales-import": "import"}
WORKSPACE_LEVEL = {"sales-import"}  # runs without a deal: their tickets belong to the workspace
RUN_TASKS = ("sales-recover", "sales-prepare", "sales-check", "sales-extract", "sales-import")
RUN_WINDOW = timedelta(days=14)
PROGRESS_KEYS = ("status", "provider", "attempt", "accepted", "pending", "read", "checked", "found", "error", "reason")
_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?\b|\b\d{1,2}:\d{2}(:\d{2})?\b")
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_LONG = re.compile(r"\b\d{10,}\b")


def fingerprint_of(message: str) -> str:
    text = _TIME.sub("[time]", message or "")
    text = _UUID.sub("[id]", text)
    return _LONG.sub("[number]", text).strip().lower()


def progress(db: Session, run_id: int | None) -> dict:
    """The run's step progress (each step's status and counts) at this moment, for the ticket's attempt."""
    from app.models import Run

    if not run_id:
        return {}
    steps = db.query(Run.steps).filter(Run.id == run_id).scalar() or {}
    out = {}
    for name, payload in list(steps.items())[:12]:
        if isinstance(payload, dict):
            out[str(name)[:40]] = {k: (str(v)[:200] if isinstance(v, str) else v) for k, v in payload.items()
                                   if k in PROGRESS_KEYS and isinstance(v, (str, int, float, bool))}
    return out


def record(db: Session, deal_id: int | None, step: str, message: str, *, category: str = "platform", retryable: bool = False,
           run_id: int | None = None, snapshot: dict | None = None) -> SalesIssue:
    """Open or bump the ticket for this failure (with the run's step progress when given). Caller commits."""
    digest = hashlib.sha256(f"{deal_id or 'workspace'}|{step}|{fingerprint_of(message)}".encode("utf-8")).hexdigest()
    now = datetime.utcnow()
    issue = db.query(SalesIssue).filter(SalesIssue.fingerprint == digest).one_or_none()
    attempt = {"run_id": run_id, "at": now.isoformat(timespec="seconds"), "message": message[:500],
               **({"progress": snapshot} if snapshot else {})}
    if issue is None:
        issue = SalesIssue(deal_id=deal_id, step=step[:20], fingerprint=digest, ticket=f"EX-{digest[-8:].upper()}",
                           message=message[:2000], category=category[:10], retryable=retryable, state="open",
                           occurrences=1, attempts=[attempt], first_seen=now, last_seen=now)
        db.add(issue)
        return issue
    issue.state, issue.resolved_at = "open", None
    issue.message, issue.category, issue.retryable = message[:2000], category[:10], retryable
    issue.occurrences = (issue.occurrences or 0) + 1
    issue.attempts = (list(issue.attempts or []) + [attempt])[-MAX_ATTEMPTS:]
    issue.last_seen = now
    return issue


def resolve(db: Session, deal_id: int | None, step: str) -> int:
    """The step worked: its open tickets for this deal (None: the workspace's own, a HubSpot pull) are resolved."""
    owner = SalesIssue.deal_id.is_(None) if deal_id is None else SalesIssue.deal_id == deal_id
    return (db.query(SalesIssue)
            .filter(owner, SalesIssue.step == step, SalesIssue.state == "open")
            .update({SalesIssue.state: "resolved", SalesIssue.resolved_at: datetime.utcnow()}, synchronize_session=False))


def out(issue: SalesIssue, deal_name: str = "") -> dict:
    return {"id": issue.id, "ticket": issue.ticket, "deal_id": issue.deal_id, "deal_name": deal_name, "step": issue.step,
            "message": issue.message, "category": issue.category, "retryable": issue.retryable, "state": issue.state,
            "occurrences": issue.occurrences, "first_seen": issue.first_seen.isoformat() if issue.first_seen else None,
            "last_seen": issue.last_seen.isoformat() if issue.last_seen else None,
            "resolved_at": issue.resolved_at.isoformat() if issue.resolved_at else None,
            "attempts": list(issue.attempts or [])[-5:]}


# Background runs


def _note(deal_id: int | None, step: str, message: str, category: str, retryable: bool, run_id: int | None,
          workspace_level: bool = False) -> None:
    """Record a run's failure in its own session (the run's session may hold a failed transaction)."""
    from app.database import SessionLocal
    from app.models import SalesDeal

    if not deal_id and not workspace_level:
        return
    db = SessionLocal()
    try:
        if deal_id and db.get(SalesDeal, deal_id) is None:
            return  # the deal is gone: nothing to file the ticket on
        record(db, deal_id, step, message, category=category, retryable=retryable, run_id=run_id, snapshot=progress(db, run_id))
        db.commit()
    except Exception:
        db.rollback()
        log.exception("could not record the sales issue of run %s", run_id)
    finally:
        db.close()


def _resolve(deal_id: int | None, step: str, workspace_level: bool = False) -> None:
    from app.database import SessionLocal

    if not deal_id and not workspace_level:
        return
    db = SessionLocal()
    try:
        if resolve(db, deal_id, step):
            db.commit()
    except Exception:
        db.rollback()
        log.exception("could not resolve the sales issues of deal %s", deal_id)
    finally:
        db.close()


def tracked(task: str, deal_id: int | None, run_id: int | None, work: Callable[[], dict], *,
            category: str = "service") -> dict:
    """Run a background sales task; a failed end (an exception, or a result with ok false) opens or bumps the deal's
    ticket for the task's step, with the run's step progress; a clean end resolves it. Exceptions are raised again
    for the job runner (which may try again: every attempt is recorded). Stop (RunCancelled) is not a failure."""
    from app import failures

    step = TRACKED.get(task, task.removeprefix("sales-"))
    workspace_level = task in WORKSPACE_LEVEL
    try:
        result = work()
    except Exception as exc:
        failure = failures.classify(exc)
        _note(deal_id, step, failure.message, failure.category, failure.retryable, run_id, workspace_level)
        raise
    # A pull whose batch HubSpot refused ends "partial" with the error: that is a ticket too (some deals were not brought in).
    refused_batch = workspace_level and isinstance(result, dict) and result.get("status") == "partial" and result.get("error")
    if isinstance(result, dict) and (result.get("ok") is False or result.get("status") == "failed" or refused_batch):
        message = failures.sanitize(str(result.get("error") or "The run ended without a result."), where=f"run {run_id}")
        _note(deal_id, step, message, str((result.get("failure") or {}).get("category") or category),
              category == "service", run_id, workspace_level)
    elif isinstance(result, dict) and result.get("status") not in ("skipped",):
        _resolve(deal_id, step, workspace_level)
    return result


def _deal_of(run, uploads: dict[int, int]) -> int | None:
    params = run.params or {}
    if params.get("deal_id"):
        try:
            return int(params["deal_id"])
        except (TypeError, ValueError):
            return None
    if params.get("upload_id"):
        return uploads.get(int(params["upload_id"] or 0))
    return None


def unticketed(db: Session, *, deal_id: int = 0, now: datetime | None = None, limit: int = 20) -> list[dict]:
    """Failed sales runs of the last RUN_WINDOW, and running ones whose lease expired (the worker went away), that no
    ticket names. Read only: the issue log shows them next to the tickets."""
    from sqlalchemy import and_, or_

    from app.models import Run, SalesDeal, SalesUpload

    now = now or datetime.utcnow()
    since = now - RUN_WINDOW
    runs = (db.query(Run)
            .filter(Run.task.in_(RUN_TASKS), Run.created_at >= since,
                    or_(Run.status == "failed",
                        and_(Run.status == "running", Run.lease_expires_at.isnot(None), Run.lease_expires_at < now)))
            .order_by(Run.id.desc()).limit(limit * 3).all())
    if not runs:
        return []
    ticketed: set[int] = set()
    for (attempts,) in db.query(SalesIssue.attempts).filter(SalesIssue.last_seen >= since).all():
        ticketed |= {int(a["run_id"]) for a in attempts or [] if isinstance(a, dict) and a.get("run_id")}
    upload_ids = [int((r.params or {}).get("upload_id") or 0) for r in runs if (r.params or {}).get("upload_id")]
    uploads = dict(db.query(SalesUpload.id, SalesUpload.deal_id).filter(SalesUpload.id.in_(upload_ids)).all()) if upload_ids else {}
    out = []
    for run in runs:
        if run.id in ticketed:
            continue
        deal = _deal_of(run, uploads)
        if deal_id and deal != deal_id:
            continue
        out.append({"run": run, "deal_id": deal})
        if len(out) >= limit:
            break
    names = dict(db.query(SalesDeal.id, SalesDeal.name).filter(SalesDeal.id.in_([o["deal_id"] for o in out if o["deal_id"]])).all())
    return [run_out(o["run"], o["deal_id"], names.get(o["deal_id"], ""), now) for o in out]


def run_out(run, deal_id: int | None, deal_name: str, now: datetime) -> dict:
    orphaned = run.status == "running"
    when = run.finished_at or run.heartbeat_at or run.started_at or run.created_at
    return {"id": None, "ticket": "", "source": "run", "run_id": run.id, "kind": run.kind, "deal_id": deal_id, "deal_name": deal_name,
            "step": TRACKED.get(run.task, run.task.removeprefix("sales-")),
            "message": ("The run stopped without finishing (its worker went away). Start it again; saved work is kept."
                        if orphaned else (run.error or "The run failed.")),
            "category": str(((run.result or {}).get("failure") or {}).get("category") or "platform"),
            "retryable": True, "state": "orphaned" if orphaned else "failed", "occurrences": 1,
            "first_seen": when.isoformat() if when else None, "last_seen": when.isoformat() if when else None,
            "resolved_at": None}
