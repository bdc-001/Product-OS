"""Roles per section and module (app/access.py): built-in team roles, custom roles, the module gates on the API,
who may assign which role, invitations and section-managed integrations."""

import uuid

import pytest

from app import access
from app.permissions import MEMBER, P, permissions_for
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


@pytest.fixture
def ws(native, client):
    slug = f"roles-{uuid.uuid4().hex[:6]}"
    people = {role: signed_in(slug, role, name=role.title()) for role in ("owner", "admin", "sales", "marketing", "product", "member")}
    return slug, people


def _h(who):
    return _headers(who)


def _member_id(client, owner, email):
    members = client.get("/api/members", headers=_h(owner)).json()["members"]
    return next(m["id"] for m in members if m["email"] == email)


def test_the_member_role_keeps_exactly_the_old_permissions():
    assert permissions_for("member") == MEMBER
    assert permissions_for("owner") >= permissions_for("admin") >= {P.CONNECTIONS, P.ROLES}
    assert P.MEMBERS_ROLES not in permissions_for("admin")
    assert permissions_for("custom:999") == frozenset({P.SELF, P.PERSONAL_SYNC})  # unknown custom role: nothing else
    assert permissions_for("bogus") == frozenset()


def test_each_team_role_sees_only_its_sections(ws, client):
    _, people = ws
    sales, marketing, product = people["sales"], people["marketing"], people["product"]
    # Sales: works opportunities, can read launches and market watch, not PRDs.
    assert client.get("/api/sales", headers=_h(sales)).status_code == 200
    assert client.get("/api/competitors", headers=_h(sales)).status_code == 200
    assert client.get("/api/prd", headers=_h(sales)).status_code == 403
    assert client.post("/api/sales/deals", headers=_h(sales), json={"company": "Acme", "use_case": "Collections QA"}).status_code == 200
    # Marketing: no Sales at all.
    assert client.get("/api/sales", headers=_h(marketing)).status_code == 403
    assert client.get("/api/competitors", headers=_h(marketing)).status_code == 200
    # Product: reads Launches but cannot change them (view), no Sales.
    assert client.get("/api/sales/deals", headers=_h(product)).status_code == 403
    blocked = client.post("/api/marketing/features", headers=_h(product), json={"name": "X"})
    assert blocked.status_code == 403 and "view" in blocked.json()["detail"]
    me = client.get("/api/me", headers=_h(sales)).json()
    assert me["role_label"] == "Sales" and me["access"]["sales.opportunities"] == "edit" and me["access"]["product.prds"] == "none"
    assert "sales.manage" in me["permissions"] and "marketing.manage" not in me["permissions"]


def test_custom_roles_are_created_assigned_and_protected(ws, client):
    _, people = ws
    owner, admin, member = people["owner"], people["admin"], people["member"]
    body = {"name": "Sales manager", "description": "Runs the pipeline", "access": {"sales.opportunities": "manage", "knowledge.notes": "edit"}}
    assert client.post("/api/roles", headers=_h(member), json=body).status_code == 403
    assert client.post("/api/roles", headers=_h(admin), json={**body, "name": "Sales"}).status_code == 422  # built-in name
    assert client.post("/api/roles", headers=_h(admin), json={**body, "access": {"sales.opportunities": "none"}}).status_code == 422
    assert client.post("/api/roles", headers=_h(admin), json={**body, "access": {"sales.secret": "edit"}}).status_code == 422
    role = client.post("/api/roles", headers=_h(admin), json=body).json()
    assert role["key"].startswith("custom:") and role["access"]["marketing.launches"] == "none"
    assert client.post("/api/roles", headers=_h(admin), json=body).status_code == 409  # same name

    # Admins give any role but owner, admin included.
    target = _member_id(client, owner, member.email)
    assert client.patch(f"/api/members/{target}", headers=_h(admin), json={"role": "admin"}).status_code == 200
    assert client.patch(f"/api/members/{target}", headers=_h(admin), json={"role": role["key"]}).status_code == 200
    me = client.get("/api/me", headers=_h(member)).json()
    assert me["role_label"] == "Sales manager" and "sales.admin" in me["permissions"]
    assert client.get("/api/competitors", headers=_h(member)).status_code == 403  # no Marketing in this role
    assert client.put("/api/sales/settings", headers=_h(member), json={"pipeline_id": "", "stage_ids": []}).status_code != 403

    # Editing the role changes its holders' access on their next request.
    narrower = {**body, "access": {"sales.opportunities": "view"}}
    assert client.put(f"/api/roles/{role['key'].split(':')[1]}", headers=_h(admin), json=narrower).status_code == 200
    assert client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme", "use_case": "Collections QA"}).status_code == 403

    # A role somebody holds cannot be deleted.
    role_id = role["key"].split(":")[1]
    held = client.delete(f"/api/roles/{role_id}", headers=_h(admin))
    assert held.status_code == 409 and "1 member" in held.json()["detail"]
    client.patch(f"/api/members/{target}", headers=_h(admin), json={"role": "member"})
    assert client.delete(f"/api/roles/{role_id}", headers=_h(admin)).json() == {"deleted": True}
    listed = client.get("/api/roles", headers=_h(member)).json()
    assert [r["key"] for r in listed["roles"]][:6] == ["owner", "admin", "sales", "marketing", "product", "member"]
    assert listed["can_manage"] is False and listed["catalogue"][0]["id"] == "sales"


