"""Sales evidence API (docs/sales-deal-desk-plan.md, phase 2): a deal's sources, the review of possible matches,
"Refresh sources" (Calendar, Fireflies, Gmail, HubSpot) and evidence uploads.

Mounted like the Sales router (`require_sales` + the `sales.opportunities` module gate: GET needs view, other methods
edit); state-changing routes also require `sales.manage`. Original texts are returned only by the single-source route;
lists carry a short snippet.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, load_only

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.database import get_db
from app.models import Run, SalesDeal, SalesRecovery, SalesSource, SalesUpload, User
from app.permissions import P, require
from app.services import jobs, sales_evidence, sales_uploads
from app.services.sales_recovery import LABELS, PROVIDERS

log = logging.getLogger(__name__)
router = APIRouter(prefix="/sales", tags=["sales"])

SNIPPET = 320
# Why a source was tied to a deal, in words people read.
REASONS = {
    "contact_email": "A contact of this deal took part",
    "company_domain": "Someone from the company's email domain took part",
    "company_name": "Mentions the company or deal",
    "several_deals": "Fits more than one deal",
    "crm_association": "Linked to this deal in HubSpot",
    "calendar_meeting": "Recording of one of this deal's meetings",
    "added": "Added by a person",
    "confirmed": "Confirmed by a person",
    "logged_before": "Logged before review existed",
}
STATUS_FILTERS = ("all", "accepted", "pending", "rejected", "retired")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _deal(db: Session, deal_id: int) -> SalesDeal:
    row = db.get(SalesDeal, deal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return row


def _source(db: Session, source_id: int) -> SalesSource:
    row = db.get(SalesSource, source_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Source not found.")
    return row


def _names(db: Session, ids: set[int | None]) -> dict[int, str]:
    from app import context

    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    with context.system():
        return {uid: (name or email) for uid, name, email in db.query(User.id, User.name, User.email).filter(User.id.in_(wanted)).all()}


def _title(title: str, snippet: str) -> str:
    if title.strip():
        return title.strip()
    first = next((line.strip() for line in (snippet or "").splitlines() if line.strip()), "")
    return (first[:117] + "…") if len(first) > 120 else (first or "Untitled")


def _people(participants: list) -> list[dict]:
    rows = [p for p in participants or [] if isinstance(p, dict)]
    rows.sort(key=lambda p: bool(p.get("internal")))  # outside people first
    return [{"email": str(p.get("email") or ""), "name": str(p.get("name") or ""), "internal": bool(p.get("internal"))} for p in rows[:12]]


def source_out(row: SalesSource, snippet: str, names: dict[int, str], others: list[dict] | None = None, *, text: str | None = None) -> dict:
    out = {
        "id": row.id, "deal_id": row.deal_id, "provider": row.provider, "provider_label": LABELS.get(row.provider) or
        {"upload": "Upload", "note": "Note"}.get(row.provider, row.provider), "kind": row.kind,
        "title": _title(row.title, snippet), "occurred_at": _iso(row.occurred_at), "ends_at": _iso(row.ends_at),
        "upcoming": bool(row.occurred_at and row.occurred_at > datetime.utcnow()),
        "status": row.status, "reason": row.match_reason, "reason_label": REASONS.get(row.match_reason, row.match_reason),
        "reason_detail": row.match_detail, "status_reason": row.status_reason, "participants": _people(row.participants),
        "direction": row.direction, "snippet": (snippet or "")[:SNIPPET], "url": row.url,
        "found_by": names.get(row.found_by_user_id or 0, ""), "decided_by": names.get(row.decided_by_user_id or 0, ""),
        "decided_at": _iso(row.decided_at), "created_at": _iso(row.created_at),
        "text_cut": bool((row.meta or {}).get("text_cut")), "other_deals": others or [],
    }
    if text is not None:
        out["text"] = text
    return out


def _snippet_column():
    return func.substr(SalesSource.text, 1, SNIPPET + 80)


_LIST_FIELDS = (SalesSource.id, SalesSource.deal_id, SalesSource.provider, SalesSource.external_id, SalesSource.kind,
                SalesSource.title, SalesSource.occurred_at, SalesSource.ends_at, SalesSource.participants, SalesSource.direction,
                SalesSource.status, SalesSource.match_reason, SalesSource.match_detail, SalesSource.status_reason,
                SalesSource.decided_by_user_id, SalesSource.decided_at, SalesSource.found_by_user_id, SalesSource.url,
                SalesSource.meta, SalesSource.created_at)


def _others(db: Session, rows: list[SalesSource]) -> dict[str, list[dict]]:
    """For pending items offered to several deals: the other deals (to choose between)."""
    keys = {r.external_id for r in rows if r.status == "pending"}
    if not keys:
        return {}
    out: dict[str, list[dict]] = {}
    for external_id, source_id, deal_id, name, company in (
            db.query(SalesSource.external_id, SalesSource.id, SalesDeal.id, SalesDeal.name, SalesDeal.company)
            .join(SalesDeal, SalesDeal.id == SalesSource.deal_id)
            .filter(SalesSource.external_id.in_(keys), SalesSource.status == "pending").all()):
        out.setdefault(external_id, []).append({"source_id": source_id, "deal_id": deal_id, "name": name, "company": company})
    return out


# Sources of one deal


@router.get("/deals/{deal_id}/sources")
def list_sources(deal_id: int, status: str = "accepted", provider: str = "", page: Page = Depends(), db: Session = Depends(get_db)):
    _deal(db, deal_id)
    if status not in STATUS_FILTERS:
        raise HTTPException(status_code=422, detail="Unknown status filter.")
    query = (db.query(SalesSource, _snippet_column()).options(load_only(*_LIST_FIELDS))
             .filter(SalesSource.deal_id == deal_id))
    if status != "all":
        query = query.filter(SalesSource.status == status)
    if provider:
        query = query.filter(SalesSource.provider == provider)
    rows, next_offset = fetch(query.order_by(SalesSource.occurred_at.desc().nullslast(), SalesSource.id.desc()), page)
    names = _names(db, {r.found_by_user_id for r, _ in rows} | {r.decided_by_user_id for r, _ in rows})
    others = _others(db, [r for r, _ in rows])
    return {"sources": [source_out(r, s, names, [o for o in others.get(r.external_id, []) if o["deal_id"] != deal_id]) for r, s in rows],
            "counts": sales_evidence.counts(db, deal_id), "next_offset": next_offset}


@router.get("/sources/{source_id}")
def get_source(source_id: int, db: Session = Depends(get_db)):
    row = _source(db, source_id)
    names = _names(db, {row.found_by_user_id, row.decided_by_user_id})
    others = [o for o in _others(db, [row]).get(row.external_id, []) if o["deal_id"] != row.deal_id]
    return source_out(row, row.text[:SNIPPET], names, others, text=row.text)


class RejectBody(BaseModel):
    reason: str = Field(default="", max_length=300)


@router.post("/sources/{source_id}/confirm", dependencies=[Depends(require(P.SALES))])
def confirm_source(source_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    row = _source(db, source_id)
    if row.status == "retired":
        raise HTTPException(status_code=409, detail="This item no longer exists at its source (for example, a cancelled meeting).")
    try:
        sales_evidence.confirm(db, row, principal.user_id)
    except sales_evidence.AlreadyDecided as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _deal(db, row.deal_id).updated_at = datetime.utcnow()
    db.commit()
    return get_source(source_id, db)


@router.post("/sources/{source_id}/reject", dependencies=[Depends(require(P.SALES))])
def reject_source(source_id: int, body: RejectBody = Body(default_factory=RejectBody), principal: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)):
    row = _source(db, source_id)
    if row.status == "retired":
        raise HTTPException(status_code=409, detail="This item no longer exists at its source.")
    sales_evidence.reject(db, row, principal.user_id, body.reason.strip())
    db.commit()
    return get_source(source_id, db)


# Review across deals


@router.get("/review")
def review(page: Page = Depends(), db: Session = Depends(get_db)):
    """Possible matches waiting for a person, one row per found item with the deals it was offered to."""
    newest = func.max(SalesSource.occurred_at)
    keys_query = (db.query(SalesSource.external_id, newest.label("at"))
                  .filter(SalesSource.status == "pending").group_by(SalesSource.external_id)
                  .order_by(newest.desc().nullslast(), SalesSource.external_id))
    keys, next_offset = fetch(keys_query, page)
    wanted = [k for k, _ in keys]
    rows = (db.query(SalesSource, _snippet_column(), SalesDeal.name, SalesDeal.company)
            .options(load_only(*_LIST_FIELDS)).join(SalesDeal, SalesDeal.id == SalesSource.deal_id)
            .filter(SalesSource.external_id.in_(wanted), SalesSource.status == "pending").all()) if wanted else []
    names = _names(db, {r.found_by_user_id for r, *_ in rows})
    grouped: dict[str, dict] = {}
    for row, snippet, deal_name, company in rows:
        item = grouped.setdefault(row.external_id, {**source_out(row, snippet, names), "deals": []})
        item["deals"].append({"source_id": row.id, "deal_id": row.deal_id, "name": deal_name, "company": company,
                              "reason_label": REASONS.get(row.match_reason, row.match_reason), "reason_detail": row.match_detail})
    return {"items": [grouped[k] for k in wanted if k in grouped], "next_offset": next_offset}


# Refresh sources


class RecoverBody(BaseModel):
    providers: list[str] = Field(default_factory=list)


def _latest_run(db: Session, deal_id: int) -> Run | None:
    return (db.query(Run).filter(Run.kind == f"sales-recover:d{deal_id}").order_by(Run.id.desc()).first())


@router.post("/deals/{deal_id}/recover", dependencies=[Depends(require(P.SALES))])
def recover(deal_id: int, body: RecoverBody = Body(default_factory=RecoverBody), db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    unknown = [p for p in body.providers if p not in PROVIDERS]
    if unknown:
        raise HTTPException(status_code=422, detail="Choose Google Calendar, Fireflies, Gmail or HubSpot.")
    from app.services.sales_runs import busy

    why = busy(db, deal.id, allow=("sales-recover",))
    if why:
        raise HTTPException(status_code=409, detail=why)
    run = jobs.enqueue(db, f"sales-recover:d{deal.id}", task="sales-recover",
                       params={"deal_id": deal.id, "providers": body.providers})
    return {"run": jobs.job_out(run)}


@router.post("/deals/{deal_id}/recover/stop", dependencies=[Depends(require(P.SALES))])
def stop_recover(deal_id: int, db: Session = Depends(get_db)):
    _deal(db, deal_id)
    run = jobs.active_run(db, f"sales-recover:d{deal_id}")
    if run is None:
        return {"run": jobs.job_out(_latest_run(db, deal_id))}
    return {"run": jobs.job_out(jobs.request_cancel(db, run))}


@router.get("/deals/{deal_id}/recovery")
def recovery(deal_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    from app.connections import store
    from app.services import fireflies, sales_limits

    _deal(db, deal_id)
    rows = {r.provider: r for r in db.query(SalesRecovery).filter(SalesRecovery.deal_id == deal_id).all()}
    providers = []
    for name in PROVIDERS:
        row = rows.get(name)
        providers.append({"provider": name, "label": LABELS[name], "status": row.status if row else "never",
                          "searched": (row.searched if row else {}) or {}, "coverage": (row.coverage if row else {}) or {},
                          "error": row.error if row else "", "finished_at": _iso(row.finished_at) if row else None,
                          "next_check_at": _iso(row.next_check_at) if row else None})
    mine = {p: bool(store.get_connection(db, p)) for p in ("google_calendar", "gmail", "fireflies")}
    budget = sales_limits.status(db, principal.user_id, "fireflies", fireflies.plan()) if principal.user_id and mine["fireflies"] else None
    return {"providers": providers, "run": jobs.job_out(_latest_run(db, deal_id)), "counts": sales_evidence.counts(db, deal_id),
            "my_connections": mine, "fireflies_budget": budget}


# Uploads


def upload_out(row: SalesUpload, stalled: bool = False) -> dict:
    return {"stalled": stalled, "id": row.id, "deal_id": row.deal_id, "filename": row.filename, "file_type": row.file_type, "size": row.size,
            "status": row.status, "method": row.method, "error": row.error, "note": row.note,
            "occurred_at": _iso(row.occurred_at), "source_id": row.source_id, "attempts": row.attempts,
            "created_at": _iso(row.created_at)}


def _needs_ai(kind: str) -> None:
    if sales_uploads.TYPES.get(kind, (0, ""))[1] == "vision":
        from app.clients.llm import AiNotConfigured
        from app.services.workspace import ai_status

        ready, why = ai_status()
        if not ready:
            raise AiNotConfigured(why)


@router.get("/deals/{deal_id}/uploads")
def list_uploads(deal_id: int, page: Page = Depends(), db: Session = Depends(get_db)):
    _deal(db, deal_id)
    rows, next_offset = fetch(db.query(SalesUpload).filter(SalesUpload.deal_id == deal_id).order_by(SalesUpload.id.desc()), page)
    return {"uploads": [upload_out(r, sales_uploads.stalled(db, r)) for r in rows], "next_offset": next_offset}


@router.post("/deals/{deal_id}/uploads", dependencies=[Depends(require(P.SALES))])
def add_upload(deal_id: int, file: UploadFile = File(...), note: str = Form(""), occurred_at: str = Form(""),
               db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    when = None
    if occurred_at.strip():
        try:
            when = datetime.fromisoformat(occurred_at.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Use a valid date and time.") from exc
        if when.tzinfo is not None:
            when = when.astimezone(timezone.utc).replace(tzinfo=None)
        if (when - datetime.utcnow()).total_seconds() > 120:
            raise HTTPException(status_code=422, detail="Evidence cannot be from the future.")
    data = file.file.read(sales_uploads.MAX_BYTES + 1)
    kind = sales_uploads.file_type(file.filename or "")
    try:
        sales_uploads.check(file.filename or "", data)
        _needs_ai(kind)
        upload = sales_uploads.save(db, deal, file.filename or "file", data, note=note[:4000], occurred_at=when)
        deal.updated_at = datetime.utcnow()
        db.commit()
    except sales_uploads.UploadRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sales_uploads.queue(db, upload)
    return upload_out(upload)


@router.post("/uploads/{upload_id}/retry", dependencies=[Depends(require(P.SALES))])
def retry_upload(upload_id: int, db: Session = Depends(get_db)):
    row = db.get(SalesUpload, upload_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    if row.status == "done":
        raise HTTPException(status_code=409, detail="This file was already read.")
    if row.status in ("queued", "extracting") and not sales_uploads.stalled(db, row):
        raise HTTPException(status_code=409, detail="This file is being read now.")
    _needs_ai(row.file_type)
    row.status, row.error = "queued", ""
    db.commit()
    sales_uploads.queue(db, row)
    return upload_out(row)


@router.get("/uploads/{upload_id}/file")
def upload_file(upload_id: int, db: Session = Depends(get_db)):
    from app.storage import from_stored

    row = db.get(SalesUpload, upload_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    path = from_stored(row.path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="The original file is no longer on the server.")
    return FileResponse(path, filename=row.filename, media_type="application/octet-stream",
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
                                 "Cache-Control": "private, no-store"})
