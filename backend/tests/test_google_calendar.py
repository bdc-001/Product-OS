"""Google Calendar, a personal Sales integration: Connect with Google (OAuth state, tokens), refresh, and the sync that
logs meetings with prospects on the one matching deal. Every Google call is faked."""

import base64
import json
import uuid
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import context
from app.config import settings
from app.connections import crypto, store
from app.database import SessionLocal
from app.models import AuthToken, Membership, Run, SalesInteraction, Workspace
from app.services import google_calendar as gcal
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

ACCESS = "ya29.ACCESS-SECRET-1234567890"
REFRESH = "1//REFRESH-SECRET-0987654321"
CLIENT_SECRET = "GOCSPX-client-secret-abcdef"


@pytest.fixture
def team(native, client):
    slug = f"gcal-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "admin", "member")}


@pytest.fixture
def oauth_client(monkeypatch):
    monkeypatch.setattr(settings._base, "google_oauth_client_id", "client-123.apps.googleusercontent.com")
    monkeypatch.setattr(settings._base, "google_oauth_client_secret", CLIENT_SECRET)


def _id_token(email: str, aud: str = "client-123.apps.googleusercontent.com") -> str:
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    return f"{part({'alg': 'RS256'})}.{part({'iss': 'https://accounts.google.com', 'aud': aud, 'email': email, 'email_verified': True})}.sig"


class FakeGoogle:
    """Answers Google's token, revoke, userinfo and Calendar endpoints; records every call."""

    def __init__(self, email="seller@acme.example"):
        self.calls: list[tuple[str, str, dict]] = []
        self.email = email
        self.events: list[dict] = []
        self.token_error = ""

    def post(self, url, data=None, **kwargs):
        self.calls.append(("POST", url, dict(data or {})))
        if url == gcal.TOKEN_URL:
            if self.token_error:
                return httpx.Response(400, json={"error": self.token_error})
            body = {"access_token": ACCESS + ("-new" if data.get("grant_type") == "refresh_token" else ""), "expires_in": 3599,
                    "scope": f"openid https://www.googleapis.com/auth/userinfo.email {gcal.CALENDAR_SCOPE}", "token_type": "Bearer"}
            if data.get("grant_type") == "authorization_code":
                body.update(refresh_token=REFRESH, id_token=_id_token(self.email))
            return httpx.Response(200, json=body)
        if url == gcal.REVOKE_URL:
            return httpx.Response(200, json={})
        raise AssertionError(f"unexpected POST {url}")

    def get(self, url, params=None, headers=None, **kwargs):
        self.calls.append(("GET", url, dict(params or {})))
        if url == gcal.EVENTS_URL:
            return httpx.Response(200, json={"items": self.events[:1] if params.get("maxResults") == 1 else self.events})
        if url == gcal.USERINFO_URL:
            return httpx.Response(200, json={"email": self.email})
        raise AssertionError(f"unexpected GET {url}")


@pytest.fixture
def google(monkeypatch):
    from app.clients import http

    fake = FakeGoogle()
    monkeypatch.setattr(http, "post", fake.post)
    monkeypatch.setattr(http, "get", fake.get)
    return fake


def _provider(client, who) -> dict:
    providers = client.get("/api/connections", headers=_headers(who)).json()["providers"]
    return next(p for p in providers if p["id"] == "google_calendar")


def _authorize(client, who) -> tuple[str, dict]:
    response = client.post("/api/connections/google_calendar/authorize", headers=_headers(who))
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    return url, query


def _callback(client, query: dict):
    return client.get("/api/connections/google_calendar/callback", params=query, follow_redirects=False)


def test_without_the_platform_oauth_client_it_is_listed_as_unavailable(team, client, monkeypatch):
    monkeypatch.setattr(settings._base, "google_oauth_client_id", "")
    monkeypatch.setattr(settings._base, "google_oauth_client_secret", "")
    provider = _provider(client, team["member"])
    assert provider["unavailable"] == gcal.UNAVAILABLE and provider["personal"] and provider["area"] == "sales"
    assert provider["can_edit"] and provider["custom_ui"] == "google_oauth"
    refused = client.post("/api/connections/google_calendar/authorize", headers=_headers(team["member"]))
    assert refused.status_code == 409 and "GOOGLE_OAUTH_CLIENT_ID" in refused.json()["detail"]
    db = SessionLocal()
    try:
        from app.workspaces import in_workspace

        with in_workspace(db, team["member"].workspace_id, user_id=team["member"].user_id):
            assert gcal.sync_member(db, team["member"].user_id, team["member"].email)["status"] == "skipped"
    finally:
        db.close()


