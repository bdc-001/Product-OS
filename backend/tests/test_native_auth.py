"""Our own sign-in (AUTH_MODE=native, AC-4587): passwords, sessions in httpOnly cookies, refresh rotation,
logout, password reset, the workspace chosen on /enter, CSRF and rate limits."""

import uuid
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app import context, native_auth as na, rate_limit
from app.config import settings
from app.database import SessionLocal
from app.models import AuthSession, User
from app.services import bark
from app.workspaces import create_workspace, ensure_membership

CSRF = {"X-Requested-With": "productos"}
PASSWORD = "correct horse battery"


@pytest.fixture
def native(monkeypatch):
    monkeypatch.setattr(settings._base, "auth_mode", "native")
    monkeypatch.setattr(settings._base, "auth_cookie_secure", False)  # TestClient talks plain http
    monkeypatch.setattr(settings._base, "auth_token_secrets", "t1:" + "s" * 48)
    monkeypatch.setattr(settings._base, "bark_url", "")
    monkeypatch.setattr(settings._base, "redis_url", "")
    monkeypatch.setattr(settings._base, "public_app_url", "https://loop.example")
    monkeypatch.setattr(settings._base, "sso_only_domains", "staff.example")  # the operator's own domain: SSO only
    rate_limit.reset_memory()
    bark.OUTBOX.clear()
    from app.main import app

    with context.use(None), context.system():
        yield TestClient(app)


def _user(*, verified=True, password=PASSWORD, role="member", domain="acme.example"):
    """A user with a password and a membership in a new workspace."""
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            email = f"u{uuid.uuid4().hex[:8]}@{domain}"
            user = User(email=email, name="Test User", password_hash=na.hash_password(password) if password else "",
                        email_verified_at=na.now() if verified else None, auth_method="password")
            db.add(user)
            db.flush()
            ws = create_workspace(db, f"Acme {uuid.uuid4().hex[:6]}", slug=f"acme-{uuid.uuid4().hex[:8]}")
            ensure_membership(db, user, ws, role)
            db.commit()
            return email, ws.slug
    finally:
        db.close()


def _login(client, email, password=PASSWORD, **headers):
    return client.post("/api/auth/login", json={"email": email, "password": password}, headers={**CSRF, **headers})


def _enter(client, slug):
    return client.post("/api/workspaces/enter", json={"workspace": slug}, headers=CSRF)


# Sign-in


def test_login_sets_httponly_cookies_and_the_workspace_comes_from_enter(native):
    email, slug = _user()
    response = _login(native, email)
    assert response.status_code == 200 and response.json()["user"]["email"] == email
    cookies = {c.split("=", 1)[0]: c for c in response.headers.get_list("set-cookie")}
    assert "HttpOnly" in cookies[na.ACCESS_COOKIE] and "samesite=lax" in cookies[na.ACCESS_COOKIE].lower()
    assert f"Path={na.REFRESH_COOKIE_PATH}" in cookies[na.REFRESH_COOKIE] and "samesite=strict" in cookies[na.REFRESH_COOKIE].lower()
    assert native.get("/api/session").json()["user"]["email"] == email          # signed in, no workspace yet
    assert native.get("/api/me").status_code == 403                             # enter a workspace first
    assert _enter(native, slug).json()["slug"] == slug
    assert native.get("/api/me", headers={"X-Expected-Workspace": slug}).status_code == 200
    assert native.get("/api/me", headers={"X-Expected-Workspace": "another-one"}).status_code == 409


def test_wrong_password_and_unknown_email_give_the_same_answer(native):
    email, _ = _user()
    wrong = _login(native, email, "not the password at all")
    unknown = _login(native, f"nobody{uuid.uuid4().hex[:6]}@acme.example")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"] == na.INVALID_CREDENTIALS


def test_ten_failures_lock_the_email_for_fifteen_minutes(native):
    email, _ = _user()
    for _ in range(rate_limit.LOCK_AFTER):
        rate_limit.record_failure(email)
    locked = _login(native, email)  # even the right password waits
    assert locked.status_code == 429 and "15 minutes" in locked.json()["detail"]


