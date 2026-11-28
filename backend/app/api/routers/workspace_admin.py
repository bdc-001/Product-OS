"""Who am I, which workspaces can I open, and workspace administration (profile, people, members)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from app.permissions import P, allowed, permissions_for, require
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import access, auth_cache, context
from app.api.pagination import Page, fetch
from app.auth import Principal, auth_mode, current_principal
from app.clients.llm import require_ai_models
from app.config import settings
from app.connections import store
from app.database import get_db
from app.internal import internal_permissions, is_internal_slug
from app.models import AuditEvent, Membership, Person, User, Workspace
from app.storage import workspace_path
from app.workspaces import (
    PROFILE_DEFAULTS,
    ROLES,
    create_workspace,
    drop_personal_connections,
    save_profile,
    user_workspaces,
    workspace_out,
)

router = APIRouter()

PERSON_ROLES = ("pm", "dev", "qa", "design", "notes_pm", "other")


class WorkspaceCreate(BaseModel):
    name: str
    slug: str = ""
    timezone: str = ""


class ProfilePatch(BaseModel):
    name: str | None = None
    timezone: str | None = None
    profile: dict | None = None
    # Only these email domains may be invited (e.g. ["example.com"]); [] = any domain.
    allowed_email_domains: list[str] | None = None


class PersonBody(BaseModel):
    name: str | None = None
    short: str | None = None
    email: str | None = None
    jira_account_id: str | None = None
    cliq_user_id: str | None = None
    cliq_chat_id: str | None = None
    role: str | None = None
    team: str | None = None
    aliases: list[str] | None = None
    active: bool | None = None
    notes: str | None = None


class MemberPatch(BaseModel):
    role: str


class InviteBody(BaseModel):
    email: str
    role: str = Field(min_length=1, max_length=16)  # required: the invite form asks for the new member's role


class RoleBody(BaseModel):
    """A custom role: a name and a level per module (app/access.py)."""
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=300)
    access: dict[str, str] = Field(default_factory=dict)


def _workspace(db: Session) -> Workspace:
    return store.workspace_row(db)


def person_out(row: Person) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "short": row.short,
        "email": row.email,
        "jira_account_id": row.jira_account_id,
        "cliq_user_id": row.cliq_user_id,
        "cliq_chat_id": row.cliq_chat_id,
        "role": row.role,
        "team": row.team,
        "aliases": list(row.aliases or []),
        "active": bool(row.active),
        "notes": row.notes or "",
    }


def onboarding(db: Session, ws: Workspace) -> dict:
    from app.connections import store
    from app.models import Repository

    profile = ws.profile or {}
    connected = {row.provider for row in store.list_connections(db)}
    steps = [
        {"id": "profile", "label": "Describe your product", "done": bool(profile.get("product_name") and profile.get("product_description"))},
        {"id": "connections", "label": "Connect your tools", "done": bool(connected & {"jira", "llm"})},
        {"id": "repository", "label": "Add a repository", "done": bool(db.query(Repository.id).first())},
        {"id": "people", "label": "Add your team", "done": bool(db.query(Person.id).first())},
    ]
    if ws.marketing_only:
        # No Jira and no team roster: the AI model is the tool every marketing pipeline needs.
        steps = [step for step in steps if step["id"] != "people"]
        steps[1]["done"] = "llm" in connected
    return {"steps": steps, "complete": all(step["done"] for step in steps), "dismissed": bool(ws.onboarded_at)}


def _ai_out() -> dict:
    from app.services.workspace import ai_status

    ready, problem = ai_status()
    return {"ready": ready, "problem": problem}


@router.get("/me")
def me(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    with context.system():
        user = db.get(User, principal.user_id)
        workspaces = user_workspaces(db, user)
        ws = db.get(Workspace, principal.workspace_id)
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name, "avatar_url": user.avatar_url},
        "workspace": workspace_out(ws, principal.role),
        "role": principal.role,
        "role_label": _role_label(db, principal),
        "permissions": sorted(permissions_for(principal.role)),
        # Level per module (app/access.py): the UI hides sections and pages the role cannot open.
        "access": access.current_access(principal.role),
        "workspaces": workspaces,
        "auth_mode": auth_mode(),
        # Internal staff: `support` while they are in another workspace (with their internal role);
        # `internal` (their console permissions) inside the internal workspace.
        "support": principal.support,
        "internal": sorted(internal_permissions(principal.role)) if is_internal_slug(principal.workspace_slug) and not principal.support else [],
        # Can AI work run here (the workspace's own AI models)? The shell shows a setup notice on AI pages when not.
        "ai": _ai_out(),
    }


class PreferencesBody(BaseModel):
    values: dict = {}


@router.get("/me/preferences")
def my_preferences(db: Session = Depends(get_db)):
    from app.services.preferences import detected_identity, get_preferences

    return {"preferences": get_preferences(db), "detected": detected_identity()}


@router.put("/me/preferences", dependencies=[Depends(require(P.SELF))])
def save_my_preferences(body: PreferencesBody, db: Session = Depends(get_db)):
    from app.services.preferences import save_preferences

    return {"preferences": save_preferences(db, body.values)}


@router.post("/workspaces")
def create(body: WorkspaceCreate, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    if auth_mode() != "local":
        # One workspace per person at sign-up (/api/auth/workspaces); more come from the internal console.
        raise HTTPException(status_code=403, detail="Ask Loop support to create another workspace.")
    if not body.name.strip():
        raise HTTPException(status_code=422, detail="Name the workspace.")
    with context.system():
        owner = db.get(User, principal.user_id)
        ws = create_workspace(db, body.name, slug=body.slug or None, owner=owner, timezone=body.timezone or "UTC")
    return workspace_out(ws, "owner")


class MarketBody(BaseModel):
    country: str = Field("", max_length=2)
    languages: list[str] = Field(default_factory=list, max_length=10)
    currency: str = Field("", max_length=3)
    phone_code: str = Field("", max_length=6)
    id_document: str = Field("", max_length=60)


def _market_out(db: Session, principal: Principal) -> dict:
    from app.services import market

    ws = _workspace(db)
    stored = market.stored_values(ws)
    used = market.resolve(stored)
    return {**stored, "in_use": {"country": used.country, "country_name": used.country_name, "languages": used.languages,
                                 "currency": used.currency, "phone_code": used.phone_code, "id_document": used.id_document,
                                 "locale": used.locale},
            "countries": market.countries_out(), "max_languages": market.MAX_LANGUAGES, "can_edit": allowed(principal.role, P.SETTINGS)}


@router.get("/workspace/market")
def get_market(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """The market this workspace sells in (Settings → Product profile → Market)."""
    return _market_out(db, principal)


@router.put("/workspace/market")
def put_market(body: MarketBody, principal: Principal = Depends(require(P.SETTINGS)), db: Session = Depends(get_db)):
    from app.services import market

    try:
        values = market.clean(body.model_dump())
    except market.MarketRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    ws = _workspace(db)
    ws.market_country, ws.market_languages, ws.market_currency = values["country"], values["languages"], values["currency"]
    ws.market_phone_code, ws.market_id_document = values["phone_code"], values["id_document"]
    store.bump_version(db, ws.id)
    store.audit(db, "market.saved", principal.workspace_slug, {"country": values["country"]}, principal.email)
    db.commit()
    return _market_out(db, principal)


class LaunchAreaBody(BaseModel):
    id: int | None = None
    name: str = Field("", max_length=40)
    covers: str = Field("", max_length=400)


class LaunchAreasBody(BaseModel):
    areas: list[LaunchAreaBody] = Field(default_factory=list)


def _launch_areas_out(db: Session, principal: Principal) -> dict:
    from app.services import launch_text
    from app.services.jobs import active_run, job_out

    rows = [row for row in launch_text.areas(db) if row["name"] != launch_text.FALLBACK_AREA]
    return {"areas": rows, "source": launch_text.areas_source(db), "fallback": launch_text.FALLBACK_AREA,
            "limits": {"min": launch_text.MIN_EDIT_AREAS, "max": launch_text.MAX_EDIT_AREAS},
            "active_run": job_out(active_run(db, "launch-text")), "can_edit": allowed(principal.role, P.MARKETING)}


@router.get("/workspace/launch-areas")
def get_launch_areas(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """The Launches table's product areas (Settings → Product profile), in tie-break order."""
    return _launch_areas_out(db, principal)


