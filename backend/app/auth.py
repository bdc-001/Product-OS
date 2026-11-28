"""Who is calling, in which workspace, with which role.

`AUTH_MODE=native` is our own sign-in (AC-4587): a short-lived access token in an httpOnly cookie
(`app/native_auth.py`) names the user and the session, and the session holds the workspace entered on
/enter. `AUTH_MODE=local` is single-user laptop mode: one local owner.

Every authenticated request runs inside the resolved `WorkspaceContext`.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import AsyncIterator

from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_cache, context
from app.config import settings
from app.database import SessionLocal
from app.models import User, Workspace
from app.workspaces import build_context, ensure_local_principal, ensure_membership, membership, role_at_least, touch_last_seen

log = logging.getLogger(__name__)

WORKSPACE_REQUIRED = "Enter a workspace to continue."
WORKSPACE_CHANGED = "This tab shows another workspace than the one you entered last. Reload the page."


@dataclass
class Principal:
    user_id: int
    email: str
    name: str
    workspace_id: int
    workspace_slug: str
    role: str
    # Internal staff opening another workspace (support access): `role` is their internal role.
    support: bool = False

    def at_least(self, role: str) -> bool:
        return role_at_least(self.role, role)


class AuthError(HTTPException):
    def __init__(self, detail: str, status_code: int = 401) -> None:
        super().__init__(status_code=status_code, detail=detail, headers={"WWW-Authenticate": "Bearer"} if status_code == 401 else None)


def auth_mode() -> str:
    return (settings.env_value("auth_mode") or "local").strip().lower()


def resolve_local(db: Session, requested: str = "") -> Principal:
    user, ws, member = ensure_local_principal(db)
    if requested and requested != ws.slug:
        other = db.query(Workspace).filter(Workspace.slug == requested).one_or_none()
        if other is None:
            raise AuthError("Workspace not found.", 404)
        member = ensure_membership(db, user, other, "owner")
        db.commit()
        ws = other
    return Principal(user.id, user.email, user.name, ws.id, ws.slug, member.role)


# Our own sign-in (AUTH_MODE=native, AC-4587)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _access_claims(request: Request) -> dict:
    """The verified claims of our access token, from the cookie (or a Bearer header)."""
    from app import native_auth as na

    token = request.cookies.get(na.ACCESS_COOKIE) or ""
    if not token:
        header = request.headers.get("authorization") or ""
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if not token:
        raise AuthError("Sign in to continue.")
    try:
        return na.verify_access(token)
    except na.AuthFailure as exc:
        raise AuthError(str(exc)) from exc


def native_session(request: Request, db: Session, claims: dict | None = None):
    """(user, session) of a valid native access token: the session must be live and the user's."""
    from app import native_auth as na
    from app.models import AuthSession

    claims = claims or _access_claims(request)
    row = db.get(AuthSession, str(claims.get("sid") or ""))
    if not na.session_active(row) or str(row.user_id) != str(claims.get("sub")):
        raise AuthError("Sign in to continue.")
    user = db.get(User, row.user_id)
    if user is None:
        raise AuthError("Sign in to continue.")
    return user, row


def resolve_native(db: Session, request: Request) -> Principal:
    """The token is verified on every request; the session, workspace and membership lookups are cached for
    a few seconds (auth_cache). Sign-out, role changes and removals clear the user's entries at once."""
    claims = _access_claims(request)
    cache_key = auth_cache.key(int(claims.get("sub") or 0), str(claims.get("sid") or ""))
    cached = auth_cache.get(cache_key)
    if cached:
        return Principal(**cached)
    user, row = native_session(request, db, claims)
    if not row.workspace_id:
        raise AuthError(WORKSPACE_REQUIRED, 403)
    ws = db.get(Workspace, row.workspace_id)
    member = membership(db, user, ws) if ws is not None else None
    if ws is None or member is None:
        raise AuthError("You are no longer a member of this workspace.", 403)
    if touch_last_seen(user):
        db.add(user)
        db.commit()
    principal = Principal(user.id, user.email, user.name, ws.id, ws.slug, member.role)
    auth_cache.put(cache_key, asdict(principal))
    return principal


