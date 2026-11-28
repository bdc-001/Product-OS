"""Outreach (docs/sales-deal-desk-plan.md, phase 4): planning under the rules (batch of 5, roles, window, budget,
recipients), readiness, step actions, outcomes, continuing after a batch, revisions, coordination across deals,
suppression, and the Tasks views with Needs attention. The model is faked."""

import uuid
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import SalesDeal, SalesPlan, SalesSuppression, SalesTask
from app.services import sales_outreach as rules, sales_planning, sales_prepare
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)
from tests.test_sales_understanding import FakeModel


@pytest.fixture
def team(native, client):
    slug = f"out-{uuid.uuid4().hex[:6]}"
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


class Planner(FakeModel):
    """Understands like FakeModel; plans `externals` external steps from day 1 (one by the founder, one by marketing)."""

    def __init__(self, team_email, externals=7, decision="replace"):
        super().__init__(team_email)
        self.externals, self.decision = externals, decision

    def __call__(self, surface, system, payload, **kwargs):
        if surface != sales_planning.SURFACE:
            return super().__call__(surface, system, payload, **kwargs)
        self.calls.append(surface)
        p = payload["passages"][0]
        ref = [{"passage": p["id"], "quote": p["text"][:40]}]
        steps = [{"title": f"Touch {n}", "kind": "external", "channel": "email", "sender_role": "salesperson", "day": 1 + n,
                  "recipient": "Priya Shah", "subject": f"Step {n}", "body": f"Hi Priya, step {n}.", "cta": "Reply", "evidence": ref}
                 for n in range(self.externals)]
        steps[1]["sender_role"] = "founder"
        steps.append({"title": "Marketing story", "kind": "external", "channel": "email", "sender_role": "marketing", "day": 2,
                      "recipient": "Priya Shah", "body": "A customer story", "evidence": ref})
        steps.append({"title": "Prepare references", "kind": "internal", "channel": "internal", "day": 1, "evidence": ref})
        steps.append({"title": "Invented person", "kind": "external", "channel": "email", "day": 3, "recipient": "Ghost",
                      "body": "Hello", "evidence": ref})
        return {"plan_decision": self.decision, "reason": "Pilot momentum", "decision_brief": {"objective": "Pilot sign-off"},
                "actions": [] if self.decision == "keep" else steps}


def _rev(client, who, deal_id):
    return client.get(f"/api/sales/deals/{deal_id}/plan", headers=_h(who)).json()["revision"]


def _prepared(client, who, planner=None, company="Acme Bank", email="priya@acmebank.example"):
    deal = client.post("/api/sales/deals", headers=_h(who), json={"company": company, "use_case": "Collections QA", "contact_name": "Priya Shah",
                                                                  "contact_email": email, "separate": True}).json()
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(who),
                json={"kind": "call", "occurred_at": (datetime.utcnow() - timedelta(hours=1)).isoformat(),
                      "text": "Priya wants a pilot before March and asked for two bank references."})
    planner = planner or Planner(who.email)
    result = _in(who, sales_prepare.prepare, deal["id"], mode="understand", call=planner, sleep=lambda s: None)
    return deal, result, planner


def test_a_plan_keeps_to_the_batch_roles_and_known_recipients(team, client):
    member = team["member"]
    deal, result, _ = _prepared(client, member)
    planned = result["steps"]["plan"]
    assert planned["decision"] == "replace" and planned["batch"] == 1
    view = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    steps = view["steps"]
    external = [s for s in steps if s["kind"] == "external"]
    assert len(external) == 5  # the batch cap, whatever the model proposed
    assert all(s["sender_role"] != "marketing" for s in external)  # Marketing is not allowed by default
    assert all(s["recipient_email"] in ("priya@acmebank.example", "") for s in external)
    ghost = [s for s in external if s["title"] == "Invented person"]
    assert not ghost or ghost[0]["recipient_name"] == ""
    review = [s for s in steps if s["batch_review"]]
    last = max(s["due_date"] for s in external)
    assert len(review) == 1 and review[0]["due_date"] == (datetime.fromisoformat(last) + timedelta(days=3)).date().isoformat()
    assert view["plan"]["omitted"] and any("batch" in o["reason"] for o in view["plan"]["omitted"])
    assert view["personal_touches_left"] == 24