@router.put("/workspace/launch-areas")
def put_launch_areas(body: LaunchAreasBody, principal: Principal = Depends(require(P.MARKETING)), db: Session = Depends(get_db)):
    """Replace the areas (an item with an existing id keeps that area: a rename renames its launches too). Launches
    choose again only when an area is added, removed, reordered or redefined."""
    from app.services import launch_text

    items = [item.model_dump() for item in body.areas]
    rows = launch_text._clean_areas(items)
    if len(rows) != len([i for i in items if i["name"].strip()]):
        raise HTTPException(422, f"Give each area its own name (not {launch_text.FALLBACK_AREA}: it is added last for you).")
    if not launch_text.MIN_EDIT_AREAS <= len(rows) <= launch_text.MAX_EDIT_AREAS:
        raise HTTPException(422, f"Keep {launch_text.MIN_EDIT_AREAS} to {launch_text.MAX_EDIT_AREAS} areas.")
    if any(len(r["covers"]) < 10 for r in rows):
        raise HTTPException(422, "Say what each area covers, so launches can be sorted into it.")
    launch_text.save_areas(db, rows, "person")
    store.audit(db, "launch_areas.saved", principal.workspace_slug, {"areas": [r["name"] for r in rows]}, principal.email)
    db.commit()
    return _launch_areas_out(db, principal)


