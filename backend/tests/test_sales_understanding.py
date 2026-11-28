"""Deal understanding (docs/sales-deal-desk-plan.md, phase 3): the conversation gate, quotes checked word for word,
one repair, people merged with a person's edits kept, versions and staleness, digests of long evidence, the issue log
and the API. The model is faked (it answers from the passages it is given)."""

import uuid
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.failures import SetupRequired
from app.models import SalesAssessment, SalesDigest, SalesIssue, SalesPerson
from app.services import sales_evidence, sales_prepare, sales_understanding as su
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

DIMS = su.DIMENSIONS


@pytest.fixture
def team(native, client):
    slug = f"und-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "admin", "member")}


def _h(who):
    return _headers(who)


def _in(who, fn, *args, **kwargs):
    db = SessionLocal()
    try:
        with in_workspace(db, who.workspace_id, user_id=who.user_id, user_email=who.email):
            return fn(db, *args, **kwargs)
    finally:
        db.close()


def _deal(client, who):
    response = client.post("/api/sales/deals", headers=_h(who),
                           json={"company": "Acme Bank", "use_case": "Collections QA", "contact_name": "Priya Shah",
                                 "contact_email": "priya@acmebank.example"})
    return response.json()


def _note(client, who, deal_id, text):
    client.post(f"/api/sales/deals/{deal_id}/interactions", headers=_h(who),
                json={"kind": "call", "occurred_at": (datetime.utcnow() - timedelta(hours=1)).isoformat(), "text": text})


class FakeModel:
    """Answers from the passages it is given. `bad_first`: the first answer invents a quote (repaired the second time)."""

    def __init__(self, team_email: str, bad_first: bool = False):
        self.calls: list[str] = []
        self.team_email = team_email
        self.bad_first = bad_first

    def __call__(self, surface, system, payload, **kwargs):
        self.calls.append(surface)
        if surface == su.DIGEST_SURFACE:
            return {"passage_ids": [0, 1, 99, "x"]}
        p = payload["passages"][0]
        ref = {"passage": p["id"], "quote": p["text"][:40]}
        invented = {"passage": p["id"], "quote": "the budget is approved for next year"}
        first_bad = self.bad_first and len([c for c in self.calls if c == su.SURFACE]) == 1
        return {
            "relationship_state": "Engaged", "decision": "Choose a QA vendor for collections", "milestone": "Pilot sign-off",
            "thesis": "Priya wants faster audits.", "commercials": {"text": "Unknown", "evidence": []},
            "risks": [{"text": "Budget not confirmed", "severity": "high", "evidence": [invented if first_bad else ref]}],
            "people": [{"name": "Priya Shah", "email": "priya@acmebank.example", "affiliation": "customer", "role": "Head of QA",
                        "buying_role": "champion", "evidence": [ref]},
                       {"name": "Our Seller", "email": self.team_email, "affiliation": "customer", "buying_role": "decision_maker",
                        "evidence": [ref]},
                       {"name": "Made Up", "email": "ceo@invented.example", "affiliation": "customer", "evidence": [ref]}],
            "beliefs": [{"person": "account", "dimension": d, "state": "partial" if d == "problem" else "unknown",
                         "confidence": "medium", "evidence": [ref] if d == "problem" else []} for d in DIMS]
            + [{"person": "Priya Shah", "dimension": "urgency", "state": "strong", "confidence": "high", "evidence": [ref]},
               {"person": "Nobody", "dimension": "urgency", "state": "strong", "evidence": [ref]}],
            "facts": [{"text": "Priya called", "category": "explicit", "evidence": [ref]},
                      {"text": "Invented", "category": "explicit", "evidence": [invented]}],
            "timeline": [{"date": "2026-11-20", "event": "Call", "evidence": [ref]}],
            "unknowns": ["Budget owner"],
        }


def test_preparation_needs_a_conversation(team, client):
    member = team["member"]
    deal = _deal(client, member)
    with pytest.raises(SetupRequired):
        _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=FakeModel(member.email), sleep=lambda s: None)
    issue = _in(member, lambda db: db.query(SalesIssue).one())
    assert issue.category == "setup" and issue.step == "history" and issue.ticket.startswith("EX-")


