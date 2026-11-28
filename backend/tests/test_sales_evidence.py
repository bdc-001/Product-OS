"""Sales evidence (docs/sales-deal-desk-plan.md, phase 2): sources and review, the daily Fireflies/Calendar syncs,
"Refresh sources" (Calendar → Fireflies, Gmail, HubSpot), Fireflies budgets, evidence uploads, Gmail through the
workspace's own Google sign-in app, and deleted HubSpot deals. Every provider call is faked."""

import io
import uuid
import zipfile
from datetime import datetime, timedelta

import httpx
import pytest

from app import context
from app.config import settings
from app.database import SessionLocal
from app.models import Run, SalesDeletedDeal, SalesMeetingCheck, SalesRecovery, SalesSource, SalesUpload
from app.services import fireflies, gmail, google_app, google_calendar as gcal, hubspot, sales_evidence, sales_limits
from app.services import sales_recovery, sales_uploads
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


@pytest.fixture
def team(native, client):
    slug = f"evid-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "admin", "member")}


def _h(who):
    return _headers(who)


def _deal(client, who, company="Acme Bank", email="priya@acmebank.example", **extra):
    body = {"company": company, "use_case": "Collections QA", "contact_name": "Priya Shah", "contact_email": email, **extra}
    response = client.post("/api/sales/deals", headers=_h(who), json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _in(who, fn, *args, **kwargs):
    db = SessionLocal()
    try:
        with in_workspace(db, who.workspace_id, user_id=who.user_id, user_email=who.email):
            return fn(db, *args, **kwargs)
    finally:
        db.close()


def _sources(client, who, deal_id, status="all"):
    return client.get(f"/api/sales/deals/{deal_id}/sources?status={status}", headers=_h(who)).json()["sources"]


MEETINGS = lambda team: [  # noqa: E731
    {"id": "m1", "title": "Acme pilot review", "date": 1795000000000,
     "meeting_attendees": [{"email": "priya@acmebank.example"}, {"email": team["member"].email}],
     "summary": {"overview": "Pilot is on track.", "action_items": "Send pricing"}},
    {"id": "m2", "title": "Beta intro", "date": 1795000000000, "participants": ["cfo@beta.example"]},             # domain only
    {"id": "m3", "title": "Both banks", "date": 1795000000000, "participants": ["priya@acmebank.example, ravi@beta.example"]},
    {"id": "m4", "title": "Random gmail", "date": 1795000000000, "participants": ["x@gmail.com"]},                # nobody
]


def test_daily_fireflies_accepts_exact_matches_and_holds_the_rest_for_review(team, client, monkeypatch):
    acme = _deal(client, team["member"])
    beta = _deal(client, team["member"], company="Beta Finance", email="ravi@beta.example", separate=True)
    monkeypatch.setattr(fireflies, "transcripts", lambda key, since, *a, **k: MEETINGS(team))
    monkeypatch.setattr(fireflies, "api_key", lambda: "ff-key")
    first = _in(team["member"], fireflies.sync_member, team["member"].user_id, team["member"].email)
    assert first["logged"] == 1 and first["to_review"] == 2 and first["unmatched"] == ["Random gmail"], first

    acme_sources = _sources(client, team["member"], acme["id"])
    accepted = [s for s in acme_sources if s["status"] == "accepted"]
    assert [s["title"] for s in accepted] == ["Acme pilot review"] and accepted[0]["reason"] == "contact_email"
    # Only accepted evidence reaches the timeline.
    timeline = client.get(f"/api/sales/deals/{acme['id']}", headers=_h(team["member"])).json()["interactions"]
    assert len(timeline) == 1 and "Pilot is on track." in timeline[0]["text"]
    assert client.get(f"/api/sales/deals/{beta['id']}", headers=_h(team["member"])).json()["interactions"] == []

    review = client.get("/api/sales/review", headers=_h(team["member"])).json()["items"]
    by_title = {i["title"]: i for i in review}
    assert set(by_title) == {"Beta intro", "Both banks"}
    assert {d["deal_id"] for d in by_title["Both banks"]["deals"]} == {acme["id"], beta["id"]}
    assert by_title["Beta intro"]["deals"][0]["reason_label"].startswith("Someone from the company")
    assert client.get("/api/sales", headers=_h(team["member"])).json()["to_review"] == 2

    # Choosing a deal for "Both banks" rejects it on the other one and puts it on the timeline.
    on_beta = next(d for d in by_title["Both banks"]["deals"] if d["deal_id"] == beta["id"])
    confirmed = client.post(f"/api/sales/sources/{on_beta['source_id']}/confirm", headers=_h(team["member"]))
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "accepted"
    other = next(s for s in _sources(client, team["member"], acme["id"]) if s["title"] == "Both banks")
    assert other["status"] == "rejected" and other["status_reason"] == "Confirmed on another deal."
    assert any("Both banks" in i["text"] for i in client.get(f"/api/sales/deals/{beta['id']}", headers=_h(team["member"])).json()["interactions"])

    # Reading the same meetings again records nothing twice and never undoes a decision.
    again = _in(team["member"], fireflies.sync_member, team["member"].user_id, team["member"].email)
    assert again["logged"] == 0 and again["to_review"] == 0 and again["already_logged"] == 3
    assert next(s for s in _sources(client, team["member"], acme["id"]) if s["title"] == "Both banks")["status"] == "rejected"


def test_rejecting_an_accepted_source_removes_it_from_the_timeline_but_keeps_people_notes(team, client):
    deal = _deal(client, team["member"])
    note = client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(team["member"]),
                       json={"kind": "call", "occurred_at": datetime.utcnow().isoformat(), "text": "Priya asked for a pilot plan."})
    assert note.status_code == 200
    sources = _sources(client, team["member"], deal["id"])
    assert len(sources) == 1 and sources[0]["provider"] == "note" and sources[0]["status"] == "accepted"
    assert sources[0]["reason"] == "added" and "pilot plan" in sources[0]["snippet"]
    full = client.get(f"/api/sales/sources/{sources[0]['id']}", headers=_h(team["member"])).json()
    assert full["text"] == "Priya asked for a pilot plan."
    rejected = client.post(f"/api/sales/sources/{sources[0]['id']}/reject", headers=_h(team["member"]), json={"reason": "Wrong account"})
    assert rejected.json()["status"] == "rejected" and rejected.json()["status_reason"] == "Wrong account"
    # A person's own note stays on the timeline; it is only no longer evidence.
    assert len(client.get(f"/api/sales/deals/{deal['id']}", headers=_h(team["member"])).json()["interactions"]) == 1


