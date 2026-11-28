"""Several repositories per workspace (AC-4483): a Tracked switch, per-repository Daily sync, releases,
discovery history, features, Sheet tabs and Drive folders."""

import uuid
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy import create_engine, text

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import context
from app.database import SessionLocal, alembic_config, get_db
from app.models import MarketingFeature, MarketingScan, ReleaseJob, Repository
from app.services import repos
from app.workspaces import create_workspace


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _workspace(db):
    ws = create_workspace(db, f"Multi {uuid.uuid4().hex[:6]}")
    return context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, role="owner", user_id=1)


def _repo(db, name, *, tracked=True, **fields):
    row = Repository(name=name, remote_url=f"https://bitbucket.org/acme/{name.lower()}.git", tracked=tracked,
                     default_branch="main", product_branch="main", **fields)
    db.add(row)
    db.commit()
    return row


# The switch and the repository a piece of work runs for


def test_use_repository_switches_every_repository_setting_and_folder(db):
    from app.config import settings
    from app.storage import RepoDir

    with context.use(_workspace(db)):
        one = _repo(db, "Atlas", path_scopes=["atlas/"], mainline_path_scopes=["atlas/"])
        two = _repo(db, "Vector", mainline_path_scopes=["vector/"])
        folder = RepoDir("codebase")
        with repos.use_repository(one):
            assert settings.repository_id == one.id and repos.mainline_scopes() == ["atlas/"]
            assert folder.path().parts[-3:] == ("repos", str(one.id), "codebase")
            with repos.use_repository(two):
                assert settings.repository_id == two.id and repos.mainline_scopes() == ["vector/"]
                assert repos.path_scopes() == []  # nothing left over from the other repository
            assert settings.repository_id == one.id


def test_only_tracked_repositories_are_worked_on(db):
    with context.use(_workspace(db)):
        assert repos.work_targets(db) == [None]  # no repository rows: the local checkout, as before
        off = _repo(db, "Off", tracked=False)
        assert repos.work_targets(db) == []      # repositories exist, none tracked: nothing runs
        on = _repo(db, "On")
        assert repos.work_targets(db) == [on] and off not in repos.work_targets(db)


def test_a_new_repository_starts_off_and_needs_a_unique_safe_display_name(db):
    with context.use(_workspace(db)):
        data = {"remote_url": "https://bitbucket.org/acme/svc.git"}
        with pytest.raises(ValueError, match="display name is required"):
            repos.save_repository(db, data)
        with pytest.raises(ValueError, match="cannot contain"):
            repos.save_repository(db, {**data, "name": "Atlas/Voice"})
        row = repos.save_repository(db, {**data, "name": "  Atlas   App "})
        assert row.name == "Atlas App" and row.tracked is False
        with pytest.raises(ValueError, match="already called"):
            repos.save_repository(db, {"remote_url": "https://bitbucket.org/acme/other.git", "name": "atlas app"})
        assert repos.save_repository(db, {"tracked": True}, row).tracked is True


# Daily sync: each repository on its own


def test_daily_sync_reports_each_repository_and_fails_only_with_a_failed_one(db, monkeypatch, tmp_path):
    from app.config import settings
    from app.services import marketing_manager, refresh

    ctx = _workspace(db)
    with context.use(ctx):
        good, bad = _repo(db, "Atlas"), _repo(db, "Vector")
        _repo(db, "Archive", tracked=False)
        seen = []
        monkeypatch.setattr(refresh, "codebase_root", lambda: tmp_path)
        monkeypatch.setattr(refresh, "update_index", lambda *a, **k: seen.append(("index", settings.repository_id)) or {})
        monkeypatch.setattr(refresh, "list_recent_branches", lambda **k: {"branches": [{"name": "main"}]})
        monkeypatch.setattr("app.services.release_worker.detect_and_enqueue",
                            lambda db, **k: seen.append(("release", k["repository"].name)) or [])
        monkeypatch.setattr("app.services.competitive.refresh_all", lambda *a, **k: {"ok": True, "created": 0})

        def marketing(db, set_step=None, *, seed=False):
            if settings.repository_id == bad.id:
                return {"ok": False, "error": "Google Sheet sync failed. Check the Google credentials and the sheet sharing, then retry refresh.", "sheet_push": {"ok": False}}
            return {"ok": False, "error": "Discovery paused at its per-run budget", "failed_windows": 1, "count": 2}
        monkeypatch.setattr(marketing_manager, "refresh_marketing_repository", marketing)

        result = refresh.refresh_platform(db, lambda *a: None)
    assert [item for item in seen if item[0] == "index"] == [("index", good.id), ("index", bad.id)]  # not the untracked one
    assert [item[1] for item in seen if item[0] == "release"] == ["Atlas", "Vector"]
    statuses = {item["repository"]: item["status"] for item in result["repositories"]}
    assert statuses == {"Atlas": "warning", "Vector": "failed"}
    assert result["ok"] is False and "Vector failed (discovery: Google Sheet sync failed" in result["error"]
    step = result["steps"][f"repository:{good.id}"]
    assert step["kind"] == "repository" and set(step["steps"]) == {"codebase", "branches", "releases", "marketing"}


