"""The Launches table's own short text and product area (services/launch_text.py)."""

from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import MarketingFeature, Run
from app.services import launch_text


# A seeded area list, in tie-break order (a fictional outreach product).
AREAS = [
    {"name": "Billing", "covers": "What customers pay and how use is metered: plans, pricing, credits, usage limits, invoices, payments."},
    {"name": "Platform Administration", "covers": "How an admin sets up and controls the account: users, teams, roles, sign-in, account settings, audit logs."},
    {"name": "Recommendations", "covers": "Suggesting the next step for each contact from what happened before: action, channel, time or offer."},
    {"name": "AI Assistant", "covers": "What the AI assistant says and does in a conversation: prompts, voices, languages, knowledge, handoff to a person."},
    {"name": "Lead Management", "covers": "The people to be contacted: importing and syncing leads, fields, lists and segments, de-duplication, consent."},
    {"name": "Campaign Management", "covers": "Running outreach to a set of leads: scheduling, sending windows, retries, pacing, sender numbers, channels, templates."},
    {"name": "Analytics", "covers": "Measuring what happened: dashboards, reports, outcomes, summaries, alerts, exports."},
    {"name": "Infrastructure", "covers": "The account-wide plumbing: phone numbers, carriers, integrations and APIs, webhooks, reliability, storage, security."},
]


@pytest.fixture
def profile(monkeypatch):
    """The workspace profile load_profile returns; save_profile writes into it."""
    data = {"product_name": "Acme Outreach"}
    monkeypatch.setattr("app.services.profile.load_profile", lambda: data)
    monkeypatch.setattr("app.workspaces.save_profile", lambda db, updates, actor="": data.update(updates) or data)
    return data


@pytest.fixture
def db(tmp_path, monkeypatch, profile):
    monkeypatch.setattr("app.config.settings.marketing_sheet_id", "")
    engine = create_engine(f"sqlite:///{tmp_path / 'launches.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    launch_text.save_areas(session, AREAS, "seed")
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db):
    from app.api.routers.marketing import router

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)


def area_id(db, name):
    return launch_text.area_ids(launch_text.areas(db))[name]


def add(db, name, **extra):
    row = MarketingFeature(name=name, identity=name.lower(), module="Phone Number", status="ready",
                           summary="Operators can leverage a robust rotation engine.", description="Long descriptive use case.", **extra)
    db.add(row)
    db.commit()
    return row


def answer(rows, area="Campaign Management", label="Caller ID rotation, made simple"):
    fits = area if isinstance(area, list) else [area]
    return {"launches": [{"id": row.id, "fits": fits, "title": "Smarter caller ID rotation", "summary": "Rotates caller numbers so more people pick up.",
                          "use_case": label, "use_case_detail": "Numbers get flagged as spam. Callers lose pickups. This rotates them."}
                         for row in rows]}


def test_writes_table_text_without_touching_the_sheet_columns(db, monkeypatch):
    rows = [add(db, "Phone-number rotation"), add(db, "Smart retries")]
    seen = []
    monkeypatch.setattr("app.clients.llm.chat_json", lambda surface, system, payload, **k: seen.append(payload) or answer(rows, area=["campaign management", "Infrastructure"]))
    result = launch_text.write_pending(db)
    assert result == {"ok": True, "written": 2, "failed": 0, "skipped": 0, "remaining": 0}
    row = db.get(MarketingFeature, rows[0].id)
    # Fits two areas: the code takes the first in the workspace's order (Campaign Management before Infrastructure).
    assert row.area == "Campaign Management" and row.use_case_label == "Caller ID rotation"  # first three words, no comma
    assert row.plain_summary.startswith("Rotates") and row.table_text_source == "agent" and row.table_text_revision == row.revision
    assert row.display_title == "Smarter caller ID rotation" and row.name == "Phone-number rotation"  # the Sheet's name stays
    # The Sheet's descriptive columns and the brief revision stay as they were.
    assert row.summary.startswith("Operators can leverage") and row.module == "Phone Number" and row.revision == 1
    # The model is given the areas in tie-break order, ending with Miscellaneous.
    names = [a["name"] for a in seen[0]["areas"]]
    assert names[0] == "Billing" and names[-1] == "Miscellaneous" and "Recommendations" in names and len(names) == 9
    assert not launch_text.has_pending(db)


