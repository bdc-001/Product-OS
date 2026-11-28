from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import MarketingFeature
from app.services import gsheets, marketing


@pytest.fixture
def db():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def test_header_aliases_map_shared_columns():
    mapped = gsheets._header_map(["Module", "Feature", "Description", "Use Case", "Industry"])
    assert mapped == {"module": 0, "name": 1, "summary": 2, "description": 3, "audience": 4}


def test_header_aliases_map_video_columns():
    mapped = gsheets._header_map(["Module", "Feature", "Description", "Use Case", "Industry", "Status", "Script", "Video"])
    assert mapped["sheet_status"] == 5 and mapped["script"] == 6 and mapped["video"] == 7


@pytest.mark.usefixtures("acme_workspace")
def test_two_liner_keeps_two_sentences():
    assert marketing.two_liner("First sentence. Second sentence. Third.") == "First sentence. Second sentence."
    assert marketing.product_module("Released") == "Voice"
    assert marketing.product_module("AI Agents") == "AI Agents"


def test_unconfigured_sheet_is_skipped(db, monkeypatch):
    monkeypatch.setattr(gsheets, "sheets_configured", lambda: False)
    assert gsheets.pull_into(db)["skipped"]
    assert gsheets.push_from(db)["skipped"]


def test_pull_adds_new_rows_and_updates_nonempty_cells(db, monkeypatch):
    existing = MarketingFeature(
        name="Agent Testing", identity="agent testing", module="Old", summary="Old line",
        description="Old use case", audience="All", status="draft", source="manual",
    )
    db.add(existing)
    db.commit()
    monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
    monkeypatch.setattr(gsheets, "read_rows", lambda db=None: [
        {"module": "AI Agents", "name": "Agent Testing", "summary": "Try the agent before customers hear it.",
         "description": "Run a live test call.", "audience": "BFSI"},
        {"module": "Privacy", "name": "PII Masking", "summary": "Hide sensitive values in the UI.",
         "description": "", "audience": "Compliance teams"},
        {"module": "", "name": "Agent Testing", "summary": "", "description": "", "audience": ""},
    ])
    result = gsheets.pull_into(db)
    assert result["ok"] and result["added"] == 1 and result["updated"] == 1
    testing = db.query(MarketingFeature).filter_by(identity="agent testing").one()
    assert testing.module == "AI Agents" and "live test" in testing.description
    masking = db.query(MarketingFeature).filter_by(identity="pii masking").one()
    assert masking.source == "sheet" and masking.module == "Privacy"


def test_pull_updates_video_and_script_when_present(db, monkeypatch):
    db.add(MarketingFeature(
        name="Agent Testing", identity="agent testing", module="AI Agents",
        summary="Try it.", description="Use it.", audience="All", video="old.mp4",
    ))
    db.commit()
    monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
    monkeypatch.setattr(gsheets, "read_rows", lambda db=None: [{
        "module": "AI Agents", "name": "Agent Testing", "summary": "Try it.",
        "description": "Use it.", "audience": "All", "sheet_status": "In Progress",
        "script": "Open the test call.", "video": "reel.mp4",
    }])
    result = gsheets.pull_into(db)
    row = db.query(MarketingFeature).filter_by(identity="agent testing").one()
    assert result["ok"] and result["updated"] == 1
    assert row.video == "reel.mp4" and row.script.startswith("Open") and row.sheet_status == "In Progress"


