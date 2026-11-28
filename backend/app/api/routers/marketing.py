"""Product Marketing sheet and asynchronous campaign API."""
from datetime import datetime
from typing import Literal
from threading import RLock
from functools import wraps

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from app.auth import Principal
from app.permissions import P, require
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.database import get_db
from app.models import BackgroundJob, MarketingCampaign, MarketingFeature
from app.services.jobs import enqueue, job_out, reap_orphaned_jobs
from app.services.marketing_manager import FORMATS, FormatName, PENDING, queue_feature, schedule_pending
from app.services.marketing import (
    CAMPAIGN_DIR, campaign_out, discover_features, drive_destination, feature_out,
    identity, produce_campaign, seed_mastersheet, SHEET_STATUSES, TAGS, two_liner,
)

from app.errors import describe_error, error_detail

log = logging.getLogger(__name__)
router = APIRouter(prefix="/marketing", tags=["marketing"])
_queue_lock = RLock()


def serialized_start(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with _queue_lock:
            return fn(*args, **kwargs)
    return wrapped


class FeatureBody(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=4000)
    summary: str = Field(default="", max_length=280)
    audience: str = Field(default="", max_length=500)
    benefit: str = Field(default="", max_length=2000)
    notes: str = Field(default="", max_length=4000)
    status: Literal["draft", "candidate", "ready", "dismissed"] = "draft"
    module: str = Field(default="", max_length=120)
    priority: str = Field(default="", max_length=16)
    hook: str = Field(default="", max_length=2000)
    start_date: str = Field(default="", max_length=32)
    end_date: str = Field(default="", max_length=32)
    sheet_status: str = Field(default="Not started", max_length=64)
    script: str = Field(default="", max_length=4000)
    video: str = Field(default="", max_length=4000)
    tag: str = Field(default="New", max_length=64)
    revision: int | None = None
    # Required when adding a feature (its Sheet tab and Drive folder); a feature never moves repository.
    repository_id: int | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not identity(value):
            raise ValueError("Enter a feature name.")
        return value

    @field_validator("sheet_status")
    @classmethod
    def clean_sheet_status(cls, value):
        value = (value or "Not started").strip()
        return value if value in SHEET_STATUSES else "Not started"

    @field_validator("tag")
    @classmethod
    def clean_tag(cls, value):
        value = (value or "New").strip()
        return value if value in TAGS else "New"

    @field_validator("priority")
    @classmethod
    def clean_priority(cls, value):
        value = (value or "").strip().upper()
        if value and value not in {"P1", "P2", "P3"}:
            return value[:16]
        return value


class GenerateBody(BaseModel):
    """formats set: the PMM writes the brief for exactly these types. formats omitted: the PMM decides."""
    feature_ids: list[int] = Field(min_length=1, max_length=50)
    formats: list[FormatName] | None = Field(default=None, min_length=1, max_length=10)
    # AC-4589: extra instructions for this generation only (the content rules still win), and Regenerate:
    # make the chosen types again even when they are complete. Earlier content is kept.
    user_prompt: str = Field(default="", max_length=2000)
    regenerate: bool = False
    # Launch films: burnt-in captions only when the person asks for them (off by default).
    captions: bool = False


CAMPAIGN_STATES = {
    "review": ("review",),
    "attention": ("failed", "partial"),
    "active": ("queued", "planning", "assessing", "generating", "rendering", "uploading"),
    "completed": ("completed",),
}


def _contains(text: str) -> str:
    """ILIKE pattern matching `text` literally (its % and _ are escaped with a backslash)."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _feature_filter(query, name: str):
    """The Features table's status tabs, as SQL on the stored state (services/marketing_state.py)."""
    F = MarketingFeature
    if name == "active":  # "Ready to launch": picked by the PMM and not launched yet
        return query.filter(F.is_actionable.is_(True), F.stage != "completed")
    if name == "attention":  # "Failed": a run or one of its content types failed
        return query.filter(F.needs_attention.is_(True))
    if name == "completed":
        return query.filter(F.stage == "completed")
    if name == "not_selected":  # every rejection, skip or defer
        return query.filter(F.is_actionable.is_(False))
    return query


@router.get("")
def workspace(db: Session = Depends(get_db)):
    """Page header data, settings and counts. Features and campaigns come from their own paginated lists."""
    from sqlalchemy import func

    from app.services.marketing_video import video_status
    from app.clients.llm import LLMClient, model_for
    from app.services.gsheets import sheet_status
    from app.services.marketing_state import ensure_feature_state
    seed_mastersheet(db)
    reap_orphaned_jobs(db, "marketing")
    ensure_feature_state(db)
    active = db.query(BackgroundJob).filter(BackgroundJob.kind.in_(("marketing", "marketing-discovery")),
        BackgroundJob.status.in_(("running", "queued"))).order_by(BackgroundJob.id.desc()).first()
    sync = db.query(BackgroundJob).filter(BackgroundJob.kind.in_(("marketing-discovery", "refresh"))).order_by(BackgroundJob.id.desc()).first()
    F = MarketingFeature
    feature_counts = {name: _feature_filter(db.query(func.count(F.id)), name).scalar() or 0
                      for name in ("all", "active", "attention", "completed", "not_selected")}
    by_status = dict(db.query(MarketingCampaign.status, func.count(MarketingCampaign.id)).group_by(MarketingCampaign.status).all())
    campaign_counts = {"all": sum(by_status.values())} | {
        name: sum(by_status.get(status, 0) for status in statuses) for name, statuses in CAMPAIGN_STATES.items()}
    modules = sorted(m for (m,) in db.query(F.module).filter(F.module != "").distinct().all())
    from app.models import MarketingScanFailure
    review_count = db.query(func.count(MarketingScanFailure.id)).filter(MarketingScanFailure.needs_review.is_(True)).scalar() or 0
    from app.services.launch_text import area_names, industry_list

    return {"feature_counts": feature_counts, "discovery_review": review_count, "campaign_counts": campaign_counts, "modules": modules,
        "areas": area_names(db), "industries": industry_list(),
        "production_active": bool(campaign_counts["active"]), "last_sync": job_out(sync),
        "drive": drive_destination(), "sheet": sheet_status(), "video": video_status(),
        "model_configured": LLMClient(model=model_for("marketing_manager"), surface="marketing_manager").configured,
        "manager_model": model_for("marketing_manager"), "formats": FORMATS, "active_job": job_out(active),
        "sheet_statuses": list(SHEET_STATUSES), "tags": list(TAGS),
        "repositories": _repositories(db)}


def _repositories(db: Session) -> list[dict]:
    """Repositories for the Features page: its filter, and the Add feature picker (tracked ones only)."""
    from app.models import Repository

    return [{"id": rid, "name": name, "tracked": bool(tracked)}
            for rid, name, tracked in db.query(Repository.id, Repository.name, Repository.tracked).order_by(Repository.id)]


def _feature_rows_out(db: Session, rows: list[MarketingFeature]) -> list[dict]:
    """Features with their stored state and the campaigns the row buttons open (light columns only)."""
    ids = [row.id for row in rows]
    latest: dict[int, dict] = {}
    current: dict[int, dict] = {}
    if ids:
        revision = {row.id: row.revision for row in rows}
        for cid, fid, rev, status, error, created, updated in (db.query(MarketingCampaign.id, MarketingCampaign.feature_id, MarketingCampaign.feature_revision,
                                                                        MarketingCampaign.status, MarketingCampaign.error,
                                                                        MarketingCampaign.created_at, MarketingCampaign.updated_at)
                                                               .filter(MarketingCampaign.feature_id.in_(ids)).order_by(MarketingCampaign.id.asc()).all()):
            # created/updated: when the run started and last moved (the table's "last run" column).
            ref = {"id": cid, "status": status, "feature_revision": rev, "error": (error or "")[:300],
                   "created_at": created.isoformat() if created else None, "updated_at": (updated or created).isoformat() if (updated or created) else None}
            latest[fid] = ref
            if rev == revision.get(fid):
                current[fid] = ref
    from app.models import Repository

    names = dict(db.query(Repository.id, Repository.name).all()) if rows else {}
    from app.services.launch_text import table_text_out

    return [{**feature_out(row), **table_text_out(row), "repository_id": row.repository_id, "repository": names.get(row.repository_id, ""),
             "content_status": row.content_status or {}, "stage": row.stage or "not_started",
             "latest_campaign": current.get(row.id), "last_campaign": latest.get(row.id)} for row in rows]


@router.get("/features")
def list_features(q: str = "", filter: str = "active", module: str = "all", sort: str = "priority",
                  ids: str = "", repository: int = 0, area: str = "", page: Page = Depends(), db: Session = Depends(get_db)):
    """One page of the Features table: search, product area, status tab and sort run in the database."""
    from sqlalchemy import case, func, or_

    from app.services.marketing_state import ensure_feature_state
    ensure_feature_state(db)
    F = MarketingFeature
    query = db.query(F)
    wanted = [int(part) for part in ids.split(",") if part.strip().isdigit()][:100]
    if wanted:
        query = query.filter(F.id.in_(wanted))
    else:
        query = _feature_filter(query, filter)
        if module and module != "all":
            query = query.filter(F.module == module)
        if area and area != "all":
            from app.models import LaunchArea

            if area == launch_text_fallback():
                query = query.filter(F.area_id.is_(None), F.table_text_source != "")
            else:
                query = query.filter(F.area_id.in_(db.query(LaunchArea.id).filter(LaunchArea.name == area)))
        if repository:
            query = query.filter(F.repository_id == repository)
        needle = q.strip()
        if needle:
            like = _contains(needle)
            from app.models import LaunchArea

            areas_like = db.query(LaunchArea.id).filter(LaunchArea.name.ilike(like, escape="\\"))
            query = query.filter(or_(F.area_id.in_(areas_like), *[col.ilike(like, escape="\\") for col in (F.name, F.plain_summary, F.use_case_label, F.module, F.summary, F.hook, F.audience, F.description)]))
    if sort == "name":
        query = query.order_by(func.lower(F.name), F.id)
    elif sort == "recent":
        query = query.order_by(F.updated_at.desc(), F.id.desc())
    else:
        query = query.order_by(case((F.priority == "", "P9"), else_=F.priority), F.id)
    rows, next_offset = fetch(query, page)
    return {"features": _feature_rows_out(db, rows), "next_offset": next_offset}


@router.get("/content-rules")
def content_rules_view():
    """The rules every content prompt starts with (AC-4589), for the read-only panel on the Features page.
    Built from Settings -> Product profile; no secrets."""
    from app.services.content_rules import sections

    return {"sections": sections()}


@router.get("/campaigns")
def list_campaigns(q: str = "", state: str = "all", page: Page = Depends(), db: Session = Depends(get_db)):
    """One page of campaigns (newest first), summary fields only; open a campaign for its content."""
    from sqlalchemy import String, cast, or_

    C = MarketingCampaign
    query = db.query(C)
    if state in CAMPAIGN_STATES:
        query = query.filter(C.status.in_(CAMPAIGN_STATES[state]))
    needle = q.strip()
    if needle:
        like = _contains(needle)
        names = db.query(MarketingFeature.id).filter(MarketingFeature.name.ilike(like, escape="\\"))
        query = query.filter(or_(C.feature_id.in_(names), cast(C.id, String) == needle))
    rows, next_offset = fetch(query.order_by(C.id.desc()), page)
    return {"campaigns": [campaign_out(row, full=False) for row in rows], "next_offset": next_offset}


@router.post("/features", status_code=201, dependencies=[Depends(require(P.MARKETING))])
def add_feature(body: FeatureBody, db: Session = Depends(get_db)):
    from app.models import Repository

    data = body.model_dump(exclude={"revision"})
    if db.query(Repository.id).first():
        repo = db.get(Repository, int(body.repository_id or 0)) if body.repository_id else None
        if repo is None or not repo.tracked:
            raise HTTPException(422, "Choose the repository this feature belongs to (a tracked repository).")
    data["repository_id"] = int(body.repository_id or 0)
    # Keep PMM brief fields aligned with mastersheet columns.
    if not data["description"] and data["hook"]:
        data["description"] = data["hook"]
    if not data["summary"]:
        data["summary"] = two_liner(data.get("hook"), data.get("description"))
    if not data["benefit"] and data["hook"]:
        data["benefit"] = data["hook"]
    data["tag"] = data.get("tag") or "New"
    data["sheet_status"] = data.get("sheet_status") or "Not started"
    row = MarketingFeature(**data, identity=identity(body.name), source="manual")
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This feature already exists in that repository, possibly as a dismissed row.")
    from app.services.gsheets import best_effort_push
    best_effort_push(db, [row.repository_id])
    return feature_out(row)


@router.put("/features/{feature_id}", dependencies=[Depends(require(P.MARKETING))])
def update_feature(feature_id: int, body: FeatureBody, db: Session = Depends(get_db)):
    row = db.get(MarketingFeature, feature_id)
    if not row:
        raise HTTPException(404, "Feature not found.")
    if body.revision is None:
        raise HTTPException(409, "Reload the sheet before saving.")
    data = body.model_dump(exclude={"revision", "repository_id"})  # a feature stays in its repository
    if not data["description"] and data["hook"]:
        data["description"] = data["hook"]
    if not data["summary"]:
        data["summary"] = two_liner(data.get("hook"), data.get("description"))
    if not data["benefit"] and data["hook"]:
        data["benefit"] = data["hook"]
    values = data | {"identity": identity(body.name),
        "revision": body.revision + 1, "updated_at": datetime.utcnow(), "decision": {}}
    try:
        changed = db.query(MarketingFeature).filter_by(id=feature_id, revision=body.revision).update(values)
        if not changed:
            db.rollback()
            raise HTTPException(409, "This row changed in another tab. Reload the sheet before saving.")
        # A bulk UPDATE skips the session hook: recompute the stored state for the new revision here.
        from app.services.marketing_state import refresh as refresh_feature_state
        db.expire(row)
        refresh_feature_state(db, [feature_id])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A feature with that name already exists in this repository.")
    db.refresh(row)
    from app.services.gsheets import best_effort_push
    best_effort_push(db, [row.repository_id])
    return feature_out(row)


class TableTextBody(BaseModel):
    """The Launches table's own text for one launch; never sent to the Sheet."""
    area: str = Field(min_length=1, max_length=64)
    display_title: str = Field(default="", max_length=120)
    plain_summary: str = Field(min_length=1, max_length=240)
    use_case_label: str = Field(min_length=1, max_length=48)
    use_case_detail: str = Field(default="", max_length=600)
    industries: list[str] | None = None  # from the workspace's industry list; [] = all industries


def launch_text_fallback() -> str:
    from app.services.launch_text import FALLBACK_AREA

    return FALLBACK_AREA


@router.put("/features/{feature_id}/table-text", dependencies=[Depends(require(P.MARKETING))])
def update_table_text(feature_id: int, body: TableTextBody, db: Session = Depends(get_db)):
    """A person's edit of the table text. The agent leaves it alone from then on (until reset)."""
    from app.services import launch_text

    row = db.get(MarketingFeature, feature_id)
    if not row:
        raise HTTPException(404, "Feature not found.")
    names = launch_text.area_names(db)
    if not names:
        raise HTTPException(409, "This workspace has no product areas yet. They are set up with the first launch text run.")
    if body.area not in names:
        raise HTTPException(422, "Choose one of the product areas.")
    label = launch_text.clean_label(body.use_case_label)
    if not label:
        raise HTTPException(422, "Describe the use case in 2 or 3 words.")
    row.area_id, row.use_case_label = launch_text.area_ids(launch_text.areas(db)).get(body.area), label
    row.plain_summary = " ".join(body.plain_summary.split())
    row.display_title = " ".join(body.display_title.split()) or row.display_title
    row.use_case_detail = " ".join(body.use_case_detail.split())
    if body.industries is not None:
        row.industries = launch_text.pick_industries(body.industries, launch_text.industry_list())
    row.table_text_source, row.table_text_revision = "person", row.revision
    db.commit()
    return launch_text.table_text_out(row)


@router.post("/features/{feature_id}/table-text/reset", dependencies=[Depends(require(P.MARKETING))])
def reset_table_text(feature_id: int, db: Session = Depends(get_db)):
    """Hand the table text back to the agent: it is rewritten from the brief on the next run."""
    from app.services import launch_text

    row = db.get(MarketingFeature, feature_id)
    if not row:
        raise HTTPException(404, "Feature not found.")
    row.table_text_source, row.table_text_revision = "", 0
    db.commit()
    return launch_text.table_text_out(row)


def _review_window_out(row) -> dict:
    from app.services.marketing_manager import is_large_change_hold

    prefix, _, branch = (row.branch or "").partition(":")
    return {"id": row.id, "window": (row.fingerprint or "")[:12], "branch": branch or row.branch,
            "track": "release" if prefix.startswith("pmm-release") else "mainline",
            "commit": (row.source_sha or "")[:12], "attempts": row.attempts, "error": row.last_error,
            "held": is_large_change_hold(row),
            "updated_at": row.updated_at.isoformat() if row.updated_at else None}


@router.get("/discovery/review")
def discovery_review(page: Page = Depends(), db: Session = Depends(get_db)):
    """Discovery windows that failed 3 runs in a row and now wait for an admin's Retry."""
    from app.services.marketing_manager import review_windows_query

    from app.models import Repository

    rows, next_offset = fetch(review_windows_query(db), page)
    names = dict(db.query(Repository.id, Repository.name).all()) if rows else {}
    return {"windows": [{**_review_window_out(row), "repository_id": row.repository_id,
                         "repository": names.get(row.repository_id, "")} for row in rows], "next_offset": next_offset}


@router.post("/discovery/review/{failure_id}/retry", dependencies=[Depends(require(P.MARKETING))])
def retry_discovery_window(failure_id: int, db: Session = Depends(get_db)):
    """Give the window one more try and start discovery now (one more failure sends it back to review)."""
    from app.services.marketing_manager import retry_review_window

    if retry_review_window(db, failure_id) is None:
        raise HTTPException(404, "This discovery window is not waiting for review.")
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing-discovery")))


class SheetResetBody(BaseModel):
    winner: Literal["app", "sheet"]


@router.post("/sheet/reset", dependencies=[Depends(require(P.MARKETING))])
def reset_sheet_sync(body: SheetResetBody, db: Session = Depends(get_db)):
    """Admin recovery when the app and the Google Sheet drifted apart: forget the sync snapshots and sync
    now, with `winner` deciding every cell that differs. Features only in the app are kept."""
    from app.connections import store
    from app.services.gsheets import reset_sync, sheets_configured

    if not sheets_configured():
        raise HTTPException(400, "Connect the Google Sheet first (Settings → Connections).")
    result = reset_sync(db, body.winner)
    store.audit(db, "marketing.sheet_reset", body.winner, {"ok": bool(result.get("ok")), "count": result.get("count", 0)})
    db.commit()
    if not result.get("ok"):
        raise HTTPException(502, result.get("error") or "The Google Sheet sync did not complete.")
    return result


@router.post("/discover", dependencies=[Depends(require(P.MARKETING))])
def discover(db: Session = Depends(get_db)):
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing-discovery")))


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: int, db: Session = Depends(get_db)):
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise HTTPException(404, "Campaign not found.")
    return campaign_out(row)