def test_unknown_area_is_miscellaneous_and_bad_answers_stay_pending(db, monkeypatch):
    good, bad = add(db, "Agent handoff"), add(db, "Mystery")

    def reply(*a, **k):
        data = answer([good], area="Telephony")
        data["launches"].append({"id": bad.id, "area": "AI Assistant", "summary": "", "use_case": ""})
        return data
    monkeypatch.setattr("app.clients.llm.chat_json", reply)
    result = launch_text.write_pending(db)
    assert result["written"] == 1 and result["failed"] == 1 and result["remaining"] == 1
    assert db.get(MarketingFeature, good.id).area == "Miscellaneous"


def test_a_failed_model_call_keeps_the_others(db, monkeypatch):
    monkeypatch.setattr(launch_text, "BATCH", 1)
    first, second = add(db, "One"), add(db, "Two")

    def reply(surface, system, payload, **k):
        if payload["launches"][0]["id"] == first.id:
            raise RuntimeError("model down")
        return answer([second])
    monkeypatch.setattr("app.clients.llm.chat_json", reply)
    result = launch_text.write_pending(db)
    assert result["written"] == 1 and result["failed"] == 1
    assert db.get(MarketingFeature, second.id).use_case_label and not db.get(MarketingFeature, first.id).use_case_label


def test_an_edited_brief_is_rewritten_but_a_persons_text_is_kept(db, monkeypatch, client):
    row = add(db, "Phone-number rotation")
    monkeypatch.setattr("app.clients.llm.chat_json", lambda *a, **k: answer([row]))
    launch_text.write_pending(db)
    saved = client.put(f"/marketing/features/{row.id}", json={"name": row.name, "description": "Edited brief", "revision": 1})
    assert saved.status_code == 200
    assert launch_text.has_pending(db)  # the brief changed: its table text is out of date
    listed = client.get("/marketing/features?filter=all").json()["features"][0]
    assert listed["table_text_stale"] is True and listed["use_case_label"] == "Caller ID rotation"

    edited = client.put(f"/marketing/features/{row.id}/table-text", json={
        "area": "Lead Management", "plain_summary": "  Keeps   callers fresh. ", "use_case_label": "Number rotation", "use_case_detail": ""})
    assert edited.status_code == 200 and edited.json()["table_text_source"] == "person"
    assert edited.json()["plain_summary"] == "Keeps callers fresh."
    assert client.put(f"/marketing/features/{row.id}/table-text", json={
        "area": "Telephony", "plain_summary": "x", "use_case_label": "x"}).status_code == 422
    assert not launch_text.has_pending(db)
    db.refresh(row)
    assert row.revision == 2  # editing the table text never makes runs "older brief"

    assert client.post(f"/marketing/features/{row.id}/table-text/reset").json()["table_text_source"] == ""
    assert launch_text.has_pending(db)


def test_list_filters_by_area_and_the_page_lists_the_areas(db, client):
    add(db, "Billing alerts", area_id=area_id(db, "Billing"), table_text_source="agent", table_text_revision=1)
    add(db, "Agent handoff", area_id=area_id(db, "AI Assistant"), table_text_source="agent", table_text_revision=1)
    names = [f["name"] for f in client.get("/marketing/features?filter=all&area=AI%20Assistant").json()["features"]]
    assert names == ["Agent handoff"]
    assert [f["name"] for f in client.get("/marketing/features?filter=all&q=billing").json()["features"]] == ["Billing alerts"]


