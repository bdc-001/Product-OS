"""Competitor radar, parity, pricing, and market sensing APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from app.clients.llm import require_ai_models
from app.permissions import P, allowed, require
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.errors import error_detail
from app.database import get_db
from app.marketing_mode import require_pm_modules
from app.auth import Principal, current_principal
from app.models import Competitor, MarketTopic, ParityCapability
from app.services import competitive as svc
from app.services.jobs import enqueue, job_out

router = APIRouter(tags=["competitors"])


class CompetitorBody(BaseModel):
    name: str = ""
    slug: str = ""
    aliases: list[str] = Field(default_factory=list)
    website: str = ""
    changelog_url: str = ""
    blog_url: str = ""
    pricing_url: str = ""
    g2_url: str = ""
    notes: str = ""
    active: bool | None = None


class AffectsBody(BaseModel):
    affects_roadmap: str = "watch"


class ParityCellBody(BaseModel):
    competitor_slug: str
    level: str = "unknown"


class CapabilityBody(BaseModel):
    name: str
    epic_key: str = ""
    notes: str = ""


class TopicBody(BaseModel):
    label: str = ""
    core: bool = False
    weight: int = 20
    words: list[str] = Field(default_factory=list)
    core_with: list[str] = Field(default_factory=list)


class MarketSettingsBody(BaseModel):
    focus: str = Field("", max_length=1000)
    topics: list[TopicBody] = Field(default_factory=list)
    ambiguous_names: list[str] = Field(default_factory=list)
    news_terms: list[str] = Field(default_factory=list)
    news_region: str = ""


def _market_settings_out(db: Session, principal: Principal) -> dict:
    from app.services.news_relevance import MAX_TOPICS, MAX_WORDS, profile_topics, workspace_settings
    from app.services.profile import load_profile

    profile = load_profile()
    rows = db.query(MarketTopic).order_by(MarketTopic.position, MarketTopic.id).all()
    return {
        "focus": profile.get("competitor_focus") or "",
        "topics": [{"label": r.label, "core": bool(r.core), "weight": r.weight, "words": list(r.words or []),
                    "core_with": list(r.core_with or [])} for r in rows],
        # What a workspace without topics is scored against (also offered as a start).
        "profile_topics": profile_topics(profile),
        **workspace_settings(db),
        "timezone_region": svc._news_region(None),
        "limits": {"topics": MAX_TOPICS, "words": MAX_WORDS},
        "can_edit": allowed(principal.role, P.MARKET_WATCH),
    }


@router.get("/competitors/settings")
def market_settings_view(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """The workspace's market (Settings → Market watch): focus, topics and news settings."""
    return _market_settings_out(db, principal)


@router.put("/competitors/settings")
def market_settings_save(body: MarketSettingsBody, principal: Principal = Depends(require(P.MARKET_WATCH)), db: Session = Depends(get_db)):
    from datetime import datetime

    from app.connections import store
    from app.services.news_relevance import MAX_TOPICS, clean_settings, clean_topic
    from app.workspaces import save_profile

    if len(body.topics) > MAX_TOPICS:
        raise HTTPException(422, f"Keep at most {MAX_TOPICS} topics.")
    from app.services.news_relevance import MAX_POINTS

    if any(not 0 <= t.weight <= MAX_POINTS for t in body.topics):
        raise HTTPException(422, f"Give each topic 0 to {MAX_POINTS} points.")
    topics = []
    for raw in body.topics:
        topic = clean_topic(raw.model_dump())
        if topic is None:
            raise HTTPException(422, f"Topic \"{raw.label or 'without a name'}\" needs a name and at least one word.")
        topics.append(topic)
    if len({t["label"].lower() for t in topics}) != len(topics):
        raise HTTPException(422, "Give each topic its own name.")
    region = body.news_region.strip().upper()
    if region and len(region) != 2:
        raise HTTPException(422, "Choose a news region from the list.")
    db.query(MarketTopic).delete(synchronize_session=False)
    now = datetime.utcnow()
    for position, topic in enumerate(topics, start=1):
        db.add(MarketTopic(position=position, updated_at=now, **topic))
    settings = clean_settings({"ambiguous_names": body.ambiguous_names[:200], "news_terms": body.news_terms[:40], "news_region": region})
    ws = store.workspace_row(db)
    ws.market_ambiguous_names, ws.market_news_terms, ws.market_news_region = (
        settings["ambiguous_names"], settings["news_terms"], settings["news_region"])
    save_profile(db, {"competitor_focus": body.focus.strip()}, actor=principal.email)  # commits the columns too
    return _market_settings_out(db, principal)


@router.get("/competitors")
def competitors_home(db: Session = Depends(get_db)):
    svc.ensure_seeded(db)
    rivals = [svc.competitor_out(c) for c in db.query(Competitor).order_by(Competitor.name.asc()).all()]
    digest = svc.digest(db)
    return {
        "competitors": rivals,
        "digest": digest,
        "counts": {
            "rivals": len(rivals),
            "shipped": len(digest.get("shipped") or []),
            "pricing": len(digest.get("pricing") or []),
            "ask_eng": len(digest.get("ask_eng") or []),
        },
    }