def test_connect_with_google_stores_the_tokens_encrypted_and_never_shows_them(team, client, oauth_client, google):
    member = team["member"]
    assert _provider(client, member)["unavailable"] == ""
    url, query = _authorize(client, member)
    assert url.startswith(gcal.AUTH_URL + "?")
    assert query["scope"] == "openid email https://www.googleapis.com/auth/calendar.readonly"
    assert query["access_type"] == "offline" and query["prompt"] == "consent" and query["response_type"] == "code"
    assert query["redirect_uri"] == "https://loop.example/api/connections/google_calendar/callback"
    assert CLIENT_SECRET not in url

    back = _callback(client, {"state": query["state"], "code": "auth-code-1"})
    assert back.status_code == 302
    assert back.headers["location"].startswith(f"https://loop.example/workspace/{member.slug}/settings/connections?")
    assert "status=connected" in back.headers["location"], back.headers["location"]
    exchange = next(data for method, target, data in google.calls if target == gcal.TOKEN_URL)
    assert exchange["grant_type"] == "authorization_code" and exchange["code"] == "auth-code-1"
    assert exchange["client_secret"] == CLIENT_SECRET and exchange["redirect_uri"] == query["redirect_uri"]
    assert all(target.startswith(("https://oauth2.googleapis.com/", "https://www.googleapis.com/")) for _m, target, _d in google.calls)

    listed = client.get("/api/connections", headers=_headers(member))
    for secret in (ACCESS, REFRESH, CLIENT_SECRET):
        assert secret not in listed.text
    view = next(p for p in listed.json()["providers"] if p["id"] == "google_calendar")["connections"][0]
    assert view["connected"] and view["status"] == "connected", view
    assert view["config"]["email"] == "seller@acme.example" and view["verified"]["account"] == "seller@acme.example"
    assert view["secrets"]["refresh_token"]["set"] and "oauth_nonce" not in view["config"]

    db = SessionLocal()
    try:
        from app.workspaces import in_workspace

        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            row = store.get_connection(db, "google_calendar")
            assert REFRESH not in (row.secrets or "") and ACCESS not in json.dumps(row.config)  # encrypted at rest
            values = store.connection_values(db, row)
            assert values["refresh_token"] == REFRESH and values["access_token"] == ACCESS and values["expires_at"]
    finally:
        db.close()

    # Personal: nobody else sees or uses it.
    other = _provider(client, team["admin"])["connections"][0]
    assert not other["connected"]
    # The same return link works once.
    again = _callback(client, {"state": query["state"], "code": "auth-code-1"})
    assert "status=error" in again.headers["location"] and "already+used" in again.headers["location"]


def test_tampered_expired_replaced_and_wrong_member_states_are_refused(team, client, oauth_client, google):
    member, admin = team["member"], team["admin"]
    _url, query = _authorize(client, member)
    state = query["state"]
    payload = crypto.unsign(state)
    db = SessionLocal()
    try:
        body, _, mac = state.partition(".")
        tampered = base64.urlsafe_b64encode(json.dumps({**payload, "u": admin.user_id}).encode()).decode().rstrip("=") + "." + mac
        assert gcal.claim_state(db, tampered) is None
        assert gcal.claim_state(db, crypto.sign({**payload, "exp": 0}, ttl_seconds=-5)) is None  # expired signature
        # A validly signed state naming another member: the nonce belongs to the member who started it.
        assert gcal.claim_state(db, crypto.sign({k: v for k, v in payload.items() if k != "exp"} | {"u": admin.user_id})) is None
        # Another provider's state (Cliq) is not accepted here.
        assert gcal.claim_state(db, crypto.sign({k: v for k, v in payload.items() if k != "exp"} | {"p": "cliq"})) is None
    finally:
        db.close()
    assert not google.calls  # nothing was exchanged

    # A newer Connect replaces the earlier one.
    _url, newer = _authorize(client, member)
    assert "status=error" in _callback(client, {"state": state, "code": "x"}).headers["location"]
    # An expired nonce is refused even with a valid signature.
    db = SessionLocal()
    try:
        db.query(AuthToken).filter(AuthToken.kind == gcal.STATE_KIND, AuthToken.user_id == member.user_id).update(
            {AuthToken.expires_at: datetime.utcnow() - timedelta(minutes=1)}, synchronize_session=False)
        db.commit()
    finally:
        db.close()
    assert "status=error" in _callback(client, {"state": newer["state"], "code": "x"}).headers["location"]
    # A member removed from the workspace after starting cannot finish.
    _url, latest = _authorize(client, member)
    db = SessionLocal()
    try:
        with context.system():
            db.query(Membership).filter(Membership.user_id == member.user_id, Membership.workspace_id == member.workspace_id).delete()
            db.commit()
        assert gcal.claim_state(db, latest["state"]) is None
    finally:
        db.close()
    assert not [c for c in google.calls if c[1] == gcal.TOKEN_URL]