def test_readiness_review_edit_and_report_sent(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    view = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    first = next(s for s in view["steps"] if s["kind"] == "external" and s["due_date"] == rules.today_str()) if any(
        s["due_date"] == rules.today_str() and s["kind"] == "external" for s in view["steps"]) else None
    later = next(s for s in view["steps"] if s["kind"] == "external" and s["due_date"] > rules.today_str())
    assert any(r.startswith("Planned for") for r in later["readiness"])
    step = first or later
    assert "Confirm the recipient." in step["readiness"]
    refused = client.post(f"/api/sales/tasks/{step['id']}/events", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "event": "review"})
    assert refused.status_code == 422 and refused.json()["detail"].startswith("Not ready")
    # Bring it to today and confirm the recipient: it can be reviewed.
    no_version = client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"recipient_confirmed": True})
    assert no_version.status_code == 422  # a plan step's edit carries the version the editor read
    client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"due_date": rules.today_str(), "recipient_confirmed": True, "version": step["version"]})
    reviewed = client.post(f"/api/sales/tasks/{step['id']}/events", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "event": "review"})
    assert reviewed.status_code == 200 and reviewed.json()["task"]["status"] == "reviewed"
    # Another sender is not what was checked either: the review goes back.
    resent = client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"owner_name": "Someone Else", "version": reviewed.json()["task"]["version"]})
    assert resent.json()["status"] == "open"
    reviewed = client.post(f"/api/sales/tasks/{step['id']}/events", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "event": "review"})
    assert reviewed.json()["task"]["status"] == "reviewed"

    def snapshot(db):
        from app.models import SalesTask
        return db.get(SalesTask, step["id"]).approval
    from tests.test_sales_team import _in
    approval = _in(member, snapshot)
    assert approval["due_date"] == rules.today_str() and approval["owner"] == "Someone Else" and "sender_role" in approval
    # Editing the copy takes the review back (it no longer matches what was checked).
    edited = client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"body": "New text", "version": reviewed.json()["task"]["version"]})
    assert edited.json()["status"] == "open" and edited.json()["reviewed"] is False
    stale = client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"body": "Other", "version": 1})
    assert stale.status_code == 409
    sent = client.post(f"/api/sales/tasks/{step['id']}/events", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "event": "reported_sent", "text": "Hi Priya (sent)"})
    assert sent.json()["task"]["status"] == "sent" and sent.json()["task"]["reported_text"] == "Hi Priya (sent)"
    assert client.delete(f"/api/sales/tasks/{step['id']}", headers=_h(member)).status_code == 409  # history stays
    assert client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"body": "x"}).status_code == 422
    done_today = client.get("/api/sales/tasks?view=done_today", headers=_h(member)).json()["tasks"]
    assert [t["id"] for t in done_today] == [step["id"]]
    assert client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["personal_touches_left"] == 23


