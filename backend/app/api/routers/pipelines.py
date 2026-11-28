"""Pipelines catalog, per-workspace pipeline settings and schedules, and run history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from app.permissions import P, allowed, require
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import or_
from sqlalchemy.orm import Session, defer

from app.api.pagination import MAX_PAGE_SIZE, PAGE_SIZE
from app.errors import error_detail
from app import marketing_mode
from app.auth import Principal, current_principal
from app.connections import store
from app.database import get_db
from app.models import PipelineConfig, Run
from app.pipelines.registry import (
    BY_ID,
    CATEGORY_LABELS,
    SYNC_EVERYTHING,
    SYNC_JOBS,
    SYNC_JOBS_KEY,
    SYNC_RUNNERS,
    PipelineNotReady,
    catalog,
    config_for,
    get_pipeline,
    saved_sync_jobs,
    start_pipeline,
    sync_everything_out,
    touch_config,
    visible_pipelines,
)
from app.pipelines.scheduler import next_fire, valid_schedule
from app.services.jobs import get_job, job_out, request_cancel, retry_run, run_detail

router = APIRouter()
# Run lists skip the two large JSON columns (the run detail endpoint returns them).
LIGHT_RUN = (defer(Run.logs), defer(Run.cost))


class PipelinePatch(BaseModel):
    enabled: bool | None = None
    schedule: str | None = None
    schedule_enabled: bool | None = None
    settings: dict | None = None


class RunBody(BaseModel):
    params: dict = {}


class SyncJobBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    included: StrictBool


def _with_next(item: dict, tz: str) -> dict:
    nxt = None
    if item.get("schedule_enabled") and item.get("schedule"):
        try:
            from datetime import datetime

            fire = next_fire(item["schedule"], tz, datetime.utcnow())
            nxt = fire.isoformat() + "Z" if fire else None
        except (ValueError, TypeError):
            nxt = None
    return {**item, "next_run_at": nxt}


@router.get("/pipelines")
def list_pipelines(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    tz = store.workspace_row(db).timezone
    items = [_with_next(item, tz) for item in catalog(db)]
    # What Sync everything runs (Settings → Pipelines → Sync shows one row per job, in Loop's run order) and what can
    # still join; `sync_components` is the same list's ids, for older clients.
    sync = sync_everything_out(db, {item["id"] for item in items})
    return {"pipelines": items, "categories": CATEGORY_LABELS, "can_edit": allowed(principal.role, P.PIPELINES_CONFIG),
            "can_run": allowed(principal.role, P.PIPELINES_RUN), "timezone": tz, "sync_everything": sync,
            "sync_components": [job["id"] for job in sync["jobs"]]}


def _one(db: Session, pipeline_id: str) -> dict:
    if pipeline_id not in BY_ID or marketing_mode.pipeline_hidden(db, pipeline_id):
        raise HTTPException(status_code=404, detail="Unknown pipeline")
    tz = store.workspace_row(db).timezone
    item = next((p for p in catalog(db) if p["id"] == pipeline_id), None)
    if item is None:   # not shown in this workspace (a Sales pipeline while the Sales section is off)
        raise HTTPException(status_code=404, detail="Unknown pipeline")
    return _with_next(item, tz)


@router.get("/pipelines/{pipeline_id}")
def pipeline_detail(pipeline_id: str, _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    item = _one(db, pipeline_id)
    runs = db.query(Run).options(*LIGHT_RUN).filter(Run.pipeline_id == pipeline_id).order_by(Run.id.desc()).limit(PAGE_SIZE).all()
    return {**item, "runs": [job_out(r) for r in runs]}


@router.patch("/pipelines/{pipeline_id}")
def update_pipeline(pipeline_id: str, body: PipelinePatch, principal: Principal = Depends(require(P.PIPELINES_CONFIG)), db: Session = Depends(get_db)):
    try:
        pipeline = get_pipeline(pipeline_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown pipeline") from exc
    if marketing_mode.pipeline_hidden(db, pipeline_id):
        raise HTTPException(status_code=404, detail="Unknown pipeline")
    row = config_for(db, pipeline)
    if body.schedule is not None:
        schedule = body.schedule.strip()
        if schedule and not valid_schedule(schedule):
            raise HTTPException(status_code=422, detail="Use a 5-field cron schedule, e.g. `0 9 * * 1-5`.")
        row.schedule = schedule
    if body.schedule_enabled is not None:
        if body.schedule_enabled and not pipeline.task:
            raise HTTPException(status_code=400, detail="This pipeline runs from its page and cannot be scheduled.")
        if body.schedule_enabled and pipeline.id in SYNC_RUNNERS:
            raise HTTPException(status_code=400, detail="Each sync component has its own schedule (Settings → Pipelines → Sync).")
        row.schedule_enabled = body.schedule_enabled
        if body.schedule_enabled:
            row.last_fired_at = None
    if body.enabled is not None:
        row.enabled = body.enabled
    if body.settings is not None:
        allowed = {f.key: f for f in pipeline.settings}
        merged = dict(row.settings or {})
        for key, value in body.settings.items():
            spec = allowed.get(key)
            if spec is None:
                continue
            if spec.kind == "bool":
                value = bool(value)
            elif spec.kind == "number":
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    continue
            merged[key] = value
        row.settings = merged
    touch_config(row)
    db.add(row)
    store.audit(db, "pipeline.updated", pipeline_id, body.model_dump(exclude_none=True), principal.email)
    db.commit()
    return _one(db, pipeline_id)


def _sync_everything_row(db: Session, pipeline_id: str) -> PipelineConfig:
    """The Sync everything config row, locked for this change (two admins never overwrite each other's change)."""
    if pipeline_id not in SYNC_JOBS:
        raise HTTPException(status_code=404, detail="This pipeline cannot run in Sync everything.")
    row = (db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == SYNC_EVERYTHING).with_for_update().one_or_none())
    return row if row is not None else config_for(db, get_pipeline(SYNC_EVERYTHING))


