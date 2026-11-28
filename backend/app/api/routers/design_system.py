"""Settings → Content design: the marketing collaterals' design system (services/collateral_design.py).

Read by everyone signed in; changed by owners, admins and Launches managers (`brand.manage`). Creating with AI
returns a draft filled from an uploaded brand guide; nothing is saved until the page saves it.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app.clients.llm import require_ai_models
from app.auth import Principal
from app.connections import store
from app.database import get_db
from app.errors import error_detail
from app.permissions import P, allowed, require
from app.auth import current_principal
from app.services import collateral_design as design

from sqlalchemy.orm import Session

router = APIRouter(prefix="/design-system", tags=["design-system"])


class SaveBody(BaseModel):
    system: dict
    brand_book: dict | None = None
    brand_book_meta: dict | None = None
    # "ai" when the fields came from a brand guide (kept until someone edits them by hand), else "custom".
    source: str = "custom"
    file_name: str = ""


class PreviewBody(BaseModel):
    system: dict | None = None
    # AC-4629: which sample to show: an A4 one-pager, a social post (carousel slide) or a 16:9 slide.
    kind: str = "onepager"


class GoogleFontBody(BaseModel):
    family: str


def _validated(raw: dict) -> design.DesignSystem:
    try:
        system = design.DesignSystem.model_validate(raw)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=error_detail(exc, 600)) from exc
    from app.services.brand_fonts import workspace_fonts

    own = workspace_fonts()
    for font in (system.typography.display, system.typography.body):
        if font not in design.FONTS and font not in own:
            raise HTTPException(status_code=422, detail="That font is not in this workspace any more. Choose another font.")
    return system


@router.get("")
def view(principal: Principal = Depends(current_principal)):
    return {**design.out(), "can_edit": allowed(principal.role, P.BRAND)}


@router.put("")
def save(body: SaveBody, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    system = _validated(body.system)
    source = body.source if body.source in ("ai", "custom") else "custom"
    try:
        # brand_book left out keeps the saved one; null removes it; an object replaces it
        book = body.brand_book if "brand_book" in body.model_fields_set else design.KEEP
        design.save(db, system, source=source, actor=principal.email, file_name=body.file_name, brand_book=book,
                    brand_book_meta=body.brand_book_meta)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_detail(exc, 600)) from exc
    store.audit(db, "design_system.saved", system.name, {"source": source}, principal.email)
    db.commit()
    return {**design.out(), "can_edit": True}


@router.post("/reset")
def reset(principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    design.reset(db, actor=principal.email)
    store.audit(db, "design_system.reset", "", {}, principal.email)
    db.commit()
    return {**design.out(), "can_edit": True}


@router.post("/import", dependencies=[Depends(require(P.BRAND)), Depends(require_ai_models)])  # permission first, then AI
async def import_inputs(files: list[UploadFile] = File(default=[]), url: str = Form(""), notes: str = Form(""),
                        principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    """Create with AI: build a full design system and brand book from a brand guide PDF, images, a website and notes,
    plus the workspace's own brand files (uploaded logos and example pages). Returns a draft (not saved): what the
    inputs state is marked "guide", everything else "inferred"."""
    from fastapi.concurrency import run_in_threadpool

    from app.services import brand_book

    if len(files) > brand_book.MAX_FILES:
        raise HTTPException(status_code=422, detail=f"Upload at most {brand_book.MAX_FILES} files.")
    read = []
    for f in files:
        data = await f.read(max(design.MAX_PDF_BYTES, brand_book.MAX_IMAGE_BYTES) + 1)
        read.append(((f.filename or "file")[:200], data))
    read += brand_book.workspace_inputs(db, room=brand_book.MAX_FILES - len(read))
    try:
        draft = await run_in_threadpool(brand_book.build, read, url[:500], notes[:brand_book.MAX_NOTES])
        draft["brand_book_meta"] = brand_book.stamp(draft["inputs"])
        return draft
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        if "not configured" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Connect an AI model in Settings → Connections (AI models) first, then try again.") from exc
        raise HTTPException(status_code=502, detail="The AI could not build the design system: " + error_detail(exc, 400)) from exc


class RegenerateBody(BaseModel):
    section: str
    instructions: str = ""
    brand_book: dict | None = None
    system: dict | None = None


@router.post("/brand-book/regenerate", dependencies=[Depends(require(P.BRAND)), Depends(require_ai_models)])
async def regenerate(body: RegenerateBody, principal: Principal = Depends(require(P.BRAND))):
    """One section of the brand book written again (or the foundations recomputed). Not saved."""
    from fastapi.concurrency import run_in_threadpool

    from app.services import brand_book

    system = _validated(body.system) if body.system else design.get()
    book = body.brand_book or design.stored().get("brand_book") or {}
    try:
        return await run_in_threadpool(brand_book.regenerate, body.section, system, book, body.instructions[:1000])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The AI could not rewrite this section: " + error_detail(exc, 400)) from exc


@router.post("/preview")
def preview(body: PreviewBody, principal: Principal = Depends(require(P.SELF))):
    """A sample one-pager, social post or slide in the given (draft) or saved design system. The page shows it in a
    sandboxed frame at `width` × `height`."""
    system = _validated(body.system) if body.system else None
    kind = body.kind if body.kind in design.PREVIEW_SIZES else "onepager"
    width, height = design.PREVIEW_SIZES[kind]
    return {"html": design.preview_html(system, kind=kind), "kind": kind, "width": width, "height": height}


# Versions (AC-4629): every save is numbered; outputs record the version they were made with.

@router.get("/versions")
def list_versions(_: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return {"current": design.version(), "versions": design.versions(db)}


@router.post("/versions/{number}/restore")
def restore_version(number: int, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    if design.restore(db, number, actor=principal.email) is None:
        raise HTTPException(status_code=404, detail="No such version")
    store.audit(db, "design_system.restored", f"v{number}", {}, principal.email)
    db.commit()
    return {**design.out(), "can_edit": True}


# Fonts (AC-4629): the workspace's own font files, uploaded or taken from Google Fonts.

def _fonts_out(db: Session) -> dict:
    from app.services import brand_fonts

    return {"fonts": brand_fonts.fonts_out(db), "max": brand_fonts.MAX_FONTS, "max_bytes": brand_fonts.MAX_FONT_BYTES}


@router.get("/fonts")
def list_fonts(_: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _fonts_out(db)


@router.post("/fonts/upload", status_code=201)
async def upload_font(file: UploadFile = File(...), family: str = Form(...), weight: str = Form("400"), style: str = Form("normal"),
                      principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    from app.services import brand_fonts

    data = await file.read(brand_fonts.MAX_FONT_BYTES + 1)  # capped read
    try:
        fid = brand_fonts.add_upload(db, family, data, weight=weight, style=style, user_id=principal.user_id)
    except brand_fonts.FontRejected as exc:
        db.rollback()
        raise HTTPException(status_code=413 if "4 MB" in str(exc) else 422, detail=str(exc)) from exc
    store.audit(db, "brand.font_added", fid, {"source": "upload", "weight": weight, "style": style}, principal.email)
    db.commit()
    return {**_fonts_out(db), "added": fid}


@router.post("/fonts/google", status_code=201)
def add_google_font(body: GoogleFontBody, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    from app.services import brand_fonts

    try:
        fid = brand_fonts.add_google(db, body.family, user_id=principal.user_id)
    except brand_fonts.FontRejected as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Google Fonts could not be reached: " + error_detail(exc, 200)) from exc
    store.audit(db, "brand.font_added", fid, {"source": "google"}, principal.email)
    db.commit()
    return {**_fonts_out(db), "added": fid}


@router.delete("/fonts/{font_id}")
def remove_font(font_id: str, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    from app.services import brand_fonts

    if brand_fonts.in_use(font_id):
        raise HTTPException(status_code=409, detail="The design system uses this font. Choose another font and save first.")
    if not brand_fonts.remove(db, font_id):
        raise HTTPException(status_code=404, detail="No such font")
    store.audit(db, "brand.font_removed", font_id, {}, principal.email)
    db.commit()
    return _fonts_out(db)


@router.get("/export")
def export(format: str = "json", principal: Principal = Depends(current_principal)):
    """The design system as JSON, as CSS variables, or the whole brand book as Markdown documents (a .zip)."""
    from app.services import brand_book

    system, book = design.get(), design.stored().get("brand_book")
    safe = {"X-Content-Type-Options": "nosniff"}
    if format == "css":
        return Response(brand_book.tokens_css(system, book), media_type="text/css",
                        headers={**safe, "Content-Disposition": 'attachment; filename="design-tokens.css"'})
    if format == "markdown":
        return Response(brand_book.export_zip(system, book), media_type="application/zip",
                        headers={**safe, "Content-Disposition": 'attachment; filename="brand-book.zip"'})
    return Response(design.export_json() if not book else json.dumps({"system": system.model_dump(), "brand_book": book}, indent=2),
                    media_type="application/json", headers={**safe, "Content-Disposition": 'attachment; filename="design-system.json"'})


# Example pages (AC-4640): optional images the AI follows for the craft of documents, per workspace. Films take
# no references: they are designed from the design system alone.

REFERENCE_KINDS = ("reference-brief", "template-cover", "template-page")


def _references_out(db: Session) -> dict:
    from app.services import brand_files

    return {"max": brand_files.MAX_REFERENCES, "max_bytes": brand_files.MAX_REFERENCE_BYTES,
            **{kind: [brand_files.reference_out(row) for row in brand_files.references(db, kind)] for kind in REFERENCE_KINDS}}


@router.get("/references")
def list_references(_: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _references_out(db)


@router.post("/references/{kind}", status_code=201)
async def add_reference(kind: str, file: UploadFile = File(...), principal: Principal = Depends(require(P.BRAND)),
                        db: Session = Depends(get_db)):
    from app.services import brand_files

    if kind not in REFERENCE_KINDS:
        raise HTTPException(status_code=404, detail="Unknown reference kind")
    data = await file.read(brand_files.MAX_REFERENCE_BYTES + 1)  # capped read
    try:
        row = brand_files.add_reference(db, kind, data, name=file.filename or "", user_id=principal.user_id)
    except brand_files.BrandFileRejected as exc:
        db.rollback()
        raise HTTPException(status_code=413 if "5 MB" in str(exc) else 422, detail=str(exc)) from exc
    store.audit(db, "brand.reference_added", row.name, {"kind": kind, "bytes": row.size}, principal.email)
    db.commit()
    return _references_out(db)


@router.get("/references/file/{file_id}")
def reference_file(file_id: int, _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse

    from app.models import BrandFile
    from app.services import brand_files

    row = db.get(BrandFile, file_id)
    path = brand_files.absolute(row) if row is not None and row.kind in REFERENCE_KINDS else None
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    headers = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'", "Cache-Control": "no-cache"}
    return FileResponse(path, media_type=row.mime or "application/octet-stream", headers=headers)


@router.delete("/references/{file_id}")
def remove_reference(file_id: int, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    from app.services import brand_files

    if not brand_files.remove_reference(db, file_id):
        raise HTTPException(status_code=404, detail="Not found")
    store.audit(db, "brand.reference_removed", str(file_id), {}, principal.email)
    db.commit()
    return _references_out(db)


# Custom guides: a workspace may keep its own design brief or stylesheet in place of Loop's.

class GuideBody(BaseModel):
    text: str = ""


def _guides_out() -> dict:
    from app.services.brand import GUIDE_FILES, STATIC, guides

    own = guides()
    files = []
    for name, label in GUIDE_FILES.items():
        builtin = STATIC / name
        files.append({"name": name, "label": label, "custom": name in own,
                      "text": own.get(name) or (builtin.read_text(encoding="utf-8") if builtin.is_file() else "")})
    return {"files": files}


@router.get("/guides")
def list_guides(_: Principal = Depends(current_principal)):
    return _guides_out()


@router.put("/guides/{name}")
def save_guide(name: str, body: GuideBody, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    """Save the workspace's own version of one guide; empty text goes back to Loop's built-in file."""
    from app.services.brand import GUIDE_FILES, MAX_GUIDE_CHARS, guides
    from app.workspaces import save_profile

    if name not in GUIDE_FILES:
        raise HTTPException(status_code=404, detail="Unknown guide")
    text = (body.text or "").replace("\x00", "")
    if len(text) > MAX_GUIDE_CHARS:
        raise HTTPException(status_code=413, detail="Keep a guide under 200,000 characters.")
    own = dict(guides())
    if text.strip():
        own[name] = text
    else:
        own.pop(name, None)
    save_profile(db, {"collateral_guides": own}, actor=principal.email)
    store.audit(db, "design_system.guide_saved" if text.strip() else "design_system.guide_reset", name, {}, principal.email)
    db.commit()
    return _guides_out()
