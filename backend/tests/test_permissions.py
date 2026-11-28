"""Every state-changing route declares a permission, and the role rules hold."""

import uuid

import pytest
from fastapi.routing import APIRoute

from app.permissions import ADMIN, MEMBER, OWNER, P, allowed
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

# Paths are as declared on the routers (the app mounts them under /api).
# Routes that are intentionally open to any signed-in caller or public.
UNGUARDED = {
    ("POST", "/workspaces"),      # local (laptop) mode only; refused with sign-in on
    ("POST", "/workspaces/enter"),  # signed in, before any workspace; checks membership itself
    # Our own sign-in (AUTH_MODE=native): public by nature, CSRF header + rate limits (tests/test_native_auth.py).
    ("POST", "/auth/login"), ("POST", "/auth/refresh"), ("POST", "/auth/logout"), ("POST", "/auth/logout-all"),
    ("POST", "/auth/forgot-password"), ("POST", "/auth/reset-password"),
    ("POST", "/auth/signup"), ("POST", "/auth/signup/complete"), ("POST", "/auth/verify-email"),
    ("POST", "/auth/invitations/accept"),  # the one-time link is the credential
    ("POST", "/auth/workspaces"),          # signed in (session cookie), creates the caller's own first workspace
    ("POST", "/auth/sso/{provider}/start"), ("POST", "/auth/sso/{provider}/exchange"),  # authn proves the identity
}

# What a member may change. Adding a route here is a product decision: review it.
MEMBER_ROUTES = {
    ("POST", "/cards/hide"), ("DELETE", "/cards/hide"),
    ("POST", "/codebase/ask"), ("POST", "/codebase/live"), ("POST", "/codebase/branches"),  # list only; fetch needs codebase.manage
    ("POST", "/codebase/questions"), ("POST", "/codebase/questions/{question_id}/feedback"),  # asking reads the code
    ("POST", "/competitors/signals/{signal_id}/ticket"),
    ("POST", "/copilot/files"), ("POST", "/copilot/plan"), ("POST", "/copilot/run"), ("POST", "/copilot/undo"),
    ("POST", "/notes"), ("PUT", "/notes/{note_id}"), ("DELETE", "/notes/{note_id}"), ("POST", "/notes/assist"),
    ("POST", "/library/documents"), ("PATCH", "/library/documents/{document_id}"),
    ("POST", "/pipeline/run"), ("POST", "/refresh/{section}"),
    ("POST", "/prd"), ("POST", "/prd/generate"), ("PUT", "/prd/{prd_id}"), ("POST", "/prd/{prd_id}/library"),
    ("POST", "/prototypes"), ("POST", "/prototypes/{prototype_id}/turn"), ("PUT", "/prototypes/{prototype_id}/files"),
    ("POST", "/release-asks/dismiss"), ("POST", "/release-asks/nudge"),
    ("POST", "/roadmap/generate"), ("PATCH", "/roadmap"), ("POST", "/roadmap/files"),
    ("POST", "/standup/ask"), ("POST", "/standup/attach-ticket"), ("POST", "/standup/deliver"),
    ("POST", "/members/leave"), ("PUT", "/me/preferences"),
    # Personal connections (Jira, Cliq, SMTP, Fireflies, Google Calendar): the handler refuses shared providers to members.
    ("PUT", "/connections/{provider_id}"), ("POST", "/connections/{provider_id}/test"), ("DELETE", "/connections/{provider_id}"),
    ("POST", "/connections/{provider_id}/models"),  # same check as saving (_editable): AI, voice and avatar model lists
    ("POST", "/connections/google_calendar/authorize"),  # Connect with Google: the member's own Google Calendar
    ("POST", "/connections/gmail/authorize"),  # Connect with Google: the member's own Gmail (the workspace's own app)
    # Sales (docs/sales-plan.md): salespeople work the team's opportunities; settings and deletion need sales.admin.
    ("POST", "/sales/deals"), ("PATCH", "/sales/deals/{deal_id}"),
    ("POST", "/sales/deals/{deal_id}/contacts"), ("PATCH", "/sales/contacts/{contact_id}"), ("DELETE", "/sales/contacts/{contact_id}"),
    ("POST", "/sales/deals/{deal_id}/tasks"), ("PATCH", "/sales/tasks/{task_id}"), ("DELETE", "/sales/tasks/{task_id}"),
    ("POST", "/sales/deals/{deal_id}/interactions"),
    # Sales evidence (phase 2): refresh a deal's sources, add evidence files, decide possible matches.
    ("POST", "/sales/deals/{deal_id}/recover"),
    ("POST", "/sales/deals/{deal_id}/recover/stop"),
    ("POST", "/sales/deals/{deal_id}/uploads"),
    ("POST", "/sales/uploads/{upload_id}/retry"),
    ("POST", "/sales/sources/{source_id}/confirm"),
    ("POST", "/sales/sources/{source_id}/reject"),
    # Deal understanding (phase 3): prepare a deal, accept its understanding, correct or add people.
    ("POST", "/sales/deals/{deal_id}/prepare"),
    ("POST", "/sales/deals/{deal_id}/prepare/stop"),
    ("POST", "/sales/assessments/{assessment_id}/accept"),
    ("PATCH", "/sales/people/{person_id}"),
    ("POST", "/sales/deals/{deal_id}/people"),
    # Outreach (phase 4): plan again, plan settings, step actions, outcomes, continue, reviewed today.
    ("POST", "/sales/deals/{deal_id}/plan"),
    ("PUT", "/sales/deals/{deal_id}/plan-settings"),
    ("POST", "/sales/tasks/{task_id}/events"),
    ("POST", "/sales/deals/{deal_id}/outcomes"),
    ("POST", "/sales/deals/{deal_id}/continue"),
    ("POST", "/sales/attention/{key}/reviewed"),
    ("DELETE", "/sales/attention/{key}/reviewed"),
    # Content library (phase 5): members organise and upload; approving for customers is checked inside (admins).
    ("POST", "/sales/library/folders"),
    ("POST", "/sales/library/folders/{folder_id}/files"),
    ("PATCH", "/sales/library/files/{asset_id}"),
    ("POST", "/sales/library/files/{asset_id}/replace"),
    # Phase 6: start a deal's interaction check, create a learning note.
    ("POST", "/sales/deals/{deal_id}/check"),
    ("POST", "/sales/deals/{deal_id}/stop"),
    ("PUT", "/sales/beliefs/{belief_id}"),
    ("POST", "/sales/hubspot/import-run"),
    ("POST", "/sales/improve/{item_id}/note"),
    ("POST", "/sales/hubspot/preview"), ("POST", "/sales/hubspot/import"),
    # Design system preview: renders a sample one-pager, saves nothing.
    ("POST", "/design-system/preview"),
}


