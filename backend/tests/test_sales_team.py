"""Sales phase 6 (docs/sales-deal-desk-plan.md): interaction checks, Improve, team reminders and the export.
Providers and the model are faked."""

import uuid
from datetime import datetime, timedelta

import httpx
import pytest

from app.database import SessionLocal
from app.models import SalesCheck, SalesDeal, SalesImproveItem, SalesReminder, SalesTask
from app.services import sales_check, sales_evidence, sales_improve, sales_prepare, sales_reminders as rem
from app.workspaces import in_workspace
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)
from tests.test_sales_outreach import Planner
from tests.test_sales_understanding import FakeModel


@pytest.fixture
def team(native, client):
    slug = f"team-{uuid.uuid4().hex[:6]}"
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


def _prepared(client, who, model=None):
    deal = client.post("/api/sales/deals", headers=_h(who), json={"company": "Acme Bank", "use_case": "QA", "contact_name": "Priya Shah",
                                                                  "contact_email": "priya@acmebank.example"}).json()
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(who),
                json={"kind": "call", "occurred_at": (datetime.utcnow() - timedelta(hours=2)).isoformat(),
                      "text": "Priya said the audits take three weeks and she cannot answer the CFO on cost."})
    _in(who, sales_prepare.prepare, deal["id"], mode="understand", call=model or Planner(who.email), sleep=lambda s: None)
    return deal


def _found(external_id, provider="gmail", direction="inbound", text="New message from Priya about the pilot budget."):
    return sales_evidence.Found(provider=provider, external_id=external_id, kind="email" if provider == "gmail" else "meeting",
                                title="Re: pilot", text=text, occurred_at=datetime.utcnow() - timedelta(minutes=5), direction=direction,
                                participants=[{"email": "priya@acmebank.example", "internal": False}])


def test_a_check_keeps_the_plan_unless_the_customer_said_something_new(team, client, monkeypatch):
    member = team["member"]
    deal = _prepared(client, member)
    found: list = []

    def fake_recover(db, deal_id, **kwargs):
        for item in found:
            sales_evidence.record(db, deal_id, item, status="accepted", reason="contact_email")
        db.commit()
        return {"ok": True, "status": "done", "providers": {}}
    monkeypatch.setattr("app.services.sales_recovery.recover", fake_recover)

    first = _in(member, sales_check.check, deal["id"], starter_id=member.user_id, call=Planner(member.email), sleep=lambda s: None)
    assert first["status"] == "unchanged"

    # Our own email only: the plan stays, but unsent steps must be checked again.
    plan = client.get(f"/api/sales/deals/{deal['id']}/plan", headers=_h(member)).json()
    step = next(s for s in plan["steps"] if s["kind"] == "external")

    def confirm(db):
        t = db.get(SalesTask, step["id"])
        t.conditions_confirmed = True
        db.commit()
    _in(member, confirm)
    found.append(_found("email:ours", direction="outbound"))
    second = _in(member, sales_check.check, deal["id"], starter_id=member.user_id, call=Planner(member.email), sleep=lambda s: None)
    assert second["status"] == "activity_only"
    assert _in(member, lambda db: db.get(SalesTask, step["id"]).conditions_confirmed) is False

    # The customer wrote: understood again and planned again.
    found.append(_found("email:theirs"))
    third = _in(member, sales_check.check, deal["id"], starter_id=member.user_id, call=Planner(member.email), sleep=lambda s: None)
    assert third["status"] == "updated" and third["changes"]["customer"] == 1
    history = client.get(f"/api/sales/deals/{deal['id']}/checks", headers=_h(member)).json()["checks"]
    assert [c["state"] for c in history] == ["updated", "activity_only", "unchanged"]


def test_scheduled_checks_act_for_the_deal_owner_only(team, client, monkeypatch):
    member = team["member"]
    monkeypatch.setattr("app.services.workspace.ai_status", lambda: (True, ""))  # the pipeline itself requires AI models
    deal = _prepared(client, member)

    def set_owner(db, email):
        db.get(SalesDeal, deal["id"]).owner_email = email
        db.commit()
    _in(member, set_owner, "someone@else.example")
    result = _in(team["admin"], sales_check.schedule_checks)
    assert result["queued"] == 0 and result["skipped"][0]["deal_id"] == deal["id"]
    _in(member, set_owner, member.email)
    assert _in(team["admin"], sales_check.schedule_checks)["queued"] == 1
    from app.models import Run
    run = _in(member, lambda db: db.query(Run).filter(Run.kind == f"sales-check:d{deal['id']}").one())
    assert run.created_by_user_id == member.user_id and run.trigger == "schedule"