def test_five_tries_a_minute_per_email(native):
    email, _ = _user()
    codes = [_login(native, email, "wrong password!!").status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_sso_only_domain_emails_must_use_sso(native):
    response = _login(native, "someone@staff.example")
    assert response.status_code == 400 and response.json()["detail"] == na.SSO_ONLY
    # A personal email is not SSO-only any more (AC-4621): without an account it is just a wrong sign-in.
    assert _login(native, f"x{uuid.uuid4().hex[:6]}@gmail.com").status_code == 401


def test_requests_without_the_csrf_header_are_refused(native):
    email, slug = _user()
    assert native.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 403
    _login(native, email)
    _enter(native, slug)
    # A signed-in change request without the header is refused too (a cross-site form cannot add it).
    assert native.post("/api/members/leave", headers={"X-Expected-Workspace": slug}).status_code == 403


def test_an_unverified_email_gets_a_new_link_instead_of_a_session(native):
    email, _ = _user(verified=False)
    response = _login(native, email)
    assert response.status_code == 403 and "Confirm your email" in response.json()["detail"]
    assert na.ACCESS_COOKIE not in response.cookies
    sent = bark.OUTBOX[-1]
    assert sent["to"] == email and sent["template"] == "productos-verify-email"
    assert sent["data"]["verify_link"].startswith("https://loop.example/verify-email?token=")
    assert sent["data"]["first_name"] == "Test" and sent["data"]["expiry_hours"] == 24


# Refresh and logout


def test_refresh_rotates_and_a_replayed_token_ends_the_session(native):
    email, _ = _user()
    first = _login(native, email).cookies[na.REFRESH_COOKIE]
    rotated = native.post("/api/auth/refresh", headers=CSRF)
    assert rotated.status_code == 200
    second = rotated.cookies[na.REFRESH_COOKIE]
    assert second != first
    _age_sessions(email, seconds=60)  # past the parallel-tab grace
    # Clear the jar each time: a second cookie of the same name (other domain) would also be sent, and the server
    # could read the valid one instead of the copy under test.
    _use_refresh(native, first)  # a stolen copy of the old token
    assert native.post("/api/auth/refresh", headers=CSRF).status_code == 401
    _use_refresh(native, second)  # the session is gone for everyone
    assert native.post("/api/auth/refresh", headers=CSRF).status_code == 401


def _age_sessions(email, *, seconds):
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            user = na.user_by_email(db, email)
            for row in db.query(AuthSession).filter(AuthSession.user_id == user.id):
                row.last_used_at = row.last_used_at - timedelta(seconds=seconds)
            db.commit()
    finally:
        db.close()


def _use_refresh(client, token):
    client.cookies.clear()
    client.cookies.set(na.REFRESH_COOKIE, token, path=na.REFRESH_COOKIE_PATH)


def _refresh(client):
    response = client.post("/api/auth/refresh", headers=CSRF)
    return response.status_code, response.cookies.get(na.REFRESH_COOKIE)


def test_two_tabs_refreshing_together_keep_the_session(native):
    """Tab B (or a retry after a lost answer) sends the old refresh token right after tab A's rotation: it gets
    the same new token A got, so whichever answer the browser keeps, the session stays alive."""
    email, _ = _user()
    first = _login(native, email).cookies[na.REFRESH_COOKIE]
    _use_refresh(native, first)
    status, second = _refresh(native)
    assert status == 200 and second not in {None, first}
    _use_refresh(native, first)                                        # tab B, a moment later
    assert _refresh(native) == (200, second)
    _use_refresh(native, second)
    status, third = _refresh(native)
    assert status == 200 and third not in {None, first, second}
    _use_refresh(native, first)                                        # two steps behind: refused, nothing changes
    status, _ = _refresh(native)
    assert status == 401
    _use_refresh(native, second)                                       # one step behind: the current token again
    assert _refresh(native) == (200, third)


def test_a_refresh_answer_lost_on_the_way_does_not_sign_the_person_out(native):
    email, _ = _user()
    first = _login(native, email).cookies[na.REFRESH_COOKIE]
    _use_refresh(native, first)
    assert _refresh(native)[0] == 200          # the answer never reaches the browser
    _use_refresh(native, first)
    assert _refresh(native)[0] == 200


def test_logout_ends_the_session(native):
    email, slug = _user()
    _login(native, email)
    _enter(native, slug)
    access = native.cookies.get(na.ACCESS_COOKIE)
    assert native.post("/api/auth/logout", headers=CSRF).status_code == 200
    # Even a copy of the access token no longer works: its session is ended.
    native.cookies.set(na.ACCESS_COOKIE, access)
    assert native.get("/api/me", headers={"X-Expected-Workspace": slug}).status_code == 401


def test_idle_and_absolute_limits(native):
    stamp = na.now()
    row = AuthSession(id="x", user_id=1, refresh_hash="h", created_at=stamp, last_used_at=stamp,
                      expires_at=stamp + na.REFRESH_TTL, absolute_expires_at=stamp + na.ABSOLUTE_TTL)
    assert na.IDLE_TTL == timedelta(hours=4)
    assert na.session_active(row)
    assert na.session_active(row, stamp + timedelta(hours=3, minutes=59))                # used within 4 hours
    assert not na.session_active(row, stamp + na.IDLE_TTL + timedelta(minutes=1))       # 4 hours idle
    row.last_used_at = stamp + na.ABSOLUTE_TTL
    assert not na.session_active(row, stamp + na.ABSOLUTE_TTL + timedelta(seconds=1))    # 30 days at most


def test_access_tokens_are_checked_strictly():
    token = na.issue_access(1, "sid", 2)
    assert na.verify_access(token)["ws"] == 2
    _, secret = na._secrets()[0]
    for bad in (
        jwt.encode({"sub": "1", "sid": "s", "typ": "refresh", "iss": na.ISSUER, "aud": na.AUDIENCE, "iat": na.now(),
                    "exp": na.now() + timedelta(minutes=5)}, secret, algorithm="HS256", headers={"kid": na._secrets()[0][0]}),
        jwt.encode({"sub": "1", "sid": "s", "typ": "access", "iss": na.ISSUER, "aud": na.AUDIENCE, "iat": na.now(),
                    "exp": na.now() + timedelta(minutes=5)}, "another secret", algorithm="HS256", headers={"kid": na._secrets()[0][0]}),
        token[:-3] + "abc",
    ):
        with pytest.raises(na.AuthFailure):
            na.verify_access(bad)


# Password reset


def test_forgot_password_answers_the_same_and_reset_changes_the_password(native):
    email, slug = _user()
    _login(native, email)
    unknown = native.post("/api/auth/forgot-password", json={"email": f"x{uuid.uuid4().hex[:6]}@acme.example"}, headers=CSRF)
    known = native.post("/api/auth/forgot-password", json={"email": email}, headers=CSRF)
    assert unknown.json() == known.json() and len(bark.OUTBOX) == 1
    link = bark.OUTBOX[-1]["data"]["reset_link"]
    assert bark.OUTBOX[-1]["data"]["expiry_minutes"] == 30
    assert bark.OUTBOX[-1]["template"] == "productos-password-reset" and link.startswith("https://loop.example/reset-password?token=")
    raw = link.split("token=", 1)[1]

    common = native.post("/api/auth/reset-password", json={"token": raw, "password": "qwertyuiop"}, headers=CSRF)
    assert common.status_code == 422 and "common" in common.json()["detail"]
    same = native.post("/api/auth/reset-password", json={"token": raw, "password": PASSWORD}, headers=CSRF)
    assert same.status_code == 422 and "not used" in same.json()["detail"]
    done = native.post("/api/auth/reset-password", json={"token": raw, "password": "a brand new passphrase"}, headers=CSRF)
    assert done.status_code == 200 and bark.OUTBOX[-1]["template"] == "productos-password-changed-notice"
    again = native.post("/api/auth/reset-password", json={"token": raw, "password": "yet another passphrase"}, headers=CSRF)
    assert again.status_code == 400                                          # single use

    # Every earlier session ended; the new password works, the old one does not.
    assert native.post("/api/auth/refresh", headers=CSRF).status_code == 401
    assert _login(native, email).status_code == 401
    assert _login(native, email, "a brand new passphrase").status_code == 200


# Enter workspace and other modes


def test_enter_only_opens_the_users_own_workspaces(native):
    email, slug = _user()
    _other_email, other_slug = _user()
    _login(native, email)
    assert _enter(native, other_slug).status_code == 404
    assert _enter(native, slug).status_code == 200


def test_native_routes_do_not_exist_in_other_modes(monkeypatch):
    monkeypatch.setattr(settings._base, "auth_mode", "local")
    from app.main import app

    with context.use(None), context.system():
        assert TestClient(app).post("/api/auth/login", json={"email": "a@b.co", "password": "x"}, headers=CSRF).status_code == 404


def test_password_rules():
    for bad, why in (("short", "at least"), ("x" * 129, "at most"), ("qwertyuiop", "common"),
                     ("someone@acme.example", "email")):
        with pytest.raises(na.PasswordRejected, match=why):
            na.check_password(bad, "someone@acme.example")
    na.check_password("a long and unusual passphrase", "someone@acme.example")


# Sign-up (step 2)


def _link(field):
    return bark.OUTBOX[-1]["data"][field].split("token=", 1)[1]


def test_signup_refuses_personal_throwaway_and_sso_only_emails(native):
    """AC-4621: only company emails sign up; the server refuses the rest with the work-email message."""
    from app.api.routers.native_auth import PERSONAL_EMAIL

    for email in ("me@gmail.com", "Me@GMAIL.com", "me@mailinator.com", "me@yopmail.com", "me@mail.yahoo.com", "me@proton.me"):
        refused = native.post("/api/auth/signup", json={"email": email}, headers=CSRF)
        assert refused.status_code == 400 and refused.json()["detail"] == PERSONAL_EMAIL, email
    assert native.post("/api/auth/signup", json={"email": "me@staff.example"}, headers=CSRF).status_code == 400
    assert bark.OUTBOX == []                                                  # no link was sent
    assert native.post("/api/auth/signup", json={"email": "me@mygmail.com"}, headers=CSRF).status_code == 200  # not a subdomain


def test_blocked_domains_match_subdomains_but_not_lookalikes():
    from app import email_domains

    assert email_domains.blocked_domain("a@gmail.com") == "gmail.com"
    assert email_domains.blocked_domain("a@eu.mail.yahoo.com") == "yahoo.com"
    assert email_domains.blocked_domain("a@notgmail.com") == ""
    assert email_domains.blocked_domain("a@acme.com") == "" and email_domains.blocked_domain("") == ""


def test_an_invited_personal_email_joins_and_signs_in_with_a_password(native):
    """A personal address may not sign up, but an invited one uses a password like anyone else (the link proves
    the inbox): accept, sign in and forgot password all work."""
    _owner, slug = _signed_in_owner(native)
    guest = f"guest{uuid.uuid4().hex[:6]}@yahoo.com"
    assert _invite(native, slug, guest).status_code == 200
    raw = _link("invite_link")
    visitor = TestClient(native.app)
    info = visitor.get(f"/api/auth/invitations/{raw}").json()
    assert info["sso_only"] is False and info["account_exists"] is False
    joined = visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD, "name": "Guest"}, headers=CSRF)
    assert joined.status_code == 200 and joined.json()["slug"] == slug

    again = TestClient(native.app)
    assert _login(again, guest).status_code == 200
    assert _enter(again, slug).status_code == 200
    again.post("/api/auth/forgot-password", json={"email": guest}, headers=CSRF)
    assert bark.OUTBOX[-1]["to"] == guest and bark.OUTBOX[-1]["template"] == "productos-password-reset"
    # Joining does not let them create a workspace of their own.
    made = again.post("/api/auth/workspaces", json={"workspace_name": "Mine", "workspace_address": f"m-{uuid.uuid4().hex[:6]}"}, headers=CSRF)
    assert made.status_code == 403


