"""The internal (operator) workspace, the operator's own tenant.

- The internal workspace is the workspace whose address is INTERNAL_WORKSPACE_SLUG (default
  `internal`); people join it by invitation, like any workspace. Its members are internal staff; their role there (owner/admin/member) is their
  internal role.
- Support access (AC-4628): with the internal workspace entered, internal owners and admins (never
  internal members) may open any workspace, only from the console's "Open as support". They act there
  with their internal role. /enter never opens a workspace the user is not a member of. Each opening is
  recorded in the internal workspace's audit log and in the visited workspace's own log
  (`support.access`, at most once per half hour per workspace).
- The internal console (`/internal/console`) and its API (`/api/internal/*`) work only inside the
  internal workspace, never during support access. Creating workspaces and the read-only DB console
  need internal admin or owner.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AuditEvent, Membership, Workspace

log = logging.getLogger(__name__)

SUPPORT_AUDIT_EVERY = timedelta(minutes=30)


def internal_slug() -> str:
    return (settings.env_value("internal_workspace_slug") or "internal").strip().lower()


def is_internal_slug(slug: str) -> bool:
    return bool(slug) and slug.strip().lower() == internal_slug()


def internal_workspace(db: Session) -> Workspace | None:
    return db.query(Workspace).filter(Workspace.slug == internal_slug()).one_or_none()


def internal_role(db: Session, user_id: int) -> str:
    """The user's role in the internal workspace, or "" when they are not internal staff."""
    ws = internal_workspace(db)
    if ws is None:
        return ""
    row = db.query(Membership.role).filter(Membership.workspace_id == ws.id, Membership.user_id == user_id).first()
    return row.role if row else ""


def support_target(db: Session, slug: str) -> Workspace | None:
    """A workspace internal staff may open: any real workspace except the internal one itself."""
    if not slug or is_internal_slug(slug):
        return None
    ws = db.query(Workspace).filter(Workspace.slug == slug.strip().lower()).one_or_none()
    if ws is None or ws.kind == "personal":
        return None
    return ws


def record_support_access(db: Session, *, user_id: int, email: str, internal_id: int, target: Workspace) -> None:
    """`support.access` in the internal audit log and in the visited workspace's own log, at most once per half
    hour per user and workspace."""
    from app import context

    with context.use(None), context.system():  # the internal workspace's log, whatever is active
        _record(db, user_id=user_id, email=email, internal_id=internal_id, target=target)


def _record(db: Session, *, user_id: int, email: str, internal_id: int, target: Workspace) -> None:
    since = datetime.utcnow() - SUPPORT_AUDIT_EVERY
    recent = (db.query(AuditEvent.id)
              .filter(AuditEvent.workspace_id == internal_id, AuditEvent.action == "support.access",
                      AuditEvent.actor_user_id == user_id, AuditEvent.target == target.slug, AuditEvent.created_at >= since)
              .first())
    if recent:
        return
    db.add(AuditEvent(workspace_id=internal_id, actor=email or "internal", actor_user_id=user_id, action="support.access",
                      target=target.slug, detail={"workspace_id": target.id, "workspace": target.name}))
    # AC-4628: the customer sees the visit too, in its own Security & audit log.
    db.add(AuditEvent(workspace_id=target.id, actor=email or "internal", actor_user_id=user_id, action="support.access",
                      target=target.slug, detail={"by": "Loop support", "workspace": target.name}))
    db.commit()
    log.info("support access: user %s opened workspace %s", user_id, target.id)


class IP:
    """Internal console permissions (separate from workspace roles: only internal staff have them)."""

    VIEW = "internal.view"        # console: workspaces, users, usage and storage
    MANAGE = "internal.manage"    # create workspaces (workspace + owner invitation)
    DATABASE = "internal.db"      # read-only DB console
    SECRETS = "internal.secrets"  # server settings that are secrets (Console → Server settings): owners and admins


INTERNAL_ROLES = {
    "member": frozenset({IP.VIEW}),
    "admin": frozenset({IP.VIEW, IP.MANAGE, IP.DATABASE, IP.SECRETS}),
    "owner": frozenset({IP.VIEW, IP.MANAGE, IP.DATABASE, IP.SECRETS}),
}


def internal_permissions(role: str) -> frozenset[str]:
    return INTERNAL_ROLES.get(role or "", frozenset())


def require_internal(permission: str):
    """FastAPI dependency: inside the internal workspace (not support access), with an internal role
    that grants `permission`."""
    from app.auth import Principal, current_principal

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.support or not is_internal_slug(principal.workspace_slug):
            raise HTTPException(status_code=404, detail="Not found")
        if permission not in internal_permissions(principal.role):
            raise HTTPException(status_code=403, detail="Only internal admins and owners can do this.")
        return principal

    dependency.permission = permission  # read by tests/test_permissions.py
    return dependency
