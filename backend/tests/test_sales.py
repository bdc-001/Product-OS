"""Sales section (docs/sales-plan.md): opportunities, tasks, the switch, roles and the HubSpot pull."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import context
from app.database import SessionLocal
from app.models import Workspace
from app.services import hubspot
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


@pytest.fixture
def team(native, client):
    slug = f"sales-{uuid.uuid4().hex[:6]}"
    return {role: signed_in(slug, role, name=role.title() + " Person") for role in ("owner", "admin", "member")}


def _h(who):
    return _headers(who)


def _deal(client, who, **extra):
    body = {"company": "Acme Bank", "use_case": "Collections QA", **extra}
    return client.post("/api/sales/deals", headers=_h(who), json=body)


def test_member_creates_a_deal_and_duplicates_need_confirmation(team, client):
    created = _deal(client, team["member"], contact_name="Priya", contact_email="Priya@Acme.example")
    assert created.status_code == 200, created.text
    deal = created.json()
    assert deal["name"] == "Acme Bank" and deal["stage"] == "Discovery" and deal["owner_name"] == "Member Person"
    assert deal["contacts"][0]["email"] == "priya@acme.example"
    again = _deal(client, team["member"], use_case="Agent coaching")
    assert again.status_code == 409 and again.json()["detail"]["matches"][0]["id"] == deal["id"]
    assert _deal(client, team["member"], use_case="Agent coaching", separate=True).status_code == 200
    listed = client.get("/api/sales/deals?q=acme", headers=_h(team["member"])).json()
    assert len(listed["deals"]) == 2 and listed["next_offset"] is None


def test_tasks_views_overdue_and_completion(team, client):
    deal = _deal(client, team["member"]).json()
    yesterday = (datetime.now() - timedelta(days=2)).date().isoformat()
    later = (datetime.now() + timedelta(days=5)).date().isoformat()
    h = _h(team["member"])
    late = client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=h, json={"title": "Send recap", "channel": "email", "due_date": yesterday}).json()
    client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=h, json={"title": "Pilot plan", "channel": "internal", "due_date": later})
    assert client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=h, json={"title": "Bad", "due_date": "next week"}).status_code == 422
    today = client.get("/api/sales/tasks?view=today", headers=h).json()["tasks"]
    assert [t["title"] for t in today] == ["Send recap"] and today[0]["overdue"] and today[0]["deal_name"] == "Acme Bank"
    assert [t["title"] for t in client.get("/api/sales/tasks?view=upcoming", headers=h).json()["tasks"]] == ["Pilot plan"]
    mine = client.get("/api/sales/tasks?view=today&mine=1", headers=_h(team["admin"])).json()["tasks"]
    assert mine == []  # owned by the member who created the deal
    done = client.patch(f"/api/sales/tasks/{late['id']}", headers=h, json={"status": "done", "note": "Sent from Gmail"}).json()
    assert done["status"] == "done" and done["completed_at"]
    overview = client.get("/api/sales", headers=h).json()
    assert overview["task_counts"]["done"] == 1 and overview["task_counts"]["overdue"] == 0 and overview["counts"]["active"] == 1
    detail = client.get(f"/api/sales/deals/{deal['id']}", headers=h).json()
    assert detail["next_task"]["title"] == "Pilot plan" and detail["open_tasks"] == 1


def test_paused_deals_leave_the_task_queue_and_interactions_are_logged(team, client):
    h = _h(team["member"])
    deal = _deal(client, team["member"]).json()
    client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=h, json={"title": "Call back"})
    client.patch(f"/api/sales/deals/{deal['id']}", headers=h, json={"paused": True, "stage": "POC"})
    assert client.get("/api/sales/tasks?view=today", headers=h).json()["tasks"] == []
    assert client.get("/api/sales/deals?view=paused", headers=h).json()["deals"][0]["stage"] == "POC"
    assert client.patch(f"/api/sales/deals/{deal['id']}", headers=h, json={"stage": "Maybe"}).status_code == 422
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    assert client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=h, json={"kind": "call", "occurred_at": future, "text": "x"}).status_code == 422
    now = datetime.now(timezone.utc).isoformat()
    note = client.post(f"/api/sales/deals/{deal['id']}/interactions", headers=h, json={"kind": "call", "occurred_at": now, "text": "Asked for pricing"}).json()
    assert note["created_by"] == "Member Person"
    assert client.get(f"/api/sales/deals/{deal['id']}", headers=h).json()["interactions"][0]["text"] == "Asked for pricing"


def test_only_admins_delete_and_change_sales_settings(team, client):
    deal = _deal(client, team["member"]).json()
    url = f"/api/sales/deals/{deal['id']}"
    assert client.request("DELETE", url, headers=_h(team["member"]), json={"confirmation": "DELETE"}).status_code == 403
    assert client.put("/api/sales/settings", headers=_h(team["member"]), json={"pipeline_id": "default", "stage_ids": ["a"]}).status_code == 403
    assert client.request("DELETE", url, headers=_h(team["admin"]), json={"confirmation": "nope"}).status_code == 422
    assert client.request("DELETE", url, headers=_h(team["admin"]), json={"confirmation": "DELETE", "company": "Other"}).status_code == 422
    assert client.request("DELETE", url, headers=_h(team["admin"]), json={"confirmation": "DELETE", "company": "acme  bank", "use_case": "x"}).status_code == 422  # use case too
    assert client.request("DELETE", url, headers=_h(team["admin"]), json={"confirmation": "DELETE", "company": "acme  bank", "use_case": "collections qa"}).json() == {"deleted": True}
    assert client.get(url, headers=_h(team["admin"])).status_code == 404


def test_sales_is_isolated_per_workspace_and_can_be_switched_off(team, client, native):
    deal = _deal(client, team["member"]).json()
    outsider = signed_in(f"other-{uuid.uuid4().hex[:6]}", "owner")
    assert client.get(f"/api/sales/deals/{deal['id']}", headers=_h(outsider)).status_code == 404
    assert client.get("/api/sales/deals", headers=_h(outsider)).json()["deals"] == []
    me = client.get("/api/me", headers=_h(team["member"])).json()
    assert me["workspace"]["sales_enabled"] is True and "sales.manage" in me["permissions"] and "sales.admin" not in me["permissions"]
    db = SessionLocal()
    try:
        with context.use(None), context.system():
            ws = db.get(Workspace, team["member"].workspace_id)
            ws.sales_enabled = False
            db.commit()
    finally:
        db.close()
    assert client.get("/api/sales", headers=_h(team["member"])).status_code == 404
    providers = client.get("/api/connections", headers=_h(team["owner"])).json()["providers"]
    assert not any(p["area"] == "sales" for p in providers) and {p["area"] for p in providers} >= {"shared", "marketing"}


def test_hubspot_pull_imports_contacts_and_keeps_local_edits(team, client, monkeypatch):
    admin, member = _h(team["admin"]), _h(team["member"])
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": "s1", "label": "Interest"}, {"value": "s2", "label": "Won"}]}])
    assert client.post("/api/sales/hubspot/preview", headers=member, json={}).status_code == 409
    assert client.get("/api/sales/hubspot/schema", headers=admin).json()["portal_id"] == "777"
    assert client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["zz"]}).status_code == 422
    saved = client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1"]}).json()
    assert saved["pipeline_label"] == "Sales" and saved["stage_ids"] == ["s1"]
    monkeypatch.setattr(hubspot, "search_deals", lambda pipeline, stages, owner="", **filters: [
        {"id": "11", "properties": {"dealname": "Acme renewal", "dealstage": "s1", "hubspot_owner_id": "5"}}])
    monkeypatch.setattr(hubspot, "owners", lambda: [{"id": "5", "name": "Sam Lee", "email": "s@acme.example", "active": True}])
    preview = client.post("/api/sales/hubspot/preview", headers=member, json={}).json()
    assert preview["rows"][0] == {"id": "11", "name": "Acme renewal", "stage": "Interest", "owner_id": "5", "owner_name": "Sam Lee", "amount": "",
                                  "currency": "", "close_date": None, "created_at": None, "last_modified": None}

    def snapshot(deal_id, stage_labels, pipeline_labels, portal, name="Acme renewal", contacts=None):
        return {"id": deal_id, "name": name, "company": "Acme Bank", "owner": {"name": "Sam Lee", "email": "s@acme.example"},
                "contacts": contacts if contacts is not None else [
                    {"hubspot_contact_id": "c1", "name": "Priya", "email": "p@acmebank.example", "phone": "", "role": "CXO", "linkedin": ""},
                    # A colleague on the deal (the team's own domain) is not imported as a buyer contact.
                    {"hubspot_contact_id": "c2", "name": "Our AE", "email": "ae@acme.example", "phone": "", "role": "AE", "linkedin": ""}],
                "hubspot": {"portal_id": portal, "pipeline": "p1", "pipeline_label": "Sales", "stage": "s1", "stage_label": stage_labels["s1"],
                            "owner_id": "5", "amount": "1000", "currency": "INR", "close_date": "", "description": "", "companies": [], "url": "https://app.hubspot.com/x", "synced_at": "now"}}
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    imported = client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]}).json()
    assert imported["created"] == 1 and imported["skipped"] == []
    deal_id = imported["deal_ids"][0]
    detail = client.get(f"/api/sales/deals/{deal_id}", headers=member).json()
    assert detail["owner_name"] == "Sam Lee" and [c["name"] for c in detail["contacts"]] == ["Priya"] and detail["hubspot"]["stage_label"] == "Interest"
    assert client.post("/api/sales/hubspot/preview", headers=member, json={}).json()["tracked"] == 1
    # A name edited in Loop survives the next sync; the CRM contact list follows HubSpot.
    client.patch(f"/api/sales/deals/{deal_id}", headers=member, json={"name": "Acme · collections"})
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda *a: snapshot(*a, name="Acme renewal 2026", contacts=[]))
    again = client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]}).json()
    assert again["updated"] == 1
    detail = client.get(f"/api/sales/deals/{deal_id}", headers=member).json()
    # A contact no longer on the HubSpot deal is kept and marked (history, matching), never deleted.
    assert detail["name"] == "Acme · collections" and [c["removed_from_crm"] for c in detail["contacts"]] == [True]
    assert client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["x1"]}).status_code == 422


def test_hubspot_owners_load_without_a_deal_search(team, client, monkeypatch):
    # A pipeline with more than 1,000 deals refuses the search, so the owner filter must not depend on it.
    monkeypatch.setattr(hubspot, "owners", lambda: [
        {"id": "9", "name": "Zed Former", "email": "zed@acme.example", "active": False},
        {"id": "5", "name": "Member Person", "email": team["member"].email.lower(), "active": True},
        {"id": "7", "name": "Asha", "email": "asha@acme.example", "active": True}])
    data = client.get("/api/sales/hubspot/owners", headers=_h(team["member"])).json()
    assert [o["name"] for o in data["owners"]] == ["Asha", "Member Person", "Zed Former (inactive)"]
    assert data["mine"] == "5"

    def refused():
        raise hubspot.HubSpotError("HubSpot refused access (HTTP 403).")
    monkeypatch.setattr(hubspot, "owners", refused)
    assert client.get("/api/sales/hubspot/owners", headers=_h(team["member"])).status_code in (400, 409, 502)


class _Response:
    def __init__(self, status, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data or {}, headers or {}
        self.content = b"{}"

    def json(self):
        return self._data


def test_search_reads_up_to_ten_thousand_deals_and_refuses_more(monkeypatch):
    monkeypatch.setattr("app.config.settings.hubspot_access_token", "pat-test")
    monkeypatch.setattr(hubspot.time, "sleep", lambda s: None)
    bodies = []

    def search(total):
        def post(url, json=None, **kwargs):
            bodies.append(json)
            start = int(json.get("after") or 0)
            page = [{"id": str(i)} for i in range(start, min(start + json["limit"], total))]
            nxt = start + json["limit"]
            return _Response(200, {"total": total, "results": page, **({"paging": {"next": {"after": str(nxt)}}} if nxt < total else {})})
        return post

    monkeypatch.setattr(hubspot, "post", search(10_000))
    assert len(hubspot.search_deals("p1", ["s1"])) == 10_000
    assert bodies[0]["limit"] == 200 and len(bodies) == 50
    monkeypatch.setattr(hubspot, "post", search(10_001))
    with pytest.raises(hubspot.HubSpotError, match="10,001 HubSpot deals match.*one stage or one owner at a time"):
        hubspot.search_deals("p1", ["s1"])


def test_rate_limited_requests_are_retried(monkeypatch):
    monkeypatch.setattr("app.config.settings.hubspot_access_token", "pat-test")
    waits = []
    monkeypatch.setattr(hubspot.time, "sleep", waits.append)
    replies = [_Response(429, headers={"Retry-After": "1"}), _Response(429), _Response(200, {"portalId": 42})]
    monkeypatch.setattr(hubspot, "get", lambda *a, **k: replies.pop(0))
    assert hubspot.portal_id() == "42" and len(waits) == 2
    monkeypatch.setattr(hubspot, "get", lambda *a, **k: _Response(429))
    with pytest.raises(hubspot.HubSpotError, match="rate limiting"):
        hubspot.portal_id()


def test_a_large_pipeline_can_be_pulled_one_stage_at_a_time(team, client, monkeypatch):
    admin, member = _h(team["admin"]), _h(team["member"])
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": "s1", "label": "Interest"}, {"value": "s2", "label": "Dormant"}]}])
    client.get("/api/sales/hubspot/schema", headers=admin)
    client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1", "s2"]})
    asked = []
    monkeypatch.setattr(hubspot, "search_deals", lambda pipeline, stages, owner="", **filters: asked.append(stages) or [])
    monkeypatch.setattr(hubspot, "owners", lambda: [])
    assert client.post("/api/sales/hubspot/preview", headers=member, json={"stage_id": "s2"}).status_code == 200
    assert client.post("/api/sales/hubspot/preview", headers=member, json={}).status_code == 200
    assert asked == [["s2"], ["s1", "s2"]]
    assert client.post("/api/sales/hubspot/preview", headers=member, json={"stage_id": "s9"}).status_code == 422
    stages = client.get("/api/sales", headers=member).json()["config"]["stages"]
    assert stages == [{"id": "s1", "label": "Interest"}, {"id": "s2", "label": "Dormant"}]


def test_deals_still_list_when_the_key_cannot_read_owners(team, client, monkeypatch):
    admin, member = _h(team["admin"]), _h(team["member"])
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": "s1", "label": "Interest"}]}])
    client.get("/api/sales/hubspot/schema", headers=admin)
    client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1"]})
    monkeypatch.setattr(hubspot, "search_deals", lambda *a, **k: [{"id": "11", "properties": {"dealname": "Acme", "dealstage": "s1", "hubspot_owner_id": "5"}}])

    def no_owner_scope():
        raise hubspot.HubSpotError(hubspot.OWNERS_SCOPE_HELP)
    monkeypatch.setattr(hubspot, "owners", no_owner_scope)
    preview = client.post("/api/sales/hubspot/preview", headers=member, json={})
    assert preview.status_code == 200
    data = preview.json()
    assert data["rows"][0]["owner_name"] == "Owner 5" and "crm.objects.owners.read" in data["owner_warning"]
    assert "crm.objects.owners.read" in client.get("/api/sales/hubspot/owners", headers=member).json()["detail"]


def test_a_hubspot_deals_stage_is_hubspots_and_the_pipeline_sets_the_stage_list(team, client, monkeypatch):
    admin, member = _h(team["admin"]), _h(team["member"])
    assert client.get("/api/sales", headers=member).json()["stages"][0] == "Discovery"  # Loop's own until a pipeline is chosen
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [
        {"value": "s1", "label": "Meeting Done"}, {"value": "s2", "label": "Negotiation"}]}])
    client.get("/api/sales/hubspot/schema", headers=admin)
    client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1", "s2"]})

    def snapshot(deal_id, stage_labels, pipeline_labels, portal, stage="s1"):
        return {"id": deal_id, "name": "Acme renewal", "company": "Acme Bank", "owner": {}, "contacts": [],
                "hubspot": {"portal_id": portal, "pipeline": "p1", "pipeline_label": "Sales", "stage": stage, "stage_label": stage_labels[stage],
                            "owner_id": "", "amount": "", "currency": "", "close_date": "", "description": "", "companies": [], "url": "", "synced_at": "now"}}
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    deal_id = client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]}).json()["deal_ids"][0]
    deal = client.get(f"/api/sales/deals/{deal_id}", headers=member).json()
    assert deal["stage"] == "Meeting Done" and deal["stage_source"] == "hubspot"
    # Changed in Loop: refused (Loop never writes to HubSpot). Changed in HubSpot: arrives with the next pull.
    assert client.patch(f"/api/sales/deals/{deal_id}", headers=member, json={"stage": "Negotiation"}).status_code == 422
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda *a: snapshot(*a, stage="s2"))
    client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]})
    assert client.get(f"/api/sales/deals/{deal_id}", headers=member).json()["stage"] == "Negotiation"
    # The pipeline's stages are now the Sales stages, also for deals added by hand.
    overview = client.get("/api/sales", headers=member).json()
    assert overview["stages"][:2] == ["Meeting Done", "Negotiation"]
    manual = client.post("/api/sales/deals", headers=member, json={"company": "Beta Bank", "use_case": "QA"}).json()
    assert manual["stage"] == "Meeting Done" and manual["stage_source"] == "loop"
    assert client.post("/api/sales/deals", headers=member, json={"company": "Gamma", "use_case": "QA", "stage": "POC"}).status_code == 422
    assert client.patch(f"/api/sales/deals/{manual['id']}", headers=member, json={"stage": "Negotiation"}).json()["stage"] == "Negotiation"


def test_filters_list_only_values_with_deals_and_count_them(team, client, monkeypatch):
    h = _h(team["member"])
    for company, stage, owner in (("Acme", "POC", "Asha"), ("Beta", "POC", ""), ("Gamma", "Evaluation", "Asha"), ("Delta", "Discovery", "Ravi")):
        deal = _deal(client, team["member"], company=company, separate=True).json()
        client.patch(f"/api/sales/deals/{deal['id']}", headers=h, json={"stage": stage, "owner_name": owner})
    facets = client.get("/api/sales/deals/facets", headers=h).json()
    assert facets["total"] == 4
    assert [(s["value"], s["count"]) for s in facets["stages"]] == [("Discovery", 1), ("Evaluation", 1), ("POC", 2)]  # pipeline order, only used stages
    assert [(o["label"], o["count"]) for o in facets["owners"]] == [("Asha", 2), ("Ravi", 1), ("Unassigned", 1)]
    # Each list counts what the other filters leave.
    in_poc = client.get("/api/sales/deals/facets?stage=POC", headers=h).json()
    assert in_poc["total"] == 2 and [(o["label"], o["count"]) for o in in_poc["owners"]] == [("Asha", 1), ("Unassigned", 1)]
    unassigned = client.get("/api/sales/deals?owner=__unassigned__", headers=h).json()["deals"]
    assert [d["company"] for d in unassigned] == ["Beta"]
    assert client.get("/api/sales/deals?stage=POC&owner=Asha", headers=h).json()["deals"][0]["company"] == "Acme"


def test_deals_without_owner_names_keep_their_hubspot_owner(team, client, monkeypatch):
    admin, member = _h(team["admin"]), _h(team["member"])
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": "s1", "label": "Intent"}]}])
    client.get("/api/sales/hubspot/schema", headers=admin)
    client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1"]})

    def snapshot(deal_id, stage_labels, pipeline_labels, portal, owner=None):
        return {"id": deal_id, "name": "Acme", "company": "Acme Bank", "owner": owner or {}, "contacts": [],
                "hubspot": {"portal_id": portal, "pipeline": "p1", "pipeline_label": "Sales", "stage": "s1", "stage_label": "Intent",
                            "owner_id": "42", "amount": "", "currency": "", "close_date": "", "description": "", "companies": [], "url": "", "synced_at": "now"}}
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    deal_id = client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]}).json()["deal_ids"][0]
    assert client.get(f"/api/sales/deals/{deal_id}", headers=member).json()["owner_name"] == "HubSpot owner 42"
    # With the owners permission, the next pull brings the real name.
    monkeypatch.setattr(hubspot, "deal_snapshot", lambda *a: snapshot(*a, owner={"name": "Sam Lee", "email": "s@acme.example"}))
    client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]})
    assert client.get(f"/api/sales/deals/{deal_id}", headers=member).json()["owner_name"] == "Sam Lee"


def _hubspot_setup(client, team, monkeypatch, stages=(("s1", "Intent"), ("s2", "Paid Pilot"), ("s3", "Closed won"))):
    admin = _h(team["admin"])
    monkeypatch.setattr(hubspot, "connected", lambda: True)
    monkeypatch.setattr(hubspot, "portal_id", lambda: "777")
    monkeypatch.setattr(hubspot, "pipelines", lambda: [{"value": "p1", "label": "Sales", "stages": [{"value": v, "label": l} for v, l in stages]}])
    client.get("/api/sales/hubspot/schema", headers=admin)
    client.put("/api/sales/settings", headers=admin, json={"pipeline_id": "p1", "stage_ids": ["s1", "s2"]})


def _snap(deal_id, stage_labels, pipeline_labels, portal, stage="s1", contacts=None):
    return {"id": deal_id, "name": f"Deal {deal_id}", "company": f"Company {deal_id}", "owner": {}, "contacts": contacts or [],
            "hubspot": {"portal_id": portal, "pipeline": "p1", "pipeline_label": "Sales", "stage": stage, "stage_label": stage_labels[stage],
                        "owner_id": "9", "amount": "", "currency": "", "close_date": "", "description": "", "companies": [], "url": "", "synced_at": "now"}}


def test_the_daily_sync_keeps_hubspot_deals_current_and_imports_new_ones(team, client, monkeypatch):
    from app.services.sales_sync import sync_hubspot
    from app.workspaces import in_workspace

    member = _h(team["member"])
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "deal_snapshot", _snap)
    client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11", "12"]})
    # Overnight: 11 moved to Paid Pilot, 12 was won (left the tracked stages), 13 is new.
    row = lambda i, stage, owner="9": {"id": i, "properties": {"dealname": f"Deal {i}", "dealstage": stage, "pipeline": "p1", "hubspot_owner_id": owner, "amount": "5000"}}
    monkeypatch.setattr(hubspot, "search_deals", lambda pipeline, stages, owner="": [row("11", "s2", "5"), row("13", "s1")])
    monkeypatch.setattr(hubspot, "batch_read_deals", lambda ids: [row("12", "s3")])
    monkeypatch.setattr(hubspot, "owners", lambda: [{"id": "5", "name": "Asha", "email": "a@x.test", "active": True}])
    db = SessionLocal()
    try:
        with in_workspace(db, team["member"].workspace_id):
            result = sync_hubspot(db)
    finally:
        db.close()
    assert result["ok"] and result["updated"] == 1 and result["moved"] == 1 and result["created"] == 1, result
    deals = {d["name"]: d for d in client.get("/api/sales/deals?view=all", headers=member).json()["deals"]}
    assert deals["Deal 11"]["stage"] == "Paid Pilot" and deals["Deal 11"]["owner_name"] == "Asha"
    assert deals["Deal 12"]["stage"] == "Closed won" and "Deal 13" in deals
    # Auto-import off: new deals wait for a person to pull them.
    client.put("/api/sales/settings", headers=_h(team["admin"]), json={"pipeline_id": "p1", "stage_ids": ["s1", "s2"], "auto_import": False})
    monkeypatch.setattr(hubspot, "search_deals", lambda pipeline, stages, owner="": [row("11", "s2", "5"), row("14", "s1")])
    db = SessionLocal()
    try:
        with in_workspace(db, team["member"].workspace_id):
            later = sync_hubspot(db)
    finally:
        db.close()
    assert later["created"] == 0 and later["new_waiting"] == 1 and later["auto_import"] is False


def test_fireflies_meetings_land_on_the_one_matching_deal_once(team, client, monkeypatch):
    from app.services import fireflies
    from app.workspaces import in_workspace

    member = _h(team["member"])
    acme = _deal(client, team["member"], company="Acme Bank", contact_name="Priya", contact_email="priya@acmebank.example").json()
    beta = _deal(client, team["member"], company="Beta Finance", contact_name="Ravi", contact_email="ravi@beta.example", separate=True).json()
    _deal(client, team["member"], company="Gmail Co", contact_name="G", contact_email="someone@gmail.com", separate=True)
    meetings = [
        {"id": "m1", "title": "Acme pilot review", "date": 1795000000000, "transcript_url": "https://app.fireflies.ai/view/m1",
         "meeting_attendees": [{"email": "priya@acmebank.example"}, {"email": team["member"].email}], "summary": {"overview": "Pilot is on track.", "action_items": "Send pricing"}},
        {"id": "m2", "title": "Beta intro", "date": 1795000000000, "participants": ["cfo@beta.example"]},           # company domain
        {"id": "m3", "title": "Both banks", "date": 1795000000000, "participants": ["priya@acmebank.example, ravi@beta.example"]},  # two deals
        {"id": "m4", "title": "Random gmail", "date": 1795000000000, "participants": ["x@gmail.com"]},              # personal domain
    ]
    monkeypatch.setattr(fireflies, "transcripts", lambda key, since, *a, **k: meetings)
    monkeypatch.setattr(fireflies, "api_key", lambda: "ff-key")

    def run():
        db = SessionLocal()
        try:
            with in_workspace(db, team["member"].workspace_id, user_id=team["member"].user_id):
                return fireflies.sync_member(db, team["member"].user_id, team["member"].email)
        finally:
            db.close()
    first = run()
    # A contact's email is exact (logged); a company domain only, or two deals, waits for a person (Sales → review).
    assert first["logged"] == 1 and first["to_review"] == 2 and first["ambiguous"] == ["Both banks"] and first["unmatched"] == ["Random gmail"], first
    acme_notes = client.get(f"/api/sales/deals/{acme['id']}", headers=member).json()["interactions"]
    assert acme_notes[0]["kind"] == "meeting" and "Pilot is on track." in acme_notes[0]["text"] and "Send pricing" in acme_notes[0]["text"]
    assert client.get(f"/api/sales/deals/{beta['id']}", headers=member).json()["interactions"] == []
    assert run()["logged"] == 0 and run()["already_logged"] == 3  # recorded once, however often it is read


def test_pull_filters_narrow_the_hubspot_search_itself(team, client, monkeypatch):
    from app.api.routers import sales as sales_router

    member = _h(team["member"])
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "_headers", lambda: {"Authorization": "Bearer pat-test"})  # the workspace has no key
    monkeypatch.setattr(sales_router, "now_local", lambda: datetime(2026, 11, 18, 12, 0))
    monkeypatch.setattr(hubspot, "owners", lambda: [])
    bodies = []

    def post(url, json=None, **kwargs):
        bodies.append(json)
        return _Response(200, {"total": 1, "results": [{"id": "21", "properties": {
            "dealname": "Acme", "dealstage": "s1", "amount": "250000", "deal_currency_code": "INR", "closedate": "2026-12-15T00:00:00Z",
            "createdate": "2026-11-12T08:00:00Z", "hs_lastmodifieddate": "2026-11-17T09:30:00.120Z"}}]})
    monkeypatch.setattr(hubspot, "post", post)
    started = datetime.utcnow()
    data = client.post("/api/sales/hubspot/preview", headers=member, json={
        "owner_id": "5", "updated_days": 30, "created_days": 7, "close": "this_quarter", "sort": "amount"}).json()
    assert data["rows"][0]["amount"] == "250000" and data["rows"][0]["close_date"] == "2026-12-15"
    assert data["rows"][0]["last_modified"].startswith("2026-11-17") and data["rows"][0]["currency"] == "INR"
    body = bodies[-1]
    filters = {f["propertyName"]: f for f in body["filterGroups"][0]["filters"]}
    assert len(body["filterGroups"][0]["filters"]) <= 6  # HubSpot's limit for one filter group
    assert filters["hubspot_owner_id"]["value"] == "5" and filters["dealstage"]["values"] == ["s1", "s2"]
    ms = lambda d: int(d.replace(tzinfo=timezone.utc).timestamp() * 1000)
    assert filters["closedate"] == {"propertyName": "closedate", "operator": "BETWEEN", "value": str(ms(datetime(2026, 10, 1))),
                                    "highValue": str(ms(datetime(2027, 1, 1)) - 1)}
    assert filters["hs_lastmodifieddate"]["operator"] == "GTE"
    assert abs(int(filters["hs_lastmodifieddate"]["value"]) - ms(started - timedelta(days=30))) < 60_000
    assert filters["createdate"]["operator"] == "GTE" and abs(int(filters["createdate"]["value"]) - ms(started - timedelta(days=7))) < 60_000
    assert body["sorts"] == [{"propertyName": "amount", "direction": "DESCENDING"}]
    # Overdue: closing before today; next quarter rolls into the next year.
    client.post("/api/sales/hubspot/preview", headers=member, json={"close": "overdue", "sort": "close_date"})
    overdue = {f["propertyName"]: f for f in bodies[-1]["filterGroups"][0]["filters"]}["closedate"]
    assert overdue == {"propertyName": "closedate", "operator": "LT", "value": str(ms(datetime(2026, 11, 18)))}
    assert bodies[-1]["sorts"] == [{"propertyName": "closedate", "direction": "ASCENDING"}]
    assert "hs_lastmodifieddate" not in {f["propertyName"] for f in bodies[-1]["filterGroups"][0]["filters"]}
    client.post("/api/sales/hubspot/preview", headers=member, json={"close": "next_quarter"})
    nxt = {f["propertyName"]: f for f in bodies[-1]["filterGroups"][0]["filters"]}["closedate"]
    assert nxt["value"] == str(ms(datetime(2027, 1, 1))) and nxt["highValue"] == str(ms(datetime(2027, 4, 1)) - 1)
    assert bodies[-1]["sorts"] == [{"propertyName": "hs_lastmodifieddate", "direction": "DESCENDING"}]  # the default
    for bad in ({"updated_days": 5}, {"created_days": "soon"}, {"close": "next_year"}, {"sort": "stage"}):
        assert client.post("/api/sales/hubspot/preview", headers=member, json=bad).status_code == 422, bad


def test_opportunities_filter_by_last_update_and_close_date_and_sort(team, client, monkeypatch):
    from app.api.routers import sales as sales_router
    from app.models import SalesDeal
    from app.workspaces import in_workspace

    member = _h(team["member"])
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(sales_router, "now_local", lambda: datetime(2026, 11, 18, 12, 0))
    values = {"11": ("50000", "2026-11-25"), "12": ("1200.5", "2026-12-20"), "13": ("", "2026-10-01"), "14": ("1,000", "")}

    def snapshot(deal_id, stage_labels, pipeline_labels, portal):
        snap = _snap(deal_id, stage_labels, pipeline_labels, portal)
        snap["hubspot"].update(amount=values[deal_id][0], close_date=values[deal_id][1], last_modified="2026-11-17T09:30:00Z")
        return snap
    monkeypatch.setattr(hubspot, "deal_snapshot", snapshot)
    client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11", "12", "13", "14"]})
    _deal(client, team["member"], company="Zeta Bank")  # by hand: no amount, no close date
    db = SessionLocal()
    try:
        with in_workspace(db, team["member"].workspace_id):
            db.query(SalesDeal).filter(SalesDeal.hubspot_deal_id == "12").one().updated_at = datetime.utcnow() - timedelta(days=40)
            db.commit()
    finally:
        db.close()

    def names(**params):
        response = client.get("/api/sales/deals", headers=member, params=params)
        assert response.status_code == 200, response.text
        return [d["company"] for d in response.json()["deals"]]
    assert names(sort="amount") == ["Company 11", "Company 12", "Zeta Bank", "Company 14", "Company 13"]  # no amount: last, newest first
    assert names(sort="close_date") == ["Company 13", "Company 11", "Company 12", "Zeta Bank", "Company 14"]
    assert names(sort="company") == ["Company 11", "Company 12", "Company 13", "Company 14", "Zeta Bank"]
    assert names(close="this_month") == ["Company 11"]
    assert set(names(close="this_quarter")) == {"Company 11", "Company 12", "Company 13"}
    assert names(close="overdue") == ["Company 13"]
    assert set(names(close="none")) == {"Company 14", "Zeta Bank"}
    assert "Company 12" not in names(updated=30) and "Company 12" in names(updated=90)
    assert client.get("/api/sales/deals?updated=5", headers=member).status_code == 422
    assert client.get("/api/sales/deals?close=someday", headers=member).status_code == 422
    assert client.get("/api/sales/deals?sort=stage", headers=member).status_code == 422
    # Pages stay in order under a sort.
    first = client.get("/api/sales/deals?sort=amount&limit=2", headers=member).json()
    second = client.get(f"/api/sales/deals?sort=amount&limit=2&offset={first['next_offset']}", headers=member).json()
    assert [d["company"] for d in first["deals"] + second["deals"]] == ["Company 11", "Company 12", "Zeta Bank", "Company 14"]
    row = first["deals"][0]
    assert row["amount"] == "50000" and row["close_date"] == "2026-11-25" and row["last_modified"] == "2026-11-17T09:30:00Z"
    # Facets count with the same filters.
    facets = client.get("/api/sales/deals/facets?close=this_quarter&updated=30", headers=member).json()
    assert facets["total"] == 2 and sum(s["count"] for s in facets["stages"]) == 2
    assert client.get("/api/sales/deals/facets?close=none", headers=member).json()["total"] == 2
    assert client.get("/api/sales/deals/facets?updated=1", headers=member).status_code == 422


def test_the_daily_sync_records_hubspots_last_change_and_close_date(team, client, monkeypatch):
    from app.services.sales_sync import sync_hubspot
    from app.workspaces import in_workspace

    member = _h(team["member"])
    _hubspot_setup(client, team, monkeypatch)
    monkeypatch.setattr(hubspot, "deal_snapshot", _snap)
    client.post("/api/sales/hubspot/import", headers=member, json={"ids": ["11"]})
    row = {"id": "11", "properties": {"dealname": "Deal 11", "dealstage": "s1", "pipeline": "p1", "hubspot_owner_id": "9",
                                      "closedate": "2027-01-31T00:00:00Z", "hs_lastmodifieddate": "2026-11-18T04:00:00Z"}}
    monkeypatch.setattr(hubspot, "search_deals", lambda pipeline, stages, owner="", **k: [row])
    monkeypatch.setattr(hubspot, "owners", lambda: [])
    db = SessionLocal()
    try:
        with in_workspace(db, team["member"].workspace_id):
            result = sync_hubspot(db)
    finally:
        db.close()
    assert result["updated"] == 1, result  # a new close date counts as a change
    deal = client.get("/api/sales/deals", headers=member).json()["deals"][0]
    assert deal["close_date"] == "2027-01-31" and deal["last_modified"] == "2026-11-18T04:00:00Z"


def test_owner_list_includes_people_who_left(monkeypatch):
    """HubSpot lists deactivated users only with archived=true; their deals must still show a name."""
    from app.services import hubspot

    calls = []

    def fake(method, path, body=None):
        calls.append(path)
        if "archived=true" in path:
            return {"results": [{"id": "9", "firstName": "Former", "lastName": "Rep", "email": "F@x.example"},
                                {"id": "1", "firstName": "Asha"}]}
        return {"results": [{"id": "1", "firstName": "Asha", "email": "asha@x.example"}]}

    monkeypatch.setattr(hubspot, "_call", fake)
    owners = {o["id"]: o for o in hubspot.owners()}
    assert owners["9"] == {"id": "9", "name": "Former Rep", "email": "f@x.example", "active": False}
    assert owners["1"]["active"] is True and len(owners) == 2
    assert any("archived=true" in c for c in calls)

    monkeypatch.setattr(hubspot, "_call", lambda m, p, b=None: (_ for _ in ()).throw(hubspot.HubSpotError("HTTP 404")) if "archived" not in p
                        else {"firstName": "Former", "lastName": "Rep", "email": "f@x.example"})
    assert hubspot._owner("9") == {"name": "Former Rep", "email": "f@x.example"}


def test_my_tasks_match_a_name_only_when_no_other_member_has_it(native, client):
    slug = f"names-{uuid.uuid4().hex[:6]}"
    sam = signed_in(slug, "member", name="Sam Lee")
    deal = client.post("/api/sales/deals", headers=_h(sam), json={"company": "Named Co", "use_case": "QA", "owner_name": "Sam Lee"}).json()
    client.post(f"/api/sales/deals/{deal['id']}/tasks", headers=_h(sam), json={"title": "Call back", "channel": "call"})
    mine = lambda who: [t["title"] for t in client.get("/api/sales/tasks?view=today&mine=true", headers=_h(who)).json()["tasks"]]  # noqa: E731
    assert mine(sam) == ["Call back"]   # the deal's owner, by a name only Sam has
    other = signed_in(slug, "member", name="Sam Lee")  # a second Sam Lee joins
    assert mine(sam) == [] and mine(other) == []  # a shared name hands nobody's work to anybody
