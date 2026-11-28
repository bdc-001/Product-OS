"""Section and module access: what each role may see and do (Settings → Members & roles).

A role gives every module one level: none (hidden: its pages leave the menus and its API answers 403), view
(read only), edit (create and change the work in it) or manage (also its settings, approvals, deletions and the
section's organization-wide integrations). The workspace-wide permissions in `app.permissions` (class P) that
routes declare are derived from these levels, so a route's `require(P.X)` and the module gate below agree.

Roles:
- owner, admin: every module at manage, plus workspace administration (settings, members, pipelines, general
  integrations). A workspace has one owner (ownership moves by a transfer); owners and admins make or unmake admins.
- sales, marketing, product: built-in templates for the three teams.
- member: the access every member had before roles per section existed (view everything, edit Sales and their own
  product work); existing members keep it until someone gives them another role.
- custom:<id>: a workspace's own role (models.WorkspaceRole), created from the matrix in Settings.
Built-in roles cannot be edited; duplicate one into a custom role to change it.

Enforcement: every module's API router is mounted with `module_gate(...)` (api/routers/__init__.py): GET needs
view, any other method needs edit. Finer actions keep their own `require(P.X)`.
"""

from __future__ import annotations

import logging
import re

from fastapi import Depends, HTTPException, Request

log = logging.getLogger(__name__)

LEVELS = ("none", "view", "edit", "manage")
RANK = {level: n for n, level in enumerate(LEVELS)}

# Sections and their modules, in menu order. Module ids are "<section>.<module>".
SECTIONS: tuple[dict, ...] = (
    {"id": "sales", "label": "Sales", "modules": (
        ("sales.opportunities", "Opportunities & tasks", "Deals, contacts, tasks and the HubSpot pull. Manage: Sales settings, deleting deals, HubSpot."),
    )},
    {"id": "marketing", "label": "Marketing", "modules": (
        ("marketing.launches", "Launches", "Features, runs and their content. Manage: approve and publish, voice and video keys."),
        ("marketing.releases", "Releases", "Daily release notes. Manage: approve and publish them."),
        ("marketing.avatar_videos", "Avatar videos", "Presenter videos and voices."),
        ("marketing.market_watch", "Market watch", "Competitor news and the competitor list."),
    )},
    {"id": "product", "label": "Product", "modules": (
        ("product.briefing", "This week & briefing", "Your weekly view, standups and briefing."),
        ("product.jira", "Jira", "Your Jira board and changes."),
        ("product.cliq", "Cliq", "Your Cliq chats and follow-ups."),
        ("product.codebase", "Codebase", "View: ask how the product works, in plain language. Manage: index branches."),
        ("product.prototypes", "Prototypes", "Clickable prototypes."),
        ("product.prds", "PRDs", "Product requirement documents."),
        ("product.roadmap", "Roadmap", "Your roadmap."),
    )},
    {"id": "knowledge", "label": "Knowledge", "modules": (
        ("knowledge.notes", "Notes & library", "Notes and the document library."),
    )},
)
MODULES: tuple[str, ...] = tuple(m[0] for s in SECTIONS for m in s["modules"])
SECTION_OF = {m: m.split(".", 1)[0] for m in MODULES}


def _all(level: str) -> dict[str, str]:
    return {m: level for m in MODULES}


def _with(base: str = "none", **levels: str) -> dict[str, str]:
    """A full access map: `base` for every module, then per-module or per-section overrides
    (`sales="edit"` covers every Sales module; `marketing__launches="view"` one module)."""
    out = _all(base)
    for key, level in levels.items():
        if "__" in key:
            out[key.replace("__", ".", 1)] = level
        else:
            for m in MODULES:
                if SECTION_OF[m] == key:
                    out[m] = level
    return out