def busy(db):
    reap_orphaned_jobs(db, "marketing")
    if db.query(BackgroundJob).filter(BackgroundJob.kind == "marketing", BackgroundJob.status.in_(("queued", "running"))).first():
        raise HTTPException(409, "A marketing run is already in progress. Follow its progress on this page.")


@router.post("/generate", dependencies=[Depends(require(P.MARKETING))])
@serialized_start
def generate(body: GenerateBody, db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(body.feature_ids))
    features = [db.get(MarketingFeature, id) for id in ids]
    if any(row is None for row in features):
        raise HTTPException(404, "One of the selected features no longer exists.")
    if any(row.status == "dismissed" or len(row.description.strip()) < 20 for row in features):
        raise HTTPException(400, "Add a useful use case and keep selected features active before starting.")
    # Chosen content types bypass the PMM verdict; only a PMM-decided run respects an earlier skip/defer.
    if not body.formats and any((row.decision or {}).get("verdict") in {"skip", "defer"} for row in features):
        raise HTTPException(400, "The PMM already skipped or deferred this feature version. Choose the content types yourself, or edit and save the brief with new evidence for a new PMM decision.")
    from app.services.content_rules import clean_request
    user_prompt = clean_request(body.user_prompt)
    if body.regenerate and not body.formats:
        raise HTTPException(422, "Choose the content type to regenerate.")
    candidates = features
    if body.formats and not body.regenerate:
        from app.services.marketing_status import content_inventory
        existing = db.query(MarketingCampaign).filter(MarketingCampaign.feature_id.in_(ids)).all()
        candidates = []
        for row in features:
            inventory = content_inventory(row, existing)
            if any(inventory[key]["status"] not in {"completed", "review"} or inventory[key].get("stale") for key in body.formats):
                candidates.append(row)
    campaigns = [queue_feature(db, row, requested_formats=body.formats, user_prompt=user_prompt,
                               fresh=bool(user_prompt) or body.regenerate or body.captions, captions=body.captions) for row in candidates]
    if not campaigns or all(row.status in {"completed", "review", "skipped", "deferred", "cancelled"} for row in campaigns):
        db.rollback()
        raise HTTPException(409, "The selected content is already complete or assessed for this feature version. Open its results, choose another type, or update the brief with new evidence.")
    for campaign in campaigns:
        if campaign.status in {"partial", "failed"}:
            campaign.status = "queued"
    db.commit()
    from app.services.gsheets import best_effort_push
    best_effort_push(db, [row.repository_id for row in features])
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing")))