def test_tokens_cannot_be_typed_in_and_disconnect_revokes_the_grant(team, client, oauth_client, google):
    member = team["member"]
    typed = client.put("/api/connections/google_calendar", headers=_headers(member), json={"values": {"refresh_token": "mine"}})
    assert typed.status_code == 400 and "Connect with Google" in typed.json()["detail"]
    _url, query = _authorize(client, member)
    assert "status=connected" in _callback(client, {"state": query["state"], "code": "c"}).headers["location"]
    removed = client.delete("/api/connections/google_calendar", headers=_headers(member))
    assert removed.status_code == 200 and removed.json()["ok"]
    assert ("POST", gcal.REVOKE_URL, {"token": REFRESH}) in google.calls
    assert not _provider(client, member)["connections"][0]["connected"]


def test_sales_off_hides_connect(team, client, oauth_client):
    db = SessionLocal()
    try:
        with context.system():
            db.get(Workspace, team["member"].workspace_id).sales_enabled = False
            db.commit()
    finally:
        db.close()
    assert client.post("/api/connections/google_calendar/authorize", headers=_headers(team["member"])).status_code == 404


def test_the_access_token_is_refreshed_only_when_it_expired(oauth_client, google):
    later = (datetime.utcnow() + timedelta(minutes=30)).isoformat()
    assert gcal.access_token({"access_token": "a", "expires_at": later, "refresh_token": "r"}) == ("a", {})
    assert not google.calls
    earlier = (datetime.utcnow() - timedelta(minutes=1)).isoformat()
    token, refreshed = gcal.access_token({"access_token": "a", "expires_at": earlier, "refresh_token": "r"})
    assert token == ACCESS + "-new" and refreshed["access_token"] == token and refreshed["expires_at"] > later
    assert google.calls[-1][2]["grant_type"] == "refresh_token" and google.calls[-1][2]["refresh_token"] == "r"
    google.token_error = "invalid_grant"
    with pytest.raises(gcal.GoogleCalendarError) as refused:
        gcal.access_token({"refresh_token": "r"})
    assert refused.value.reconnect and "again" in str(refused.value)


def test_events_are_paged_and_capped(oauth_client, monkeypatch):
    from app.clients import http

    seen: list[dict] = []

    def fake_get(url, params=None, **kwargs):
        seen.append(dict(params))
        page = int(params.get("pageToken") or 0)
        items = [{"id": f"e{page}-{i}"} for i in range(int(params["maxResults"]))]
        return httpx.Response(200, json={"items": items, "nextPageToken": str(page + 1)})

    monkeypatch.setattr(http, "get", fake_get)
    now = datetime.utcnow()
    found = gcal.events("t", now - timedelta(days=14), now, limit=300)
    assert len(found) == 300 and len(seen) == 2 and seen[1]["pageToken"] == "1"
    assert seen[0]["singleEvents"] == "true" and seen[0]["orderBy"] == "startTime" and seen[0]["timeMin"].endswith("Z")