def test_a_warning_alone_completes_with_warnings():
    from app.services.refresh import summarize_steps

    result = summarize_steps({"repository:1": {"kind": "repository", "repository": "Atlas", "status": "warning",
                                               "ok": True, "error": "marketing: Discovery paused"},
                              "competitors": {"ok": True}})
    assert result["ok"] is True and result["error"].startswith("Completed with warnings. Atlas: marketing")


# Releases and discovery history belong to one repository


def test_each_repository_gets_its_own_daily_release(db, monkeypatch):
    from app.services import release_worker

    with context.use(_workspace(db)):
        one, two = _repo(db, "Atlas"), _repo(db, "Vector")
        heads = {one.id: "a" * 40, two.id: "b" * 40}

        def changes(**kwargs):
            from app.config import settings
            sha = heads[settings.repository_id]
            return [{"sha": sha, "subject": "feat", "merged_at": "2026-11-12T08:00:00+05:30", "products": [], "parents": ["0" * 40]}]
        monkeypatch.setattr("app.services.release_detect.mainline_changes", changes)
        monkeypatch.setattr(release_worker, "schedule_worker", lambda *a, **k: None)
        queued = release_worker.detect_and_enqueue(db, triggered_by="refresh")
        assert sorted(job["repository_name"] for job in queued) == ["Atlas", "Vector"]
        assert {job.repository_id: job.sha for job in db.query(ReleaseJob)} == heads
        assert release_worker.detect_and_enqueue(db, triggered_by="refresh") == []  # once a day, per repository


def test_discovery_history_and_feature_names_are_per_repository(db):
    from app.services import marketing_manager

    with context.use(_workspace(db)):
        one, two = _repo(db, "Atlas"), _repo(db, "Vector")
        units = [{"sha": "c" * 40, "branch": "main", "merged_at": "2026-11-12T08:00:00+00:00"}]
        with repos.use_repository(one):
            marketing_manager._unscanned(db, marketing_manager.MAINLINE_SCAN_PREFIX, units)  # first run: baseline
            db.add(MarketingFeature(repository_id=one.id, name="Phone rotation", identity="phone rotation"))
            db.commit()
        with repos.use_repository(two):
            # The other repository has no history yet: it takes its own baseline, not Atlas's.
            assert not marketing_manager._scans(db).first()
            marketing_manager._unscanned(db, marketing_manager.MAINLINE_SCAN_PREFIX, units)
            db.add(MarketingFeature(repository_id=two.id, name="Phone rotation", identity="phone rotation"))
            db.commit()  # the same name in another repository is allowed
        assert {row.repository_id for row in db.query(MarketingScan)} == {one.id, two.id}
        assert db.query(MarketingFeature).filter_by(identity="phone rotation").count() == 2


# Google Sheet: one tab per repository


class Spreadsheets:
    def __init__(self, tabs):
        self.tabs, self.added = tabs, []

    def get(self, **kwargs):
        return SimpleNamespace(execute=lambda: {"sheets": [{"properties": tab} for tab in self.tabs]})

    def batchUpdate(self, spreadsheetId, body):
        title = body["requests"][0]["addSheet"]["properties"]["title"]
        tab = {"title": title, "sheetId": 900 + len(self.added)}
        self.added.append(tab)
        self.tabs.append(tab)
        return SimpleNamespace(execute=lambda: {"replies": [{"addSheet": {"properties": tab}}]})