def test_push_writes_shared_columns_and_skips_dismissed(db, monkeypatch):
    db.add(MarketingFeature(name="Keep", identity="keep", module="AI Agents", summary="Two lines of copy.",
                            description="A concrete use case.", audience="BFSI", status="draft"))
    db.add(MarketingFeature(name="Gone", identity="gone", module="AI Agents", summary="Hidden",
                            description="Dismissed", audience="None", status="dismissed"))
    db.commit()
    written = []
    monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
    monkeypatch.setattr(gsheets, "read_rows", lambda db=None: [])  # push reads the sheet before writing it
    monkeypatch.setattr(gsheets, "write_rows", lambda rows, *_, **__: written.append(rows) or "Sheet1")
    result = gsheets.push_from(db)
    assert result["ok"] and result["count"] == 1
    keep = db.query(MarketingFeature).filter_by(identity="keep").one()
    assert written[0] == [(keep.id, ["AI Agents", "Keep", "Two lines of copy.", "A concrete use case.", "BFSI", "Not started", "", ""])]


def test_a_tab_without_the_feature_header_stops_the_sync():
    with pytest.raises(gsheets.SheetFormatError, match="no feature column"):
        gsheets.parse_grid("Sheet1", [["Notes", "Scratch"], ["a", "b"]], [])
    assert gsheets.parse_grid("Sheet1", [], []) == []                  # a new, empty tab is fine
    assert gsheets.parse_grid("Sheet1", [["", ""], []], []) == []


def test_read_rows_returns_cells_and_hidden_row_ids_from_one_request(monkeypatch):
    calls = []
    tag = lambda fid: {"developerMetadata": [{"metadataKey": gsheets.ROW_ID_KEY, "metadataValue": str(fid)}]}
    grid = {"sheets": [{"data": [{
        "rowData": [{"values": [{"formattedValue": "Feature"}, {"formattedValue": "Module"}]},
                    {"values": [{"formattedValue": "Renamed in sheet"}, {"formattedValue": "AI"}]},
                    {"values": [{"formattedValue": "Typed by a person"}]}],
        "rowMetadata": [{}, tag(42), {}],
    }]}]}

    class Spreadsheets:
        def get(self, **kwargs):
            calls.append(kwargs)
            if kwargs.get("includeGridData"):
                return SimpleNamespace(execute=lambda: grid)
            return SimpleNamespace(execute=lambda: {"sheets": [{"properties": {"title": "Sheet1", "sheetId": 0}}]})

    monkeypatch.setattr(gsheets, "_service", lambda: SimpleNamespace(spreadsheets=lambda: Spreadsheets()))
    monkeypatch.setattr(gsheets, "sheet_id", lambda: "sheet")
    rows = gsheets.read_rows()
    assert [(r["row_id"], r["name"], r["module"]) for r in rows] == [(42, "Renamed in sheet", "AI"), (None, "Typed by a person", "")]
    assert sum(1 for c in calls if c.get("includeGridData")) == 1


def test_write_rows_sends_cells_and_row_ids_in_one_batch_update(monkeypatch):
    sent = []

    class Spreadsheets:
        def get(self, **kwargs):
            return SimpleNamespace(execute=lambda: {"sheets": [{"properties": {
                "title": "Sheet1", "sheetId": 7, "gridProperties": {"rowCount": 2, "columnCount": 26}}}]})

        def batchUpdate(self, spreadsheetId, body):
            sent.append(body["requests"])
            return SimpleNamespace(execute=lambda: {})

    monkeypatch.setattr(gsheets, "_service", lambda: SimpleNamespace(spreadsheets=lambda: Spreadsheets()))
    monkeypatch.setattr(gsheets, "sheet_id", lambda: "sheet")
    tab = {"title": "Sheet1", "sheetId": 7, "gridProperties": {"rowCount": 2, "columnCount": 26}}
    gsheets.write_rows([(11, ["AI", "One"]), (12, ["AI", "Two"])], tab, [501, 502], title="Outreach")
    assert len(sent) == 1                                              # atomic: all or nothing
    kinds = [next(iter(r)) for r in sent[0]]
    assert kinds[0] == "appendDimension" and "deleteDeveloperMetadata" in kinds and "updateCells" in kinds
    tags = [r["createDeveloperMetadata"]["developerMetadata"] for r in sent[0] if "createDeveloperMetadata" in r]
    assert [(t["metadataValue"], t["location"]["dimensionRange"]["startIndex"]) for t in tags] == [("11", 1), ("12", 2)]
    # Every created id covers exactly one row, and the delete never uses a multi-row range: Google rejects a
    # dimensionRange lookup that is not a single row or column (HTTP 400), which failed the whole write.
    assert all(t["location"]["dimensionRange"]["endIndex"] - t["location"]["dimensionRange"]["startIndex"] == 1 for t in tags)
    # Only this tab's old row ids are deleted (by their metadata ids): other repositories' tabs keep theirs.
    lookups = [r["deleteDeveloperMetadata"]["dataFilter"]["developerMetadataLookup"] for r in sent[0] if "deleteDeveloperMetadata" in r]
    assert lookups == [{"metadataId": 501}, {"metadataId": 502}]
    rename = next(r for r in sent[0] if "updateSheetProperties" in r)["updateSheetProperties"]
    assert rename == {"properties": {"sheetId": 7, "title": "Outreach"}, "fields": "title"}