@router.post("/workspace/launch-areas/regenerate", dependencies=[Depends(require_ai_models)])
def regenerate_launch_areas(principal: Principal = Depends(require(P.MARKETING)), db: Session = Depends(get_db)):
    """Generate the areas again from the code and the launches (a background run; the table text follows)."""
    from app.services.jobs import active_run, enqueue

    if active_run(db, "launch-text") is not None:
        raise HTTPException(409, "Launch text is being written now. Try again when that run ends.")
    enqueue(db, "launch-text", params={"regenerate_areas": True}, started_by=principal.email)
    store.audit(db, "launch_areas.regenerate", principal.workspace_slug, {}, principal.email)
    db.commit()
    return _launch_areas_out(db, principal)


@router.get("/workspace/marketing-policy/built-in")
def get_marketing_policy_built_in(principal: Principal = Depends(current_principal)):
    """Loop's built-in PMM rules as this workspace's PMM reads them (read only; Settings → Product profile)."""
    from app.services import marketing_policy

    return {"sections": marketing_policy.built_in_prompts(),
            "bars": [{"id": key, **value} for key, value in marketing_policy.BARS.items()],
            "default_bar": marketing_policy.DEFAULT_BAR}


@router.get("/workspace")
def get_workspace(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    ws = _workspace(db)
    return {
        **workspace_out(ws, principal.role),
        "allowed_email_domains": list(ws.allowed_email_domains or []),
        "profile": {**PROFILE_DEFAULTS, **(ws.profile or {})},
        "onboarding": onboarding(db, ws),
    }


@router.patch("/workspace")
def patch_workspace(body: ProfilePatch, principal: Principal = Depends(require(P.SETTINGS)), db: Session = Depends(get_db)):
    updates = dict(body.profile or {})
    updates.pop("competitor_pack", None)  # removed (AC-4640); the market is Settings → Market watch
    updates.pop("market_watch", None)     # saved only through /api/competitors/settings (validated there)
    if body.name is not None:
        updates["name"] = body.name
    if body.timezone is not None:
        updates["timezone"] = body.timezone
    if body.allowed_email_domains is not None:
        from app.invitations import InviteRejected, clean_domains

        try:
            domains = clean_domains(body.allowed_email_domains)
        except InviteRejected as exc:
            raise HTTPException(422, str(exc)) from exc
        ws = _workspace(db)
        ws.allowed_email_domains = domains
        db.add(ws)
        store.audit(db, "workspace.allowed_email_domains", ws.slug, {"domains": domains}, principal.email)
        db.commit()
    save_profile(db, updates, actor=principal.email)
    return get_workspace(principal, db)


@router.post("/workspace/onboarding/dismiss")
def dismiss_onboarding(principal: Principal = Depends(require(P.SETTINGS)), db: Session = Depends(get_db)):
    ws = _workspace(db)
    ws.onboarded_at = ws.onboarded_at or datetime.utcnow()
    db.add(ws)
    db.commit()
    return {"ok": True}


# Brand kit: logos used in artifacts, one-pagers and PDF headers (see services/brand.py).

BRAND_ASSETS = {
    "logo-light": (".svg", ".png", ".jpg", ".jpeg"),
    "logo-dark": (".svg", ".png", ".jpg", ".jpeg"),
    # The parts of the logo: films build the logo from them (brand.logo_parts); the wordmark also heads PDFs.
    "wordmark": (".svg", ".png", ".jpg", ".jpeg"),
    # AC-4629: the square mark (avatars, generated marks) and the favicon of generated pages.
    "mark": (".svg", ".png"),
    "icon": (".svg", ".png", ".ico"),
}
BRAND_MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".ico": "image/x-icon"}
MAX_BRAND_BYTES = 2 * 1024 * 1024


