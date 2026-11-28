"""Public sign-in routes for AUTH_MODE=native (AC-4587): login, refresh, logout, forgot and reset password.

All of them answer 404 in another auth mode, need the CSRF header (`X-Requested-With: productos`), and are
rate limited per IP and per email. Answers never reveal whether an email has an account.
"""

from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import context, native_auth as na, rate_limit
from app.config import settings
from app.database import get_db
from app.models import AuthSession, AuthToken, User
from app.services import bark

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth")

FORGOT_SENT = "If an account exists for this email, we sent a link to reset the password."


class LoginBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class EmailBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class SignupCompleteBody(BaseModel):
    """Step 2 of sign-up (AC-4622): the account only. The workspace comes next (POST /auth/workspaces)."""
    token: str = Field(min_length=10, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1024)


class TokenBody(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class AcceptBody(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=1024)
    name: str = Field(default="", max_length=200)


def _zone(name: str) -> str:
    """A browser's IANA time zone when it is real, else UTC (never a country assumed in code)."""
    from zoneinfo import ZoneInfo

    try:
        return str(ZoneInfo((name or "").strip()).key) if (name or "").strip() else "UTC"
    except Exception:
        return "UTC"


class WorkspaceBody(BaseModel):
    workspace_name: str = Field(min_length=1, max_length=200)
    workspace_address: str = Field(min_length=2, max_length=60)
    # The "About you" answers (app/signup_questions.py): role, company_size, reasons, heard_from.
    about: dict = Field(default_factory=dict)
    # From the browser: its time zone ("Europe/Berlin") and language tag ("de-DE"), for the workspace's defaults.
    timezone: str = Field("", max_length=64)
    locale: str = Field("", max_length=35)


class ResetBody(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=1024)


def native_only() -> None:
    from app.auth import auth_mode

    if auth_mode() != "native":
        raise HTTPException(status_code=404, detail="Not found")


def require_csrf(request: Request) -> None:
    if request.headers.get(na.CSRF_HEADER, "") != na.CSRF_VALUE:
        raise HTTPException(status_code=403, detail="Reload the page and try again.")


def client_ip(request: Request) -> str:
    # The first X-Forwarded-For hop (set by the ingress, passed on by the web proxy); a client can forge it,
    # so the per-email limits and the account lock are the real guard against guessing.
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "")


def limit(name: str, subject: str, count: int, window: int, *, fail_open: bool = False) -> None:
    try:
        ok = rate_limit.allow(name, subject, count, window)
    except rate_limit.RateLimitUnavailable:
        if fail_open:  # the request carries its own proof (a refresh secret): Redis down must not sign people out
            log.warning("rate limit store unavailable; %s continues without a limit", name)
            return
        raise HTTPException(status_code=503, detail="Sign-in is busy. Try again in a minute.")
    if not ok:
        raise HTTPException(status_code=429, detail="Too many attempts. Wait a minute and try again.")


def record_failure(email: str) -> None:
    try:
        rate_limit.record_failure(email)
    except rate_limit.RateLimitUnavailable:
        raise HTTPException(status_code=503, detail="Sign-in is busy. Try again in a minute.")


GUARDS = [Depends(native_only), Depends(require_csrf)]


# Cookies


def _secure() -> bool:
    return bool(settings.env_value("auth_cookie_secure"))


WORKSPACE_HINT_COOKIE = "pos_ws"
SESSION_MARKER_COOKIE = "pos_session"


def set_session_cookies(response: Response, issued: na.Issued) -> None:
    access = na.issue_access(issued.session.user_id, issued.session.id, issued.session.workspace_id)
    set_access_cookie(response, access)
    max_age = int(na.REFRESH_TTL.total_seconds())
    response.set_cookie(na.REFRESH_COOKIE, issued.refresh_token, max_age=max_age,
                        httponly=True, secure=_secure(), samesite="strict", path=na.REFRESH_COOKIE_PATH)
    # The refresh cookie is sent only to /api/auth, so page loads cannot see it: this marker (no secret)
    # tells the web middleware that a session exists; the page then renews its access cookie itself.
    response.set_cookie(SESSION_MARKER_COOKIE, "1", max_age=max_age, httponly=True, secure=_secure(), samesite="lax", path="/")
    if issued.session.workspace_id is None:
        # A new sign-in enters a workspace again (/enter): forget the address entered before.
        response.delete_cookie(WORKSPACE_HINT_COOKIE, path="/", secure=_secure(), samesite="lax")