def test_permission_error_tells_operator_to_share(monkeypatch):
    monkeypatch.setattr(gsheets, "_service_email", lambda: "bot@example.iam.gserviceaccount.com")
    message = gsheets._explain(RuntimeError("403 PERMISSION_DENIED"))
    assert "bot@example.iam.gserviceaccount.com" in message
    assert "Editor" in message


class FakeSheet:
    """A Google Sheet stand-in: read_rows returns what was last written (with hidden row ids), plus manual edits."""

    def __init__(self):
        self.rows = []      # list of dicts, like read_rows()
        self.writes = 0

    def read(self, db=None):
        return [dict(row) for row in self.rows]

    def write(self, rows, tab=None, metadata_ids=(), *, title=""):
        self.writes += 1
        self.rows = [{"row_id": feature_id, **dict(zip(gsheets.SHEET_FIELDS, values))} for feature_id, values in rows]
        return "Sheet1"

    def edit(self, feature, /, **cells):
        row = next(r for r in self.rows if r["name"] == feature)
        row.update(cells)


@pytest.fixture
def sheet(monkeypatch):
    fake = FakeSheet()
    monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
    monkeypatch.setattr(gsheets, "sheet_id", lambda: "sheet-1")
    monkeypatch.setattr(gsheets, "read_rows", fake.read)
    monkeypatch.setattr(gsheets, "write_rows", fake.write)
    return fake


def _feature(db, name="Agent Testing", **fields):
    values = {"module": "AI Agents", "summary": "Two lines of copy.", "description": "Run a live test call.",
              "audience": "BFSI", "status": "draft", "source": "manual", **fields}
    row = MarketingFeature(name=name, identity=name.lower(), **values)
    db.add(row); db.commit()
    return row


def test_app_save_keeps_edits_made_in_the_sheet(db, sheet):
    row = _feature(db)
    assert gsheets.push_from(db)["ok"]                        # first write records the baseline
    sheet.edit("Agent Testing", description="Run a live test call before go-live.")
    revision = row.revision
    assert gsheets.push_from(db)["ok"]                        # e.g. someone clicks Start in the app
    db.refresh(row)
    assert row.description == "Run a live test call before go-live."          # taken into the app
    assert sheet.rows[0]["description"] == "Run a live test call before go-live."  # and not overwritten
    assert row.revision == revision + 1                       # the brief changed, so the PMM re-assesses


def test_app_edit_is_written_when_only_the_app_changed(db, sheet):
    row = _feature(db)
    gsheets.push_from(db)
    row.audience = "Collections teams"; db.commit()
    assert gsheets.push_from(db)["ok"]
    db.refresh(row)
    assert row.audience == "Collections teams" and sheet.rows[0]["audience"] == "Collections teams"


