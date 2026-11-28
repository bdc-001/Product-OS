"""Sign-in and roles at the API edge (AUTH_MODE=native). Also the shared helpers other test files import:
the `native` fixture, `client`, `signed_in(...)` (a member with a live session in a workspace) and
`_headers(...)` (what the browser sends through the web proxy)."""

import uuid
from dataclasses import dataclass

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth, context, native_auth as na, rate_limit
from app.config import settings
from app.database import SessionLocal
from app.models import Membership, User, Workspace
from app.services import bark
from app.workspaces import create_workspace, ensure_membership

CSRF = {"X-Requested-With": "productos"}


@pytest.fixture
def native(monkeypatch):
    monkeypatch.setattr(settings._base, "auth_mode", "native")
    monkeypatch.setattr(settings._base, "auth_cookie_secure", False)  # TestClient talks plain http
    monkeypatch.setattr(settings._base, "auth_token_secrets", "t1:" + "s" * 48)
    monkeypatch.setattr(settings._base, "bark_url", "")
    monkeypatch.setattr(settings._base, "redis_url", "")
    monkeypatch.setattr(settings._base, "public_app_url", "https://loop.example")
    rate_limit.reset_memory()
    bark.OUTBOX.clear()


@pytest.fixture
def client():
    from app.main import app

    with context.system():
        yield TestClient(app)


@dataclass
class Signed:
    """A signed-in member: their access token names a session that entered `slug`."""

    user_id: int
    email: str
    slug: str
    workspace_id: int
    token: str
    session_id: str


def signed_in(slug: str | None = None, role: str = "member", *, email: str | None = None, name: str = "Test Person",
              enter: bool = True) -> Signed:
    """A user (new, or found by email) who is `role` in workspace `slug` (created when missing), with a live
    session that entered it (`enter=False`: signed in, no workspace yet)."""
    slug = (slug or f"acme-{uuid.uuid4().hex[:8]}").lower()
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            ws = db.query(Workspace).filter(Workspace.slug == slug).one_or_none()
            if ws is None:
                ws = create_workspace(db, slug.replace("-", " ").title(), slug=slug)
            address = (email or f"u{uuid.uuid4().hex[:8]}@acme.example").lower()
            user = na.user_by_email(db, address)
            if user is None:
                user = User(email=address, name=name, email_verified_at=na.now(), auth_method="password")
                db.add(user)
                db.flush()
            if role:
                ensure_membership(db, user, ws, role, authoritative=True)
            issued = na.create_session(db, user)
            issued.session.workspace_id = ws.id if enter else None
            db.commit()
            token = na.issue_access(user.id, issued.session.id, issued.session.workspace_id)
            return Signed(user.id, user.email, ws.slug, ws.id, token, issued.session.id)
    finally:
        db.close()


def _headers(who: "Signed | str", workspace: str = "") -> dict:
    """The access token (as a Bearer header), the CSRF header, and the page's workspace when given."""
    value = who.token if isinstance(who, Signed) else who
    out = {"Authorization": f"Bearer {value}", **CSRF}
    if workspace:
        out["X-Expected-Workspace"] = workspace
    return out