def _event(event_id, title, start, attendees, *, status="confirmed", hours=1):
    return {"id": event_id, "iCalUID": f"{event_id}@google.com", "status": status, "summary": title,
            "start": {"dateTime": start.isoformat() + "Z"}, "end": {"dateTime": (start + timedelta(hours=hours)).isoformat() + "Z"},
            "attendees": [{"email": a} for a in attendees]}


def _connect(who, provider, values):
    from app.connections import store

    def save(db):
        store.save_connection(db, provider, values)
        db.commit()
    _in(who, save)


def test_refresh_sources_finds_meetings_recordings_emails_and_crm_activity(team, client, monkeypatch):
    member = team["member"]
    deal = _deal(client, member)
    _deal(client, member, company="Beta Finance", email="ravi@beta.example", separate=True)
    monkeypatch.setattr(settings._base, "google_oauth_client_id", "client-1.apps.googleusercontent.com")
    monkeypatch.setattr(settings._base, "google_oauth_client_secret", "s")
    _connect(team["admin"], "google_app", {"client_id": "ws-1.apps.googleusercontent.com", "client_secret": "s"})
    future = (datetime.utcnow() + timedelta(hours=2)).isoformat()
    for provider in ("google_calendar", "gmail"):
        _connect(member, provider, {"email": member.email, "refresh_token": "r", "access_token": "a", "expires_at": future})
    _connect(member, "fireflies", {"api_key": "ff-key", "plan": "pro"})

    past = datetime.utcnow() - timedelta(days=3)
    events = [
        _event("e1", "Acme pilot review", past, ["priya@acmebank.example", member.email]),          # contact: accepted
        _event("e2", "Acme security call", past - timedelta(days=1), ["ciso@acmebank.example"]),    # domain: pending
        _event("e3", "Team prep", past, [member.email]),                                           # internal only
        _event("e4", "Old cancelled", past, ["priya@acmebank.example"], status="cancelled"),
        _event("e5", "Next steps", datetime.utcnow() + timedelta(days=5), ["priya@acmebank.example"]),  # upcoming
    ]
    asked: list[str] = []
    # Two calendars: the primary and a shared team calendar that holds a copy of the same review (read once).
    monkeypatch.setattr(gcal, "calendars", lambda token: ([{"id": "primary", "summary": "Mine", "primary": True},
                                                           {"id": "team@group.example", "summary": "Team", "primary": False}], []))

    def fake_events(token, since, until, calendar_id="primary", **k):
        asked.append(k.get("query"))
        return events if calendar_id == "primary" else [{**events[0], "id": "e1-copy"}]
    monkeypatch.setattr(gcal, "events", fake_events)
    recording = {"id": "ff1", "title": "Acme pilot review", "date": int(past.timestamp() * 1000),
                 "meeting_attendees": [{"email": "priya@acmebank.example"}]}
    monkeypatch.setattr(fireflies, "transcripts", lambda key, since, until=None, **k: [recording])
    monkeypatch.setattr(fireflies, "transcript", lambda key, tid, **k: {**recording, "sentences": [
        {"speaker_name": "Priya", "text": "We need the pilot live by March."}, {"speaker_name": "Member", "text": "Agreed."}]})
    messages = {
        "g1": {"id": "g1", "threadId": "t1", "labelIds": ["INBOX"], "internalDate": str(int(past.timestamp() * 1000)),
               "payload": {"headers": [{"name": "From", "value": "Priya Shah <priya@acmebank.example>"},
                                       {"name": "To", "value": member.email}, {"name": "Subject", "value": "Pricing question"}],
                           "mimeType": "multipart/alternative", "parts": [
                               {"mimeType": "text/html", "body": {"data": "PHA-V2hhdCBkb2VzIHRoZSBwaWxvdCBjb3N0PzwvcD48c2NyaXB0PmFsZXJ0KDEpPC9zY3JpcHQ-"}}]}},
        "g2": {"id": "g2", "threadId": "t2", "labelIds": ["SENT"], "internalDate": str(int(past.timestamp() * 1000)),
               "payload": {"headers": [{"name": "From", "value": member.email}, {"name": "To", "value": "colleague@acme.example"},
                                       {"name": "Subject", "value": "Internal: Acme Bank notes"}],
                           "mimeType": "text/plain", "body": {"data": "SW50ZXJuYWwgb25seQ"}}},
    }
    monkeypatch.setattr(gmail, "search", lambda token, q, limit=30: (list(messages), False))
    monkeypatch.setattr(gmail, "message", lambda token, mid: messages[mid])

    queued = client.post(f"/api/sales/deals/{deal['id']}/recover", headers=_h(member), json={})
    assert queued.status_code == 200 and queued.json()["run"]["status"] == "queued"
    _in(member, lambda db: db.query(Run).filter(Run.kind == f"sales-recover:d{deal['id']}").delete() and db.commit())

    result = _in(member, lambda db: sales_recovery.recover(db, deal["id"], starter_id=member.user_id))
    assert result["status"] in ("done", "partial"), result
    assert "priya@acmebank.example" in asked and "Acme Bank" in asked
    listed = _sources(client, member, deal["id"])
    sources = {s["title"]: s for s in listed if s["provider"] != "fireflies"}
    assert sources["Acme pilot review"]["status"] == "accepted"
    assert sources["Acme security call"]["status"] == "pending" and sources["Acme security call"]["reason"] == "company_domain"
    assert "Team prep" not in sources and "Old cancelled" not in sources
    assert sources["Next steps"]["upcoming"] is True
    transcript = next(s for s in _sources(client, member, deal["id"]) if s["provider"] == "fireflies")
    assert transcript["status"] == "accepted" and transcript["reason"] == "calendar_meeting" and transcript["kind"] == "transcript"
    full = client.get(f"/api/sales/sources/{transcript['id']}", headers=_h(member)).json()["text"]
    assert "Priya: We need the pilot live by March." in full
    assert sources["Pricing question"]["status"] == "accepted" and sources["Pricing question"]["direction"] == "inbound"
    email_text = client.get(f"/api/sales/sources/{sources['Pricing question']['id']}", headers=_h(member)).json()["text"]
    assert "What does the pilot cost?" in email_text and "alert" not in email_text
    assert "Internal: Acme Bank notes" not in sources  # only the team: never customer evidence

    recovery = client.get(f"/api/sales/deals/{deal['id']}/recovery", headers=_h(member)).json()
    by = {p["provider"]: p for p in recovery["providers"]}
    assert by["calendar"]["searched"]["accounts"] == [member.email] and by["fireflies"]["searched"]["found"] == 1
    assert [(c["calendar"], c["status"]) for c in by["calendar"]["searched"]["calendars"]] == [("Mine", "read"), ("Team", "read")]
    assert by["calendar"]["coverage"]["complete"] is True and not any("primary" in w for w in by["calendar"]["coverage"]["warnings"])
    assert len([s for s in listed if s["title"] == "Acme pilot review" and s["provider"] == "calendar"]) == 1  # one meeting, two calendars
    assert by["hubspot"]["status"] == "skipped" and by["gmail"]["status"] == "done"
    assert recovery["fireflies_budget"]["plan"] == "pro" and recovery["fireflies_budget"]["daily_limit"] == 500

    # A second refresh adds nothing, and a meeting cancelled since then is retired from the timeline.
    events[0] = {**events[0], "status": "cancelled"}
    _in(member, lambda db: sales_recovery.recover(db, deal["id"], starter_id=member.user_id))
    after = {s["title"]: s for s in _sources(client, member, deal["id"]) if s["provider"] != "fireflies"}
    assert len(_sources(client, member, deal["id"])) == len(listed)
    assert after["Acme pilot review"]["status"] == "retired"
    assert not any(i["text"].startswith("Acme pilot review\n") for i in client.get(f"/api/sales/deals/{deal['id']}", headers=_h(member)).json()["interactions"] if "Attendees" in i["text"])