def test_workspace_areas_keep_miscellaneous_last(db):
    launch_text.save_areas(db, [{"name": "Insights", "covers": "Reports and dashboards"}, "Outreach", {"name": "miscellaneous"}, "Insights"], "person")
    names = launch_text.area_names(db)
    assert names == ["Insights", "Outreach", "Miscellaneous"] and launch_text.areas_source(db) == "person"
    assert launch_text.canonical_area("  outreach ", names) == "Outreach" and launch_text.canonical_area("Other", names) == ""
    launch_text.save_areas(db, [], "person")
    assert launch_text.area_names(db) == []  # no built-in list: other workspaces get generated areas


def test_the_tie_break_is_applied_in_code_not_by_the_model():
    names = ["Billing", "Lead Management", "Campaign Management", "Miscellaneous"]
    assert launch_text.pick_area(["Campaign Management", "Lead Management"], names) == "Lead Management"
    assert launch_text.pick_area(["Miscellaneous", "billing"], names) == "Billing"
    assert launch_text.pick_area(["Telephony"], names) == "Miscellaneous"
    assert launch_text.pick_area([], names) == "Miscellaneous" and launch_text.pick_area("Billing", names) == "Billing"


def test_a_changed_area_list_sorts_every_launch_again_but_a_rename_does_not(db, monkeypatch):
    row = add(db, "Phone-number rotation")
    monkeypatch.setattr("app.clients.llm.chat_json", lambda *a, **k: answer([row]))
    launch_text.write_pending(db)
    assert not launch_text.has_pending(db) and db.get(MarketingFeature, row.id).area == "Campaign Management"
    current = [a for a in launch_text.areas(db) if a["name"] != "Miscellaneous"]
    # A rename: the launch follows its area and needs no new text.
    renamed = [dict(a, name="Campaigns") if a["name"] == "Campaign Management" else a for a in current]
    launch_text.save_areas(db, renamed, "person")
    db.refresh(row)
    assert row.area == "Campaigns" and not launch_text.has_pending(db)
    # Swapped names rename each launch once.
    other = add(db, "Lead import", area_id=area_id(db, "Lead Management"), table_text_source="person")
    swapped = [dict(a, name={"Campaigns": "Lead Management", "Lead Management": "Campaigns"}.get(a["name"], a["name"])) for a in renamed]
    launch_text.save_areas(db, swapped, "person")
    db.refresh(row); db.refresh(other)
    assert (row.area, other.area) == ("Lead Management", "Campaigns")
    # Redefined (same names): every agent-written launch chooses again.
    redefined = [dict(a, covers=a["covers"] + " Also call pacing.") if a["name"] == "Lead Management" else a for a in swapped]
    launch_text.save_areas(db, redefined, "person")
    assert launch_text.has_pending(db)


def test_other_workspaces_get_mece_areas_generated_from_their_code(db, monkeypatch, profile):
    from app.models import CodebaseModule, CodebaseSnapshot

    profile.update({"product_name": "Acme Billing"})
    launch_text.save_areas(db, [], "seed")
    snap = CodebaseSnapshot(repository_id=None)
    db.add(snap); db.flush()
    db.add(CodebaseModule(snapshot_id=snap.id, name="invoices-service", summary="Creates and sends invoices", capabilities=["PDF invoices", "Payment links"]))
    db.commit()
    row = add(db, "Payment links")
    calls = []
    good = {"areas": [{"name": "Invoicing", "covers": "Creating, sending and tracking invoices and credit notes."},
                      {"name": "Payments", "covers": "Collecting money: payment links, cards, bank transfers, refunds."},
                      {"name": "Customers", "covers": "Customer records, contacts and their billing details."},
                      {"name": "Reports", "covers": "Revenue, ageing and payment reports and exports."},
                      {"name": "Account settings", "covers": "Users, roles, company details and integrations."}]}

    def reply(surface, system, payload, **k):
        calls.append(payload)
        if "areas" in system.split("\n", 1)[0] or "code_modules" in payload:
            # First answer breaks the rules (catch-all name, too few real areas): it is sent back to repair.
            return {"areas": [{"name": "Other", "covers": "x"}]} if len(calls) == 1 else good
        return answer([row], area=["Payments"], label="Payment links")
    monkeypatch.setattr("app.clients.llm.chat_json", reply)
    result = launch_text.write_pending(db)
    assert result["areas_generated"] == ["Invoicing", "Payments", "Customers", "Reports", "Account settings", "Miscellaneous"]
    assert launch_text.areas_source(db) == "generated" and len(launch_text.area_rows(db)) == 5
    assert calls[0]["code_modules"][0]["module"] == "invoices-service" and calls[1]["repair"]
    assert db.get(MarketingFeature, row.id).area == "Payments" and result["written"] == 1