def _brand_file(stem: str):
    folder = workspace_path("brand")
    for ext in BRAND_ASSETS[stem]:
        path = folder / f"{stem}{ext}"
        if path.is_file():
            return path
    return None


def _brand_bytes_match(ext: str, data: bytes) -> bool:
    """The file's bytes are the type its name says (a renamed file is refused)."""
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".svg":
        head = data[:4096].lstrip(b"\xef\xbb\xbf").lstrip().lower()
        return head.startswith((b"<?xml", b"<svg", b"<!--", b"<!doctype svg")) and b"<svg" in data[:65536].lower()
    return False


def _brand_stem(stem: str) -> str:
    if stem not in BRAND_ASSETS:
        raise HTTPException(status_code=404, detail="Unknown brand asset")
    return stem


@router.get("/workspace/brand")
def brand_assets(_: Principal = Depends(current_principal)):
    """Each logo and what artifacts use for it: the workspace's upload, or a generated text wordmark."""
    out = {}
    for stem in BRAND_ASSETS:
        path = _brand_file(stem)
        out[stem] = {"uploaded": bool(path), "in_use": "uploaded" if path else "text",
                     "updated_at": datetime.utcfromtimestamp(path.stat().st_mtime).isoformat() if path else None,
                     "accepts": list(BRAND_ASSETS[stem])}
    return {"assets": out}


@router.get("/workspace/brand/{stem}")
def brand_asset(stem: str, _: Principal = Depends(current_principal)):
    stem = _brand_stem(stem)
    path = _brand_file(stem)
    if path is None:
        raise HTTPException(status_code=404, detail="Not uploaded")
    # Uploaded SVGs are served as inert images even if opened directly.
    headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
    return FileResponse(path, media_type=BRAND_MIME[path.suffix.lower()], headers=headers)


