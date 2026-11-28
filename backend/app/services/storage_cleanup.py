"""Delete server copies of files that have been safely in Google Drive for the retention period.

Rules (README "Storage cleanup"):
- Only a file with its own Drive record (file id) is a candidate. Files that never reached Drive
  (failed or unconfigured uploads, videos awaiting review, slides that are not the uploaded
  deliverable) are never touched.
- The upload must be at least `retention_days` old, counted from `uploaded_at`. Records from before
  this feature get `uploaded_at` = the first cleanup run, so nothing old is deleted on day one.
- The Drive copy is checked first; if it is gone, trashed, or Drive cannot be reached, the file stays.
- Small working files (.json/.md/.txt/.html) stay: retries and in-app text previews use them.
- A campaign's video render folder goes with its uploaded film (it is the film's working files).
Each deletion is recorded on its row (`local_deleted_at`), and the app then links to Drive instead.
"""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.errors import error_detail
from app.models import MarketingCampaign, ReleaseJob
from app.storage import workspace_root

log = logging.getLogger(__name__)

KEEP_SUFFIXES = {".json", ".md", ".txt", ".html"}
VERIFIED = "verified"
DriveCheck = Callable[[str], bool | None]


def now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat()


def _parse(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def drive_file_exists(file_id: str) -> bool | None:
    """True if the Drive file exists and is not trashed, False if it is gone, None if unknown."""
    from app.services.gdrive import _service, drive_configured

    if not file_id or file_id == "dryrun" or not drive_configured():
        return None
    try:
        meta = _service().files().get(fileId=file_id, fields="id,trashed", supportsAllDrives=True).execute(num_retries=2)
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        if str(status) == "404":
            return False
        log.warning("storage cleanup: could not check Drive file: %s", error_detail(exc))
        return None
    return not meta.get("trashed")


class Sweep:
    def __init__(self, db: Session, retention_days: int, dry_run: bool, check: DriveCheck):
        self.db = db
        self.cutoff = datetime.utcnow() - timedelta(days=retention_days)
        self.dry_run = dry_run
        self.check = check
        self.root = workspace_root().resolve()
        self.summary = {"deleted": 0, "bytes": 0, "kept_recent": 0, "kept_unverified": 0, "stamped": 0, "files": []}

    def due(self, uploaded_at) -> bool:
        when = _parse(uploaded_at)
        if when is None or when > self.cutoff:
            self.summary["kept_recent"] += 1
            return False
        return True

    def verified(self, drive_id: str) -> bool:
        ok = self.check(drive_id) is True
        if not ok:
            self.summary["kept_unverified"] += 1
        return ok

    def _inside(self, path: Path) -> Path | None:
        """The resolved path if it is a real file or folder inside this workspace, never a symlink."""
        if not path or path.is_symlink() or not path.exists():
            return None
        resolved = path.resolve()
        return resolved if self.root in resolved.parents else None

    def remove(self, path: Path | None) -> bool:
        """Delete one file (or folder). True when it is gone; False when it was refused or missing."""
        target = self._inside(path) if path else None
        if target is None:
            return False
        size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file()) if target.is_dir() else target.stat().st_size
        self.summary["files"].append(str(target.relative_to(self.root)))
        if not self.dry_run:
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        self.summary["deleted"] += 1
        self.summary["bytes"] += size
        return True


def _campaigns(sweep: Sweep, ids: set[str]) -> None:
    from app.services.marketing import CAMPAIGN_DIR
    from app.services.marketing_content import VIDEO_FORMATS
    from app.services.marketing_manager import PENDING
    from app.services.stored_files import sync_campaign

    wanted = [int(ref) for ref in ids if ref.isdigit()]
    if not wanted:
        return
    for campaign in sweep.db.query(MarketingCampaign).filter(MarketingCampaign.id.in_(wanted), ~MarketingCampaign.status.in_(PENDING)).all():
        folder = CAMPAIGN_DIR / str(campaign.id)
        assets = [dict(asset) for asset in campaign.assets or []]
        changed = False
        for asset in assets:
            if not asset.get("file_id") or asset.get("local_deleted_at"):
                continue
            if Path(asset.get("filename") or "").suffix.lower() in KEEP_SUFFIXES:
                continue
            if not asset.get("uploaded_at"):
                asset["uploaded_at"] = now_iso()
                sweep.summary["stamped"] += 1
                changed = True
                continue
            if not sweep.due(asset["uploaded_at"]) or not sweep.verified(asset["file_id"]):
                continue
            if sweep.remove(folder / asset["filename"]) or not (folder / asset["filename"]).exists():
                if not sweep.dry_run:
                    asset["local_deleted_at"] = now_iso()
                    changed = True
        # A film's render folder (voice clips, frames, intermediate cuts) goes once the film is only in Drive.
        for key in VIDEO_FORMATS:
            films = [a for a in assets if a.get("channel") == key and a.get("file_id")]
            if films and all(a.get("local_deleted_at") for a in films) and (folder / key).is_dir():
                sweep.remove(folder / key)
        if changed:
            campaign.assets = assets
            sweep.db.commit()
            sync_campaign(sweep.db, campaign)