ABOUT = {"role": "product_marketing", "company_size": "11-50", "reasons": ["release_notes", "keep_updated"]}


def test_signup_makes_the_account_then_the_workspace_with_its_answers(native):
    """AC-4622: the link sets name and password (signed in, no workspace yet); the workspace and the "About you"
    answers come next; the person is its owner."""
    domain = f"acme{uuid.uuid4().hex[:6]}.example"
    email = f"priya@{domain}"
    sent = native.post("/api/auth/signup", json={"email": email}, headers=CSRF)
    assert sent.status_code == 200 and bark.OUTBOX[-1]["template"] == "productos-verify-email"
    raw = _link("verify_link")
    assert bark.OUTBOX[-1]["data"]["verify_link"].startswith("https://loop.example/sign-up?token=")
    assert native.get(f"/api/auth/signup/{raw}").json() == {"email": email}
    assert native.get("/api/auth/signup/not-a-real-token-123").status_code == 400
    done = native.post("/api/auth/signup/complete", json={"token": raw, "name": "Priya Shah", "password": PASSWORD}, headers=CSRF)
    assert done.status_code == 200 and done.json()["next"] == "/create-workspace"
    assert native.post("/api/auth/signup/complete", json={"token": raw, "name": "x", "password": PASSWORD}, headers=CSRF).status_code == 400
    session = native.get("/api/session").json()
    assert session["workspaces"] == 0 and session["can_create_workspace"] is True   # /enter sends them on to create one

    setup = native.get("/api/auth/workspace-setup").json()
    assert setup["refusal"] == "" and setup["suggested_name"].lower().startswith("acme") and setup["domain_in_use"] is False
    assert [q["id"] for q in setup["questions"]] == ["role", "company_size", "reasons", "heard_from"]
    slug = setup["suggested_address"]
    assert native.get(f"/api/auth/workspace-address?address={slug}").json()["available"] is True
    assert native.get("/api/auth/workspace-address?address=settings").json()["available"] is False   # an app route

    body = {"workspace_name": "Acme", "workspace_address": slug}
    missing = native.post("/api/auth/workspaces", json={**body, "about": {"role": "product_marketing"}}, headers=CSRF)
    assert missing.status_code == 422 and "Company size" in missing.json()["detail"]
    wrong = native.post("/api/auth/workspaces", json={**body, "about": {**ABOUT, "reasons": ["free pizza"]}}, headers=CSRF)
    assert wrong.status_code == 422
    made = native.post("/api/auth/workspaces", json={**body, "about": {**ABOUT, "heard_from": "linkedin", "extra": "x"},
                                                      "timezone": "Europe/Berlin", "locale": "de-DE"}, headers=CSRF)
    assert made.status_code == 200 and made.json()["slug"] == slug
    me = native.get("/api/me", headers={"X-Expected-Workspace": slug}).json()
    assert me["role"] == "owner" and me["user"]["email"] == email
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            from app.models import Workspace

            row = db.query(Workspace).filter(Workspace.slug == slug).one()
            assert (row.timezone, row.market_country) == ("Europe/Berlin", "DE")   # from the browser, never a fixed country
            saved = row.signup_profile
            assert {k: saved[k] for k in ("role", "company_size", "reasons", "heard_from")} == {**ABOUT, "heard_from": "linkedin"}
            assert "extra" not in saved and saved["answered_at"]
    finally:
        db.close()
    # An owner creates no second workspace; the address is now taken and a free one is suggested.
    assert native.post("/api/auth/workspaces", json={"workspace_name": "Two", "workspace_address": slug + "-b", "about": ABOUT},
                       headers=CSRF).status_code == 409
    assert native.get("/api/session").json()["can_create_workspace"] is False
    taken = native.get(f"/api/auth/workspace-address?address={slug}").json()
    assert taken["available"] is False and taken["suggestion"] == f"{slug}-2"

    # A colleague from the same domain sees the soft notice (nothing about which workspace).
    colleague = TestClient(native.app)
    colleague.post("/api/auth/signup", json={"email": f"rahul@{domain}"}, headers=CSRF)
    colleague.post("/api/auth/signup/complete", json={"token": _link("verify_link"), "name": "Rahul", "password": PASSWORD}, headers=CSRF)
    notice = colleague.get("/api/auth/workspace-setup").json()
    assert notice["domain_in_use"] is True and notice["suggested_address"] != slug   # a yes/no, never which workspace
    assert set(notice) == {"email", "user_name", "refusal", "suggested_name", "suggested_address", "domain_in_use", "questions"}