def test_every_readable_calendar_is_listed_with_the_primary_first(oauth_client, monkeypatch):
    from app.clients import http

    seen: list[str] = []

    def fake_get(url, params=None, **kwargs):
        seen.append(url)
        if url == gcal.CALENDAR_LIST_URL:
            if params.get("pageToken") == "2":
                return httpx.Response(200, json={"items": [{"id": "gone@group.example", "deleted": True}]})
            return httpx.Response(200, json={"nextPageToken": "2", "items": [
                {"id": "team@group.example", "summary": "Team", "accessRole": "reader"},
                {"id": "seller@acme.example", "summary": "seller@acme.example", "primary": True, "accessRole": "owner"},
                {"id": "boss@acme.example", "summary": "Boss", "accessRole": "freeBusyReader"}]})
        if url.endswith("/calendars/team%40group.example/events"):
            return httpx.Response(200, json={"items": [{"id": "t1"}]})
        raise AssertionError(url)

    monkeypatch.setattr(http, "get", fake_get)
    found, warnings = gcal.calendars("t")
    assert [(c["id"], c["primary"]) for c in found] == [("primary", True), ("team@group.example", False)]
    assert any("Boss" in w and "free/busy" in w for w in warnings)
    now = datetime.utcnow()
    assert gcal.events("t", now - timedelta(days=1), now, calendar_id="team@group.example") == [{"id": "t1"}]

    # Listing calendars is its own permission: when it fails, the primary calendar is still read.
    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(403, json={"error": {"message": "Insufficient Permission"}}))
    found, warnings = gcal.calendars("t")
    assert [c["id"] for c in found] == ["primary"] and "primary calendar is still read" in warnings[0]


def test_rate_limits_and_statuses_tell_waiting_setup_and_outages_apart(oauth_client, monkeypatch):
    from app import failures
    from app.clients import http

    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(429, headers={"Retry-After": "120"}, json={}))
    with pytest.raises(gcal.CalendarRateLimited) as limited:
        gcal.peek("t")
    assert timedelta(seconds=100) < limited.value.until - datetime.utcnow() <= timedelta(seconds=121)
    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(403, json={"error": {"errors": [{"reason": "rateLimitExceeded"}]}}))
    with pytest.raises(gcal.CalendarRateLimited):
        gcal.peek("t")
    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(503, json={}))
    with pytest.raises(gcal.GoogleCalendarError) as outage:
        gcal.peek("t")
    assert failures.classify(outage.value).category == failures.SERVICE
    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(401, json={}))
    with pytest.raises(gcal.GoogleCalendarError) as refused:
        gcal.peek("t")
    assert refused.value.reconnect and failures.classify(refused.value).category == failures.SETUP