@router.post("/campaigns/{campaign_id}/retry", dependencies=[Depends(require(P.MARKETING))])
@serialized_start
def retry(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.get(MarketingCampaign, campaign_id)
    if not campaign:
        raise HTTPException(404, "Campaign not found.")
    if campaign.status in PENDING:
        return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing")))
    if campaign.status == "review":
        raise HTTPException(409, "This film is waiting for your review. Approve it to upload, or update the brief for a new cut.")
    if campaign.status == "narration":
        raise HTTPException(409, "This film's narration is waiting for your sign-off. Approve it, or send notes for a rewrite.")
    if campaign.status in {"completed", "skipped", "deferred", "cancelled"}:
        raise HTTPException(409, "This assessment is complete. Update the feature brief to request a new PMM decision.")
    campaign.status = "queued"
    feature = db.get(MarketingFeature, campaign.feature_id)
    if feature:
        feature.tag = "In pipeline"
        feature.sheet_status = "In Progress"
        feature.updated_at = datetime.utcnow()
    db.commit()
    from app.services.gsheets import best_effort_push
    best_effort_push(db, [feature.repository_id] if feature else None)
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing")))


class NarrationBody(BaseModel):
    notes: str = Field(default="", max_length=2000)  # empty = approve as written; text = rewrite the story with these notes


@router.post("/campaigns/{campaign_id}/narration", dependencies=[Depends(require(P.MARKETING))])
@serialized_start
def narration_signoff(campaign_id: int, body: NarrationBody, db: Session = Depends(get_db)):
    """A person's sign-off on a launch film's narration, before voice, captures and animation: approve it as written,
    or send it back with notes (the story is rewritten and waits again)."""
    from copy import deepcopy
    from app.services.marketing import awaiting_narration
    campaign = db.get(MarketingCampaign, campaign_id)
    if not campaign:
        raise HTTPException(404, "Campaign not found.")
    pending = awaiting_narration(campaign)
    if not pending:
        raise HTTPException(409, "No film in this campaign is waiting for its narration sign-off.")
    content = deepcopy(campaign.content)
    stamp = datetime.utcnow().isoformat()
    for key in pending:
        state = content["formats"][key]
        if body.notes.strip():
            state.update(status="queued", needs_revision="Narration notes from the reviewer: " + body.notes.strip())
        else:
            state.update(status="queued", narration_approved_at=stamp)
    campaign.content = content
    campaign.status = "queued"
    campaign.error = ""
    db.commit()
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "marketing")))