def test_fireflies_meetings_cool_down_and_a_spent_budget_waits(team, client, monkeypatch):
    member = team["member"]
    deal = _deal(client, member)
    _connect(member, "fireflies", {"api_key": "ff-key", "plan": "free"})
    past = datetime.utcnow() - timedelta(days=2)

    def seed(db):
        found = gcal.found_event(_event("e1", "Acme review", past, ["priya@acmebank.example"]),
                                 [{"email": "priya@acmebank.example"}], member.user_id, set())
        sales_evidence.record(db, deal["id"], found, status="accepted", reason="contact_email")
        db.commit()
    _in(member, seed)
    calls = []
    monkeypatch.setattr(fireflies, "transcripts", lambda key, since, until=None, **k: calls.append(1) or [])

    first = _in(member, lambda db: sales_recovery.fireflies_step(db, db.get(__import__("app.models", fromlist=["SalesDeal"]).SalesDeal, deal["id"]),
                                                                 [(member.user_id, member.email)], lambda *a: None, None))
    assert first["status"] == "done" and first["checked"] == 1 and len(calls) == 1
    check = _in(member, lambda db: db.query(SalesMeetingCheck).one())
    assert check.status == "not_found" and check.next_check_at > datetime.utcnow() + timedelta(hours=20)  # older meeting: 24 h
    second = _in(member, lambda db: sales_recovery.fireflies_step(db, db.get(__import__("app.models", fromlist=["SalesDeal"]).SalesDeal, deal["id"]),
                                                                  [(member.user_id, member.email)], lambda *a: None, None))
    assert second["due"] == 0 and len(calls) == 1  # cooling down: no request

    # Free plan: 50 requests in any 24 hours (a rolling window, never a reset at midnight UTC).
    monkeypatch.setattr(sales_limits, "SPACING", 0.0)
    start = datetime(2026, 11, 20, 22, 30)

    def spend(db):
        for i in range(sales_limits.DAILY["free"]):
            sales_limits.take(member.user_id, "fireflies", "free", now=start + timedelta(minutes=i), sleep=lambda s: None)
        # Past midnight the budget is still spent: the requests of 22:00-23:59 count until 24 hours later.
        with pytest.raises(sales_limits.ProviderWaiting) as waiting:
            sales_limits.take(member.user_id, "fireflies", "free", now=start + timedelta(hours=3), sleep=lambda s: None)
        return waiting.value
    waiting = _in(member, spend)
    assert waiting.until == datetime(2026, 11, 21, 22, 0)
    status = _in(member, lambda db: sales_limits.status(db, member.user_id, "fireflies", "free", now=start + timedelta(hours=3)))
    assert status["used_today"] == 50 and status["daily_limit"] == 50 and status["waiting_until"] == "2026-11-21T22:00:00Z"
    # Once those hours leave the window, requests go again.
    _in(member, lambda db: sales_limits.take(member.user_id, "fireflies", "free", now=datetime(2026, 11, 21, 23, 45), sleep=lambda s: None))


def test_hubspot_activities_are_accepted_only_for_their_own_deal(team, client, monkeypatch):
    member = team["member"]
    deal = _deal(client, member)

    def link(db):
        from app.models import SalesDeal
        db.get(SalesDeal, deal["id"]).hubspot_deal_id = "9001"
        db.commit()
    _in(member, link)
    monkeypatch.setattr(hubspot, "connected", lambda: True)
    monkeypatch.setattr(hubspot, "deal_activities", lambda deal_id: ([
        {"type": "notes", "id": "n1", "kind": "note", "title": "", "text": "Budget approved for Q3.", "when": datetime(2026, 10, 1),
         "ends": None, "direction": "unknown", "from": "", "to": []},
        {"type": "emails", "id": "x1", "kind": "email", "title": "Re: proposal", "text": "Looks good.", "when": datetime(2026, 10, 2),
         "ends": None, "direction": "inbound", "from": "priya@acmebank.example", "to": [member.email]},
    ], ["HubSpot calls could not be read: HubSpot refused access (HTTP 403)."]))
    result = _in(member, lambda db: sales_recovery.recover(db, deal["id"], providers=["hubspot"], starter_id=member.user_id))
    assert result["providers"]["hubspot"]["accepted"] == 2 and result["providers"]["hubspot"]["warnings"]
    sources = _sources(client, member, deal["id"], "accepted")
    assert {s["reason"] for s in sources} == {"crm_association"} and {s["provider"] for s in sources} == {"hubspot"}
    coverage = {p["provider"]: p for p in client.get(f"/api/sales/deals/{deal['id']}/recovery", headers=_h(member)).json()["providers"]}
    assert coverage["hubspot"]["coverage"]["complete"] is False  # a type could not be read: not proof of silence