def _artifacts(sweep: Sweep, stems: set[str]) -> None:
    """Feature artifact PDFs; the sidecar .json holds the Drive id and stays (the app links to Drive)."""
    import json

    from app.services.feature_artifacts import ARTIFACT_DIR
    from app.services.stored_files import sync_artifact

    folder = Path(ARTIFACT_DIR)
    if not folder.is_dir() or not stems:
        return
    for pdf in sorted(path for path in folder.glob("*.pdf") if path.stem in stems):
        sidecar = pdf.with_suffix(".json")
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {}
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict) or not meta.get("file_id") or meta.get("local_deleted_at"):
            continue
        if not meta.get("uploaded_at"):
            meta["uploaded_at"] = now_iso()
            sweep.summary["stamped"] += 1
        elif sweep.due(meta["uploaded_at"]) and sweep.verified(str(meta["file_id"])) and sweep.remove(pdf):
            if not sweep.dry_run:
                meta["local_deleted_at"] = now_iso()
        else:
            continue
        sidecar.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        sync_artifact(sweep.db, pdf, meta)


def _release_jobs(sweep: Sweep, ids: set[str]) -> None:
    """Published release-note PDFs and the screenshots placed in their Google Docs."""
    from copy import deepcopy

    from app.services.stored_files import release_files, sync_release_job

    wanted = [int(ref) for ref in ids if ref.isdigit()]
    if not wanted:
        return
    for job in sweep.db.query(ReleaseJob).filter(ReleaseJob.id.in_(wanted), ReleaseJob.status == "uploaded").all():
        if (job.error_detail or "").startswith("dry-run"):
            continue
        files = release_files(job)  # only files with their own Drive copy
        if not files:
            continue
        extraction = deepcopy(job.extraction) if isinstance(job.extraction, dict) else {}
        storage = extraction.setdefault("storage", {})
        if not storage.get("uploaded_at"):
            storage["uploaded_at"] = now_iso()
            sweep.summary["stamped"] += 1
            job.extraction = extraction
            sweep.db.commit()
            sync_release_job(sweep.db, job)
            continue
        if storage.get("local_deleted_at") or not sweep.due(storage["uploaded_at"]):
            continue
        # Each file is checked against its own Drive copy; one confirmed file never vouches for another.
        deleted = storage.get("deleted") if isinstance(storage.get("deleted"), dict) else {}
        storage["deleted"] = deleted
        changed = False
        for item in files:
            if item["stored"] in deleted or not sweep.verified(item["drive_file_id"]):
                continue
            gone = sweep.remove(item["path"]) or not item["path"].exists()
            if gone and not sweep.dry_run:
                deleted[item["stored"]] = now_iso()
                changed = True
        if sweep.dry_run or not changed:
            continue
        if all(item["stored"] in deleted for item in files):
            storage["local_deleted_at"] = now_iso()  # every file is Drive-only now; later sweeps skip the job
        job.extraction = extraction
        sweep.db.commit()
        sync_release_job(sweep.db, job)


def cleanup(db: Session, *, retention_days: int = 30, dry_run: bool = False, check: DriveCheck = drive_file_exists,
            set_step: Callable[[str, dict], None] = lambda *a: None) -> dict:
    if retention_days <= 0:
        return {"ok": True, "skipped": True, "message": "Storage cleanup is off (retention 0 days)."}
    from app.services import stored_files

    sweep = Sweep(db, retention_days, dry_run, check)
    # Candidates come from the stored_files index (rebuilt from the records weekly), not every record.
    stored_files.ensure_reconciled(db)
    owners = stored_files.due_owners(db, sweep.cutoff)
    for step, fn, kind in (("campaigns", _campaigns, stored_files.CAMPAIGN), ("artifacts", _artifacts, stored_files.ARTIFACT),
                           ("release_notes", _release_jobs, stored_files.RELEASE)):
        set_step(step, {"status": "running"})
        before = sweep.summary["deleted"]
        fn(sweep, owners.get(kind, set()))
        set_step(step, {"status": "done", "ok": True, "deleted": sweep.summary["deleted"] - before})
    summary = sweep.summary
    log.info("storage cleanup%s: %s files, %.1f MB freed (%s recent, %s not verified in Drive, %s newly stamped)",
             " (dry run)" if dry_run else "", summary["deleted"], summary["bytes"] / 1e6,
             summary["kept_recent"], summary["kept_unverified"], summary["stamped"])
    return {"ok": True, "dry_run": dry_run, "retention_days": retention_days, **summary, "files": summary["files"][:200]}