def test_invitations_need_a_role_and_admins_invite_admins_too(ws, client, monkeypatch):
    from app import invitations

    monkeypatch.setattr(invitations, "send_invite", lambda *a, **k: True)
    _, people = ws
    owner, admin = people["owner"], people["admin"]
    assert client.post("/api/members/invite", headers=_h(admin), json={"email": "new@acme.example"}).status_code == 422
    assert client.post("/api/members/invite", headers=_h(admin), json={"email": "new@acme.example", "role": "wizard"}).status_code == 422
    assert client.post("/api/members/invite", headers=_h(admin), json={"email": "lead@acme.example", "role": "admin"}).status_code == 200
    assert client.post("/api/members/invite", headers=_h(admin), json={"email": "top@acme.example", "role": "owner"}).status_code == 422
    made = client.post("/api/members/invite", headers=_h(admin), json={"email": "new@acme.example", "role": "marketing"})
    assert made.status_code == 200 and made.json()["invitation"]["role"] == "marketing"
    assert client.post("/api/members/invite", headers=_h(owner), json={"email": "boss@acme.example", "role": "admin"}).status_code == 200


def test_section_managers_set_their_sections_integrations(ws, client):
    _, people = ws
    owner, sales, member = people["owner"], people["sales"], people["member"]
    role = client.post("/api/roles", headers=_h(owner), json={"name": "Sales lead", "access": {"sales.opportunities": "manage"}}).json()
    client.patch(f"/api/members/{_member_id(client, owner, member.email)}", headers=_h(owner), json={"role": role["key"]})
    body = {"values": {"access_token": "pat-na1-test"}, "test": False}
    assert client.put("/api/connections/hubspot", headers=_h(sales), json=body).status_code == 403  # edit is not manage
    assert client.put("/api/connections/hubspot", headers=_h(member), json=body).status_code == 200
    assert client.put("/api/connections/cartesia", headers=_h(member), json={"values": {"api_key": "k"}, "test": False}).status_code == 403
    providers = {p["id"]: p for p in client.get("/api/connections", headers=_h(member)).json()["providers"]}
    assert providers["hubspot"]["can_edit"] and not providers["llm"]["can_edit"] and providers["fireflies"]["can_edit"]


# One read endpoint per module: a role without the module gets 403 there, an owner never does.
MODULE_PROBES = {
    "sales.opportunities": "/api/sales", "marketing.launches": "/api/marketing", "marketing.releases": "/api/releases",
    "marketing.avatar_videos": "/api/avatar-videos/avatars", "marketing.market_watch": "/api/competitors", "product.briefing": "/api/standup/latest",
    "product.jira": "/api/jira/schemas", "product.cliq": "/api/messages", "product.codebase": "/api/codebase/status",
    "product.prototypes": "/api/prototypes", "product.prds": "/api/prd", "product.roadmap": "/api/roadmap", "knowledge.notes": "/api/notes",
}


def test_every_module_is_gated(ws, client):
    _, people = ws
    owner, member = people["owner"], people["member"]
    assert set(MODULE_PROBES) == set(access.MODULES)
    role = client.post("/api/roles", headers=_h(owner), json={"name": "Notes only", "access": {"knowledge.notes": "view"}}).json()
    client.patch(f"/api/members/{_member_id(client, owner, member.email)}", headers=_h(owner), json={"role": role["key"]})
    for module, path in MODULE_PROBES.items():
        status = client.get(path, headers=_h(member)).status_code
        assert (status != 403) if module == "knowledge.notes" else (status == 403), (module, path, status)
        assert client.get(path, headers=_h(owner)).status_code != 403, (module, path)


def test_roles_of_another_workspace_cannot_be_touched(ws, client):
    _, people = ws
    role = client.post("/api/roles", headers=_h(people["owner"]), json={"name": "Ours", "access": {"knowledge.notes": "view"}}).json()
    rid = role["key"].split(":")[1]
    other = signed_in(f"other-{uuid.uuid4().hex[:6]}", "owner")
    body = {"name": "Hijacked", "access": {"sales.opportunities": "manage"}}
    assert client.put(f"/api/roles/{rid}", headers=_h(other), json=body).status_code == 404
    assert client.delete(f"/api/roles/{rid}", headers=_h(other)).status_code == 404
    # Nor assigned there: the key names a role of another workspace.
    member = signed_in(other.slug, "member")
    mid = _member_id(client, other, member.email)
    assert client.patch(f"/api/members/{mid}", headers=_h(other), json={"role": role["key"]}).status_code == 422


def test_refresh_needs_the_sections_module_and_invites_say_the_role(ws, client):
    _, people = ws
    assert client.post("/api/refresh/jira", headers=_h(people["sales"])).status_code == 403
    assert client.get("/api/members", headers=_h(people["sales"])).json()["can_invite"] is False
