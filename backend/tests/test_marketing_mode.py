"""Marketing-only mode (AC-4479): switched by internal staff only; hides the product-management modules
in the API, the pipeline catalog, run history and the scheduler; the daily sync passes without Jira or Cliq."""

import uuid

import pytest

from app import context, marketing_mode
from app.database import SessionLocal
from app.models import PipelineConfig, Workspace
from tests.test_auth import _headers, client, native  # noqa: F401  (fixtures)
from tests.test_internal import _audit, setup  # noqa: F401  (fixtures)


def _workspace(slug: str) -> Workspace:
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            return db.query(Workspace).filter(Workspace.slug == slug).one()
        finally:
            db.close()


def _switch(client, staff_token, workspace_id: int, on: bool):
    return client.patch(f"/api/internal/workspaces/{workspace_id}", headers=_headers(staff_token), json={"marketing_only": on})


@pytest.fixture
def marketing_only(setup, client):
    ws = _workspace(setup["customer"])
    assert _switch(client, setup["staff"]["owner"], ws.id, True).status_code == 200
    return {**setup, "workspace_id": ws.id}


def test_off_by_default_and_only_internal_admins_switch_it(setup, client):
    owner, member, customer = setup["staff"]["owner"], setup["staff"]["member"], setup["customer_owner"]
    ws = _workspace(setup["customer"])
    assert ws.marketing_only is False
    assert client.get("/api/me", headers=_headers(customer)).json()["workspace"]["marketing_only"] is False
    assert _switch(client, member, ws.id, True).status_code == 403  # internal members only view
    assert _switch(client, customer, ws.id, True).status_code == 404  # the workspace's own owner cannot
    internal_id = _workspace(setup["internal"]).id
    assert _switch(client, owner, internal_id, True).status_code == 400
    assert _switch(client, owner, 999_999, True).status_code == 404

    switched = _switch(client, owner, ws.id, True)
    assert switched.status_code == 200 and switched.json()["marketing_only"] is True
    assert client.get("/api/me", headers=_headers(customer)).json()["workspace"]["marketing_only"] is True
    rows = client.get("/api/internal/overview", headers=_headers(owner)).json()["workspaces"]
    assert next(w for w in rows if w["id"] == ws.id)["marketing_only"] is True
    assert len(_audit(setup["internal"], "workspace.marketing_only")) == 1  # who changed it
    assert len(_audit(setup["customer"], "workspace.marketing_only")) == 1  # the workspace sees it too
    _switch(client, owner, ws.id, True)  # no change: no new audit rows
    assert len(_audit(setup["customer"], "workspace.marketing_only")) == 1


def test_created_in_marketing_only_mode_from_the_console(setup, client):
    slug = f"mkt-{uuid.uuid4().hex[:6]}"
    body = {"name": "Marketing", "slug": slug, "owner_email": "pmm@acme.test", "marketing_only": True}
    assert client.post("/api/internal/workspaces", headers=_headers(setup["staff"]["owner"]), json=body).status_code == 200
    assert _workspace(slug).marketing_only is True
    plain = {**body, "slug": f"std-{uuid.uuid4().hex[:6]}"}
    plain.pop("marketing_only")
    assert client.post("/api/internal/workspaces", headers=_headers(setup["staff"]["owner"]), json=plain).status_code == 200
    assert _workspace(plain["slug"]).marketing_only is False


@pytest.mark.parametrize("method,path", [
    ("get", "/api/issues"),
    ("get", "/api/messages"),
    ("get", "/api/prd"),
    ("get", "/api/prototypes"),
    ("get", "/api/roadmap"),
    ("get", "/api/copilot/thread"),
    ("get", "/api/codebase/status"),
    ("get", "/api/release-asks"),
    ("get", "/api/insights"),
    ("get", "/api/cards/hidden"),
    ("get", "/api/standup/latest"),
    ("post", "/api/pipeline/run"),
    ("post", "/api/refresh/jira"),
    ("post", "/api/refresh/cliq"),
    ("post", "/api/refresh/roadmap"),
    ("post", "/api/refresh/overview"),
    ("post", "/api/competitors/signals/1/ticket"),
])
def test_product_management_api_answers_404(marketing_only, client, method, path):
    response = getattr(client, method)(path, headers=_headers(marketing_only["customer_owner"]))
    assert response.status_code == 404
    assert response.json()["detail"] == marketing_mode.NOT_AVAILABLE


def test_marketing_notes_and_library_stay_and_switching_off_restores(marketing_only, client):
    customer = marketing_only["customer_owner"]
    for path in ("/api/notes", "/api/library/documents", "/api/comms", "/api/me", "/api/avatar-videos"):
        response = client.get(path, headers=_headers(customer))
        assert response.status_code != 404, path
    assert _switch(client, marketing_only["staff"]["owner"], marketing_only["workspace_id"], False).status_code == 200
    assert client.get("/api/prd", headers=_headers(customer)).status_code == 200