def test_understanding_is_checked_saved_versioned_and_kept_current(team, client):
    member = team["member"]
    deal = _deal(client, member)
    _note(client, member, deal["id"], "Priya said the audit backlog is three weeks and she wants a pilot before March.")
    model = FakeModel(member.email, bad_first=True)
    result = _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=model, sleep=lambda s: None)
    assert result["status"] == "done" and result["steps"]["understand"]["repairs"] == 1 and model.calls.count(su.SURFACE) == 2

    shown = client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()
    a = shown["assessment"]
    assert a["version"] == 1 and a["status"] == "draft" and a["decision"].startswith("Choose")
    assert len([b for b in a["beliefs"] if b["person_id"] is None]) == 8
    assert {f["text"] for f in a["facts"]} == {"Priya called"}  # the invented quote was dropped, never saved
    assert a["coverage"]["dropped"] >= 1
    people = {p["name"]: p for p in shown["people"]}
    assert people["Priya Shah"]["buying_role"] == "champion" and people["Priya Shah"]["identity"] == "source-verified"
    assert people["Our Seller"]["affiliation"] == "own_team" and people["Our Seller"]["buying_role"] == "unknown"
    assert people["Made Up"]["email"] == ""  # an address no passage or contact shows is never kept
    assert str(a["facts"][0]["source_id"]) in a["sources"]

    # Same evidence: nothing is written again.
    again = _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=model, sleep=lambda s: None)
    assert again["steps"]["understand"]["status"] == "unchanged" and model.calls.count(su.SURFACE) == 2

    # A person's correction survives the next understanding; new evidence makes the current one stale.
    priya = people["Priya Shah"]
    client.patch(f"/api/sales/people/{priya['id']}", headers=_h(member), json={"role": "VP Quality", "buying_role": "decision_maker"})
    assert client.post(f"/api/sales/assessments/{a['id']}/accept", headers=_h(member)).status_code == 409  # stale now
    _note(client, member, deal["id"], "Priya confirmed the CFO owns the budget decision for the pilot.")
    _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=model, sleep=lambda s: None)
    shown = client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()
    assert shown["assessment"]["version"] == 2 and [v["status"] for v in shown["versions"]] == ["draft", "superseded"]
    priya = next(p for p in shown["people"] if p["name"] == "Priya Shah")
    assert priya["role"] == "VP Quality" and priya["buying_role"] == "decision_maker"
    accepted = client.post(f"/api/sales/assessments/{shown['assessment']['id']}/accept", headers=_h(member))
    assert accepted.json()["status"] == "accepted"

    # Rejecting evidence makes the accepted understanding stale.
    note = next(s for s in client.get(f"/api/sales/deals/{deal['id']}/sources", headers=_h(member)).json()["sources"])
    client.post(f"/api/sales/sources/{note['id']}/reject", headers=_h(member), json={})
    assert client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()["assessment"]["status"] == "stale"


def test_long_evidence_is_digested_once_and_quotes_stay_verbatim(team, client, monkeypatch):
    member = team["member"]
    deal = _deal(client, member)
    monkeypatch.setattr(su, "DIRECT_LIMIT", 2000)
    monkeypatch.setattr(su, "WHOLE_SOURCE", 1000)
    long_text = " ".join(f"Sentence {n} about the pilot scope and audit backlog." for n in range(400))

    def add(db):
        sales_evidence.record(db, deal["id"], sales_evidence.Found(provider="upload", external_id="upload:t", kind="document",
                                                                  title="Transcript", text=long_text), status="accepted", reason="added")
        db.commit()
    _in(member, add)
    model = FakeModel(member.email)
    _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=model, sleep=lambda s: None)
    digests = _in(member, lambda db: db.query(SalesDigest).all())
    assert len(digests) == 1 and all(p["text"] in long_text for p in digests[0].passages)
    assert model.calls.count(su.DIGEST_SURFACE) == 1
    _in(member, sales_prepare.prepare, deal["id"], mode="regenerate", call=model, sleep=lambda s: None)
    assert model.calls.count(su.DIGEST_SURFACE) == 1  # cached by the source's text hash