def test_verify_email_confirms_an_existing_account(native):
    email, _ = _user(verified=False)
    _login(native, email)                                     # sends the link
    raw = _link("verify_link")
    assert native.post("/api/auth/verify-email", json={"token": raw}, headers=CSRF).status_code == 200
    assert _login(native, email).status_code == 200
    assert native.post("/api/auth/verify-email", json={"token": raw}, headers=CSRF).status_code == 400


# Invitations (step 2)


def _signed_in_owner(native):
    email, slug = _user(role="owner")
    _login(native, email)
    _enter(native, slug)
    return email, slug


def _invite(native, slug, email, role="member"):
    return native.post("/api/members/invite", json={"email": email, "role": role},
                       headers={**CSRF, "X-Expected-Workspace": slug})


def test_an_invitation_lets_a_new_person_join_with_a_password(native):
    _owner, slug = _signed_in_owner(native)
    guest = f"guest{uuid.uuid4().hex[:6]}@acme.example"
    made = _invite(native, slug, guest)
    assert made.status_code == 200 and bark.OUTBOX[-1]["template"] == "productos-invite"
    assert bark.OUTBOX[-1]["data"]["workspace_name"] and bark.OUTBOX[-1]["data"]["expiry_days"] == 7
    listed = native.get("/api/members", headers={"X-Expected-Workspace": slug}).json()
    assert [i["email"] for i in listed["invitations"]] == [guest]
    raw = _link("invite_link")

    visitor = TestClient(native.app)
    info = visitor.get(f"/api/auth/invitations/{raw}").json()
    assert info["email"] == guest and info["role"] == "member" and info["account_exists"] is False
    joined = visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD, "name": "Rahul"}, headers=CSRF)
    assert joined.status_code == 200 and joined.json()["slug"] == slug
    assert visitor.get("/api/me", headers={"X-Expected-Workspace": slug}).json()["role"] == "member"
    assert visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD}, headers=CSRF).status_code == 400


def test_an_existing_account_joins_with_its_own_password(native):
    _owner, slug = _signed_in_owner(native)
    other_email, _ = _user()
    _invite(native, slug, other_email)
    raw = _link("invite_link")
    visitor = TestClient(native.app)
    assert visitor.get(f"/api/auth/invitations/{raw}").json()["account_exists"] is True
    wrong = visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": "not my password"}, headers=CSRF)
    assert wrong.status_code == 401
    assert visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD}, headers=CSRF).status_code == 200


def test_invitation_rules(native):
    owner, slug = _signed_in_owner(native)
    headers = {**CSRF, "X-Expected-Workspace": slug}
    # The workspace accepts only its own domain: other domains are refused.
    assert native.patch("/api/workspace", json={"allowed_email_domains": ["acme.example"]}, headers=headers).status_code == 200
    assert _invite(native, slug, "someone@other.example").status_code == 422
    assert native.patch("/api/workspace", json={"allowed_email_domains": ["not a domain"]}, headers=headers).status_code == 422
    # Members are already in; an SSO-only domain must join with SSO.
    assert _invite(native, slug, owner).status_code == 422
    native.patch("/api/workspace", json={"allowed_email_domains": []}, headers=headers)
    _invite(native, slug, "staff@staff.example")
    sso_raw = _link("invite_link")
    assert TestClient(native.app).post("/api/auth/invitations/accept", json={"token": sso_raw, "password": PASSWORD},
                                       headers=CSRF).status_code == 400


def test_cancel_and_resend(native):
    _owner, slug = _signed_in_owner(native)
    headers = {**CSRF, "X-Expected-Workspace": slug}
    guest = f"guest{uuid.uuid4().hex[:6]}@acme.example"
    first = _invite(native, slug, guest).json()["id"]
    old_raw = _link("invite_link")
    resent = native.post(f"/api/members/invitations/{first}/resend", headers=headers)
    assert resent.status_code == 200 and _link("invite_link") != old_raw
    assert TestClient(native.app).get(f"/api/auth/invitations/{old_raw}").status_code == 404   # the old link stopped
    new_id = resent.json()["id"]
    assert native.delete(f"/api/members/invitations/{new_id}", headers=headers).status_code == 200
    assert native.get("/api/members", headers={"X-Expected-Workspace": slug}).json()["invitations"] == []


def test_an_admin_invites_admins_and_members_but_never_an_owner(native):
    email, slug = _user(role="admin")
    _login(native, email)
    _enter(native, slug)
    assert _invite(native, slug, f"x{uuid.uuid4().hex[:6]}@acme.example", role="admin").status_code == 200
    assert _invite(native, slug, f"x{uuid.uuid4().hex[:6]}@acme.example", role="owner").status_code == 422
    assert _invite(native, slug, f"x{uuid.uuid4().hex[:6]}@acme.example").status_code == 200


def test_the_internal_console_creates_a_workspace_and_invites_its_owner(native):
    from app.internal import internal_slug
    from app.models import Workspace

    db = SessionLocal()
    try:
        with context.use(None), context.system():
            internal = db.query(Workspace).filter(Workspace.slug == internal_slug()).one_or_none()
            internal = internal or create_workspace(db, "Internal", slug=internal_slug())
            staff = User(email=f"staff{uuid.uuid4().hex[:6]}@acme.example", name="Staff", password_hash=na.hash_password(PASSWORD),
                         email_verified_at=na.now())
            db.add(staff)
            db.flush()
            ensure_membership(db, staff, internal, "admin")
            db.commit()
            staff_email, internal_address = staff.email, internal.slug
    finally:
        db.close()
    _login(native, staff_email)
    _enter(native, internal_address)
    slug = f"cust-{uuid.uuid4().hex[:6]}"
    owner = f"boss{uuid.uuid4().hex[:6]}@customer.example"
    made = native.post("/api/internal/workspaces", json={"name": "Customer", "slug": slug, "owner_email": owner, "marketing_only": True},
                       headers={**CSRF, "X-Expected-Workspace": internal_address})
    assert made.status_code == 200 and made.json()["slug"] == slug
    assert bark.OUTBOX[-1]["to"] == owner and bark.OUTBOX[-1]["data"]["role"] == "owner"
    raw = _link("invite_link")
    visitor = TestClient(native.app)
    assert visitor.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD, "name": "Boss"}, headers=CSRF).status_code == 200
    assert visitor.get("/api/me", headers={"X-Expected-Workspace": slug}).json()["role"] == "owner"