def test_when_both_changed_the_same_cell_the_app_wins(db, sheet):
    row = _feature(db)
    gsheets.push_from(db)
    sheet.edit("Agent Testing", audience="Edited in sheet")
    row.audience = "Edited in app"; db.commit()
    gsheets.push_from(db)
    db.refresh(row)
    assert row.audience == "Edited in app" and sheet.rows[0]["audience"] == "Edited in app"


def test_rows_added_in_the_sheet_are_imported_not_wiped(db, sheet):
    _feature(db)
    gsheets.push_from(db)
    sheet.rows.append({"module": "Privacy", "name": "PII Masking", "summary": "Hide sensitive values.",
                       "description": "Mask card numbers in transcripts.", "audience": "Compliance",
                       "sheet_status": "", "script": "", "video": ""})
    assert gsheets.push_from(db)["ok"]
    assert db.query(MarketingFeature).filter_by(identity="pii masking").one().source == "sheet"
    assert [r["name"] for r in sheet.rows] == ["Agent Testing", "PII Masking"]


def test_whitespace_round_trip_is_not_an_edit(db, sheet):
    row = _feature(db, description="Run  a live test call.\n")   # double space, trailing newline
    gsheets.push_from(db)
    sheet.edit("Agent Testing", description="Run a live test call.")  # how the sheet hands it back
    revision = row.revision
    assert gsheets.pull_into(db)["ok"] and gsheets.push_from(db)["ok"]
    db.refresh(row)
    assert row.revision == revision and row.description == "Run  a live test call.\n"


def test_a_failed_read_never_writes_the_sheet(db, sheet, monkeypatch):
    _feature(db)
    def broken(*_):
        raise RuntimeError("403 The caller does not have permission")
    monkeypatch.setattr(gsheets, "read_rows", broken)
    result = gsheets.push_from(db)
    assert result["ok"] is False and sheet.writes == 0


def test_a_new_sheet_starts_without_shared_history(db, sheet, monkeypatch):
    row = _feature(db)
    gsheets.push_from(db)
    monkeypatch.setattr(gsheets, "sheet_id", lambda: "sheet-2")   # pointed at another sheet
    sheet.edit("Agent Testing", audience="From the other sheet")
    gsheets.push_from(db)                                          # no baseline: the app's values stay
    db.refresh(row)
    assert row.audience == "BFSI"


def test_the_sync_snapshot_is_kept_in_the_database(db, sheet):
    row = _feature(db)
    gsheets.push_from(db)
    db.refresh(row)
    assert row.sheet_baseline["sheet_id"] == "sheet-1"
    assert row.sheet_baseline["values"]["audience"] == "BFSI"


def test_a_rename_in_the_sheet_keeps_the_feature_and_its_decision(db, sheet):
    row = _feature(db, decision={"verdict": "go"})
    gsheets.push_from(db)
    revision = row.revision
    sheet.edit("Agent Testing", name="Agent Test Calls")
    assert gsheets.push_from(db)["ok"]
    db.refresh(row)
    assert row.name == "Agent Test Calls" and row.identity == "agent test calls"
    assert row.revision == revision and row.decision == {"verdict": "go"}      # a label change only
    assert db.query(MarketingFeature).count() == 1                             # no duplicate
    assert [r["name"] for r in sheet.rows] == ["Agent Test Calls"]


def test_a_rename_onto_another_feature_name_is_refused(db, sheet):
    first = _feature(db, name="Agent Testing")
    _feature(db, name="PII Masking")
    gsheets.push_from(db)
    sheet.edit("Agent Testing", name="PII Masking")
    assert gsheets.push_from(db)["ok"]
    db.refresh(first)
    assert first.name == "Agent Testing"


def test_a_missing_header_stops_the_push_and_writes_nothing(db, sheet, monkeypatch):
    _feature(db)
    def renamed_header(*_):
        return gsheets.parse_grid("Sheet1", [["Feature title", "Module"], ["Agent Testing", "AI"]], [])
    monkeypatch.setattr(gsheets, "read_rows", renamed_header)
    result = gsheets.push_from(db)
    assert result["ok"] is False and "no feature column" in result["error"] and sheet.writes == 0


