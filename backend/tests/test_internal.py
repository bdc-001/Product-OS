"""The internal workspace: support access with the internal role, the console, workspace creation and
the read-only DB console."""

import uuid

import pytest

from app import context
from app.api.routers import session as session_router
from app.config import settings
from app.database import SessionLocal
from app.models import AuditEvent, DbQueryLog, Workspace
from app.services import db_console
from app.services import bark
from tests.test_auth import CSRF, _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _expect(value, slug):
    return {**_headers(value), "X-Expected-Workspace": slug}


@pytest.fixture
def setup(native, client, monkeypatch):
    """An internal workspace (unique address per test) with an owner and a member, and a customer workspace."""
    internal = f"internal-{uuid.uuid4().hex[:6]}"
    monkeypatch.setattr(settings._base, "internal_workspace_slug", internal)
    owner = signed_in(internal, "owner")
    staff = {"owner": owner, "member": signed_in(internal, "member")}
    for who in staff.values():
        assert client.get("/api/me", headers=_headers(who)).status_code == 200
    customer_owner = signed_in(f"cust-{uuid.uuid4().hex[:6]}", "owner")
    return {"internal": internal, "staff": staff, "customer": customer_owner.slug, "customer_owner": customer_owner}


def _audit(slug, action):
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            ws = db.query(Workspace).filter(Workspace.slug == slug).one()
            return db.query(AuditEvent).filter(AuditEvent.workspace_id == ws.id, AuditEvent.action == action).all()
        finally:
            db.close()


def test_internal_admins_open_any_workspace_and_the_customer_sees_it(setup, client):
    """AC-4628: support access is for internal owners and admins only, and both audit logs record the visit."""
    owner, member = setup["staff"]["owner"], setup["staff"]["member"]
    me = client.get("/api/me", headers=_expect(owner, setup["customer"])).json()
    assert me["workspace"]["slug"] == setup["customer"] and me["role"] == "owner" and me["support"] is True and me["internal"] == []
    assert client.get("/api/me", headers=_expect(member, setup["customer"])).status_code == 409   # an internal member is refused
    client.get("/api/me", headers=_expect(owner, setup["customer"]))  # again: still one audit row
    assert [e.target for e in _audit(setup["internal"], "support.access")] == [setup["customer"]]
    seen = _audit(setup["customer"], "support.access")
    assert len(seen) == 1 and seen[0].actor == owner.email      # the customer sees who opened it


def test_customers_cannot_open_other_workspaces(setup, client):
    other = client.get("/api/me", headers=_expect(setup["customer_owner"], setup["internal"]))
    assert other.status_code == 409


def test_console_only_inside_the_internal_workspace_and_by_role(setup, client):
    owner, member = setup["staff"]["owner"], setup["staff"]["member"]
    overview = client.get("/api/internal/overview", headers=_headers(owner))
    assert overview.status_code == 200
    assert any(w["slug"] == setup["customer"] for w in overview.json()["workspaces"])
    assert client.get("/api/internal/users", headers=_headers(member)).status_code == 200
    assert client.get("/api/internal/overview", headers=_expect(owner, setup["customer"])).status_code == 404  # not during support
    assert client.get("/api/internal/overview", headers=_headers(setup["customer_owner"])).status_code == 404
    body = {"name": "Acme", "slug": f"acme-{uuid.uuid4().hex[:6]}", "owner_email": "boss@acme.test"}
    assert client.post("/api/internal/workspaces", headers=_headers(member), json=body).status_code == 403
    assert client.get("/api/internal/db", headers=_headers(member)).status_code == 403
    assert bark.OUTBOX == []  # nothing was created or sent


def test_a_created_workspace_belongs_to_its_invited_owner(setup, client):
    slug = f"acme-{uuid.uuid4().hex[:6]}"
    created = client.post("/api/internal/workspaces", headers=_headers(setup["staff"]["owner"]),
                          json={"name": "Acme Lending", "slug": slug, "owner_email": "Boss@Acme.test"})
    assert created.status_code == 200 and created.json()["slug"] == slug
    assert client.post("/api/internal/workspaces", headers=_headers(setup["staff"]["owner"]),
                       json={"name": "Again", "slug": slug, "owner_email": "x@acme.test"}).status_code == 409
    (mail,) = [m for m in bark.OUTBOX if m["to"] == "boss@acme.test"]
    assert mail["template"] == "productos-invite" and mail["data"]["role"] == "owner"
    raw = mail["data"]["invite_link"].split("token=", 1)[1]
    accepted = client.post("/api/auth/invitations/accept", headers=CSRF, json={"token": raw, "password": "a long new passphrase", "name": "Boss"})
    assert accepted.status_code == 200 and accepted.json()["slug"] == slug
    assert client.get("/api/me").json()["role"] == "owner"  # the cookies of the accepted invitation
    assert any(e.target == slug for e in _audit(setup["internal"], "workspace.created"))