# Google and Microsoft through authn (step 3)


class _Authn:
    """A stand-in for authn: /auth/initiate gives a provider URL, /auth/introspect says who signed in."""

    def __init__(self, monkeypatch, user):
        self.user, self.calls, self.metadata = user, [], None
        self.provider_claims = {"azure_tid": "tenant-unlisted", "azure_oid": f"oid-{uuid.uuid4().hex[:8]}"}
        monkeypatch.setattr(settings._base, "authn_base_url", "https://authn.example")
        monkeypatch.setattr("app.clients.http.post", self.post)

    def post(self, url, json=None, headers=None, timeout=None):
        from types import SimpleNamespace

        self.calls.append((url, json, headers))
        if url.endswith("/auth/initiate"):
            return SimpleNamespace(status_code=200, json=lambda: {"auth_url": "https://accounts.google.example/o/oauth", "state": "x"})
        if url.endswith("/auth/introspect"):
            started = next(body for u, body, _h in reversed(self.calls) if u.endswith("/auth/initiate"))
            metadata = self.metadata if self.metadata is not None else {**started["metadata"], "client_state": started["state"]}
            answer = {"active": True, "user": dict(self.user), "metadata": metadata}
            if self.user.get("provider") == "microsoft":
                answer["provider_claims"] = dict(self.provider_claims)
            return SimpleNamespace(status_code=200, json=lambda: answer)
        raise AssertionError(url)


def _sso(client, provider="google", intent="login", invite=""):
    started = client.post(f"/api/auth/sso/{provider}/start", json={"intent": intent, "invite_token": invite}, headers=CSRF)
    assert started.status_code == 200, started.text
    state = [c for c in started.headers.get_list("set-cookie") if c.startswith("pos_sso=")]
    assert state and "HttpOnly" in state[0]
    sent = client._authn.calls[-1][1]
    return client.post(f"/api/auth/sso/{provider}/exchange", json={"token": "authn.jwt.token.value", "state": sent["state"]}, headers=CSRF)


def _sso_client(native, monkeypatch, email, *, verified=True, subject=None, provider="google"):
    native._authn = _Authn(monkeypatch, {"id": subject or f"{provider}:{uuid.uuid4().hex[:10]}", "email": email, "name": "Sso Person",
                                         "provider": provider, "email_verified": verified})
    return native


def test_sso_start_asks_authn_with_our_return_url(native, monkeypatch):
    client = _sso_client(native, monkeypatch, "x@acme.example")
    client.post("/api/auth/sso/google/start", json={"intent": "login"}, headers=CSRF)
    url, body, headers = client._authn.calls[-1]
    assert url == "https://authn.example/auth/initiate" and not headers  # public authn routes: no key is sent
    assert body["redirect_uri"] == "https://loop.example/api/auth/sso/callback/google" and body["auth_type"] == "public"
    assert native.get("/api/auth/config").json() == {"password": True, "sso": True, "providers": ["google", "microsoft"]}


def test_the_callback_keeps_the_fragment_by_redirecting_to_the_web_page(native):
    redirected = native.get("/api/auth/sso/callback/google", follow_redirects=False)
    assert redirected.status_code == 302 and redirected.headers["location"] == "/sso-callback?provider=google"


def test_sso_signs_in_an_existing_account_and_links_it(native, monkeypatch):
    email, slug = _user()
    client = _sso_client(native, monkeypatch, email, subject="google:12345")
    signed = _sso(client)
    assert signed.status_code == 200 and signed.json()["next"] == "/enter"
    assert _enter(native, slug).status_code == 200
    # Later sign-ins match the Google account by its id, even if its email changed.
    native.cookies.clear()
    client._authn.user["email"] = "renamed@acme.example"
    assert _sso(client).status_code == 200


def test_sso_needs_a_verified_email_and_the_starting_browser(native, monkeypatch):
    email, _ = _user()
    client = _sso_client(native, monkeypatch, email, verified=False)
    unverified = _sso(client)
    assert unverified.status_code == 401 and "verified" in unverified.json()["detail"]
    client._authn.user["email_verified"] = True
    client.post("/api/auth/sso/google/start", json={"intent": "login"}, headers=CSRF)
    other_browser = TestClient(native.app)  # no state cookie: someone else's sign-in link
    assert other_browser.post("/api/auth/sso/google/exchange", json={"token": "authn.jwt.token.value",
                                                                     "state": client._authn.calls[-1][1]["state"]},
                              headers=CSRF).status_code == 400


def test_sso_login_without_an_account_is_refused_and_signup_creates_one(native, monkeypatch):
    email = f"sso{uuid.uuid4().hex[:6]}@acme.example"
    client = _sso_client(native, monkeypatch, email)
    assert _sso(client).status_code == 403                                   # invitation only
    created = _sso(client, intent="signup")
    assert created.status_code == 200 and created.json()["next"] == "/create-workspace"
    slug = f"sso-{uuid.uuid4().hex[:6]}"
    made = native.post("/api/auth/workspaces", json={"workspace_name": "Sso Co", "workspace_address": slug, "about": ABOUT}, headers=CSRF)
    assert made.status_code == 200 and native.get("/api/me", headers={"X-Expected-Workspace": slug}).json()["role"] == "owner"
    assert native.post("/api/auth/workspaces", json={"workspace_name": "Two", "workspace_address": slug + "-b", "about": ABOUT},
                       headers=CSRF).status_code == 409                       # one owned workspace per person


def test_sso_only_staff_accept_an_invitation_with_sso(native, monkeypatch):
    _owner, slug = _signed_in_owner(native)
    staff = f"staff{uuid.uuid4().hex[:6]}@staff.example"
    _invite(native, slug, staff)
    raw = _link("invite_link")
    visitor = TestClient(native.app)
    visitor._authn = _Authn(monkeypatch, {"id": "microsoft:abc", "email": "someone.else@staff.example", "name": "X",
                                          "provider": "microsoft", "email_verified": False})
    wrong = _sso(visitor, provider="microsoft", intent="invite", invite=raw)
    assert wrong.status_code == 403 and staff in wrong.json()["detail"]     # the invitation is for another email
    visitor._authn.user["email"] = staff
    joined = _sso(visitor, provider="microsoft", intent="invite", invite=raw)
    assert joined.status_code == 200 and joined.json()["next"] == f"/workspace/{slug}"
    assert visitor.get("/api/me", headers={"X-Expected-Workspace": slug}).json()["role"] == "member"


# Cookies the web middleware reads, cleanup and the first internal owner


