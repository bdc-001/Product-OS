"""Google Sheets sync for the Product Marketing feature list."""
from __future__ import annotations

import fcntl
import logging
import re
import time
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import settings
from app.models import MarketingFeature
from app.storage import workspace_path

log = logging.getLogger(__name__)

SHEET_URL = "https://docs.google.com/spreadsheets/d/{id}/edit"
HEADERS = ("Module", "Feature", "Description", "Use Case", "Industry", "Status", "Script", "Video")
SCOPES = (
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
)
_ALIASES = {
    "module": {"module", "product area"},
    "name": {"feature", "name", "feature name"},
    "summary": {"description", "2 liner", "2-liner", "two liner", "two-line description", "summary"},
    "description": {"use case", "usecase", "supported use case"},
    "audience": {"industry", "relevant industry", "who to market to", "audience"},
    "sheet_status": {"status", "sheet status", "progress"},
    "script": {"script"},
    "video": {"video", "video references", "video files"},
}


def sheet_id() -> str:
    return (settings.marketing_sheet_id or "").strip()


def sheet_url() -> str:
    return SHEET_URL.format(id=sheet_id()) if sheet_id() else ""


def sheets_configured() -> bool:
    from app.services.google_auth import google_configured

    return bool(sheet_id() and google_configured())


def sheet_status() -> dict:
    return {"configured": sheets_configured(), "url": sheet_url()}


def _retry(fn):
    last = None
    for delay in (0, 1.5, 3.0):
        if delay:
            time.sleep(delay)
        try:
            return fn()
        except Exception as exc:
            last = exc
            text = str(exc)
            transient = any(token in text for token in ("429", "500", "502", "503", "504", "backendError", "rateLimitExceeded", "timed out"))
            if not transient:
                raise
            log.warning("Google Sheets request failed; retrying if attempts remain")
    raise last


def _creds():
    from app.services.google_auth import credentials

    return credentials(SCOPES)


def _service():
    from googleapiclient.discovery import build

    return build("sheets", "v4", credentials=_creds(), cache_discovery=False)


def _service_email() -> str:
    try:
        return _creds().service_account_email
    except Exception:
        return "the Drive service account"


MAX_ROWS = 2000
MAX_COLUMNS = 26
# Hidden row id: developer metadata on each written row holds the feature id. Users cannot see it, and
# it moves with the row when the sheet is sorted, so a row renamed in the sheet still finds its feature.
ROW_ID_KEY = "productos.feature_id"


class SheetFormatError(RuntimeError):
    """The tab has content but not the layout the sync needs; nothing is written."""


class SheetSetupError(RuntimeError):
    """The Sheet settings point at something that does not exist (tab name); the message says what to fix."""


def _repository(db: Session):
    """The repository whose tab this sync works on (`repos.use_repository`); None without repositories."""
    from app.models import Repository

    rid = int(settings.repository_id or 0)
    return db.get(Repository, rid) if rid else None


def _tabs(service, spreadsheet: str) -> list[dict]:
    meta = _retry(lambda: service.spreadsheets().get(spreadsheetId=spreadsheet, fields="sheets.properties").execute())
    return [sheet["properties"] for sheet in meta.get("sheets") or [] if sheet.get("properties", {}).get("title")]


def _configured_tab(tabs: list[dict]) -> dict:
    """The tab the single-list sync used: 'Marketing sheet tab' in Settings, else the first tab."""
    wanted = (settings.marketing_sheet_tab or "").strip()
    if wanted:
        for tab in tabs:
            if tab["title"] == wanted:
                return tab
        raise SheetSetupError(f"The Google Sheet has no tab named {wanted!r}. Fix 'Marketing sheet tab' in "
                              "Settings → Connections → Google, or leave it empty to use the first tab.")
    if not tabs:
        raise SheetSetupError("The Google Sheet has no tabs. Add a tab, then sync again.")
    return tabs[0]