@router.post("/campaigns/{campaign_id}/approve", dependencies=[Depends(require(P.PUBLISH))])
@serialized_start
def approve(campaign_id: int, db: Session = Depends(get_db)):
    """The PM's playback review is the only video audit; approval releases the film to Drive."""
    from copy import deepcopy
    from app.services.marketing import awaiting_review, upload_campaign
    from app.services.marketing_manager import sync_feature_status
    campaign = db.get(MarketingCampaign, campaign_id)
    if not campaign:
        raise HTTPException(404, "Campaign not found.")
    if campaign.status in PENDING:
        # The worker still owns this campaign's content and files; an approval now would be overwritten.
        raise HTTPException(409, "This campaign is still producing other content. Approve the film when it finishes.")
    pending = awaiting_review(campaign)
    if not pending:
        raise HTTPException(409, "Nothing in this campaign is waiting for review.")
    content = deepcopy(campaign.content)
    stamp = datetime.utcnow().isoformat()
    for key in pending:
        content["formats"][key]["approved_at"] = stamp
    campaign.content = content
    db.commit()
    try:
        upload_campaign(db, campaign)
    except Exception as exc:
        log.exception("Drive upload after approving campaign %s failed", campaign.id)
        campaign.status = "partial"
        campaign.error = f"Approved, but Drive upload failed: {describe_error(exc)}. Retry to upload."
        db.commit()
        raise HTTPException(502, f"Drive upload failed: {error_detail(exc)}")
    campaign.status = "partial" if campaign.error.startswith("Needs retry") else "completed"
    if campaign.status == "completed":
        campaign.error = ""  # an earlier "Drive upload failed" no longer applies
    campaign.updated_at = datetime.utcnow()
    feature = db.get(MarketingFeature, campaign.feature_id)
    sync_feature_status(db, campaign, feature, ok=campaign.status == "completed")
    db.commit()
    from app.services.gsheets import best_effort_push
    best_effort_push(db, [feature.repository_id] if feature else None)
    return campaign_out(campaign)