@router.post("/competitors", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_create(body: CompetitorBody, db: Session = Depends(get_db)):
    try:
        row = svc.upsert_competitor(db, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    return svc.competitor_out(row)


@router.patch("/competitors/{competitor_id}", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_update(competitor_id: int, body: CompetitorBody, db: Session = Depends(get_db)):
    try:
        row = svc.upsert_competitor(db, body.model_dump(exclude_unset=True), competitor_id=competitor_id)
    except ValueError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc) else 400, detail=error_detail(exc, 500)) from exc
    return svc.competitor_out(row)


@router.delete("/competitors/{competitor_id}", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_delete(competitor_id: int, db: Session = Depends(get_db)):
    row = db.query(Competitor).filter(Competitor.id == competitor_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="competitor not found")
    row.active = False
    db.commit()
    return {"ok": True, "id": competitor_id}


@router.get("/competitors/digest")
def competitors_digest(db: Session = Depends(get_db)):
    return svc.digest(db)


@router.get("/competitors/parity")
def competitors_parity(db: Session = Depends(get_db)):
    return svc.parity_matrix(db)


@router.post("/competitors/parity/capabilities", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_add_capability(body: CapabilityBody, db: Session = Depends(get_db)):
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    svc.ensure_seeded(db)
    existing = db.query(ParityCapability).filter(ParityCapability.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail="capability already exists")
    row = ParityCapability(
        name=name[:256],
        source="manual",
        epic_key=(body.epic_key or "")[:32],
        notes=(body.notes or "")[:2000],
        coverage={},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "epic_key": row.epic_key, "coverage": row.coverage or {}}


@router.post("/competitors/parity/{capability_id}", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_parity_cell(capability_id: int, body: ParityCellBody, db: Session = Depends(get_db)):
    try:
        row = svc.set_parity_cell(db, capability_id, body.competitor_slug, body.level)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    return {"id": row.id, "name": row.name, "coverage": row.coverage or {}}


@router.get("/competitors/pricing")
def competitors_pricing(db: Session = Depends(get_db)):
    return svc.pricing_history(db)


@router.get("/competitors/market")
def competitors_market(category: str | None = None, db: Session = Depends(get_db)):
    if category and category not in {"industry", "compliance", "integration"}:
        raise HTTPException(status_code=400, detail="category must be industry|compliance|integration")
    return svc.market_overview(db, category=category)


@router.post("/competitors/market/{signal_id}/affects", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_market_affects(signal_id: int, body: AffectsBody, db: Session = Depends(get_db)):
    try:
        row = svc.set_market_affects(db, signal_id, body.affects_roadmap)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    return svc.market_signal_out(row)


@router.post("/competitors/refresh", dependencies=[Depends(require(P.MARKET_WATCH))])
def competitors_refresh(db: Session = Depends(get_db)):
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "competitive_refresh")))


@router.get("/competitors/signals")
def competitors_signals(view: str = "news", q: str = "", rival: int = 0, focus: str = "all", snapshots: bool = False, tag: str = "all", starred: bool = False, show_all: bool = False, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    if view not in {"news", "features", "ai", "industry", "all"}: raise HTTPException(400, "Unknown view")
    return svc.signal_feed(db, view, q, rival, focus, offset, limit, snapshots, tag, starred, show_all)


class StarBody(BaseModel):
    starred: bool = True


@router.post("/competitors/signals/{signal_id}/star", dependencies=[Depends(require(P.MARKET_WATCH))])
def star_news(signal_id: int, body: StarBody, db: Session = Depends(get_db)):
    try:
        return svc.set_starred(db, signal_id, body.starred)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc


# A Copilot plan for a Jira ticket: product management, so not in marketing-only mode.
@router.post("/competitors/signals/{signal_id}/ticket", dependencies=[Depends(require(P.CONTENT)), Depends(require_pm_modules), Depends(require_ai_models)])
def news_ticket(signal_id: int, db: Session = Depends(get_db)):
    from app.services.news_ticket import prepare_ticket
    try: return prepare_ticket(db, signal_id)
    except ValueError as exc: raise HTTPException(404, str(exc)) from exc


@router.post("/competitors/ai/refresh", dependencies=[Depends(require(P.MARKET_WATCH))])
def refresh_ai(db: Session = Depends(get_db)):
    from app.models import MarketWatch
    def work(session, set_step):
        svc.ensure_seeded(session)
        results = []
        for watch in session.query(MarketWatch).filter(MarketWatch.category == "ai", MarketWatch.active.is_(True)):
            set_step("ai", {"status": "running", "source": watch.name})
            results.append(svc._fetch_watch(session, watch))
        failed = [r for r in results if r.get("error")]
        created = sum(int(r.get("signals_created") or 0) for r in results)
        # One flaky feed must not fail the whole Refresh AI job.
        ok = len(failed) < len(results)
        error = ""
        if failed and ok:
            names = ", ".join(r.get("watch") or "source" for r in failed[:4])
            error = f"Refreshed {created} items; {len(failed)} source(s) unavailable ({names})."
        elif failed and not ok:
            error = "All AI news sources failed. Retry in a minute."
        set_step("ai", {"status": "done", "ok": ok, "created": created, "failed": len(failed)})
        return {"ok": ok, "sources": results, "created": created, "failed": len(failed), "error": error}
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "ai-news", work)))