def _tab(service, spreadsheet: str, db: Session | None = None) -> dict:
    """The properties (title, sheetId, gridProperties) of the current repository's tab.

    Each repository has its own tab, found by its id (`repositories.sheet_tab_id`), so a tab renamed by hand
    still syncs; the app renames it after the repository when it writes. A repository without a tab takes an
    unclaimed tab already named after it, else a new tab is added. The repository that used the single list
    before (-1) takes that tab. Without repositories, the configured tab (or the first tab) is used."""
    tabs = _tabs(service, spreadsheet)
    repo = _repository(db) if db is not None else None
    if repo is None:
        return _configured_tab(tabs)
    by_id = {int(tab.get("sheetId", 0)): tab for tab in tabs}
    if repo.sheet_tab_id is not None and repo.sheet_tab_id >= 0 and repo.sheet_tab_id in by_id:
        return by_id[repo.sheet_tab_id]
    from app.models import Repository

    claimed = {int(tab_id) for (tab_id,) in db.query(Repository.sheet_tab_id)
               .filter(Repository.id != repo.id, Repository.sheet_tab_id.isnot(None), Repository.sheet_tab_id >= 0)}
    if repo.sheet_tab_id == -1:
        tab = _configured_tab(tabs)
    else:
        named = [tab for tab in tabs if tab["title"].casefold() == repo.name.casefold() and int(tab.get("sheetId", 0)) not in claimed]
        tab = named[0] if named else None
    if tab is None or int(tab.get("sheetId", 0)) in claimed:
        if any(t["title"].casefold() == repo.name.casefold() for t in tabs):
            raise SheetSetupError(f"The Google Sheet already has a tab named {repo.name!r} that belongs to another "
                                  "repository. Rename that tab or the repository, then sync again.")
        reply = _retry(lambda: service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet, body={"requests": [
            {"addSheet": {"properties": {"title": repo.name}}}]}).execute())
        tab = reply["replies"][0]["addSheet"]["properties"]
    repo.sheet_tab_id = int(tab.get("sheetId", 0))
    db.commit()
    return tab


def _quoted(title: str) -> str:
    return "'" + title.replace("'", "''") + "'"


def _header_map(row: list) -> dict[str, int]:
    found = {}
    for index, cell in enumerate(row):
        key = re.sub(r"\s+", " ", str(cell or "")).strip().casefold()
        for field, aliases in _ALIASES.items():
            if key in aliases and field not in found:
                found[field] = index
    return found


