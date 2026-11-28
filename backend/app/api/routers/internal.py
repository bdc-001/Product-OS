"""Internal console API (`/api/internal/*`): only inside the internal workspace, for internal staff.

Every workspace and user across the install, workspace creation (the workspace + an owner invitation)
and the read-only DB console. See app/internal.py for who is internal.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import context, email_domains
from app.api.routers.session import RESERVED_SLUGS
from app.auth import Principal
from app.config import settings
from app.connections import store
from app.database import get_db
from app.internal import IP, internal_permissions, is_internal_slug, require_internal
from app.models import AuditEvent, Membership, StoredFile, UsageDaily, User, Workspace
from app.services import db_console
from app.signup_questions import labels as signup_labels
from app.workspaces import create_workspace

log = logging.getLogger(__name__)
router = APIRouter(prefix="/internal")

SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$")


def _everywhere():
    """Cross-workspace reads: no active workspace, system scope."""
    return context.use(None)


@router.get("/overview")
def overview(principal: Principal = Depends(require_internal(IP.VIEW)), db: Session = Depends(get_db)):
    since = (date.today() - timedelta(days=30)).isoformat()
    with _everywhere(), context.system():
        workspaces = db.query(Workspace).order_by(Workspace.created_at.desc()).all()
        members = dict(db.query(Membership.workspace_id, func.count(Membership.id)).group_by(Membership.workspace_id).all())
        owners: dict[int, list[str]] = {}
        for wid, email in (db.query(Membership.workspace_id, User.email).join(User, User.id == Membership.user_id)
                           .filter(Membership.role == "owner").all()):
            owners.setdefault(wid, []).append(email)
        last_seen = dict(db.query(Membership.workspace_id, func.max(User.last_seen_at)).join(User, User.id == Membership.user_id)
                         .group_by(Membership.workspace_id).all())
        tokens = dict(db.query(UsageDaily.workspace_id, func.sum(UsageDaily.total_tokens)).filter(UsageDaily.day >= since)
                      .group_by(UsageDaily.workspace_id).all())
        storage = dict(db.query(StoredFile.workspace_id, func.sum(StoredFile.size)).group_by(StoredFile.workspace_id).all())
    rows = [{
        "id": ws.id,
        "slug": ws.slug,
        "name": ws.name,
        "internal": is_internal_slug(ws.slug),
        "members": int(members.get(ws.id) or 0),
        "owners": owners.get(ws.id, []),
        "invited_owner": ws.invited_owner_email or "",
        "marketing_only": bool(ws.marketing_only),
        "sales_enabled": bool(ws.sales_enabled),
        "last_seen_at": last_seen[ws.id].isoformat() if last_seen.get(ws.id) else None,
        "tokens_30d": int(tokens.get(ws.id) or 0),
        "storage_bytes": int(storage.get(ws.id) or 0),
        "created_at": ws.created_at.isoformat() if ws.created_at else None,
        "signup": signup_labels(ws.signup_profile),  # AC-4622: the "About you" answers, for qualifying
    } for ws in workspaces]
    return {"workspaces": rows, "permissions": sorted(internal_permissions(principal.role)), "db_console": db_console.configured()}


@router.get("/users")
def users(_: Principal = Depends(require_internal(IP.VIEW)), db: Session = Depends(get_db)):
    with _everywhere(), context.system():
        people = db.query(User).order_by(User.created_at.desc()).limit(2000).all()
        rows = (db.query(Membership.user_id, Membership.role, Workspace.slug)
                .join(Workspace, Workspace.id == Membership.workspace_id).all())
    by_user: dict[int, list[dict]] = {}
    for user_id, role, slug in rows:
        by_user.setdefault(user_id, []).append({"workspace": slug, "role": role})
    return {"users": [{
        "id": u.id, "email": u.email, "name": u.name, "workspaces": by_user.get(u.id, []),
        "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    } for u in people]}


class CreateWorkspace(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=60)
    owner_email: str = Field(min_length=3, max_length=320)
    marketing_only: bool = False
    sales_enabled: bool = True


@router.post("/workspaces")
def create(body: CreateWorkspace, principal: Principal = Depends(require_internal(IP.MANAGE)), db: Session = Depends(get_db)):
    """A workspace; the owner gets an invitation email and owns it once they accept it."""
    slug, email, name = body.slug.strip().lower(), body.owner_email.strip().lower(), body.name.strip()
    if not SLUG.match(slug) or slug in RESERVED_SLUGS or is_internal_slug(slug):
        raise HTTPException(status_code=422, detail="Use lowercase letters, numbers and dashes for the address (not an app route or `internal`).")
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Enter the owner's email address.")
    with _everywhere(), context.system():
        if db.query(Workspace.id).filter(Workspace.slug == slug).first():
            raise HTTPException(status_code=409, detail="A workspace already uses this address.")
    return _create_native(db, body, slug, email, name, principal)


def _create_native(db: Session, body: CreateWorkspace, slug: str, email: str, name: str, principal: Principal) -> dict:
    """The workspace in our database, and an owner invitation emailed by Bark. The person
    who creates it (internal staff) does not become a member."""
    from app.invitations import InviteRejected, create_invite, send_invite

    with _everywhere(), context.system():
        try:
            ws = create_workspace(db, name, slug=slug)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="A workspace already uses this address.")
        ws.marketing_only = body.marketing_only
        ws.sales_enabled = body.sales_enabled
        db.add(ws)
        staff = db.get(User, principal.user_id)
        try:
            invite = create_invite(db, ws, email, "owner", staff)
        except InviteRejected as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.commit()
        workspace_id, workspace_slug = ws.id, ws.slug
        sent = send_invite(invite, ws, staff)
    store.audit(db, "workspace.created", workspace_slug,
                {"workspace_id": workspace_id, "owner": email, "marketing_only": body.marketing_only, "sales_enabled": body.sales_enabled}, principal.email)
    db.commit()
    log.info("internal: workspace %s created by user %s", workspace_id, principal.user_id)
    return {"ok": True, "id": workspace_id, "slug": workspace_slug, "organization_id": None, "email_sent": sent}


class WorkspaceModeBody(BaseModel):
    marketing_only: bool | None = None
    sales_enabled: bool | None = None


@router.patch("/workspaces/{workspace_id}")
def set_mode(workspace_id: int, body: WorkspaceModeBody, principal: Principal = Depends(require_internal(IP.MANAGE)),
             db: Session = Depends(get_db)):
    """Turn marketing-only mode (app/marketing_mode.py) or the Sales section (app/sales_mode.py) on or off
    for a workspace. Nothing is deleted.

    Audited in the internal workspace (who changed it) and in the workspace itself, so its admins see
    in Security & audit why modules appeared or disappeared.
    """
    if body.marketing_only is None and body.sales_enabled is None:
        raise HTTPException(status_code=422, detail="Choose a setting to change.")
    changes: dict[str, bool] = {}
    with _everywhere(), context.system():
        ws = db.get(Workspace, workspace_id)
        if ws is None or ws.kind == "personal":
            raise HTTPException(status_code=404, detail="Workspace not found.")
        if is_internal_slug(ws.slug):
            raise HTTPException(status_code=400, detail="The internal workspace always has every module.")
        for key in ("marketing_only", "sales_enabled"):
            value = getattr(body, key)
            if value is not None and bool(getattr(ws, key)) != value:
                setattr(ws, key, value)
                changes[key] = value
                db.add(AuditEvent(workspace_id=ws.id, actor=principal.email or "internal", actor_user_id=principal.user_id,
                                  action="workspace." + key, target=ws.slug, detail={key: value}))
        if changes:
            ws.updated_at = datetime.utcnow()
            db.add(ws)
        db.commit()
        slug, marketing_only, sales_enabled = ws.slug, bool(ws.marketing_only), bool(ws.sales_enabled)
    for key, value in changes.items():
        store.audit(db, "workspace." + key, slug, {"workspace_id": workspace_id, key: value}, principal.email)
        log.info("internal: %s %s for workspace %s by user %s", key, "on" if value else "off", workspace_id, principal.user_id)
    if changes:
        db.commit()
    return {"ok": True, "id": workspace_id, "slug": slug, "marketing_only": marketing_only, "sales_enabled": sales_enabled}


class SignupRulesBody(BaseModel):
    domains: list[str] = Field(default_factory=list, max_length=email_domains.MAX_EXTRA)


def _signup_rules(db: Session) -> dict:
    extra, updated_at = email_domains.saved_extra(db)
    return {"personal": sorted(email_domains.PERSONAL), "disposable": sorted(email_domains.DISPOSABLE), "extra": extra,
            "updated_at": updated_at.isoformat() if updated_at else None}


@router.get("/signup-rules")
def signup_rules(_: Principal = Depends(require_internal(IP.VIEW)), db: Session = Depends(get_db)):
    """AC-4621: the email domains that cannot sign up or create a workspace (they may still be invited)."""
    with _everywhere(), context.system():
        return _signup_rules(db)


@router.put("/signup-rules")
def save_signup_rules(body: SignupRulesBody, principal: Principal = Depends(require_internal(IP.MANAGE)), db: Session = Depends(get_db)):
    """Replace the extra blocked domains. Takes effect at once here and within a minute in other processes.
    Built-in domains are always blocked, so they are not stored again."""
    from app.invitations import InviteRejected, clean_domains

    try:
        domains = clean_domains(body.domains)
    except InviteRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    domains = sorted(d for d in domains if d not in email_domains.BUILT_IN)
    with _everywhere(), context.system():
        before, _ = email_domains.saved_extra(db)
        email_domains.save_extra(db, domains, principal.user_id)
        db.commit()
        out = _signup_rules(db)
    email_domains.forget()
    added, removed = sorted(set(domains) - set(before)), sorted(set(before) - set(domains))
    if added or removed:
        store.audit(db, "platform.blocked_email_domains", "sign-up", {"added": added, "removed": removed}, principal.email)
        db.commit()
        log.info("internal: blocked email domains changed by user %s (+%s -%s)", principal.user_id, len(added), len(removed))
    return out


# Server settings (app/platform_config.py): what the servers use, changed without a deploy.


def _config_out(db: Session) -> dict:
    from app import platform_config as pc

    return {"settings": [{"key": i.key, "group": i.spec.group, "label": i.spec.label, "help": i.spec.help, "kind": i.spec.kind,
                          "secret": i.spec.secret, "test": i.spec.test, "source": i.source, "value": i.value, "set": i.is_set,
                          "updated_at": i.updated_at.isoformat() if i.updated_at else None, "updated_by": i.updated_by,
                          "env_set": i.env_set}
                         for i in pc.describe(db)]}


@router.get("/platform-config")
def platform_config(_: Principal = Depends(require_internal(IP.VIEW)), db: Session = Depends(get_db)):
    """Every server setting the console manages, with its source (console, server env or default). Secrets: only
    whether one is set, never the value."""
    with _everywhere(), context.system():
        return _config_out(db)


class ConfigBody(BaseModel):
    value: str | int | None = None


def _config_change(principal: Principal, key: str) -> None:
    from app import platform_config as pc

    spec = pc.REGISTRY.get(key)
    if spec is None:
        raise HTTPException(status_code=404, detail="This setting cannot be changed here.")
    if spec.secret and IP.SECRETS not in internal_permissions(principal.role):
        raise HTTPException(status_code=403, detail="Only internal owners and admins change secret server settings.")


@router.put("/platform-config/{key}")
def save_platform_config(key: str, body: ConfigBody, principal: Principal = Depends(require_internal(IP.MANAGE)),
                         db: Session = Depends(get_db)):
    from app import platform_config as pc

    _config_change(principal, key)
    with _everywhere(), context.system():
        try:
            value = pc.save(db, key, body.value, principal.user_id)
        except pc.ConfigRejected as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.commit()
    pc.forget()
    secret = pc.REGISTRY[key].secret
    # Who changed what and when (in the internal workspace's log); never a secret's value.
    store.audit(db, "platform.config_set", key, {"secret": secret, **({} if secret else {"value": value})}, principal.email)
    db.commit()
    log.info("internal: server setting %s set by user %s", key, principal.user_id)
    with _everywhere(), context.system():
        return _config_out(db)


@router.delete("/platform-config/{key}")
def clear_platform_config(key: str, principal: Principal = Depends(require_internal(IP.MANAGE)), db: Session = Depends(get_db)):
    """Remove the console value: the server's environment value applies again."""
    from app import platform_config as pc

    _config_change(principal, key)
    with _everywhere(), context.system():
        removed = pc.clear(db, key)
        db.commit()
    pc.forget()
    if removed:
        store.audit(db, "platform.config_cleared", key, {"secret": pc.REGISTRY[key].secret}, principal.email)
        db.commit()
    with _everywhere(), context.system():
        return _config_out(db)