# Shown in the run panel (`?inline=1`): the one-pager's designed page, images and films. Generated HTML stays
# inert: sandboxed, no scripts, and nothing but inline styles and data: fonts/images may load.
INLINE_MIMES = {"text/html", "image/png", "image/jpeg", "video/mp4", "application/pdf"}
INLINE_CSP = "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; media-src 'self'"


@router.get("/campaigns/{campaign_id}/files/{filename}")
def file(campaign_id: int, filename: str, inline: bool = False, db: Session = Depends(get_db)):
    row = db.get(MarketingCampaign, campaign_id)
    asset = next((a for a in (row.assets or []) if a["filename"] == filename), None) if row else None
    folder = (CAMPAIGN_DIR / str(campaign_id)).resolve()
    path = (folder / filename).resolve()
    if asset and path.parent == folder and not path.is_file() and str(asset.get("drive_url") or "").startswith("https://"):
        return RedirectResponse(asset["drive_url"], status_code=307)  # server copy removed by storage cleanup
    if not asset or path.parent != folder or not path.is_file():
        raise HTTPException(404, "Campaign file not found.")
    shown = inline and asset["mime"] in INLINE_MIMES
    return FileResponse(path, media_type=asset["mime"], filename=filename, content_disposition_type="inline" if shown else "attachment",
        headers={"Content-Security-Policy": INLINE_CSP if shown else "sandbox", "X-Content-Type-Options": "nosniff"})