class GapModel(FakeModel):
    def __call__(self, surface, system, payload, **kwargs):
        answer = super().__call__(surface, system, payload, **kwargs)
        if surface == "sales_understanding":
            p = payload["passages"][0]
            need = {"passage": p["id"], "quote": "she cannot answer the CFO on cost"}
            answer["enablement_gaps"] = [
                {"kind": "knowledge_gap", "topic": "Cost case for the CFO", "classification": "unanswered_question",
                 "customer_concern": "How to justify cost", "response_observed": "No answer given", "better_approach": "Share an ROI model",
                 "missing_material": "An ROI worksheet for QA", "confidence_score": 85, "usefulness_score": 90,
                 "confidence_reason": "The customer said it directly", "usefulness_reason": "Every deal meets the CFO",
                 "unresolved": True, "later_evidence_checked": True, "need_proof": need,
                 "answer_proof": {"passage": p["id"], "quote": "Priya said the audits take three weeks"}},
                {"kind": "objection", "topic": "Weak", "classification": "unanswered_question", "missing_material": "Something to share",
                 "confidence_score": 79, "usefulness_score": 95, "confidence_reason": "a reason here", "usefulness_reason": "a reason here",
                 "unresolved": True, "later_evidence_checked": True, "need_proof": need, "answer_proof": need},
            ]
        return answer


def test_improve_lists_only_qualifying_items_and_notes_are_made_once(team, client):
    member = team["member"]
    deal = _prepared(client, member, GapModel(member.email))
    items = client.get("/api/sales/improve", headers=_h(member)).json()["items"]
    assert [i["topic"] for i in items] == ["Cost case for the CFO"]  # 79/100 and the unstated objection are left out
    assert items[0]["need_proof"]["quote"] == "she cannot answer the CFO on cost"
    assert client.get("/api/sales/improve?kind=objection", headers=_h(member)).json()["items"] == []

    def note(db):
        item = db.get(SalesImproveItem, items[0]["id"])
        from tests.test_sales_library import _pdf
        first = sales_improve.learning_note(db, item, call=lambda *a, **k: {"title": "Answering the CFO", "understanding": "x",
                                                                            "sample_answer": "y", "questions": "z", "verification": "w"},
                                            render=lambda t, b, **k: _pdf(t))
        again = sales_improve.learning_note(db, item, call=lambda *a, **k: 1 / 0)
        db.commit()
        return first, again
    first, again = _in(member, note)
    assert first == again
    # New evidence hides the item until the deal is understood again.
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(member),
                json={"kind": "note", "occurred_at": datetime.utcnow().isoformat(), "text": "Priya forwarded the CFO's questions today."})
    assert client.get("/api/sales/improve", headers=_h(member)).json()["items"] == []
    assert sales_improve.qualifies({"kind": "knowledge_gap", "confidence": 80.0, "usefulness": 80, "unresolved": True,
                                    "later_evidence_checked": True, "confidence_reason": "x" * 12, "usefulness_reason": "y" * 12,
                                    "missing_material": "z" * 12, "need_proof": {"source_id": 1, "quote": "q" * 12},
                                    "answer_proof": {"source_id": 1, "quote": "q" * 12}})


def _recipient(**extra):
    return {"id": "r1", "name": "Sam Seller", "email": "sam@team.example", "whatsapp": "+15550001234", "preferred_channel": "email",
            "scope": "team", "owner_name": "Sam Seller", "whatsapp_escalation": True, "enabled": True, "snoozed_until": "", **extra}