def _docx(text: str) -> bytes:
    from docx import Document

    buffer = io.BytesIO()
    document = Document()
    document.add_paragraph(text)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Seats", "120"
    document.save(buffer)
    return buffer.getvalue()


def _pdf(text: str) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(text=text)
    return bytes(pdf.output())


def test_uploads_are_checked_by_their_bytes_and_read_into_accepted_sources(team, client, monkeypatch):
    member = team["member"]
    deal = _deal(client, member)

    def upload(name, data, **form):
        return client.post(f"/api/sales/deals/{deal['id']}/uploads", headers=_h(member), files={"file": (name, data)}, data=form)

    assert upload("notes.exe", b"MZ").status_code == 422
    assert "not a PDF" in upload("fake.pdf", b"hello").json()["detail"]
    assert "too large" in upload("big.txt", b"a" * (200 * 1024 + 1)).json()["detail"]
    assert upload("empty.md", b"").status_code == 422
    future = (datetime.utcnow() + timedelta(days=1)).isoformat()
    assert upload("notes.txt", b"x", occurred_at=future).status_code == 422

    created = {}
    for name, data in (("call-notes.md", "Priya: the board meets in May.".encode()), ("brief.docx", _docx("Decision by May")),
                       ("minutes.pdf", _pdf("Pilot scope agreed"))):
        response = upload(name, data, note="From the customer")
        assert response.status_code == 200, response.text
        created[name] = response.json()
        assert created[name]["status"] == "queued"
    for name, row in created.items():
        result = _in(member, sales_uploads.extract, row["id"])
        assert result["ok"], (name, result)
    sources = {s["title"]: s for s in _sources(client, member, deal["id"], "accepted")}
    assert set(sources) == {"call-notes.md", "brief.docx", "minutes.pdf"} and {s["provider"] for s in sources.values()} == {"upload"}
    assert "Seats | 120" in client.get(f"/api/sales/sources/{sources['brief.docx']['id']}", headers=_h(member)).json()["text"]
    assert "Pilot scope agreed" in client.get(f"/api/sales/sources/{sources['minutes.pdf']['id']}", headers=_h(member)).json()["text"]
    original = client.get(f"/api/sales/uploads/{created['call-notes.md']['id']}/file", headers=_h(member))
    assert original.status_code == 200 and original.content.startswith(b"Priya") and original.headers["x-content-type-options"] == "nosniff"

    # A recording without a speech-to-text model fails with the setup step, and can be retried without uploading again.
    wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40
    recorded = upload("call.wav", wav).json()
    failed = _in(member, sales_uploads.extract, recorded["id"])
    assert not failed["ok"] and "Speech-to-text is not set up" in failed["error"]
    retried = client.post(f"/api/sales/uploads/{recorded['id']}/retry", headers=_h(member))
    assert retried.status_code == 200 and retried.json()["status"] == "queued"

    # A screenshot needs the workspace's AI models.
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    refused = upload("chat.png", png)
    assert refused.status_code == 409 and refused.json()["code"] == "ai_not_configured"


def test_gmail_connects_through_the_workspaces_own_google_app(team, client, monkeypatch):
    member, admin = team["member"], team["admin"]
    assert client.post("/api/connections/gmail/authorize", headers=_h(member)).status_code == 409  # no app yet
    listed = client.get("/api/connections", headers=_h(admin)).json()
    assert listed["google_app_redirect_uri"].endswith("/api/connections/gmail/callback")
    gmail_view = next(p for p in listed["providers"] if p["id"] == "gmail")
    assert gmail_view["personal"] and gmail_view["unavailable"].startswith("An admin must first add")

    calls = []

    def fake_post(url, data=None, **kwargs):
        calls.append(dict(data or {}))
        if data.get("code") == "loop-client-check":
            return httpx.Response(400, json={"error": "invalid_grant" if data["client_secret"] == "right" else "invalid_client"})
        return httpx.Response(200, json={"access_token": "ya29.gmail", "expires_in": 3599, "refresh_token": "1//gm",
                                         "scope": f"openid email {gmail.SCOPE}"})
    monkeypatch.setattr("app.clients.http.post", fake_post)
    monkeypatch.setattr(gmail, "profile", lambda token: member.email)
    wrong = client.put("/api/connections/google_app", headers=_h(admin),
                       json={"values": {"client_id": "abc.apps.googleusercontent.com", "client_secret": "wrong"}})
    assert wrong.status_code == 200 and wrong.json()["test"]["ok"] is False
    saved = client.put("/api/connections/google_app", headers=_h(admin),
                       json={"values": {"client_id": "abc.apps.googleusercontent.com", "client_secret": "right"}})
    assert saved.json()["test"]["ok"] is True
    assert client.put("/api/connections/google_app", headers=_h(member), json={"values": {"client_id": "x"}}).status_code in (403, 404)

    started = client.post("/api/connections/gmail/authorize", headers=_h(member))
    assert started.status_code == 200
    url = started.json()["url"]
    assert "client_id=abc.apps.googleusercontent.com" in url and "gmail.readonly" in url
    state = url.split("state=")[1].split("&")[0]
    from urllib.parse import unquote
    back = client.get(f"/api/connections/gmail/callback?state={unquote(state)}&code=c1", follow_redirects=False)
    assert back.status_code == 302 and "status=connected" in back.headers["location"], back.headers["location"]
    replay = client.get(f"/api/connections/gmail/callback?state={unquote(state)}&code=c1", follow_redirects=False)
    assert "status=error" in replay.headers["location"]  # single use
    assert client.put("/api/connections/gmail", headers=_h(member), json={"values": {"refresh_token": "typed"}}).status_code == 400
    mine = next(p for p in client.get("/api/connections?scope=personal", headers=_h(member)).json()["providers"] if p["id"] == "gmail")
    assert mine["connections"][0]["connected"]
    theirs = next(p for p in client.get("/api/connections?scope=personal", headers=_h(admin)).json()["providers"] if p["id"] == "gmail")
    assert not theirs["connections"][0]["connected"]  # each member's own mailbox