def test_global_pause_and_suppression_block_every_step(team, client):
    admin, member = team["admin"], team["member"]
    deal, _, _ = _prepared(client, member)
    assert client.put("/api/sales/outreach-settings", headers=_h(member), json={"global_pause": True}).status_code == 403
    client.put("/api/sales/outreach-settings", headers=_h(admin), json={"global_pause": True})
    steps = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"]
    assert all(any("paused for the whole workspace" in r for r in s["readiness"]) for s in steps)
    client.put("/api/sales/outreach-settings", headers=_h(admin), json={"global_pause": False})
    client.post("/api/sales/suppressions", headers=_h(admin), json={"value": "priya@acmebank.example", "reason": "Asked us to stop"})
    external = [s for s in client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"] if s["recipient_email"]]
    assert all(any("must not be contacted" in r for r in s["readiness"]) for s in external)


def test_outcomes_change_the_plan(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    plan = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    future = (datetime.utcnow() + timedelta(hours=1)).isoformat()
    assert client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "type": "reply", "note": "x", "occurred_at": future}).status_code == 422
    assert client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "type": "defer"}).status_code == 422
    stale = client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"type": "reply", "note": "Hi", "revision": plan["revision"] - 1})
    assert stale.status_code == 409
    replied = client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member),
                          json={"type": "reply", "note": "Priya: the CFO wants pricing first.", "revision": plan["revision"]}).json()
    held = [s for s in replied["steps"] if s["status"] == "held"]
    assert held and all("plan review" in s["hold_reason"] for s in held)
    understanding = client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()
    assert understanding["assessment"]["status"] == "stale"
    attention = client.get("/api/sales/tasks?view=attention", headers=_h(member)).json()["attention"]
    assert any(a["kind"] == "stale" and a["deal_id"] == deal["id"] for a in attention)
    hold = client.get("/api/sales/tasks?view=hold", headers=_h(member)).json()["tasks"]
    assert {t["id"] for t in hold} >= {s["id"] for s in held}
    # Opting out stops outreach and suppresses the account everywhere.
    client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "type": "opt_out", "note": "Please stop"})
    row = _in(member, lambda db: db.get(SalesDeal, deal["id"]))
    assert row.nurture_stopped and row.paused
    assert _in(member, lambda db: db.query(SalesSuppression).filter(SalesSuppression.value == "acme bank").count()) == 1


def test_continue_needs_the_whole_batch_and_a_confirmed_no_reply(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    plan = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    outstanding = plan["batch"]["outstanding"]
    first = client.post(f"/api/sales/deals/{deal['id']}/continue", headers=_h(member),
                        json={"updates": [{"task_id": outstanding[0], "status": "sent"}], "confirm_no_reply": True, "revision": plan["revision"]})
    assert first.status_code == 422 and "every open step" in first.json()["detail"]
    updates = [{"task_id": t, "status": "sent"} for t in outstanding[:-1]] + [{"task_id": outstanding[-1], "status": "skipped"}]
    no_confirm = client.post(f"/api/sales/deals/{deal['id']}/continue", headers=_h(member), json={"updates": updates, "revision": plan["revision"]})
    assert no_confirm.status_code == 422
    skipped_without_reason = client.post(f"/api/sales/deals/{deal['id']}/continue", headers=_h(member),
                                         json={"updates": updates, "confirm_no_reply": True, "revision": plan["revision"]})
    assert skipped_without_reason.status_code == 422 and "why" in skipped_without_reason.json()["detail"]
    updates[-1]["note"] = "Priya was on leave"
    done = client.post(f"/api/sales/deals/{deal['id']}/continue", headers=_h(member),
                       json={"updates": updates, "confirm_no_reply": True, "revision": plan["revision"]}).json()
    assert done["next_batch_requested"] and done["batch"]["completed"] and done["queued"] is None and "AI" in done["note"]
    # The planning run plans the next batch (batch 2) and clears the request.
    _in(member, sales_prepare.prepare, deal["id"], mode="plan", call=Planner(member.email), sleep=lambda s: None)
    after = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    assert after["plan"]["batch_number"] == 2 and not after["next_batch_requested"]
    assert len([h for h in after["history"] if h["status"] == "sent"]) == len(outstanding) - 1
    assert after["personal_touches_left"] == 24 - (len(outstanding) - 1)  # every sent non-Marketing touch counts


def test_a_kept_plan_releases_steps_held_for_review(team, client):
    member = team["member"]
    deal, _, planner = _prepared(client, member)
    client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "type": "reply", "note": "Priya: all good, keep going."})
    _in(member, sales_prepare.prepare, deal["id"], mode="understand", call=Planner(member.email, decision="keep"), sleep=lambda s: None)
    steps = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"]
    assert steps and all(s["status"] != "held" for s in steps)