def test_sign_in_sets_the_session_marker_and_forgets_the_last_workspace(native):
    email, slug = _user()
    native.cookies.set("pos_ws", "old-workspace")
    cookies = {c.split("=", 1)[0]: c for c in _login(native, email).headers.get_list("set-cookie")}
    assert "HttpOnly" in cookies["pos_session"] and "Path=/" in cookies["pos_session"]
    assert 'pos_ws=""' in cookies["pos_ws"] and "Max-Age=0" in cookies["pos_ws"]       # enter a workspace again
    entered = {c.split("=", 1)[0]: c for c in _enter(native, slug).headers.get_list("set-cookie")}
    assert entered["pos_ws"].startswith(f"pos_ws={slug};")
    out = {c.split("=", 1)[0]: c for c in native.post("/api/auth/logout", headers=CSRF).headers.get_list("set-cookie")}
    assert all("Max-Age=0" in out[name] for name in ("pos_session", "pos_ws", na.ACCESS_COOKIE, na.REFRESH_COOKIE))


def test_old_sessions_and_links_are_pruned_and_live_ones_kept(native):
    from app.models import AuthToken

    email, _slug = _user()
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            user = na.user_by_email(db, email)
            live = na.create_session(db, user).session.id
            ended = na.create_session(db, user).session
            ended.revoked_at = na.now() - timedelta(days=8)
            ended_id = ended.id
            fresh_link = na.create_link(db, "reset", email, user_id=user.id)
            old_link = na.create_link(db, "reset", email, user_id=user.id)
            db.query(AuthToken).filter(AuthToken.token_hash == na.digest(old_link)).update({AuthToken.expires_at: na.now() - timedelta(days=8)})
            db.commit()
            na.prune(db)
            assert db.get(AuthSession, live) is not None and db.get(AuthSession, ended_id) is None
            hashes = {row.token_hash for row in db.query(AuthToken).filter(AuthToken.email == email)}
            assert na.digest(fresh_link) in hashes and na.digest(old_link) not in hashes
    finally:
        db.close()


def test_bootstrap_internal_creates_the_workspace_once_and_invites_its_owner(native, monkeypatch, capsys):
    import json

    from app import cli

    slug = f"internal-{uuid.uuid4().hex[:6]}"
    monkeypatch.setattr(settings._base, "internal_workspace_slug", slug)
    for created in (True, False):
        with pytest.raises(SystemExit) as done:
            cli.main(["bootstrap-internal", "--email", "Lead@Staff.example"])
        report = json.loads(capsys.readouterr().out)
        assert done.value.code == 0 and report == {"status": "invited", "workspace": slug, "created": created,
                                                   "email": "lead@staff.example", "email_sent": True}
    mails = [m for m in bark.OUTBOX if m["to"] == "lead@staff.example"]
    assert len(mails) == 2 and mails[-1]["data"]["role"] == "owner"
    assert "token=" not in json.dumps(report)  # the link is never printed


# Review fixes (2026-11-15)


def test_a_refused_sso_exchange_deletes_the_state_cookie(native, monkeypatch):
    client = _sso_client(native, monkeypatch, f"nobody{uuid.uuid4().hex[:6]}@acme.example")
    refused = _sso(client)
    assert refused.status_code == 403
    assert any(c.startswith('pos_sso=""') and "Max-Age=0" in c for c in refused.headers.get_list("set-cookie"))
    sent = client._authn.calls[-2][1]  # the same state again: the cookie is gone
    again = client.post("/api/auth/sso/google/exchange", json={"token": "authn.jwt.token.value", "state": sent["state"]}, headers=CSRF)
    assert again.status_code == 400 and "another window" in again.json()["detail"]


def test_an_authn_token_from_another_service_or_sign_in_is_refused(native, monkeypatch):
    """A copied authn token (from logs, or issued to another app) cannot be traded in with the attacker's own
    state: the token must name Product OS and this browser's state."""
    email, _slug = _user()
    client = _sso_client(native, monkeypatch, email)
    client._authn.metadata = {"service": "another-app", "client_state": "whatever"}
    assert _sso(client).status_code == 401
    client._authn.metadata = {"service": "productos", "client_state": "the-victims-own-sign-in-state"}
    assert _sso(client).status_code == 401
    client._authn.metadata = None  # issued for this sign-in
    assert _sso(client).status_code == 200


def test_personal_emails_cannot_create_a_workspace_after_joining_one(native):
    from tests.test_auth import _headers, signed_in

    who = signed_in(role="member", email=f"p{uuid.uuid4().hex[:6]}@gmail.com", enter=False)
    response = native.post("/api/auth/workspaces", headers=_headers(who), json={"workspace_name": "Mine", "workspace_address": f"m-{uuid.uuid4().hex[:6]}"})
    assert response.status_code == 403


def test_an_sso_account_without_a_password_chooses_one_when_accepting(native, monkeypatch):
    from app.models import SsoIdentity

    inviter_email, slug = _user(role="owner")
    _login(native, inviter_email)
    _enter(native, slug)
    email = f"s{uuid.uuid4().hex[:6]}@acme.example"
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            user = User(email=email, name="Sso Only", email_verified_at=na.now(), auth_method="sso")
            db.add(user)
            db.flush()
            db.add(SsoIdentity(user_id=user.id, provider="google", subject=f"g-{uuid.uuid4().hex[:6]}", email=email))
            db.commit()
    finally:
        db.close()
    assert native.post("/api/members/invite", json={"email": email, "role": "member"}, headers={**CSRF, "X-Expected-Workspace": slug}).status_code == 200
    raw = bark.OUTBOX[-1]["data"]["invite_link"].split("token=", 1)[1]
    info = native.get(f"/api/auth/invitations/{raw}").json()
    assert info["account_exists"] is False and info["has_sso"] is True  # the page offers "choose a password" or SSO


def test_accepting_with_an_existing_password_respects_the_lock(native):
    inviter_email, slug = _user(role="owner")
    member_email, _other = _user()
    _login(native, inviter_email)
    _enter(native, slug)
    assert native.post("/api/members/invite", json={"email": member_email, "role": "member"}, headers={**CSRF, "X-Expected-Workspace": slug}).status_code == 200
    raw = bark.OUTBOX[-1]["data"]["invite_link"].split("token=", 1)[1]
    for _ in range(rate_limit.LOCK_AFTER):
        rate_limit.record_failure(member_email)
    locked = native.post("/api/auth/invitations/accept", json={"token": raw, "password": PASSWORD}, headers=CSRF)
    assert locked.status_code == 429


# Microsoft: never email_verified; trusted only from listed tenants, for their own domains


def _microsoft(native, monkeypatch, email, tenant="tenant-unlisted", oid=None):
    client = _sso_client(native, monkeypatch, email, provider="microsoft", verified=False)
    client._authn.provider_claims = {"azure_tid": tenant, "azure_oid": oid or f"oid-{uuid.uuid4().hex[:8]}"}
    return client