@router.put("/workspace/brand/{stem}")
def upload_brand_asset(stem: str, file: UploadFile = File(...), principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    stem = _brand_stem(stem)
    ext = ("." + (file.filename or "").rsplit(".", 1)[-1].lower()) if "." in (file.filename or "") else ""
    if ext not in BRAND_ASSETS[stem]:
        raise HTTPException(status_code=422, detail=f"Use {', '.join(e.lstrip('.').upper() for e in BRAND_ASSETS[stem])} for this asset.")
    data = file.file.read(MAX_BRAND_BYTES + 1)
    if len(data) > MAX_BRAND_BYTES:
        raise HTTPException(status_code=413, detail="Keep logos under 2 MB.")
    if not data:
        raise HTTPException(status_code=422, detail="The file is empty.")
    if not _brand_bytes_match(ext, data):
        raise HTTPException(status_code=422, detail=f"This file is not a valid {ext.lstrip('.').upper()} image.")
    folder = workspace_path("brand")
    folder.mkdir(parents=True, exist_ok=True)
    for old in BRAND_ASSETS[stem]:
        (folder / f"{stem}{old}").unlink(missing_ok=True)
    (folder / f"{stem}{ext}").write_bytes(data)
    from app.services import brand_files

    brand_files.record_logo(db, stem, folder / f"{stem}{ext}", mime=BRAND_MIME.get(ext, ""), user_id=principal.user_id,
                            name=file.filename or "")
    store.audit(db, "brand.uploaded", stem, {"bytes": len(data), "type": ext.lstrip(".")}, principal.email)
    db.commit()
    return brand_assets(principal)


@router.delete("/workspace/brand/{stem}")
def remove_brand_asset(stem: str, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    stem = _brand_stem(stem)
    folder = workspace_path("brand")
    for ext in BRAND_ASSETS[stem]:
        (folder / f"{stem}{ext}").unlink(missing_ok=True)
    from app.services import brand_files

    brand_files.forget_logo(db, stem)
    store.audit(db, "brand.removed", stem, {}, principal.email)
    db.commit()
    return brand_assets(principal)


# People: the team roster that briefings, release asks and Copilot resolve names against.


@router.get("/people")
def list_people(db: Session = Depends(get_db), _: Principal = Depends(current_principal)):
    rows = db.query(Person).order_by(Person.active.desc(), Person.role, Person.name).all()
    return {"people": [person_out(row) for row in rows], "roles": list(PERSON_ROLES)}


def _apply_person(row: Person, body: PersonBody) -> None:
    data = body.model_dump(exclude_none=True)
    if "role" in data and data["role"] not in PERSON_ROLES:
        raise HTTPException(status_code=422, detail=f"Role must be one of {', '.join(PERSON_ROLES)}")
    if "aliases" in data:
        data["aliases"] = [a.strip() for a in data["aliases"] if a and a.strip()]
    for key, value in data.items():
        setattr(row, key, value.strip() if isinstance(value, str) else value)


@router.post("/people")
def add_person(body: PersonBody, principal: Principal = Depends(require(P.PEOPLE)), db: Session = Depends(get_db)):
    if not (body.name or "").strip():
        raise HTTPException(status_code=422, detail="Name is required.")
    row = Person(name=body.name.strip())
    _apply_person(row, body)
    db.add(row)
    store.bump_version(db)
    store.audit(db, "person.added", row.name, {}, principal.email)
    db.commit()
    db.refresh(row)
    return person_out(row)


@router.patch("/people/{person_id}")
def edit_person(person_id: int, body: PersonBody, principal: Principal = Depends(require(P.PEOPLE)), db: Session = Depends(get_db)):
    row = db.get(Person, person_id)
    if row is None or row.workspace_id != principal.workspace_id:
        raise HTTPException(status_code=404, detail="Person not found")
    _apply_person(row, body)
    db.add(row)
    store.bump_version(db)
    store.audit(db, "person.updated", row.name, {"fields": sorted(body.model_dump(exclude_none=True))}, principal.email)
    db.commit()
    return person_out(row)


@router.delete("/people/{person_id}")
def remove_person(person_id: int, principal: Principal = Depends(require(P.PEOPLE)), db: Session = Depends(get_db)):
    row = db.get(Person, person_id)
    if row is None or row.workspace_id != principal.workspace_id:
        raise HTTPException(status_code=404, detail="Person not found")
    row.active = False
    db.add(row)
    store.bump_version(db)
    store.audit(db, "person.archived", row.name, {}, principal.email)
    db.commit()
    return {"ok": True}


# Members: who can sign in to this workspace.


def _member_rows(db: Session, workspace_id: int):
    with context.system():
        return (
            db.query(Membership, User)
            .join(User, User.id == Membership.user_id)
            .filter(Membership.workspace_id == workspace_id)
            .order_by(Membership.id)
            .all()
        )


@router.get("/members")
def list_members(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    members = [
        {
            "id": m.id,
            "user_id": u.id,
            "email": u.email,
            "name": u.name,
            "avatar_url": u.avatar_url,
            "role": m.role,
            "role_label": access.role_label(db, principal.workspace_id, m.role),
            "you": u.id == principal.user_id,
            "joined_at": m.created_at.isoformat() if m.created_at else None,
            "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
        }
        for m, u in _member_rows(db, principal.workspace_id)
    ]
    invitations = []
    ws = _workspace(db)
    if auth_mode() == "native":
        from app.invitations import invite_out, pending_invites

        if allowed(principal.role, P.MEMBERS_INVITE):
            with context.system():
                invitations = [{**invite_out(row), "role_label": access.role_label(db, ws.id, row.role)} for row in pending_invites(db, ws.id)]
        return {"members": members, "invitations": invitations, "roles": access.roles_out(db, principal.workspace_id),
                "can_invite": allowed(principal.role, P.MEMBERS_INVITE),
                "allowed_email_domains": list(ws.allowed_email_domains or [])}
    return {"members": members, "invitations": [], "roles": access.roles_out(db, principal.workspace_id), "can_invite": False, "allowed_email_domains": []}


@router.patch("/members/{member_id}")
def change_role(member_id: int, body: MemberPatch, principal: Principal = Depends(require(P.MEMBERS_INVITE)), db: Session = Depends(get_db)):
    """Owners and admins give any member except the owner any role, admin included (Sales, Marketing, Product, Member,
    Admin, custom). The owner's role never changes here: ownership moves only by a transfer."""
    if not access.valid_role(db, principal.workspace_id, body.role):
        raise HTTPException(status_code=422, detail="Unknown role")
    if body.role == "owner":
        raise HTTPException(status_code=422, detail="A workspace has one owner. Use Transfer ownership instead.")
    with context.system():
        row = db.get(Membership, member_id)
        if row is None or row.workspace_id != principal.workspace_id:
            raise HTTPException(status_code=404, detail="Member not found")
        if row.role == "owner":
            raise HTTPException(status_code=400, detail="The owner stays owner until they transfer ownership to someone else.")
        user = db.get(User, row.user_id)
        row.role = body.role
        db.add(row)
    store.audit(db, "member.role", user.email, {"role": body.role, "label": access.role_label(db, principal.workspace_id, body.role)}, principal.email)
    db.commit()
    auth_cache.forget_user(user.id)  # the new role applies on the next request
    return {"ok": True}


@router.delete("/members/{member_id}")
def remove_member(member_id: int, principal: Principal = Depends(require(P.MEMBERS_REMOVE)), db: Session = Depends(get_db)):
    with context.system():
        row = db.get(Membership, member_id)
        if row is None or row.workspace_id != principal.workspace_id:
            raise HTTPException(status_code=404, detail="Member not found")
        if row.user_id == principal.user_id:
            raise HTTPException(status_code=400, detail="Use Leave workspace to remove yourself.")
        if row.role == "owner":
            raise HTTPException(status_code=400, detail="The owner cannot be removed. They can transfer ownership first.")
        if access.is_admin_role(row.role) and principal.role != "owner":
            raise HTTPException(status_code=403, detail="Only the owner can remove an admin.")
        ws = db.get(Workspace, row.workspace_id)
        user = db.get(User, row.user_id)
        db.delete(row)
        drop_personal_connections(db, user.id, workspace_id=ws.id)
    store.audit(db, "member.removed", user.email, {}, principal.email)
    db.commit()
    auth_cache.forget_user(user.id)  # access ends on the next request
    return {"ok": True}


@router.post("/members/{member_id}/transfer-ownership")
def transfer_ownership(member_id: int, principal: Principal = Depends(require(P.MEMBERS_ROLES)), db: Session = Depends(get_db)):
    """One owner per workspace: the chosen member (who has joined) becomes the owner and the owner becomes an
    admin, in one transaction. The owner rows are locked, and the unique index `uq_memberships_one_owner` refuses
    a second owner whatever happens in parallel."""
    with context.system():
        target = db.query(Membership).filter(Membership.id == member_id).with_for_update().one_or_none()
        if target is None or target.workspace_id != principal.workspace_id:
            raise HTTPException(status_code=404, detail="Member not found")
        if target.role == "owner":
            raise HTTPException(status_code=400, detail="This person is already the owner.")
        owners = (db.query(Membership).filter(Membership.workspace_id == target.workspace_id, Membership.role == "owner")
                  .with_for_update().all())
        for row in owners:
            row.role = "admin"
            db.add(row)
        db.flush()  # the old owner is an admin before the new one is made owner (one owner at any time)
        target.role = "owner"
        db.add(target)
        new_owner = db.get(User, target.user_id)
        previous = [db.get(User, row.user_id) for row in owners]
    store.audit(db, "member.ownership_transferred", new_owner.email,
                {"from": [u.email for u in previous if u], "to": new_owner.email}, principal.email)
    db.commit()
    for user in [new_owner, *previous]:
        if user is not None:
            auth_cache.forget_user(user.id)  # both see their new role on the next request
    return {"ok": True}


@router.post("/members/leave")
def leave_workspace(principal: Principal = Depends(require(P.SELF)), db: Session = Depends(get_db)):
    """Leave this workspace. The owner transfers ownership first. Never during support access (it would end the
    staff member's own membership there, if they have one)."""
    if principal.support:
        raise HTTPException(status_code=400, detail="Not available during support access.")
    with context.system():
        row = (db.query(Membership).filter(Membership.user_id == principal.user_id, Membership.workspace_id == principal.workspace_id)
               .one_or_none())
        if row is None:
            raise HTTPException(status_code=404, detail="You are not a member of this workspace.")
        if row.role == "owner":
            raise HTTPException(status_code=400, detail="You are the owner. Transfer ownership to an admin or member before you leave.")
        ws = db.get(Workspace, row.workspace_id)
        user = db.get(User, row.user_id)
        db.delete(row)
        drop_personal_connections(db, user.id, workspace_id=ws.id)
    store.audit(db, "member.left", user.email, {}, principal.email)
    db.commit()
    auth_cache.forget_user(user.id)
    return {"ok": True}


@router.post("/members/invite")
def invite(body: InviteBody, principal: Principal = Depends(require(P.MEMBERS_INVITE)), db: Session = Depends(get_db)):
    ws = _workspace(db)
    if auth_mode() == "native":
        return _invite_native(db, ws, body, principal)
    raise HTTPException(status_code=400, detail="Invitations need sign-in (AUTH_MODE=native); this server runs in single-user mode.")


def _invite_native(db: Session, ws: Workspace, body: InviteBody, principal: Principal) -> dict:
    """Our own invitation: a one-time link (7 days) emailed by Bark. Owners and admins invite any role, admin included.
    Nobody is invited as owner: a workspace has one owner, and ownership moves by a transfer."""
    from app.invitations import ONE_OWNER, InviteRejected, create_invite, invite_out, send_invite

    if body.role == "owner":
        raise HTTPException(status_code=422, detail=ONE_OWNER)
    role = body.role
    if not access.valid_role(db, ws.id, role):
        raise HTTPException(status_code=422, detail="Choose the role this person will have.")
    with context.system():
        inviter = db.get(User, principal.user_id)
        try:
            row = create_invite(db, ws, body.email, role, inviter)
        except InviteRejected as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.commit()
        sent = send_invite(row, ws, inviter)
    store.audit(db, "member.invited", row.email, {"role": role}, principal.email)
    db.commit()
    return {"ok": True, "id": row.id, "email_sent": sent, "invitation": {**invite_out(row), "role_label": access.role_label(db, ws.id, row.role)}}


@router.delete("/members/invitations/{invite_id}")
def cancel_invitation(invite_id: int, principal: Principal = Depends(require(P.MEMBERS_INVITE)), db: Session = Depends(get_db)):
    from app.invitations import cancel_invite

    if auth_mode() != "native":
        raise HTTPException(status_code=404, detail="Not found")
    with context.system():
        if not cancel_invite(db, principal.workspace_id, invite_id):
            raise HTTPException(status_code=404, detail="Invitation not found.")
        db.commit()
    store.audit(db, "member.invitation_cancelled", str(invite_id), {}, principal.email)
    db.commit()
    return {"ok": True}


@router.post("/members/invitations/{invite_id}/resend")
def resend_invitation(invite_id: int, principal: Principal = Depends(require(P.MEMBERS_INVITE)), db: Session = Depends(get_db)):
    """A new link for a pending invitation (the old one stops working)."""
    from app.models import AuthToken

    if auth_mode() != "native":
        raise HTTPException(status_code=404, detail="Not found")
    with context.system():
        old = db.get(AuthToken, invite_id)
        if old is None or old.kind != "invite" or old.workspace_id != principal.workspace_id or old.used_at is not None:
            raise HTTPException(status_code=404, detail="Invitation not found.")
        email, role = old.email, old.role
    return _invite_native(db, _workspace(db), InviteBody(email=email, role=role), principal)


@router.get("/workspace/storage")
def storage_usage(_: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Generated files that reached Drive: what is still on the server, and what is Drive-only."""
    from app.services.stored_files import usage

    return usage(db)


@router.get("/audit")
def audit_log(page: Page = Depends(), _: Principal = Depends(require(P.AUDIT)), db: Session = Depends(get_db)):
    rows, next_offset = fetch(db.query(AuditEvent).order_by(AuditEvent.id.desc()), page)
    return {
        "next_offset": next_offset,
        "events": [
            {"id": r.id, "actor": r.actor, "action": r.action, "target": r.target, "detail": r.detail or {}, "at": r.created_at.isoformat() if r.created_at else None}
            for r in rows
        ]
    }


def _role_label(db: Session, principal: Principal) -> str:
    return access.role_label(db, principal.workspace_id, principal.role)


@router.get("/roles")
def list_roles(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Every role (built-in and custom) with its level per module, and the sections and modules they cover."""
    return {"roles": access.roles_out(db, principal.workspace_id), "catalogue": access.catalogue(), "levels": list(access.LEVELS),
            "can_manage": allowed(principal.role, P.ROLES)}


def _clean_role(db: Session, body: RoleBody, principal: Principal, role_id: int | None = None) -> dict:
    from app.models import WorkspaceRole

    name = " ".join(body.name.split())
    if name.lower() in {spec["label"].lower() for spec in access.BUILTIN_ROLES.values()}:
        raise HTTPException(status_code=422, detail=f"{name} is a built-in role. Choose another name.")
    clash = db.query(WorkspaceRole.id).filter(WorkspaceRole.name.ilike(name))
    if role_id is not None:
        clash = clash.filter(WorkspaceRole.id != role_id)
    if clash.first():
        raise HTTPException(status_code=409, detail="A role with that name already exists.")
    bad = [key for key, level in body.access.items() if key not in access.MODULES or level not in access.LEVELS]
    if bad:
        raise HTTPException(status_code=422, detail="Unknown modules or levels: " + ", ".join(sorted(bad)[:5]))
    levels = access.normalize(body.access)
    if all(level == "none" for level in levels.values()):
        raise HTTPException(status_code=422, detail="Give the role access to at least one module.")
    return {"name": name, "description": " ".join(body.description.split()), "access": levels}


def _forget_holders(db: Session, workspace_id: int, role: str) -> None:
    """Members holding the role get its new access on their next request."""
    with context.use(None), context.system():
        for (user_id,) in db.query(Membership.user_id).filter(Membership.workspace_id == workspace_id, Membership.role == role).all():
            auth_cache.forget_user(user_id)


@router.post("/roles", status_code=201)
def create_role(body: RoleBody, principal: Principal = Depends(require(P.ROLES)), db: Session = Depends(get_db)):
    from app.models import WorkspaceRole

    values = _clean_role(db, body, principal)
    row = WorkspaceRole(**values, created_by_user_id=principal.user_id)
    db.add(row)
    db.flush()
    store.audit(db, "role.created", values["name"], {"access": values["access"]}, principal.email)
    db.commit()
    return next(r for r in access.roles_out(db, principal.workspace_id) if r["key"] == f"{access.CUSTOM_PREFIX}{row.id}")


@router.put("/roles/{role_id}")
def update_role(role_id: int, body: RoleBody, principal: Principal = Depends(require(P.ROLES)), db: Session = Depends(get_db)):
    from app.models import WorkspaceRole

    row = db.get(WorkspaceRole, role_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Role not found")
    values = _clean_role(db, body, principal, role_id)
    for key, value in values.items():
        setattr(row, key, value)
    row.updated_at = datetime.utcnow()
    store.audit(db, "role.updated", values["name"], {"access": values["access"]}, principal.email)
    db.commit()
    _forget_holders(db, principal.workspace_id, f"{access.CUSTOM_PREFIX}{row.id}")
    return next(r for r in access.roles_out(db, principal.workspace_id) if r["key"] == f"{access.CUSTOM_PREFIX}{row.id}")


@router.delete("/roles/{role_id}")
def delete_role(role_id: int, principal: Principal = Depends(require(P.ROLES)), db: Session = Depends(get_db)):
    """A role still held by a member, or offered in a pending invitation, cannot be deleted."""
    from app import native_auth as na
    from app.models import AuthToken, WorkspaceRole

    row = db.get(WorkspaceRole, role_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Role not found")
    key = f"{access.CUSTOM_PREFIX}{row.id}"
    with context.system():
        held = db.query(Membership.id).filter(Membership.workspace_id == principal.workspace_id, Membership.role == key).count()
        invited = db.query(AuthToken.id).filter(AuthToken.kind == "invite", AuthToken.workspace_id == principal.workspace_id,
                                                AuthToken.role == key, AuthToken.used_at.is_(None), AuthToken.expires_at > na.now()).count()
    if held or invited:
        parts = [f"{held} member{'s' if held != 1 else ''}" if held else "", f"{invited} pending invitation{'s' if invited != 1 else ''}" if invited else ""]
        raise HTTPException(status_code=409, detail=f"{' and '.join(p for p in parts if p)} {'have' if held + invited != 1 else 'has'} this role. Give them another role first.")
    store.audit(db, "role.deleted", row.name, {}, principal.email)
    db.delete(row)
    db.commit()
    return {"deleted": True}
