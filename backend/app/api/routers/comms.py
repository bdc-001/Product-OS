import logging
import re
from app.clients.llm import require_ai_models
from app.errors import error_detail
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from app.permissions import P, require
from app.api.pagination import Page, slice_rows
from sqlalchemy.orm import Session

from app.api.common import CommsBody, CommsDraftBody, ReleaseRegenBody
from app.database import get_db
from app.models import ReleaseJob
from app.services.codebase import snapshot_out
from app.services.comms import create_blank_pack, generate_pack, get_pack, list_packs, update_pack
from app.services.pdf_notes import PDF_DIR, write_release_pdf
from app.services.release_shots import SHOTS_ROOT, good_shots
from app.services.release_worker import (
    approve_and_publish,
    comms_release_payload,
    job_out,
    regenerate,
    schedule_worker,
    start_recapture,
)
from app.storage import from_stored

router = APIRouter()
log = logging.getLogger(__name__)


@router.get("/comms")
def comms_list(page: Page = Depends(), db: Session = Depends(get_db)):
    """Comms drafts (paginated), recent release jobs and every release waiting for approval."""
    packs, next_offset = slice_rows(list_packs(db, limit=page.limit + 1, offset=page.offset), page, fetched_from_offset=True)
    return {"packs": packs, "next_offset": next_offset, "codebase": snapshot_out(db, live=False, include_modules=False),
            **comms_release_payload(db)}



@router.post("/comms", dependencies=[Depends(require(P.COMMS))])
def comms_create(body: CommsDraftBody, db: Session = Depends(get_db)):
    return create_blank_pack(db, kind=body.kind, title=body.title, body=body.body)


@router.get("/comms/release-jobs/{job_id}/pdf")
def comms_release_pdf(job_id: int, note: int | None = None, db: Session = Depends(get_db)):
    job = db.query(ReleaseJob).filter(ReleaseJob.id == job_id).one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    extraction = job.extraction if isinstance(job.extraction, dict) else {}
    raw, drive = job.pdf_path, extraction.get("pdf_drive_url") or job.drive_link
    if note is not None:
        notes = extraction.get("notes")
        if not isinstance(notes, list) or not 0 <= note < len(notes) or not isinstance(notes[note], dict):
            raise HTTPException(status_code=404, detail="Release note not found")
        raw, drive = notes[note].get("pdf_path") or "", notes[note].get("pdf_drive_url") or notes[note].get("url") or drive
    path = from_stored(raw)
    if not path or not path.is_file():
        # Storage cleanup removes the server copy once the PDF has been in Drive for the retention period.
        if drive and str(drive).startswith("https://"):
            return RedirectResponse(drive, status_code=307)
        raise HTTPException(status_code=404, detail="PDF not ready")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/comms/release-jobs/{job_id}")
def comms_release_detail(job_id: int, db: Session = Depends(get_db)):
    job = db.get(ReleaseJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    return job_out(job)


@router.post("/comms/release-jobs/{job_id}/regenerate", dependencies=[Depends(require(P.COMMS))])
def comms_release_regen(job_id: int, body: ReleaseRegenBody, db: Session = Depends(get_db)):
    job = db.query(ReleaseJob).filter(ReleaseJob.id == job_id).one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    try:
        return regenerate(db, job, checked=body.checked, features_in_short=body.features_in_short, create_artifacts=bool(body.artifacts))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc


@router.post("/comms/release-jobs/{job_id}/approve", dependencies=[Depends(require(P.PUBLISH))])
def comms_release_approve(job_id: int, db: Session = Depends(get_db)):
    job = db.query(ReleaseJob).filter(ReleaseJob.id == job_id).one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    if job.status not in {"pending_review", "error:publishing"}:
        raise HTTPException(status_code=409, detail=f"Job is {job.status}, not pending_review")
    try:
        return approve_and_publish(db, job)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)[:500]) from exc


@router.get("/comms/release-jobs/{job_id}/shots/{shot_id}")
def comms_release_shot(job_id: int, shot_id: str, db: Session = Depends(get_db)):
    job = db.get(ReleaseJob, job_id)
    capture = (job.extraction or {}).get("shots") if job and isinstance(job.extraction, dict) else None
    item = next((s for s in good_shots(capture) if s.get("id") == shot_id), None)
    path = from_stored(item["path"]).resolve() if item else None
    if not path or not path.is_relative_to(SHOTS_ROOT.resolve()) or not path.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.post("/comms/release-jobs/{job_id}/screenshots", dependencies=[Depends(require(P.COMMS))])
def comms_release_recapture(job_id: int, body: ReleaseRegenBody, db: Session = Depends(get_db)):
    job = db.query(ReleaseJob).filter(ReleaseJob.id == job_id).one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    try:
        return start_recapture(db, job, checked=body.checked)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=error_detail(exc, 500)) from exc


@router.post("/comms/release-jobs/{job_id}/retry", dependencies=[Depends(require(P.COMMS))])
def comms_release_retry(job_id: int, db: Session = Depends(get_db)):
    job = db.query(ReleaseJob).filter(ReleaseJob.id == job_id).one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Release job not found")
    schedule_worker(job.id)
    return job_out(job)


@router.get("/comms/{pack_id}")
def comms_detail(pack_id: int, db: Session = Depends(get_db)):
    row = get_pack(db, pack_id)
    if not row:
        raise HTTPException(status_code=404, detail="Release pack not found")
    return row


@router.put("/comms/{pack_id}", dependencies=[Depends(require(P.COMMS))])
def comms_update(pack_id: int, body: CommsDraftBody, db: Session = Depends(get_db)):
    try:
        return update_pack(db, pack_id, title=body.title, body=body.body, kind=body.kind)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc


@router.get("/comms/{pack_id}/pdf")
def comms_pdf(pack_id: int, db: Session = Depends(get_db)):
    pack = get_pack(db, pack_id)
    if not pack:
        raise HTTPException(status_code=404, detail="Release pack not found")
    kind = pack.get("kind") or "release_notes"
    if kind == "whatsapp":
        body = pack.get("whatsapp") or pack.get("internal_update") or ""
    elif kind == "newsletter":
        body = pack.get("newsletter_markdown") or ""
    else:
        body = pack.get("release_notes") or ""
    dest = PDF_DIR / f"pack-{pack_id}.pdf"
    write_release_pdf(
        title=pack.get("title") or "Release notes",
        branch=pack.get("branch") or "",
        sha=pack.get("commit_sha") or "",
        body=body,
        dest=dest,
    )
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", pack.get("title") or "release-notes").strip("-")[:80] or "release-notes"
    return FileResponse(dest, media_type="application/pdf", filename=f"{safe}.pdf")


@router.post("/comms/generate", dependencies=[Depends(require(P.COMMS)), Depends(require_ai_models)])
def comms_generate(body: CommsBody, db: Session = Depends(get_db)):
    try:
        return generate_pack(
            db,
            title=(body.title or "").strip(),
            angle=(body.angle or "").strip(),
            kind=(body.kind or "release_notes").strip(),
            create_artifacts=bool(body.artifacts),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc
