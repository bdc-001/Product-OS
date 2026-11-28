"""Invitations, workspace addresses and email-domain rules for our own sign-in (AUTH_MODE=native, AC-4587).

An invitation is a one-time link (`auth_tokens`, kind "invite", 7 days) for one email, one workspace and
one role, sent by Bark (`productos-invite`). Joining a workspace is by invitation only; a workspace may
also accept only some email domains (`workspaces.allowed_email_domains`).

One owner per workspace: an "owner" invitation exists only while the workspace has no owner (the internal
console and bootstrap invite the first owner). Members invite admins and members; ownership then moves only
by a transfer (Settings -> Members).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime

from sqlalchemy.orm import Session

from app import native_auth as na
from app.models import AuthToken, Membership, User, Workspace
from app.services import bark

log = logging.getLogger(__name__)

SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$")
DOMAIN = re.compile(r"^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
INVITE_ROLES = ("owner", "admin", "member")


class InviteRejected(ValueError):
    """The invitation cannot be made or accepted; the message says why."""


# Workspace addresses


def addressify(name: str) -> str:
    """"Acme Labs" -> "acme-labs": a suggested workspace address (same rule as the sign-up page)."""
    import unicodedata

    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")


def check_new_address(db: Session, slug: str) -> str:
    """A free, valid workspace address (lowercase letters, numbers and dashes; not an app route)."""
    from app.api.routers.session import RESERVED_SLUGS
    from app.internal import is_internal_slug

    slug = (slug or "").strip().lower()
    if not SLUG.match(slug) or slug in RESERVED_SLUGS or is_internal_slug(slug):
        raise InviteRejected("Use lowercase letters, numbers and dashes for the address (2-60 characters, not an app page name).")
    if db.query(Workspace.id).filter(Workspace.slug == slug).first():
        raise InviteRejected("Another workspace already uses this address. Choose another one.")
    return slug


# Email domains


def clean_domains(values) -> list[str]:
    """Normalised, valid domains (e.g. "example.com"); raises InviteRejected on a bad one."""
    out: list[str] = []
    for raw in values or []:
        domain = str(raw or "").strip().lower().lstrip("@")
        if not domain:
            continue
        if not DOMAIN.match(domain):
            raise InviteRejected(f"{domain!r} is not an email domain (for example example.com).")
        if domain not in out:
            out.append(domain)
    return out


def check_domain(ws: Workspace, email: str) -> None:
    allowed = [d.lower() for d in (ws.allowed_email_domains or [])]
    if allowed and na.email_domain(email) not in allowed:
        raise InviteRejected(f"This workspace accepts only {', '.join('@' + d for d in allowed)} email addresses.")


# Invitations


def pending_invites(db: Session, workspace_id: int) -> list[AuthToken]:
    return (db.query(AuthToken).filter(AuthToken.kind == "invite", AuthToken.workspace_id == workspace_id,
                                       AuthToken.used_at.is_(None), AuthToken.expires_at > datetime.utcnow())
            .order_by(AuthToken.id.desc()).all())


def invite_out(row: AuthToken) -> dict:
    return {"id": row.id, "email": row.email, "role": row.role,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None}


def create_invite(db: Session, ws: Workspace, email: str, role: str, inviter: User | None) -> AuthToken:
    """Invite `email` to `ws` as `role` and send the email. An earlier pending invitation for the same
    person is replaced. The caller commits; the email is sent after the commit (`send_invite`)."""
    email = na.normalize_email(email)
    if "@" not in email or len(email) > 320:
        raise InviteRejected("Enter a valid email address.")
    from app.access import valid_role

    if not valid_role(db, ws.id, role):
        raise InviteRejected("Choose the role this person will have.")
    if role == "owner" and has_owner(db, ws.id):
        raise InviteRejected(ONE_OWNER)
    check_domain(ws, email)
    existing = na.user_by_email(db, email)
    if existing is not None and db.query(Membership.id).filter(Membership.user_id == existing.id,
                                                              Membership.workspace_id == ws.id).first():
        raise InviteRejected("This person is already a member of the workspace.")
    db.query(AuthToken).filter(AuthToken.kind == "invite", AuthToken.workspace_id == ws.id, AuthToken.email == email,
                               AuthToken.used_at.is_(None)).update({AuthToken.used_at: na.now()}, synchronize_session=False)
    raw = na.create_link(db, "invite", email, workspace_id=ws.id, role=role, created_by=inviter.id if inviter else None)
    row = db.query(AuthToken).filter(AuthToken.token_hash == na.digest(raw)).one()
    row._raw = raw  # kept on the object for send_invite (never stored)
    return row


def send_invite(row: AuthToken, ws: Workspace, inviter: User | None) -> bool:
    raw = getattr(row, "_raw", "")
    if not raw:
        return False
    try:
        bark.send_template(row.email, "invite", {
            "inviter_name": (inviter.name or inviter.email) if inviter else "Loop",
            "workspace_name": ws.name or ws.slug,
            "role": row.role,
            "invite_link": na.public_link("/accept-invite", raw),
            "expiry_days": int(na.LINK_TTL["invite"].total_seconds() // 86400),
        }, idempotency_key=f"invite-{row.id}", tenant=ws.slug)  # the invitation belongs to this workspace
        return True
    except bark.BarkUnavailable:
        log.error("invitation email for workspace %s could not be sent (Bark)", ws.id)
        return False


def cancel_invite(db: Session, workspace_id: int, invite_id: int) -> bool:
    count = (db.query(AuthToken).filter(AuthToken.id == invite_id, AuthToken.kind == "invite", AuthToken.workspace_id == workspace_id,
                                        AuthToken.used_at.is_(None)).update({AuthToken.used_at: na.now()}, synchronize_session=False))
    return bool(count)


def join(db: Session, user: User, invite: AuthToken) -> Membership:
    """Add the user to the invitation's workspace with its role (an existing membership keeps the higher role).
    An owner invitation makes an owner only while the workspace has none; otherwise an admin."""
    from app.workspaces import ensure_membership

    ws = db.get(Workspace, invite.workspace_id)
    if ws is None:
        raise InviteRejected("This workspace no longer exists.")
    check_domain(ws, user.email)
    role = invite.role or "member"
    if role == "owner" and has_owner(db, ws.id, lock=True):
        role = "admin"
    return ensure_membership(db, user, ws, role)


ONE_OWNER = "A workspace has one owner. Invite them as an admin, then transfer ownership in Settings → Members."


def has_owner(db: Session, workspace_id: int, *, lock: bool = False) -> bool:
    query = db.query(Membership.id).filter(Membership.workspace_id == workspace_id, Membership.role == "owner")
    return (query.with_for_update() if lock else query).first() is not None