def _routes():
    from app.main import app

    def walk(routes, prefix=""):
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, route
            else:
                inner = getattr(route, "router", None) or getattr(route, "original_router", None)
                yield from walk(inner.routes if inner is not None else getattr(route, "routes", []), prefix + (getattr(route, "prefix", "") or ""))

    for path, route in walk(app.routes):
        for method in route.methods - {"HEAD", "OPTIONS"}:
            yield method, path, route


def _permissions(route) -> set[str]:
    found = set()

    def walk(dependant):
        for sub in dependant.dependencies:
            permission = getattr(sub.call, "permission", None)
            if permission:
                found.add(permission)
            walk(sub)

    walk(route.dependant)
    return found


def test_every_state_changing_route_declares_a_permission():
    missing = sorted((m, p) for m, p, route in _routes() if m != "GET" and (m, p) not in UNGUARDED and not _permissions(route))
    assert missing == [], f"Add Depends(require(P.X)) to: {missing}"


def test_members_may_change_only_the_reviewed_routes():
    member = {(m, p) for m, p, route in _routes() if m != "GET" and (perms := _permissions(route)) and perms <= MEMBER}
    assert member == MEMBER_ROUTES


def test_role_sets():
    assert MEMBER < ADMIN < OWNER
    assert OWNER - ADMIN == {P.MEMBERS_ROLES}
    assert not allowed("member", P.PIPELINES_RUN) and not allowed("member", P.PUBLISH) and not allowed("member", P.CONNECTIONS)
    assert allowed("admin", P.PUBLISH) and not allowed("admin", P.MEMBERS_ROLES)
    assert not allowed("", P.CONTENT) and not allowed("guest", P.CONTENT)


# Role rules through the API (native sign-in).


@pytest.fixture
def org(native, client):
    slug = f"perm-{uuid.uuid4().hex[:6]}"
    people = {name: signed_in(slug, role) for name, role in
              (("owner", "owner"), ("admin", "admin"), ("member", "member"), ("member2", "member"))}
    rows = client.get("/api/members", headers=_headers(people["owner"])).json()["members"]
    ids = {name: next(r["id"] for r in rows if r["user_id"] == who.user_id) for name, who in people.items()}
    return {"tokens": people, "ids": ids}


def test_me_lists_the_callers_permissions(org, client):
    me = client.get("/api/me", headers=_headers(org["tokens"]["member"])).json()
    assert me["role"] == "member" and set(me["permissions"]) == set(MEMBER)