def test_enter_never_opens_a_workspace_the_user_is_not_a_member_of(setup, client):
    """AC-4628: Enter opens only the user's own workspaces, internal staff included (support goes through the console)."""
    for role in ("member", "owner"):
        staff = signed_in(setup["internal"], role, email=setup["staff"][role].email, enter=False)
        response = client.post("/api/workspaces/enter", headers=_headers(staff), json={"workspace": setup["customer"]})
        assert response.status_code == 404
        assert client.post("/api/workspaces/enter", headers=_headers(staff), json={"workspace": setup["internal"]}).status_code == 200


def test_db_console_is_off_without_a_readonly_login_and_logs_every_attempt(setup, client, monkeypatch):
    owner = setup["staff"]["owner"]
    monkeypatch.setattr(settings._base, "readonly_database_url", "")
    assert client.post("/api/internal/db/query", headers=_headers(owner), json={"sql": "select 1"}).status_code == 503
    monkeypatch.setattr(settings._base, "readonly_database_url", "sqlite:///never-used.db")
    blocked = client.post("/api/internal/db/query", headers=_headers(owner), json={"sql": "delete from users"})
    assert blocked.status_code == 422 and "SELECT" in blocked.json()["detail"]
    secret = client.post("/api/internal/db/query", headers=_headers(owner), json={"sql": "select data_key from workspaces"})
    assert secret.status_code == 422
    not_pg = client.post("/api/internal/db/query", headers=_headers(owner), json={"sql": "select 1"})
    assert not_pg.status_code == 422 and "Postgres" in not_pg.json()["detail"]
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            assert [r.status for r in db.query(DbQueryLog).order_by(DbQueryLog.id.desc()).limit(3)] == ["blocked"] * 3
        finally:
            db.close()


@pytest.mark.parametrize("sql", [
    "select 1; drop table users", "select * into copy_of from users", "select pg_sleep(10)", "select \"data_key\" from workspaces",
    "update users set name = 'x'", "select 1 -- sneaky", "explain analyze select 1", "select * from users for update",
    "select set_config('role', 'postgres', false)", "with x as (delete from users returning *) select * from x",
])
def test_validator_refuses_writes_and_secrets(sql):
    with pytest.raises(db_console.Refused):
        db_console.validate(sql)


def test_validator_allows_plain_reads():
    for sql in ("select id, slug from workspaces;", "with a as (select 1 as n) select n from a",
                "select 'drop table x' as text_is_fine", "select dev_load, updated_at from standups"):
        assert db_console.validate(sql)


def test_internal_admins_block_more_signup_domains(setup, client):
    """AC-4621: extra blocked domains are config in the internal console (no deploy); sign-up refuses them at once."""
    from app import email_domains

    owner, member = setup["staff"]["owner"], setup["staff"]["member"]
    domain = f"freemail{uuid.uuid4().hex[:6]}.example"
    try:
        rules = client.get("/api/internal/signup-rules", headers=_headers(member))
        assert rules.status_code == 200 and "gmail.com" in rules.json()["personal"] and "mailinator.com" in rules.json()["disposable"]
        assert client.put("/api/internal/signup-rules", headers=_headers(member), json={"domains": [domain]}).status_code == 403
        assert client.post("/api/auth/signup", headers=CSRF, json={"email": f"a@{domain}"}).status_code == 200

        saved = client.put("/api/internal/signup-rules", headers=_headers(owner), json={"domains": [f"@{domain.upper()}", "gmail.com"]})
        assert saved.status_code == 200 and saved.json()["extra"] == [domain]          # cleaned; built-ins not stored twice
        refused = client.post("/api/auth/signup", headers=CSRF, json={"email": f"a@team.{domain}"})
        assert refused.status_code == 400 and "work email" in refused.json()["detail"]
        assert client.put("/api/internal/signup-rules", headers=_headers(owner), json={"domains": ["not a domain"]}).status_code == 422
        (event,) = _audit(setup["internal"], "platform.blocked_email_domains")
        assert event.detail == {"added": [domain], "removed": []} and event.actor == owner.email
        assert client.get("/api/internal/signup-rules", headers=_expect(owner, setup["customer"])).status_code == 404  # not during support
    finally:
        client.put("/api/internal/signup-rules", headers=_headers(owner), json={"domains": []})
        email_domains.forget()
    assert client.post("/api/auth/signup", headers=CSRF, json={"email": f"b@{domain}"}).status_code == 200


def test_support_access_never_leaves_the_workspace(setup, client):
    """Leave during support access would end the staff member's own membership there (if any): refused."""
    response = client.post("/api/members/leave", headers=_expect(setup["staff"]["owner"], setup["customer"]))
    assert response.status_code == 400 and "support" in response.json()["detail"]


def test_the_console_shows_the_signup_answers(setup, client):
    """AC-4622: the "About you" answers appear, as labels, in the internal console's Workspaces table."""
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            ws = db.query(Workspace).filter(Workspace.slug == setup["customer"]).one()
            ws.signup_profile = {"role": "product_marketing", "company_size": "11-50", "reasons": ["release_notes", "exploring"]}
            db.commit()
        finally:
            db.close()
    rows = client.get("/api/internal/overview", headers=_headers(setup["staff"]["owner"])).json()["workspaces"]
    (row,) = [r for r in rows if r["slug"] == setup["customer"]]
    assert row["signup"] == {"role": "Product marketing", "company_size": "11–50", "reasons": ["Release notes without manual writing", "Just exploring"]}