def test_catalog_hides_product_management_pipelines(marketing_only, client):
    customer = marketing_only["customer_owner"]
    ids = {p["id"] for p in client.get("/api/pipelines", headers=_headers(customer)).json()["pipelines"]}
    assert not ids & marketing_mode.HIDDEN_PIPELINES
    assert {"daily-sync", "codebase", "release-notes", "feature-discovery", "notes", "library", "avatar-videos"} <= ids
    assert not ids & {"comms", "artifacts"}  # removed from the product
    assert client.get("/api/pipelines/briefing", headers=_headers(customer)).status_code == 404
    assert client.patch("/api/pipelines/briefing", headers=_headers(customer), json={"enabled": True}).status_code == 404
    assert client.post("/api/pipelines/jira-sync/run", headers=_headers(customer)).status_code in {400, 404, 409, 422}
    assert client.get("/api/pipelines/codebase", headers=_headers(customer)).status_code == 200


def test_onboarding_needs_no_jira_or_team(marketing_only, client):
    steps = client.get("/api/workspace", headers=_headers(marketing_only["customer_owner"])).json()["onboarding"]["steps"]
    assert [s["id"] for s in steps] == ["profile", "connections", "repository"]


def test_scheduler_skips_product_management_schedules_in_marketing_only_workspaces(marketing_only):
    from datetime import datetime, timedelta

    from app.pipelines import scheduler

    past = datetime.utcnow() - timedelta(days=2)
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            for pipeline_id in ("briefing", "feature-discovery"):  # seeded with the workspace
                row = (db.query(PipelineConfig)
                       .filter(PipelineConfig.workspace_id == marketing_only["workspace_id"], PipelineConfig.pipeline_id == pipeline_id).one())
                row.enabled, row.schedule, row.schedule_enabled = True, "* * * * *", True
                row.last_fired_at, row.next_fire_at = past, None  # the anchor: due long ago
            db.commit()
        finally:
            db.close()
    with context.use(None):  # the scheduler thread has no active workspace
        due = {pid for wid, _cid, pid in scheduler.due_configs(datetime.utcnow()) if wid == marketing_only["workspace_id"]}
    assert due == {"feature-discovery"}   # a sync component; "Sync everything" itself is never scheduled


def test_daily_sync_is_ok_without_jira_or_cliq_and_lists_them_as_skipped(monkeypatch, tmp_path):
    from app.services import marketing_manager, refresh

    monkeypatch.setattr(refresh, "codebase_root", lambda: tmp_path)
    monkeypatch.setattr(refresh, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(refresh, "update_index", lambda *a, **k: {})
    monkeypatch.setattr(refresh, "list_recent_branches", lambda **k: {"branches": ["main"]})
    monkeypatch.setattr("app.services.release_worker.detect_and_enqueue", lambda *a, **k: [])
    monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: {"ok": True, "created": 0})
    monkeypatch.setattr(marketing_manager, "refresh_marketing_repository", lambda *a, **k: {"ok": True, "count": 0, "error": ""})
    monkeypatch.setattr(marketing_mode, "is_on", lambda *a, **k: True)
    db = SessionLocal()
    try:
        result = refresh.refresh_platform(db)
    finally:
        db.close()
    assert result["ok"] is True and result["error"] == ""
    for name in ("jira", "cliq", "roadmap"):
        assert result["steps"][name]["status"] == "skipped"
        assert "Marketing-only" in result["steps"][name]["reason"]
    repository = next(step for step in result["steps"].values() if step.get("kind") == "repository")
    assert repository["status"] == "passed" and result["steps"]["competitors"]["ok"] is True
    assert all(repository["steps"][name].get("ok") is True for name in ("codebase", "branches", "releases", "marketing"))


def test_sales_is_on_by_default_and_internal_staff_switch_it_off(setup, client):
    owner, customer = setup["staff"]["owner"], setup["customer_owner"]
    ws = _workspace(setup["customer"])
    assert ws.sales_enabled is True
    assert client.get("/api/sales", headers=_headers(customer)).status_code == 200
    assert client.patch(f"/api/internal/workspaces/{ws.id}", headers=_headers(customer), json={"sales_enabled": False}).status_code == 404
    assert client.patch(f"/api/internal/workspaces/{ws.id}", headers=_headers(owner), json={}).status_code == 422
    off = client.patch(f"/api/internal/workspaces/{ws.id}", headers=_headers(owner), json={"sales_enabled": False}).json()
    assert off["sales_enabled"] is False and off["marketing_only"] is False
    assert client.get("/api/me", headers=_headers(customer)).json()["workspace"]["sales_enabled"] is False
    assert client.get("/api/sales", headers=_headers(customer)).status_code == 404
    assert len(_audit(setup["customer"], "workspace.sales_enabled")) == 1
    rows = client.get("/api/internal/overview", headers=_headers(owner)).json()["workspaces"]
    assert next(w for w in rows if w["id"] == ws.id)["sales_enabled"] is False