def test_owners_and_admins_change_roles_but_never_the_owners_or_to_owner(org, client):
    t, ids = org["tokens"], org["ids"]
    roles = lambda: {m["id"]: m["role"] for m in client.get("/api/members", headers=_headers(t["owner"])).json()["members"]}  # noqa: E731
    assert client.patch(f"/api/members/{ids['member']}", headers=_headers(t["member2"]), json={"role": "member"}).status_code == 403
    # An admin makes anyone an admin, and changes an admin's role back.
    assert client.patch(f"/api/members/{ids['member']}", headers=_headers(t["admin"]), json={"role": "admin"}).status_code == 200
    assert roles()[ids["member"]] == "admin"
    assert client.get("/api/me", headers=_headers(t["member"])).json()["role"] == "admin"   # at once, not after the cache
    assert client.patch(f"/api/members/{ids['member']}", headers=_headers(t["admin"]), json={"role": "marketing"}).status_code == 200
    assert roles()[ids["member"]] == "marketing"
    # Never the owner's role, never to owner, by anyone.
    for who in ("admin", "owner"):
        assert client.patch(f"/api/members/{ids['owner']}", headers=_headers(t[who]), json={"role": "admin"}).status_code == 400
        assert client.patch(f"/api/members/{ids['member']}", headers=_headers(t[who]), json={"role": "owner"}).status_code == 422
    assert roles()[ids["owner"]] == "owner"
    assert client.patch(f"/api/members/{ids['member']}", headers=_headers(t["owner"]), json={"role": "admin"}).status_code == 200


def test_nobody_removes_the_owner_and_admins_remove_members_only(org, client):
    t, ids = org["tokens"], org["ids"]
    assert client.delete(f"/api/members/{ids['owner']}", headers=_headers(t["admin"])).status_code == 400
    assert client.delete(f"/api/members/{ids['member2']}", headers=_headers(t["member"])).status_code == 403
    assert client.delete(f"/api/members/{ids['admin']}", headers=_headers(t["admin"])).status_code == 400  # use Leave
    assert client.delete(f"/api/members/{ids['member2']}", headers=_headers(t["admin"])).status_code == 200
    assert client.delete(f"/api/members/{ids['admin']}", headers=_headers(t["owner"])).status_code == 200
    assert client.delete(f"/api/members/{ids['owner']}", headers=_headers(t["owner"])).status_code == 400


def test_the_owner_transfers_ownership_and_becomes_an_admin(org, client):
    """One owner per workspace: a transfer moves it, the old owner becomes an admin, and then may leave."""
    t, ids = org["tokens"], org["ids"]
    assert client.post(f"/api/members/{ids['member']}/transfer-ownership", headers=_headers(t["admin"])).status_code == 403
    assert client.post(f"/api/members/{ids['owner']}/transfer-ownership", headers=_headers(t["owner"])).status_code == 400
    assert client.post(f"/api/members/{ids['member']}/transfer-ownership", headers=_headers(t["owner"])).status_code == 200
    roles = {m["id"]: m["role"] for m in client.get("/api/members", headers=_headers(t["member"])).json()["members"]}
    assert roles[ids["member"]] == "owner" and roles[ids["owner"]] == "admin"
    assert list(roles.values()).count("owner") == 1
    assert client.get("/api/me", headers=_headers(t["owner"])).json()["role"] == "admin"   # at once, not after the cache
    assert client.post(f"/api/members/{ids['admin']}/transfer-ownership", headers=_headers(t["owner"])).status_code == 403
    assert client.post("/api/members/leave", headers=_headers(t["member"])).status_code == 400   # the new owner
    assert client.post("/api/members/leave", headers=_headers(t["owner"])).status_code == 200    # now an admin


def test_invites_follow_the_role_rules(org, client):
    t = org["tokens"]
    body = {"email": "new@example.com", "role": "admin"}
    assert client.post("/api/members/invite", headers=_headers(t["member"]), json={**body, "role": "member"}).status_code == 403
    assert client.post("/api/members/invite", headers=_headers(t["admin"]), json=body).status_code == 200   # admins invite admins
    assert client.post("/api/members/invite", headers=_headers(t["admin"]), json={**body, "email": "two@example.com", "role": "member"}).status_code == 200
    assert client.post("/api/members/invite", headers=_headers(t["owner"]), json={**body, "email": "three@example.com"}).status_code == 200
    assert client.post("/api/members/invite", headers=_headers(t["admin"]), json={**body, "email": "boss2@example.com", "role": "owner"}).status_code == 422
    # Nobody is invited as owner: a workspace has one owner.
    assert client.post("/api/members/invite", headers=_headers(t["owner"]), json={**body, "email": "boss@example.com", "role": "owner"}).status_code == 422


def test_the_owner_cannot_leave(org, client):
    t = org["tokens"]
    assert client.post("/api/members/leave", headers=_headers(t["owner"])).status_code == 400
    assert client.post("/api/members/leave", headers=_headers(t["member"])).status_code == 200


def test_members_are_read_only_for_workspace_actions(org, client):
    t = org["tokens"]
    for method, path in (("post", "/api/pipelines/daily-sync/run"), ("post", "/api/marketing/discover"), ("patch", "/api/workspace"),
                         ("post", "/api/repositories"), ("post", "/api/comms/generate"), ("post", "/api/competitors/refresh")):
        response = getattr(client, method)(path, headers=_headers(t["member"]), json={})
        assert response.status_code == 403, (method, path, response.status_code)
