"""Sales (docs/sales-plan.md): opportunities, contacts, tasks, interactions and the HubSpot pull.

Shared by the workspace team. Mounted with `require_sales` (404 when internal staff turned Sales off).
Loop prepares work; people send outreach. Nothing here writes to HubSpot.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Float, and_, case, cast, func, or_
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.connections import store
from app.database import get_db
from app.errors import error_detail
from app.models import SalesConfig, SalesContact, SalesDeal, SalesInteraction, SalesTask, User
from app.permissions import P, require
from app.services import hubspot
from app.services.time_window import now_local

log = logging.getLogger(__name__)
router = APIRouter(prefix="/sales", tags=["sales"])

# Loop's own stages, used until a HubSpot pipeline is chosen in Settings → Sales. After that the pipeline's stages are
# the Sales stages (one vocabulary with HubSpot), and a HubSpot deal's stage always follows HubSpot.
STAGES = ["Discovery", "Evaluation", "POC", "Security review", "Procurement", "Won", "Lost"]


def stage_list(db: Session) -> list[str]:
    """The Sales stages: the chosen HubSpot pipeline's, in pipeline order, else Loop's own."""
    config = db.query(SalesConfig).first()
    labels = [str(o.get("label") or o.get("value")) for o in (config.stage_options if config else []) or [] if o.get("label") or o.get("value")]
    return list(dict.fromkeys(labels)) or list(STAGES)


def _stage_filter(db: Session) -> list[str]:
    """The stage filter: the Sales stages, then any other stage deals still carry (e.g. from before a pipeline
    was chosen), so nothing becomes unfilterable."""
    used = [s for (s,) in db.query(SalesDeal.stage).distinct().all() if s]
    stages = stage_list(db)
    return stages + sorted(s for s in used if s not in stages)


def _check_stage(db: Session, stage: str) -> str:
    if stage not in stage_list(db):
        raise HTTPException(status_code=422, detail="Choose a listed stage.")
    return stage
CHANNELS = ("email", "whatsapp", "call", "internal")
KINDS = ("note", "call", "meeting", "email", "reply")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IMPORT_BATCH = 25


def _today() -> str:
    return now_local().date().isoformat()


def _like(text: str) -> str:
    return "%" + text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _clean(value: str | None, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _deal(db: Session, deal_id: int) -> SalesDeal:
    row = db.get(SalesDeal, deal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return row


def _config(db: Session) -> SalesConfig:
    row = db.query(SalesConfig).first()
    if row is None:
        row = SalesConfig()
        db.add(row)
        db.flush()
    return row


def _connection(db: Session, provider: str) -> dict:
    row = store.get_connection(db, provider)
    if row is None:
        return {"connected": False, "tested": False, "account": ""}
    verified = (row.config or {}).get("_verified") or {}
    return {"connected": True, "tested": bool(row.last_verified_at) and row.status != "error",
            "account": str(verified.get("account") or (row.config or {}).get("email") or "")}  # Google Calendar keeps its email


# Serializers ---------------------------------------------------------------------------------------


ACTIVE_TASKS = ("open", "reviewed")


def task_out(t: SalesTask, deal: SalesDeal | None, today: str, ready: list[str] | None = None) -> dict:
    """A task or plan step. `readiness`: why it cannot be reviewed or copied now (None when not computed)."""
    return {"id": t.id, "deal_id": t.deal_id, "deal_name": deal.name if deal else "", "company": deal.company if deal else "",
            "title": t.title, "channel": t.channel, "due_date": t.due_date or None, "owner_name": t.owner_name,
            "owner_email": t.owner_email, "status": t.status, "body": t.body, "note": t.note, "completed_at": _iso(t.completed_at),
            "overdue": t.status in ACTIVE_TASKS and bool(t.due_date) and t.due_date < today, "created_at": _iso(t.created_at),
            "kind": t.kind, "origin": t.origin, "plan_id": t.plan_id, "sender_role": t.sender_role,
            "recipient_name": t.recipient_name, "recipient_email": t.recipient_email, "recipient_phone": t.recipient_phone,
            "subject": t.subject, "cta": t.cta, "purpose": t.purpose, "topic_type": t.topic_type, "content_approach": t.content_approach,
            "day": t.day, "trigger": t.trigger, "reason": t.reason, "conditions": t.conditions, "do_not_send": t.do_not_send,
            "dependencies": t.dependencies, "branches": t.branches, "recipient_confirmed": t.recipient_confirmed,
            "conditions_confirmed": t.conditions_confirmed, "dependencies_confirmed": t.dependencies_confirmed,
            "evidence": t.evidence or [], "attachments": t.attachments or [], "coordination": t.coordination or [],
            "reviewed": bool(t.approval), "hold_reason": t.hold_reason, "reported_text": t.reported_text,
            "reported_at": _iso(t.reported_at), "batch_review": t.batch_review, "ends_sequence": t.ends_sequence,
            "version": t.version, "history": list(t.history or [])[-10:], "readiness": ready,
            "deal_revision": deal.revision if deal else None}


def _rows_out(db: Session, deals: list[SalesDeal]) -> list[dict]:
    ids = [d.id for d in deals]
    contacts: dict[int, int] = {}
    tasks: dict[int, list[SalesTask]] = {}
    if ids:
        contacts = dict(db.query(SalesContact.deal_id, func.count(SalesContact.id)).filter(SalesContact.deal_id.in_(ids)).group_by(SalesContact.deal_id).all())
        for t in db.query(SalesTask).filter(SalesTask.deal_id.in_(ids), SalesTask.status.in_(ACTIVE_TASKS)).all():
            tasks.setdefault(t.deal_id, []).append(t)
        from app.models import SalesAssessment

        prepared = {d for (d,) in db.query(SalesAssessment.deal_id).filter(SalesAssessment.deal_id.in_(ids)).distinct().all()}
    else:
        prepared = set()
    out = []
    for d in deals:
        open_tasks = sorted(tasks.get(d.id, []), key=lambda t: (not t.due_date, t.due_date or "", t.id))
        nxt = open_tasks[0] if open_tasks else None
        out.append({
            "id": d.id, "name": d.name, "company": d.company, "use_case": d.use_case, "stage": d.stage,
            # A HubSpot deal's stage is HubSpot's: it changes there and arrives with the next pull.
            "stage_source": "hubspot" if d.hubspot_deal_id else "loop",
            "owner_name": d.owner_name, "owner_email": d.owner_email, "milestone": d.milestone,
            "paused": bool(d.paused), "archived": bool(d.archived), "hubspot_deal_id": d.hubspot_deal_id,
            "hubspot_url": str((d.hubspot or {}).get("url") or ""), "contact_count": int(contacts.get(d.id) or 0),
            # From the HubSpot snapshot (empty for deals added by hand): amount as HubSpot sends it, close date as
            # YYYY-MM-DD, last_modified = HubSpot's own last change (ISO).
            "amount": str((d.hubspot or {}).get("amount") or ""), "currency": str((d.hubspot or {}).get("currency") or ""),
            "close_date": str((d.hubspot or {}).get("close_date") or "") or None,
            "last_modified": str((d.hubspot or {}).get("last_modified") or "") or None,
            "open_tasks": len(open_tasks), "prepared": d.id in prepared,  # has an understanding (else: "Prepare this deal")
            "next_task": {"id": nxt.id, "title": nxt.title, "due_date": nxt.due_date or None, "channel": nxt.channel} if nxt else None,
            "created_at": _iso(d.created_at), "updated_at": _iso(d.updated_at),
        })
    return out


def contact_out(c: SalesContact) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "mobile": c.mobile or "", "role": c.role,
            "department": c.department or "", "linkedin": c.linkedin, "hubspot_contact_id": c.hubspot_contact_id or "",
            "whatsapp_consent": bool(c.whatsapp_consent), "removed_from_crm": bool(c.removed_from_crm),
            "edited_fields": list(c.edited_fields or [])}


KEPT_LABELS = {"name": "Name", "company": "Company", "owner_name": "Owner"}


def _hubspot_out(d: SalesDeal) -> dict:
    """The deal's HubSpot record as last synced, and the fields the team edited in Loop that HubSpot no longer sets
    (`sales_sync._follow` keeps an edited value; the next sync leaves it alone)."""
    h = d.hubspot or {}
    synced = h.get("synced_values") or {}
    kept = [{"field": KEPT_LABELS[k], "loop": getattr(d, k), "hubspot": str(v)} for k, v in synced.items()
            if k in KEPT_LABELS and str(v or "") and getattr(d, k) and getattr(d, k) != v]
    return {**{k: h.get(k, "") for k in ("pipeline_label", "stage_label", "amount", "currency", "close_date", "url", "synced_at",
                                          "description", "last_modified", "owner_id", "portal_id")},
            "deal_id": d.hubspot_deal_id or "",
            "companies": [{"name": str(c.get("name") or ""), "domain": str(c.get("domain") or "")}
                          for c in h.get("companies") or [] if isinstance(c, dict)][:10],
            "kept_edits": kept}


def deal_detail(db: Session, d: SalesDeal) -> dict:
    today = _today()
    names = {}
    interactions = db.query(SalesInteraction).filter(SalesInteraction.deal_id == d.id).order_by(SalesInteraction.occurred_at.desc(), SalesInteraction.id.desc()).limit(200).all()
    user_ids = {i.created_by_user_id for i in interactions if i.created_by_user_id}
    if user_ids:
        names = {u.id: (u.name or u.email) for u in db.query(User).filter(User.id.in_(user_ids)).all()}
    tasks = db.query(SalesTask).filter(SalesTask.deal_id == d.id).order_by(case((SalesTask.status == "open", 0), else_=1), SalesTask.due_date, SalesTask.id).all()
    h = d.hubspot or {}
    return {
        **_rows_out(db, [d])[0],
        "notes": d.notes, "revision": d.revision, "nurture_stopped": d.nurture_stopped, "review_date": d.review_date,
        "hubspot": _hubspot_out(d) if h else None,
        "contacts": [contact_out(c) for c in db.query(SalesContact).filter(SalesContact.deal_id == d.id).order_by(SalesContact.name).all()],
        "tasks": [task_out(t, d, today) for t in tasks],
        "interactions": [{"id": i.id, "kind": i.kind, "occurred_at": _iso(i.occurred_at), "text": i.text,
                          "created_by": names.get(i.created_by_user_id, ""), "created_at": _iso(i.created_at)} for i in interactions],
    }


# Overview and lists --------------------------------------------------------------------------------


def _view(query, view: str):
    if view == "active":
        return query.filter(SalesDeal.archived.is_(False), SalesDeal.paused.is_(False))
    if view == "paused":
        return query.filter(SalesDeal.archived.is_(False), SalesDeal.paused.is_(True))
    if view == "archived":
        return query.filter(SalesDeal.archived.is_(True))
    return query


def _week_after(today: str) -> str:
    return (date.fromisoformat(today) + timedelta(days=7)).isoformat()


def _terminal_stages(session) -> list[str]:
    """The deal stages that mean won or lost (the deal's own stage names; matched as whole words)."""
    from app.services.sales_outreach import TERMINAL_STAGE

    return [s for (s,) in session.query(SalesDeal.stage).distinct().all() if s and TERMINAL_STAGE.search(s)]


def _task_view(query, view: str, today: str):
    """Today (due or overdue, and undated), Upcoming (the next 7 days), On hold (held steps, or open ones on paused
    or stopped deals), Done today, Done (everything finished). Won and lost deals leave the open views."""
    if view not in ("done", "done_today"):
        terminal = _terminal_stages(query.session)
        if terminal:
            query = query.filter(SalesDeal.stage.notin_(terminal))
    # A stopped deal keeps its internal work (the "internal only" rule); only its customer steps wait on hold.
    live = and_(SalesDeal.archived.is_(False), SalesDeal.paused.is_(False),
                or_(SalesDeal.nurture_stopped.is_(False), SalesTask.kind != "external"))
    if view == "today":
        return query.filter(SalesTask.status.in_(ACTIVE_TASKS), live, or_(SalesTask.due_date == "", SalesTask.due_date <= today))
    if view == "upcoming":
        return query.filter(SalesTask.status.in_(ACTIVE_TASKS), live, SalesTask.due_date > today, SalesTask.due_date <= _week_after(today))
    if view == "hold":
        return query.filter(SalesDeal.archived.is_(False), or_(SalesTask.status == "held", and_(
            SalesTask.status.in_(ACTIVE_TASKS), or_(SalesDeal.paused.is_(True), and_(SalesDeal.nurture_stopped.is_(True), SalesTask.kind == "external")))))
    if view == "done_today":
        start, end = _local_day_utc(today)
        return query.filter(SalesTask.status.in_(("done", "sent", "skipped")), SalesTask.completed_at >= start, SalesTask.completed_at < end)
    return query.filter(SalesTask.status.in_(("done", "sent", "skipped")))


def _local_day_utc(day: str) -> tuple[datetime, datetime]:
    """[start, end) of a workspace calendar day, as naive UTC."""
    from app.services.time_window import tz

    start = datetime.combine(date.fromisoformat(day), datetime.min.time(), tzinfo=tz())
    return (start.astimezone(timezone.utc).replace(tzinfo=None), (start + timedelta(days=1)).astimezone(timezone.utc).replace(tzinfo=None))


@router.get("")
def overview(db: Session = Depends(get_db)):
    today = _today()
    counts = {view: _view(db.query(func.count(SalesDeal.id)), view).scalar() or 0 for view in ("active", "paused", "archived", "all")}
    base = db.query(func.count(SalesTask.id)).join(SalesDeal, SalesDeal.id == SalesTask.deal_id)
    task_counts = {view: _task_view(base, view, today).scalar() or 0 for view in ("today", "upcoming", "hold", "done_today", "done")}
    task_counts["overdue"] = base.filter(SalesTask.status.in_(ACTIVE_TASKS), SalesDeal.archived.is_(False), SalesDeal.paused.is_(False),
                                         SalesTask.due_date != "", SalesTask.due_date < today).scalar() or 0
    from app.services.sales_outreach import attention

    task_counts["attention"] = sum(1 for item in attention(db) if not item["reviewed_today"])
    owners = sorted({o for (o,) in db.query(SalesDeal.owner_name).distinct().all() if o})
    config = db.query(SalesConfig).first()
    labels = {o.get("value"): o.get("label") for o in (config.stage_options if config else []) or []}
    return {
        "counts": counts, "task_counts": task_counts, "stages": _stage_filter(db), "owners": owners,
        "hubspot": _connection(db, "hubspot"), "fireflies": _connection(db, "fireflies"), "google_calendar": _connection(db, "google_calendar"),
        "gmail": _connection(db, "gmail"), "google_app": _connection(db, "google_app"), "to_review": _to_review(db),
        "config": {"configured": bool(config and config.pipeline_id and config.stage_ids),
                   "pipeline_label": config.pipeline_label if config else "",
                   "stage_labels": list(dict.fromkeys(labels.get(s, s) for s in (config.stage_ids if config else []) or [])),
                   "stages": [{"id": s, "label": labels.get(s, s)} for s in dict.fromkeys((config.stage_ids if config else []) or [])]},
    }


def _to_review(db: Session) -> int:
    """Found items waiting for a person to say which deal they belong to (one per item, not per deal offered)."""
    from app.models import SalesSource

    return db.query(func.count(func.distinct(SalesSource.external_id))).filter(SalesSource.status == "pending").scalar() or 0


UNASSIGNED = "__unassigned__"  # the owner filter's value for deals without an owner
UPDATED_DAYS = (7, 30, 90)        # Opportunities' "Last updated" choices (0 = any time)
PULL_DAYS = (7, 30, 90, 365)      # the Pull dialog's "Last updated" and "Created" choices
DealSort = Literal["updated", "close_date", "amount", "company"]
CloseFilter = Literal["", "this_month", "this_quarter", "overdue", "none"]
# Read from the deal's HubSpot snapshot with JSON accessors (JSON_EXTRACT on SQLite, ->> on Postgres).
_CLOSE = SalesDeal.hubspot["close_date"].as_string()
_AMOUNT_TEXT = SalesDeal.hubspot["amount"].as_string()
# Only a plain number is cast, so an odd value can never fail the query (Postgres refuses to cast "1,000").
_AMOUNT = case((_AMOUNT_TEXT.regexp_match(r"^-?[0-9]+(\.[0-9]+)?$"), cast(_AMOUNT_TEXT, Float)), else_=None)


def _quarter_start(day: date) -> date:
    return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def close_window(kind: str, today: date) -> tuple[date | None, date | None]:
    """[start, end) of a close-date choice, in the workspace's calendar; overdue = before today."""
    if kind == "this_month":
        start = today.replace(day=1)
        return start, _add_months(start, 1)
    if kind == "this_quarter":
        start = _quarter_start(today)
        return start, _add_months(start, 3)
    if kind == "next_quarter":
        start = _add_months(_quarter_start(today), 3)
        return start, _add_months(start, 3)
    if kind == "overdue":
        return None, today
    return None, None


def _check_days(days: int, choices: tuple[int, ...]) -> int:
    if days and days not in choices:
        raise HTTPException(status_code=422, detail="Choose one of the listed periods.")
    return days


@router.get("/deals")
def list_deals(view: Literal["active", "paused", "archived", "all"] = "active", q: str = "", stage: str = "", owner: str = "",
               updated: int = 0, close: CloseFilter = "", sort: DealSort = "updated",
               page: Page = Depends(), db: Session = Depends(get_db)):
    """Opportunities, filtered and sorted: `updated` = changed in the last 7/30/90 days (in Loop, or by the daily
    HubSpot sync), `close` = HubSpot close date, `sort` = updated (newest first), close_date (soonest first),
    amount (largest first) or company (A–Z). Deals without a close date or amount sort last."""
    query = _filtered(db.query(SalesDeal), view, q, stage, owner, _check_days(updated, UPDATED_DAYS), close)
    if sort == "close_date":
        blank = or_(_CLOSE.is_(None), _CLOSE == "")
        order = [case((blank, 1), else_=0), _CLOSE, SalesDeal.id.desc()]
    elif sort == "amount":
        order = [case((_AMOUNT.is_(None), 1), else_=0), _AMOUNT.desc(), SalesDeal.id.desc()]
    elif sort == "company":
        order = [func.lower(SalesDeal.company), SalesDeal.id]
    else:
        order = [SalesDeal.updated_at.desc(), SalesDeal.id.desc()]
    rows, next_offset = fetch(query.order_by(*order), page)
    return {"deals": _rows_out(db, rows), "next_offset": next_offset}


def _filtered(query, view: str, q: str = "", stage: str = "", owner: str = "", updated: int = 0, close: str = ""):
    """The Opportunities filters: view, search, stage, owner (UNASSIGNED = no owner), updated in the last
    `updated` days and the HubSpot close date (`close`: this_month, this_quarter, overdue, none)."""
    query = _view(query, view)
    if updated:
        query = query.filter(SalesDeal.updated_at >= datetime.utcnow() - timedelta(days=updated))
    if close == "none":
        query = query.filter(or_(_CLOSE.is_(None), _CLOSE == ""))
    elif close:
        start, end = close_window(close, now_local().date())
        query = query.filter(_CLOSE != "")
        if start:
            query = query.filter(_CLOSE >= start.isoformat())
        if end:
            query = query.filter(_CLOSE < end.isoformat())
    if q.strip():
        pattern = _like(q.strip()[:200])
        query = query.filter(or_(func.lower(SalesDeal.name).like(pattern, escape="\\"), func.lower(SalesDeal.company).like(pattern, escape="\\"),
                                 func.lower(SalesDeal.use_case).like(pattern, escape="\\"), func.lower(SalesDeal.owner_name).like(pattern, escape="\\")))
    if stage:
        query = query.filter(SalesDeal.stage == stage)
    if owner == UNASSIGNED:
        query = query.filter(or_(SalesDeal.owner_name == "", SalesDeal.owner_name.is_(None)))
    elif owner:
        query = query.filter(SalesDeal.owner_name == owner)
    return query


@router.get("/deals/facets")
def deal_facets(view: Literal["active", "paused", "archived", "all"] = "active", q: str = "", stage: str = "", owner: str = "",
                updated: int = 0, close: CloseFilter = "", db: Session = Depends(get_db)):
    """What the filters can pick, with counts: each list counts the deals the other filters leave (so choosing a
    stage shows which owners have deals in it). Only values with deals are listed, plus the one already chosen.
    Takes the same filters as GET /deals."""
    updated = _check_days(updated, UPDATED_DAYS)
    total = _filtered(db.query(func.count(SalesDeal.id)), view, q, stage, owner, updated, close).scalar() or 0
    by_stage = dict(_filtered(db.query(SalesDeal.stage, func.count(SalesDeal.id)), view, q, "", owner, updated, close).group_by(SalesDeal.stage).all())
    by_owner = dict(_filtered(db.query(SalesDeal.owner_name, func.count(SalesDeal.id)), view, q, stage, "", updated, close).group_by(SalesDeal.owner_name).all())
    order = {name: n for n, name in enumerate(stage_list(db))}
    stages = [{"value": name, "label": name, "count": int(count)} for name, count in by_stage.items() if name]
    if stage and stage not in by_stage:
        stages.append({"value": stage, "label": stage, "count": 0})
    stages.sort(key=lambda row: (order.get(row["value"], len(order)), row["value"].lower()))
    unassigned = sum(int(c) for name, c in by_owner.items() if not name)
    owners = sorted(({"value": name, "label": name, "count": int(count)} for name, count in by_owner.items() if name), key=lambda r: r["label"].lower())
    if unassigned or owner == UNASSIGNED:
        owners.append({"value": UNASSIGNED, "label": "Unassigned", "count": unassigned})
    if owner and owner != UNASSIGNED and owner not in by_owner:
        owners.append({"value": owner, "label": owner, "count": 0})
    return {"total": int(total), "stages": stages, "owners": owners}


TaskViewName = Literal["today", "attention", "upcoming", "hold", "done_today", "done"]
PURPOSE_ORDER = case((SalesTask.purpose == "customer_request", 0), (SalesTask.purpose == "customer_response", 2),
                     (SalesTask.purpose == "milestone_support", 3), else_=4)


def _my_name(db: Session, principal: Principal) -> str:
    """The member's name for matching, only when no other member of the workspace has the same name ("" otherwise):
    a shared name never hands one person's work to another."""
    from app import context
    from app.models import Membership

    name = " ".join((principal.name or "").lower().split())
    if not name:
        return ""
    with context.system():
        same = (db.query(func.count(User.id)).join(Membership, Membership.user_id == User.id)
                .filter(Membership.workspace_id == context.require().id, func.lower(User.name) == name).scalar() or 0)
    return name if same <= 1 else ""


def _mine(query, principal: Principal, name: str):
    """The member's tasks, by the handover's order: the step's owner email; else its owner name when unambiguous;
    else (no step owner, and not a Founder or Marketing step) the deal's owner email, then the deal owner's name when
    unambiguous. `name` is "" when another member has the same name."""
    email = (principal.email or "").strip().lower()
    by_name = (lambda column: func.lower(column) == name) if name else (lambda column: False)
    return query.filter(or_(
        and_(SalesTask.owner_email != "", func.lower(SalesTask.owner_email) == email),
        and_(SalesTask.owner_email == "", SalesTask.owner_name != "", by_name(SalesTask.owner_name)),
        and_(SalesTask.owner_email == "", SalesTask.owner_name == "", SalesTask.sender_role.notin_(("founder", "marketing")),
             or_(func.lower(SalesDeal.owner_email) == email, and_(SalesDeal.owner_email == "", by_name(SalesDeal.owner_name))))))


@router.get("/tasks")
def list_tasks(view: TaskViewName = "today", mine: bool = False, q: str = "", role: str = "", owner: str = "",
               page: Page = Depends(), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    from app.api.pagination import slice_rows
    from app.services import sales_outreach

    today = _today()
    if view == "attention":
        items = sales_outreach.attention(db)
        if mine:
            email, name = (principal.email or "").lower(), _my_name(db, principal)
            items = [i for i in items if (i["owner_email"] or "").lower() == email
                     or (name and not i["owner_email"] and " ".join((i["owner_name"] or "").lower().split()) == name)]
        if owner:
            items = [i for i in items if i["owner_name"] == owner]
        if q.strip():
            needle = q.strip().lower()
            items = [i for i in items if needle in f"{i['deal_name']} {i['company']} {i['title']}".lower()]
        rows, next_offset = slice_rows(items, page)
        return {"attention": rows, "tasks": [], "next_offset": next_offset}
    query = _task_view(db.query(SalesTask, SalesDeal).join(SalesDeal, SalesDeal.id == SalesTask.deal_id), view, today)
    if mine:
        query = _mine(query, principal, _my_name(db, principal))
    if role:
        query = query.filter(SalesTask.sender_role == role)
    if owner:
        query = query.filter(or_(SalesTask.owner_name == owner, and_(SalesTask.owner_name == "", SalesDeal.owner_name == owner)))
    if q.strip():
        pattern = _like(q.strip()[:200])
        query = query.filter(or_(func.lower(SalesTask.title).like(pattern, escape="\\"), func.lower(SalesDeal.name).like(pattern, escape="\\"),
                                 func.lower(SalesDeal.company).like(pattern, escape="\\")))
    if view in ("done", "done_today"):
        query = query.order_by(SalesTask.completed_at.desc(), SalesTask.id.desc())
    else:
        # Overdue first, then the customer's own requests and replies, then by day.
        query = query.order_by((SalesTask.due_date == "").asc(), (SalesTask.due_date >= today).asc(), PURPOSE_ORDER,
                               SalesTask.due_date, SalesTask.id)
    rows, next_offset = fetch(query, page)
    ctx = sales_outreach.load_context(db, [t for t, _ in rows])
    return {"tasks": [task_out(t, d, today, sales_outreach.readiness(t, d, ctx) if t.status in ACTIVE_TASKS else None) for t, d in rows],
            "next_offset": next_offset}


# Deals ---------------------------------------------------------------------------------------------


class DealIn(BaseModel):
    name: str = Field(default="", max_length=300)
    company: str = Field(min_length=1, max_length=300)
    use_case: str = Field(min_length=1, max_length=300)
    stage: str = Field(default="", max_length=40)  # empty = the first Sales stage
    owner_name: str = Field(default="", max_length=200)
    contact_name: str = Field(default="", max_length=200)
    contact_email: str = Field(default="", max_length=320)
    separate: bool = False


class DealPatch(BaseModel):
    name: str | None = Field(default=None, max_length=300)
    company: str | None = Field(default=None, max_length=300)
    use_case: str | None = Field(default=None, max_length=300)
    stage: str | None = Field(default=None, max_length=40)
    owner_name: str | None = Field(default=None, max_length=200)
    owner_email: str | None = Field(default=None, max_length=320)
    milestone: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=20000)
    paused: bool | None = None
    archived: bool | None = None
    # Link a deal (usually one added by hand) to its HubSpot deal: digits; "" removes the link.
    hubspot_deal_id: str | None = Field(default=None, max_length=40)


def _trail(db: Session, deal: SalesDeal, action: str, principal: Principal, detail: dict | None = None) -> None:
    from app.services.sales_outreach import record_trail

    record_trail(db, deal.id, action, detail, principal.email)


# Editing these changes what the deal is about: the understanding and every reviewed step are checked again.
SUBSTANCE = ("company", "use_case", "milestone", "notes", "owner_name", "owner_email")


@router.post("/deals", dependencies=[Depends(require(P.SALES))])
def create_deal(body: DealIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    company = _clean(body.company, 300)
    use_case = _clean(body.use_case, 300)
    if not company or not use_case:
        raise HTTPException(status_code=422, detail="Enter the company and the use case.")
    key = company.lower()
    matches = db.query(SalesDeal).filter(SalesDeal.account_key == key).limit(10).all()
    if matches and not body.separate:
        raise HTTPException(status_code=409, detail={
            "message": "This company already has an opportunity. Open it, or confirm this is a separate use case.",
            "matches": [{"id": m.id, "name": m.name, "use_case": m.use_case, "stage": m.stage} for m in matches]})
    email = body.contact_email.strip().lower()
    if email and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise HTTPException(status_code=422, detail="Enter a valid contact email, or leave it empty.")
    stage = _check_stage(db, body.stage) if body.stage else stage_list(db)[0]
    deal = SalesDeal(name=_clean(body.name, 300) or company, company=company, account_key=key, use_case=use_case, stage=stage,
                     owner_name=_clean(body.owner_name, 200) or principal.name or principal.email,
                     owner_email=principal.email if not body.owner_name.strip() else "")
    db.add(deal)
    db.flush()
    if body.contact_name.strip() or email:
        db.add(SalesContact(deal_id=deal.id, name=_clean(body.contact_name, 200) or email, email=email))
    db.commit()
    return deal_detail(db, deal)


@router.get("/deals/{deal_id}")
def get_deal(deal_id: int, db: Session = Depends(get_db)):
    return deal_detail(db, _deal(db, deal_id))


@router.get("/deals/{deal_id}/history")
def deal_history(deal_id: int, page: Page = Depends(), db: Session = Depends(get_db)):
    """The deal's decision trail: edits, CRM links, contacts, outcomes, plan settings and acceptances, newest first."""
    from app.models import AuditEvent
    from app.services.sales_outreach import trail_target

    _deal(db, deal_id)
    rows, next_offset = fetch(db.query(AuditEvent).filter(AuditEvent.target == trail_target(deal_id))
                              .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()), page)
    return {"events": [{"id": e.id, "action": e.action.removeprefix("sales."), "by": e.actor, "detail": e.detail or {},
                        "at": e.created_at.isoformat() if e.created_at else None} for e in rows], "next_offset": next_offset}


@router.patch("/deals/{deal_id}", dependencies=[Depends(require(P.SALES))])
def update_deal(deal_id: int, body: DealPatch, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    values = body.model_dump(exclude_none=True)
    link = values.pop("hubspot_deal_id", None)
    if link is not None and link.strip() != (deal.hubspot_deal_id or ""):
        _link_hubspot(db, deal, link.strip(), principal)
    for key in ("name", "company", "use_case"):
        if key in values:
            values[key] = _clean(values[key], 300)
            if not values[key]:
                raise HTTPException(status_code=422, detail="Name, company and use case cannot be empty.")
    if "owner_email" in values:
        values["owner_email"] = values["owner_email"].strip().lower()
    if "stage" in values and values["stage"] != deal.stage:
        if deal.hubspot_deal_id:
            raise HTTPException(status_code=422, detail="This deal's stage comes from HubSpot. Change it in HubSpot, then pull it again.")
        _check_stage(db, values["stage"])
    changed = [k for k, v in values.items() if getattr(deal, k) != v]
    for key in changed:
        setattr(deal, key, values[key])
    if "company" in values:
        deal.account_key = deal.company.lower()
    if changed:
        deal.updated_at, deal.updated_by_user_id = datetime.utcnow(), principal.user_id
        deal.revision = int(deal.revision or 0) + 1  # plan writes that read the deal before this edit are refused
        _trail(db, deal, "deal_edited", principal, {"fields": changed})
        substance = [k for k in changed if k in SUBSTANCE]
        if substance:
            from app.services.sales_outreach import take_back_reviews
            from app.services.sales_understanding import mark_stale

            why = "Deal details were edited (" + ", ".join(k.replace("_", " ") for k in substance) + ")."
            mark_stale(db, deal.id, why)
            take_back_reviews(db, deal, why, principal.email or principal.name)
    db.commit()
    return deal_detail(db, deal)


def _link_hubspot(db: Session, deal: SalesDeal, hubspot_id: str, principal: Principal) -> None:
    """Link this deal to a HubSpot deal (checked in HubSpot), or remove the link. What belongs to the deal is then
    reviewed again: the understanding is marked out of date."""
    from app.models import SalesDeletedDeal
    from app.services.sales_understanding import mark_stale

    previous = deal.hubspot_deal_id or ""
    if not hubspot_id:
        deal.hubspot_deal_id, deal.hubspot = None, {}
    else:
        if not hubspot_id.isdigit():
            raise HTTPException(status_code=422, detail="A HubSpot deal ID is a number (from the deal's HubSpot address).")
        other = db.query(SalesDeal.id, SalesDeal.name).filter(SalesDeal.hubspot_deal_id == hubspot_id, SalesDeal.id != deal.id).first()
        if other:
            raise HTTPException(status_code=409, detail=f"HubSpot deal {hubspot_id} is already linked to “{other.name}”.")
        if not hubspot.connected():
            raise HTTPException(status_code=409, detail="Connect HubSpot first (Settings → Connections → HubSpot).")
        config = db.query(SalesConfig).first()
        from app.services.sales_sync import _labels

        stage_labels, pipeline_labels = _labels(config) if config else ({}, {})
        try:
            snap = hubspot.deal_snapshot(hubspot_id, stage_labels, pipeline_labels, (config.portal_id if config else "") or "")
        except hubspot.HubSpotError as exc:
            raise HTTPException(status_code=422, detail=f"HubSpot could not open deal {hubspot_id}: {error_detail(exc, 200)}") from exc
        h = snap["hubspot"]
        deal.hubspot_deal_id = hubspot_id
        # Synced values start empty: what the team typed in Loop (name, company, owner) stays; the stage is HubSpot's.
        deal.hubspot = {**h, "synced_values": {}}
        deal.stage = (h.get("stage_label") or h.get("stage") or deal.stage or "")[:40]
        db.query(SalesDeletedDeal).filter(SalesDeletedDeal.hubspot_deal_id == hubspot_id).delete(synchronize_session=False)
    mark_stale(db, deal.id, "The HubSpot link changed: check which meetings, emails and activities belong to this deal.")
    deal.updated_at, deal.updated_by_user_id = datetime.utcnow(), principal.user_id
    deal.revision = int(deal.revision or 0) + 1
    _trail(db, deal, "crm_link_changed", principal, {"from": previous, "to": hubspot_id})


@router.delete("/deals/{deal_id}", dependencies=[Depends(require(P.SALES_ADMIN))])
def delete_deal(deal_id: int, confirmation: str = Body("", embed=True), company: str = Body("", embed=True),
                use_case: str = Body("", embed=True), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    if confirmation != "DELETE":
        raise HTTPException(status_code=422, detail="Type DELETE to confirm.")
    same = lambda a, b: " ".join(a.lower().split()) == " ".join((b or "").lower().split())  # noqa: E731
    if not same(company, deal.company) or not same(use_case, deal.use_case):
        raise HTTPException(status_code=422, detail="Type the deal's company and use case exactly, to be sure it is the right deal.")
    from app.models import Run, SalesDeletedDeal, SalesUpload

    upload_ids = [u for (u,) in db.query(SalesUpload.id).filter(SalesUpload.deal_id == deal.id).all()]
    busy = [f"sales-recover:d{deal.id}", f"sales-prepare:d{deal.id}", f"sales-check:d{deal.id}", *(f"sales-extract:up{u}" for u in upload_ids)]
    if db.query(Run.id).filter(Run.kind.in_(busy), Run.status.in_(("queued", "running"))).first():
        raise HTTPException(status_code=409, detail="This deal is being prepared, refreshed or a file is being read. Stop that or wait, then delete.")
    name = deal.name
    if deal.hubspot_deal_id and not db.query(SalesDeletedDeal.id).filter(SalesDeletedDeal.hubspot_deal_id == deal.hubspot_deal_id).first():
        # The daily sync does not bring a deleted HubSpot deal back; Pull from HubSpot still can.
        db.add(SalesDeletedDeal(hubspot_deal_id=deal.hubspot_deal_id, name=name[:300], deleted_by_user_id=principal.user_id))
    db.delete(deal)
    store.audit(db, "sales.deal_deleted", name, {"deal_id": deal_id, "uploads": len(upload_ids)}, principal.email)
    db.commit()
    warning = _remove_upload_files(upload_ids)
    return {"deleted": True, **({"warning": warning} if warning else {})}


def _remove_upload_files(upload_ids: list[int]) -> str:
    """Delete a removed deal's evidence files (their rows went with the deal). Returns a warning when some remain."""
    import shutil

    from app.storage import workspace_path

    left = 0
    for upload_id in upload_ids:
        folder = workspace_path("sales", "evidence", str(upload_id))
        try:
            shutil.rmtree(folder, ignore_errors=False) if folder.exists() else None
        except OSError:
            log.exception("could not remove evidence folder %s", folder)
            left += 1
    return f"{left} uploaded file(s) could not be removed from the server; they are no longer linked to any deal." if left else ""


# Contacts ------------------------------------------------------------------------------------------


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(default="", max_length=320)
    phone: str = Field(default="", max_length=40)
    mobile: str = Field(default="", max_length=40)
    role: str = Field(default="", max_length=200)
    department: str = Field(default="", max_length=200)
    linkedin: str = Field(default="", max_length=500)
    # The person agreed to messages on WhatsApp (a phone number alone is not consent).
    whatsapp_consent: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if value and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", value):
            raise ValueError("Enter a valid email, or leave it empty")
        return value

    @field_validator("linkedin")
    @classmethod
    def _linkedin(cls, value: str) -> str:
        from app.services.sales_matching import linkedin_profile

        return linkedin_profile(value)


CONTACT_FIELDS = ("name", "email", "phone", "mobile", "role", "department", "linkedin")


def _contact_values(body: ContactIn) -> dict:
    return {"name": _clean(body.name, 200), "email": body.email, "phone": body.phone.strip(), "mobile": body.mobile.strip(),
            "role": _clean(body.role, 200), "department": _clean(body.department, 200), "linkedin": body.linkedin}


@router.post("/deals/{deal_id}/contacts", dependencies=[Depends(require(P.SALES))])
def add_contact(deal_id: int, body: ContactIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    row = SalesContact(deal_id=deal.id, whatsapp_consent=body.whatsapp_consent, updated_by_user_id=principal.user_id, **_contact_values(body))
    db.add(row)
    deal.updated_at, deal.updated_by_user_id = datetime.utcnow(), principal.user_id
    db.flush()
    _trail(db, deal, "contact_added", principal, {"contact": row.name, "whatsapp_consent": row.whatsapp_consent})
    from app.services.sales_evidence import rematch_contact

    rematch_contact(db, deal.id, body.email)  # this person's pending meetings and emails become evidence
    db.commit()
    return contact_out(row)


@router.patch("/contacts/{contact_id}", dependencies=[Depends(require(P.SALES))])
def update_contact(contact_id: int, body: ContactIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    row = db.get(SalesContact, contact_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Contact not found.")
    changed_email = row.email != body.email
    values = _contact_values(body)
    changed = [k for k in CONTACT_FIELDS if getattr(row, k) != values[k]]
    for key in changed:
        setattr(row, key, values[key])
    if row.hubspot_contact_id and changed:
        row.edited_fields = sorted(set(row.edited_fields or []) | set(changed))  # a later HubSpot import keeps these
    consent_changed = bool(row.whatsapp_consent) != body.whatsapp_consent
    row.whatsapp_consent, row.updated_by_user_id = body.whatsapp_consent, principal.user_id
    deal = db.get(SalesDeal, row.deal_id)
    if changed or consent_changed:
        deal.updated_by_user_id = principal.user_id
        _trail(db, deal, "contact_edited", principal, {"contact": row.name, "fields": changed,
                                                         **({"whatsapp_consent": row.whatsapp_consent} if consent_changed else {})})
    if changed_email:
        from app.services.sales_evidence import rematch_contact

        rematch_contact(db, row.deal_id, body.email)
    db.commit()
    return contact_out(row)


@router.delete("/contacts/{contact_id}", dependencies=[Depends(require(P.SALES))])
def delete_contact(contact_id: int, db: Session = Depends(get_db)):
    row = db.get(SalesContact, contact_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Contact not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


# Tasks ---------------------------------------------------------------------------------------------


def _check_task(values: dict) -> dict:
    if "channel" in values and values["channel"] not in CHANNELS:
        raise HTTPException(status_code=422, detail="Choose email, WhatsApp, call or internal.")
    if "due_date" in values:
        values["due_date"] = (values["due_date"] or "").strip()
        if values["due_date"] and not DAY.match(values["due_date"]):
            raise HTTPException(status_code=422, detail="Use a date like 2026-11-20.")
    if "title" in values:
        values["title"] = _clean(values["title"], 300)
        if not values["title"]:
            raise HTTPException(status_code=422, detail="Give the task a title.")
    return values


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    channel: str = "internal"
    due_date: str | None = Field(default="", max_length=10)
    owner_name: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=20000)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    channel: str | None = None
    due_date: str | None = Field(default=None, max_length=10)
    owner_name: str | None = Field(default=None, max_length=200)
    owner_email: str | None = Field(default=None, max_length=320)
    body: str | None = Field(default=None, max_length=20000)
    status: Literal["open", "done", "skipped"] | None = None
    note: str | None = Field(default=None, max_length=20000)
    subject: str | None = Field(default=None, max_length=300)
    cta: str | None = Field(default=None, max_length=2000)
    recipient_name: str | None = Field(default=None, max_length=200)
    recipient_email: str | None = Field(default=None, max_length=320)
    recipient_phone: str | None = Field(default=None, max_length=40)
    conditions: str | None = Field(default=None, max_length=2000)
    do_not_send: str | None = Field(default=None, max_length=2000)
    dependencies: str | None = Field(default=None, max_length=2000)
    branches: str | None = Field(default=None, max_length=2000)
    recipient_confirmed: bool | None = None
    conditions_confirmed: bool | None = None
    dependencies_confirmed: bool | None = None
    attachments: list[int] | None = Field(default=None, max_length=5)  # library file ids (checked for sharing before sending)
    version: int | None = None  # the step's version the editor read (two editors never overwrite each other)


@router.post("/deals/{deal_id}/tasks", dependencies=[Depends(require(P.SALES))])
def add_task(deal_id: int, body: TaskIn, db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    values = _check_task(body.model_dump())
    row = SalesTask(deal_id=deal.id, title=values["title"], channel=values["channel"], due_date=values["due_date"],
                    owner_name=_clean(values["owner_name"], 200) or deal.owner_name, body=values["body"],
                    kind="internal" if values["channel"] == "internal" else "external", origin="person")
    db.add(row)
    deal.updated_at = datetime.utcnow()
    db.commit()
    return task_out(row, deal, _today())


@router.patch("/tasks/{task_id}", dependencies=[Depends(require(P.SALES))])
def update_task(task_id: int, body: TaskPatch, db: Session = Depends(get_db)):
    row = db.get(SalesTask, task_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    from app.services import sales_outreach

    raw = body.model_dump(exclude_none=True)
    version = raw.pop("version", None)
    values = _check_task(raw)
    if "owner_name" in values:
        values["owner_name"] = _clean(values["owner_name"], 200)
    if "owner_email" in values:
        values["owner_email"] = values["owner_email"].strip().lower()
        if values["owner_email"] and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", values["owner_email"]):
            raise HTTPException(status_code=422, detail="Enter a valid sender email, or leave it empty.")
    if "recipient_email" in values:
        values["recipient_email"] = values["recipient_email"].strip().lower()
    status = values.pop("status", None)
    deal = db.get(SalesDeal, row.deal_id)
    if row.origin == "plan" and version is None and values:
        raise HTTPException(status_code=422, detail="Send the step's version (reload the step, then edit).")
    if "attachments" in values:
        from app.models import SalesAsset

        wanted = list(dict.fromkeys(values["attachments"]))
        found = {a for (a,) in db.query(SalesAsset.id).filter(SalesAsset.id.in_(wanted or [0])).all()}
        if set(wanted) - found:
            raise HTTPException(status_code=422, detail="Attach files from the content library only.")
        if row.kind != "external" and wanted:
            raise HTTPException(status_code=422, detail="Only a message to the customer carries attachments.")
        values["attachments"] = wanted
    if status and (row.origin == "plan" or row.status in ("sent", "held", "superseded", "reviewed")):
        raise HTTPException(status_code=422, detail="Use the step's actions (review, report sent, skip, mark done) to change it.")
    try:
        if values:
            sales_outreach.edit_task(db, deal, row, values, version=version, by=_actor(db))
        if status:
            row.status = status
            row.completed_at = datetime.utcnow() if status in ("done", "skipped") else None
            sales_outreach.log(row, status, _actor(db))
            sales_outreach.bump(deal)
    except sales_outreach.RevisionConflict as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except sales_outreach.OutreachRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return task_out(row, deal, _today())


def _actor(db: Session) -> str:
    from app import context

    ctx = context.current()
    return getattr(ctx, "user_email", "") or ""


@router.delete("/tasks/{task_id}", dependencies=[Depends(require(P.SALES))])
def delete_task(task_id: int, db: Session = Depends(get_db)):
    row = db.get(SalesTask, task_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if row.origin == "plan":
        raise HTTPException(status_code=409, detail="A plan step is kept as history. Skip it instead (and say why).")
    db.delete(row)
    db.commit()
    return {"deleted": True}


# Interactions --------------------------------------------------------------------------------------


class InteractionIn(BaseModel):
    kind: str = "note"
    occurred_at: datetime
    text: str = Field(min_length=1, max_length=50000)


@router.post("/deals/{deal_id}/interactions", dependencies=[Depends(require(P.SALES))])
def add_interaction(deal_id: int, body: InteractionIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    if body.kind not in KINDS:
        raise HTTPException(status_code=422, detail="Choose note, call, meeting, email or reply.")
    when = body.occurred_at
    if when.tzinfo is not None:
        when = when.astimezone(timezone.utc).replace(tzinfo=None)
    if (when - datetime.utcnow()).total_seconds() > 120:
        raise HTTPException(status_code=422, detail="An interaction cannot be in the future.")
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Describe what happened.")
    from app.services import sales_evidence

    row = SalesInteraction(deal_id=deal.id, kind=body.kind, occurred_at=when, text=body.text.strip())
    db.add(row)
    db.flush()
    sales_evidence.note_source(db, row, principal.user_id)  # what a person logged is evidence of this deal
    deal.updated_at = datetime.utcnow()
    db.commit()
    return {"id": row.id, "kind": row.kind, "occurred_at": _iso(row.occurred_at), "text": row.text,
            "created_by": principal.name or principal.email, "created_at": _iso(row.created_at)}


# Settings and HubSpot ------------------------------------------------------------------------------


def settings_out(db: Session, config: SalesConfig | None) -> dict:
    return {
        "pipeline_id": config.pipeline_id if config else "", "pipeline_label": config.pipeline_label if config else "",
        "stage_ids": list((config.stage_ids if config else []) or []), "stage_options": list((config.stage_options if config else []) or []),
        "auto_import": bool(config.auto_import) if config else True,
        "pipeline_options": [{"value": p.get("value"), "label": p.get("label")} for p in ((config.pipeline_options if config else []) or [])],
        "hubspot": _connection(db, "hubspot"), "fireflies": _connection(db, "fireflies"), "google_calendar": _connection(db, "google_calendar"),
        "gmail": _connection(db, "gmail"), "google_app": _connection(db, "google_app"),
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return settings_out(db, db.query(SalesConfig).first())


class SettingsIn(BaseModel):
    pipeline_id: str = Field(min_length=1, max_length=80)
    stage_ids: list[str] = Field(min_length=1, max_length=50)
    # The daily sync imports new deals in these stages (None: leave as it is).
    auto_import: bool | None = None


@router.put("/settings", dependencies=[Depends(require(P.SALES_ADMIN))])
def save_settings(body: SettingsIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    config = _config(db)
    pipeline = next((p for p in config.pipeline_options or [] if p.get("value") == body.pipeline_id), None)
    if pipeline is None:
        raise HTTPException(status_code=422, detail="Load the pipelines from HubSpot and choose one of them.")
    valid = {s.get("value") for s in pipeline.get("stages") or []}
    stage_ids = list(dict.fromkeys(body.stage_ids))
    if any(s not in valid for s in stage_ids):
        raise HTTPException(status_code=422, detail="Choose stages from the selected pipeline.")
    config.pipeline_id, config.pipeline_label = body.pipeline_id, str(pipeline.get("label") or body.pipeline_id)
    config.stage_ids, config.stage_options = stage_ids, list(pipeline.get("stages") or [])
    if body.auto_import is not None:
        config.auto_import = body.auto_import
    config.updated_at = datetime.utcnow()
    store.audit(db, "sales.settings", "hubspot", {"pipeline": config.pipeline_label, "stages": len(stage_ids)}, principal.email)
    db.commit()
    return settings_out(db, config)


def _hubspot_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=error_detail(exc, 400))


@router.get("/hubspot/schema", dependencies=[Depends(require(P.SALES_ADMIN))])
def hubspot_schema(db: Session = Depends(get_db)):
    try:
        portal, rows = hubspot.portal_id(), hubspot.pipelines()
    except hubspot.HubSpotError as exc:
        raise _hubspot_error(exc) from exc
    config = _config(db)
    config.pipeline_options, config.portal_id = rows, portal
    db.commit()
    return {"portal_id": portal, "pipelines": rows}


@router.get("/hubspot/owners", dependencies=[Depends(require(P.SALES))])
def hubspot_owners(principal: Principal = Depends(current_principal)):
    """HubSpot deal owners for the Pull dialog's filter, loaded on their own: a pipeline with more than
    1,000 matching deals is refused, and the owner filter is how a salesperson narrows it. `mine` is the
    owner whose email is the signed-in member's, so the dialog can start with their own deals."""
    try:
        owners = hubspot.owners()
    except hubspot.HubSpotError as exc:
        raise _hubspot_error(exc) from exc
    email = (principal.email or "").strip().lower()
    mine = next((o["id"] for o in owners if email and o["email"] == email), "")
    ordered = sorted(owners, key=lambda o: (not o["active"], o["name"].lower()))
    return {"owners": [{"id": o["id"], "name": o["name"] + ("" if o["active"] else " (inactive)")} for o in ordered], "mine": mine}


class PreviewIn(BaseModel):
    owner_id: str = Field(default="", max_length=40)
    # One of the tracked stages, to add a large pipeline gradually; empty = every tracked stage.
    stage_id: str = Field(default="", max_length=80)
    # Narrow the HubSpot search itself (so its 10,000 cap applies to what is left). 0 / "" = any.
    updated_days: Literal[0, 7, 30, 90, 365] = 0
    created_days: Literal[0, 7, 30, 90, 365] = 0
    close: Literal["", "this_month", "this_quarter", "next_quarter", "overdue"] = ""
    sort: Literal["updated", "close_date", "amount", "name"] = "updated"


def _utc_midnight(day: date | None) -> datetime | None:
    return datetime(day.year, day.month, day.day) if day else None


@router.post("/hubspot/preview", dependencies=[Depends(require(P.SALES))])
def hubspot_preview(body: PreviewIn, db: Session = Depends(get_db)):
    config = db.query(SalesConfig).first()
    if config is None or not config.pipeline_id or not config.stage_ids:
        raise HTTPException(status_code=409, detail="Choose a HubSpot pipeline and stages in Settings → Sales first.")
    if body.owner_id and body.owner_id != "unassigned" and not body.owner_id.isdigit():
        raise HTTPException(status_code=422, detail="Choose a HubSpot owner.")
    if body.stage_id and body.stage_id not in config.stage_ids:
        raise HTTPException(status_code=422, detail="Choose one of the stages tracked in Settings → Sales.")
    now = datetime.utcnow()
    close_from, close_before = close_window(body.close, now_local().date())
    try:
        rows = hubspot.search_deals(
            config.pipeline_id, [body.stage_id] if body.stage_id else list(config.stage_ids), body.owner_id,
            updated_since=now - timedelta(days=body.updated_days) if body.updated_days else None,
            created_since=now - timedelta(days=body.created_days) if body.created_days else None,
            close_from=_utc_midnight(close_from), close_before=_utc_midnight(close_before), sort=body.sort)
    except hubspot.HubSpotError as exc:
        raise _hubspot_error(exc) from exc
    # Owner names are a nicety: a key without the owners permission still lists and imports deals.
    owner_warning = ""
    try:
        owners = hubspot.owners()
    except hubspot.HubSpotError as exc:
        owners, owner_warning = [], error_detail(exc, 400)
    ids = [str(r.get("id")) for r in rows]
    tracked = {i for (i,) in db.query(SalesDeal.hubspot_deal_id).filter(SalesDeal.hubspot_deal_id.in_(ids)).all()} if ids else set()
    names = {o["id"]: o["name"] for o in owners}
    labels = {s.get("value"): s.get("label") for s in config.stage_options or []}
    out = []
    for r in rows:
        if str(r.get("id")) in tracked:
            continue
        p = r.get("properties") or {}
        owner_id = str(p.get("hubspot_owner_id") or "")
        out.append({"id": str(r.get("id")), "name": str(p.get("dealname") or f"HubSpot deal {r.get('id')}"),
                    "stage": labels.get(str(p.get("dealstage") or ""), str(p.get("dealstage") or "")), "owner_id": owner_id,
                    "owner_name": names.get(owner_id, "Unassigned" if not owner_id else f"Owner {owner_id}"), "amount": str(p.get("amount") or ""),
                    "currency": str(p.get("deal_currency_code") or ""), "close_date": str(p.get("closedate") or "")[:10] or None,
                    "created_at": str(p.get("createdate") or "") or None, "last_modified": str(p.get("hs_lastmodifieddate") or "") or None})
    return {"total": len(rows), "tracked": len(tracked), "rows": out, "owner_warning": owner_warning,
            "owners": [{"id": o["id"], "name": o["name"] + ("" if o["active"] else " (inactive)")} for o in owners]}


class ImportIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=IMPORT_BATCH)
    # "Import & prepare": queue Prepare deal for each newly created deal (needs the workspace's AI models).
    prepare: bool = False


@router.post("/hubspot/import", dependencies=[Depends(require(P.SALES))])
def hubspot_import(body: ImportIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Import (or refresh) up to 25 HubSpot deals with their contacts and owner. The UI sends larger
    selections in batches. A deal no longer in the configured pipeline and stages is skipped."""
    config = db.query(SalesConfig).first()
    if config is None or not config.pipeline_id or not config.stage_ids:
        raise HTTPException(status_code=409, detail="Choose a HubSpot pipeline and stages in Settings → Sales first.")
    ids = list(dict.fromkeys(i.strip() for i in body.ids))
    if any(not i.isdigit() for i in ids):
        raise HTTPException(status_code=422, detail="Invalid HubSpot deal ID.")
    from app.services.sales_sync import import_deals

    try:
        result = import_deals(db, config, ids)
    except hubspot.HubSpotError as exc:
        raise _hubspot_error(exc) from exc
    created, updated, deal_ids, skipped = result["created"], result["updated"], result["deal_ids"], result["skipped"]
    if created or updated:
        store.audit(db, "sales.hubspot_import", "hubspot", {"created": created, "updated": updated, "skipped": len(skipped)}, principal.email)
        db.commit()
    prepared, prepare_note = [], ""
    if body.prepare and result.get("created_ids"):
        prepared, prepare_note = _queue_prepare(db, result["created_ids"])
    return {"created": created, "updated": updated, "deal_ids": deal_ids, "skipped": skipped, "prepared": prepared,
            **({"prepare_note": prepare_note} if prepare_note else {})}


class ImportRunIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)
    prepare: bool = False


@router.post("/hubspot/import-run", dependencies=[Depends(require(P.SALES))])
def hubspot_import_run(body: ImportRunIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Pull the chosen deals in the background (one import at a time per workspace)."""
    from app.services import jobs

    config = db.query(SalesConfig).first()
    if config is None or not config.pipeline_id or not config.stage_ids:
        raise HTTPException(status_code=409, detail="Choose a HubSpot pipeline and stages in Settings → Sales first.")
    if any(not i.strip().isdigit() for i in body.ids):
        raise HTTPException(status_code=422, detail="Invalid HubSpot deal ID.")
    if jobs.active_run(db, "sales-import") is not None:
        raise HTTPException(status_code=409, detail="Another HubSpot import is running. Wait for it to finish.")
    run = jobs.enqueue(db, "sales-import", task="sales-import", params={"ids": body.ids, "prepare": body.prepare})
    store.audit(db, "sales.hubspot_import_started", "hubspot", {"deals": len(body.ids)}, principal.email)
    db.commit()
    return {"run": jobs.job_out(run)}


@router.get("/hubspot/import-run")
def hubspot_import_status(db: Session = Depends(get_db)):
    from app.models import Run
    from app.services import jobs

    run = db.query(Run).filter(Run.kind == "sales-import").order_by(Run.id.desc()).first()
    return {"run": jobs.job_out(run), "result": (run.result or {}) if run is not None else {}}


def _queue_prepare(db: Session, deal_ids: list[int]) -> tuple[list[int], str]:
    """Queue Prepare deal for new deals, one run each (the worker takes them in order). Without AI models nothing is
    queued and the note says why; the import itself still counts."""
    from app.services import jobs
    from app.services.workspace import ai_status

    ready, why = ai_status()
    if not ready:
        return [], why
    queued = []
    for deal_id in deal_ids:
        try:
            jobs.enqueue(db, f"sales-prepare:d{deal_id}", task="sales-prepare", params={"deal_id": deal_id, "mode": "all"},
                         trigger="import")
            queued.append(deal_id)
        except Exception:
            db.rollback()
            log.exception("could not queue preparation of imported deal %s", deal_id)
    return queued, "" if len(queued) == len(deal_ids) else "Some new deals could not be queued for preparation; prepare them from their page."
