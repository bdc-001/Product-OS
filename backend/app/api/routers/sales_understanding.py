"""Deal understanding API (docs/sales-deal-desk-plan.md, phase 3): Prepare deal, the understanding and its versions,
people, and the preparation issue log.

Mounted like the Sales router (`require_sales` + the `sales.opportunities` module gate); state-changing routes also
require `sales.manage`. Prepare needs the workspace's AI models (409 `ai_not_configured` otherwise).
"""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.database import get_db
from app.models import (SalesAssessment, SalesBelief, SalesContact, SalesDeal, SalesFact, SalesIssue, SalesPerson,
                        SalesSource)
from app.permissions import P, require
from app.services import jobs, sales_issues, sales_understanding as su
from app.services.sales_outreach import record_trail

router = APIRouter(prefix="/sales", tags=["sales"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _deal(db: Session, deal_id: int) -> SalesDeal:
    row = db.get(SalesDeal, deal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return row


def person_out(p: SalesPerson) -> dict:
    return {"id": p.id, "name": p.name, "email": p.email, "phone": p.phone, "linkedin": p.linkedin, "affiliation": p.affiliation,
            "role": p.role, "buying_role": p.buying_role, "identity": p.identity, "priorities": p.priorities,
            "concerns": p.concerns, "restrictions": p.restrictions, "relationship_owner": p.relationship_owner,
            "evidence": p.evidence or [], "origin": p.origin, "edited_fields": p.edited_fields or [], "current": p.current,
            "contact_id": p.contact_id, "whatsapp_consent": bool(p.whatsapp_consent)}


def _run(db: Session, deal_id: int):
    from app.models import Run

    return jobs.job_out(db.query(Run).filter(Run.kind == f"sales-prepare:d{deal_id}").order_by(Run.id.desc()).first())


# Prepare


class PrepareBody(BaseModel):
    mode: str = "all"


@router.post("/deals/{deal_id}/prepare", dependencies=[Depends(require(P.SALES))])
def prepare(deal_id: int, body: PrepareBody = Body(default_factory=PrepareBody), db: Session = Depends(get_db)):
    from app.services.sales_prepare import MODES

    deal = _deal(db, deal_id)
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail="Choose all, understand or regenerate.")
    from app.services.sales_runs import busy

    why = busy(db, deal.id, allow=("sales-prepare",))
    if why:
        raise HTTPException(status_code=409, detail=why)
    run = jobs.enqueue(db, f"sales-prepare:d{deal.id}", task="sales-prepare", params={"deal_id": deal.id, "mode": body.mode})
    return {"run": jobs.job_out(run)}


@router.post("/deals/{deal_id}/prepare/stop", dependencies=[Depends(require(P.SALES))])
def stop(deal_id: int, db: Session = Depends(get_db)):
    _deal(db, deal_id)
    run = jobs.active_run(db, f"sales-prepare:d{deal_id}")
    return {"run": jobs.job_out(jobs.request_cancel(db, run)) if run is not None else _run(db, deal_id)}


# The understanding


@router.get("/deals/{deal_id}/understanding")
def understanding(deal_id: int, version: int = 0, db: Session = Depends(get_db)):
    _deal(db, deal_id)
    versions = (db.query(SalesAssessment.id, SalesAssessment.version, SalesAssessment.status, SalesAssessment.created_at)
                .filter(SalesAssessment.deal_id == deal_id).order_by(SalesAssessment.version.desc()).limit(50).all())
    query = db.query(SalesAssessment).filter(SalesAssessment.deal_id == deal_id)
    assessment = (query.filter(SalesAssessment.version == version).one_or_none() if version
                  else query.order_by(SalesAssessment.version.desc()).first())
    people = (db.query(SalesPerson).filter(SalesPerson.deal_id == deal_id)
              .order_by(SalesPerson.current.desc(), SalesPerson.affiliation, SalesPerson.name).all())
    issues = (db.query(SalesIssue).filter(SalesIssue.deal_id == deal_id, SalesIssue.state == "open")
              .order_by(SalesIssue.last_seen.desc()).limit(10).all())
    out = {"deal_id": deal_id, "dimensions": [{"id": d, "label": su.dimension_labels()[d]} for d in su.DIMENSIONS],
           "has_conversation": su.has_conversation(db, deal_id), "run": _run(db, deal_id),
           "versions": [{"id": i, "version": v, "status": s, "created_at": _iso(c)} for i, v, s, c in versions],
           "people": [person_out(p) for p in people], "issues": [sales_issues.out(i) for i in issues], "assessment": None}
    if assessment is None:
        return out
    beliefs = db.query(SalesBelief).filter(SalesBelief.assessment_id == assessment.id).order_by(SalesBelief.id).all()
    facts = (db.query(SalesFact).filter(SalesFact.assessment_id == assessment.id)
             .order_by(SalesFact.kind, SalesFact.position).all())
    cited = {ref.get("source_id") for b in beliefs for ref in b.evidence or []} | {f.source_id for f in facts}
    cited |= {ref.get("source_id") for r in assessment.risks or [] for ref in r.get("evidence") or []}
    cited |= {ref.get("source_id") for ref in (assessment.commercials or {}).get("evidence") or []}
    cited |= {ref.get("source_id") for p in people for ref in p.evidence or []}
    cited.discard(None)
    sources = {sid: {"title": t or "Untitled", "provider": pr, "occurred_at": _iso(w), "status": st}
               for sid, t, pr, w, st in db.query(SalesSource.id, SalesSource.title, SalesSource.provider, SalesSource.occurred_at,
                                                 SalesSource.status).filter(SalesSource.id.in_(cited)).all()} if cited else {}
    out["assessment"] = {
        "id": assessment.id, "version": assessment.version, "status": assessment.status, "stale_reason": assessment.stale_reason,
        "relationship_state": assessment.relationship_state, "decision": assessment.decision, "milestone": assessment.milestone,
        "thesis": assessment.thesis, "commercials": assessment.commercials or {}, "risks": assessment.risks or [],
        "unknowns": assessment.unknowns or [], "coverage": assessment.coverage or {}, "model": assessment.model,
        "created_at": _iso(assessment.created_at), "accepted_at": _iso(assessment.accepted_at),
        "beliefs": [belief_out(b) for b in beliefs],
        "facts": [{"text": f.text, "category": f.category, "source_id": f.source_id, "quote": f.quote} for f in facts if f.kind == "fact"],
        "timeline": [{"text": f.text, "day": f.day, "source_id": f.source_id, "quote": f.quote} for f in facts if f.kind == "timeline"],
        "sources": {str(k): v for k, v in sources.items()},
    }
    return out


@router.post("/assessments/{assessment_id}/accept", dependencies=[Depends(require(P.SALES))])
def accept(assessment_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    row = db.get(SalesAssessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Understanding not found.")
    if row.status == "stale":
        raise HTTPException(status_code=409, detail="The evidence changed after this was written. Prepare the deal again first.")
    if row.status == "superseded":
        raise HTTPException(status_code=409, detail="A newer version exists. Accept that one instead.")
    if row.status == "draft":
        row.status, row.accepted_by_user_id, row.accepted_at = "accepted", principal.user_id, datetime.utcnow()
        record_trail(db, row.deal_id, "understanding_accepted", {"version": row.version}, principal.email)
        db.commit()
    return {"id": row.id, "status": row.status, "accepted_at": _iso(row.accepted_at)}


def belief_out(b: SalesBelief) -> dict:
    return {"id": b.id, "person_id": b.person_id, "dimension": b.dimension, "state": b.state, "confidence": b.confidence,
            "missing": b.missing, "contradiction": b.contradiction, "intervention": b.intervention, "evidence": b.evidence or [],
            "set_by": b.set_by or "", "reason": b.reason or ""}


class BeliefBody(BaseModel):
    state: str
    reason: str = Field(default="", max_length=2000)
    evidence: list[dict] = Field(default_factory=list, max_length=10)  # [{"source_id", "quote"}]


@router.put("/beliefs/{belief_id}", dependencies=[Depends(require(P.SALES))])
def set_belief(belief_id: int, body: BeliefBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """A person sets where someone stands on a belief. Strong, partial or weak need a quote that is word for word in an
    accepted source of this deal; not applicable needs a reason. Kept on later understandings of the deal."""
    belief = db.get(SalesBelief, belief_id)
    assessment = db.get(SalesAssessment, belief.assessment_id) if belief else None
    if belief is None or assessment is None:
        raise HTTPException(status_code=404, detail="Belief not found.")
    if assessment.status == "superseded":
        raise HTTPException(status_code=409, detail="A newer understanding exists. Set the belief there.")
    if body.state not in ("strong", "partial", "weak", "unknown", "not_applicable"):
        raise HTTPException(status_code=422, detail="Choose strong, partial, weak, unknown or not applicable.")
    reason = body.reason.strip()
    if body.state == "not_applicable" and len(reason) < 10:
        raise HTTPException(status_code=422, detail="Say why this belief does not apply (at least 10 characters).")
    evidence = []
    for ref in body.evidence:
        quote = " ".join(str(ref.get("quote") or "").split())
        try:
            source = db.get(SalesSource, int(ref.get("source_id")))
        except (TypeError, ValueError):
            source = None
        if source is None or source.deal_id != assessment.deal_id or source.status != "accepted":
            raise HTTPException(status_code=422, detail="Evidence must come from an accepted source of this deal.")
        if len(quote) < 8 or quote.lower() not in " ".join((source.text or "").split()).lower():
            raise HTTPException(status_code=422, detail=f"The quote is not word for word in “{source.title[:80]}”.")
        evidence.append({"source_id": source.id, "quote": quote[:400]})
    if body.state in ("strong", "partial", "weak") and not evidence:
        raise HTTPException(status_code=422, detail="Add at least one quote from the deal's sources.")
    before = belief.state
    belief.state, belief.evidence, belief.reason = body.state, evidence, reason
    belief.confidence = "unknown" if body.state in ("unknown", "not_applicable") else belief.confidence
    belief.set_by = (principal.name or principal.email or "a person")[:320]
    record_trail(db, assessment.deal_id, "belief_set", {"dimension": belief.dimension, "from": before, "to": body.state,
                                                        "person_id": belief.person_id}, principal.email)
    db.commit()
    return belief_out(belief)


# People


class PersonBody(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)
    linkedin: str | None = Field(default=None, max_length=500)
    affiliation: str | None = None
    role: str | None = Field(default=None, max_length=200)
    buying_role: str | None = None
    identity: str | None = None
    priorities: str | None = Field(default=None, max_length=2000)
    concerns: str | None = Field(default=None, max_length=2000)
    restrictions: str | None = Field(default=None, max_length=2000)
    relationship_owner: str | None = Field(default=None, max_length=200)
    whatsapp_consent: bool | None = None  # the person agreed to WhatsApp messages (a phone number alone is not consent)


def _clean_person(body: PersonBody) -> dict:
    values = {k: v.strip() if isinstance(v, str) else v for k, v in body.model_dump(exclude_none=True).items()}
    if "email" in values:
        values["email"] = values["email"].lower()
        if values["email"] and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", values["email"]):
            raise HTTPException(status_code=422, detail="Enter a valid email, or leave it empty.")
    if "linkedin" in values:
        from app.services.sales_matching import linkedin_profile

        try:
            values["linkedin"] = linkedin_profile(values["linkedin"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    for key, allowed in (("affiliation", su.AFFILIATIONS), ("buying_role", su.BUYING_ROLES),
                         ("identity", ("unconfirmed", "owner-confirmed", "source-verified"))):
        if key in values and values[key] not in allowed:
            raise HTTPException(status_code=422, detail=f"Choose a listed {key.replace('_', ' ')}.")
    if values.get("affiliation") == "own_team":
        values["buying_role"] = "unknown"  # the seller's own people are never buyers
    if "name" in values and not values["name"]:
        raise HTTPException(status_code=422, detail="A person needs a name.")
    return values


UNDERSTANDING_FIELDS = {"name", "affiliation", "role", "buying_role", "priorities", "concerns", "restrictions"}


@router.patch("/people/{person_id}", dependencies=[Depends(require(P.SALES))])
def update_person(person_id: int, body: PersonBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    person = db.get(SalesPerson, person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="Person not found.")
    values = _clean_person(body)
    changed = [k for k, v in values.items() if getattr(person, k) != v]
    if not changed:
        return person_out(person)
    if "email" in values and values["email"] and values["email"] != person.person_key:
        clash = db.query(SalesPerson.id).filter(SalesPerson.deal_id == person.deal_id, SalesPerson.person_key == values["email"],
                                                SalesPerson.id != person.id).first()
        if clash:
            raise HTTPException(status_code=409, detail="Another person on this deal already has that email.")
        person.person_key = values["email"]
    for key in changed:
        setattr(person, key, values[key])
    person.edited_fields = sorted(set(person.edited_fields or []) | set(changed))  # never overwritten by the model
    person.current = True
    record_trail(db, person.deal_id, "person_edited", {"person": person.name, "fields": changed}, principal.email)
    if set(changed) & UNDERSTANDING_FIELDS:  # a phone or email fix does not change what the deal means
        su.mark_stale(db, person.deal_id, "People were edited.")
    db.commit()
    return person_out(person)


@router.post("/deals/{deal_id}/people", dependencies=[Depends(require(P.SALES))])
def add_person(deal_id: int, body: PersonBody, db: Session = Depends(get_db)):
    deal = _deal(db, deal_id)
    values = _clean_person(body)
    if not values.get("name"):
        raise HTTPException(status_code=422, detail="A person needs a name.")
    key = su.person_key(values["name"], values.get("email", ""))
    if db.query(SalesPerson.id).filter(SalesPerson.deal_id == deal.id, SalesPerson.person_key == key).first():
        raise HTTPException(status_code=409, detail="This person is already on the deal.")
    contact = (db.query(SalesContact).filter(SalesContact.deal_id == deal.id, SalesContact.email == values["email"]).first()
               if values.get("email") else None)
    person = SalesPerson(deal_id=deal.id, person_key=key, origin="person", edited_fields=sorted(values),
                         contact_id=contact.id if contact else None, **values)
    db.add(person)
    su.mark_stale(db, deal.id, "People were edited.")
    db.commit()
    return person_out(person)


# Issues


@router.get("/issues", dependencies=[Depends(require(P.SALES_ADMIN))])
def list_issues(state: str = "open", deal_id: int = 0, page: Page = Depends(), db: Session = Depends(get_db)):
    if state not in ("open", "resolved", "all"):
        raise HTTPException(status_code=422, detail="Choose open, resolved or all.")
    query = db.query(SalesIssue, SalesDeal.name).outerjoin(SalesDeal, SalesDeal.id == SalesIssue.deal_id)  # NULL deal: a HubSpot pull
    if state != "all":
        query = query.filter(SalesIssue.state == state)
    if deal_id:
        query = query.filter(SalesIssue.deal_id == deal_id)
    rows, next_offset = fetch(query.order_by(SalesIssue.last_seen.desc(), SalesIssue.id.desc()), page)
    # Failed or orphaned (lease-expired) sales runs no ticket names: read only, on the first page (not paged).
    runs = sales_issues.unticketed(db, deal_id=deal_id) if page.offset == 0 and state != "resolved" else []
    return {"issues": [sales_issues.out(issue, name or ("HubSpot import" if issue.deal_id is None else "")) for issue, name in rows],
            "runs": runs, "next_offset": next_offset}