# Built-in roles: key → label, description, access. Order = the order they are offered.
BUILTIN_ROLES: dict[str, dict] = {
    "owner": {"label": "Owner", "description": "One per workspace. Everything, including making admins and transferring ownership.", "access": _all("manage")},
    "admin": {"label": "Admin", "description": "Everything except making or removing admins and transferring ownership.", "access": _all("manage")},
    "sales": {"label": "Sales", "description": "Works opportunities and tasks; sees launches and market watch; asks the codebase.",
              "access": _with(sales="edit", marketing__launches="view", marketing__market_watch="view", product__codebase="view", knowledge="edit")},
    "marketing": {"label": "Marketing", "description": "Creates launch content, avatar videos and release notes; follows competitors; asks the codebase.",
                  "access": _with(marketing="edit", product__codebase="view", knowledge="edit")},
    "product": {"label": "Product", "description": "Briefing, Jira, Cliq, codebase, prototypes, PRDs and roadmap; sees launches and releases.",
                "access": _with(product="edit", marketing__launches="view", marketing__releases="view", marketing__market_watch="view", knowledge="edit")},
    # Before roles per section: everyone saw everything and edited Sales and their own product work.
    "member": {"label": "Member", "description": "Sees every section; works on Sales and their own product work (the access members had before roles).",
               "access": _with(base="view", sales="edit", product="edit", knowledge="edit")},
}
ADMIN_ROLES = frozenset({"owner", "admin"})
CUSTOM_PREFIX = "custom:"
CUSTOM_KEY = re.compile(r"^custom:(\d{1,9})$")


def normalize(access) -> dict[str, str]:
    """A complete, valid access map: unknown modules dropped, missing ones none, bad levels none."""
    access = access if isinstance(access, dict) else {}
    return {m: (access.get(m) if access.get(m) in RANK else "none") for m in MODULES}


def is_admin_role(role: str) -> bool:
    return role in ADMIN_ROLES


def tier(role: str) -> int:
    """Rank for the member-management rules: owner 3, admin 2, every other role 1 (0 = not a role)."""
    return {"owner": 3, "admin": 2}.get(role or "", 1 if (role in BUILTIN_ROLES or CUSTOM_KEY.match(role or "")) else 0)


def _custom_row(db, workspace_id: int, role: str):
    from app import context
    from app.models import WorkspaceRole

    match = CUSTOM_KEY.match(role or "")
    if not match:
        return None
    # Explicit workspace, no ambient one: sign-in resolves roles before the request's workspace is active.
    with context.use(None), context.system():
        return db.query(WorkspaceRole).filter(WorkspaceRole.id == int(match.group(1)),
                                              WorkspaceRole.workspace_id == workspace_id).one_or_none()


def valid_role(db, workspace_id: int, role: str) -> bool:
    return role in BUILTIN_ROLES or _custom_row(db, workspace_id, role) is not None


def resolve(db, workspace_id: int, role: str) -> dict[str, str]:
    """The role's access map in this workspace (a deleted or unknown custom role → no access)."""
    if role in BUILTIN_ROLES:
        return dict(BUILTIN_ROLES[role]["access"])
    row = _custom_row(db, workspace_id, role)
    return normalize(row.access) if row is not None else _all("none")


def role_label(db, workspace_id: int, role: str) -> str:
    if role in BUILTIN_ROLES:
        return BUILTIN_ROLES[role]["label"]
    row = _custom_row(db, workspace_id, role)
    return row.name if row is not None else "Removed role"


def current_access(role: str = "") -> dict[str, str]:
    """The signed-in member's access (resolved once per request into the workspace context)."""
    from app import context

    ctx = context.current()
    if ctx is not None and (not role or role == ctx.role) and isinstance(getattr(ctx, "access", None), dict) and ctx.access:
        return ctx.access
    if role in BUILTIN_ROLES:
        return dict(BUILTIN_ROLES[role]["access"])
    return _all("none")


def level(module: str, role: str = "") -> str:
    return current_access(role).get(module, "none")


def at_least(module: str, wanted: str, role: str = "") -> bool:
    return RANK[level(module, role)] >= RANK[wanted]


def section_level(section: str, access: dict[str, str]) -> str:
    """The highest level any module of the section has (a section is visible when one module is)."""
    best = max((RANK[access.get(m, "none")] for m in MODULES if SECTION_OF[m] == section), default=0)
    return LEVELS[best]