@router.post("/platform-config/{key}/test")
def test_platform_config(key: str, _: Principal = Depends(require_internal(IP.MANAGE))):
    """Check a setting with its service: the Google client at Google's token endpoint, the alert webhook with a test
    message. Uses the values this server reads now."""
    from app import platform_config as pc

    spec = pc.REGISTRY.get(key)
    if spec is None or not spec.test:
        raise HTTPException(status_code=404, detail="This setting has no test.")
    pc.forget()
    ok, message = pc.test_google() if spec.test == "google" else pc.test_alert()
    return {"ok": ok, "message": message}


class QueryBody(BaseModel):
    sql: str = Field(min_length=1, max_length=db_console.MAX_SQL)


@router.get("/db")
def db_status(_: Principal = Depends(require_internal(IP.DATABASE)), db: Session = Depends(get_db)):
    with _everywhere(), context.system():
        recent = db_console.history(db)
    return {"configured": db_console.configured(), "max_rows": db_console.MAX_ROWS, "timeout_ms": db_console.TIMEOUT_MS, "history": recent}


@router.post("/db/query")
def db_query(body: QueryBody, principal: Principal = Depends(require_internal(IP.DATABASE)), db: Session = Depends(get_db)):
    if not db_console.configured():
        raise HTTPException(status_code=503, detail="The DB console is off: set READONLY_DATABASE_URL (a SELECT-only Postgres login).")
    with _everywhere(), context.system():
        try:
            return db_console.run_query(db, body.sql, user_id=principal.user_id, email=principal.email)
        except db_console.Refused as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
