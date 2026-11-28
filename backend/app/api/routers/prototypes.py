from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, Response
from app.api.repository_scope import repository_scope
from app.permissions import P, require
from app.api.pagination import Page, fetch
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import context
from app.errors import error_detail
from app.database import get_db
from app.models import Prototype, PrototypeFile
from app.services.jobs import enqueue, job_out
from app.services.prototype import (
    PrototypePathError,
    export_zip,
    prototype_out,
    put_file,
    run_turn,
    seed_prototype,
)
from app.services.prototype_runtime import preview_link

# ?repository=<id>: the repository this page works on (its selector).
router = APIRouter(dependencies=[Depends(repository_scope)])


class CreateBody(BaseModel):
    title: str = Field(default="", max_length=180)
    prompt: str = Field(default="", max_length=8000)


class TurnBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    target: str = Field(default="", max_length=256)


class FileBody(BaseModel):
    path: str = Field(min_length=1, max_length=256)
    content: str = Field(default="", max_length=400000)


def _row(db: Session, prototype_id: int) -> Prototype:
    row = db.get(Prototype, prototype_id)
    if not row:
        raise HTTPException(status_code=404, detail="Prototype not found")
    return row


@router.get("/prototypes")
def list_prototypes(page: Page = Depends(), db: Session = Depends(get_db)):
    rows, next_offset = fetch(db.query(Prototype).order_by(Prototype.updated_at.desc(), Prototype.id.desc()), page)
    ids = [row.id for row in rows]
    counts = (
        dict(
            db.query(PrototypeFile.prototype_id, func.count())
            .filter(PrototypeFile.prototype_id.in_(ids))
            .group_by(PrototypeFile.prototype_id)
            .all()
        )
        if ids
        else {}
    )
    out = []
    for row in rows:
        data = prototype_out(row, db)
        data["file_count"] = int(counts.get(row.id) or 0)
        out.append(data)
    return {"prototypes": out, "next_offset": next_offset}


@router.post("/prototypes", dependencies=[Depends(require(P.CONTENT))])
def create_prototype(body: CreateBody, db: Session = Depends(get_db)):
    row = seed_prototype(db, title=body.title, prompt=body.prompt)
    if not body.prompt.strip():
        return prototype_out(row, db, detail=True)

    def work(session, set_step):
        set_step("generate", {"status": "running"})
        return run_turn(session, row.id, body.prompt.strip())

    job = enqueue(db, f"prototype-{row.id}", work)
    return JSONResponse(status_code=202, content={**job_out(job), "prototype_id": row.id})


@router.get("/prototypes/{prototype_id}")
def get_prototype(prototype_id: int, files: bool = True, db: Session = Depends(get_db)):
    return prototype_out(_row(db, prototype_id), db, detail=True, include_files=files)


@router.post("/prototypes/{prototype_id}/turn", dependencies=[Depends(require(P.CONTENT))])
def prototype_turn(prototype_id: int, body: TurnBody, db: Session = Depends(get_db)):
    row = _row(db, prototype_id)
    if row.status == "generating":
        raise HTTPException(status_code=409, detail="A generate turn is already running.")

    def work(session, set_step):
        set_step("generate", {"status": "running"})
        return run_turn(session, prototype_id, body.prompt.strip(), target=body.target.strip())

    job = enqueue(db, f"prototype-{prototype_id}", work)
    return JSONResponse(status_code=202, content={**job_out(job), "prototype_id": prototype_id})


@router.put("/prototypes/{prototype_id}/files", dependencies=[Depends(require(P.CONTENT))])
def update_file(prototype_id: int, body: FileBody, db: Session = Depends(get_db)):
    _row(db, prototype_id)
    try:
        return put_file(db, prototype_id, body.path, body.content)
    except PrototypePathError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc


@router.get("/prototypes/{prototype_id}/preview")
def live_preview(prototype_id: int, retry: bool = False, db: Session = Depends(get_db)):
    """Send the iframe to the prototype's sandboxed preview link (see prototype_preview.py)."""
    _row(db, prototype_id)
    link = preview_link(context.require().id, prototype_id)
    return RedirectResponse(f"{link}?retry=1" if retry else link, status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/prototypes/{prototype_id}/export")
def download_export(prototype_id: int, db: Session = Depends(get_db)):
    row = _row(db, prototype_id)
    try:
        data = export_zip(db, prototype_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc
    name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in (row.title or "prototype"))[:40] or "prototype"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
    )
