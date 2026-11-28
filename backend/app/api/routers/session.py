"""Signed in, before a workspace: who am I, and enter a workspace by typing its name.

There are no personal workspaces. After every sign-in the user types the workspace (its address,
e.g. `acme`); it opens only if they are a member (our database decides, AUTH_MODE=native).
"""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import context
from app.auth import auth_mode, signed_in_user
from app.database import get_db
from app.models import Membership, User, Workspace

log = logging.getLogger(__name__)
router = APIRouter()

# First URL segments that belong to the app itself, so no workspace may use them as its address.
RESERVED_SLUGS = frozenset({
    "api", "enter", "sign-in", "sign-up", "sign-out", "_next", "static", "favicon.ico", "robots.txt", "internal-admin",
    "artifacts", "avatar", "cliq", "codebase", "comms", "competitors", "copilot", "design", "editor", "issues", "jira",
    "launches", "lms", "marketing", "notes", "onboarding", "prd", "prototype", "releases", "roadmap", "sense", "settings", "signals",
    "support", "week", "console",
    # Our own sign-in pages (AUTH_MODE=native)
    "verify-email", "forgot-password", "reset-password", "accept-invite", "sso-callback", "create-workspace",
    "auth", "workspace",
})
NOT_FOUND = "Workspace not found, or you don't have access to it."


class EnterBody(BaseModel):
    workspace: str = Field(min_length=1, max_length=80)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def user_out(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name, "avatar_url": user.avatar_url}


@router.get("/session")
def session(request: Request, db: Session = Depends(get_db)):
    """The signed-in user, without a workspace (the Enter workspace screen): how many workspaces they belong
    to, and whether they may create one (AC-4622: a work email that owns no workspace right now). With no
    workspace at all, /enter sends them on to create one (a sign-up that stopped after the account step)."""
    user = signed_in_user(request, db)
    out = {"user": user_out(user), "auth_mode": auth_mode(), "workspaces": 0, "can_create_workspace": False}
    if auth_mode() == "native":
        from app.api.routers.native_auth import _create_refusal

        with context.system():
            out["workspaces"] = db.query(Membership.id).filter(Membership.user_id == user.id).count()
            out["can_create_workspace"] = not _create_refusal(db, user)
    return out


@router.post("/workspaces/enter")
def enter(body: EnterBody, request: Request, response: Response, db: Session = Depends(get_db)):
    """Open a workspace by its address (or exact name). One answer for "missing" and "not yours"."""
    user = signed_in_user(request, db)
    wanted = _clean(body.workspace)
    if auth_mode() == "native":
        return _enter_native(request, response, db, user, wanted)
    # Local (laptop) mode: the workspaces this user belongs to.
    with context.system():
        rows = (db.query(Workspace).join(Membership, Membership.workspace_id == Workspace.id)
                .filter(Membership.user_id == user.id).all())
        ws = next((w for w in rows if wanted in {_clean(w.slug), _clean(w.name or "")}), None)
    if ws is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return {"slug": ws.slug, "organization_id": None, "name": ws.name}


def _enter_native(request: Request, response: Response, db: Session, user: User, wanted: str) -> dict:
    """AUTH_MODE=native: the workspace must be one of the user's memberships (our database decides). The
    choice is kept on the session, and a new access cookie carries it. Internal staff may enter any
    workspace from the internal console (support access), never from here."""
    from app.api.routers.native_auth import require_csrf, set_access_cookie, set_workspace_hint
    from app.auth import native_session
    from app import native_auth as na

    require_csrf(request)
    with context.system():
        _user, row = native_session(request, db)
        rows = (db.query(Workspace, Membership.role).join(Membership, Membership.workspace_id == Workspace.id)
                .filter(Membership.user_id == user.id).all())
        match = next((ws for ws, _role in rows if wanted in {_clean(ws.slug), _clean(ws.name or "")}), None)
        # AC-4628: Enter opens only the user's own workspaces. Internal admins reach a customer workspace only
        # through the internal console's "Open as support" (their session stays in the internal workspace).
        if match is None:
            raise HTTPException(status_code=404, detail=NOT_FOUND)
        row.workspace_id = match.id
        db.add(row)
        db.commit()
        na._forget(user.id)
        set_access_cookie(response, na.issue_access(user.id, row.id, row.workspace_id))
        set_workspace_hint(response, match.slug)
        return {"slug": match.slug, "organization_id": None, "name": match.name, "support": False}