def test_reminder_decisions_follow_the_rules():
    conf = {"enabled": True, "time": "10:00", "weekdays_only": True}
    tuesday = datetime(2026, 11, 24, 11, 0)
    utc = datetime(2026, 11, 24, 11, 0)
    item = [{"key": "task:1", "overdue_days": 0}]
    channels = {"email": True, "whatsapp": True}

    def decide(**kw):
        args = {"recipient": _recipient(), "items": item, "history": [], "conf": conf, "now_local": tuesday, "now_utc": utc,
                "paused": False, "channels": channels}
        args.update(kw)
        return rem.decide(args.pop("recipient"), args.pop("items"), args.pop("history"), args.pop("conf"), **args)["decision"]

    def sent(**kw):
        return SalesReminder(day=kw.get("day", "2026-11-20"), channel=kw.get("channel", "email"), status=kw.get("status", "accepted"),
                             work_signature=kw.get("sig", ""), created_at=kw.get("at", utc - timedelta(days=4)))
    assert decide(conf={**conf, "enabled": False}) == "paused"
    assert decide(paused=True) == "paused"
    assert decide(items=[]) == "quiet"
    assert decide(recipient=_recipient(snoozed_until=(utc + timedelta(hours=5)).isoformat())) == "snoozed"
    assert decide(history=[sent(status="unknown")]) == "needs_attention"
    assert decide(history=[sent(day="2026-11-24")]) == "wait"
    signature = rem._signature(item)
    assert decide(history=[sent(sig=signature, at=utc - timedelta(hours=10)), sent(sig=signature, at=utc - timedelta(hours=30))]) == "wait"
    assert decide(now_local=datetime(2026, 11, 28, 11, 0)) == "wait"           # Saturday
    assert decide(now_local=datetime(2026, 11, 24, 19, 0)) == "wait"           # after hours
    assert decide(now_local=datetime(2026, 11, 24, 9, 30)) == "wait"           # before the chosen time
    assert decide(channels={"email": False, "whatsapp": False}) == "setup_needed"
    assert decide() == "ready"
    late = [{"key": "task:1", "overdue_days": 3}]
    escalated = rem.decide(_recipient(), late, [sent(at=utc - timedelta(hours=30))], conf, now_local=tuesday, now_utc=utc,
                           paused=False, channels=channels)
    assert escalated["channel"] == "whatsapp"
    stuck = rem.decide(_recipient(), [{"key": "attention:1", "overdue_days": 0, "stuck": True}], [sent(at=utc - timedelta(hours=30))], conf,
                       now_local=tuesday, now_utc=utc, paused=False, channels=channels)
    assert stuck["channel"] == "whatsapp"  # stuck work escalates like an overdue step


def test_reminders_are_sent_once_a_day_and_uncertain_ones_wait_for_a_person(team, client, monkeypatch):
    admin, member = team["admin"], team["member"]
    deal = _prepared(client, member)
    assert client.get("/api/sales/reminders", headers=_h(member)).status_code == 403
    bad = client.put("/api/sales/reminders", headers=_h(admin), json={"enabled": True, "recipients": [{"name": "X", "email": "nope"}]})
    assert bad.status_code == 422
    saved = client.put("/api/sales/reminders", headers=_h(admin), json={"enabled": True, "time": "09:00", "weekdays_only": False,
                                                                        "recipients": [_recipient(email=member.email, whatsapp="")]}).json()
    rid = saved["settings"]["recipients"][0]["id"]

    today = datetime(2026, 11, 24, 11, 0)  # the test's clock: the step is due on this day, not on the real date

    def due(db):  # one step due today
        task = db.query(SalesTask).filter(SalesTask.deal_id == deal["id"], SalesTask.status == "open").first()
        task.due_date = today.date().isoformat()
        db.commit()
    _in(member, due)
    monkeypatch.setattr(rem, "_now_local", lambda: today)
    preview = client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]
    assert preview["decision"] == "ready" and preview["items"] and preview["items"][0]["url"].endswith(f"/sales/{deal['id']}")
    assert client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": "0" * 64}).status_code == 409
    sent = client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": preview["fingerprint"]}).json()
    assert sent["status"] == "accepted" and sent["channel"] == "email"
    again = client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": preview["fingerprint"]})
    assert again.status_code == 409  # one a day, whatever the channel
    assert client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]["decision"] == "wait"

    # An answer lost on the way leaves the delivery unknown; it blocks the next one until a person resolves it.
    def lost(*a, **k):
        raise rem.Uncertain("lost")
    monkeypatch.setattr(rem, "_send_email", lost)
    monkeypatch.setattr(rem, "_now_local", lambda: datetime(2026, 11, 25, 11, 0))
    preview = client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]
    assert client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": preview["fingerprint"]}).json()["status"] == "unknown"
    monkeypatch.setattr(rem, "_now_local", lambda: datetime(2026, 11, 26, 11, 0))
    assert client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]["decision"] == "needs_attention"
    unknown = next(d for d in client.get("/api/sales/reminders", headers=_h(admin)).json()["deliveries"] if d["status"] == "unknown")
    assert client.post(f"/api/sales/reminders/deliveries/{unknown['id']}/resolve", headers=_h(admin), json={"status": "accepted", "note": "short"}).status_code == 409

    def age(db):
        db.get(SalesReminder, unknown["id"]).created_at -= timedelta(minutes=5)
        db.commit()
    _in(admin, age)
    resolved = client.post(f"/api/sales/reminders/deliveries/{unknown['id']}/resolve", headers=_h(admin),
                           json={"status": "accepted", "note": "Checked the Bark log: delivered."})
    assert resolved.json()["status"] == "accepted"


