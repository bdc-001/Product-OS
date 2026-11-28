from datetime import datetime
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from app.clients.llm import require_ai_models
from app.auth import Principal
from app.permissions import P, allowed, require
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import context
from app import marketing_mode
from app.errors import error_detail
from app.api.common import standup_out
from app.clients.cliq import CliqClient
from app.clients.jira import JiraClient
from app.clients.llm import LLMClient
from app.config import settings
from app.database import get_db
from app.models import Evaluation, HiddenCard, JiraIssue, Standup
from app.pipelines.registry import connection_states
from app.pipelines.tasks import SECTIONS
from app.services.hidden import hidden_keys
from app.services.jobs import enqueue, get_job, job_out
from app.services.pipeline import run_pipeline, latest_briefing
from app.services.profile import load_profile
from app.services.time_window import format_local, now_local, period_for

router = APIRouter()
_HEALTH_CACHE: dict[tuple[int, int], tuple[float, dict]] = {}
_HEALTH_TTL = 15.0


def _boards() -> list[str]:
    raw = settings.jira_projects or settings.jira_allowed_projects or ""
    return [key.strip().upper() for key in raw.split(",") if key.strip()]


@router.get("/health")
def health(db: Session = Depends(get_db)):
    ws = context.require()
    now = time.monotonic()
    cache_key = (ws.id, ws.user_id or 0)  # Jira/Cliq state and the last briefing are the member's own
    cached = _HEALTH_CACHE.get(cache_key)
    if cached and now - cached[0] < _HEALTH_TTL:
        return dict(cached[1])
    from app.models import Run
    from app.services.pipeline import latest_briefing

    last = latest_briefing(db, status="completed")
    dead = None  # briefing runs are never dead-lettered; the keys stay for the UI
    last_row = db.query(Run.finished_at, Run.started_at).filter(Run.id == last.id).first() if last else None
    last_at = (last_row.finished_at or last_row.started_at) if last_row else None
    age_seconds = int((datetime.utcnow() - last_at.replace(tzinfo=None)).total_seconds()) if last_at else None
    profile = load_profile()
    payload = {
        "ok": True,
        "workspace": ws.slug,
        "jira": JiraClient().configured,
        "cliq": CliqClient().configured,
        "llm": LLMClient().configured,
        "timezone": settings.timezone,
        "now": now_local().isoformat(),
        "now_label": format_local(now_local()),
        "period": period_for(),
        "headline": "This week's actionables",
        "cliq_user_id": settings.pm_cliq_user_id or "",
        "pm_name": settings.pm_display_name or "",
        "last_run_at": last_at.isoformat() if last_at else None,
        "last_run_age_seconds": age_seconds,
        "last_run_stale": bool(age_seconds is not None and age_seconds > 3 * 3600),
        "last_run_id": last.id if last else None,
        "dead_letter": bool(dead),
        "dead_letter_error": (dead.error if dead else "") or "",
    }
    if len(_HEALTH_CACHE) > 5000:
        _HEALTH_CACHE.clear()
    _HEALTH_CACHE[cache_key] = (now, payload)
    return payload


