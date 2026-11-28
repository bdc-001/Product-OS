"""Workspaces, users and memberships, and the per-workspace context used by requests and runs."""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Iterator

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import context
from app.config import settings
from app.connections import crypto, store
from app.models import Membership, Person, PipelineConfig, Repository, User, Workspace
from app.storage import safe_slug

log = logging.getLogger(__name__)

# Built-in roles (app/access.py); a workspace may add custom ones ("custom:<id>"). ROLE_RANK is the
# member-management tier: owner > admin > everyone else.
ROLES = ("owner", "admin", "sales", "marketing", "product", "member")
ROLE_RANK = {"member": 1, "sales": 1, "marketing": 1, "product": 1, "admin": 2, "owner": 3}
LAST_SEEN_EVERY = timedelta(minutes=5)

# Product profile keys that map directly onto `settings.<name>` inside the workspace.
PROFILE_SETTINGS = (
    "project_keywords",
    "product_name",
    "company_name",
    "support_email",
    "prototype_kit",
    "standup_hour",
    "standup_nudge_minute",
    "jira_allowed_projects",
)
PROFILE_DEFAULTS: dict[str, Any] = {
    "product_name": "",
    "company_name": "",
    "product_description": "",
    "competitor_focus": "",
    "product_modules": "",
    "product_module_keywords": {},
    # The marketing collaterals' design system (services/collateral_design.py): {"system", "source", ...}.
    "collateral_design": {},
    # AC-4640: the workspace's own design/film guides ({file name: text}, services/brand.py GUIDE_FILES), its own
    # example content for the writers, and its pronunciation list ({id, items}); empty = Loop's built-ins / none.
    "collateral_guides": {},
    # What every film must or must not do, in plain words (e.g. "Every film shows a live customer call", "No maps").
    "film_rules": "",
    # What is worth marketing (services/marketing_policy.py, Settings → Product profile): other rules in plain words,
    # how strict (strict | balanced | broad; empty = balanced), and kinds of changes always / never worth marketing
    # (one per line). The PMM's discovery and decisions read them.
    "launch_rules": "",
    "marketing_bar": "",
    "marketing_always": "",
    "marketing_never": "",
    "collateral_exemplars": {},
    "pronunciation": {},
    "website": "",
    "industries": "",
    "tone": "",
    "brand_rules": "",
    "banned_words": "",
    "product_names": "",
    "pm_personas": "",
    "project_keywords": "",
    "jira_allowed_projects": "",
    "jira_scope_rules": "",
    "support_email": "",
    "newsletter_sender": "",
    "brand": {},
    "data_branch": "",
    "prototype_kit": "starter",
    "standup_hour": 9,
    "standup_nudge_minute": 55,
}

_CACHE: dict[int, tuple[int, context.WorkspaceContext]] = {}
_USER_CACHE: dict[tuple[int, int], tuple[int, dict]] = {}  # (workspace, user) -> (version, personal values)
_USER_CACHE_MAX = 2000
_CACHE_LOCK = threading.Lock()
# A member's own briefing settings (Settings → Your briefing). Their name and Cliq ID are detected
# (`_personal_values`); only nicknames and the email address are typed.
PERSONAL_PROFILE_SETTINGS = ("pm_cliq_mentions", "briefing_email_to")


def role_at_least(role: str, minimum: str) -> bool:
    from app.access import tier

    return tier(role) >= ROLE_RANK.get(minimum, 99)


def unique_slug(db: Session, wanted: str) -> str:
    # The data folder is safe_slug(slug), which cuts at 60 characters: keep every candidate within 60, so
    # two workspaces never map to the same folder.
    base = safe_slug(wanted)
    slug = base
    n = 2
    while db.query(Workspace.id).filter(Workspace.slug == slug).first():
        suffix = f"-{n}"
        slug = base[: 60 - len(suffix)].rstrip("-") + suffix
        n += 1
    return slug


