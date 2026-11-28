"""Outreach API (docs/sales-deal-desk-plan.md, phase 4): the deal's plan and its steps, plan settings, step actions,
outcomes, continuing after a batch, suppressions, "Reviewed today" and the workspace's outreach defaults.

Mounted like the Sales router (`require_sales` + the `sales.opportunities` module gate). Changes need `sales.manage`;
workspace defaults, the global pause and the suppression list need `sales.admin`. Plan writes check the deal's
`revision` (409 when someone changed it meanwhile). Loop never sends: "report sent" records what a person did.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.connections import store
from app.database import get_db
from app.models import SalesAttentionReview, SalesConfig, SalesDeal, SalesOutcome, SalesPlan, SalesSuppression, SalesTask
from app.permissions import P, require
from app.services import jobs, sales_outreach as rules

router = APIRouter(prefix="/sales", tags=["sales"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _deal(db: Session, deal_id: int) -> SalesDeal:
    row = db.get(SalesDeal, deal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return row


def _refuse(exc: Exception) -> HTTPException:
    return HTTPException(status_code=409 if isinstance(exc, rules.RevisionConflict) else 422, detail=str(exc))


def _queue_plan(db: Session, deal: SalesDeal, mode: str = "plan") -> tuple[dict | None, str]:
    """Queue the planning run (Prepare deal; mode "plan", or "understand" after new customer words so the
    understanding is rewritten first). Without AI models the reason comes back instead."""
    from app.services.workspace import ai_status

    ready, why = ai_status()
    if not ready:
        return None, why
    from app.services.sales_runs import busy

    why = busy(db, deal.id, allow=("sales-prepare",))
    if why:
        return None, why
    run = jobs.enqueue(db, f"sales-prepare:d{deal.id}", task="sales-prepare", params={"deal_id": deal.id, "mode": mode})
    return jobs.job_out(run), ""


# The plan


def plan_out(db: Session, deal: SalesDeal) -> dict:
    from app.api.routers.sales import task_out

    today = rules.today_str()
    plan = rules.active_plan(db, deal.id)
    settings = rules.settings_for(db, deal)
    steps = (db.query(SalesTask).filter(SalesTask.plan_id == plan.id).order_by(SalesTask.due_date, SalesTask.id).all()
             if plan is not None else [])
    current = [t for t in steps if t.status in rules.OPEN_STATES]
    history = (db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.origin == "plan",
                                          SalesTask.status.in_(("done", "sent", "skipped", "superseded")))
               .order_by(SalesTask.updated_at.desc()).limit(50).all())
    ctx = rules.load_context(db, current)
    outcomes = (db.query(SalesOutcome).filter(SalesOutcome.deal_id == deal.id).order_by(SalesOutcome.occurred_at.desc()).limit(20).all())
    start, end = rules.window(plan, settings)
    return {
        "deal_id": deal.id, "revision": deal.revision, "stopped": rules.stopped(deal), "nurture_stopped": deal.nurture_stopped,
        "next_batch_requested": deal.next_batch_requested,
        "plan": None if plan is None else {
            "id": plan.id, "version": plan.version, "batch_number": plan.batch_number, "start_date": plan.start_date,
            "end_date": plan.end_date, "batch_size": plan.batch_size, "max_touches": plan.max_touches, "reason": plan.reason,
            "decision_brief": plan.decision_brief or {}, "omitted": plan.omitted or [], "created_at": _iso(plan.created_at)},
        "batch": rules.batch_state(db, deal),
        "personal_touches_left": int(settings["max_touches"]) - rules.sent_personal(db, deal, start, end),
        "steps": [task_out(t, deal, today, rules.readiness(t, deal, ctx, settings) if t.status in rules.ACTIVE else None) for t in current],
        "history": [task_out(t, deal, today) for t in history],
        "outcomes": [{"id": o.id, "type": o.type, "note": o.note, "occurred_at": _iso(o.occurred_at), "review_date": o.review_date,
                      "task_id": o.task_id} for o in outcomes],
        "settings": {k: v for k, v in settings.items()}, "deal_settings": deal.plan_settings or {},
        "run": _plan_run(db, deal.id),
    }


def _plan_run(db: Session, deal_id: int):
    from app.models import Run

    return jobs.job_out(db.query(Run).filter(Run.kind == f"sales-prepare:d{deal_id}").order_by(Run.id.desc()).first())


@router.get("/deals/{deal_id}/plan")
def get_plan(deal_id: int, db: Session = Depends(get_db)):
    return plan_out(db, _deal(db, deal_id))


class ReplanBody(BaseModel):
    revision: int


@router.post("/deals/{deal_id}/plan", dependencies=[Depends(require(P.SALES))])
def replan(deal_id: int, body: ReplanBody = Body(default_factory=ReplanBody), db: Session = Depends(get_db)):
    """Plan again now (a new batch replaces the open steps; sent ones stay)."""
    from app.clients.llm import AiNotConfigured

    deal = _deal(db, deal_id)
    try:
        rules.check_revision(deal, body.revision)
    except rules.RevisionConflict as exc:
        raise _refuse(exc) from exc
    run, why = _queue_plan(db, deal)
    if run is None:
        if why.startswith(("AI models", "Choose a model", "Add the API key")):
            raise AiNotConfigured(why)
        raise HTTPException(status_code=409, detail=why)
    return {"run": run}


class PlanSettingsBody(BaseModel):
    start_date: str | None = None
    horizon_days: int | None = None
    max_touches: int | None = None
    batch_size: int | None = None
    founder_enabled: bool | None = None
    marketing_permission: str | None = None
    roles: dict | None = None
    revision: int


@router.put("/deals/{deal_id}/plan-settings", dependencies=[Depends(require(P.SALES))])
def put_plan_settings(deal_id: int, body: PlanSettingsBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    raw = body.model_dump(exclude_none=True)
    revision = raw.pop("revision", None)
    try:
        rules.check_revision(deal, revision)
        values = rules.clean_settings(raw, partial=True)
    except (rules.RevisionConflict, rules.OutreachRefused) as exc:
        raise _refuse(exc) from exc
    deal.plan_settings = {**(deal.plan_settings or {}), **values}
    rules.bump(deal)
    rules.record_trail(db, deal.id, "plan_settings_changed", {"fields": sorted(values)}, principal.email)
    db.commit()
    return plan_out(db, deal)


# Steps


class EventBody(BaseModel):
    event: str
    text: str = Field(default="", max_length=20000)
    note: str = Field(default="", max_length=4000)
    snooze_to: str = Field(default="", max_length=10)
    occurred_at: datetime | None = None  # reported_sent: when it was really sent (default now)
    revision: int  # the deal's revision the person saw (409 when someone changed the deal since)


@router.post("/tasks/{task_id}/events", dependencies=[Depends(require(P.SALES))])
def task_event(task_id: int, body: EventBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """review | copied | opened | reported_sent | complete | skip | snooze | reopen."""
    from app.api.routers.sales import task_out

    task = db.get(SalesTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    deal = _deal(db, task.deal_id)
    try:
        rules.check_revision(deal, body.revision)
        when = body.occurred_at
        if when is not None and when.tzinfo is not None:
            when = when.astimezone(timezone.utc).replace(tzinfo=None)
        rules.apply_event(db, deal, task, body.event, text=body.text, note=body.note, snooze_to=body.snooze_to,
                          user_id=principal.user_id, by=principal.email, occurred_at=when)
    except (rules.RevisionConflict, rules.OutreachRefused) as exc:
        db.rollback()
        raise _refuse(exc) from exc
    db.commit()
    ctx = rules.load_context(db, [task])
    return {"task": task_out(task, deal, rules.today_str(), rules.readiness(task, deal, ctx) if task.status in rules.ACTIVE else None),
            "revision": deal.revision}


# Outcomes and continuing


class OutcomeBody(BaseModel):
    type: str
    note: str = Field(default="", max_length=20000)
    occurred_at: datetime | None = None
    review_date: str = Field(default="", max_length=10)
    task_id: int | None = None
    revision: int


@router.post("/deals/{deal_id}/outcomes", dependencies=[Depends(require(P.SALES))])
def add_outcome(deal_id: int, body: OutcomeBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    if body.type in ("sent", "complete", "skipped"):
        raise HTTPException(status_code=422, detail="Report a step as sent, done or skipped from the step itself.")
    task = db.get(SalesTask, body.task_id) if body.task_id else None
    if body.task_id and (task is None or task.deal_id != deal.id):
        raise HTTPException(status_code=422, detail="That step is not on this deal.")
    when = body.occurred_at
    if when is not None and when.tzinfo is not None:
        when = when.astimezone(timezone.utc).replace(tzinfo=None)
    try:
        rules.check_revision(deal, body.revision)
        rules.record_outcome(db, deal, body.type, note=body.note, occurred_at=when, review_date=body.review_date, task=task,
                             user_id=principal.user_id, by=principal.email)
    except (rules.RevisionConflict, rules.OutreachRefused) as exc:
        db.rollback()
        raise _refuse(exc) from exc
    rules.record_trail(db, deal.id, "outcome_recorded", {"type": body.type, **({"review_date": body.review_date} if body.review_date else {}),
                                                         **({"step": task.title[:200]} if task else {})}, principal.email)
    db.commit()
    queued, note = None, ""
    if body.type in ("reply", "conversation"):
        queued, note = _queue_plan(db, deal, "understand")  # new customer words: understand again, then plan
    return {**plan_out(db, deal), "queued": queued, "note": note}


class ContinueBody(BaseModel):
    updates: list[dict] = Field(default_factory=list, max_length=5)
    confirm_no_reply: bool = False
    revision: int


@router.post("/deals/{deal_id}/continue", dependencies=[Depends(require(P.SALES))])
def continue_outreach(deal_id: int, body: ContinueBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    try:
        rules.continue_batch(db, deal, body.updates, confirm_no_reply=body.confirm_no_reply, revision=body.revision,
                             user_id=principal.user_id, by=principal.email)
    except (rules.RevisionConflict, rules.OutreachRefused) as exc:
        db.rollback()
        raise _refuse(exc) from exc
    rules.record_trail(db, deal.id, "batch_continued", {"steps": [{"task_id": u.get("task_id"), "status": u.get("status")}
                                                                  for u in body.updates][:5]}, principal.email)
    db.commit()
    queued, note = _queue_plan(db, deal)
    return {**plan_out(db, deal), "queued": queued, "note": note}


# Resume outreach


@router.post("/deals/{deal_id}/resume", dependencies=[Depends(require(P.SALES_ADMIN))])
def resume_outreach(deal_id: int, body: ReplanBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Start outreach again after an opt-out by mistake, a changed "no" or a "qualify" decision (admins, audited)."""
    deal = _deal(db, deal_id)
    try:
        rules.resume(db, deal, revision=body.revision, by=principal.email)
    except (rules.RevisionConflict, rules.OutreachRefused) as exc:
        db.rollback()
        raise _refuse(exc) from exc
    store.audit(db, "sales.outreach_resumed", deal.name, {"deal_id": deal.id}, principal.email)
    rules.record_trail(db, deal.id, "outreach_resumed", {}, principal.email)
    db.commit()
    return plan_out(db, deal)


