"""Per-feature content status and stage, stored on `marketing_features` so the Features table can be
searched, filtered, counted and paginated in the database.

The values are derived from the feature and its campaigns. A session hook recomputes them whenever a
campaign or a feature's own fields change, through any code path (API, worker, Sheet sync). Rows
whose state was never computed (`stage == ""`) are filled in by `ensure_feature_state` before a list.

The rules mirror the Marketing page (frontend/app/marketing/mastersheet.tsx and content.tsx).
"""

from __future__ import annotations

import logging

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models import MarketingCampaign, MarketingFeature

log = logging.getLogger(__name__)

ACTIVE_STATES = {"queued", "planning", "assessing", "generating", "rendering", "uploading"}
RUNNING = {"queued", "planning", "generating", "rendering", "uploading"}
DERIVED = {"content_status", "stage", "is_actionable", "can_start", "needs_attention"}
# Columns that never change the derived state; writing them alone skips the recompute.
STATE_NEUTRAL = DERIVED | {"sheet_baseline"}
# Stage keys and the labels the UI shows for them.
STAGES = {
    "needs_attention": "Failed",
    "in_production": "In production",
    "review": "Awaiting your review",
    "not_selected": "Not selected",
    "completed": "Completed",
    "in_progress": "In progress",
    "not_started": "Not started",
}
_PENDING_KEY = "feature_state_pending"
_BUSY_KEY = "feature_state_busy"


def _content_formats() -> list[str]:
    from app.services.marketing_manager import FORMATS

    return [key for key in FORMATS if key != "feature_image"]


def _type_available(state: dict | None) -> bool:
    if not state or state.get("stale"):
        return True
    status = state.get("status") or ""
    if status in RUNNING or status in {"completed", "review"}:
        return False
    if status in {"needs_evidence", "not_selected"} and state.get("campaign_id"):
        return False
    return True


def compute(feature: MarketingFeature, campaigns: list[MarketingCampaign]) -> dict:
    """The derived columns for one feature, given all of its campaigns."""
    from app.services.marketing_status import content_inventory

    content_status = content_inventory(feature, campaigns)
    verdict = (feature.decision or {}).get("verdict") or ""
    assessed = verdict in {"skip", "defer"}
    chosen = any(s.get("campaign_id") and not s.get("stale") for s in content_status.values())
    actionable = feature.status != "dismissed" and (not assessed or chosen)
    can_start = (
        feature.status != "dismissed"
        and len((feature.description or "").strip()) >= 20
        and any(_type_available(content_status.get(key)) for key in _content_formats())
    )
    current = [c for c in campaigns if c.feature_revision == feature.revision]
    latest = max(current, key=lambda c: c.id) if current else None
    status = latest.status if latest else ""
    if status in {"failed", "partial"}:
        stage = "needs_attention"
    elif status in ACTIVE_STATES:
        stage = "in_production"
    elif status == "review":
        stage = "review"
    elif not actionable:
        stage = "not_selected"  # every rejection (skip or defer) is "Not selected", with the PMM's reason
    elif status == "completed" or any(c.status == "completed" for c in campaigns):
        # Completed = Loop made content for this feature (a run finished, for this or an earlier brief). The Sheet's
        # Status column is the team's own note and never marks a feature completed: a row typed "Completed" with
        # nothing made in Loop would otherwise show Completed next to a Create button.
        stage = "completed"
    elif feature.tag == "In pipeline" or feature.sheet_status == "In Progress":
        stage = "in_progress"
    else:
        stage = "not_started"
    attention = stage == "needs_attention" or any(
        not s.get("stale") and s.get("status") == "failed" for s in content_status.values()
    )
    return {"content_status": content_status, "stage": stage, "is_actionable": actionable,
            "can_start": can_start, "needs_attention": attention}


def refresh(db: Session, feature_ids) -> None:
    """Recompute and store the derived columns of these features."""
    ids = sorted({int(i) for i in feature_ids if i})
    if not ids:
        return
    with db.no_autoflush:
        features = db.query(MarketingFeature).filter(MarketingFeature.id.in_(ids)).all()
        campaigns: dict[int, list[MarketingCampaign]] = {}
        for row in db.query(MarketingCampaign).filter(MarketingCampaign.feature_id.in_(ids)).all():
            campaigns.setdefault(row.feature_id, []).append(row)
        for feature in features:
            values = compute(feature, campaigns.get(feature.id, []))
            for key, value in values.items():
                if getattr(feature, key) != value:
                    setattr(feature, key, value)


def ensure_feature_state(db: Session) -> int:
    """Fill in features whose state was never computed (new column, rows from before this change)."""
    ids = [row.id for row in db.query(MarketingFeature.id).filter(MarketingFeature.stage == "").limit(500).all()]
    if ids:
        refresh(db, ids)
        db.commit()
    return len(ids)


def _own_fields_changed(feature: MarketingFeature) -> bool:
    state = inspect(feature)
    return any(attr.key not in STATE_NEUTRAL and attr.history.has_changes() for attr in state.attrs)


@event.listens_for(Session, "before_flush")
def _collect(session: Session, _ctx, _instances) -> None:
    if session.info.get(_BUSY_KEY):
        return
    pending = session.info.setdefault(_PENDING_KEY, {"ids": set(), "new": []})
    for obj in list(session.new) + list(session.dirty) + list(session.deleted):
        if isinstance(obj, MarketingCampaign) and obj.feature_id:
            pending["ids"].add(obj.feature_id)
        elif isinstance(obj, MarketingFeature) and obj not in session.deleted:
            if obj.id is None:
                pending["new"].append(obj)
            elif _own_fields_changed(obj):
                pending["ids"].add(obj.id)


@event.listens_for(Session, "after_flush_postexec")
def _apply(session: Session, _ctx) -> None:
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending or session.info.get(_BUSY_KEY):
        return
    ids = set(pending["ids"]) | {obj.id for obj in pending["new"] if obj.id}
    if not ids:
        return
    session.info[_BUSY_KEY] = True
    try:
        refresh(session, ids)
    except Exception:
        # Never fail the caller's write; the list fills in missing state later.
        log.exception("could not refresh marketing feature state for %s", sorted(ids))
    finally:
        session.info[_BUSY_KEY] = False