def test_area_rules_refuse_overlapping_catch_alls_and_vague_lists():
    ok = [{"name": f"Area {n}", "covers": "A concrete list of the things in this area."} for n in range(5)]
    assert launch_text.validate_areas({"areas": ok})[0]
    assert "4 to 10" in launch_text.validate_areas({"areas": ok[:2] + [{"name": "General", "covers": "Everything else in the product."}]})[1]
    assert "1-3 words" in launch_text.validate_areas({"areas": ok[:4] + [{"name": "Voice calls and SMS messages", "covers": "A concrete list of things."}]})[1]
    assert "covers" in launch_text.validate_areas({"areas": ok[:4] + [{"name": "Voice", "covers": "Voice"}]})[1]
    assert launch_text.validate_areas({"areas": ok + ok})[0] == ok  # duplicates collapse


def test_without_code_or_launches_nothing_is_generated(db):
    launch_text.save_areas(db, [], "seed")
    result = launch_text.generate_areas(db)
    assert not result["ok"] and "Index a repository" in result["error"]


def test_scheduler_starts_the_run_only_while_launches_wait(db, monkeypatch):
    from app.pipelines import scheduler

    started = []
    monkeypatch.setattr(launch_text, "configured", lambda: True)
    monkeypatch.setattr("app.services.jobs.active_run", lambda db, kind: None)
    monkeypatch.setattr("app.services.jobs.enqueue", lambda db, kind, **k: started.append(kind))
    now = datetime.utcnow()
    scheduler._launch_text(db, now)
    assert started == []  # nothing waiting
    add(db, "Waiting")
    scheduler._launch_text(db, now)
    assert started == ["launch-text"]
    # A run that wrote nothing (model down) waits before the next try; one that wrote keeps going.
    db.add(Run(kind="launch-text", status="completed", created_at=now - timedelta(minutes=20), result={"written": 0}))
    db.commit()
    scheduler._launch_text(db, now)
    assert started == ["launch-text"]
    db.add(Run(kind="launch-text", status="completed", created_at=now - timedelta(minutes=10), result={"written": 5}))
    db.commit()
    scheduler._launch_text(db, now)
    assert started == ["launch-text", "launch-text"]


def test_industries_are_verticals_from_the_workspace_list_never_roles(db, monkeypatch):
    """The Industry column: names from the workspace's list (else a general one), never roles or teams."""
    assert launch_text.industry_list({"industries": ""})[:3] == ["BFSI", "EdTech", "Healthcare"]
    assert launch_text.industry_list({"industries": "Banking; insurance, Banking,\nAll industries"}) == ["Banking", "insurance"]
    names = launch_text.industry_list({})
    assert launch_text.pick_industries(["bfsi", "Operations managers", "EdTech", "Contact-center", "Retail & E-commerce", "Telecom"], names) == \
        ["BFSI", "EdTech", "Retail & E-commerce"]  # roles dropped, at most 3, exact names

    rows = [add(db, "Lead sync")]
    seen = []

    def model(surface, system, payload, **k):
        seen.append((system, payload))
        out = answer(rows)
        out["launches"][0]["industries"] = ["edtech", "Operations managers", "BFSI"]
        return out

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    launch_text.write_pending(db)
    row = db.get(MarketingFeature, rows[0].id)
    assert row.industries == ["EdTech", "BFSI"]
    assert seen[0][1]["industries"] == launch_text.industry_list() and "Never a" in seen[0][0]
    assert launch_text.table_text_out(row)["industries"] == ["EdTech", "BFSI"]
