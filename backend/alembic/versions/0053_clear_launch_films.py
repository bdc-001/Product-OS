"""Clear the launch videos made so far, so they can be made again with the improved film pipeline.

Only existing data is cleared; film generation is unchanged. The three film formats (LinkedIn portrait video, YouTube
Short, YouTube landscape video) leave every existing campaign:
- the campaign record: the film formats leave `content.formats`, `content.requested_formats` and the PMM decision's
  assignments; the film files (video, thumbnail, captions, transcript, quality, description) leave `assets`. A
  campaign that held only films is deleted. The status of any other campaign is worked out again from what is left,
  so a campaign that waited only for a film review is "completed";
- the storage index (`stored_files`) loses the films' rows;
- the server copies are deleted: `<workspace>/marketing/<campaign>/<format>*` (the film, its render folder and kept
  versions) and the film drafts. Other content (posts, carousels, two-pagers, one-pagers, notes) stays;
- the film lines the app wrote in a feature's Video cell ("YouTube Short: https://drive.google.com/...") are removed
  from every feature; other text in the cell stays. The next Sheet sync (pull, then a rewrite of each repository's
  tab from the app) writes the cleaned cell to the Google Sheet: the pull keeps the app's value because the Sheet
  still holds what the app last wrote. A feature whose only open item was a film shows "Completed" again. Derived columns (`content_status`, `stage`) are
  recomputed by the app before the next list (`marketing_state.ensure_feature_state`).
Google Drive copies are not touched. Presenter videos (`avatar_videos`) are a separate feature and stay.

Server files are deleted only after every database change of this revision (all pending revisions share one
transaction, so a failing revision before that point leaves the files in place). The data cannot come back:
downgrade does nothing. Running it again changes nothing.

Revision ID: 0053
Revises: 0052
Create Date: 2026-11-23 10:00:00.000000
"""
import json
import logging
import re
import shutil
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0053'
down_revision: Union[str, Sequence[str], None] = '0052'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.0053")

FILMS = ("linkedin_portrait_video", "youtube_short", "youtube_landscape_video")
FILM_CHANNELS = set(FILMS) | {"video"}
PENDING = {"queued", "planning", "generating", "rendering", "uploading"}
# Statuses that only a film can cause: a person's review, narration or storyboard sign-off.
FILM_WAITS = {"review", "narration", "storyboard"}
RETRY = "Needs retry: "
# The film lines the app writes in the Video cell (services/marketing.py approved_video_links, FORMATS labels).
FILM_LABELS = ("LinkedIn portrait video", "YouTube Short", "YouTube landscape video")
FILM_LINE = re.compile(r"^(?:%s): https://(?:drive|docs)\.google\.com/\S+$" % "|".join(re.escape(l) for l in FILM_LABELS))


def _load(value, empty):
    if isinstance(value, type(empty)):
        return value
    try:
        loaded = json.loads(value) if value else empty
    except (TypeError, ValueError):
        return empty
    return loaded if isinstance(loaded, type(empty)) else empty


def _is_film_file(name: str) -> bool:
    return any(name.startswith(key) for key in FILMS)


def _is_film_asset(asset) -> bool:
    return isinstance(asset, dict) and (asset.get("channel") in FILM_CHANNELS or _is_film_file(str(asset.get("filename") or "")))


def _status(old_status: str, old_error: str, formats: dict) -> tuple[str, str]:
    """The campaign's status and error once the films are gone (a running campaign keeps its own)."""
    if old_status in PENDING:
        return old_status, old_error
    failed = [key for key, state in formats.items() if isinstance(state, dict) and state.get("status") == "failed"]
    if failed:
        try:  # the app's own wording: "Needs retry: Two pager (reason), ..."
            from app.services.marketing_manager import failed_format

            parts = [failed_format(key, formats[key]) for key in failed]
        except Exception:  # noqa: BLE001
            parts = failed
        return "partial", RETRY + ", ".join(parts)
    if old_status in FILM_WAITS or (old_status in {"partial", "failed"} and (not old_error or old_error.startswith(RETRY))):
        return "completed", ""
    return old_status, old_error  # e.g. a Drive upload error about the other files stays


def _remove(path) -> None:
    try:
        if path.is_symlink():
            return
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    except OSError as exc:
        log.warning("0053: could not delete %s: %s", path, exc)


def _delete_files(folders: list, campaign_id: int, whole: bool) -> None:
    """Best effort: a missing or unreadable data folder never stops the upgrade."""
    for folder in folders:
        try:
            _delete_in(folder / "marketing" / str(campaign_id), whole)
        except Exception as exc:  # noqa: BLE001 - files are secondary to the data change
            log.warning("0053: could not clean the files of campaign %s: %s", campaign_id, exc)


def _delete_in(folder, whole: bool) -> None:
    if not folder.is_dir() or folder.is_symlink():
        return
    if whole:
        _remove(folder)
        return
    for key in FILMS:
        for path in folder.glob(f"{key}*"):
            _remove(path)
        _remove(folder / "drafts" / f"{key}.json")
    _remove(folder / "drafts" / "film-trace")


def _workspace_folders(bind) -> dict:
    """Each workspace's data folders: `ws-<id>`, and a folder still named by its slug (moved by the app on first use)."""
    try:
        from app.storage import safe_slug, workspaces_root

        root = workspaces_root()
    except Exception as exc:  # noqa: BLE001
        log.warning("0053: no data folder, server files are left: %s", exc)
        return {}
    folders = {}
    for ws, slug in bind.execute(sa.text("SELECT id, slug FROM workspaces")).fetchall():
        folders[int(ws)] = [root / f"ws-{ws}"] + ([root / safe_slug(slug)] if slug else [])
    return folders


