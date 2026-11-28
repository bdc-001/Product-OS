"""Sales phase 6 API (docs/sales-deal-desk-plan.md): interaction checks, Improve, team reminders and the Sales data
export.

Mounted like the Sales router (`require_sales` + the `sales.opportunities` module gate). Checks and learning notes
need `sales.manage` and the workspace's AI models; reminders and the export are admin work (`sales.admin`).
"""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.clients.llm import require_ai_models
from app.connections import store
from app.database import get_db
from app.models import SalesCheck, SalesDeal, SalesImproveItem, SalesReminder
from app.permissions import P, require
from app.services import jobs, sales_check, sales_improve, sales_reminders

router = APIRouter(prefix="/sales", tags=["sales"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _deal(db: Session, deal_id: int) -> SalesDeal:
    row = db.get(SalesDeal, deal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return row


# Interaction checks


def check_out(c: SalesCheck) -> dict:
    return {"id": c.id, "state": c.state, "trigger": c.trigger, "summary": c.summary,
            "changes": {k: len(v or []) for k, v in (c.changes or {}).items()}, "details": c.changes or {}, "created_at": _iso(c.created_at)}


@router.post("/deals/{deal_id}/check", dependencies=[Depends(require(P.SALES))])
def start_check(deal_id: int, db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    why = sales_check.eligible(db, deal)
    if why:
        raise HTTPException(status_code=409, detail=why)
    from app.services.sales_runs import busy

    why = busy(db, deal.id, allow=("sales-check",))
    if why:
        raise HTTPException(status_code=409, detail=why)
    run = jobs.enqueue(db, f"sales-check:d{deal.id}", task="sales-check", params={"deal_id": deal.id})
    return {"run": jobs.job_out(run)}


@router.post("/deals/{deal_id}/stop", dependencies=[Depends(require(P.SALES))])
def stop_deal_work(deal_id: int, db: Session = Depends(get_db)):
    """Stop whatever runs on this deal now (a refresh, a preparation or a check)."""
    from app.services.sales_runs import active

    _deal(db, deal_id)
    run = active(db, deal_id)
    return {"run": jobs.job_out(jobs.request_cancel(db, run)) if run is not None else None}


@router.get("/deals/{deal_id}/checks")
def list_checks(deal_id: int, db: Session = Depends(get_db)):
    from app.models import Run

    _deal(db, deal_id)
    rows = db.query(SalesCheck).filter(SalesCheck.deal_id == deal_id).order_by(SalesCheck.created_at.desc()).limit(10).all()
    run = db.query(Run).filter(Run.kind == f"sales-check:d{deal_id}").order_by(Run.id.desc()).first()
    return {"checks": [check_out(c) for c in rows], "run": jobs.job_out(run)}


# Improve


def item_out(item: SalesImproveItem, deal_name: str, company: str) -> dict:
    return {"id": item.id, "deal_id": item.deal_id, "deal_name": deal_name, "company": company, "kind": item.kind, "topic": item.topic,
            "customer_concern": item.customer_concern, "response_observed": item.response_observed,
            "better_approach": item.better_approach, "missing_material": item.missing_material, "suggested_owner": item.suggested_owner,
            "confidence": item.confidence, "usefulness": item.usefulness, "need_proof": item.need_proof, "answer_proof": item.answer_proof,
            "learning_title": item.learning_title, "asset_id": item.asset_id, "created_at": _iso(item.created_at)}


@router.get("/improve")
def improve(kind: str = "", q: str = "", page: Page = Depends(), db: Session = Depends(get_db)):
    rows, next_offset = fetch(sales_improve.search(sales_improve.current_items(db), kind=kind, q=q), page)
    return {"items": [item_out(i, name, company) for i, name, company in rows], "next_offset": next_offset}


@router.post("/improve/{item_id}/note", dependencies=[Depends(require(P.SALES)), Depends(require_ai_models)])
def learning_note(item_id: int, db: Session = Depends(get_db)):
    """Write the note in the background (a model call and a PDF); one run per item, the file made once."""
    item = db.get(SalesImproveItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found.")
    if item.asset_id:
        return {"asset_id": item.asset_id, "run": None}
    if not sales_improve.is_current(db, item):
        raise HTTPException(status_code=409, detail="This item is out of date: the deal has newer evidence. Prepare the deal again first.")
    run = jobs.enqueue(db, f"sales-learning:i{item.id}", task="sales-learning", params={"item_id": item.id})
    return {"asset_id": None, "run": jobs.job_out(run)}


# The Sales AI test (admins): the handover's "AI smoke test", apart from the connection's own model-list test.

SAMPLE_TEXT = ("Call notes. Dana (Head of Operations) said their team checks only 2% of customer calls by hand and audits "
               "take three weeks. She needs a cost case for the finance director before the budget meeting next month. "
               "She asked for a two-week pilot on one team and a reference customer of a similar size. "
               "Our account executive promised to send a pilot plan by Friday.")


@router.post("/ai-test", dependencies=[Depends(require(P.SALES_ADMIN)), Depends(require_ai_models)])
def ai_test(db: Session = Depends(get_db)):
    """Run the deal understanding on built-in sample evidence with the workspace's Sales model. Nothing is saved."""
    import time

    from app.clients.llm import model_for
    from app.errors import describe_error
    from app.services import sales_understanding as su

    deal = SalesDeal(id=0, name="Sample opportunity", company="Sample Company", use_case="Call quality audits", stage="Discovery",
                     owner_name="Sample owner", owner_email="", milestone="", notes="", hubspot={}, plan_settings={})  # never saved
    passages = [{"id": "P1", "source_id": 0, "title": "Discovery call (sample)", "provider": "upload", "kind": "transcript",
                 "direction": "", "when": datetime.utcnow().date().isoformat(), "upcoming": False, "text": SAMPLE_TEXT}]
    started = time.monotonic()
    try:
        clean, stats = su.understand(db, deal, passages, su.deal_context(db, deal))
    except Exception as exc:  # the test reports any failure; it never raises to the page
        db.rollback()
        return {"ok": False, "model": model_for(su.SURFACE), "seconds": round(time.monotonic() - started, 1),
                "problems": [describe_error(exc)]}
    problems = [] if clean.get("decision") and clean.get("thesis") else ["The answer had no decision or thesis."]
    # Items the checks dropped (an unproven quote, an invented email) are normal: real answers lose some too.
    return {"ok": not problems, "model": model_for(su.SURFACE), "seconds": round(time.monotonic() - started, 1),
            "repairs": stats.get("repairs", 0), "dropped": stats.get("left_problems", 0), "problems": problems}


# Team reminders (admins)


class RemindersBody(BaseModel):
    enabled: bool = False
    time: str = "10:00"
    weekdays_only: bool = True
    recipients: list[dict] = Field(default_factory=list, max_length=sales_reminders.MAX_RECIPIENTS)


@router.get("/reminders", dependencies=[Depends(require(P.SALES_ADMIN))])
def reminders(db: Session = Depends(get_db)):
    recent = db.query(SalesReminder).order_by(SalesReminder.created_at.desc()).limit(30).all()
    return {"settings": sales_reminders.settings(db), "preview": sales_reminders.preview(db),
            "whatsapp_ready": sales_reminders.whatsapp_ready(),
            "deliveries": [{"id": r.id, "recipient": r.recipient_name, "day": r.day, "channel": r.channel, "status": r.status,
                            "error": r.error, "items": r.items, "trigger": r.trigger, "resolved_note": r.resolved_note,
                            "created_at": _iso(r.created_at)} for r in recent]}


@router.put("/reminders", dependencies=[Depends(require(P.SALES_ADMIN))])
def save_reminders(body: RemindersBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    try:
        saved = sales_reminders.save(db, body.model_dump())
    except sales_reminders.ReminderRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.audit(db, "sales.reminders_saved", "reminders", {"recipients": len(saved["recipients"]), "enabled": saved["enabled"]}, principal.email)
    db.commit()
    return reminders(db)


class SendBody(BaseModel):
    fingerprint: str = Field(min_length=10, max_length=64)


@router.post("/reminders/{recipient_id}/send", dependencies=[Depends(require(P.SALES_ADMIN))])
def send_reminder(recipient_id: str, body: SendBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    try:
        row = sales_reminders.send(db, recipient_id, body.fingerprint)
    except sales_reminders.ReminderRefused as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.audit(db, "sales.reminder_sent", row.recipient_name, {"channel": row.channel, "status": row.status}, principal.email)
    db.commit()
    return {"status": row.status, "error": row.error, "channel": row.channel}


class SnoozeBody(BaseModel):
    hours: int


@router.post("/reminders/{recipient_id}/snooze", dependencies=[Depends(require(P.SALES_ADMIN))])
def snooze(recipient_id: str, body: SnoozeBody, db: Session = Depends(get_db)):
    try:
        sales_reminders.snooze(db, recipient_id, body.hours)
    except sales_reminders.ReminderRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return reminders(db)


class ResolveBody(BaseModel):
    status: str
    note: str = Field(default="", max_length=2000)


@router.post("/reminders/deliveries/{reminder_id}/resolve", dependencies=[Depends(require(P.SALES_ADMIN))])
def resolve(reminder_id: int, body: ResolveBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    try:
        row = sales_reminders.resolve(db, reminder_id, body.status, body.note, principal.user_id)
    except sales_reminders.ReminderRefused as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.audit(db, "sales.reminder_resolved", row.recipient_name, {"status": row.status}, principal.email)
    db.commit()
    return {"status": row.status}


# Export (admins)


@router.get("/export", dependencies=[Depends(require(P.SALES_ADMIN))])
def export(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """The workspace's Sales records as JSON (no source texts, files or secrets): a record export, not a backup."""
    from app.models import (SalesAssessment, SalesContact, SalesOutcome, SalesPerson, SalesPlan, SalesSource, SalesSuppression, SalesTask)

    def rows(model, fields):
        return [{f: (_iso(v) if isinstance(v, datetime) else v) for f in fields for v in [getattr(r, f)]} for r in db.query(model).yield_per(500)]

    data = {
        "exported_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "deals": rows(SalesDeal, ("id", "name", "company", "use_case", "stage", "owner_name", "owner_email", "milestone", "paused",
                                  "archived", "nurture_stopped", "hubspot_deal_id", "created_at", "updated_at")),
        "contacts": rows(SalesContact, ("id", "deal_id", "name", "email", "phone", "role", "linkedin")),
        "sources": rows(SalesSource, ("id", "deal_id", "provider", "kind", "title", "occurred_at", "status", "match_reason", "direction")),
        "assessments": rows(SalesAssessment, ("id", "deal_id", "version", "status", "decision", "milestone", "thesis", "risks", "unknowns",
                                              "created_at")),
        "people": rows(SalesPerson, ("id", "deal_id", "name", "email", "affiliation", "role", "buying_role", "identity", "current")),
        "plans": rows(SalesPlan, ("id", "deal_id", "version", "batch_number", "status", "start_date", "end_date", "reason", "created_at")),
        "tasks": rows(SalesTask, ("id", "deal_id", "plan_id", "origin", "kind", "title", "channel", "sender_role", "due_date", "status",
                                  "recipient_name", "subject", "body", "reported_text", "reported_at", "completed_at")),
        "outcomes": rows(SalesOutcome, ("id", "deal_id", "task_id", "type", "note", "occurred_at", "review_date")),
        "suppressions": rows(SalesSuppression, ("id", "value", "kind", "reason", "created_at")),
    }
    store.audit(db, "sales.exported", "export", {"deals": len(data["deals"])}, principal.email)
    db.commit()
    return Response(json.dumps(data, ensure_ascii=False, default=str), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="sales-export.json"', "Cache-Control": "private, no-store",
                             "X-Content-Type-Options": "nosniff"})