def test_microsoft_from_a_listed_tenant_signs_in_by_email(native, monkeypatch):
    monkeypatch.setattr(settings._base, "microsoft_trusted_tenants", "tenant-acme=acme.example|acme-two.example")
    email, _slug = _user()
    client = _microsoft(native, monkeypatch, email, tenant="TENANT-ACME", oid="oid-1")
    assert _sso(client, provider="microsoft").status_code == 200        # email_verified false does not matter
    client._authn.user["email"] = "someone-else@acme.example"         # later: the same tenant + object id
    assert _sso(client, provider="microsoft").status_code == 200        # matches the linked identity, not the email


def test_microsoft_from_an_unlisted_tenant_cannot_use_an_email(native, monkeypatch):
    """Anyone can make a Microsoft tenant and give a user any email: no sign-in or sign-up by that email."""
    monkeypatch.setattr(settings._base, "microsoft_trusted_tenants", "tenant-acme=acme.example")
    email, _slug = _user()
    attacker = _microsoft(native, monkeypatch, email, tenant="tenant-evil")
    refused = _sso(attacker, provider="microsoft")
    assert refused.status_code == 403 and "not set up" in refused.json()["detail"]
    assert _sso(attacker, provider="microsoft", intent="signup").status_code == 403
    other_domain = _microsoft(native, monkeypatch, f"x{uuid.uuid4().hex[:6]}@staff.example", tenant="tenant-acme")
    assert _sso(other_domain, provider="microsoft").status_code == 403   # a listed tenant vouches only for its domains


def test_microsoft_needs_the_tenant_and_object_id(native, monkeypatch):
    email, _slug = _user()
    client = _microsoft(native, monkeypatch, email)
    client._authn.provider_claims = {}
    assert _sso(client, provider="microsoft").status_code == 401


def test_an_unlisted_microsoft_account_joins_through_an_invitation(native, monkeypatch):
    _owner, slug = _signed_in_owner(native)
    guest = f"guest{uuid.uuid4().hex[:6]}@partner.example"
    _invite(native, slug, guest)
    raw = _link("invite_link")
    visitor = TestClient(native.app)
    visitor._authn = _Authn(monkeypatch, {"id": "microsoft:x", "email": guest, "name": "Guest", "provider": "microsoft",
                                          "email_verified": False})
    visitor._authn.provider_claims = {"azure_tid": "tenant-partner", "azure_oid": "oid-guest"}
    joined = _sso(visitor, provider="microsoft", intent="invite", invite=raw)
    assert joined.status_code == 200 and joined.json()["next"] == f"/workspace/{slug}"
    assert _sso(visitor, provider="microsoft").status_code == 200        # later sign-ins: tenant + object id
    visitor._authn.provider_claims = {"azure_tid": "tenant-evil", "azure_oid": "oid-guest-copy"}
    assert _sso(visitor, provider="microsoft").status_code == 403        # same email, another tenant: refused


def test_bark_tenant_is_the_workspace_for_invitations_and_the_default_otherwise(native, monkeypatch):
    """Bark tenants are dynamic: an invitation names its workspace; a person's own emails use BARK_TENANT."""
    monkeypatch.setattr(settings._base, "bark_tenant", "productos")
    inviter_email, slug = _user(role="owner")
    _login(native, inviter_email)
    _enter(native, slug)
    native.post("/api/members/invite", json={"email": f"n{uuid.uuid4().hex[:6]}@acme.example", "role": "member"},
                headers={**CSRF, "X-Expected-Workspace": slug})
    assert bark.OUTBOX[-1]["template"] == "productos-invite" and bark.OUTBOX[-1]["tenant"] == slug
    native.post("/api/auth/forgot-password", json={"email": inviter_email}, headers=CSRF)
    assert bark.OUTBOX[-1]["template"] == "productos-password-reset" and bark.OUTBOX[-1]["tenant"] == "productos"


def test_bark_sends_the_tenant_and_service_headers(monkeypatch):
    sent = {}

    class Answer:
        status_code = 202

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, headers=headers, body=json)
        return Answer()

    monkeypatch.setattr(settings._base, "bark_url", "https://bark.example")
    monkeypatch.setattr(settings._base, "bark_api_key", "k")
    monkeypatch.setattr(settings._base, "bark_tenant", "productos")
    monkeypatch.setattr("app.clients.http.post", fake_post)
    bark.send_template("a@acme.example", "invite", {"x": 1}, idempotency_key="invite-1", tenant="Acme")
    assert sent["url"] == "https://bark.example/api/v1/notify"
    assert sent["headers"]["X-Tenant-Name"] == "acme" and sent["headers"]["X-Service-Name"] == "productos"
    assert sent["body"]["template_id"] == "productos-invite" and "tenant_id" not in sent["body"]
    assert sent["body"]["configuration_set_name"] == ""  # no SES click tracking: links go straight to the app
    bark.send_template("a@acme.example", "reset", {})
    assert sent["headers"]["X-Tenant-Name"] == "productos"


def test_a_large_microsoft_token_is_accepted(native, monkeypatch):
    """authn's Microsoft tokens are larger than 8,000 characters (claims plus an encrypted provider token)."""
    monkeypatch.setattr(settings._base, "microsoft_trusted_tenants", "tenant-acme=acme.example")
    email, _slug = _user()
    client = _microsoft(native, monkeypatch, email, tenant="tenant-acme", oid="oid-big")
    client.post("/api/auth/sso/microsoft/start", json={"intent": "login"}, headers=CSRF)
    state = client._authn.calls[-1][1]["state"]
    big = "eyJ" + "x" * 9000
    response = client.post("/api/auth/sso/microsoft/exchange", json={"token": big, "state": state}, headers=CSRF)
    assert response.status_code == 200, response.text


def test_sign_in_without_an_account_points_to_a_pending_invitation(native, monkeypatch):
    _owner, slug = _signed_in_owner(native)
    staff = f"new{uuid.uuid4().hex[:6]}@staff.example"
    _invite(native, slug, staff)
    visitor = TestClient(native.app)
    visitor._authn = _Authn(monkeypatch, {"id": "g-1", "email": staff, "name": "New", "provider": "google", "email_verified": True})
    refused = _sso(visitor)
    assert refused.status_code == 403 and "pending invitation" in refused.json()["detail"]