def test_whatsapp_reminders_use_the_approved_template(monkeypatch):
    calls = []
    monkeypatch.setattr(rem, "whatsapp_config", lambda: {"phone_number_id": "12345", "access_token": "tok", "template": "team_reminder",
                                                         "language": "en", "version": "v21.0"})

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json))
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})
    monkeypatch.setattr("app.clients.http.post", fake_post)
    ref = rem._send_whatsapp("+15550001234", "Sam", "2 steps due", "https://loop.example/workspace/x/sales/tasks")
    url, body = calls[0]
    assert ref == "wamid.1" and url == "https://graph.facebook.com/v21.0/12345/messages"
    assert body["to"] == "15550001234" and body["template"]["name"] == "team_reminder"
    assert [p["text"] for p in body["template"]["components"][0]["parameters"]] == ["Sam", "2 steps due", "https://loop.example/workspace/x/sales/tasks"]


def test_the_export_is_admin_only_and_has_no_secrets(team, client):
    _prepared(client, team["member"])
    assert client.get("/api/sales/export", headers=_h(team["member"])).status_code == 403
    response = client.get("/api/sales/export", headers=_h(team["admin"]))
    data = response.json()
    assert response.headers["cache-control"] == "private, no-store" and data["deals"] and data["tasks"]
    assert "text" not in data["sources"][0] and "access_token" not in response.text


def test_our_own_activity_keeps_the_understanding_current(team, client, monkeypatch):
    from app.models import SalesAssessment
    member = team["member"]
    deal = _prepared(client, member)

    def fake_recover(db, deal_id, **kwargs):
        sales_evidence.record(db, deal_id, _found("email:ours-only", direction="outbound"), status="accepted", reason="contact_email")
        db.commit()
        return {"ok": True, "status": "done", "providers": {}}
    monkeypatch.setattr("app.services.sales_recovery.recover", fake_recover)
    result = _in(member, sales_check.check, deal["id"], starter_id=member.user_id, call=Planner(member.email), sleep=lambda s: None)
    assert result["status"] == "activity_only"
    latest = _in(member, lambda db: db.query(SalesAssessment).filter(SalesAssessment.deal_id == deal["id"])
                 .order_by(SalesAssessment.version.desc()).first().status)
    assert latest != "stale"  # our own email is not news about the customer


def test_a_check_that_is_stopped_can_be_stopped_from_the_deal(team, client, monkeypatch):
    member = team["member"]
    monkeypatch.setattr("app.services.workspace.ai_status", lambda: (True, ""))
    deal = _prepared(client, member)
    assert client.post(f"/api/sales/deals/{deal['id']}/stop", headers=_h(member)).json()["run"] is None
    started = client.post(f"/api/sales/deals/{deal['id']}/check", headers=_h(member))
    assert started.status_code == 200, started.text
    # A second piece of work on the same deal is refused while the check waits.
    assert client.post(f"/api/sales/deals/{deal['id']}/prepare", headers=_h(member), json={}).status_code == 409
    stopped = client.post(f"/api/sales/deals/{deal['id']}/stop", headers=_h(member)).json()["run"]
    assert stopped["id"] == started.json()["run"]["id"] and (stopped["cancel_requested"] or stopped["status"] == "cancelled")


def test_turning_reminders_on_turns_their_schedule_on_and_a_failed_send_can_be_retried(team, client, monkeypatch):
    from app.models import PipelineConfig
    admin, member = team["admin"], team["member"]
    deal = _prepared(client, member)
    saved = client.put("/api/sales/reminders", headers=_h(admin), json={"enabled": True, "time": "09:00", "weekdays_only": False,
                                                                        "recipients": [_recipient(email=member.email, whatsapp="")]}).json()
    schedule = lambda db: db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "sales-reminders").one().schedule_enabled  # noqa: E731
    assert _in(admin, schedule) is True
    rid = saved["settings"]["recipients"][0]["id"]

    today = datetime(2026, 11, 24, 11, 0)  # the test's clock: the step is due on this day, not on the real date

    def due(db):
        task = db.query(SalesTask).filter(SalesTask.deal_id == deal["id"], SalesTask.status == "open").first()
        task.due_date = today.date().isoformat()
        db.commit()
    _in(member, due)
    monkeypatch.setattr(rem, "_now_local", lambda: today)

    def refused(*a, **k):
        raise RuntimeError("The mail service refused the message.")
    monkeypatch.setattr(rem, "_send_email", refused)
    preview = client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]
    assert client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": preview["fingerprint"]}).json()["status"] == "failed"
    # A failure is not "already sent today": the same day, a retry goes out and reuses the failed row.
    monkeypatch.setattr(rem, "_send_email", lambda *a, **k: "msg-1")
    preview = client.get("/api/sales/reminders", headers=_h(admin)).json()["preview"][0]
    assert preview["decision"] == "ready"
    assert client.post(f"/api/sales/reminders/{rid}/send", headers=_h(admin), json={"fingerprint": preview["fingerprint"]}).json()["status"] == "accepted"
    assert _in(admin, lambda db: db.query(SalesReminder).filter(SalesReminder.recipient_key == rid).count()) == 1

    client.put("/api/sales/reminders", headers=_h(admin), json={**saved["settings"], "enabled": False})
    assert _in(admin, schedule) is False