def test_a_failing_step_opens_one_ticket_and_a_success_resolves_it(team, client):
    member = team["member"]
    deal = _deal(client, member)
    _note(client, member, deal["id"], "Priya asked for references from two banks before the pilot.")

    def broken(surface, system, payload, **kwargs):
        raise TimeoutError("model timed out at 2026-11-23T10:00:00Z")
    for _ in range(2):
        failed = _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=broken, sleep=lambda s: None)
        assert failed["ok"] is False and failed["failed_step"] == "understand"  # ends failed; the job is not run again
    issue = _in(member, lambda db: db.query(SalesIssue).filter(SalesIssue.step == "understand").one())
    assert issue.state == "open" and issue.occurrences == 2
    _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=FakeModel(member.email), sleep=lambda s: None)
    assert client.get("/api/sales/issues", headers=_h(member)).status_code == 403  # the issue log is for admins
    issues = client.get("/api/sales/issues?state=resolved", headers=_h(team["admin"])).json()["issues"]
    assert [i["ticket"] for i in issues] == [issue.ticket]


def test_prepare_needs_ai_models_and_people_can_be_added(team, client):
    member = team["member"]
    deal = _deal(client, member)
    refused = client.post(f"/api/sales/deals/{deal['id']}/prepare", headers=_h(member), json={"mode": "all"})
    assert refused.status_code == 409 and refused.json()["code"] == "ai_not_configured"
    added = client.post(f"/api/sales/deals/{deal['id']}/people", headers=_h(member),
                        json={"name": "Ravi Kumar", "affiliation": "customer", "buying_role": "economic_buyer"})
    assert added.status_code == 200 and added.json()["origin"] == "person"
    assert client.post(f"/api/sales/deals/{deal['id']}/people", headers=_h(member), json={"name": "Ravi Kumar"}).status_code == 409
    own = client.patch(f"/api/sales/people/{added.json()['id']}", headers=_h(member), json={"affiliation": "own_team"})
    assert own.json()["buying_role"] == "unknown"
    assert client.patch(f"/api/sales/people/{added.json()['id']}", headers=_h(member), json={"buying_role": "king"}).status_code == 422
    person = _in(member, lambda db: db.get(SalesPerson, added.json()["id"]))
    assert set(person.edited_fields) >= {"affiliation", "buying_role", "name"}
    assert _in(member, lambda db: db.query(SalesAssessment).count()) == 0


def test_import_and_prepare_explains_when_ai_models_are_missing(team, client, monkeypatch):
    from app.services import hubspot
    from tests.test_sales import _hubspot_setup, _snap

    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda deal_id, sl, pl, portal: _snap(deal_id, sl, pl, portal))
    result = client.post("/api/sales/hubspot/import", headers=_h(team["admin"]), json={"ids": ["31", "32"], "prepare": True}).json()
    assert result["created"] == 2 and result["prepared"] == [] and "AI models" in result["prepare_note"]


def test_only_whole_addresses_count_and_contact_fixes_keep_the_understanding(team, client):
    check = su._Check([{"id": "P1", "source_id": 1, "text": "Write to xa@b.com please"}], set(), set())
    ref = [{"passage": "P1", "quote": "Write to xa@b.com"}]
    clean = check.run({"decision": "d", "thesis": "t", "people": [{"name": "A", "email": "a@b.co", "evidence": ref},
                                                                   {"name": "X", "email": "xa@b.com", "evidence": ref}],
                       "beliefs": [{"person": "account", "dimension": d, "state": "unknown"} for d in DIMS]})
    assert [p["email"] for p in clean["people"]] == ["", "xa@b.com"]

    member = team["member"]
    deal = _deal(client, member)
    _note(client, member, deal["id"], "Priya said the audit backlog is three weeks and she wants a pilot.")
    _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=FakeModel(member.email), sleep=lambda s: None)
    priya = next(p for p in client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()["people"] if p["name"] == "Priya Shah")
    client.patch(f"/api/sales/people/{priya['id']}", headers=_h(member), json={"phone": "+15550001234"})
    assert client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()["assessment"]["status"] == "draft"