# Suppressions


class SuppressionBody(BaseModel):
    value: str = Field(min_length=2, max_length=320)
    reason: str = Field(default="", max_length=300)


@router.get("/suppressions", dependencies=[Depends(require(P.SALES_ADMIN))])
def list_suppressions(page: Page = Depends(), db: Session = Depends(get_db)):
    rows, next_offset = fetch(db.query(SalesSuppression).order_by(SalesSuppression.created_at.desc(), SalesSuppression.id.desc()), page)
    return {"suppressions": [{"id": r.id, "value": r.value, "kind": r.kind, "reason": r.reason, "created_at": _iso(r.created_at)}
                             for r in rows], "next_offset": next_offset}


@router.post("/suppressions", dependencies=[Depends(require(P.SALES_ADMIN))])
def add_suppression(body: SuppressionBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    value = body.value.strip().lower()
    if "@" in value:
        if not rules.EMAIL.match(value):
            raise HTTPException(status_code=422, detail="That email is not valid.")
        kind = "email"
    elif value.startswith("+"):
        value = rules._phone(value)
        if not value:
            raise HTTPException(status_code=422, detail="A phone number must be in international form (+ and digits).")
        kind = "phone"
    else:
        kind = "account"  # a company, matched by the deals' company name (lower case)
    if db.query(SalesSuppression.id).filter(SalesSuppression.value == value).first():
        raise HTTPException(status_code=409, detail="Already on the list.")
    db.add(SalesSuppression(value=value, kind=kind, reason=body.reason.strip(), created_by_user_id=principal.user_id))
    store.audit(db, "sales.suppression_added", kind, {}, principal.email)
    db.commit()
    return {"ok": True}


@router.delete("/suppressions/{suppression_id}", dependencies=[Depends(require(P.SALES_ADMIN))])
def remove_suppression(suppression_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    row = db.get(SalesSuppression, suppression_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found.")
    db.delete(row)
    store.audit(db, "sales.suppression_removed", row.kind, {}, principal.email)
    db.commit()
    return {"deleted": True}


# Reviewed today


@router.post("/attention/{key}/reviewed", dependencies=[Depends(require(P.SALES))])
def mark_reviewed(key: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if not key.isalnum() or len(key) > 64:
        raise HTTPException(status_code=422, detail="Unknown item.")
    day = rules.today_str()
    if not db.query(SalesAttentionReview.id).filter(SalesAttentionReview.key == key, SalesAttentionReview.day == day).first():
        db.add(SalesAttentionReview(key=key, day=day, user_id=principal.user_id))
        db.commit()
    return {"key": key, "reviewed_today": True}


@router.delete("/attention/{key}/reviewed", dependencies=[Depends(require(P.SALES))])
def undo_reviewed(key: str, db: Session = Depends(get_db)):
    db.query(SalesAttentionReview).filter(SalesAttentionReview.key == key, SalesAttentionReview.day == rules.today_str()).delete()
    db.commit()
    return {"key": key, "reviewed_today": False}


# Workspace outreach defaults


class OutreachSettingsBody(BaseModel):
    horizon_days: int | None = None
    max_touches: int | None = None
    batch_size: int | None = None
    due_time: str | None = None
    founder_enabled: bool | None = None
    marketing_permission: str | None = None
    signature: str | None = None
    roles: dict | None = None
    global_pause: bool | None = None


@router.get("/outreach-settings")
def get_outreach_settings(db: Session = Depends(get_db)):
    return rules.settings_for(db)


@router.put("/outreach-settings", dependencies=[Depends(require(P.SALES_ADMIN))])
def put_outreach_settings(body: OutreachSettingsBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    raw = body.model_dump(exclude_none=True)
    pause = raw.pop("global_pause", None)
    config = db.query(SalesConfig).first()
    if config is None:
        config = SalesConfig()
        db.add(config)
    current = dict(config.outreach or {})
    try:
        values = rules.clean_settings({**current, **raw, "roles": {r: {**((current.get("roles") or {}).get(r) or {}),
                                                                         **((raw.get("roles") or {}).get(r) or {})} for r in rules.ROLES}},
                                      partial=True)
    except rules.OutreachRefused as exc:
        raise _refuse(exc) from exc
    config.outreach = values
    if pause is not None and bool(pause) != bool(config.global_pause):
        config.global_pause = bool(pause)
        store.audit(db, "sales.global_pause", "on" if pause else "off", {}, principal.email)
    db.commit()
    return rules.settings_for(db)