@router.get("/features.csv")
def export_sheet(db: Session = Depends(get_db)):
    import csv
    import io
    seed_mastersheet(db)
    out = io.StringIO()
    writer = csv.writer(out)
    from app.models import Repository

    names = dict(db.query(Repository.id, Repository.name).all())
    fields = ["Repository", "Module", "Feature", "Description", "Use Case", "Industry", "Priority", "Hook", "Start Date", "End Date", "Status", "Script", "Video", "Tag"]
    writer.writerow(fields)
    for row in db.query(MarketingFeature).order_by(MarketingFeature.repository_id, MarketingFeature.id):
        values = [
            names.get(row.repository_id, ""), row.module, row.name, (row.summary or "").strip() or two_liner(row.hook, row.description), row.description, row.audience,
            row.priority, row.hook, row.start_date, row.end_date, row.sheet_status, row.script, row.video, row.tag,
        ]
        # Prevent formulas when the export is opened in Excel or Google Sheets.
        writer.writerow([("'" + str(v)) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in values])
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="product-marketing-mastersheet.csv"'})


# Screens for films: people upload 2-5 screenshots of a feature's real screens; launch films are made only with
# them (services/feature_screens.py). Viewing needs the module's view level; changes need marketing.manage.

class ScreenCaptionBody(BaseModel):
    caption: str | None = Field(default=None, max_length=200)
    outcome: bool | None = None  # the screen shows the result for the buyer (a launch film proves the feature on it)


