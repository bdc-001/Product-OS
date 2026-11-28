from datetime import date, datetime
from typing import Literal
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from app.clients.llm import require_ai_models
from app.permissions import P, require
from app.api.pagination import MAX_PAGE_SIZE, PAGE_SIZE
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.config import ROOT
from app.database import get_db
from app.models import DailyNote, LibraryDocument
from app.services.knowledge import LIBRARY_DIR, MAX_BYTES, document_out, ensure_note_flags, has_tag, note_out, note_list_out, store_document, persist_note_fields, assist_note, note_blocks, serialize_blocks, NOTE_KINDS
from app.services.pdf_notes import write_release_pdf
from app.storage import WorkspaceDir

NOTES_PDF_DIR = WorkspaceDir("notes")

router = APIRouter()

class NoteBody(BaseModel):
    day: date
    title: str = Field(default="Daily note", max_length=256)
    body: str = Field(default="", max_length=100000)
    learning: str = Field(default="", max_length=100000)
    kind: Literal["daily", "meeting", "decision", "learning"] = "daily"
    blocks: list[dict] | None = None
    tags: list[str] = Field(default_factory=list, max_length=30)

class AssistBody(BaseModel):
    action: Literal["summarize", "structure", "extract"]
    title: str = Field(default="", max_length=256)
    body: str = Field(default="", max_length=100000)
    learning: str = Field(default="", max_length=100000)
    blocks: list[dict] | None = None

class DocumentBody(BaseModel):
    title: str | None = Field(default=None, max_length=256)
    status: Literal["to_read", "reading", "completed"] | None = None
    tags: list[str] | None = Field(default=None, max_length=30)

@router.get("/notes")
def notes(q: str = "", day: str = "", kind: str = "", offset: int = 0, limit: int = PAGE_SIZE, db: Session = Depends(get_db)):
    query = db.query(DailyNote)
    if q: query = query.filter(or_(DailyNote.title.contains(q), DailyNote.body.contains(q), DailyNote.learning.contains(q)))
    if day: query = query.filter(DailyNote.day == day)
    limit = min(MAX_PAGE_SIZE, max(1, limit))
    offset = max(0, offset)
    if kind in ("actionable", "decision", "learning"):
        # Stored flags (models.DailyNote.has_*), so this filter pages in SQL instead of reading every note.
        ensure_note_flags(db)
        query = query.filter(getattr(DailyNote, f"has_{kind}").is_(True))
        rows = query.order_by(DailyNote.day.desc(), DailyNote.id.desc()).offset(offset).limit(limit).all()
        return {"total": query.count(), "notes": [note_list_out(row, include_actions=kind == "actionable") for row in rows]}
    if kind in NOTE_KINDS:
        if kind == "daily":
            query = query.filter(or_(DailyNote.kind == "daily", DailyNote.kind == "", DailyNote.kind.is_(None)))
        else:
            query = query.filter(DailyNote.kind == kind)
    return {"total": query.count(), "notes": [note_list_out(r) for r in query.order_by(DailyNote.day.desc(), DailyNote.id.desc()).offset(offset).limit(limit).all()]}

@router.post("/notes/assist", dependencies=[Depends(require(P.CONTENT)), Depends(require_ai_models)])
def notes_assist(body: AssistBody):
    return assist_note(body.action, body.title, body.blocks, body.body, body.learning)

@router.get("/notes/{note_id}")
def note(note_id: int, db: Session = Depends(get_db)):
    row = db.get(DailyNote, note_id)
    if not row: raise HTTPException(404, "Note not found")
    return note_out(row)

@router.get("/notes/{note_id}/pdf")
def note_pdf(note_id: int, db: Session = Depends(get_db)):
    row = db.get(DailyNote, note_id)
    if not row:
        raise HTTPException(404, "Note not found")
    NOTES_PDF_DIR.mkdir(parents=True, exist_ok=True)
    dest = NOTES_PDF_DIR / f"note-{note_id}.pdf"
    body, _ = serialize_blocks(note_blocks(row))
    title = (row.title or "Untitled note").strip() or "Untitled note"
    write_release_pdf(
        title=title,
        branch="",
        sha="",
        body=body or "Empty note.",
        dest=dest,
        date_str=str(row.day or ""),
        audience="",
        heading="Notes",
        branded=False,
    )
    safe = "".join(ch if ch.isalnum() or ch in "._- " else "-" for ch in title).strip(" .-")[:80] or "note"
    return FileResponse(path=dest, media_type="application/pdf", filename=f"{safe}.pdf")