def _deal(client, who, **extra):
    body = {"company": "Acme Bank", "use_case": "Collections QA", **extra}
    response = client.post("/api/sales/deals", headers=_headers(who), json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _event(event_id, title, start, attendees, **extra):
    return {"id": event_id, "summary": title, "status": "confirmed", "start": {"dateTime": start.isoformat() + "Z"},
            "attendees": attendees, **extra}


def test_calendar_meetings_land_on_the_one_matching_deal_once_and_skip_fireflies_calls(team, client, oauth_client, google, monkeypatch):
    from app.workspaces import in_workspace

    member = team["member"]
    me = {"email": member.email, "self": True, "responseStatus": "accepted"}
    acme = _deal(client, member, company="Acme Bank", contact_name="Priya", contact_email="priya@acmebank.example")
    beta = _deal(client, member, company="Beta Finance", contact_name="Ravi", contact_email="ravi@beta.example", separate=True)
    _deal(client, member, company="Gmail Co", contact_name="G", contact_email="someone@gmail.com", separate=True)
    at = datetime.utcnow().replace(microsecond=0) - timedelta(days=2)
    google.events = [
        _event("e1", "Acme pilot review", at, [me, {"email": "Priya@AcmeBank.example", "displayName": "Priya"}, {"email": "room@resource.calendar.google.com", "resource": True}],
               description="<p>Agenda:<br>pilot &amp; pricing</p>"),
        _event("e2", "Beta intro", at, [me, {"email": "cfo@beta.example"}]),                                  # Fireflies has it
        _event("e3", "Both banks", at, [me, {"email": "priya@acmebank.example"}, {"email": "ravi@beta.example"}]),
        _event("e4", "Random gmail", at, [me, {"email": "x@gmail.com"}]),
        _event("e5", "Cancelled call", at, [me, {"email": "priya@acmebank.example"}], status="cancelled"),
        {"id": "e6", "summary": "Offsite", "start": {"date": at.date().isoformat()}, "attendees": [me, {"email": "priya@acmebank.example"}]},
        _event("e7", "Team standup", at, [me, {"email": "colleague@acme.example"}]),                         # own company only
        _event("e8", "Declined demo", at, [{**me, "responseStatus": "declined"}, {"email": "priya@acmebank.example"}]),
        _event("e9", "Beta follow-up", at + timedelta(hours=3), [me, {"email": "cfo@beta.example"}]),
    ]
    db = SessionLocal()
    try:
        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            store.save_connection(db, "google_calendar", {"refresh_token": REFRESH, "access_token": "old", "email": member.email,
                                                          "expires_at": (datetime.utcnow() - timedelta(minutes=5)).isoformat()})
            from app.services import sales_evidence

            sales_evidence.record(db, beta["id"], sales_evidence.Found(provider="fireflies", external_id="fireflies:ff1", kind="meeting",
                                                                       text="Beta intro (Fireflies)", occurred_at=at + timedelta(minutes=10)),
                                  status="accepted", reason="contact_email")
            db.commit()
    finally:
        db.close()

    def run():
        session = SessionLocal()
        try:
            with in_workspace(session, member.workspace_id, user_id=member.user_id, user_email=member.email):
                return gcal.sync_member(session, member.user_id, member.email)
        finally:
            session.close()

    first = run()
    # e1: a contact took part (logged). e2: the call Fireflies already has. e3 (two deals) and e9 (company domain only)
    # wait for a person to review them.
    assert first["status"] == "done" and first["logged"] == 1 and first["to_review"] == 2 and first["fireflies_overlap"] == 1, first
    assert first["ambiguous"] == ["Both banks"] and first["unmatched"] == ["Random gmail"]
    assert first["skipped"] == {"cancelled": 1, "all_day": 1, "declined": 1, "internal": 1}
    params = next(p for m, url, p in google.calls if url == gcal.EVENTS_URL)
    assert params["singleEvents"] == "true" and params["orderBy"] == "startTime" and "timeMax" in params

    acme_notes = client.get(f"/api/sales/deals/{acme['id']}", headers=_headers(member)).json()["interactions"]
    assert len(acme_notes) == 1 and acme_notes[0]["kind"] == "meeting"
    text = acme_notes[0]["text"]
    assert text.startswith("Acme pilot review") and "pilot & pricing" in text and "<p>" not in text
    assert "Attendees: " in text and "Priya <priya@acmebank.example>" in text and "resource.calendar" not in text
    beta_notes = client.get(f"/api/sales/deals/{beta['id']}", headers=_headers(member)).json()["interactions"]
    assert [n["text"].split("\n")[0] for n in beta_notes] == ["Beta intro (Fireflies)"]

    second = run()
    assert second["logged"] == 0 and second["already_logged"] == 3, second
    # The expired access token was refreshed and kept (encrypted) for the next run.
    db = SessionLocal()
    try:
        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            assert store.connection_values(db, store.get_connection(db, "google_calendar"))["access_token"] == ACCESS + "-new"
    finally:
        db.close()


def test_a_refused_grant_takes_the_member_out_of_the_daily_sync(team, client, oauth_client, google):
    from app.pipelines.scheduler import members_with
    from app.workspaces import in_workspace

    member = team["member"]
    google.token_error = "invalid_grant"
    db = SessionLocal()
    try:
        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            store.save_connection(db, "google_calendar", {"refresh_token": REFRESH, "email": member.email}, status="connected")
        with in_workspace(db, member.workspace_id):  # the daily sync acts for nobody
            assert member.user_id in members_with(db, member.workspace_id, ("google_calendar",))
        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            result = gcal.sync_member(db, member.user_id, member.email)
            assert result["status"] == "failed" and "again" in result["error"]
            assert store.get_connection(db, "google_calendar").status == "error"
        with in_workspace(db, member.workspace_id):
            assert member.user_id not in members_with(db, member.workspace_id, ("google_calendar",))
    finally:
        db.close()


def test_the_calendar_sync_waits_for_a_running_fireflies_sync(team):
    from app.workspaces import in_workspace

    member = team["member"]
    db = SessionLocal()
    try:
        with in_workspace(db, member.workspace_id, user_id=member.user_id):
            assert gcal.wait_for_fireflies(db, member.user_id, timeout=0) is True
            db.add(Run(kind=f"fireflies-sync:u{member.user_id}", task="fireflies-sync", status="running", created_by_user_id=member.user_id))
            db.commit()
            naps: list[float] = []
            assert gcal.wait_for_fireflies(db, member.user_id, timeout=0.05, poll=0.01, sleep=naps.append) is False and naps
    finally:
        db.close()
