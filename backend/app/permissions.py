"""What each workspace role may do.

Every state-changing endpoint declares one permission with `Depends(require(P.X))`
(tests/test_permissions.py fails when a route has none). Roles map to permission sets here, in code;
the UI reads the caller's set from GET /api/me and hides what it may not use.

- member: their own work (notes, PRDs, prototypes, Copilot, roadmap, codebase questions), their own
  Jira/Cliq sync and briefing, and the team's Sales opportunities and tasks (not Sales settings). Everything else is read-only: no publishing, no workspace pipelines,
  no settings, connections, repositories, people or member management.
- admin: everything except changing roles (and removing owners or admins).
- owner: everything, including roles and removing any member (the last owner cannot leave).
"""

from __future__ import annotations

from fastapi import Depends, HTTPException


class P:
    CONTENT = "content.write"              # notes, documents, PRDs, prototypes, Copilot, roadmap, codebase Q&A
    PERSONAL_SYNC = "sync.personal"        # refresh my Jira/Cliq data, my briefing and its delivery
    MARKETING = "marketing.manage"         # features, discovery, campaign generation and retries
    PUBLISH = "publish.approve"            # approve campaigns and release notes (files go to Drive)
    MEDIA = "media.create"                 # avatar videos, voices (HeyGen / TTS spend)
    COMMS = "comms.manage"                 # comms drafts, release-note jobs, feature artifacts
    MARKET_WATCH = "marketwatch.manage"    # competitors, refreshes, parity grid, signal triage
    CODEBASE = "codebase.manage"           # fetch, index and data branch of the product repository
    CODEBASE_ASK = "codebase.ask"          # ask the Codebase in plain language (anyone who can view it)
    PIPELINES_RUN = "pipelines.run"        # Run now, cancel and retry workspace runs
    PIPELINES_CONFIG = "pipelines.configure"  # schedules, switches and saved settings
    CONNECTIONS = "connections.manage"     # shared integrations and their keys
    REPOS = "repos.manage"                 # repositories
    SETTINGS = "workspace.settings"        # product profile, brand, onboarding
    PEOPLE = "people.manage"               # team directory
    AUDIT = "audit.read"                   # audit log
    MEMBERS_INVITE = "members.invite"      # invite people and change roles, admin included (never the owner's)
    MEMBERS_REMOVE = "members.remove"      # remove members (admins: members only; owners: anyone)
    MEMBERS_ROLES = "members.roles"        # transfer ownership (the owner only)
    SELF = "account.self"                  # leave the workspace, own preferences
    SALES = "sales.manage"                 # opportunities, contacts, tasks, interactions, HubSpot pull
    SALES_ADMIN = "sales.admin"            # Sales settings and deleting opportunities
    ROLES = "roles.manage"                 # create and edit custom roles (Members & roles)
    BRAND = "brand.manage"                 # the marketing collaterals' design system (Settings → Content design)


MEMBER = frozenset({P.CONTENT, P.PERSONAL_SYNC, P.SELF, P.SALES, P.CODEBASE_ASK})
ADMIN = frozenset(value for name, value in vars(P).items() if not name.startswith("_") and value != P.MEMBERS_ROLES)
OWNER = ADMIN | {P.MEMBERS_ROLES}
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {"member": MEMBER, "admin": ADMIN, "owner": OWNER}


def permissions_for(role: str) -> frozenset[str]:
    """Owners and admins: their fixed sets. Every other role (sales, marketing, product, member, custom): derived
    from its section and module access (app/access.py), resolved once per request into the workspace context."""
    if role in ("owner", "admin"):
        return ROLE_PERMISSIONS[role]
    from app import access

    if not role or access.tier(role) == 0:
        return frozenset()
    return access.derived_permissions(role, access.current_access(role))


def allowed(role: str, permission: str) -> bool:
    return permission in permissions_for(role)


MESSAGES = {
    P.MEMBERS_ROLES: "Only the workspace owner can transfer ownership.",
}


def require(permission: str):
    """FastAPI dependency: the signed-in member's role must grant `permission`."""
    from app.auth import Principal, current_principal

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if not allowed(principal.role, permission):
            raise HTTPException(status_code=403, detail=MESSAGES.get(permission, "Your role cannot do this. Ask a workspace admin."))
        return principal

    dependency.permission = permission  # read by tests/test_permissions.py
    return dependency
