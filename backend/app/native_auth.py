"""Our own sign-in (AUTH_MODE=native, AC-4587): passwords, sessions and one-time links.

Design (decisions recorded on AC-4587):
- Passwords: argon2id. 10-128 characters, not one of the 10,000 most common passwords, not the email;
  the last 5 cannot be reused.
- Sessions: a short access token (JWT, HS256, 15 minutes) and an opaque refresh token (7 days, sliding,
  at most 30 days, ended after 4 hours idle). Both live in httpOnly cookies; only the refresh token's hash
  is stored (`auth_sessions`). Each refresh rotates it; showing the previous one again ends the session.
- The workspace is chosen on /enter and kept on the session, so every request knows it.
- One-time links (verify email 24 h, invitation 7 days, password reset 30 minutes): random 32 bytes,
  stored as a SHA-256 hash, single use.
- Addresses in SSO_ONLY_DOMAINS (the operator's own domains) sign in with Google or Microsoft only.
- Personal and throwaway email domains cannot sign up or create a workspace (app/email_domains.py,
  AC-4621). Invited, they may use a password like anyone else: the invitation link proves the inbox.

Everything here runs outside a workspace (platform tables), inside `context.system()`.
"""

from __future__ import annotations

import re
import base64
import hashlib
import hmac
import logging
import os
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.config import data_root, settings
from app.models import AuthSession, AuthToken, PasswordHistory, User

log = logging.getLogger(__name__)

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)
ABSOLUTE_TTL = timedelta(days=30)
IDLE_TTL = timedelta(hours=4)
LINK_TTL = {"verify": timedelta(hours=24), "invite": timedelta(days=7), "reset": timedelta(minutes=30)}
HISTORY_COUNT = 5
# The previous refresh token sent again this soon after a rotation is a parallel tab, not a copied token.
REFRESH_RACE_GRACE = timedelta(seconds=30)
PASSWORD_MIN, PASSWORD_MAX = 10, 128

ACCESS_COOKIE = "pos_access"
REFRESH_COOKIE = "pos_refresh"
REFRESH_COOKIE_PATH = "/api/auth"
ISSUER = AUDIENCE = "productos"
# State-changing requests must carry this header: a cross-site form cannot set it (CSRF), and the
# cookies are SameSite as a second guard.
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "productos"


INVALID_CREDENTIALS = "The email or password is not correct."
SSO_ONLY = "Sign in with Google or Microsoft for this email address."


class AuthFailure(Exception):
    """A sign-in problem that is safe to show (no detail about which part was wrong)."""


class RefreshRaced(AuthFailure):
    """The refresh token was rotated a moment ago by a parallel request (another tab): not a replay."""


class PasswordRejected(ValueError):
    """A new password does not meet the rules; the message says which."""


def now() -> datetime:
    return datetime.utcnow()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def email_domain(email: str) -> str:
    return normalize_email(email).rpartition("@")[2]


def is_sso_only(email: str) -> bool:
    """The operator's own addresses (SSO_ONLY_DOMAINS): Google or Microsoft only, never a password."""
    return email_domain(email) in sso_only_domains()


def sso_only_domains() -> frozenset[str]:
    """SSO_ONLY_DOMAINS: comma-separated email domains that may never use a password (empty = none)."""
    from app.config import settings

    raw = str(settings.env_value("sso_only_domains") or "")
    return frozenset(d.strip().lower().lstrip("@") for d in raw.split(",") if d.strip())


def is_personal(email: str) -> bool:
    """A personal or throwaway address (or a subdomain of one): it cannot sign up or create a workspace."""
    from app.email_domains import is_blocked

    return is_blocked(email)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_secret() -> str:
    return secrets.token_urlsafe(32)


# Passwords