def test_reset_with_the_sheet_winning_takes_every_differing_cell(db, sheet):
    row = _feature(db)
    gsheets.push_from(db)
    sheet.edit("Agent Testing", audience="Edited in sheet")
    row.audience = "Edited in app"; db.commit()               # both changed: a normal sync keeps the app
    assert gsheets.reset_sync(db, "sheet")["ok"]
    db.refresh(row)
    assert row.audience == "Edited in sheet" and sheet.rows[0]["audience"] == "Edited in sheet"


def test_reset_with_the_app_winning_keeps_app_values_and_app_only_features(db, sheet):
    row = _feature(db)
    gsheets.push_from(db)
    _feature(db, name="Only In App")
    sheet.edit("Agent Testing", audience="Old copy pasted into the sheet")
    assert gsheets.reset_sync(db, "app")["ok"]
    db.refresh(row)
    assert row.audience == "BFSI"
    assert [r["name"] for r in sheet.rows] == ["Agent Testing", "Only In App"]


def test_a_failed_reset_keeps_the_snapshots(db, sheet, monkeypatch):
    row = _feature(db)
    gsheets.push_from(db)
    def broken(*_):
        raise RuntimeError("503 backendError")
    monkeypatch.setattr(gsheets, "read_rows", broken)
    monkeypatch.setattr(gsheets.time, "sleep", lambda s: None)
    assert gsheets.reset_sync(db, "sheet")["ok"] is False
    db.refresh(row)
    assert row.sheet_baseline["sheet_id"] == "sheet-1"


def test_reset_route_audits_and_reports_a_failure(db, monkeypatch):
    from fastapi import HTTPException

    from app.api.routers import marketing as route
    from app.models import AuditEvent

    monkeypatch.setattr(gsheets, "sheets_configured", lambda: True)
    monkeypatch.setattr(gsheets, "reset_sync", lambda db, winner: {"ok": False, "error": "Share the sheet."})
    with pytest.raises(HTTPException) as failed:
        route.reset_sheet_sync(route.SheetResetBody(winner="sheet"), db=db)
    assert failed.value.status_code == 502 and failed.value.detail == "Share the sheet."
    monkeypatch.setattr(gsheets, "reset_sync", lambda db, winner: {"ok": True, "count": 3})
    assert route.reset_sheet_sync(route.SheetResetBody(winner="app"), db=db)["count"] == 3
    assert [e.target for e in db.query(AuditEvent).filter_by(action="marketing.sheet_reset")] == ["sheet", "app"]


def test_a_failed_sheet_write_rolls_back_the_merge_and_the_snapshots(db, sheet, monkeypatch):
    row = _feature(db)
    gsheets.push_from(db)
    snapshot = dict(row.sheet_baseline)
    sheet.edit("Agent Testing", audience="Edited in sheet")
    def broken(*_, **__):
        raise RuntimeError("403 The caller does not have permission")
    monkeypatch.setattr(gsheets, "write_rows", broken)
    assert gsheets.reset_sync(db, "sheet")["ok"] is False
    db.refresh(row)
    assert row.audience == "BFSI" and row.sheet_baseline == snapshot


def test_an_unknown_sheet_error_shows_its_redacted_cause():
    message = gsheets._explain(RuntimeError("invalid_grant: account not found for https://user:s3cret@oauth2.googleapis.com/token"))
    assert message.startswith("Google rejected the service account") and "Settings → Connections → Google" in message
    assert "s3cret" not in message and "invalid_grant" not in message
    unknown = gsheets._explain(KeyError("values"))
    assert unknown.startswith("Google Sheet sync failed. Check the Google credentials") and "KeyError" not in unknown