def test_api_requires_a_session(native, client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/connections").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    assert client.get("/api/healthz").status_code == 200


def test_without_an_entered_workspace_the_api_asks_to_enter_one(native, client):
    who = signed_in(role="member", name="Priya Shah", enter=False)
    response = client.get("/api/me", headers=_headers(who))
    assert response.status_code == 403 and response.json()["detail"] == auth.WORKSPACE_REQUIRED
    session = client.get("/api/session", headers=_headers(who)).json()
    assert session["user"]["name"] == "Priya Shah" and session["auth_mode"] == "native"


def test_changes_need_the_csrf_header(native, client):
    who = signed_in(role="admin")
    headers = {"Authorization": f"Bearer {who.token}"}
    assert client.get("/api/me", headers=headers).status_code == 200                 # reads need no header
    payload = {"values": {"api_key": "tok-123"}, "test": False}
    assert client.put("/api/connections/cartesia", headers=headers, json=payload).status_code == 403
    assert client.put("/api/connections/cartesia", headers=_headers(who), json=payload).status_code == 200


def test_members_cannot_manage_connections_but_admins_can(native, client):
    slug = f"acme-{uuid.uuid4().hex[:6]}"
    owner = signed_in(slug, "owner")
    admin = signed_in(slug, "admin")
    member = signed_in(slug, "member")
    first = client.get("/api/me", headers=_headers(owner)).json()
    assert first["role"] == "owner" and first["workspace"]["slug"] == slug
    assert client.get("/api/me", headers=_headers(admin)).json()["role"] == "admin"
    assert client.get("/api/me", headers=_headers(member)).json()["role"] == "member"

    # Shared connections: only admins change them; members see configuration and redacted hints only.
    payload = {"values": {"api_key": "tok-123", "avatar_accent": "british"}, "test": False}
    denied = client.put("/api/connections/cartesia", headers=_headers(member), json=payload)
    assert denied.status_code == 403
    saved = client.put("/api/connections/cartesia", headers=_headers(admin), json=payload)
    assert saved.status_code == 200 and "tok-123" not in saved.text
    member_view = client.get("/api/connections", headers=_headers(member)).json()
    cartesia = next(p for p in member_view["providers"] if p["id"] == "cartesia")
    assert member_view["can_edit"] is False and cartesia["can_edit"] is False
    assert cartesia["connections"][0]["config"]["avatar_accent"] == "british"
    assert "tok-123" not in str(member_view) and cartesia["connections"][0]["secrets"]["api_key"]["set"] is True

    # Personal connections (Jira): every member connects their own, and nobody else sees it.
    jira = {"values": {"base_url": "https://acme.atlassian.net", "email": "pm@acme.com", "api_token": "tok-456"}, "test": False}
    mine = client.put("/api/connections/jira", headers=_headers(member), json=jira)
    assert mine.status_code == 200 and mine.json()["connection"]["personal"] is True and "tok-456" not in mine.text
    member_jira = next(p for p in client.get("/api/connections", headers=_headers(member)).json()["providers"] if p["id"] == "jira")
    assert member_jira["can_edit"] is True and member_jira["connections"][0]["connected"] is True
    admin_jira = next(p for p in client.get("/api/connections", headers=_headers(admin)).json()["providers"] if p["id"] == "jira")
    assert admin_jira["connections"][0]["connected"] is False  # the member's Jira is not the admin's


def test_cannot_open_a_workspace_you_do_not_belong_to(native, client):
    with context.system():
        db = SessionLocal()
        try:
            other = Workspace(slug=f"private-{uuid.uuid4().hex[:6]}", name="Private", data_key="", profile={})
            db.add(other)
            db.commit()
            slug = other.slug
        finally:
            db.close()
    who = signed_in(role="member")
    assert client.get("/api/me", headers=_headers(who, workspace=slug)).status_code == 409
    assert client.post("/api/workspaces/enter", json={"workspace": slug}, headers=_headers(who)).status_code == 404


def test_a_removed_member_loses_access_on_the_next_request(native, client):
    who = signed_in(role="member")
    assert client.get("/api/me", headers=_headers(who)).status_code == 200
    with context.system():
        db = SessionLocal()
        try:
            db.query(Membership).filter(Membership.user_id == who.user_id, Membership.workspace_id == who.workspace_id).delete()
            db.commit()
        finally:
            db.close()
    assert client.get("/api/me", headers=_headers(who)).status_code == 403


def test_role_ladder():
    member = auth.Principal(1, "m@x", "M", 1, "ws", "member")
    with pytest.raises(HTTPException) as denied:
        auth.require_role("admin")(member)
    assert denied.value.status_code == 403
    assert auth.require_role("member")(member) is member
    owner = auth.Principal(1, "o@x", "O", 1, "ws", "owner")
    assert auth.require_role("admin")(owner) is owner