def test_each_repository_takes_its_own_tab(db, monkeypatch):
    from app.services import gsheets

    monkeypatch.setattr(gsheets.settings, "marketing_sheet_tab", "")
    sheets = Spreadsheets([{"title": "Sheet1", "sheetId": 0}, {"title": "Notes", "sheetId": 5}])
    service = SimpleNamespace(spreadsheets=lambda: sheets)
    with context.use(_workspace(db)):
        former = _repo(db, "Atlas", sheet_tab_id=-1)  # used the single list before: takes that tab
        newer = _repo(db, "Vector")
        with repos.use_repository(former):
            assert gsheets._tab(service, "sheet", db)["sheetId"] == 0
        with repos.use_repository(newer):
            assert gsheets._tab(service, "sheet", db) == {"title": "Vector", "sheetId": 900}
        db.refresh(former), db.refresh(newer)
        assert (former.sheet_tab_id, newer.sheet_tab_id) == (0, 900)
        sheets.tabs[0]["title"] = "Renamed by hand"  # found by its id, not its name
        with repos.use_repository(former):
            assert gsheets._tab(service, "sheet", db)["sheetId"] == 0
        assert len(sheets.added) == 1


def test_a_tab_syncs_only_its_repository_and_refuses_rows_from_another_tab(db, monkeypatch):
    from app.services import gsheets

    with context.use(_workspace(db)):
        one, two = _repo(db, "Atlas"), _repo(db, "Vector")
        mine = MarketingFeature(repository_id=one.id, name="Agent Testing", identity="agent testing", module="AI",
                                summary="Two lines.", description="Run a live test call.", status="draft")
        theirs = MarketingFeature(repository_id=two.id, name="Voice Bot", identity="voice bot", module="Voice",
                                  summary="Two lines.", description="Answer calls.", status="draft")
        db.add_all([mine, theirs])
        db.commit()
        written = []
        monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
        monkeypatch.setattr(gsheets, "sheet_id", lambda: "sheet-1")
        monkeypatch.setattr(gsheets, "write_rows", lambda rows, tab, ids, *, title="": written.append((rows, title)) or title)
        monkeypatch.setattr(gsheets, "read_rows", lambda db=None: [])
        with repos.use_repository(one):
            assert gsheets.push_from(db)["ok"]
        assert [row_id for row_id, _ in written[0][0]] == [mine.id] and written[0][1] == "Atlas"
        # Someone moved Vector's row into Atlas's tab: nothing is written there.
        moved = {"row_id": theirs.id, "name": "Voice Bot", "sheet_row": 3, "module": "", "summary": "", "description": "",
                 "audience": "", "sheet_status": "", "script": "", "video": ""}
        monkeypatch.setattr(gsheets, "read_rows", lambda db=None: [moved])
        with repos.use_repository(one):
            result = gsheets.push_from(db)
        assert result["ok"] is False and "belongs to another repository's tab" in result["error"] and len(written) == 1


# Drive: a subfolder per repository


def test_the_repository_folder_is_found_by_id_and_follows_a_rename():
    from app.services import gdrive

    calls = []

    class Files:
        def list(self, **kwargs):
            calls.append(("list", kwargs["q"]))
            return SimpleNamespace(execute=lambda num_retries=0: {"files": [{"id": "f1", "name": "Old name"}]})

        def update(self, **kwargs):
            calls.append(("rename", kwargs["body"]["name"]))
            return SimpleNamespace(execute=lambda num_retries=0: {})

    service = SimpleNamespace(files=lambda: Files())
    assert gdrive.ensure_repository_folder(service, "parent", 7, "Atlas") == "f1"
    assert "value='7'" in calls[0][1] and calls[1] == ("rename", "Atlas")


# Adding a feature: a tracked repository is required