def test_gmail_queries_and_message_parsing():
    clues = {"emails": ["priya@acmebank.example"], "seen_emails": [], "names": ["Priya Shah"], "companies": ["Acme Bank"],
             "domains": ["acmebank.example"], "deal_names": ["Collections QA"], "titles": ["Acme pilot review", "QBR"]}
    queries = {q["label"]: q["q"] for q in gmail.queries(clues)}
    assert "from:priya@acmebank.example" in queries["people"] and '"Priya Shah"' in queries["people"]
    assert '"Acme Bank"' in queries["company"] and "from:acmebank.example" in queries["company"]
    assert queries["meetings"] == '{"Acme pilot review"}'  # titles under 6 characters are too vague
    found = gmail.parse({"id": "m", "labelIds": ["SENT"], "payload": {"headers": [
        {"name": "From", "value": "me@team.example"}, {"name": "To", "value": "A <a@acmebank.example>, b@team.example"},
        {"name": "Subject", "value": "Hi"}], "mimeType": "text/plain", "body": {"data": "SGVsbG8"}}}, "me@team.example", {"team.example"}, 1)
    assert found.direction == "outbound" and found.text.endswith("Hello")
    assert [(p["email"], p["internal"]) for p in found.participants] == [("me@team.example", True), ("a@acmebank.example", False), ("b@team.example", True)]


def test_a_deleted_hubspot_deal_is_not_imported_again_by_the_daily_sync(team, client, monkeypatch):
    from tests.test_sales import _hubspot_setup, _snap

    admin = team["admin"]
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda deal_id, sl, pl, portal: _snap(deal_id, sl, pl, portal))
    monkeypatch.setattr(hubspot, "search_deals", lambda *a, **k: [{"id": "501", "properties": {"dealstage": "s1", "pipeline": "p1"}}])
    monkeypatch.setattr(hubspot, "batch_read_deals", lambda ids: [])
    from app.services.sales_sync import sync_hubspot

    assert _in(admin, sync_hubspot)["created"] == 1
    deal = client.get("/api/sales/deals", headers=_h(admin)).json()["deals"][0]
    assert client.request("DELETE", f"/api/sales/deals/{deal['id']}", headers=_h(admin), json={"confirmation": "DELETE", "company": deal["company"], "use_case": deal["use_case"]}).json()["deleted"]
    assert _in(admin, lambda db: db.query(SalesDeletedDeal).count()) == 1
    assert _in(admin, sync_hubspot)["created"] == 0
    assert client.get("/api/sales/deals", headers=_h(admin)).json()["deals"] == []
    pulled = client.post("/api/sales/hubspot/import", headers=_h(admin), json={"ids": ["501"]})
    assert pulled.status_code == 200 and pulled.json()["created"] == 1
    assert _in(admin, lambda db: db.query(SalesDeletedDeal).count()) == 0


def test_sales_work_uses_the_sales_model_group():
    from app.services.workspace import ROUTE_KEYS, route_key_for

    assert "sales" in ROUTE_KEYS and route_key_for(sales_uploads.VISION_SURFACE) == "sales"


def test_sales_evidence_is_isolated_per_workspace(team, client, native):
    deal = _deal(client, team["member"])
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(team["member"]),
                json={"kind": "note", "occurred_at": datetime.utcnow().isoformat(), "text": "Private to this workspace"})
    source = _sources(client, team["member"], deal["id"])[0]
    outsider = signed_in(f"other-{uuid.uuid4().hex[:6]}", "owner")
    assert client.get(f"/api/sales/sources/{source['id']}", headers=_h(outsider)).status_code == 404
    assert client.post(f"/api/sales/sources/{source['id']}/reject", headers=_h(outsider), json={}).status_code == 404
    assert client.get("/api/sales/review", headers=_h(outsider)).json()["items"] == []


def test_the_deal_shows_its_hubspot_record_and_the_edits_loop_keeps(team, client, monkeypatch):
    from tests.test_sales import _hubspot_setup, _snap

    admin = team["admin"]
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda deal_id, sl, pl, portal: _snap(deal_id, sl, pl, portal))
    assert client.post("/api/sales/hubspot/import", headers=_h(admin), json={"ids": ["777"]}).json()["created"] == 1
    deal = client.get("/api/sales/deals", headers=_h(admin)).json()["deals"][0]
    shown = client.get(f"/api/sales/deals/{deal['id']}", headers=_h(admin)).json()["hubspot"]
    assert shown["deal_id"] == "777" and shown["kept_edits"] == []
    client.patch(f"/api/sales/deals/{deal['id']}", headers=_h(admin), json={"name": "Renewal (our name)"})
    shown = client.get(f"/api/sales/deals/{deal['id']}", headers=_h(admin)).json()["hubspot"]
    assert shown["kept_edits"] == [{"field": "Name", "loop": "Renewal (our name)", "hubspot": "Deal 777"}]
    # Refreshing keeps the edit (the panel explains why HubSpot no longer changes it).
    client.post("/api/sales/hubspot/import", headers=_h(admin), json={"ids": ["777"]})
    assert client.get(f"/api/sales/deals/{deal['id']}", headers=_h(admin)).json()["name"] == "Renewal (our name)"


def _found(external_id="gcal:x1", **extra):
    return sales_evidence.Found(provider="calendar", external_id=external_id, kind="meeting", title="Review",
                                text="Agenda", occurred_at=datetime.utcnow() - timedelta(days=1), **extra)


def test_evidence_rules_hold_across_deals_retirement_and_races(team, client):
    member = team["member"]
    a = _deal(client, member)
    b = _deal(client, member, company="Beta Finance", email="ravi@beta.example", separate=True)

    def scenario(db):
        from app.models import SalesSource as S

        # Pending on A (a weak match), then an exact match on B: B accepts it and A's copy leaves Review.
        sales_evidence.record(db, a["id"], _found(), status="pending", reason="company_name")
        sales_evidence.record(db, b["id"], _found(), status="accepted", reason="contact_email")
        db.commit()
        rows = {r.deal_id: r.status for r in db.query(S).filter(S.external_id == "gcal:x1").all()}
        assert rows == {a["id"]: "rejected", b["id"]: "accepted"}
        # A cancelled meeting retires the accepted copy but keeps a person's rejection; restored, it comes back.
        for row in db.query(S).filter(S.external_id == "gcal:x1").all():
            sales_evidence.retire(db, row, "The meeting was cancelled.")
        db.commit()
        rows = {r.deal_id: r.status for r in db.query(S).filter(S.external_id == "gcal:x1").all()}
        assert rows == {a["id"]: "rejected", b["id"]: "retired"}
        _, outcome = sales_evidence.record(db, b["id"], _found(), status="accepted", reason="contact_email")
        db.commit()
        assert outcome == "updated" and db.query(S).filter(S.deal_id == b["id"], S.external_id == "gcal:x1").one().status == "accepted"
        # A future meeting is recorded but not on the timeline yet.
        upcoming = sales_evidence.Found(provider="calendar", external_id="gcal:future", kind="meeting", title="Next",
                                        text="Next", occurred_at=datetime.utcnow() + timedelta(days=3))
        sales_evidence.record(db, b["id"], upcoming, status="accepted", reason="contact_email")
        db.commit()
        # Another run inserted the same item first: the insert falls back to refreshing that row.
        other = SessionLocal()
        try:
            with context.use(context.current()):
                other.add(S(deal_id=a["id"], provider="calendar", external_id="gcal:race", kind="meeting", title="Race",
                            text="first", status="pending", participants=[], meta={}))
                other.commit()
        finally:
            other.close()
        source, outcome = sales_evidence.record(db, a["id"], _found("gcal:race"), status="pending", reason="company_name")
        db.commit()
        assert outcome == "updated" and source.text == "Agenda"
    _in(member, scenario)
    timeline = client.get(f"/api/sales/deals/{b['id']}", headers=_h(member)).json()["interactions"]
    assert [i["text"].split("\n")[0] for i in timeline] == ["Review"]  # the future meeting waits for its date