def signed_in_user(request: Request, db: Session) -> User:
    """The signed-in user without a workspace (for the Enter workspace screen)."""
    with context.system():
        if auth_mode() == "native":
            user, _row = native_session(request, db)
            return user
        user, _ws, _member = ensure_local_principal(db)
        db.commit()
        return user


def expected_workspace(request: Request) -> str:
    """The workspace in the page's URL (`/<workspace>/...`), sent by the UI so a request never lands in
    another workspace than the one the tab shows."""
    return (request.headers.get("x-expected-workspace") or "").strip().lower()


def authenticate(request: Request, db: Session) -> Principal:
    expected = expected_workspace(request)
    with context.system():
        if auth_mode() == "native":
            from app import native_auth as na

            if request.method.upper() not in SAFE_METHODS and request.headers.get(na.CSRF_HEADER, "") != na.CSRF_VALUE:
                raise AuthError("Reload the page and try again.", 403)
            principal = resolve_native(db, request)
            # One workspace per session (chosen on /enter): a tab showing another workspace gets 409, except
            # internal staff, who may open any workspace (support access).
            if expected and expected != principal.workspace_slug.lower():
                support = support_principal(db, principal, expected)
                if support is None:
                    raise AuthError(WORKSPACE_CHANGED, 409)
                return support
            return principal
        return resolve_local(db, expected or (request.headers.get("x-workspace") or "").strip())


SUPPORT_ROLES = {"owner", "admin"}


def support_principal(db: Session, principal: Principal, slug: str) -> Principal | None:
    """Support access: an internal member (session in the internal workspace) acting in workspace `slug` with
    their internal role. None when the caller is not in the internal workspace or `slug` is not a workspace."""
    from app.internal import is_internal_slug, record_support_access, support_target

    if not is_internal_slug(principal.workspace_slug):
        return None
    # AC-4628: only internal owners and admins (an internal member is refused like any non-member).
    if principal.role not in SUPPORT_ROLES:
        return None
    target = support_target(db, slug)
    if target is None:
        return None
    record_support_access(db, user_id=principal.user_id, email=principal.email, internal_id=principal.workspace_id, target=target)
    return Principal(principal.user_id, principal.email, principal.name, target.id, target.slug, principal.role, support=True)


def _activate(db: Session, principal: Principal) -> context.WorkspaceContext:
    with context.system():
        ws = db.get(Workspace, principal.workspace_id, populate_existing=True)
        if ws is None:
            raise AuthError("That workspace no longer exists.", 403)
        ctx = build_context(db, ws, user_id=principal.user_id, user_email=principal.email, role=principal.role)
        from app import access

        ctx.access = access.resolve(db, ws.id, principal.role)
        return ctx


def _resolve(request: Request) -> tuple[Principal, context.WorkspaceContext]:
    db = SessionLocal()
    try:
        try:
            principal = authenticate(request, db)
        except IntegrityError:
            # A parallel first request created the same user, workspace or membership; theirs won, so
            # read it back.
            db.rollback()
            principal = authenticate(request, db)
        return principal, _activate(db, principal)
    finally:
        db.close()


async def current_principal(request: Request) -> AsyncIterator[Principal]:
    """FastAPI dependency: authenticate, then run the request inside the caller's workspace.

    Async on purpose: a context variable set in a sync dependency stays in its worker thread.
    """
    principal, ctx = await run_in_threadpool(_resolve, request)
    request.state.principal = principal
    token = context.activate(ctx)
    try:
        yield principal
    finally:
        try:
            context.deactivate(token)
        except ValueError:
            # The endpoint ran in another context copy (threadpool); nothing left to reset here.
            pass


def require_role(minimum: str):
    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if not principal.at_least(minimum):
            raise HTTPException(status_code=403, detail=f"Only workspace {minimum}s can do this.")
        return principal

    return dependency


require_admin = require_role("admin")
require_member = require_role("member")