def test_adding_a_feature_needs_a_tracked_repository(db):
    from app.api.routers.marketing import router

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    off = _repo(db, f"Off {uuid.uuid4().hex[:4]}", tracked=False)
    on = _repo(db, f"On {uuid.uuid4().hex[:4]}")
    body = {"name": f"Feature {uuid.uuid4().hex[:6]}", "description": "A concrete buyer use case for the test."}
    try:
        assert client.post("/marketing/features", json=body).status_code == 422
        assert client.post("/marketing/features", json={**body, "repository_id": off.id}).status_code == 422
        assert client.post("/marketing/features", json={**body, "repository_id": on.id}).status_code == 201
        listed = client.get(f"/marketing/features?repository={on.id}&filter=all").json()["features"]
        assert [row["repository"] for row in listed if row["name"] == body["name"]] == [on.name]
    finally:  # the shared test workspace: leave no repositories behind for other tests
        db.query(MarketingFeature).filter(MarketingFeature.repository_id.in_([off.id, on.id])).delete()
        db.query(Repository).filter(Repository.id.in_([off.id, on.id])).delete()
        db.commit()


# Migration


def _insert(c, table, **values):
    c.execute(text(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})"), values)


def test_the_migration_tracks_the_former_primary_and_fills_repository_ids(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrate.sqlite3'}"
    cfg, engine = alembic_config(url), create_engine(url)
    command.upgrade(cfg, "0019")
    now = "2026-11-01 00:00:00"
    repo = dict(provider="bitbucket", remote_url="", mode="managed", local_path="", default_branch="main", product_branch="main",
                release_pattern="release/YYYY-MM-DD", merge_format="any", path_scopes="[]", ui_path="", last_fetch_status="never",
                last_fetch_error="", branches_cache="[]", indexed_branches="[]", created_at=now, updated_at=now, workspace_id=1)
    with engine.begin() as c:
        c.execute(text("INSERT INTO workspaces (id, slug, name, kind, timezone, profile, data_key, config_version, created_at, updated_at) "
                       "VALUES (1, 'w', 'w', 'organization', 'Asia/Kolkata', '{}', '', 1, '2026-10-01', '2026-10-01')"))
        _insert(c, "repositories", id=1, name="Old", is_primary=False, **repo)
        _insert(c, "repositories", id=2, name="web-app", is_primary=True, **repo)
        feature = dict(description="", summary="", audience="", benefit="", notes="", status="draft", source="manual", evidence="[]",
                       decision="{}", revision=1, module="", priority="", hook="", start_date="", end_date="", sheet_status="",
                       script="", video="", tag="New", created_at=now, updated_at=now, workspace_id=1)
        _insert(c, "marketing_features", name="Phone rotation", identity="phone rotation", **feature)
        _insert(c, "marketing_scans", fingerprint="f" * 64, branch="pmm-mainline-v1:baseline", source_sha="", created_at=now, workspace_id=1)
        _insert(c, "release_jobs", branch="release/2026-11-01", sha="a" * 40, base_sha="", merged_at="", snapshot_id=0, pack_id=0,
                pdf_path="", drive_file_id="", drive_link="", extraction="{}", status="uploaded", error_detail="", triggered_by="",
                created_at=now, updated_at=now, workspace_id=1)
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("SELECT id, tracked, sheet_tab_id FROM repositories ORDER BY id")).fetchall() == [(1, 0, None), (2, 1, -1)]
        assert c.execute(text("SELECT repository_id FROM marketing_features")).scalar() == 2
        assert c.execute(text("SELECT repository_id FROM marketing_scans")).scalar() == 2  # history kept, not read again
        assert c.execute(text("SELECT repository_id FROM release_jobs")).scalar() == 2
        assert "is_primary" not in [r[1] for r in c.execute(text("PRAGMA table_info(repositories)"))]
        _insert(c, "marketing_features", name="Phone rotation", identity="phone rotation", repository_id=1, **feature)  # allowed now
        c.execute(text("DELETE FROM marketing_features WHERE repository_id = 1"))  # a downgrade needs names unique again
    command.downgrade(cfg, "0019")
    with engine.begin() as c:
        assert c.execute(text("SELECT id FROM repositories WHERE is_primary")).scalar() == 2