def test_an_item_that_fits_another_deal_is_filed_there_not_here(team, client, monkeypatch):
    member = team["member"]
    a = _deal(client, member)
    b = _deal(client, member, company="Beta Finance", email="ravi@beta.example", separate=True)

    def run(db):
        from app.models import SalesDeal
        deal = db.get(SalesDeal, a["id"])
        stats = sales_recovery.Stats()
        found = sales_evidence.Found(provider="gmail", external_id="email:1", kind="email", title="Acme Bank and Beta",
                                     text="Talking about Acme Bank", participants=[{"email": "ravi@beta.example", "internal": False}])
        sales_recovery._place(db, deal, sales_recovery._matcher_for(db, member.email), found, {"ravi@beta.example"},
                              sales_evidence.deal_clues(db, deal), stats)
        db.commit()
        return stats
    stats = _in(member, run)
    assert stats.get("elsewhere") == 1
    assert _sources(client, member, a["id"]) == []
    assert _sources(client, member, b["id"])[0]["status"] == "accepted"


def test_one_email_in_two_mailboxes_is_one_source():
    headers = [{"name": "Message-ID", "value": "<abc@mail.example>"}, {"name": "From", "value": "x@acmebank.example"}]
    first = gmail.parse({"id": "gm-1", "payload": {"headers": headers}}, "a@team.example", {"team.example"}, 1)
    second = gmail.parse({"id": "gm-2", "payload": {"headers": headers}}, "b@team.example", {"team.example"}, 2)
    assert first.external_id == second.external_id and first.external_id.startswith("email:")
    assert first.meta["gmail_id"] == "gm-1"


def test_a_stalled_upload_can_be_retried(team, client):
    member = team["member"]
    deal = _deal(client, member)
    row = client.post(f"/api/sales/deals/{deal['id']}/uploads", headers=_h(member), files={"file": ("n.txt", b"Hello there")}).json()

    def crash(db):
        upload = db.get(SalesUpload, row["id"])
        upload.status = "extracting"  # the worker died while reading
        db.query(Run).filter(Run.kind == sales_uploads.run_kind(upload.id)).delete()
        db.commit()
    _in(member, crash)
    listed = client.get(f"/api/sales/deals/{deal['id']}/uploads", headers=_h(member)).json()["uploads"][0]
    assert listed["status"] == "extracting" and listed["stalled"] is True
    retried = client.post(f"/api/sales/uploads/{row['id']}/retry", headers=_h(member))
    assert retried.status_code == 200 and retried.json()["status"] == "queued"
    assert client.post(f"/api/sales/uploads/{row['id']}/retry", headers=_h(member)).status_code == 409  # queued now


def test_a_word_file_that_unpacks_too_large_is_refused():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<w:document/>")
        archive.writestr("word/media/big.bin", b"\x00" * (sales_uploads.MAX_DOCX_UNPACKED + 1))
    with pytest.raises(sales_uploads.UploadRefused):
        sales_uploads._docx(buffer.getvalue())