def test_same_day_touches_on_one_account_are_flagged(team, client):
    member = team["member"]
    first, _, _ = _prepared(client, member)
    second, _, _ = _prepared(client, member)  # the same company and contact: another deal of the same account
    steps = client.get(f"/api/sales/deals/{second['id']}/plan", headers=_h(member)).json()["steps"]
    flagged = [s for s in steps if s["coordination"]]
    assert flagged and all(any("Another deal" in r for r in s["readiness"]) for s in flagged)


def test_reviewed_today_hides_an_attention_item_until_undone(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    client.post(f"/api/sales/deals/{deal['id']}/outcomes", headers=_h(member), json={"revision": _rev(client, member, deal["id"]), "type": "reply", "note": "New question about security."})
    item = next(a for a in client.get("/api/sales/tasks?view=attention", headers=_h(member)).json()["attention"] if a["deal_id"] == deal["id"])
    client.post(f"/api/sales/attention/{item['key']}/reviewed", headers=_h(member))
    again = next(a for a in client.get("/api/sales/tasks?view=attention", headers=_h(member)).json()["attention"] if a["key"] == item["key"])
    assert again["reviewed_today"] is True
    counts = client.get("/api/sales", headers=_h(member)).json()["task_counts"]
    assert "attention" in counts and "hold" in counts
    client.delete(f"/api/sales/attention/{item['key']}/reviewed", headers=_h(member))
    assert next(a for a in client.get("/api/sales/tasks?view=attention", headers=_h(member)).json()["attention"] if a["key"] == item["key"])["reviewed_today"] is False


def test_plan_settings_are_checked(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    revision = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["revision"]
    bad = client.put(f"/api/sales/deals/{deal['id']}/plan-settings", headers=_h(member), json={"horizon_days": 400, "revision": revision})
    assert bad.status_code == 422
    good = client.put(f"/api/sales/deals/{deal['id']}/plan-settings", headers=_h(member),
                      json={"horizon_days": 30, "marketing_permission": "allowed", "revision": revision})
    assert good.status_code == 200 and good.json()["settings"]["horizon_days"] == 30
    assert client.put(f"/api/sales/deals/{deal['id']}/plan-settings", headers=_h(member), json={"max_touches": 3, "revision": revision}).status_code == 409


def test_review_fixes_hold(team, client, monkeypatch):
    """Phase 3-4 review: peers need a real shared address, stopped deals keep internal work, resume, triggers count
    only after the plan, Copy changes nobody's revision, a plan the deal changed under is not saved."""
    member, admin = team["member"], team["admin"]
    deal, _, _ = _prepared(client, member)
    other = client.post("/api/sales/deals", headers=_h(member), json={"company": "Other Co", "use_case": "x", "contact_name": "Sam Lee",
                                                                    "contact_email": "sam@other.example"}).json()

    def peers(db):
        return rules.peers(db, db.get(SalesDeal, deal["id"]))
    assert other["id"] not in _in(member, peers)  # no phone on either side is not a shared phone

    # A copied message is a log line only.
    step = next(s for s in client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"] if s["kind"] == "internal")
    before = _rev(client, member, deal["id"])

    def copy(db):
        d, t = db.get(SalesDeal, deal["id"]), db.get(SalesTask, step["id"])
        rules.apply_event(db, d, t, "copied", by="x")
        db.commit()
        return [h["event"] for h in t.history]
    assert "copied" in _in(member, copy)
    assert _rev(client, member, deal["id"]) == before

    # The end-of-window decision stops outreach but keeps internal work in Today; an admin can resume.
    def stop(db):
        d = db.get(SalesDeal, deal["id"])
        d.nurture_stopped = True
        t = db.get(SalesTask, step["id"])
        t.due_date = rules.today_str()
        db.commit()
    _in(member, stop)
    today = [t["id"] for t in client.get("/api/sales/tasks?view=today", headers=_h(member)).json()["tasks"]]
    assert step["id"] in today
    rev = _rev(client, member, deal["id"])
    assert client.post(f"/api/sales/deals/{deal['id']}/resume", headers=_h(member), json={"revision": rev}).status_code == 403
    assert client.post(f"/api/sales/deals/{deal['id']}/resume", headers=_h(admin), json={"revision": rev}).json()["stopped"] == ""

    # An old no-reply does not release a new plan's "if no reply" step.
    def triggers(db):
        d = db.get(SalesDeal, deal["id"])
        plan = rules.active_plan(db, d.id)
        db.add(rules.SalesOutcome(deal_id=d.id, type="no_response", occurred_at=plan.created_at - timedelta(days=1)))
        t = db.query(SalesTask).filter(SalesTask.plan_id == plan.id, SalesTask.kind == "external").first()
        t.trigger = "no_response"
        db.commit()
        return rules.readiness(t, d, rules.load_context(db, [t]))
    assert "Waits until someone confirms there was no reply." in _in(member, triggers)


def test_a_plan_is_not_saved_when_the_deal_changed_meanwhile(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    before = {s["id"] for s in client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"]}

    class Busy(Planner):
        def __call__(self, surface, system, payload, **kwargs):
            if surface == sales_planning.SURFACE:  # someone reports an outcome while the model writes
                db = SessionLocal()
                try:
                    db.query(SalesDeal).filter(SalesDeal.id == deal["id"]).update({SalesDeal.revision: SalesDeal.revision + 1})
                    db.commit()
                finally:
                    db.close()
            return super().__call__(surface, system, payload, **kwargs)
    result = _in(member, sales_prepare.prepare, deal["id"], mode="plan", call=Busy(member.email), sleep=lambda s: None)
    assert result["steps"]["plan"]["decision"] == "conflict"
    after = {s["id"] for s in client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"]}
    assert after == before  # nothing replaced


def test_an_old_start_date_never_makes_an_empty_window(team, client):
    def window(db):
        settings = {**rules.DEFAULTS, "start_date": (datetime.utcnow() - timedelta(days=400)).date().isoformat(), "horizon_days": 30}
        return rules.window(None, settings)
    start, end = _in(team["member"], window)
    assert start.isoformat() == _in(team["member"], lambda db: rules.today_str()) and (end - start).days == 29


def test_a_persons_own_customer_task_keeps_working(team, client):
    member = team["member"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Gamma Co", "use_case": "x"}).json()
    task = client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=_h(member), json={"title": "Call Priya", "channel": "call"}).json()
    assert task["kind"] == "external" and task["origin"] == "person"
    listed = next(t for t in client.get("/api/sales/tasks?view=today", headers=_h(member)).json()["tasks"] if t["id"] == task["id"])
    assert listed["readiness"] == []  # no recipient, plan or trigger checks for a person's own reminder
    done = client.post(f"/api/sales/tasks/{task['id']}/events", headers=_h(member),
                       json={"event": "complete", "revision": listed["deal_revision"]})
    assert done.status_code == 200 and done.json()["task"]["status"] == "done"
    assert client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["personal_touches_left"] == 24


def test_deal_edits_take_back_reviews_and_a_crm_link_is_checked_and_kept_in_the_trail(team, client, monkeypatch):
    from app.models import SalesAssessment
    from app.services import hubspot
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    step = next(s for s in client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()["steps"] if s["kind"] == "external")
    client.patch(f"/api/sales/tasks/{step['id']}", headers=_h(member), json={"due_date": rules.today_str(), "recipient_confirmed": True, "version": step["version"]})
    assert client.post(f"/api/sales/tasks/{step['id']}/events", headers=_h(member),
                       json={"revision": _rev(client, member, deal["id"]), "event": "review"}).json()["task"]["status"] == "reviewed"

    # A new milestone changes what the deal is about: the understanding is out of date and the review goes back.
    client.patch(f"/api/sales/deals/{deal['id']}", headers=_h(member), json={"milestone": "Pilot signed by May"})
    assert _in(member, lambda db: db.get(SalesTask, step["id"]).status) == "open"
    assert _in(member, lambda db: db.query(SalesAssessment).filter(SalesAssessment.deal_id == deal["id"])
               .order_by(SalesAssessment.version.desc()).first().status) == "stale"

    # Link the hand-made deal to its HubSpot deal: checked in HubSpot, unique, and written in the deal's history.
    monkeypatch.setattr(hubspot, "connected", lambda: True)
    assert client.patch(f"/api/sales/deals/{deal['id']}", headers=_h(member), json={"hubspot_deal_id": "abc"}).status_code == 422

    def snapshot(deal_id, stage_labels, pipeline_labels, portal):
        if deal_id == "404":
            raise hubspot.HubSpotError("HubSpot answered HTTP 404")
        return {"id": deal_id, "name": "Acme (HubSpot name)", "company": "Acme", "owner": {}, "contacts": [],
                "hubspot": {"portal_id": "777", "pipeline": "p1", "stage": "s1", "stage_label": "Interest", "url": "https://app.hubspot.com/x"}}
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    assert client.patch(f"/api/sales/deals/{deal['id']}", headers=_h(member), json={"hubspot_deal_id": "404"}).status_code == 422
    linked = client.patch(f"/api/sales/deals/{deal['id']}", headers=_h(member), json={"hubspot_deal_id": "55"}).json()
    assert linked["hubspot_deal_id"] == "55" and linked["name"] == deal["name"] and linked["stage"] == "Interest"
    other = client.post("/api/sales/deals", headers=_h(member), json={"company": "Other Co", "use_case": "QA"}).json()
    assert client.patch(f"/api/sales/deals/{other['id']}", headers=_h(member), json={"hubspot_deal_id": "55"}).status_code == 409
    history = client.get(f"/api/sales/deals/{deal['id']}/history", headers=_h(member)).json()["events"]
    assert [e["action"] for e in history[:2]] == ["crm_link_changed", "deal_edited"] and history[0]["detail"]["to"] == "55"


def test_whatsapp_needs_consent_not_just_a_phone_number(team, client):
    member = team["member"]
    deal, _, _ = _prepared(client, member)
    contact = client.post(f"/api/sales/deals/{deal['id']}/contacts", headers=_h(member),
                          json={"name": "Priya Shah", "phone": "+91 98000 00001"}).json()
    task = client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=_h(member),
                       json={"title": "WhatsApp Priya", "channel": "whatsapp", "body": "Hi Priya", "due_date": rules.today_str()}).json()
    client.patch(f"/api/sales/tasks/{task['id']}", headers=_h(member), json={"recipient_phone": "+919800000001", "recipient_confirmed": True,
                                                                           "version": task.get("version", 1)})
    reasons = lambda: next(t for t in client.get("/api/sales/tasks?view=today", headers=_h(member)).json()["tasks"]  # noqa: E731
                           if t["id"] == task["id"])["readiness"]
    assert any("agreed to WhatsApp" in r for r in reasons())
    client.patch(f"/api/sales/contacts/{contact['id']}", headers=_h(member), json={"name": "Priya Shah", "phone": "+91 98000 00001",
                                                                                 "whatsapp_consent": True})
    assert not any("agreed to WhatsApp" in r for r in reasons())
    assert client.post(f"/api/sales/deals/{deal['id']}/contacts", headers=_h(member),
                       json={"name": "X", "linkedin": "https://www.linkedin.com/company/acme"}).status_code == 422  # a profile only