def create_workspace(
    db: Session,
    name: str,
    *,
    slug: str | None = None,
    kind: str = "organization",
    owner: User | None = None,
    timezone: str = "UTC",
    profile: dict | None = None,
    country: str = "",
) -> Workspace:
    ws = Workspace(
        slug=unique_slug(db, slug or name),
        name=name.strip() or "Workspace",
        kind=kind,
        personal_user_id=owner.id if (owner and kind == "personal") else None,
        timezone=timezone or "UTC",
        market_country=(country or "").upper()[:2],
        profile={**PROFILE_DEFAULTS, **(profile or {})},
        data_key=crypto.new_data_key(),
        config_version=1,
    )
    db.add(ws)
    db.flush()
    if owner is not None:
        ensure_membership(db, owner, ws, "owner")
    from app.pipelines.registry import seed_pipeline_configs

    with context.use(context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name)):
        seed_pipeline_configs(db)
    db.commit()
    db.refresh(ws)
    return ws


def ensure_user(db: Session, *, email: str, name: str = "", avatar_url: str = "") -> User:
    """The user with this email (any case), created when missing."""
    email = (email or "").strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first() if email else None
    if user is None:
        user = User(email=email, name=name, avatar_url=avatar_url)
        db.add(user)
        db.flush()
    changed = touch_last_seen(user)
    for attr, value in (("name", name), ("avatar_url", avatar_url)):
        if value and not getattr(user, attr):
            setattr(user, attr, value)
            changed = True
    if changed:
        db.add(user)
    return user


def touch_last_seen(user: User) -> bool:
    """Record that the user is active: at most one write per user every few minutes. True when changed."""
    now = datetime.utcnow()
    if user.last_seen_at is None or now - user.last_seen_at >= LAST_SEEN_EVERY:
        user.last_seen_at = now
        return True
    return False


def ensure_membership(db: Session, user: User, workspace: Workspace, role: str = "member", *, authoritative: bool = False) -> Membership:
    """Add or update a membership. Normally a role only moves up; `authoritative` (an owner's role change)
    also moves it down."""
    row = (
        db.query(Membership)
        .filter(Membership.user_id == user.id, Membership.workspace_id == workspace.id)
        .one_or_none()
    )
    from app.access import tier, valid_role

    known = valid_role(db, workspace.id, role)
    if row is None:
        row = Membership(user_id=user.id, workspace_id=workspace.id, role=role if known else "member")
        db.add(row)
        db.flush()
    elif known and row.role != role and (authoritative or tier(role) > tier(row.role)):
        row.role = role
        db.add(row)
    return row


def membership(db: Session, user: User, workspace: Workspace) -> Membership | None:
    return (
        db.query(Membership)
        .filter(Membership.user_id == user.id, Membership.workspace_id == workspace.id)
        .one_or_none()
    )


def drop_personal_connections(db: Session, user_id: int | None = None, *, workspace_id: int | None = None) -> int:
    """Delete personal connections (Jira, Cliq and SMTP keys) when a member leaves or is removed: their keys
    must not outlive their access. Their private data stays private (nobody else can read it), so it
    returns if they are invited back. Caller commits."""
    from app.models import Connection

    with context.system():
        query = db.query(Connection).filter(Connection.user_id != 0)
        if user_id is not None:
            query = query.filter(Connection.user_id == user_id)
        if workspace_id is not None:
            query = query.filter(Connection.workspace_id == workspace_id)
        ids = {row.workspace_id for row in query.with_entities(Connection.workspace_id).all()}
        removed = query.delete(synchronize_session=False)
        for wid in ids:
            store.bump_version(db, wid)
    return removed