def _cell(row: list, index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return re.sub(r"[ \t]+", " ", str(row[index] or "").replace("\r\n", "\n").replace("\r", "\n")).strip()


def _row_id(row_metadata: dict) -> int | None:
    for meta in (row_metadata or {}).get("developerMetadata") or []:
        if meta.get("metadataKey") == ROW_ID_KEY and str(meta.get("metadataValue") or "").isdigit():
            return int(meta["metadataValue"])
    return None


def _row_metadata_ids(row_metadata: dict) -> list[int]:
    return [int(meta["metadataId"]) for meta in (row_metadata or {}).get("developerMetadata") or []
            if meta.get("metadataKey") == ROW_ID_KEY and meta.get("metadataId") is not None]


def parse_grid(title: str, values: list[list], row_ids: list[int | None]) -> list[dict]:
    """Sheet rows as dicts (`row_id` = the hidden feature id, or None). A fully empty tab is []."""
    if not any(str(cell or "").strip() for row in values for cell in row):
        return []
    headers = _header_map(values[0]) if values else {}
    if "name" not in headers:
        # A renamed header, a title row above it, or another tab: reading "no rows" here would let the
        # next push overwrite every row. Stop instead, and say how to fix it.
        raise SheetFormatError(
            f"Row 1 of the Google Sheet tab {title!r} has no feature column (Feature, Name or Feature name). "
            "Nothing was written. Restore that header, or empty the tab, then sync again.")
    rows = []
    for index, raw in enumerate(values[1:], start=1):
        name = _cell(raw, headers.get("name"))
        if not name and not any(str(cell or "").strip() for cell in raw):
            continue  # a blank row
        # A row with content but no feature name is kept (name ""): no feature takes it, so a push refuses
        # to write over it instead of deleting it (see _push).
        rows.append({
            "sheet_row": index + 1,
            "row_id": row_ids[index] if index < len(row_ids) else None,
            "module": _cell(raw, headers.get("module"))[:120],
            "name": name[:180],
            "summary": _cell(raw, headers.get("summary"))[:280],
            "description": _cell(raw, headers.get("description"))[:4000],
            "audience": _cell(raw, headers.get("audience"))[:500],
            "sheet_status": _cell(raw, headers.get("sheet_status"))[:64],
            "script": _cell(raw, headers.get("script"))[:8000],
            "video": _cell(raw, headers.get("video"))[:4000],
        })
    return rows


def _tab_of(incoming) -> dict:
    """The tab a read came from (a plain list of rows: the single tab used before tabs per repository)."""
    return getattr(incoming, "tab", None) or {"sheetId": None, "title": ""}


class TabRead(list):
    """The tab's rows, plus the tab itself and the ids of its hidden row tags (replaced on the next write)."""

    def __init__(self, rows, tab: dict, metadata_ids: list[int]):
        super().__init__(rows)
        self.tab = tab
        self.metadata_ids = metadata_ids


def read_rows(db: Session | None = None) -> TabRead:
    """The current repository's tab: rows with their hidden feature ids, read in ONE request (values and row
    ids agree)."""
    service = _service()
    sid = sheet_id()
    tab = _tab(service, sid, db)
    title = tab["title"]
    result = _retry(lambda: service.spreadsheets().get(
        spreadsheetId=sid, ranges=[f"{_quoted(title)}!A1:Z{MAX_ROWS}"], includeGridData=True,
        fields="sheets(data(rowData(values(formattedValue)),rowMetadata(developerMetadata(metadataId,metadataKey,metadataValue))))",
    ).execute())
    data = (((result.get("sheets") or [{}])[0].get("data")) or [{}])[0]
    values = [[cell.get("formattedValue", "") for cell in row.get("values") or []] for row in data.get("rowData") or []]
    metadata = data.get("rowMetadata") or []
    row_ids = [_row_id(meta) for meta in metadata]
    return TabRead(parse_grid(title, values, row_ids), tab, [mid for meta in metadata for mid in _row_metadata_ids(meta)])


def _text_cell(value: str) -> dict:
    return {"userEnteredValue": {"stringValue": str(value or "")}}


def write_rows(rows: list[tuple[int, list[str]]], tab: dict, metadata_ids: list[int], *, title: str = "") -> str:
    """Write the header and `(feature_id, cells)` rows from A1 of `tab`, clear the rows below, and tag each
    row with its hidden feature id (replacing the tab's old tags, `metadata_ids`). `title` renames the tab
    (to its repository's name). One batchUpdate: Google applies all of it or none of it, so cell values
    and row ids can never disagree."""
    service = _service()
    sid = sheet_id()
    grid_id = tab.get("sheetId", 0)
    grid = tab.get("gridProperties") or {}
    row_count, column_count = int(grid.get("rowCount") or 1000), int(grid.get("columnCount") or MAX_COLUMNS)
    needed = len(rows) + 1
    if needed > MAX_ROWS:
        raise RuntimeError(f"The feature list has {len(rows)} rows; the Google Sheet sync supports {MAX_ROWS - 1}.")
    requests: list[dict] = []
    if needed > row_count:
        requests.append({"appendDimension": {"sheetId": grid_id, "dimension": "ROWS", "length": needed - row_count}})
        row_count = needed
    if column_count < len(HEADERS):
        requests.append({"appendDimension": {"sheetId": grid_id, "dimension": "COLUMNS", "length": len(HEADERS) - column_count}})
        column_count = len(HEADERS)
    if title and title != tab.get("title"):
        requests.append({"updateSheetProperties": {"properties": {"sheetId": grid_id, "title": title}, "fields": "title"}})
    # Forget this tab's old hidden row ids (by their metadata ids, read with the rows): other repositories'
    # tabs keep theirs. Every id of this tab is rewritten just below.
    requests += [{"deleteDeveloperMetadata": {"dataFilter": {"developerMetadataLookup": {"metadataId": mid}}}}
                 for mid in metadata_ids]
    requests.append({"updateCells": {
        "start": {"sheetId": grid_id, "rowIndex": 0, "columnIndex": 0},
        "rows": [{"values": [_text_cell(v) for v in values]} for values in [list(HEADERS), *(cells for _, cells in rows)]],
        "fields": "userEnteredValue",
    }})
    last_row = min(row_count, MAX_ROWS)
    if last_row > needed:
        requests.append({"updateCells": {
            "range": {"sheetId": grid_id, "startRowIndex": needed, "endRowIndex": last_row,
                      "startColumnIndex": 0, "endColumnIndex": min(column_count, MAX_COLUMNS)},
            "fields": "userEnteredValue",
        }})
    requests += [{"createDeveloperMetadata": {"developerMetadata": {
        "metadataKey": ROW_ID_KEY, "metadataValue": str(feature_id), "visibility": "DOCUMENT",
        "location": {"dimensionRange": {"sheetId": grid_id, "dimension": "ROWS", "startIndex": index, "endIndex": index + 1}},
    }}} for index, (feature_id, _) in enumerate(rows, start=1)]
    _retry(lambda: service.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": requests}).execute())
    return title or tab["title"]


def feature_sheet_row(row: MarketingFeature) -> list[str]:
    from app.services.marketing import two_liner
    summary = (row.summary or "").strip() or two_liner(row.hook, row.description)
    use_case = (row.description or "").strip()
    return [
        row.module or "", row.name, summary[:280], use_case, row.audience or "",
        row.sheet_status or "", row.script or "", row.video or "",
    ]


# Sync model. The app and the sheet both hold the feature list. Each feature keeps a snapshot of what
# the app last wrote to the sheet (`sheet_baseline`, in the database, saved with the feature), so every
# sync is a three-way comparison per cell:
#   only the sheet changed since the snapshot -> the sheet value goes into the app;
#   only the app changed -> the app value is written to the sheet;
#   both changed -> the app value wins (it is the action that just happened) and the clash is logged.
# A sheet row finds its feature by its hidden row id (ROW_ID_KEY), else by the feature name. Rows that
# only exist in the sheet are imported instead of being wiped. Without a snapshot (first sync, a
# different sheet, or after "Reset Sheet sync") refresh lets the sheet win and a push keeps the app's
# values; a reset lets the admin choose.
SHEET_FIELDS = ("module", "name", "summary", "description", "audience", "sheet_status", "script", "video")
FIELD_LIMITS = {"module": 120, "summary": 280, "description": 4000, "audience": 500,
                "sheet_status": 64, "script": 8000, "video": 4000}
BRIEF_FIELDS = {"module", "summary", "description", "audience"}


def _norm(value) -> str:
    """The text a cell holds after a round trip through the sheet (same cleanup as reading)."""
    return re.sub(r"[ \t]+", " ", str(value or "").replace("\r\n", "\n").replace("\r", "\n")).strip()


def _sheet_values(row: MarketingFeature) -> dict[str, str]:
    return {field: _norm(value) for field, value in zip(SHEET_FIELDS, feature_sheet_row(row))}


def _baseline(row: MarketingFeature, sid: str, tab_id: int | None = None) -> dict | None:
    """The cells the app last wrote to sheet `sid` (tab `tab_id`) for this row, or None (never synced with
    that tab). Snapshots from before tabs per repository carry no tab id: they belong to the one tab used then."""
    snap = row.sheet_baseline if isinstance(row.sheet_baseline, dict) else {}
    values = snap.get("values")
    same_tab = tab_id is None or snap.get("tab_id") in (None, tab_id)
    return values if snap.get("sheet_id") == sid and same_tab and isinstance(values, dict) else None


def _save_baselines(features: list[MarketingFeature], sid: str, tab_id: int | None = None) -> None:
    for row in features:
        row.sheet_baseline = {"sheet_id": sid, "tab_id": tab_id, "values": _sheet_values(row)}


@contextmanager
def _sync_lock():
    """One sheet sync at a time per workspace (request threads, the worker and the CLI). The lock file
    holds no data; the sync state lives in the database."""
    folder = workspace_path("marketing")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".sheet-sync.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _sheet_wins(theirs: str, mine: str, base: dict | None, field: str, sheet_wins_without_baseline: bool) -> bool:
    """Whether the sheet's value of one cell goes into the app (the three-way rule above)."""
    if not theirs or theirs == mine:
        return False  # empty cells never clear app data; equal text is no change
    if base is None:
        return sheet_wins_without_baseline
    if theirs == base.get(field, ""):
        return False  # the sheet still holds what the app last wrote: the app's value is newer
    if mine != base.get(field, ""):
        return False  # both changed: the app wins (logged by the caller)
    return True


def _merge(db: Session, incoming: list[dict], *, sheet_wins_without_baseline: bool, commit: bool = True,
           unmatched: list[str] | None = None, tab_id: int | None = None) -> tuple[int, int]:
    """Bring sheet edits made since each row's snapshot into the app. Returns (added, updated).
    `commit=False`: the caller commits (a push commits once, after the sheet write).
    `unmatched` collects the sheet rows no feature takes (no name, or a second row for one feature)."""
    from app.services.marketing import current_repository_features, identity, product_module
    sid = sheet_id()
    rid = int(settings.repository_id or 0)
    rows = current_repository_features(db).all()  # this tab holds only its repository's features
    by_id = {row.id: row for row in rows}
    by_identity = {row.identity: row for row in rows}
    claimed: set[int] = set()  # id() of each feature a sheet row already took (new rows have no db id yet)
    added = updated = 0
    for item in incoming:
        row = by_id.get(item.get("row_id") or 0)
        matched_by_id = row is not None and id(row) not in claimed
        if not matched_by_id:
            key = identity(item["name"])
            row = by_identity.get(key) if key else None
            elsewhere = item.get("row_id") and item["row_id"] not in by_id and db.get(MarketingFeature, item["row_id"]) is not None
            if not key or (row is not None and id(row) in claimed) or (row is None and elsewhere):
                # No name, a second sheet row for a feature already read, or a row moved here from another
                # repository's tab (its hidden id names a feature of that repository).
                if unmatched is not None:
                    where = f"row {item.get('sheet_row') or '?'}"
                    unmatched.append(f"{where} ({item['name']!r} belongs to another repository's tab)" if elsewhere and key
                                     else f"{where} (duplicate of {item['name']!r})" if key else f"{where} (no feature name)")
                continue
        if row is None:
            use_case = item["description"] or item["summary"] or f"Market {item['name']} for {product_module('')} buyers."
            row = MarketingFeature(
                repository_id=rid, name=item["name"], identity=key, module=item["module"], summary=item["summary"],
                description=use_case, audience=item["audience"], hook=item["summary"],
                benefit=item["summary"], notes="", status="draft", source="sheet",
                evidence=[], decision={}, revision=1, sheet_baseline={},
                sheet_status=item.get("sheet_status") or "Not started",
                script=item.get("script") or "", video=item.get("video") or "", tag="New",
            )
            db.add(row)
            by_identity[key] = row
            claimed.add(id(row))
            added += 1
            continue
        claimed.add(id(row))
        base = _baseline(row, sid, tab_id)
        mine = _sheet_values(row)
        changed = brief_changed = False
        for field, limit in FIELD_LIMITS.items():
            theirs = _norm(item.get(field))[:limit]
            if not _sheet_wins(theirs, mine[field], base, field, sheet_wins_without_baseline):
                if base is not None and theirs and theirs not in (mine[field], base.get(field, "")):
                    log.info("Sheet and app both changed %s of feature %s; keeping the app's value", field, row.id)
                continue
            setattr(row, field, theirs)
            changed = True
            brief_changed |= field in BRIEF_FIELDS
        # A rename in the sheet reaches the app only when the hidden row id says which feature it is.
        # It is a label change: the revision and the PMM decision stay.
        theirs = _norm(item["name"])[:180]
        if matched_by_id and _sheet_wins(theirs, mine["name"], base, "name", sheet_wins_without_baseline):
            new_key = identity(theirs)
            clash = by_identity.get(new_key)
            if not new_key or (clash is not None and clash is not row):
                log.warning("Sheet renames feature %s to %r, but another feature has that name; keeping %r",
                            row.id, theirs, row.name)
            else:
                by_identity.pop(row.identity, None)
                row.name, row.identity = theirs, new_key
                by_identity[new_key] = row
                changed = True
        if changed:
            if brief_changed:
                row.revision += 1
                row.decision = {}
            row.updated_at = datetime.utcnow()
            updated += 1
    if commit and (added or updated):
        db.commit()
    return added, updated


def _where() -> str:
    """Which tab a message is about, for the run log and the UI."""
    from app.database import SessionLocal

    rid = int(settings.repository_id or 0)
    if not rid:
        return ""
    with SessionLocal() as db:
        repo = _repository(db)
        return f" ({repo.name} tab)" if repo is not None else ""


def pull_into(db: Session) -> dict:
    """Bring the current repository's tab into the app (`repos.use_repository`)."""
    if not sheets_configured():
        return {"ok": True, "skipped": True, "added": 0, "updated": 0}
    try:
        with _sync_lock():
            incoming = read_rows(db)
            added, updated = _merge(db, incoming, sheet_wins_without_baseline=True, tab_id=_tab_of(incoming).get("sheetId"))
        count = sum(1 for item in incoming if item.get("name"))
        return {"ok": True, "added": added, "updated": updated, "count": count, "url": sheet_url(), "tab": _tab_of(incoming).get("title")}
    except Exception as exc:
        db.rollback()
        log.exception("Marketing Google Sheet pull failed")
        return {"ok": False, "added": 0, "updated": 0, "error": _explain(exc) + _where(), "url": sheet_url()}


def _push(db: Session, *, reset_winner: str = "") -> dict:
    """Read the current repository's tab, merge its edits, write the repository's features, then save each
    row's snapshot.

    `reset_winner` ("app" or "sheet"): forget the snapshots first, so each differing cell goes to the
    winner (Reset Sheet sync). Never writes without a successful read; if anything fails, the session is
    rolled back and the snapshots stay as they were.
    """
    if not sheets_configured():
        return {"ok": True, "skipped": True, "count": 0}
    from app.services.marketing import current_repository_features
    sid = sheet_id()
    try:
        with _sync_lock():
            incoming = read_rows(db)
            tab_id = _tab_of(incoming).get("sheetId")
            if reset_winner:
                for row in current_repository_features(db).all():
                    row.sheet_baseline = {}
            unmatched: list[str] = []
            added, updated = _merge(db, incoming, sheet_wins_without_baseline=reset_winner == "sheet", commit=False,
                                    unmatched=unmatched, tab_id=tab_id)
            if unmatched:
                # The write rewrites the whole tab: rows no feature takes would be deleted. Keep them.
                shown = ", ".join(unmatched[:5]) + (f" and {len(unmatched) - 5} more" if len(unmatched) > 5 else "")
                raise SheetFormatError(
                    f"The Google Sheet tab {_tab_of(incoming).get('title') or ''} has rows the app cannot match to a feature: {shown}. "
                    "Nothing was written. Give each row a unique feature name, move rows back to their own repository's "
                    "tab, or delete the extra rows, then sync again.")
            db.flush()  # rows imported from the sheet get their ids (written as hidden row ids)
            features = [row for row in current_repository_features(db).order_by(MarketingFeature.id) if row.status != "dismissed"]
            if incoming and not features:
                raise SheetFormatError(
                    "The app has no features to write, but the Google Sheet has rows. Nothing was written, "
                    "so the Sheet keeps its rows. Run a refresh to read them in, or use Reset Sheet sync.")
            repo = _repository(db)
            title = write_rows([(row.id, feature_sheet_row(row)) for row in features], _tab_of(incoming),
                               list(getattr(incoming, "metadata_ids", [])), title=repo.name if repo is not None else "")
            # One commit after the write: merged sheet edits, imported rows and snapshots land together.
            # If the write fails, all of it is rolled back and the next sync starts from the same state.
            # If only this commit fails, the sheet holds the app's values, so nothing is lost either.
            _save_baselines(features, sid, tab_id)
            db.commit()
        return {"ok": True, "count": len(features), "tab": title, "url": sheet_url(),
                "added": added, "updated": updated}
    except Exception as exc:
        db.rollback()
        log.exception("Marketing Google Sheet %s failed", "reset" if reset_winner else "push")
        return {"ok": False, "count": 0, "error": _explain(exc) + _where(), "url": sheet_url()}


def push_from(db: Session) -> dict:
    """Write the current repository's features to its tab, first taking in edits made there since the last write."""
    return _push(db)


def _each_repository(db: Session, repository_ids, work) -> dict:
    """Run `work(db)` for the tab of each repository in `repository_ids` (None: each tracked repository).
    One tab's failure does not stop the others; the result lists each tab's own outcome."""
    from app.services import repos

    if repository_ids is None:
        targets = repos.work_targets(db)
    else:
        targets = [repo for rid in dict.fromkeys(int(r or 0) for r in repository_ids)
                   for repo in [repos.get_repository(db, rid)] if repo is not None] or ([None] if 0 in set(repository_ids) else [])
    parts = []
    for repo in targets:
        with repos.use_repository(repo):
            parts.append({"repository_id": getattr(repo, "id", None), "repository": getattr(repo, "name", ""), **work(db)})
    if len(parts) == 1:
        return parts[0]
    errors = [part["error"] for part in parts if part.get("error")]
    return {"ok": all(part.get("ok", True) for part in parts), "count": sum(int(part.get("count") or 0) for part in parts),
            "error": " ".join(errors), "tabs": parts, "url": sheet_url()}


def reset_sync(db: Session, winner: str) -> dict:
    """Admin "Reset Sheet sync": forget the snapshots and sync every tracked repository's tab now; `winner`
    ("app" or "sheet") decides every cell that differs. Features that are only in the app stay and are
    written back."""
    if winner not in ("app", "sheet"):
        raise ValueError("winner must be 'app' or 'sheet'")
    return _each_repository(db, None, lambda session: _push(session, reset_winner=winner))


def best_effort_push(db: Session, repository_ids=None) -> dict:
    """Push the tabs of `repository_ids` (the features that changed), else the current repository's tab."""
    result = push_from(db) if repository_ids is None else _each_repository(db, repository_ids, push_from)
    if not result.get("ok"):
        log.warning("Marketing Google Sheet push did not complete")
    return result


def _explain(exc: Exception) -> str:
    """What went wrong with the Sheet sync and what to do, safe to show (credentials redacted)."""
    if isinstance(exc, (SheetFormatError, SheetSetupError)):
        return str(exc)
    text = str(exc)
    lowered = text.lower()
    if "accessnotconfigured" in lowered or "has not been used" in lowered or "google sheets api" in lowered:
        return "Enable the Google Sheets API on the Drive service-account Cloud project, then retry refresh."
    if "403" in text or "PERMISSION_DENIED" in text or "insufficientPermissions" in text:
        return (f"Share the Product Marketing Google Sheet with {_service_email()} as Editor. "
                "The Drive service account cannot write it until then.")
    status = str(getattr(getattr(exc, "resp", None), "status", "") or "")
    # Only Google's own 404, not any message with "not found" in it (an "account not found" credentials
    # error must not be reported as a wrong sheet id).
    if status == "404" or "requested entity was not found" in lowered:
        return "The Product Marketing Google Sheet was not found. Check MARKETING_SHEET_ID."
    # Any other cause: its polished message when it is known (credentials, Google busy); the raw error goes to the team.
    from app.failures import PLATFORM, capture

    failure = capture(exc, where="Google Sheet sync")
    if failure.category != PLATFORM:
        return failure.message
    return "Google Sheet sync failed. Check the Google credentials and the sheet sharing, then retry refresh."