def derived_permissions(role: str, access: dict[str, str]) -> frozenset[str]:
    """The route permissions (app.permissions.P) a role's access grants. Owners and admins keep their full sets."""
    from app.permissions import ADMIN, OWNER, P

    if role == "owner":
        return OWNER
    if role == "admin":
        return ADMIN
    out = {P.SELF, P.PERSONAL_SYNC}  # leave the workspace; their own personal integrations and preferences
    at = lambda module, wanted: RANK[access.get(module, "none")] >= RANK[wanted]  # noqa: E731
    if at("sales.opportunities", "edit"):
        out.add(P.SALES)
    if at("sales.opportunities", "manage"):
        out.add(P.SALES_ADMIN)
    if at("marketing.launches", "edit"):
        out.add(P.MARKETING)
    if at("marketing.launches", "manage") or at("marketing.releases", "manage"):
        out.add(P.PUBLISH)
    if at("marketing.launches", "manage"):
        out.add(P.BRAND)  # the design system shapes everything Launches produces
    if at("marketing.releases", "edit"):
        out.add(P.COMMS)
    if at("marketing.avatar_videos", "edit"):
        out.add(P.MEDIA)
    if at("marketing.market_watch", "edit"):
        out.add(P.MARKET_WATCH)
    if at("product.codebase", "manage"):
        out.add(P.CODEBASE)
    if at("product.codebase", "view"):
        out.add(P.CODEBASE_ASK)
    if any(at(m, "edit") for m in MODULES if SECTION_OF[m] in ("product", "knowledge")):
        out.add(P.CONTENT)  # their own notes, PRDs, prototypes, roadmap and codebase questions
    return frozenset(out)


def can_manage_integration(role: str, area: str, access: dict[str, str]) -> bool:
    """Organization-wide integrations: a section's managers set that section's (Sales: HubSpot; Marketing: voice
    and video). General and Product ones stay with owners and admins."""
    if role in ADMIN_ROLES:
        return True
    if area == "sales":
        return RANK[access.get("sales.opportunities", "none")] >= RANK["manage"]
    if area == "marketing":
        return any(RANK[access.get(m, "none")] >= RANK["manage"] for m in MODULES if SECTION_OF[m] == "marketing")
    return False


def module_gate(*modules: str, write: str = "edit"):
    """Router dependency: reading needs view on one of `modules`, any change needs `write` (edit; "view" for
    routers whose POSTs only read, e.g. asking a Codebase question)."""
    def gate(request: Request):
        wanted = "view" if request.method in ("GET", "HEAD", "OPTIONS") else write
        if not any(at_least(m, wanted) for m in modules):
            names = ", ".join(_label(m) for m in modules)
            raise HTTPException(status_code=403, detail=(f"Your role has no access to {names}. Ask a workspace admin." if wanted == "view"
                                                         else f"Your role can view {names} but not change it. Ask a workspace admin."))
    gate.modules = modules  # read by tests
    return Depends(gate)


def _label(module: str) -> str:
    return next((m[1] for s in SECTIONS for m in s["modules"] if m[0] == module), module)


def catalogue() -> list[dict]:
    """Sections and modules for the roles matrix in Settings."""
    return [{"id": s["id"], "label": s["label"], "modules": [{"id": m, "label": label, "description": text} for m, label, text in s["modules"]]}
            for s in SECTIONS]


def roles_out(db, workspace_id: int) -> list[dict]:
    """Every role in the workspace: built-in first, then custom ones by name, with how many members hold each."""
    from sqlalchemy import func

    from app import context
    from app.models import Membership, WorkspaceRole

    with context.use(None), context.system():
        counts = dict(db.query(Membership.role, func.count(Membership.id)).filter(Membership.workspace_id == workspace_id).group_by(Membership.role).all())
        custom = db.query(WorkspaceRole).filter(WorkspaceRole.workspace_id == workspace_id).order_by(func.lower(WorkspaceRole.name)).all()
    out = [{"key": key, "label": spec["label"], "description": spec["description"], "builtin": True, "admin": key in ADMIN_ROLES,
            "access": dict(spec["access"]), "members": int(counts.get(key, 0))} for key, spec in BUILTIN_ROLES.items()]
    out += [{"key": f"{CUSTOM_PREFIX}{row.id}", "label": row.name, "description": row.description or "", "builtin": False, "admin": False,
             "access": normalize(row.access), "members": int(counts.get(f"{CUSTOM_PREFIX}{row.id}", 0))} for row in custom]
    return out