def test_a_missing_tab_names_the_setting_to_fix(monkeypatch):
    class Spreadsheets:
        def get(self, **kwargs):
            return SimpleNamespace(execute=lambda: {"sheets": [{"properties": {"title": "Sheet1", "sheetId": 0}}]})
    monkeypatch.setattr(gsheets.settings, "marketing_sheet_tab", "Features")
    with pytest.raises(gsheets.SheetSetupError) as missing:
        gsheets._tab(SimpleNamespace(spreadsheets=lambda: Spreadsheets()), "sheet")
    message = gsheets._explain(missing.value)
    assert "no tab named 'Features'" in message and "Marketing sheet tab" in message
    assert "MARKETING_SHEET_ID" not in message


def test_only_googles_404_means_a_wrong_sheet_id():
    class HttpError(Exception):
        resp = SimpleNamespace(status=404)
    assert "MARKETING_SHEET_ID" in gsheets._explain(HttpError("<HttpError 404 ...>"))
    assert "MARKETING_SHEET_ID" in gsheets._explain(RuntimeError("Requested entity was not found."))
    assert "MARKETING_SHEET_ID" not in gsheets._explain(RuntimeError("service account key file not found"))


# AC-4481: a fresh workspace (empty app) must never wipe or shrink the Product Marketing Sheet.

def _sheet_row(name, **cells):
    return {"module": "AI Agents", "name": name, "summary": f"{name} in two lines.", "description": f"What {name} does.",
            "audience": "BFSI", "sheet_status": "Not started", "script": "", "video": "", **cells}


def test_an_edit_on_a_fresh_workspace_keeps_every_sheet_row(db, sheet):
    # The first action in a new workspace is an app edit (push) before any refresh read the sheet.
    sheet.rows = [_sheet_row("Agent Testing"), _sheet_row("PII Masking"), _sheet_row("Call Summary")]
    assert db.query(MarketingFeature).count() == 0
    result = gsheets.push_from(db)
    assert result["ok"] and result["added"] == 3
    assert sorted(r["name"] for r in sheet.rows) == ["Agent Testing", "Call Summary", "PII Masking"]
    assert db.query(MarketingFeature).count() == 3


def test_an_empty_app_never_writes_over_a_sheet_with_rows(db, sheet):
    gone = _feature(db, name="Old Feature", status="dismissed")
    sheet.rows = [{**_sheet_row("Old Feature"), "row_id": gone.id}]  # the only row belongs to a dismissed feature
    result = gsheets.push_from(db)
    assert result["ok"] is False and "Nothing was written" in result["error"]
    assert sheet.writes == 0 and [r["name"] for r in sheet.rows] == ["Old Feature"]


def test_rows_without_a_name_or_with_a_duplicate_name_stop_the_push(db, sheet):
    sheet.rows = [
        {**_sheet_row("Agent Testing"), "sheet_row": 2},
        {**_sheet_row("Agent Testing", summary="A second copy."), "sheet_row": 3},  # duplicate of a new row
        {**_sheet_row("", summary="Half-typed idea"), "sheet_row": 4},              # content but no name
    ]
    result = gsheets.push_from(db)
    assert result["ok"] is False and sheet.writes == 0
    assert "row 3 (duplicate of 'Agent Testing')" in result["error"] and "row 4 (no feature name)" in result["error"]
    assert db.query(MarketingFeature).count() == 0  # the merge was rolled back too
    pulled = gsheets.pull_into(db)  # a refresh only reads: it still takes in the rows it can
    assert pulled["ok"] and pulled["added"] == 1 and pulled["count"] == 2


def test_parse_grid_keeps_rows_that_have_content_but_no_name():
    rows = gsheets.parse_grid("Sheet1", [["Feature", "Summary"], ["Agent Testing", "x"], ["", "orphan"], ["", ""]], [])
    assert [(r["sheet_row"], r["name"], r["summary"]) for r in rows] == [(2, "Agent Testing", "x"), (3, "", "orphan")]