def test_adding_a_contact_turns_their_pending_meetings_into_evidence(team, client):
    from app.models import SalesSource
    member = team["member"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "QA"}).json()
    found = sales_evidence.Found(provider="calendar", external_id="cal:1", kind="meeting", title="Intro", text="Intro call",
                                 occurred_at=datetime.utcnow() - timedelta(days=1), direction="",
                                 participants=[{"email": "Ravi@AcmeBank.example", "internal": False}])

    def pending(db):
        source, _ = sales_evidence.record(db, deal["id"], found, status="pending", reason="company_domain")
        db.commit()
        return source.id
    sid = _in(member, pending)
    added = client.post(f"/api/sales/deals/{deal['id']}/contacts", headers=_h(member), json={"name": "Ravi", "email": "ravi@acmebank.example"})
    assert added.status_code == 200
    assert _in(member, lambda db: (db.get(SalesSource, sid).status, db.get(SalesSource, sid).match_reason)) == ("accepted", "contact_email")


def test_won_and_lost_deals_leave_the_open_task_views(team, client):
    member = team["member"]
    deal = _prepared(client, member)

    def due_today(db, stage):
        d = db.get(SalesDeal, deal["id"])
        d.stage = stage
        for t in db.query(SalesTask).filter(SalesTask.deal_id == d.id, SalesTask.status == "open").all():
            t.due_date = datetime.utcnow().date().isoformat()
        db.commit()
    _in(member, due_today, "Proposal")
    ids = lambda: [t["deal_id"] for t in client.get("/api/sales/tasks?view=today", headers=_h(member)).json()["tasks"]]  # noqa: E731
    assert deal["id"] in ids()
    _in(member, due_today, "Closed Won")
    assert deal["id"] not in ids()
    _in(member, due_today, "Wonderful fit")  # a whole word only: "Wonderful" is not won
    assert deal["id"] in ids()