def set_access_cookie(response: Response, access: str) -> None:
    response.set_cookie(na.ACCESS_COOKIE, access, max_age=int(na.ACCESS_TTL.total_seconds()),
                        httponly=True, secure=_secure(), samesite="lax", path="/")


def set_workspace_hint(response: Response, slug: str) -> None:
    """The entered workspace's address for the web middleware's routing (not a credential: the API checks
    the session on every request)."""
    response.set_cookie(WORKSPACE_HINT_COOKIE, slug, max_age=int(na.ABSOLUTE_TTL.total_seconds()),
                        httponly=False, secure=_secure(), samesite="lax", path="/")


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(WORKSPACE_HINT_COOKIE, path="/", secure=_secure(), samesite="lax")
    response.delete_cookie(SESSION_MARKER_COOKIE, path="/", secure=_secure(), httponly=True, samesite="lax")
    response.delete_cookie(na.ACCESS_COOKIE, path="/", secure=_secure(), httponly=True, samesite="lax")
    response.delete_cookie(na.REFRESH_COOKIE, path=na.REFRESH_COOKIE_PATH, secure=_secure(), httponly=True, samesite="strict")


def _user_out(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name, "email_verified": user.email_verified_at is not None}


# Routes


@router.post("/login", dependencies=GUARDS)
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    email = na.normalize_email(body.email)
    limit("login-ip", client_ip(request), 10, 60)
    limit("login-email", email, 5, 60)
    try:
        if rate_limit.locked(email):
            raise HTTPException(status_code=429, detail="Too many failed sign-ins. Try again in 15 minutes.")
    except rate_limit.RateLimitUnavailable:
        raise HTTPException(status_code=503, detail="Sign-in is busy. Try again in a minute.")
    if na.is_sso_only(email):
        raise HTTPException(status_code=400, detail=na.SSO_ONLY)
    with context.system():
        user = na.user_by_email(db, email)
        if user is None or not user.password_hash:
            na.burn_time(body.password)
            record_failure(email)
            raise HTTPException(status_code=401, detail=na.INVALID_CREDENTIALS)
        if not na.verify_password(user.password_hash, body.password):
            record_failure(email)
            raise HTTPException(status_code=401, detail=na.INVALID_CREDENTIALS)
        rate_limit.clear_failures(email)
        if user.email_verified_at is None:
            # The password is right, so saying this reveals nothing new.
            _send_verify_link(db, user)
            raise HTTPException(status_code=403, detail="Confirm your email first. We sent you a new link.")
        if na._hasher.check_needs_rehash(user.password_hash):
            user.password_hash = na.hash_password(body.password)
        user.last_login_at = na.now()
        db.add(user)
        issued = na.create_session(db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent", ""))
        db.commit()
        set_session_cookies(response, issued)
        return {"user": _user_out(user)}


@router.post("/refresh", dependencies=GUARDS)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(na.REFRESH_COOKIE) or ""
    limit("refresh-ip", client_ip(request), 60, 60, fail_open=True)
    with context.system():
        try:
            issued = na.rotate_session(db, raw)
        except na.RefreshRaced:
            # Another tab renewed the session a moment ago and the browser already has its new cookies: keep
            # them (no cookie changes here) and let the page retry.
            db.rollback()
            return JSONResponse({"detail": "Renewed in another tab. Retry."}, status_code=409)
        except na.AuthFailure as exc:
            db.rollback()
            refused = JSONResponse({"detail": str(exc)}, status_code=401)
            clear_session_cookies(refused)  # both cookies: a dead session must not linger in the browser
            return refused
        user = db.get(User, issued.session.user_id)
        if user is None:
            db.rollback()
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        db.commit()
        set_session_cookies(response, issued)
        return {"user": _user_out(user)}


@router.post("/logout", dependencies=GUARDS)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    with context.system():
        row = _current_session(request, db)
        if row is not None:
            na.revoke_session(db, row, "logout")
            db.commit()
            na._forget(row.user_id)  # again after the commit: a request in between may have cached it
    clear_session_cookies(response)
    return {"ok": True}


@router.post("/logout-all", dependencies=GUARDS)
def logout_all(request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign out of every device (Settings → Security)."""
    with context.system():
        row = _current_session(request, db)
        if row is None or not na.session_active(row):
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        ended = na.revoke_all_sessions(db, row.user_id, "logout_all")
        db.commit()
        na._forget(row.user_id)
    clear_session_cookies(response)
    return {"ok": True, "sessions_ended": ended}


@router.post("/forgot-password", dependencies=GUARDS)
def forgot_password(body: EmailBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    email = na.normalize_email(body.email)
    limit("forgot-ip", client_ip(request), 10, 60)
    try:
        allowed = rate_limit.allow("forgot-email", email, 3, 3600)
    except rate_limit.RateLimitUnavailable:
        raise HTTPException(status_code=503, detail="Try again in a minute.")
    # The same answer whether or not the account exists, has a password, or hit the limit.
    if allowed and not na.is_sso_only(email):
        with context.system():
            user = na.user_by_email(db, email)
            # Also without a password yet (accounts from before AC-4587, or joined with SSO): the link proves
            # the address, so it may set the first password.
            if user is not None:
                na.expire_links(db, "reset", email)
                raw = na.create_link(db, "reset", email, user_id=user.id)
                db.commit()
                # In the background: the answer takes the same time whether or not the account exists.
                background.add_task(_send, user.email, "reset", {"first_name": _first_name(user), "reset_link": na.public_link("/reset-password", raw),
                                            "expiry_minutes": int(na.LINK_TTL["reset"].total_seconds() // 60)})
    return {"ok": True, "message": FORGOT_SENT}


@router.post("/reset-password", dependencies=GUARDS)
def reset_password(body: ResetBody, request: Request, db: Session = Depends(get_db)):
    limit("reset-ip", client_ip(request), 10, 60)
    with context.system():
        pending = na.peek_link(db, "reset", body.token)
        user = db.get(User, pending.user_id) if pending is not None and pending.user_id else None
        if user is None:
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Ask for a new one.")
        try:
            na.check_password(body.password, user.email)
        except na.PasswordRejected as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if na.reuses_recent_password(db, user, body.password):
            raise HTTPException(status_code=422, detail=f"Choose a password you have not used for your last {na.HISTORY_COUNT} passwords.")
        if na.claim_link(db, "reset", body.token) is None:  # someone used it in the meantime
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Ask for a new one.")
        na.set_password(db, user, body.password)
        if user.email_verified_at is None:
            user.email_verified_at = na.now()  # the reset link proves the address
        na.expire_links(db, "reset", user.email)
        na.revoke_all_sessions(db, user.id, "password_reset")
        db.commit()
        na._forget(user.id)
    try:
        rate_limit.clear_failures(user.email)  # the reset proved the address: a lock must not block the new password
    except rate_limit.RateLimitUnavailable:
        log.warning("rate limit store unavailable; login failures not cleared after a reset")
    _send(user.email, "password_changed", {"first_name": _first_name(user)})
    return {"ok": True, "message": "Your password is changed. Sign in with the new password."}


# Sign-up (self-serve): work email -> link -> password + the new workspace (owner)

MICROSOFT_UNTRUSTED = ("Microsoft sign-in is not set up for your organization yet. Sign in with your password or Google, or open "
                       "an invitation and join with Microsoft from there.")
# AC-4621: shown inline on the sign-up pages. Personal and throwaway addresses may still join by invitation.
PERSONAL_EMAIL = "Please sign up with your work email address. To join a team, ask its admin for an invitation."
SIGNUP_SENT = "Check your inbox: we sent a link to finish signing up."


@router.post("/signup", dependencies=GUARDS)
def signup(body: EmailBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    email = na.normalize_email(body.email)
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    if na.is_personal(email):
        raise HTTPException(status_code=400, detail=PERSONAL_EMAIL)
    if na.is_sso_only(email):
        raise HTTPException(status_code=400, detail="Sign up with Google or Microsoft for this email address.")
    limit("signup-ip", client_ip(request), 10, 60)
    try:
        allowed = rate_limit.allow("signup-email", email, 3, 3600)
    except rate_limit.RateLimitUnavailable:
        raise HTTPException(status_code=503, detail="Try again in a minute.")
    if allowed:  # the same answer either way: it never says whether the email has an account
        with context.system():
            na.expire_links(db, "verify", email)
            raw = na.create_link(db, "verify", email)  # no user yet: a sign-up link
            db.commit()
        background.add_task(_send, email, "verify", {"first_name": email.partition("@")[0], "verify_link": na.public_link("/sign-up", raw),
                                "expiry_hours": int(na.LINK_TTL["verify"].total_seconds() // 3600)})
    return {"ok": True, "message": SIGNUP_SENT}


@router.get("/signup/{token}", dependencies=[Depends(native_only)])
def signup_link(token: str, request: Request, db: Session = Depends(get_db)):
    """The email a sign-up link was sent to (the account step shows it as confirmed). Only the link's holder,
    who received it by email, can ask."""
    limit("signup-ip", client_ip(request), 30, 60)
    with context.system():
        link = na.peek_link(db, "verify", token)
        if link is None or link.user_id is not None:
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Sign up again.")
        return {"email": link.email}


@router.post("/signup/complete", dependencies=GUARDS)
def signup_complete(body: SignupCompleteBody, request: Request, response: Response, db: Session = Depends(get_db)):
    """The emailed link: name and password make the account and sign in. The workspace is the next step
    (/create-workspace); a person who stops here resumes there at the next sign-in."""
    limit("signup-ip", client_ip(request), 10, 60)
    with context.system():
        link = na.peek_link(db, "verify", body.token)
        if link is None or link.user_id is not None:
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Sign up again.")
        email = link.email
        if na.is_personal(email):  # blocked after the link was sent (internal console, Sign-up rules)
            raise HTTPException(status_code=400, detail=PERSONAL_EMAIL)
        user = na.user_by_email(db, email)
        if user is not None and (user.password_hash or _owns_a_workspace(db, user.id)):
            raise HTTPException(status_code=409, detail="You already have an account. Sign in, or use Forgot password to set a password.")
        try:
            na.check_password(body.password, email)
        except na.PasswordRejected as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if na.claim_link(db, "verify", body.token) is None:
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Sign up again.")
        if user is None:
            user = _new_user(db, email, body.name)
        user.name = body.name.strip() or user.name
        na.set_password(db, user, body.password)
        user.email_verified_at = user.email_verified_at or na.now()  # the link proved the address
        user.last_login_at = na.now()
        db.add(user)
        issued = na.create_session(db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent", ""))
        db.commit()
        set_session_cookies(response, issued)
        log.info("sign-up: account %s made; the workspace comes next", user.id)
        return {"ok": True, "next": "/create-workspace", "user": _user_out(user)}


@router.post("/workspaces", dependencies=GUARDS)
def create_own_workspace(body: WorkspaceBody, request: Request, response: Response, db: Session = Depends(get_db)):
    """Steps 3 and 4 of sign-up (AC-4622): the workspace (name, address) and the "About you" answers. For a
    signed-in person with a work email who owns no workspace right now (after a transfer they may create
    one again). The answers are stored on the workspace for internal staff; they change nothing else."""
    from app.auth import native_session
    from app.invitations import InviteRejected, check_new_address
    from app.signup_questions import AnswerRejected, clean_answers
    from app.workspaces import create_workspace

    with context.system():
        user, row = native_session(request, db)
        db.query(User).filter(User.id == user.id).with_for_update().one()  # parallel calls cannot both pass the check
        refusal = _create_refusal(db, user)
        if refusal:
            raise HTTPException(status_code=403 if refusal == PERSONAL_EMAIL else 409, detail=refusal)
        try:
            slug = check_new_address(db, body.workspace_address)
            answers = clean_answers(body.about, user.id)
        except (InviteRejected, AnswerRejected) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        from app.services.market import country_from_locale

        ws = create_workspace(db, body.workspace_name.strip(), slug=slug, owner=user, timezone=_zone(body.timezone),
                              country=country_from_locale(body.locale))
        ws.signup_profile = answers
        db.add(ws)
        row.workspace_id = ws.id
        db.add(row)
        db.commit()
        na._forget(user.id)
        set_access_cookie(response, na.issue_access(user.id, row.id, ws.id))
        set_workspace_hint(response, ws.slug)
        return {"ok": True, "slug": ws.slug}


@router.post("/verify-email", dependencies=GUARDS)
def verify_email(body: TokenBody, request: Request, db: Session = Depends(get_db)):
    limit("verify-ip", client_ip(request), 20, 60)
    with context.system():
        link = na.peek_link(db, "verify", body.token)
        if link is None or link.user_id is None:  # sign-up links finish on /sign-up
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Sign in to get a new one.")
        if na.claim_link(db, "verify", body.token) is None:
            raise HTTPException(status_code=400, detail="This link is not valid or has expired. Sign in to get a new one.")
        user = db.get(User, link.user_id)
        if user is not None and user.email_verified_at is None:
            user.email_verified_at = na.now()
            db.add(user)
        db.commit()
    return {"ok": True, "message": "Your email is confirmed. You can sign in now."}


# Invitations: open the link, then join with a password (new or existing account) or with SSO


@router.get("/invitations/{token}", dependencies=[Depends(native_only)])
def invitation(token: str, request: Request, db: Session = Depends(get_db)):
    from app.models import SsoIdentity, Workspace

    limit("invite-ip", client_ip(request), 30, 60)
    with context.system():
        link = na.peek_link(db, "invite", token)
        ws = db.get(Workspace, link.workspace_id) if link is not None and link.workspace_id else None
        if ws is None:
            raise HTTPException(status_code=404, detail="This invitation is not valid or has expired. Ask for a new one.")
        inviter = db.get(User, link.created_by_user_id) if link.created_by_user_id else None
        user = na.user_by_email(db, link.email)
        has_sso = bool(user and db.query(SsoIdentity.id).filter(SsoIdentity.user_id == user.id).first())
        # account_exists: the page asks for the existing password; without one the person chooses a password
        # (or uses Google / Microsoft).
        from app.access import role_label

        return {"email": link.email, "workspace_name": ws.name or ws.slug, "workspace_slug": ws.slug, "role": link.role,
                "role_label": role_label(db, ws.id, link.role),
                "inviter_name": (inviter.name or inviter.email) if inviter else "",
                "account_exists": bool(user and user.password_hash), "has_sso": has_sso,
                "sso_only": na.is_sso_only(link.email)}


@router.post("/invitations/accept", dependencies=GUARDS)
def accept_invitation(body: AcceptBody, request: Request, response: Response, db: Session = Depends(get_db)):
    from app.invitations import InviteRejected, join
    from app.models import Workspace

    limit("invite-ip", client_ip(request), 30, 60)
    with context.system():
        link = na.peek_link(db, "invite", body.token)
        ws = db.get(Workspace, link.workspace_id) if link is not None and link.workspace_id else None
        if ws is None:
            raise HTTPException(status_code=400, detail="This invitation is not valid or has expired. Ask for a new one.")
        if na.is_sso_only(link.email):
            raise HTTPException(status_code=400, detail=na.SSO_ONLY)
        user = na.user_by_email(db, link.email)
        if user is not None and user.password_hash:
            # An existing account: its own password, with the same failure limits as sign-in.
            limit("login-email", link.email, 5, 60)
            try:
                if rate_limit.locked(link.email):
                    raise HTTPException(status_code=429, detail="Too many failed sign-ins. Try again in 15 minutes.")
            except rate_limit.RateLimitUnavailable:
                raise HTTPException(status_code=503, detail="Sign-in is busy. Try again in a minute.")
            if not na.verify_password(user.password_hash, body.password):
                record_failure(link.email)
                raise HTTPException(status_code=401, detail=na.INVALID_CREDENTIALS)
        else:
            try:
                na.check_password(body.password, link.email)
            except na.PasswordRejected as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        if na.claim_link(db, "invite", body.token) is None:
            raise HTTPException(status_code=400, detail="This invitation is not valid or has expired. Ask for a new one.")
        if user is None:
            user = _new_user(db, link.email, body.name or "")
        if not user.password_hash:
            na.set_password(db, user, body.password)
        if body.name.strip() and not user.name:
            user.name = body.name.strip()
        user.email_verified_at = user.email_verified_at or na.now()  # the invitation link proved the address
        user.last_login_at = na.now()
        try:
            join(db, user, link)
        except InviteRejected as exc:
            db.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        issued = na.create_session(db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent", ""))
        issued.session.workspace_id = ws.id
        db.commit()
        set_session_cookies(response, issued)
        set_workspace_hint(response, ws.slug)
        return {"ok": True, "slug": ws.slug, "user": _user_out(user)}


# Google and Microsoft through authn (app/sso.py)


class SsoStartBody(BaseModel):
    intent: str = Field(default="login", pattern="^(login|signup|invite)$")
    invite_token: str = Field(default="", max_length=200)


class SsoExchangeBody(BaseModel):
    # authn's Microsoft tokens carry Microsoft's claims and an encrypted provider token: about 8.5 kB seen.
    token: str = Field(min_length=10, max_length=32000)
    state: str = Field(min_length=10, max_length=200)


@router.get("/config", dependencies=[Depends(native_only)])
def auth_config():
    """What the sign-in pages may offer."""
    from app import sso

    return {"password": True, "sso": sso.configured(), "providers": list(sso.PROVIDERS) if sso.configured() else []}


@router.post("/sso/{provider}/start", dependencies=GUARDS)
def sso_start(provider: str, body: SsoStartBody, request: Request, response: Response):
    from app import sso

    limit("sso-ip", client_ip(request), 30, 60)
    state = sso.new_state()
    try:
        url = sso.initiate(provider, state)
    except sso.SsoError as exc:
        raise HTTPException(status_code=503 if "not" in str(exc) else 400, detail=str(exc)) from exc
    sealed = sso.seal_state({"state": state, "provider": provider, "intent": body.intent, "invite": body.invite_token})
    response.set_cookie(sso.STATE_COOKIE, sealed, max_age=sso.STATE_TTL_SECONDS, httponly=True, secure=_secure(),
                        samesite="lax", path=sso.STATE_COOKIE_PATH)
    return {"auth_url": url}


@router.get("/sso/callback/{provider}", dependencies=[Depends(native_only)])
def sso_callback(provider: str):
    """authn returns here with the token in the URL fragment. A redirect keeps the fragment, and the web page
    reads it (a server never sees a fragment)."""
    from app import sso

    if provider not in sso.PROVIDERS:
        raise HTTPException(status_code=404, detail="Not found")
    return RedirectResponse(f"/sso-callback?provider={provider}", status_code=302)


@router.post("/sso/{provider}/exchange", dependencies=GUARDS)
def sso_exchange(provider: str, body: SsoExchangeBody, request: Request, response: Response, db: Session = Depends(get_db)):
    """The state cookie works once: it is deleted on success and on every refusal (an HTTPException would
    drop cookie changes made on `response`, so a refusal is answered here with the deletion)."""
    from app import sso

    try:
        try:
            return _sso_exchange(provider, body, request, response, db)
        except IntegrityError:
            # Two exchanges for the same new account at once (two tabs): the other one made the user or the link.
            db.rollback()
            log.info("parallel SSO sign-in for the same account refused")
            raise HTTPException(status_code=409, detail="This sign-in was finished in another window. Reload the page.")
    except HTTPException as exc:
        refused = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        refused.delete_cookie(sso.STATE_COOKIE, path=sso.STATE_COOKIE_PATH, secure=_secure(), httponly=True, samesite="lax")
        return refused


def _sso_exchange(provider: str, body: SsoExchangeBody, request: Request, response: Response, db: Session):
    from app import sso
    from app.invitations import InviteRejected, join
    from app.models import SsoIdentity, Workspace

    limit("sso-ip", client_ip(request), 30, 60)
    saved = sso.open_state(request.cookies.get(sso.STATE_COOKIE) or "")
    response.delete_cookie(sso.STATE_COOKIE, path=sso.STATE_COOKIE_PATH, secure=_secure(), httponly=True, samesite="lax")
    # The state must come back to the browser that started the sign-in (stops login CSRF).
    if saved is None or saved.get("provider") != provider or not hmac.compare_digest(str(saved.get("state")), body.state):
        raise HTTPException(status_code=400, detail="This sign-in was started in another window or took too long. Try again.")
    try:
        who = sso.introspect(body.token, provider, str(saved.get("state")))
    except sso.SsoError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    intent = saved.get("intent") or "login"
    with context.system():
        identity = db.query(SsoIdentity).filter(SsoIdentity.provider == provider, SsoIdentity.subject == who.subject).one_or_none()
        user = db.get(User, identity.user_id) if identity is not None else na.user_by_email(db, who.email)
        invite = None
        if intent == "invite":
            invite = na.peek_link(db, "invite", str(saved.get("invite") or ""))
            if invite is None:
                raise HTTPException(status_code=400, detail="This invitation is not valid or has expired. Ask for a new one.")
            if invite.email != who.email:
                raise HTTPException(status_code=403, detail=f"This invitation is for {invite.email}. Sign in with that account.")
        if identity is None and not who.email_trusted:
            # Microsoft from a tenant we do not list: its email proves nothing. Only an invitation link (sent to
            # that address) may link this account; after that, sign-in matches the tenant + object id.
            if invite is None:
                raise HTTPException(status_code=403, detail=MICROSOFT_UNTRUSTED)
            user = na.user_by_email(db, invite.email)
        if user is None:
            if intent == "signup" and na.is_personal(who.email):
                raise HTTPException(status_code=400, detail=PERSONAL_EMAIL)
            if intent == "login":
                pending = (db.query(AuthToken).filter(AuthToken.kind == "invite", AuthToken.email == who.email,
                                                      AuthToken.used_at.is_(None), AuthToken.expires_at > na.now()).first())
                if pending is not None:
                    raise HTTPException(status_code=403, detail="You have a pending invitation. Open the invitation link in your "
                                                                "email and choose Google or Microsoft there to join.")
                raise HTTPException(status_code=403, detail="There is no account for this email. Ask your workspace admin for an "
                                                            "invitation, or sign up.")
            user = User(email=who.email, name=who.name)
            db.add(user)
            db.flush()
        elif identity is None and na.normalize_email(user.email) != who.email:
            raise HTTPException(status_code=403, detail="This account is linked to another email address.")
        if identity is None:
            db.add(SsoIdentity(user_id=user.id, provider=provider, subject=who.subject, email=who.email))
        else:
            identity.last_login_at = na.now()
        if who.email_trusted or invite is not None:
            user.email_verified_at = user.email_verified_at or na.now()   # the provider or the invitation proved it
        user.auth_method = "both" if user.password_hash else "sso"
        user.name = user.name or who.name
        user.last_login_at = na.now()
        db.add(user)
        workspace_id, next_path = None, "/enter"
        if invite is not None:
            if na.claim_link(db, "invite", str(saved.get("invite"))) is None:
                raise HTTPException(status_code=400, detail="This invitation is not valid or has expired. Ask for a new one.")
            try:
                join(db, user, invite)
            except InviteRejected as exc:
                db.rollback()
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            ws = db.get(Workspace, invite.workspace_id)
            workspace_id, next_path = ws.id, f"/workspace/{ws.slug}"
        elif intent == "signup" and not _owns_a_workspace(db, user.id):
            next_path = "/create-workspace"
        issued = na.create_session(db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent", ""))
        issued.session.workspace_id = workspace_id
        db.commit()
        set_session_cookies(response, issued)
        if invite is not None:
            set_workspace_hint(response, next_path.rsplit("/", 1)[1])
        return {"ok": True, "next": next_path, "user": _user_out(user)}


# Helpers


def _new_user(db: Session, email: str, name: str) -> User:
    """A new user row. The unique email index refuses a second one made at the same moment (two tabs)."""
    user = User(email=email, name=(name or "").strip())
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This account was just created in another window. Sign in instead.") from None
    return user


def _owns_a_workspace(db: Session, user_id: int) -> bool:
    from app.models import Membership

    return db.query(Membership.id).filter(Membership.user_id == user_id, Membership.role == "owner").first() is not None


OWNS_ONE = "You already own a workspace. Transfer its ownership first, or ask Loop support to create another one."


def _create_refusal(db: Session, user: User) -> str:
    """Why this person may not create a workspace now ("" when they may): a work email that owns none."""
    if na.is_personal(user.email):
        return PERSONAL_EMAIL
    if _owns_a_workspace(db, user.id):
        return OWNS_ONE
    return ""


def _name_from_domain(email: str) -> str:
    """priya@acme-labs.co.in -> "Acme Labs" (a suggestion the person can change)."""
    label = na.email_domain(email).split(".")[0]
    return " ".join(part.capitalize() for part in label.replace("_", "-").split("-") if part)[:200]


def _domain_in_use(db: Session, user: User) -> bool:
    """Someone else with the same email domain is already in a workspace (the soft notice; nothing about which)."""
    from app.internal import internal_workspace
    from app.models import Membership

    domain = na.email_domain(user.email)
    if not domain:
        return False
    internal = internal_workspace(db)
    query = (db.query(Membership.id).join(User, User.id == Membership.user_id)
             .filter(User.id != user.id, func.lower(User.email).endswith(f"@{domain}", autoescape=True)))
    if internal is not None:
        query = query.filter(Membership.workspace_id != internal.id)
    return query.first() is not None


def _address_answer(db: Session, wanted: str) -> dict:
    from app.invitations import InviteRejected, check_new_address

    address = (wanted or "").strip().lower()
    try:
        check_new_address(db, address)
        return {"address": address, "available": True, "message": f"{address} is available"}
    except InviteRejected as exc:
        suggestion = ""
        if address and "already uses" in str(exc):
            for n in range(2, 50):
                candidate = f"{address[:56].rstrip('-')}-{n}"
                try:
                    suggestion = check_new_address(db, candidate)
                    break
                except InviteRejected:
                    continue
        text = f"{exc} Try {suggestion}." if suggestion else str(exc)
        return {"address": address, "available": False, "message": text, "suggestion": suggestion}


@router.get("/workspace-setup", dependencies=[Depends(native_only)])
def workspace_setup(request: Request, db: Session = Depends(get_db)):
    """What the create-workspace screens need: may this person create one, a suggested name and address from
    their email domain, whether people from that domain already use Loop, and the "About you" questions."""
    from app.auth import native_session
    from app.invitations import addressify
    from app.signup_questions import questions_out

    with context.system():
        user, _row = native_session(request, db)
        name = _name_from_domain(user.email)
        suggested = _address_answer(db, addressify(name)) if name else {"address": "", "available": False}
        address = suggested["address"] if suggested.get("available") else suggested.get("suggestion", "")
        return {"email": user.email, "user_name": user.name, "refusal": _create_refusal(db, user),
                "suggested_name": name, "suggested_address": address, "domain_in_use": _domain_in_use(db, user),
                "questions": questions_out()}


@router.get("/workspace-address", dependencies=[Depends(native_only)])
def workspace_address(address: str, request: Request, db: Session = Depends(get_db)):
    """Is this workspace address free (the live check on the create-workspace screen)? Signed-in only."""
    from app.auth import native_session

    with context.system():
        user, _row = native_session(request, db)
        limit("address-check", str(user.id), 60, 60)
        return _address_answer(db, address[:80])


def _current_session(request: Request, db: Session) -> AuthSession | None:
    raw = request.cookies.get(na.REFRESH_COOKIE) or ""
    if raw:
        row = db.query(AuthSession).filter(AuthSession.refresh_hash == na.digest(raw)).one_or_none()
        if row is not None:
            return row
    token = request.cookies.get(na.ACCESS_COOKIE) or ""
    if not token:
        header = request.headers.get("authorization") or ""
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if token:
        try:
            claims = na.verify_access(token)
        except na.AuthFailure:
            return None
        return db.get(AuthSession, str(claims.get("sid") or ""))
    return None


def _send_verify_link(db: Session, user: User) -> None:
    try:
        if not rate_limit.allow("verify-email", user.email, 5, 3600):
            return
    except rate_limit.RateLimitUnavailable:
        return
    na.expire_links(db, "verify", user.email)
    raw = na.create_link(db, "verify", user.email, user_id=user.id)
    db.commit()  # the link exists before the email that carries it
    _send(user.email, "verify", {"first_name": _first_name(user), "verify_link": na.public_link("/verify-email", raw),
                                 "expiry_hours": int(na.LINK_TTL["verify"].total_seconds() // 3600)})


def _first_name(user: User) -> str:
    """Bark templates greet by first name (the same variable the other Bark templates use)."""
    return (user.name or "").strip().split(" ")[0] or user.email.partition("@")[0]


def _send(to: str, template: str, data: dict) -> None:
    try:
        bark.send_template(to, template, data)
    except bark.BarkUnavailable:
        log.error("email %s to a user could not be sent (Bark)", template)
    except Exception:  # runs as a background task too: never let it fail silently
        log.exception("email %s to a user could not be sent", template)