def user_workspaces(db: Session, user: User) -> list[dict]:
    rows = (
        db.query(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .filter(Membership.user_id == user.id)
        .order_by(Workspace.kind.desc(), Workspace.name)
        .all()
    )
    return [workspace_out(ws, role) for ws, role in rows]


def _market_locale(ws: Workspace) -> str:
    from app.services.market import resolve, stored_values

    try:
        return resolve(stored_values(ws)).locale
    except Exception:
        return "en-US"


def workspace_out(ws: Workspace, role: str = "") -> dict:
    profile = ws.profile or {}
    return {
        "id": ws.id,
        "slug": ws.slug,
        "name": ws.name,
        "kind": ws.kind,
        "role": role,
        "timezone": ws.timezone,
        # Dates and numbers in the workspace's market format (services/market.py), e.g. "en-IN", "de-DE".
        "locale": _market_locale(ws),
        "product_name": profile.get("product_name") or "",
        "company_name": profile.get("company_name") or "",
        "onboarded": bool(ws.onboarded_at),
        "marketing_only": bool(ws.marketing_only),
        "sales_enabled": bool(ws.sales_enabled),
        "created_at": ws.created_at.isoformat() if ws.created_at else None,
    }


def local_workspace(db: Session, slug: str = "") -> Workspace | None:
    """The workspace named by `slug` or LOCAL_WORKSPACE_SLUG; with neither set, the install's first workspace."""
    wanted = (slug or settings.env_value("local_workspace_slug") or "").strip()
    query = db.query(Workspace)
    if wanted:
        return query.filter(Workspace.slug == safe_slug(wanted)).one_or_none()
    return query.order_by(Workspace.id).first()


def ensure_local_principal(db: Session) -> tuple[User, Workspace, Membership]:
    """Single-user laptop mode: one local owner in the local workspace, created on first use."""
    slug = safe_slug(settings.env_value("local_workspace_slug") or "default")
    explicit = (settings.env_value("local_user_email") or "").strip()
    ws = local_workspace(db)
    owner = None
    if ws is not None and not explicit:
        owner = (
            db.query(User)
            .join(Membership, Membership.user_id == User.id)
            .filter(Membership.workspace_id == ws.id, Membership.role == "owner")
            .order_by(Membership.id)
            .first()
        )
    user = owner or ensure_user(db, email=explicit or "owner@localhost", name="Local owner")
    if ws is None:
        ws = create_workspace(db, settings.env_value("local_workspace_name") or "My workspace", slug=slug, owner=user)
    member = ensure_membership(db, user, ws, "owner")
    db.commit()
    return user, ws, member


def _people(db: Session) -> list[dict]:
    rows = db.query(Person).filter(Person.active.is_(True)).order_by(Person.role, Person.name).all()
    return [
        {
            "id": row.id,
            "short": row.short or (row.name.split()[0] if row.name else ""),
            "name": row.name,
            "email": row.email,
            "account_id": row.jira_account_id,
            "cliq_user_id": row.cliq_user_id,
            "cliq_chat_id": row.cliq_chat_id,
            "role": row.role,
            "team": row.team,
            "aliases": list(row.aliases or []),
        }
        for row in rows
    ]


def _repository_values(db: Session) -> dict:
    """The repository a context starts with; pipelines and pages switch it with `repos.use_repository`."""
    from app.services.repos import default_repository, repository_values

    repo = default_repository(db)
    return repository_values(repo) if repo is not None else {}


def build_context(
    db: Session, ws: Workspace, *, user: User | None = None, role: str = "", user_id: int | None = None, user_email: str = "",
) -> context.WorkspaceContext:
    version = int(ws.config_version or 0)
    with _CACHE_LOCK:
        cached = _CACHE.get(ws.id)
    if cached and cached[0] == version:
        base = cached[1]
    else:
        seed = context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, timezone=ws.timezone or "UTC")
        with context.use(seed):
            values, bundle = store.settings_values(db, ws)
            people = _people(db)
            try:
                values.update(_repository_values(db))
            except Exception:
                log.exception("could not resolve repository checkout for workspace %s", ws.slug)
        profile = {**PROFILE_DEFAULTS, **(ws.profile or {})}
        for key in PROFILE_SETTINGS:
            value = profile.get(key)
            if value not in (None, ""):
                values[key] = value
        values["timezone"] = ws.timezone or "UTC"
        profile["people"] = people
        base = context.WorkspaceContext(
            id=ws.id,
            slug=ws.slug,
            name=ws.name,
            timezone=ws.timezone or "UTC",
            values=values,
            profile=profile,
            llm=bundle,
            version=version,
        )
        with _CACHE_LOCK:
            _CACHE[ws.id] = (version, base)
    if user is not None:
        user_id, user_email = user.id, user.email
    ctx = base.child(user_id=user_id, user_email=user_email, role=role)
    if user_id:
        ctx.values.update(_personal_values(db, ws, user_id, version, base))
    return ctx


