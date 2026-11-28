"""Interaction check (docs/sales-deal-desk-plan.md, phase 6; the Deal Desk's activity check): has anything happened
on a prepared deal since it was last read, and does the plan need to change?

A check (`sales-check:d<id>`, manual or the optional daily "Sales interaction checks" pipeline) refreshes the deal's
Calendar, Fireflies and Gmail sources with the account of the member it acts for, then compares the accepted
evidence with what was there before (by source and text hash):
- nothing new from the customer → the plan stays (`unchanged`); our own new emails or meetings only (`activity_only`)
  take back the checks of steps not sent yet ("someone wrote to them meanwhile"); a search that was not complete, or
  possible matches waiting for review, say so (`incomplete`): an empty or partial search never proves silence;
- new words from the customer (an inbound email, a recording, a note) → unsent steps wait for a plan review, the
  deal is understood again and planned (Prepare deal, mode "understand"): `updated` when the plan changed, `kept`
  when the model kept it after reading the change, `failed` when that preparation failed.
Every check is saved (`sales_checks`) with what changed.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import SalesAssessment, SalesCheck, SalesDeal, SalesSource, SalesTask
from app.services import sales_outreach as rules

log = logging.getLogger(__name__)

PROVIDERS = ["calendar", "fireflies", "gmail"]
CUSTOMER_PROVIDERS = ("fireflies", "upload", "note")


def eligible(db: Session, deal: SalesDeal) -> str:
    """Why this deal is not checked ("" when it is)."""
    if deal.archived:
        return "The deal is archived."
    if deal.paused:
        return "The deal is paused."
    if db.query(SalesAssessment.id).filter(SalesAssessment.deal_id == deal.id).first() is None:
        return "Prepare the deal first."
    return ""


def classify(source: SalesSource) -> str:
    """customer (their words), activity (ours, or a calendar entry) or uncertain."""
    if source.provider == "calendar":
        return "activity"
    if source.provider == "gmail":
        if source.direction == "outbound":
            return "activity"
        return "customer" if source.direction == "inbound" else "uncertain"
    if source.provider in CUSTOMER_PROVIDERS:
        return "customer"
    return "uncertain"


def check(db: Session, deal_id: int, *, starter_id: int | None = None, run_id: int | None = None, set_step=None,
          trigger: str = "manual", call=None, sleep=time.sleep) -> dict:
    from app.services import sales_prepare
    from app.services.sales_recovery import recover

    def step(name: str, payload: dict) -> None:
        if set_step:
            set_step(name, payload)

    deal = db.get(SalesDeal, deal_id)
    if deal is None:
        return {"ok": False, "status": "failed", "error": "The opportunity no longer exists."}
    why = eligible(db, deal)
    if why:
        _save(db, deal, run_id, trigger, "skipped", {}, why)
        return {"ok": True, "status": "skipped", "reason": why}
    # Compared with what the newest understanding read (not with the moment this run started): a check that was
    # stopped or failed halfway still finds the change next time.
    latest = db.query(SalesAssessment).filter(SalesAssessment.deal_id == deal.id).order_by(SalesAssessment.version.desc()).first()
    seen_ids = set(latest.source_ids or [])
    since = latest.created_at
    last_check = db.query(SalesCheck.created_at).filter(SalesCheck.deal_id == deal.id).order_by(SalesCheck.created_at.desc()).first()
    step("recover", {"status": "running"})
    recovered = recover(db, deal.id, providers=PROVIDERS, starter_id=starter_id, run_id=run_id,
                        set_step=lambda name, payload: step("recover", {"status": "running", "provider": name}))
    changes: dict[str, list] = {"customer": [], "activity": [], "uncertain": []}
    for source in db.query(SalesSource).filter(SalesSource.deal_id == deal.id, SalesSource.status == "accepted").all():
        if source.id not in seen_ids or (source.updated_at and source.updated_at > since):
            changes[classify(source)].append({"id": source.id, "title": source.title[:160], "provider": source.provider})
    pending_since = last_check[0] if last_check else since
    for sid, title in db.query(SalesSource.id, SalesSource.title).filter(
            SalesSource.deal_id == deal.id, SalesSource.status == "pending", SalesSource.created_at > pending_since).limit(20).all():
        changes["uncertain"].append({"id": sid, "title": title[:160] or "A possible match to review", "provider": ""})
    incomplete = recovered.get("status") in ("partial", "failed") or bool(changes["uncertain"])
    step("recover", {"status": "done", **{k: len(v) for k, v in changes.items()}})

    if not changes["customer"]:
        if any(c["provider"] == "gmail" for c in changes["activity"]):
            _recheck_open_steps(db, deal, "Someone on the team emailed this account since the step was checked.")
        state = "incomplete" if incomplete else ("activity_only" if changes["activity"] else "unchanged")
        summary = {"unchanged": "Nothing new since the deal was last understood; the plan stays.",
                   "activity_only": "Only our own emails or meetings are new; the plan stays. Check the next steps again.",
                   "incomplete": "Not everything could be searched, or possible matches wait for review. Nothing new was confirmed."}[state]
        _save(db, deal, run_id, trigger, state, changes, summary)
        db.commit()
        return {"ok": True, "status": state, "changes": {k: len(v) for k, v in changes.items()}}

    rules.hold_open_steps(db, deal, "New customer activity needs a plan review.", "interaction check")
    db.commit()
    step("prepare", {"status": "running"})
    try:
        prepared = sales_prepare.prepare(db, deal.id, mode="understand", starter_id=starter_id, run_id=run_id, set_step=set_step,
                                         call=call, sleep=sleep)
    except BaseException as exc:
        db.rollback()
        # Stopped, or a setup problem: the change is recorded, the steps stay held for the next preparation.
        stopped = not isinstance(exc, Exception)
        _save(db, deal, run_id, trigger, "failed", changes,
              "Stopped while preparing the deal again; the new customer activity is still waiting." if stopped
              else f"New customer activity, but the deal could not be prepared again: {exc}"[:1000])
        db.commit()
        raise
    plan = (prepared.get("steps") or {}).get("plan") or {}
    decision = plan.get("decision") or plan.get("status")
    if not prepared.get("ok", True):
        state, summary = "failed", f"New customer activity, but preparing the deal again failed: {prepared.get('error', '')}"[:1000]
    elif decision == "replace":
        state, summary = "updated", "New customer activity: the deal was understood again and a new plan was made."
    elif decision == "keep":
        state, summary = "kept", "New customer activity was read; the plan was kept and its steps released."
    elif decision == "conflict":
        state, summary = "incomplete", "The deal changed while the new plan was written; nothing was replaced. Plan again."
    else:
        state, summary = "incomplete", f"New customer activity was read, but no plan was made: {plan.get('reason') or 'see the deal'}"[:1000]
    _save(db, deal, run_id, trigger, state, changes, summary)
    db.commit()
    return {"ok": state != "failed", "status": state, "changes": {k: len(v) for k, v in changes.items()},
            **({"error": prepared.get("error")} if state == "failed" else {})}


def _recheck_open_steps(db: Session, deal: SalesDeal, why: str) -> None:
    for task in db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.kind == "external",
                                           SalesTask.status.in_(rules.ACTIVE)).all():
        task.conditions_confirmed, task.approval = False, {}
        if task.status == "reviewed":
            task.status = "open"
        rules.log(task, "recheck", "interaction check", why)
    rules.bump(deal)


def _save(db: Session, deal: SalesDeal, run_id: int | None, trigger: str, state: str, changes: dict, summary: str) -> None:
    db.add(SalesCheck(deal_id=deal.id, run_id=run_id, trigger=trigger, state=state, changes=changes, summary=summary[:2000],
                      created_at=datetime.utcnow()))


def due_deals(db: Session, limit: int = 50) -> list[SalesDeal]:
    """Prepared, open, unpaused deals, least recently checked first."""
    from sqlalchemy import func

    last = (db.query(SalesCheck.deal_id, func.max(SalesCheck.created_at).label("at")).group_by(SalesCheck.deal_id).subquery())
    prepared = db.query(SalesAssessment.deal_id).distinct()
    return (db.query(SalesDeal).outerjoin(last, last.c.deal_id == SalesDeal.id)
            .filter(SalesDeal.archived.is_(False), SalesDeal.paused.is_(False), SalesDeal.nurture_stopped.is_(False),
                    SalesDeal.id.in_(prepared))
            .order_by(last.c.at.asc().nullsfirst(), SalesDeal.id).limit(limit).all())


def schedule_checks(db: Session, *, limit: int = 50) -> dict:
    """The daily pipeline: one check run per due deal, acting for the deal's owner (their own connections). A deal
    whose owner is not a member of the workspace is skipped (nobody's mailbox may be used for it)."""
    from app import context
    from app.database import SessionLocal
    from app.models import Membership, User
    from app.services import jobs
    from app.workspaces import in_workspace

    ws = context.require().id
    with context.system():
        members = {str(e or "").lower(): uid for uid, e in db.query(User.id, User.email).join(Membership, Membership.user_id == User.id)
                   .filter(Membership.workspace_id == ws).all()}
    queued, skipped = 0, []
    for deal in due_deals(db, limit):
        owner = members.get((deal.owner_email or "").lower())
        if owner is None:
            skipped.append({"deal_id": deal.id, "reason": "The deal's owner is not a member of this workspace."})
            continue
        session = SessionLocal()
        try:
            with in_workspace(session, ws, user_id=owner):
                from app.services.sales_runs import busy

                if busy(session, deal.id):
                    continue
                jobs.enqueue(session, f"sales-check:d{deal.id}", task="sales-check", params={"deal_id": deal.id, "trigger": "schedule"},
                             trigger="schedule")
                queued += 1
        except Exception:
            log.exception("could not queue the interaction check of deal %s", deal.id)
        finally:
            session.close()
    return {"ok": True, "status": "done", "queued": queued, "skipped": skipped[:20]}