def _screens_feature(db: Session, feature_id: int) -> MarketingFeature:
    row = db.get(MarketingFeature, feature_id)
    if not row:
        raise HTTPException(404, "Feature not found.")
    return row


def _screens_out(feature_id: int) -> dict:
    from app.services import feature_screens

    screens = [{key: item[key] for key in ("id", "caption", "outcome", "width", "height", "uploaded_at", "uploaded_by")}
               | {"url": f"/api/marketing/features/{feature_id}/screens/{item['id']}/file"}
               for item in feature_screens.list_for(feature_id)]
    return {"screens": screens, "min": feature_screens.MIN_SCREENS, "max": feature_screens.MAX_SCREENS,
            "ready": len(screens) >= feature_screens.MIN_SCREENS, "has_outcome": any(x["outcome"] for x in screens)}


def _screen_error(exc) -> HTTPException:
    return HTTPException(getattr(exc, "status", 422), str(exc))


@router.get("/features/{feature_id}/screens")
def feature_screens_list(feature_id: int, db: Session = Depends(get_db)):
    _screens_feature(db, feature_id)
    return _screens_out(feature_id)


@router.post("/features/{feature_id}/screens", status_code=201)
def feature_screens_add(feature_id: int, file: UploadFile = File(...), caption: str = Form(default="", max_length=200),
                        principal: Principal = Depends(require(P.MARKETING)), db: Session = Depends(get_db)):
    from app.connections import store
    from app.services import feature_screens

    _screens_feature(db, feature_id)
    data = file.file.read(feature_screens.MAX_BYTES + 1)  # capped read: never more than the limit plus one byte
    try:
        added = feature_screens.add(feature_id, data, caption=caption, uploaded_by=principal.name or principal.email)
    except feature_screens.ScreenError as exc:
        raise _screen_error(exc)
    store.audit(db, "marketing.screen_added", f"feature:{feature_id}", {"screen": added["id"], "bytes": len(data)}, principal.email)
    db.commit()
    return _screens_out(feature_id)