def _personal_values(db: Session, ws: Workspace, user_id: int, version: int, base: context.WorkspaceContext) -> dict:
    """The member's own connection settings and briefing identity, cached with the workspace version
    (saving a personal connection or preference bumps it)."""
    with _CACHE_LOCK:
        cached = _USER_CACHE.get((ws.id, user_id))
    if cached and cached[0] == version:
        return cached[1]
    from app.models import UserPreference

    with context.use(base.child(user_id=user_id)):
        values = store.personal_values(db, ws, user_id)
        prefs = (db.query(UserPreference.prefs).scalar() or {})
    for key in PERSONAL_PROFILE_SETTINGS:
        if str(prefs.get(key) or "").strip():
            values[key] = str(prefs[key]).strip()
    with context.system():
        user = db.get(User, user_id)
    values["pm_display_name"] = display_name(values.get("cliq_profile_name"), user)
    with _CACHE_LOCK:
        if len(_USER_CACHE) >= _USER_CACHE_MAX:
            _USER_CACHE.clear()
        _USER_CACHE[(ws.id, user_id)] = (version, values)
    return values


def display_name(cliq_name: str | None, user: User | None) -> str:
    """How the briefing names a member: their Cliq (Zoho) profile name, else their sign-in name (empty for
    some email sign-ins), else the part of their email before the @."""
    for candidate in (cliq_name, user.name if user else "", (user.email or "").split("@")[0] if user else ""):
        if str(candidate or "").strip():
            return str(candidate).strip()
    return ""


def invalidate(workspace_id: int) -> None:
    with _CACHE_LOCK:
        _CACHE.pop(workspace_id, None)
        for key in [key for key in _USER_CACHE if key[0] == workspace_id]:
            _USER_CACHE.pop(key, None)


def context_for(db: Session, workspace_id: int, *, user: User | None = None, role: str = "",
                user_id: int | None = None) -> context.WorkspaceContext:
    """The workspace's context; with `user`/`user_id`, acting for that member (their personal keys)."""
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise context.NoWorkspaceError(f"Workspace {workspace_id} not found")
    db.refresh(ws)
    return build_context(db, ws, user=user, role=role, user_id=user_id)


@contextmanager
def in_workspace(db: Session, workspace_id: int, *, user_id: int | None = None, **extra: Any) -> Iterator[context.WorkspaceContext]:
    ctx = context_for(db, workspace_id, user_id=user_id)
    for key, value in extra.items():
        setattr(ctx, key, value)
    with context.use(ctx):
        yield ctx


def save_profile(db: Session, updates: dict, *, actor: str = "") -> dict:
    ws = store.workspace_row(db)
    profile = {**PROFILE_DEFAULTS, **(ws.profile or {})}
    for key, value in (updates or {}).items():
        if key == "timezone":
            if value and str(value).strip() != ws.timezone:
                ws.timezone = str(value).strip()
                # Schedules are in the workspace timezone: recompute every next fire time.
                db.query(PipelineConfig).filter(PipelineConfig.workspace_id == ws.id).update(
                    {PipelineConfig.next_fire_at: None}, synchronize_session=False)
            continue
        if key == "name":
            if str(value or "").strip():
                ws.name = str(value).strip()
            continue
        if key not in PROFILE_DEFAULTS or value is None:
            continue
        if isinstance(PROFILE_DEFAULTS[key], int):
            try:
                value = int(value)
            except (TypeError, ValueError):
                continue
        elif isinstance(PROFILE_DEFAULTS[key], dict):
            value = value if isinstance(value, dict) else {}
        elif isinstance(PROFILE_DEFAULTS[key], list):
            value = value if isinstance(value, list) else []
        else:
            value = str(value).strip()
        profile[key] = value
    profile.pop("people", None)
    ws.profile = profile
    db.add(ws)
    store.bump_version(db, ws.id)
    store.audit(db, "profile.saved", ws.slug, {"fields": sorted(updates or {})}, actor)
    db.commit()
    ctx = context.current()
    if ctx is not None and ctx.id == ws.id:
        fresh = build_context(db, ws)
        ctx.values.update(fresh.values)
        ctx.profile.update(fresh.profile)
        ctx.timezone = fresh.timezone
    return {**profile, "timezone": ws.timezone, "name": ws.name}