@router.post("/notes", dependencies=[Depends(require(P.CONTENT))])
def create_note(body: NoteBody, db: Session = Depends(get_db)):
    row = DailyNote()
    persist_note_fields(row, day=body.day.isoformat(), title=body.title, body=body.body, learning=body.learning, tags=body.tags, kind=body.kind, blocks=body.blocks)
    db.add(row); db.commit(); db.refresh(row)
    return note_out(row)

@router.put("/notes/{note_id}", dependencies=[Depends(require(P.CONTENT))])
def update_note(note_id: int, body: NoteBody, db: Session = Depends(get_db)):
    row = db.get(DailyNote, note_id)
    if not row: raise HTTPException(404, "Note not found")
    persist_note_fields(row, day=body.day.isoformat(), title=body.title, body=body.body, learning=body.learning, tags=body.tags, kind=body.kind, blocks=body.blocks)
    row.updated_at = datetime.utcnow()
    db.commit(); db.refresh(row)
    return note_out(row)

@router.delete("/notes/{note_id}", dependencies=[Depends(require(P.CONTENT))])
def delete_note(note_id: int, db: Session = Depends(get_db)):
    row = db.get(DailyNote, note_id)
    if not row:
        raise HTTPException(404, "Note not found")
    db.delete(row)
    db.commit()
    return {"ok": True, "id": note_id}

@router.get("/library/documents")
def documents(q: str = "", offset: int = 0, limit: int = PAGE_SIZE, kind: str = "", status: str = "", db: Session = Depends(get_db)):
    query = db.query(LibraryDocument)
    if status in {"to_read", "reading", "completed"}:
        query = query.filter(LibraryDocument.status == status)
    if kind == "prd":
        query = query.filter(has_tag("prd"))
    elif kind in {"pdf", "docx", "md", "txt"}:
        query = query.filter(LibraryDocument.filename.ilike(f"%.{kind}"))
    if q: query = query.filter(or_(LibraryDocument.title.contains(q), LibraryDocument.text.contains(q)))
    return {"total": query.count(), "documents": [document_out(r) for r in query.order_by(LibraryDocument.id.desc()).offset(max(0,offset)).limit(min(100,max(1,limit))).all()]}

@router.post("/library/documents", dependencies=[Depends(require(P.CONTENT))])
def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try: return store_document(db, file.filename or "document", file.file.read(MAX_BYTES + 1))
    except ValueError as exc: raise HTTPException(400, str(exc)) from exc

@router.get("/library/documents/{document_id}")
def document(document_id: int, db: Session = Depends(get_db)):
    row = db.get(LibraryDocument, document_id)
    if not row: raise HTTPException(404, "Document not found")
    return document_out(row, detail=True)

@router.patch("/library/documents/{document_id}", dependencies=[Depends(require(P.CONTENT))])
def patch_document(document_id: int, body: DocumentBody, db: Session = Depends(get_db)):
    row = db.get(LibraryDocument, document_id)
    if not row: raise HTTPException(404, "Document not found")
    for key, value in body.model_dump(exclude_none=True).items(): setattr(row,key,value)
    db.commit(); db.refresh(row)
    return document_out(row)

@router.get("/library/documents/{document_id}/file")
def document_file(document_id: int, db: Session = Depends(get_db)):
    row = db.get(LibraryDocument, document_id)
    if not row: raise HTTPException(404, "Document not found")
    path = (LIBRARY_DIR / row.file_id).resolve()
    if path.parent != LIBRARY_DIR.resolve() or not path.is_file(): raise HTTPException(404, "File is unavailable")
    return FileResponse(path, media_type=row.media_type, filename=row.filename, content_disposition_type="inline" if row.media_type == "application/pdf" else "attachment")