def test_a_500k_character_source_is_digested_in_slices_into_verbatim_passages_once(team, client):
    from app.models import SalesSource
    from app.services import sales_understanding as su
    member = team["member"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "QA"}).json()
    words = "the team reviewed audit samples and weekly scores again "
    text = (words * (500_000 // len(words) + 1))[:500_000]
    text = text[:250_000] + "BUDGET: the CFO approved the pilot budget in May. " + text[250_000:]
    calls = []

    def fake(surface, system, payload, **kwargs):
        calls.append(len(payload["passages"]))
        hit = [p["id"] for p in payload["passages"] if "BUDGET" in p["text"]]
        return {"passage_ids": hit + [0, "x", 10_000]}  # bad ids are dropped

    def run(db, call):
        source, _ = sales_evidence.record(db, deal["id"], sales_evidence.Found(
            provider="upload", external_id="upload:long", kind="transcript", title="Long call", text=text,
            occurred_at=datetime.utcnow() - timedelta(days=1), direction="", participants=[]), status="accepted", reason="upload")
        db.flush()
        passages = su.digest(db, db.get(SalesSource, source.id), {"company": "Acme Bank"}, call=call)
        db.commit()
        return passages
    passages = _in(member, run, fake)
    assert len(calls) == len(range(0, len(text) + 1 - su.SLICE + su.SLICE_STRIDE, su.SLICE_STRIDE)) and len(calls) >= 9
    assert any("CFO approved the pilot budget" in p["text"] for p in passages)
    full = _in(member, lambda db: db.query(SalesSource).filter(SalesSource.external_id == "upload:long").one().text)
    for p in passages:  # every passage is an exact slice of the source, so quotes can be checked against it
        assert full[p["start"]:p["start"] + len(p["text"])] == p["text"]
    # Read once: the same text never goes to the model again.
    assert _in(member, run, lambda *a, **k: 1 / 0) == passages


def test_the_reminder_email_sends_bark_only_text_fields(monkeypatch):
    sent = {}
    monkeypatch.setattr("app.services.bark.send_template", lambda to, template, data, **k: sent.update(to=to, template=template, data=data))
    msg = rem.message(_recipient(), [{"key": "task:1", "title": "Email Priya", "detail": "due today", "deal_id": 7, "overdue_days": 0},
                                     {"key": "deal:9", "title": "Acme Bank", "detail": "plan review", "deal_id": 9, "overdue_days": 0}],
                      "Acme", "https://loop.example/workspace/acme")
    rem._send_email("sam@team.example", _recipient(), msg, "Acme", "key-1", "acme")
    assert sent["template"] == "sales_reminder" and all(isinstance(v, str) for v in sent["data"].values())
    assert sent["data"]["items_text"] == "• Email Priya: due today\n• Acme Bank: plan review"
    assert sent["data"]["url"] == "https://loop.example/workspace/acme/sales/tasks"


def _stop_at(name, status):
    """A set_step that acts like Stop pressed just before this step update."""
    from app.services.jobs import RunCancelled

    seen = []

    def set_step(step, payload):
        seen.append((step, payload.get("status")))
        if step == name and payload.get("status") == status:
            raise RunCancelled()
    return set_step, seen


def test_stop_during_a_preparation_saves_nothing_after_it(team, client, monkeypatch):
    from app.models import SalesAssessment, SalesPlan
    from app.services.jobs import RunCancelled
    member = team["member"]
    monkeypatch.setattr("app.services.sales_recovery.recover", lambda db, deal_id, **k: {"ok": True, "status": "done", "counts": {}})
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "QA", "contact_name": "Priya Shah",
                                                                    "contact_email": "priya@acmebank.example"}).json()
    client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=_h(member),
                json={"kind": "call", "occurred_at": (datetime.utcnow() - timedelta(hours=2)).isoformat(),
                      "text": "Priya said the audits take three weeks and she cannot answer the CFO on cost."})
    count = lambda model: _in(member, lambda db: db.query(model).filter(model.deal_id == deal["id"]).count())  # noqa: E731

    # Stopped after the model answered, just before the understanding is saved: no new version.
    set_step, seen = _stop_at("understand", "saving")
    with pytest.raises(RunCancelled):
        _in(member, sales_prepare.prepare, deal["id"], mode="all", set_step=set_step, call=Planner(member.email), sleep=lambda s: None)
    assert ("recover", "running") in seen and count(SalesAssessment) == 0

    # Stopped just before the plan is saved: the understanding stays, no plan or plan steps appear.
    set_step, _ = _stop_at("plan", "saving")
    with pytest.raises(RunCancelled):
        _in(member, sales_prepare.prepare, deal["id"], mode="all", set_step=set_step, call=Planner(member.email), sleep=lambda s: None)
    assert count(SalesAssessment) == 1 and count(SalesPlan) == 0
    assert _in(member, lambda db: db.query(SalesTask).filter(SalesTask.deal_id == deal["id"], SalesTask.origin == "plan").count()) == 0

    # Run again without Stop: it picks up from what was saved and plans.
    done = _in(member, sales_prepare.prepare, deal["id"], mode="all", call=Planner(member.email), sleep=lambda s: None)
    assert done["status"] == "done" and done["steps"]["understand"]["status"] == "unchanged" and count(SalesPlan) == 1


def test_stop_during_a_refresh_keeps_what_was_found_before_it(team, client, monkeypatch):
    from app.models import SalesRecovery, SalesSource
    from app.services import sales_recovery
    from app.services.jobs import RunCancelled
    member = team["member"]
    deal = client.post("/api/sales/deals", headers=_h(member), json={"company": "Acme Bank", "use_case": "QA", "contact_name": "Priya Shah",
                                                                    "contact_email": "priya@acmebank.example"}).json()

    def calendar(db, deal, members, clues, step, run_id):
        sales_evidence.record(db, deal.id, _found("cal:1", provider="calendar", direction=""), status="accepted", reason="contact_email")
        db.commit()
        return {"status": "done", "accepted": 1}

    def must_not_run(*a, **k):
        raise AssertionError("a provider ran after Stop")
    monkeypatch.setattr(sales_recovery, "calendar", calendar)
    monkeypatch.setattr(sales_recovery, "fireflies_step", must_not_run)
    monkeypatch.setattr(sales_recovery, "gmail_step", must_not_run)
    set_step, seen = _stop_at("fireflies", "running")
    with pytest.raises(RunCancelled):
        _in(member, sales_recovery.recover, deal["id"], starter_id=member.user_id, set_step=set_step)
    assert [s for s, _ in seen] == ["calendar", "calendar", "fireflies"]
    # What Calendar found before Stop is kept; Stop is not recorded as a provider failure.
    assert _in(member, lambda db: [s.external_id for s in db.query(SalesSource).filter(SalesSource.deal_id == deal["id"])]) == ["cal:1"]
    assert _in(member, lambda db: db.query(SalesRecovery).filter(SalesRecovery.deal_id == deal["id"], SalesRecovery.status == "failed").count()) == 0