_hasher = PasswordHasher()  # argon2id with the library's current defaults
_dummy_hash: str | None = None
_common: frozenset[str] | None = None
SERVICE_WORDS = frozenset({"productos", "loop", "marketing"})  # words anyone guessing here tries first
COMMON_PASSWORDS = Path(__file__).resolve().parent / "static" / "auth" / "common-passwords.txt"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return bool(stored) and _hasher.verify(stored, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_time(password: str) -> None:
    """Hash once anyway when there is no user, so the answer takes as long as a real check."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash(secrets.token_urlsafe(16))
    verify_password(_dummy_hash, password)


def _common_passwords() -> frozenset[str]:
    global _common
    if _common is None:
        try:
            _common = frozenset(line.strip().lower() for line in COMMON_PASSWORDS.read_text(encoding="utf-8").splitlines() if line.strip())
        except OSError:
            log.error("common password list missing at %s", COMMON_PASSWORDS)
            _common = frozenset()
    return _common


def check_password(password: str, email: str = "") -> None:
    """Raise PasswordRejected when `password` breaks the rules."""
    if len(password) < PASSWORD_MIN:
        raise PasswordRejected(f"Use at least {PASSWORD_MIN} characters.")
    if len(password) > PASSWORD_MAX:
        raise PasswordRejected(f"Use at most {PASSWORD_MAX} characters.")
    lowered = password.strip().lower()
    # "Password@123", "admin123456", "welcome12345": a common word with digits or symbols around it.
    base = re.sub(r"^[^a-z]+|[^a-z]+$", "", lowered)
    common = _common_passwords()
    if lowered in common or (len(base) >= 4 and (base in common or base in SERVICE_WORDS)):
        raise PasswordRejected("This password is too common. Choose another one.")
    if len(set(lowered)) < 5:
        raise PasswordRejected("Use more different characters.")
    address = normalize_email(email)
    local = address.partition("@")[0]
    if address and (lowered in {address, local} or (len(local) >= 4 and re.sub(r"[^a-z]", "", base) == re.sub(r"[^a-z]", "", local))):
        raise PasswordRejected("Do not use your email address as the password.")


def reuses_recent_password(db: Session, user: User, password: str) -> bool:
    hashes = [user.password_hash] if user.password_hash else []
    hashes += [row.password_hash for row in db.query(PasswordHistory).filter(PasswordHistory.user_id == user.id)
               .order_by(PasswordHistory.id.desc()).limit(HISTORY_COUNT - 1)]
    return any(verify_password(stored, password) for stored in hashes)


def set_password(db: Session, user: User, password: str) -> None:
    """Store a new password (rules already checked); the old hash goes to the history."""
    if user.password_hash:
        db.add(PasswordHistory(user_id=user.id, password_hash=user.password_hash))
    user.password_hash = hash_password(password)
    user.auth_method = "both" if user.auth_method in {"sso", "both"} else "password"
    db.add(user)


# Access tokens (JWT)

_secret_lock = threading.Lock()


def _secrets() -> list[tuple[str, str]]:
    """[(key id, secret)], the first one signs. From AUTH_TOKEN_SECRETS ("kid:secret,kid:secret"); without it
    (laptop, tests) a random secret is kept in the data folder."""
    raw = (settings.env_value("auth_token_secrets") or "").strip()
    if raw:
        pairs = []
        for index, item in enumerate(part.strip() for part in raw.split(",") if part.strip()):
            kid, sep, secret = item.partition(":")
            pairs.append((kid, secret) if sep and secret else (f"k{index}", item))
        return pairs
    if settings.is_production:
        raise RuntimeError("AUTH_TOKEN_SECRETS is not set")
    path = data_root() / ".auth-token-secret"
    with _secret_lock:
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
            os.chmod(path, 0o600)
        return [("local", path.read_text(encoding="utf-8").strip())]


def issue_access(user_id: int, session_id: str, workspace_id: int | None) -> str:
    kid, secret = _secrets()[0]
    issued = now()
    claims = {"sub": str(user_id), "sid": session_id, "ws": workspace_id, "typ": "access", "jti": uuid.uuid4().hex,
              "iss": ISSUER, "aud": AUDIENCE, "iat": issued, "exp": issued + ACCESS_TTL}
    return jwt.encode(claims, secret, algorithm="HS256", headers={"kid": kid})


def verify_access(token: str) -> dict:
    """The claims of a valid access token; AuthFailure otherwise."""
    try:
        kid = jwt.get_unverified_header(token).get("kid") or ""
    except jwt.PyJWTError as exc:
        raise AuthFailure("Sign in to continue.") from exc
    keys = dict(_secrets())
    secret = keys.get(kid)
    if not secret:
        raise AuthFailure("Sign in to continue.")
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                            options={"require": ["exp", "iat", "sub", "sid", "typ"]}, leeway=10)
    except jwt.PyJWTError as exc:
        raise AuthFailure("Sign in to continue.") from exc
    if claims.get("typ") != "access":
        raise AuthFailure("Sign in to continue.")
    return claims


# Sessions (refresh tokens)


@dataclass
class Issued:
    session: AuthSession
    refresh_token: str


def create_session(db: Session, user: User, *, ip: str = "", user_agent: str = "") -> Issued:
    raw = new_secret()
    stamp = now()
    row = AuthSession(id=uuid.uuid4().hex, user_id=user.id, refresh_hash=digest(raw), previous_refresh_hash="",
                      created_at=stamp, last_used_at=stamp, expires_at=stamp + REFRESH_TTL,
                      absolute_expires_at=stamp + ABSOLUTE_TTL, ip=(ip or "")[:64], user_agent=(user_agent or "")[:300])
    db.add(row)
    db.flush()
    return Issued(row, raw)


def session_active(row: AuthSession | None, at: datetime | None = None) -> bool:
    at = at or now()
    return (row is not None and row.revoked_at is None and row.expires_at > at and row.absolute_expires_at > at
            and at - row.last_used_at < IDLE_TTL)


def _next_refresh(raw: str, session_id: str, secret: str) -> str:
    """The token that follows `raw`. Derived (not random) so a retry with the previous token inside the grace
    window gets the same new token back: a refresh whose answer never reached the browser (the page navigated
    away, the network dropped) must not end the session."""
    mac = hmac.new(secret.encode("utf-8"), f"refresh:{session_id}:{raw}".encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")


def rotate_session(db: Session, raw: str) -> Issued:
    """Refresh: a new refresh token for the same session. Replaying an earlier token ends the session (it was
    copied); an unknown, expired or idle one is refused."""
    hashed = digest(raw or "")
    row = db.query(AuthSession).filter(AuthSession.refresh_hash == hashed).with_for_update().one_or_none()
    if row is None:
        replayed = (db.query(AuthSession).filter(AuthSession.previous_refresh_hash == hashed, AuthSession.revoked_at.is_(None))
                    .with_for_update().one_or_none())
        if replayed is not None:
            if now() - replayed.last_used_at < REFRESH_RACE_GRACE:
                # The previous token, a moment after it was rotated: a second tab, or a lost answer. When the
                # session still holds the token derived from it, send that one again (nothing changes);
                # otherwise the chain has moved on and the browser already holds newer cookies.
                for _kid, secret in _secrets():
                    again = _next_refresh(raw, replayed.id, secret)
                    if hmac.compare_digest(digest(again), replayed.refresh_hash) and session_active(replayed):
                        return Issued(replayed, again)
                raise RefreshRaced("Sign in to continue.")
            revoke_session(db, replayed, "refresh_reuse")
            db.commit()
            _forget(replayed.user_id)
            log.warning("refresh token reused for session %s: session ended", replayed.id)
        raise AuthFailure("Sign in to continue.")
    if not session_active(row):
        raise AuthFailure("Sign in to continue.")
    fresh = _next_refresh(raw, row.id, _secrets()[0][1])
    stamp = now()
    row.previous_refresh_hash = row.refresh_hash
    row.refresh_hash = digest(fresh)
    row.last_used_at = stamp
    row.expires_at = min(stamp + REFRESH_TTL, row.absolute_expires_at)
    db.add(row)
    db.flush()
    return Issued(row, fresh)


def revoke_session(db: Session, row: AuthSession, reason: str) -> None:
    if row.revoked_at is None:
        row.revoked_at = now()
        row.revoked_reason = reason[:32]
        db.add(row)
    _forget(row.user_id)


def revoke_all_sessions(db: Session, user_id: int, reason: str) -> int:
    count = (db.query(AuthSession).filter(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
             .update({AuthSession.revoked_at: now(), AuthSession.revoked_reason: reason[:32]}, synchronize_session=False))
    _forget(user_id)
    return int(count or 0)


def _forget(user_id: int) -> None:
    from app import auth_cache

    auth_cache.forget_user(user_id)


# One-time links


def create_link(db: Session, kind: str, email: str, *, user_id: int | None = None, workspace_id: int | None = None,
                role: str = "", created_by: int | None = None) -> str:
    raw = new_secret()
    db.add(AuthToken(kind=kind, token_hash=digest(raw), email=normalize_email(email), user_id=user_id,
                     workspace_id=workspace_id, role=role, created_by_user_id=created_by,
                     created_at=now(), expires_at=now() + LINK_TTL[kind]))
    db.flush()
    return raw


def peek_link(db: Session, kind: str, raw: str) -> AuthToken | None:
    """A valid, unused link of `kind` (not consumed)."""
    row = db.query(AuthToken).filter(AuthToken.token_hash == digest(raw or ""), AuthToken.kind == kind).one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= now():
        return None
    return row


def claim_link(db: Session, kind: str, raw: str) -> AuthToken | None:
    """Use a link once: only one caller can mark it used (compare-and-set on `used_at`)."""
    hashed = digest(raw or "")
    claimed = db.execute(update(AuthToken).where(AuthToken.token_hash == hashed, AuthToken.kind == kind,
                                                 AuthToken.used_at.is_(None), AuthToken.expires_at > now())
                         .values(used_at=now())).rowcount
    if not claimed:
        return None
    return db.query(AuthToken).filter(AuthToken.token_hash == hashed).one()


def expire_links(db: Session, kind: str, email: str) -> None:
    db.query(AuthToken).filter(AuthToken.kind == kind, AuthToken.email == normalize_email(email),
                               AuthToken.used_at.is_(None)).update({AuthToken.used_at: now()}, synchronize_session=False)


def user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(func.lower(User.email) == normalize_email(email)).order_by(User.id).first()


def public_link(path: str, raw: str) -> str:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    return f"{base}{path}?token={raw}"


# Cleanup (scheduler, every few hours)

PRUNE_AFTER = timedelta(days=7)


def prune(db: Session, at: datetime | None = None) -> tuple[int, int]:
    """Delete sessions and one-time links that ended more than PRUNE_AFTER ago (kept a while for audits of
    reuse). Returns (sessions, links) deleted."""
    from app.models import AuthSession, AuthToken

    cutoff = (at or now()) - PRUNE_AFTER
    sessions = (db.query(AuthSession)
                .filter((AuthSession.absolute_expires_at < cutoff) | (AuthSession.expires_at < cutoff) | (AuthSession.revoked_at < cutoff))
                .delete(synchronize_session=False))
    links = (db.query(AuthToken).filter((AuthToken.expires_at < cutoff) | (AuthToken.used_at < cutoff))
             .delete(synchronize_session=False))
    db.commit()
    if sessions or links:
        log.info("sign-in cleanup: %s sessions and %s links deleted", sessions, links)
    return int(sessions or 0), int(links or 0)

