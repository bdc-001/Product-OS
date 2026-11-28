"""The `stored_files` table: one row per generated file that reached Google Drive.

The owners' own JSON records (campaign `assets`, artifact sidecar `.json`, release job `extraction`)
stay the source the UI and retries read; this table is written next to them so that:
- storage cleanup finds due files with one indexed query instead of reading every record, and
- each workspace's storage use (on the server and in Drive) is a sum.

Uploads record their files right away (`sync_campaign`, `sync_artifact`, `sync_release_job`).
`reconcile` rebuilds the table from the records (first cleanup run, then weekly), so a missed
write only delays cleanup; it never deletes anything.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models import MarketingCampaign, ReleaseJob, StoredFile
from app.storage import WorkspaceDir, from_stored, to_stored

log = logging.getLogger(__name__)

CAMPAIGN, ARTIFACT, RELEASE = "campaign", "artifact", "release_job"
RECONCILE_EVERY = timedelta(days=7)
MARKER = WorkspaceDir("stored-files-reconciled")


def _when(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value)).replace(tzinfo=None) if value else None
    except ValueError:
        return None


def _size(path: Path | None, deleted: bool, previous: int) -> int:
    if path is not None and not deleted:
        try:
            return path.stat().st_size if path.is_file() else previous
        except OSError:
            return previous
    return previous


def _upsert(db: Session, owner_type: str, owner_ref: str, name: str, *, path: Path | None, drive_file_id: str,
            drive_url: str = "", uploaded_at=None, local_deleted_at=None) -> None:
    row = (db.query(StoredFile)
           .filter(StoredFile.owner_type == owner_type, StoredFile.owner_ref == owner_ref, StoredFile.name == name).one_or_none())
    if row is None:
        row = StoredFile(owner_type=owner_type, owner_ref=owner_ref, name=name[:512], size=0)
        db.add(row)
    deleted = _when(local_deleted_at)
    row.path = to_stored(path) if path is not None else row.path or ""
    row.size = _size(path, deleted is not None, row.size or 0)
    row.drive_file_id = drive_file_id or ""
    row.drive_url = drive_url or ""
    row.uploaded_at = _when(uploaded_at)
    row.local_deleted_at = deleted
    row.updated_at = datetime.utcnow()


def sync_campaign(db: Session, campaign: MarketingCampaign, *, commit: bool = True) -> None:
    from app.services.marketing import CAMPAIGN_DIR

    folder = CAMPAIGN_DIR.path() / str(campaign.id)
    for asset in campaign.assets or []:
        if isinstance(asset, dict) and asset.get("file_id") and asset.get("filename"):
            _upsert(db, CAMPAIGN, str(campaign.id), str(asset["filename"]), path=folder / str(asset["filename"]),
                    drive_file_id=str(asset["file_id"]), drive_url=str(asset.get("drive_url") or ""),
                    uploaded_at=asset.get("uploaded_at"), local_deleted_at=asset.get("local_deleted_at"))
    if commit:
        db.commit()


def sync_artifact(db: Session, pdf: Path, meta: dict, *, commit: bool = True) -> None:
    if isinstance(meta, dict) and meta.get("file_id"):
        _upsert(db, ARTIFACT, pdf.stem, pdf.name, path=pdf, drive_file_id=str(meta["file_id"]),
                drive_url=str(meta.get("url") or ""), uploaded_at=meta.get("uploaded_at"), local_deleted_at=meta.get("local_deleted_at"))
        if commit:
            db.commit()


def release_files(job: ReleaseJob) -> list[dict]:
    """Each local file of a release job that has its OWN Drive copy: {stored, path, drive_file_id, drive_url}.

    A note PDF counts only with the Drive id of that uploaded PDF (`pdf_file_id`), never the job's or
    the note's Google Doc id, and a framed screenshot only with its own upload id. A file without its
    own Drive id is not listed, so storage cleanup never deletes it.
    """
    extraction = job.extraction if isinstance(job.extraction, dict) else {}
    notes = [note for note in extraction.get("notes") or [] if isinstance(note, dict)]
    candidates: list[tuple] = []
    if notes:  # the job's own pdf_path is the first note's PDF then
        for note in notes:
            candidates.append((note.get("pdf_path"), note.get("pdf_file_id"), note.get("pdf_drive_url") or note.get("url")))
            candidates += [(image.get("path"), image.get("drive_file_id"), "")
                           for image in note.get("images") or [] if isinstance(image, dict)]
    else:
        candidates.append((job.pdf_path, extraction.get("pdf_file_id"), extraction.get("pdf_drive_url") or job.drive_link))
    files: dict[str, dict] = {}
    for raw, file_id, url in candidates:
        path = from_stored(raw) if raw else None
        file_id = str(file_id or "").strip()
        if path is None or not file_id or file_id == "dryrun":
            continue
        files.setdefault(to_stored(path), {"stored": to_stored(path), "path": path, "drive_file_id": file_id, "drive_url": str(url or "")})
    return list(files.values())


def sync_release_job(db: Session, job: ReleaseJob, *, commit: bool = True) -> None:
    if job.status != "uploaded":
        return
    storage = (job.extraction or {}).get("storage") if isinstance(job.extraction, dict) else {}
    storage = storage if isinstance(storage, dict) else {}
    deleted = storage.get("deleted") if isinstance(storage.get("deleted"), dict) else {}
    names: set[str] = set()
    for item in release_files(job):
        # Notes keep their images in their own folders, and two notes can both have a "figure-4.png": a name
        # already used in this job gets its folder in front, so the rows (unique per job and name) never collide.
        name = item["path"].name
        if name in names:
            name = f"{item['path'].parent.name}/{name}"
        names.add(name)
        _upsert(db, RELEASE, str(job.id), name, path=item["path"], drive_file_id=item["drive_file_id"],
                drive_url=item["drive_url"], uploaded_at=storage.get("uploaded_at"), local_deleted_at=deleted.get(item["stored"]))
    if commit:
        db.commit()


def reconcile(db: Session) -> int:
    """Rebuild this workspace's rows from the owners' records."""
    from app.services.feature_artifacts import ARTIFACT_DIR

    count = 0
    for campaign in db.query(MarketingCampaign).all():
        if any(isinstance(a, dict) and a.get("file_id") for a in campaign.assets or []):
            sync_campaign(db, campaign, commit=False)
            count += 1
    folder = Path(ARTIFACT_DIR)
    for sidecar in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        if sidecar.name.endswith(".opus.json"):
            continue
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sync_artifact(db, sidecar.with_suffix(".pdf"), meta, commit=False)
        count += 1
    for job in db.query(ReleaseJob).filter(ReleaseJob.status == "uploaded").all():
        sync_release_job(db, job, commit=False)
        count += 1
    db.commit()
    marker = MARKER.path()
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(datetime.utcnow().isoformat(), encoding="utf-8")
    return count


def ensure_reconciled(db: Session) -> None:
    """Reconcile when this workspace has no rows yet, was never reconciled, or not in RECONCILE_EVERY."""
    marker = MARKER.path()
    stale = not marker.is_file() or time.time() - marker.stat().st_mtime > RECONCILE_EVERY.total_seconds()
    if stale or db.query(StoredFile.id).first() is None:
        reconcile(db)


def due_owners(db: Session, cutoff: datetime) -> dict[str, set[str]]:
    """Owners with a file in Drive that is due (uploaded before `cutoff`) or not stamped yet."""
    rows = (db.query(StoredFile.owner_type, StoredFile.owner_ref)
            .filter(StoredFile.local_deleted_at.is_(None), StoredFile.drive_file_id != "",
                    or_(StoredFile.uploaded_at.is_(None), StoredFile.uploaded_at <= cutoff))
            .distinct().all())
    owners: dict[str, set[str]] = {CAMPAIGN: set(), ARTIFACT: set(), RELEASE: set()}
    for owner_type, ref in rows:
        owners.setdefault(owner_type, set()).add(ref)
    return owners


def usage(db: Session) -> dict:
    """Storage use of generated files that reached Drive: still on the server, and Drive-only."""
    on_server = db.query(func.count(StoredFile.id), func.coalesce(func.sum(StoredFile.size), 0)).filter(StoredFile.local_deleted_at.is_(None)).one()
    drive_only = db.query(func.count(StoredFile.id), func.coalesce(func.sum(StoredFile.size), 0)).filter(StoredFile.local_deleted_at.isnot(None)).one()
    return {"server_files": int(on_server[0]), "server_bytes": int(on_server[1]),
            "drive_only_files": int(drive_only[0]), "drive_only_bytes": int(drive_only[1])}


def record_safely(fn, *args, **kwargs) -> None:
    """Call a sync function after an upload without ever failing the upload (reconcile catches up). It runs in a
    savepoint: a failed write is undone on its own and never leaves the caller's session unusable (run 306)."""
    db = args[0] if args and isinstance(args[0], Session) else None
    try:
        if db is None:
            fn(*args, **kwargs)
            return
        with db.begin_nested():
            fn(*args, **{**kwargs, "commit": False})
        db.commit()
    except Exception:
        log.exception("could not record stored files")
        if db is not None:
            try:
                db.rollback()
            except Exception:
                log.exception("could not roll back after a stored-files failure")