@router.patch("/features/{feature_id}/screens/{screen_id}")
def feature_screens_caption(feature_id: int, screen_id: str, body: ScreenCaptionBody,
                            _: Principal = Depends(require(P.MARKETING)), db: Session = Depends(get_db)):
    from app.services import feature_screens

    _screens_feature(db, feature_id)
    try:
        feature_screens.update_caption(feature_id, screen_id, body.caption, outcome=body.outcome)
    except feature_screens.ScreenError as exc:
        raise _screen_error(exc)
    return _screens_out(feature_id)


@router.delete("/features/{feature_id}/screens/{screen_id}")
def feature_screens_remove(feature_id: int, screen_id: str, principal: Principal = Depends(require(P.MARKETING)),
                           db: Session = Depends(get_db)):
    from app.connections import store
    from app.services import feature_screens

    _screens_feature(db, feature_id)
    try:
        feature_screens.remove(feature_id, screen_id)
    except feature_screens.ScreenError as exc:
        raise _screen_error(exc)
    store.audit(db, "marketing.screen_removed", f"feature:{feature_id}", {"screen": screen_id}, principal.email)
    db.commit()
    return _screens_out(feature_id)


@router.get("/features/{feature_id}/screens/{screen_id}/file")
def feature_screens_file(feature_id: int, screen_id: str, db: Session = Depends(get_db)):
    from app.services import feature_screens

    _screens_feature(db, feature_id)
    path = feature_screens.file_path(feature_id, screen_id)
    if path is None:
        raise HTTPException(404, "Screen not found.")
    return FileResponse(path, media_type="image/png", content_disposition_type="inline",
                        headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300"})
