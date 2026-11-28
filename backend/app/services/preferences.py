"""A member's own settings in a workspace (Settings → Your briefing)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app import context
from app.connections import store
from app.models import UserPreference

DEFAULTS: dict = {
    "briefing_cliq": False,  # post my scheduled briefing to me on Cliq
    "briefing_email": False,  # email my scheduled briefing from my own mailbox
    "briefing_email_to": "",  # defaults to my SMTP from-address
    # Other names people call me in chat without tagging me ("alex, sam"); a message containing one counts
    # as meant for me. My name and Cliq ID are detected, not typed.
    "pm_cliq_mentions": "",
}


def detected_identity() -> dict:
    """What the briefing knows about the current member without them typing it."""
    from app.config import settings

    return {"name": settings.pm_display_name or "", "cliq_user_id": settings.pm_cliq_user_id or "",
            "cliq_name": settings.cliq_profile_name or ""}


def get_preferences(db: Session) -> dict:
    row = db.query(UserPreference).one_or_none()  # the session hook keeps it to the current member
    return {**DEFAULTS, **{k: v for k, v in ((row.prefs if row else None) or {}).items() if k in DEFAULTS}}


def save_preferences(db: Session, updates: dict) -> dict:
    row = db.query(UserPreference).one_or_none()
    if row is None:
        row = UserPreference(prefs={})
        db.add(row)
    prefs = get_preferences(db)
    for key, value in (updates or {}).items():
        if key not in DEFAULTS or value is None:
            continue
        prefs[key] = bool(value) if isinstance(DEFAULTS[key], bool) else str(value).strip()[:320]
    row.prefs = prefs
    row.updated_at = datetime.utcnow()
    store.bump_version(db)  # the briefing identity is part of the member's settings
    db.commit()
    ctx = context.current()
    if ctx is not None:
        from app.workspaces import PERSONAL_PROFILE_SETTINGS

        for key in PERSONAL_PROFILE_SETTINGS:
            if prefs.get(key):
                ctx.values[key] = prefs[key]
    return prefs