# Review fixes (2026-11-16)


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_the_lock_lasts_fifteen_minutes_from_the_tenth_failure(native, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(rate_limit.time, "monotonic", clock)
    email, _ = _user()
    for _ in range(rate_limit.LOCK_AFTER):
        rate_limit.record_failure(email)
        clock.now += 80  # ten failures spread over about 13 minutes
    clock.now += 14 * 60 - 80  # 14 minutes after the tenth failure: still locked
    assert _login(native, email).status_code == 429
    clock.now += 2 * 60
    assert _login(native, email).status_code == 200


def test_a_failure_while_the_limit_store_is_down_answers_503(native, monkeypatch):
    email, _ = _user()

    def down(_email):
        raise rate_limit.RateLimitUnavailable("redis down")

    monkeypatch.setattr(rate_limit, "record_failure", down)
    wrong = _login(native, email, "wrong password!!")
    assert wrong.status_code == 503 and "busy" in wrong.json()["detail"]


def test_refresh_keeps_working_while_the_limit_store_is_down(native, monkeypatch):
    email, _ = _user()
    assert _login(native, email).status_code == 200

    def down(*args, **kwargs):
        raise rate_limit.RateLimitUnavailable("redis down")

    monkeypatch.setattr(rate_limit, "allow", down)
    assert native.post("/api/auth/refresh", headers=CSRF).status_code == 200
    assert _login(native, email).status_code == 503  # new sign-ins still fail closed


def test_a_password_reset_lifts_the_lock(native):
    email, _ = _user()
    for _ in range(rate_limit.LOCK_AFTER):
        rate_limit.record_failure(email)
    native.post("/api/auth/forgot-password", json={"email": email}, headers=CSRF)
    raw = bark.OUTBOX[-1]["data"]["reset_link"].split("token=", 1)[1]
    assert native.post("/api/auth/reset-password", json={"token": raw, "password": "a brand new passphrase"},
                       headers=CSRF).status_code == 200
    assert _login(native, email, "a brand new passphrase").status_code == 200


def test_common_words_with_digits_or_symbols_around_them_are_refused():
    for bad, why in (("password1234", "common"), ("Password@123", "common"), ("admin123456", "common"),
                     ("welcome12345", "common"), ("Loop@2026!", "common"), ("aaaaaaaaaa1!", "different"),
                     ("someone.x1234", "email"), ("Someone.X@2026", "email")):
        with pytest.raises(na.PasswordRejected, match=why):
            na.check_password(bad, "someone.x@acme.example")
    for good in ("Blue-Kettle-River-9", "Tr0ub4dor&3xyz", PASSWORD):
        na.check_password(good, "someone.x@acme.example")


def test_one_user_per_email_whatever_the_case():
    from sqlalchemy.exc import IntegrityError

    db = SessionLocal()
    try:
        with context.use(None), context.system():
            email = f"dup{uuid.uuid4().hex[:8]}@acme.example"
            db.add(User(email=email))
            db.flush()
            db.add(User(email=email.upper()))
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()
    finally:
        db.close()


def test_a_parallel_sso_sign_in_answers_409_and_drops_the_state(native, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    from app.api.routers import native_auth as routes

    def raced(*args, **kwargs):
        raise IntegrityError("insert", {}, Exception("duplicate key"))

    monkeypatch.setattr(routes, "_sso_exchange", raced)
    answer = native.post("/api/auth/sso/google/exchange", json={"token": "t" * 20, "state": "s" * 20}, headers=CSRF)
    assert answer.status_code == 409 and "another window" in answer.json()["detail"]
    assert any(c.startswith("pos_sso=") for c in answer.headers.get_list("set-cookie"))


def test_an_invitation_never_lowers_an_existing_role(native):
    owner_email, slug = _signed_in_owner(native)
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            from app.models import Membership, Workspace

            user = na.user_by_email(db, owner_email)
            ws = db.query(Workspace).filter(Workspace.slug == slug).one()
            assert ensure_membership(db, user, ws, "admin").role == "owner"
            assert ensure_membership(db, user, ws, "member").role == "owner"
            assert ensure_membership(db, user, ws, "admin", authoritative=True).role == "admin"
            db.rollback()
    finally:
        db.close()


def test_production_needs_redis_for_native_sign_in(monkeypatch):
    from app import config

    monkeypatch.setattr(settings._base, "environment", "production")
    monkeypatch.setattr(settings._base, "auth_mode", "native")
    monkeypatch.setattr(settings._base, "redis_url", "")
    assert "REDIS_URL" in config.platform_problems()
    monkeypatch.setattr(settings._base, "redis_url", "redis://redis:6379/0")
    assert "REDIS_URL" not in config.platform_problems()


def test_the_access_log_never_shows_link_secrets():
    from app.logging_setup import redact_url

    assert redact_url("GET /api/auth/invitations/abc_DEF-123?x=1 HTTP/1.1") == "GET /api/auth/invitations/[redacted]?x=1 HTTP/1.1"
    assert redact_url("/reset-password?token=secret&next=/") == "/reset-password?token=[redacted]&next=/"


def test_an_account_from_before_native_sign_in_sets_its_first_password_with_forgot_password(native):
    """Users that came over from Clerk have an email, roles and workspaces but no password."""
    email, slug = _user(password="")
    assert _login(native, email).status_code == 401
    native.post("/api/auth/forgot-password", json={"email": email}, headers=CSRF)
    assert bark.OUTBOX and bark.OUTBOX[-1]["to"] == email and bark.OUTBOX[-1]["template"] == "productos-password-reset"
    raw = bark.OUTBOX[-1]["data"]["reset_link"].split("token=", 1)[1]
    assert native.post("/api/auth/reset-password", json={"token": raw, "password": "a first real passphrase"},
                       headers=CSRF).status_code == 200
    assert _login(native, email, "a first real passphrase").status_code == 200
    assert _enter(native, slug).status_code == 200  # the old membership still works


def test_an_owner_invitation_never_makes_a_second_owner(native):
    """One owner per workspace: an owner invitation can only be made while there is no owner, and one accepted after
    an owner exists (made before the rule) gives the admin role."""
    from app.invitations import InviteRejected, create_invite, join
    from app.models import AuthToken, Membership, Workspace

    owner_email, slug = _user(role="owner")
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            ws = db.query(Workspace).filter(Workspace.slug == slug).one()
            with pytest.raises(InviteRejected):
                create_invite(db, ws, "boss@acme.example", "owner", None)
            guest = User(email=f"g{uuid.uuid4().hex[:6]}@acme.example", name="G")
            db.add(guest)
            db.flush()
            old = AuthToken(kind="invite", token_hash=uuid.uuid4().hex, email=guest.email, workspace_id=ws.id, role="owner",
                            created_at=na.now(), expires_at=na.now() + timedelta(days=1))
            assert join(db, guest, old).role == "admin"
            db.commit()
            assert db.query(Membership).filter(Membership.workspace_id == ws.id, Membership.role == "owner").count() == 1
    finally:
        db.close()