def test_import_and_prepare_runs_in_the_background_in_batches(team, client, monkeypatch):
    from app.models import Run
    from app.services import hubspot, sales_sync
    from app.services.jobs import RunCancelled
    admin, member = team["admin"], team["member"]
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": "s1", "label": "Interest"}]}])
    assert client.get("/api/sales/hubspot/schema", headers=_h(admin)).status_code == 200
    assert client.put("/api/sales/settings", headers=_h(admin), json={"pipeline_id": "p1", "stage_ids": ["s1"]}).status_code == 200
    monkeypatch.setattr("app.services.workspace.ai_status", lambda: (True, ""))

    def snapshot(deal_id, stage_labels, pipeline_labels, portal):
        if deal_id == "13":
            raise hubspot.HubSpotError("HubSpot answered HTTP 502")
        return {"id": deal_id, "name": f"Deal {deal_id}", "company": f"Company {deal_id}", "owner": {"name": "Sam", "email": "sam@team.example"},
                "contacts": [], "hubspot": {"portal_id": portal, "pipeline": "p1", "pipeline_label": "Sales", "stage": "s1", "stage_label": "Interest",
                                            "owner_id": "5", "amount": "", "currency": "", "close_date": "", "description": "", "companies": [],
                                            "url": "https://app.hubspot.com/x", "synced_at": "now"}}
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    monkeypatch.setattr(sales_sync, "IMPORT_BATCH", 2)

    client.post("/api/sales/deals", headers=_h(member), json={"company": "Company 11", "use_case": "Added by hand"})
    # The API: at most 100 a pull, one pull at a time.
    assert client.post("/api/sales/hubspot/import-run", headers=_h(member), json={"ids": [str(i) for i in range(101)]}).status_code == 422
    started = client.post("/api/sales/hubspot/import-run", headers=_h(member), json={"ids": ["11", "12", "13", "14", "15"], "prepare": True})
    assert started.status_code == 200, started.text
    assert client.post("/api/sales/hubspot/import-run", headers=_h(member), json={"ids": ["16"]}).status_code == 409

    # The worker's task: batches of 2; a batch whose first deal fails is noted and the next batches go on.
    steps = []
    result = _in(member, sales_sync.import_run, ["11", "12", "13", "14", "15", "abc", "11"], prepare=True,
                 set_step=lambda name, payload: steps.append(payload))
    assert result["status"] == "partial" and result["created"] == 4 and len(result["prepared"]) == 4
    assert [x["id"] for x in result["skipped"]] == ["13"]  # only the failing deal; 14 in the same batch is imported
    assert [d["imported"] for d in result["possible_duplicates"]] == ["Deal 11"]  # the hand-made "Company 11" is shown, not merged
    assert [p["done"] for p in steps if p["status"] == "running"] == [0, 2, 4] and steps[-1]["total"] == 5
    assert "502" in result["error"] or "HubSpot" in result["error"]
    kinds = _in(member, lambda db: sorted(r.kind for r in db.query(Run).filter(Run.kind.like("sales-prepare:d%")).all()))
    assert len(kinds) == 4  # Import & prepare queued one preparation per new deal

    # Stop ends it between batches; deals imported before stay.
    calls = {"n": 0}

    def stop_on_second(name, payload):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RunCancelled()
    with pytest.raises(RunCancelled):
        _in(member, sales_sync.import_run, ["21", "22", "23", "24"], set_step=stop_on_second)
    names = _in(member, lambda db: {d.name for d in db.query(SalesDeal).filter(SalesDeal.hubspot_deal_id.in_(["21", "22", "23", "24"]))})
    assert names == {"Deal 21", "Deal 22"}


