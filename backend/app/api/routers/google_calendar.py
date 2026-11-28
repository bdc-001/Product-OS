"""Connect with Google (Google Calendar, a personal Sales integration): start the OAuth sign-in and take its return.

`POST /connections/google_calendar/authorize` (signed in, any member, for their own connection) returns Google's
sign-in address with a signed, expiring, single-use state bound to the member and the workspace
(`services/google_calendar.start`). Google sends the browser back to the public
`GET /connections/google_calendar/callback`, which checks the state, exchanges the code (with the platform's client
secret, only ever sent to oauth2.googleapis.com) and stores the tokens encrypted in that member's connection.
Disconnect is the usual `DELETE /connections/google_calendar` (it also revokes the grant at Google).
"""

from __future__ import annotations

import logging
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import Principal
from app.config import settings
from app.database import SessionLocal, get_db
from app.errors import error_detail
from app.permissions import P, require
from app.services import google_calendar as gcal

log = logging.getLogger(__name__)

router = APIRouter()         # mounted with the signed-in routes
public_router = APIRouter()  # Google's redirect carries no session: the signed state is the credential


@router.post("/connections/google_calendar/authorize")
def authorize(principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    from app import sales_mode

    if not sales_mode.is_on(db, principal.workspace_id):
        raise HTTPException(status_code=404, detail="Not found")
    if not gcal.configured():
        raise HTTPException(status_code=409, detail=gcal.UNAVAILABLE)
    if not principal.user_id:
        raise HTTPException(status_code=400, detail="Sign in to connect your own Google Calendar.")
    url = gcal.start(db, workspace_id=principal.workspace_id, user_id=principal.user_id, user_email=principal.email)
    return {"url": url}


def _back(slug: str, status: str, message: str = "") -> RedirectResponse:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    page = f"/workspace/{quote(slug, safe='')}/settings/connections" if slug else "/settings/connections"
    query = urlencode({"provider": gcal.PROVIDER, "status": status, **({"message": message[:200]} if message else {})})
    return RedirectResponse(f"{base}{page}?{query}", status_code=302)


def _slug(db: Session, workspace_id: int) -> str:
    from app import context
    from app.models import Workspace

    with context.system():
        return str(db.query(Workspace.slug).filter(Workspace.id == workspace_id).scalar() or "")


@public_router.get("/connections/google_calendar/callback")
def callback(request: Request):
    from app.workspaces import in_workspace

    params = request.query_params
    db = SessionLocal()
    slug = ""
    try:
        state = gcal.claim_state(db, params.get("state") or "")
        if state is None:
            return _back("", "error", "The sign-in link expired or was already used. Start Connect with Google again.")
        workspace_id, user_id, actor = int(state["ws"]), int(state["u"]), str(state.get("by") or "")
        slug = _slug(db, workspace_id)
        if params.get("error"):
            cancelled = params.get("error") == "access_denied"
            return _back(slug, "error", "Google sign-in was cancelled." if cancelled else "Google refused the sign-in: " + error_detail(params.get("error") or "", 80))
        with in_workspace(db, workspace_id, user_id=user_id, user_email=actor):
            result = gcal.connect(db, params.get("code") or "", actor=actor)
        return _back(slug, "connected" if result.ok else "error", "" if result.ok else result.message)
    except gcal.GoogleCalendarError as exc:
        return _back(slug, "error", str(exc))
    except Exception as exc:
        log.exception("google calendar oauth callback failed")
        return _back(slug, "error", error_detail(exc))
    finally:
        db.close()