def _save_sync_jobs(db: Session, row: PipelineConfig, jobs: dict[str, bool], before: dict[str, bool], pipeline_id: str,
                    principal: Principal) -> dict:
    row.settings = {**(row.settings or {}), SYNC_JOBS_KEY: jobs}   # a new dict: JSON columns do not track in-place changes
    touch_config(row)
    store.audit(db, "pipeline.sync_job", pipeline_id, {"before": before, "after": jobs}, principal.email)
    db.commit()
    return {"sync_everything": sync_everything_out(db)}


@router.put("/pipelines/daily-sync/jobs/{pipeline_id}")
def set_sync_job(pipeline_id: str, body: SyncJobBody, principal: Principal = Depends(require(P.PIPELINES_CONFIG)),
                 db: Session = Depends(get_db)):
    """Add a job to Sync everything, or switch whether Sync everything runs it (Included). Its own schedule and Off
    switch do not change. The order is always Loop's."""
    row = _sync_everything_row(db, pipeline_id)
    if pipeline_id not in {p.id for p in visible_pipelines(db)}:
        name = get_pipeline(pipeline_id).name
        why = "Turn on the Sales section first." if get_pipeline(pipeline_id).category == "sales" else "It is not available in this workspace."
        raise HTTPException(status_code=409, detail=f"{name} cannot join Sync everything here. {why}")
    before = saved_sync_jobs(row)
    if before.get(pipeline_id) is body.included:
        db.rollback()   # already so: nothing to save or audit; release the row lock
        return {"sync_everything": sync_everything_out(db)}
    return _save_sync_jobs(db, row, {**before, pipeline_id: body.included}, before, pipeline_id, principal)


@router.delete("/pipelines/daily-sync/jobs/{pipeline_id}")
def remove_sync_job(pipeline_id: str, principal: Principal = Depends(require(P.PIPELINES_CONFIG)), db: Session = Depends(get_db)):
    """Take a job out of Sync everything. Its own schedule keeps running."""
    row = _sync_everything_row(db, pipeline_id)
    before = saved_sync_jobs(row)
    if pipeline_id not in before:
        db.rollback()   # nothing to change: release the row lock
        return {"sync_everything": sync_everything_out(db)}
    return _save_sync_jobs(db, row, {job: value for job, value in before.items() if job != pipeline_id}, before, pipeline_id, principal)


@router.post("/pipelines/{pipeline_id}/run", dependencies=[Depends(require(P.PIPELINES_RUN))])
def run_pipeline_now(pipeline_id: str, body: RunBody | None = None, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if pipeline_id not in BY_ID:
        raise HTTPException(status_code=404, detail="Unknown pipeline")
    try:
        # Run parameters override the pipeline's saved settings (e.g. storage-cleanup retention, briefing
        # delivery), which only admins may change; a member's Run now uses the saved settings as they are.
        params = (body.params or {}) if body and allowed(principal.role, P.PIPELINES_CONFIG) else {}
        run = start_pipeline(db, pipeline_id, params=params, started_by=principal.email)
    except PipelineNotReady as exc:
        raise HTTPException(status_code=409, detail={"message": str(exc), "readiness": exc.readiness}) from exc
    return JSONResponse(status_code=202, content=job_out(run))


@router.get("/runs")
def list_runs(
    pipeline: str = "",
    status: str = "",
    limit: int = Query(PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    before: int = 0,
    _: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    query = db.query(Run).options(*LIGHT_RUN)  # lists never show logs or cost
    if marketing_mode.is_on(db):  # runs of hidden product-management pipelines stay, unlisted
        query = query.filter(or_(Run.pipeline_id.is_(None), Run.pipeline_id.notin_(marketing_mode.HIDDEN_PIPELINES)))
    if pipeline:
        query = query.filter(Run.pipeline_id == pipeline)
    if status:
        query = query.filter(Run.status.in_(status.split(",")))
    if before:
        query = query.filter(Run.id < before)
    rows = query.order_by(Run.id.desc()).limit(limit).all()
    names = {p.id: p.name for p in BY_ID.values()}
    return {
        "runs": [{**job_out(r), "pipeline_name": names.get(r.pipeline_id, r.kind)} for r in rows],
        "next_before": rows[-1].id if len(rows) == limit else None,
    }


def _run_or_404(db: Session, run_id: int) -> Run:
    row = get_job(db, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return row


@router.get("/runs/{run_id}")
def run_info(run_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    from app.auth import auth_mode
    from app.internal import is_internal_slug

    row = _run_or_404(db, run_id)
    names = {p.id: p.name for p in BY_ID.values()}
    children = db.query(Run).filter(Run.parent_run_id == row.id).order_by(Run.id).all()
    # Raw error lines are for Loop staff: support access, the internal workspace, or a laptop install (one developer).
    staff = principal.support or is_internal_slug(principal.workspace_slug) or auth_mode() == "local"
    return {**run_detail(row, staff=staff), "pipeline_name": names.get(row.pipeline_id, row.kind), "children": [job_out(c) for c in children]}


@router.post("/runs/{run_id}/cancel", dependencies=[Depends(require(P.PIPELINES_RUN))])
def cancel_run(run_id: int, _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return job_out(request_cancel(db, _run_or_404(db, run_id)))


@router.post("/runs/{run_id}/retry", dependencies=[Depends(require(P.PIPELINES_RUN))])
def retry(run_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    try:
        return JSONResponse(status_code=202, content=job_out(retry_run(db, _run_or_404(db, run_id))))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