def test_screenshots_and_recordings_are_read_by_the_model_and_speech_to_text(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import httpx

    seen = {}

    def fake_chat(surface, system, payload, images=None, **kwargs):
        seen["vision"] = (surface, images[0]["media_type"], images[0]["data"][:8])
        return {"text": "Priya: can we start the pilot in May?"}
    monkeypatch.setattr("app.clients.llm.chat_json", fake_chat)
    png = tmp_path / "chat.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    text, method = sales_uploads.read(SimpleNamespace(file_type="png"), png)
    assert method == "vision" and "pilot in May" in text and seen["vision"][1] == "image/png"

    # A recording: converted to 16 kHz mono WAV by ffmpeg (never another protocol), then sent to speech-to-text.
    monkeypatch.setattr("app.config.settings", SimpleNamespace(cartesia_api_key="k", cartesia_stt_model="stt-model"))
    monkeypatch.setattr("app.services.market.current", lambda: SimpleNamespace(main_language="en"))
    monkeypatch.setattr(sales_uploads.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    def fake_ffmpeg(args, **kwargs):
        seen["ffmpeg"] = args
        open(args[-1], "wb").write(b"RIFF....WAVE")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(sales_uploads.subprocess, "run", fake_ffmpeg)

    def fake_post(url, headers=None, data=None, files=None, timeout=None):
        seen["stt"] = (url, data["model"], headers["Authorization"])
        return httpx.Response(200, json={"text": "We need the audit report every Monday."})
    monkeypatch.setattr("app.clients.http.post", fake_post)
    mp3 = tmp_path / "call.mp3"
    mp3.write_bytes(b"ID3" + b"\x00" * 64)
    text, method = sales_uploads.read(SimpleNamespace(file_type="mp3"), mp3)
    assert method == "speech" and "every Monday" in text
    assert seen["stt"][1] == "stt-model" and "-protocol_whitelist" in seen["ffmpeg"] and "file" in seen["ffmpeg"]

    monkeypatch.setattr("app.clients.http.post", lambda *a, **k: httpx.Response(401, json={}))
    with pytest.raises(sales_uploads.UploadRefused, match="refused the key"):
        sales_uploads.read(SimpleNamespace(file_type="mp3"), mp3)


# Calendar coverage, clue revisits, retries, waiting work, the rolling Fireflies budget and the issue log (AC-4676 gaps)


def _calendar_ready(team, monkeypatch, *, fireflies_key=False):
    member = team["member"]
    monkeypatch.setattr(settings._base, "google_oauth_client_id", "client-1.apps.googleusercontent.com")
    monkeypatch.setattr(settings._base, "google_oauth_client_secret", "s")
    monkeypatch.setattr(sales_recovery, "_sleep", lambda seconds: None)
    future = (datetime.utcnow() + timedelta(hours=2)).isoformat()
    _connect(member, "google_calendar", {"email": member.email, "refresh_token": "r", "access_token": "a", "expires_at": future})
    if fireflies_key:
        _connect(member, "fireflies", {"api_key": "ff-key", "plan": "pro"})
    return member


def _recover(member, deal_id, providers):
    return _in(member, lambda db: sales_recovery.recover(db, deal_id, providers=providers, starter_id=member.user_id))


def test_calendar_queries_use_names_and_meeting_titles_within_the_cap():
    clues = {"emails": [f"p{i}@acme.example" for i in range(8)], "names": ["Priya Shah", "Ravi Kumar", "Third Person"],
             "companies": ["Acme Bank"], "titles": ["QBR", "Acme pilot review", "Pricing workshop"], "seen_emails": ["cfo@acme.example"]}
    queries = sales_recovery._calendar_queries(clues)
    assert len(queries) == sales_recovery.CALENDAR_QUERIES
    assert {"Priya Shah", "Ravi Kumar", "Acme Bank", "Acme pilot review", "Pricing workshop", "cfo@acme.example"} <= set(queries)
    assert "QBR" not in queries  # too short to search by


def test_one_calendar_that_fails_leaves_coverage_incomplete_and_the_others_are_read(team, client, monkeypatch):
    member = _calendar_ready(team, monkeypatch)
    deal = _deal(client, member)
    past = datetime.utcnow() - timedelta(days=3)
    monkeypatch.setattr(gcal, "calendars", lambda token: ([{"id": "primary", "summary": "Mine", "primary": True},
                                                           {"id": "broken@group.example", "summary": "Broken", "primary": False},
                                                           {"id": "team@group.example", "summary": "Team", "primary": False}], []))
    calls: dict[str, int] = {}

    def fake_events(token, since, until, calendar_id="primary", **k):
        calls[calendar_id] = calls.get(calendar_id, 0) + 1
        if calendar_id == "broken@group.example":
            raise gcal.GoogleCalendarError("Google Calendar could not find this calendar.", status=404)
        if calendar_id == "team@group.example":
            return [_event("t1", "Acme team sync", past, ["priya@acmebank.example"])]
        return []
    monkeypatch.setattr(gcal, "events", fake_events)
    result = _recover(member, deal["id"], ["calendar"])["providers"]["calendar"]
    assert result["status"] == "partial"
    assert [(c["calendar"], c["status"]) for c in result["calendars"]] == [("Mine", "read"), ("Broken", "failed"), ("Team", "read")]
    assert calls["broken@group.example"] == 1 + result.get("revisits", 0)  # a refusal (setup) is not tried again in a pass
    assert [s["title"] for s in _sources(client, member, deal["id"], "accepted")] == ["Acme team sync"]
    row = client.get(f"/api/sales/deals/{deal['id']}/recovery", headers=_h(member)).json()["providers"][0]
    assert row["coverage"]["complete"] is False and any("Broken" in w for w in row["coverage"]["warnings"])


def test_passing_outages_are_retried_and_rate_limits_wait(team, client, monkeypatch):
    member = _calendar_ready(team, monkeypatch)
    deal = _deal(client, member)
    monkeypatch.setattr(gcal, "calendars", lambda token: ([{"id": "primary", "summary": "Mine", "primary": True}], []))
    attempts = []

    def flaky(token, since, until, **k):
        attempts.append(k.get("query"))
        if len(attempts) == 1:
            raise gcal.GoogleCalendarError("Google Calendar request failed (HTTP 503).", status=503)
        return []
    monkeypatch.setattr(gcal, "events", flaky)
    assert _recover(member, deal["id"], ["calendar"])["providers"]["calendar"]["status"] == "done"
    assert attempts[0] == attempts[1]  # the same query, tried again

    until = datetime.utcnow() + timedelta(minutes=7)

    def limited(token, since, until_, **k):
        raise gcal.CalendarRateLimited(until)
    monkeypatch.setattr(gcal, "events", limited)
    result = _recover(member, deal["id"], ["calendar"])
    assert result["providers"]["calendar"]["status"] == "waiting" and result["status"] == "partial"
    row = _in(member, lambda db: db.query(SalesRecovery).filter(SalesRecovery.provider == "calendar").one())
    assert row.status == "waiting" and abs((row.next_check_at - until).total_seconds()) < 1

    # Gmail's "too many requests" waits too, instead of failing.
    from app.clients import http

    monkeypatch.setattr(http, "get", lambda url, **k: httpx.Response(429, headers={"Retry-After": "60"}, json={}))
    with pytest.raises(gmail.GmailRateLimited) as waiting:
        gmail.search("t", "q")
    assert waiting.value.until > datetime.utcnow()


def test_a_calendar_revisit_with_new_clues_looks_up_new_meetings_in_fireflies_in_the_same_run(team, client, monkeypatch):
    member = _calendar_ready(team, monkeypatch, fireflies_key=True)
    deal = _deal(client, member)
    first, second = datetime.utcnow() - timedelta(days=10), datetime.utcnow() - timedelta(days=4)
    monkeypatch.setattr(gcal, "calendars", lambda token: ([{"id": "primary", "summary": "Mine", "primary": True}], []))

    def fake_events(token, since, until, query="", **k):
        if query == "priya@acmebank.example":
            return [_event("e1", "Acme pilot review", first, ["priya@acmebank.example", "cfo@acmebank.example"])]
        if query == "cfo@acmebank.example":  # a clue only accepted evidence revealed
            return [_event("e2", "Acme budget call", second, ["priya@acmebank.example", "cfo@acmebank.example"])]
        return []
    monkeypatch.setattr(gcal, "events", fake_events)
    windows = []
    monkeypatch.setattr(fireflies, "transcripts", lambda key, since, until=None, **k: windows.append(since) or [])
    result = _recover(member, deal["id"], ["calendar", "fireflies"])["providers"]
    assert {s["title"] for s in _sources(client, member, deal["id"], "accepted")} == {"Acme pilot review", "Acme budget call"}
    assert result["fireflies"]["revisits"] == 1 and result["fireflies"]["checked"] == 2 and len(windows) == 2
    assert 1 <= result["calendar"]["revisits"] <= sales_recovery.MAX_REVISITS


def test_waiting_refreshes_are_queued_again_for_the_member_who_started_them(team, client, monkeypatch):
    from app.models import SalesDeal

    member = team["member"]
    deal = _deal(client, member)
    paused = _deal(client, member, company="Beta Finance", email="ravi@beta.example", separate=True)
    now = datetime.utcnow()

    def seed(db):
        started = Run(kind=f"sales-check:d{deal['id']}", task="sales-check", status="completed", created_at=now - timedelta(hours=2))
        db.add(started)
        db.flush()
        for deal_id in (deal["id"], paused["id"]):
            db.add(SalesRecovery(deal_id=deal_id, provider="fireflies", status="waiting", searched={}, coverage={},
                                 next_check_at=now - timedelta(minutes=1), run_id=started.id))
        db.add(SalesRecovery(deal_id=deal["id"], provider="gmail", status="waiting", searched={}, coverage={},
                             next_check_at=now + timedelta(hours=1), run_id=started.id))  # not due yet
        db.get(SalesDeal, paused["id"]).paused = True
        db.commit()
    _in(member, seed)
    # The sweep runs without a member (the scheduler): it acts for the member who started the waiting run.
    db = SessionLocal()
    try:
        with in_workspace(db, member.workspace_id):
            assert sales_recovery.resume_waiting(db, now)["queued"] == 1
            assert sales_recovery.resume_waiting(db, now)["queued"] == 0  # busy: never twice
    finally:
        db.close()
    runs = _in(member, lambda db: [(r.kind, r.params, r.created_by_user_id) for r in db.query(Run).filter(Run.task == "sales-recover").all()])
    assert runs == [(f"sales-recover:d{deal['id']}", {"deal_id": deal["id"], "providers": ["fireflies"]}, member.user_id)]


def test_the_fireflies_pacing_is_kept_in_the_database_and_the_connection_test_counts(team, client, monkeypatch):
    member = team["member"]
    slept = []
    t = datetime(2026, 11, 22, 10, 0, 0)
    _in(member, lambda db: sales_limits.take(member.user_id, "fireflies", "business", now=t, sleep=slept.append))
    # Another process (no shared memory) asking a moment later waits the rest of the gap.
    _in(member, lambda db: sales_limits.take(member.user_id, "fireflies", "business", now=t + timedelta(seconds=0.25), sleep=slept.append))
    assert slept and abs(slept[-1] - (sales_limits.SPACING - 0.25)) < 0.01
    monkeypatch.setattr(sales_limits, "SPACING", 60.0)
    with pytest.raises(sales_limits.ProviderWaiting):
        _in(member, lambda db: sales_limits.take(member.user_id, "fireflies", "business", now=t + timedelta(seconds=2), sleep=slept.append))
    assert _in(member, lambda db: sales_limits.used(db, member.user_id, "fireflies", now=t + timedelta(seconds=2))) == 2

    monkeypatch.setattr(sales_limits, "SPACING", 0.0)
    from app.connections import registry

    monkeypatch.setattr("app.clients.http.post", lambda url, **k: httpx.Response(200, json={"data": {"user": {"email": member.email}}}))
    before = _in(member, lambda db: sales_limits.used(db, member.user_id, "fireflies"))
    assert _in(member, lambda db: registry._test_fireflies({"api_key": "ff", "plan": "pro"})).ok
    assert _in(member, lambda db: sales_limits.used(db, member.user_id, "fireflies")) == before + 1


def test_failed_sales_runs_open_tickets_with_progress_and_unticketed_runs_are_listed(team, client):
    from app import failures
    from app.models import SalesIssue
    from app.services import sales_issues

    member, admin = team["member"], team["admin"]
    deal = _deal(client, member)

    def run_row(db, task, status="failed", **extra):
        row = Run(kind=f"{task}:d{deal['id']}" if task != "sales-import" else task, task=task, status=status,
                  params={"deal_id": deal["id"]} if task != "sales-import" else {"ids": ["1"]},
                  steps={"calendar": {"status": "done", "accepted": 2, "seq": 1}, "gmail": {"status": "failed", "error": "Gmail failed.", "seq": 2}},
                  error="HubSpot is not answering right now.", created_at=datetime.utcnow(), **extra)
        db.add(row)
        db.commit()
        return row.id

    run_id = _in(member, run_row, "sales-recover")
    failed = {"ok": False, "status": "failed", "error": "Google Calendar: Google Calendar request failed (HTTP 500)."}
    _in(member, lambda db: sales_issues.tracked("sales-recover", deal["id"], run_id, lambda: failed))
    with pytest.raises(failures.ServiceUnavailable):
        _in(member, lambda db: sales_issues.tracked("sales-recover", deal["id"], run_id,
                                                    lambda: (_ for _ in ()).throw(failures.ServiceUnavailable("Gmail"))))
    issues = _in(member, lambda db: [(i.step, i.state, i.attempts) for i in db.query(SalesIssue).order_by(SalesIssue.id).all()])
    assert len(issues) == 2 and {i[0] for i in issues} == {"recover"} and {i[1] for i in issues} == {"open"}
    assert issues[0][2][0]["run_id"] == run_id and issues[0][2][0]["progress"]["calendar"] == {"status": "done", "accepted": 2}
    _in(member, lambda db: sales_issues.tracked("sales-recover", deal["id"], run_id, lambda: {"ok": True, "status": "done"}))
    assert _in(member, lambda db: {i.state for i in db.query(SalesIssue).all()}) == {"resolved"}

    # A failed HubSpot pull (no deal: no ticket) and a run whose worker went away are listed from the runs.
    import_id = _in(member, run_row, "sales-import")
    orphan_id = _in(member, run_row, "sales-check", status="running", lease_expires_at=datetime.utcnow() - timedelta(minutes=5))
    listed = client.get("/api/sales/issues?state=all", headers=_h(admin)).json()
    by_run = {r["run_id"]: r for r in listed["runs"]}
    assert set(by_run) == {import_id, orphan_id}  # the ticketed run is not listed twice
    assert by_run[orphan_id]["state"] == "orphaned" and by_run[orphan_id]["deal_id"] == deal["id"] and by_run[orphan_id]["ticket"] == ""
    assert listed["issues"][0]["attempts"]