def test_an_incomplete_check_needs_attention_and_running_work_is_not_a_reminder(team, client):
    from app.services import sales_outreach
    member = team["member"]
    deal = _prepared(client, member)

    def incomplete(db):
        db.add(SalesCheck(deal_id=deal["id"], trigger="manual", state="incomplete", changes={}, summary="Gmail could not be searched.",
                          created_at=datetime.utcnow()))
        db.commit()
        return [i for i in sales_outreach.attention(db, [deal["id"]]) if i["kind"] == "check"]
    items = _in(member, incomplete)
    assert items and "Gmail" in items[0]["detail"]
    work = _in(member, rem.work_for, _recipient(scope="team"))
    assert all("running" not in w["key"] for w in work) and any(w.get("stuck") is False for w in work if w["key"].startswith("attention:"))


def test_the_sales_ai_test_runs_on_sample_evidence_and_saves_nothing(team, client, monkeypatch):
    from app.models import SalesAssessment
    admin = team["admin"]
    monkeypatch.setattr("app.services.workspace.ai_status", lambda: (True, ""))
    assert client.post("/api/sales/ai-test", headers=_h(team["member"])).status_code == 403
    monkeypatch.setattr("app.clients.llm.chat_json", FakeModel(admin.email))
    result = client.post("/api/sales/ai-test", headers=_h(admin)).json()
    assert result["ok"] is True and result["problems"] == [] and "seconds" in result, result
    monkeypatch.setattr("app.clients.llm.chat_json", lambda *a, **k: {"decision": ""})
    broken = client.post("/api/sales/ai-test", headers=_h(admin)).json()
    assert broken["ok"] is False and broken["problems"]
    assert _in(admin, lambda db: db.query(SalesAssessment).count()) == 0


def test_a_person_sets_a_belief_with_a_real_quote_and_it_survives_the_next_understanding(team, client):
    member = team["member"]
    deal = _prepared(client, member)
    view = client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()
    belief = view["assessment"]["beliefs"][0]
    source_id = next(int(k) for k in view["assessment"]["sources"])
    url = f"/api/sales/beliefs/{belief['id']}"
    assert client.put(url, headers=_h(member), json={"state": "strong"}).status_code == 422                       # no quote
    assert client.put(url, headers=_h(member), json={"state": "strong", "evidence": [{"source_id": source_id, "quote": "an invented sentence here"}]}).status_code == 422
    assert client.put(url, headers=_h(member), json={"state": "not_applicable", "reason": "no"}).status_code == 422  # reason too short
    good = client.put(url, headers=_h(member), json={"state": "strong", "evidence": [
        {"source_id": source_id, "quote": "audits take three   weeks"}]}).json()
    assert good["state"] == "strong" and good["set_by"] and good["evidence"][0]["quote"] == "audits take three weeks"
    # Prepared again: the model's answer for that belief does not replace the person's.
    _in(member, sales_prepare.prepare, deal["id"], mode="regenerate", call=Planner(member.email), sleep=lambda s: None)
    again = client.get(f"/api/sales/deals/{deal['id']}/understanding", headers=_h(member)).json()["assessment"]["beliefs"]
    kept = [b for b in again if b["person_id"] == belief["person_id"] and b["dimension"] == belief["dimension"]]
    assert len(kept) == 1 and kept[0]["state"] == "strong" and kept[0]["set_by"] == good["set_by"]
    trail = client.get(f"/api/sales/deals/{deal['id']}/history", headers=_h(member)).json()["events"]
    assert any(e["action"] == "belief_set" for e in trail)


def test_a_failed_hubspot_pull_gets_a_workspace_ticket_that_a_clean_pull_resolves(team, client):
    from app.services import sales_issues
    admin = team["admin"]
    refused = {"ok": True, "status": "partial", "created": 3, "error": "HubSpot answered HTTP 502"}
    _in(admin, lambda db: sales_issues.tracked("sales-import", None, None, lambda: refused))
    _in(admin, lambda db: sales_issues.tracked("sales-import", None, None, lambda: refused))
    issues = client.get("/api/sales/issues", headers=_h(admin)).json()["issues"]
    imports = [i for i in issues if i["step"] == "import"]
    assert len(imports) == 1 and imports[0]["deal_id"] is None and imports[0]["deal_name"] == "HubSpot import"
    assert imports[0]["occurrences"] == 2 and imports[0]["ticket"].startswith("EX-")
    _in(admin, lambda db: sales_issues.tracked("sales-import", None, None, lambda: {"ok": True, "status": "done", "created": 4}))
    assert not [i for i in client.get("/api/sales/issues", headers=_h(admin)).json()["issues"] if i["step"] == "import"]