@router.get("/platform")
def platform(db: Session = Depends(get_db)):
    profile = load_profile()
    boards = {}
    for prefix in _boards():
        boards[prefix] = (
            db.query(func.count(JiraIssue.id))
            .filter(JiraIssue.archived_at.is_(None), JiraIssue.issue_key.ilike(f"{prefix}-%"))
            .scalar()
            or 0
        )
    states = connection_states(db)
    return {
        "app_name": settings.app_name,
        "workspace": context.require().name,
        "product_name": profile.get("product_name") or "",
        "pm_display_name": settings.pm_display_name,
        "pm_cliq_user_id": settings.pm_cliq_user_id,
        "pm_cliq_mentions": settings.pm_cliq_mentions,
        "timezone": settings.timezone,
        "data_branch": profile.get("data_branch") or "",
        "boards": boards,
        "hidden_count": db.query(func.count(HiddenCard.id)).scalar() or 0,
        "connections": {"jira": "jira" in states, "cliq": "cliq" in states, "llm": "llm" in states, **{k: True for k in states}},
        "jira_base_url": settings.jira_base_url,
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    """Read-only summary for older screens; edit through /connections and /workspace."""
    profile = load_profile()
    return {
        "profile": {k: v for k, v in profile.items() if k != "people"},
        "timezone": settings.timezone,
        "connections": connection_states(db),
    }


@router.post("/pipeline/run", dependencies=[Depends(require(P.PERSONAL_SYNC)), Depends(marketing_mode.require_pm_modules), Depends(require_ai_models)])
def pipeline_run(ingest: bool = True, db: Session = Depends(get_db)):
    try:
        run = run_pipeline(db, trigger="manual", ingest=ingest)
    except Exception as exc:
        run = latest_briefing(db)
        if run is None:
            raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc
    standup = db.query(Standup).filter(Standup.run_id == run.id).one_or_none() if run else None
    evaluation = db.query(Evaluation).filter(Evaluation.standup_id == standup.id).one_or_none() if standup else None
    return {
        "run": {
            "id": run.id,
            "status": run.status,
            "window_start": run.window_start.isoformat() if run.window_start else None,
            "window_end": run.window_end.isoformat() if run.window_end else None,
            "jira_count": run.jira_count,
            "cliq_count": run.cliq_count,
            "relevant_cliq_count": run.relevant_cliq_count,
            "change_count": run.change_count,
            "insight_count": run.insight_count,
            "error": run.error,
        },
        "standup": standup_out(standup, evaluation, hidden_keys(db), db) if standup else None,
    }


@router.post("/refresh", dependencies=[Depends(require(P.PIPELINES_RUN))])
def platform_refresh(db: Session = Depends(get_db)):
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "refresh")))


@router.get("/jobs/{job_id}")
def job_status(job_id: int, db: Session = Depends(get_db)):
    row = get_job(db, job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return job_out(row)


# Jira, Cliq, the roadmap and the overview are the member's own data (their own run, with their keys);
# the rest are workspace jobs.
PERSONAL_SECTIONS = frozenset({"jira", "cliq", "roadmap", "overview"})
# The module a refresh belongs to (app/access.py): a role without it cannot refresh it.
SECTION_MODULES = {"jira": "product.jira", "cliq": "product.cliq", "overview": "product.briefing", "roadmap": "product.roadmap",
                   "codebase": "product.codebase", "competitors": "marketing.market_watch"}
SECTION_PERMISSIONS = {"jira": P.PERSONAL_SYNC, "cliq": P.PERSONAL_SYNC, "overview": P.PERSONAL_SYNC, "roadmap": P.PERSONAL_SYNC,
                       "codebase": P.CODEBASE, "competitors": P.MARKET_WATCH}


@router.post("/refresh/{section}")
def refresh_section(section: str, principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    if section not in SECTIONS:
        raise HTTPException(400, "Unknown refresh section")
    if section in marketing_mode.HIDDEN_SECTIONS and marketing_mode.is_on(db, principal.workspace_id):
        raise HTTPException(404, marketing_mode.NOT_AVAILABLE)
    if not allowed(principal.role, SECTION_PERMISSIONS.get(section, P.PIPELINES_RUN)):
        raise HTTPException(403, "Your role cannot refresh this. Ask a workspace admin.")
    from app import access

    module = SECTION_MODULES.get(section)
    if module and not access.at_least(module, "view", principal.role):
        raise HTTPException(403, "Your role has no access to this section. Ask a workspace admin.")
    task = f"refresh-{section}"
    kind = f"{task}:u{principal.user_id}" if section in PERSONAL_SECTIONS else task
    return JSONResponse(status_code=202, content=job_out(enqueue(db, kind, task=task)))


@router.get("/workspace/summary")
def workspace_summary(db: Session = Depends(get_db)):
    # Cheap shell data: no ticket hydration, code indexing, or external requests.
    profile = load_profile()
    return {**health(db), "pm_display_name": settings.pm_display_name, "data_branch": profile.get("data_branch") or ""}