def upgrade() -> None:
    bind = op.get_bind()
    js = (lambda name: f"CAST(:{name} AS jsonb)") if bind.dialect.name == "postgresql" else (lambda name: f":{name}")
    features: set[int] = set()
    deletions: list[tuple[int, int, bool]] = []  # (workspace, campaign, whole folder): run after every SQL change
    rows = bind.execute(sa.text(
        "SELECT id, workspace_id, feature_id, status, error, content, assets FROM marketing_campaigns ORDER BY id")).fetchall()
    for cid, ws, fid, status, error, raw_content, raw_assets in rows:
        content = _load(raw_content, {})
        assets = _load(raw_assets, [])
        formats = _load(content.get("formats"), {})
        requested = [k for k in content.get("requested_formats") or [] if isinstance(k, str)]
        decision = _load(content.get("decision"), {})
        assignments = [a for a in decision.get("assignments") or [] if isinstance(a, dict)]
        film_assets = [a for a in assets if _is_film_asset(a)]
        film_log = any(isinstance(e, dict) and e.get("step") in FILM_CHANNELS for e in content.get("log") or [])
        if not (FILM_CHANNELS & set(formats) or FILM_CHANNELS & set(requested) or film_assets or film_log
                or any(a.get("format") in FILM_CHANNELS for a in assignments)):
            continue
        features.add(int(fid))
        kept_formats = {k: v for k, v in formats.items() if k not in FILM_CHANNELS}
        kept_requested = [k for k in requested if k not in FILM_CHANNELS]
        film_names = [str(a.get("filename") or "") for a in film_assets]
        if not kept_formats and not kept_requested:
            bind.execute(sa.text("DELETE FROM stored_files WHERE owner_type = 'campaign' AND owner_ref = :ref"), {"ref": str(cid)})
            bind.execute(sa.text("DELETE FROM marketing_campaigns WHERE id = :id"), {"id": cid})
            deletions.append((int(ws), int(cid), True))
            continue
        if "decision" in content and isinstance(content.get("decision"), dict):
            decision["assignments"] = [a for a in assignments if a.get("format") not in FILM_CHANNELS]
            content["decision"] = decision
        content["formats"] = kept_formats
        content["requested_formats"] = kept_requested
        if isinstance(content.get("log"), list):
            content["log"] = [e for e in content["log"] if not (isinstance(e, dict) and e.get("step") in FILM_CHANNELS)]
        new_status, new_error = _status(status or "", error or "", kept_formats)
        bind.execute(sa.text(f"UPDATE marketing_campaigns SET content = {js('content')}, assets = {js('assets')}, "
                             "status = :status, error = :error WHERE id = :id"),
                     {"content": json.dumps(content), "assets": json.dumps([a for a in assets if not _is_film_asset(a)]),
                      "status": new_status, "error": new_error, "id": cid})
        for row_id, name in bind.execute(sa.text(
                "SELECT id, name FROM stored_files WHERE owner_type = 'campaign' AND owner_ref = :ref"), {"ref": str(cid)}).fetchall():
            if name in film_names or _is_film_file(str(name)):
                bind.execute(sa.text("DELETE FROM stored_files WHERE id = :id"), {"id": row_id})
        deletions.append((int(ws), int(cid), False))

    cells = {}
    for fid, video in bind.execute(sa.text("SELECT id, video FROM marketing_features WHERE video IS NOT NULL AND video <> ''")).fetchall():
        lines = (video or "").splitlines()
        kept = [line for line in lines if not FILM_LINE.match(line.strip())]
        if len(kept) != len(lines):
            cells[int(fid)] = "\n".join(kept).strip()
            features.add(int(fid))

    for fid in sorted(features):
        found = bind.execute(sa.text("SELECT sheet_status, revision FROM marketing_features WHERE id = :id"), {"id": fid}).first()
        if found is None:
            continue
        sheet_status, revision = found
        values: dict = {"id": fid}
        if fid in cells:
            values["video"] = cells[fid]
        if sheet_status == "In Progress":
            open_items = bind.execute(sa.text(
                "SELECT COUNT(*) FROM marketing_campaigns WHERE feature_id = :id AND feature_revision = :rev "
                "AND status IN ('queued', 'planning', 'generating', 'rendering', 'uploading', 'partial', 'failed', "
                "'review', 'narration', 'storyboard')"), {"id": fid, "rev": revision}).scalar()
            done = bind.execute(sa.text(
                "SELECT COUNT(*) FROM marketing_campaigns WHERE feature_id = :id AND feature_revision = :rev "
                "AND status = 'completed'"), {"id": fid, "rev": revision}).scalar()
            if not open_items and done:
                values.update(sheet_status="Completed", tag="Done")
        sets = ", ".join(f"{key} = :{key}" for key in values if key != "id")
        # stage = '' makes the app recompute content_status, stage and the filters before the next list.
        bind.execute(sa.text(f"UPDATE marketing_features SET {sets + ', ' if sets else ''}stage = '' WHERE id = :id"), values)

    folders = _workspace_folders(bind) if deletions else {}
    for ws, cid, whole in deletions:
        _delete_files(folders.get(ws, []), cid, whole)


def downgrade() -> None:
    """The removed films cannot come back (their files are deleted)."""
