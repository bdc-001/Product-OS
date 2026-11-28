"""Sales content library and product knowledge API (docs/sales-deal-desk-plan.md, phase 5).

Mounted like the Sales router (`require_sales` + the `sales.opportunities` module gate). Members browse, upload and
download; approving a file for customers, deleting files and folders, and managing the Drive sources need
`sales.admin`. Downloads are private (`no-store`), sent as attachments with a customer-safe name, never rendered.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.connections import store
from app.database import get_db
from app.models import SalesAsset, SalesDeal, SalesFolder, SalesKnowledgeFile, SalesKnowledgeRoot
from app.permissions import P, require
from app.services import jobs, sales_knowledge, sales_library as lib

router = APIRouter(prefix="/sales", tags=["sales"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _today() -> str:
    from app.services.sales_outreach import today_str

    return today_str()


def asset_out(a: SalesAsset, today: str, extra: dict | None = None) -> dict:
    return {"id": a.id, "folder_id": a.folder_id, "deal_id": a.deal_id, "title": a.title, "description": a.description,
            "filename": a.filename, "file_type": a.file_type, "size": a.size, "source": a.source, "status": a.status,
            "sharing": a.sharing, "review_date": a.review_date, "version": a.version, "approved_at": _iso(a.approved_at),
            "created_at": _iso(a.created_at), "updated_at": _iso(a.updated_at), "shareable_problem": lib.eligible(a, today),
            "deal_name": "", "uploaded_by": "", **(extra or {})}


def assets_out(db: Session, rows: list[SalesAsset], today: str) -> list[dict]:
    """File rows with the deal they belong to (through their folder) and who added them, read in two queries."""
    from app.models import User

    deal_ids = {a.deal_id for a in rows if a.deal_id}
    user_ids = {a.created_by_user_id for a in rows if a.created_by_user_id}
    deals = {d.id: d for d in db.query(SalesDeal).filter(SalesDeal.id.in_(deal_ids)).all()} if deal_ids else {}
    users = dict(db.query(User.id, User.name).filter(User.id.in_(user_ids)).all()) if user_ids else {}
    out = []
    for a in rows:
        deal = deals.get(a.deal_id) if a.deal_id else None
        out.append(asset_out(a, today, {"deal_name": (deal.name or deal.company) if deal else "",
                                        "uploaded_by": users.get(a.created_by_user_id) or ""}))
    return out


SORTS = {"updated": SalesAsset.updated_at.desc(), "created": SalesAsset.created_at.desc(), "name": func.lower(SalesAsset.title)}


def folder_out(f: SalesFolder, counts: dict[int, int] | None = None) -> dict:
    return {"id": f.id, "name": f.name, "kind": f.kind, "parent_id": f.parent_id, "deal_id": f.deal_id,
            "files": (counts or {}).get(f.id, 0)}


def _folder(db: Session, folder_id: int) -> SalesFolder:
    row = db.get(SalesFolder, folder_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Folder not found.")
    return row


def _asset(db: Session, asset_id: int) -> SalesAsset:
    row = db.get(SalesAsset, asset_id)
    if row is None:
        raise HTTPException(status_code=404, detail="File not found.")
    return row


# Browsing


@router.get("/library")
def library(folder_id: int = 0, q: str = "", sort: str = "updated", page: Page = Depends(), db: Session = Depends(get_db)):
    """The root (Shared sales content, then deal and custom folders), or one folder's subfolders and files. `q`
    searches folder names and file titles and names everywhere. Files are sorted by `sort`: updated (newest first,
    the default), created (newest first) or name."""
    if sort not in SORTS:
        raise HTTPException(status_code=422, detail="Sort by name, updated or created.")
    order = (SORTS[sort], SalesAsset.id.desc())
    today = _today()
    lib.shared_folder(db)
    db.commit()
    counts = dict(db.query(SalesAsset.folder_id, func.count(SalesAsset.id)).group_by(SalesAsset.folder_id).all())
    if q.strip():
        pattern = f"%{q.strip().lower()[:100]}%"
        rows, next_offset = fetch(db.query(SalesAsset).filter(or_(func.lower(SalesAsset.title).like(pattern), func.lower(SalesAsset.filename).like(pattern)))
                                  .order_by(*order), page)
        folders = (db.query(SalesFolder).filter(func.lower(SalesFolder.name).like(pattern)).order_by(SalesFolder.name).limit(50).all()
                   if not page.offset else [])  # matching folders come with the first page only
        return {"folder": None, "path": [], "folders": [folder_out(f, counts) for f in folders], "files": assets_out(db, rows, today),
                "next_offset": next_offset}
    if not folder_id:
        folders, next_offset = fetch(db.query(SalesFolder).filter(SalesFolder.parent_id.is_(None))
                                     .order_by((SalesFolder.kind != "shared"), (SalesFolder.kind != "deal"), SalesFolder.name), page)
        return {"folder": None, "path": [], "folders": [folder_out(f, counts) for f in folders], "files": [], "next_offset": next_offset}
    folder = _folder(db, folder_id)
    children = db.query(SalesFolder).filter(SalesFolder.parent_id == folder.id).order_by(SalesFolder.name).all()
    rows, next_offset = fetch(db.query(SalesAsset).filter(SalesAsset.folder_id == folder.id).order_by(*order), page)
    return {"folder": folder_out(folder, counts), "path": lib.path(db, folder), "folders": [folder_out(f, counts) for f in children],
            "files": assets_out(db, rows, today), "next_offset": next_offset}


@router.get("/deals/{deal_id}/library")
def deal_library(deal_id: int, db: Session = Depends(get_db)):
    """The deal's folder (made on first use) and the files a step of this deal may attach (deal + shared)."""
    deal = db.get(SalesDeal, deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    from app.models import SalesTask

    folder = lib.deal_folder(db, deal)
    db.commit()
    attached = {a for (ids,) in db.query(SalesTask.attachments).filter(SalesTask.deal_id == deal.id).all() for a in (ids or [])}
    today = _today()
    return {"folder": folder_out(folder), "files": assets_out(db, lib.attachable(db, deal, sorted(attached)), today)}


# Folders


class FolderBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: int | None = None


@router.post("/library/folders", dependencies=[Depends(require(P.SALES))])
def create_folder(body: FolderBody, db: Session = Depends(get_db)):
    try:
        folder = lib.create_folder(db, body.name, body.parent_id)
    except lib.LibraryRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return folder_out(folder)


@router.delete("/library/folders/{folder_id}", dependencies=[Depends(require(P.SALES_ADMIN))])
def delete_folder(folder_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    folder = _folder(db, folder_id)
    if folder.kind == "shared" or (folder.kind == "deal" and folder.deal_id is not None):
        raise HTTPException(status_code=409, detail="Shared sales content and the folder of a current deal cannot be deleted.")
    ids, frontier = {folder.id}, [folder.id]
    while frontier:
        frontier = [f for (f,) in db.query(SalesFolder.id).filter(SalesFolder.parent_id.in_(frontier)).all()]
        ids.update(frontier)
    if db.query(SalesAsset.id).filter(SalesAsset.folder_id.in_(ids)).first():
        raise HTTPException(status_code=409, detail="Move or delete the files inside first.")
    db.delete(folder)
    store.audit(db, "sales.folder_deleted", folder.name, {}, principal.email)
    db.commit()
    return {"deleted": True}


# Files


@router.post("/library/folders/{folder_id}/files", dependencies=[Depends(require(P.SALES))])
def upload(folder_id: int, file: UploadFile = File(...), title: str = Form(""), description: str = Form(""), db: Session = Depends(get_db)):
    folder = _folder(db, folder_id)
    data = file.file.read(lib.MAX_BYTES + 1)
    try:
        asset = lib.add_file(db, folder, file.filename or "file", data, title=title.strip(), description=description.strip())
    except lib.LibraryRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return asset_out(asset, _today())


class AssetPatch(BaseModel):
    version: int  # the file's version the editor saw (409 when someone replaced it meanwhile)
    title: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    folder_id: int | None = None
    status: str | None = None
    sharing: str | None = None
    review_date: str | None = None


@router.patch("/library/files/{asset_id}", dependencies=[Depends(require(P.SALES))])
def update_asset(asset_id: int, body: AssetPatch, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    from app.permissions import allowed

    asset = _asset(db, asset_id)
    values = body.model_dump(exclude_none=True)
    if values.pop("version") != asset.version:
        raise HTTPException(status_code=409, detail="This file was replaced since you opened it. Reload, check it, then try again.")
    sharing_change = {k: values.get(k) for k in ("status", "sharing", "review_date") if k in values}
    if sharing_change and not allowed(principal.role, P.SALES_ADMIN):
        raise HTTPException(status_code=403, detail="Only an admin approves files for customers.")
    is_admin = allowed(principal.role, P.SALES_ADMIN)
    content_change = any(k in values and values[k] != getattr(asset, k) for k in ("title", "description", "folder_id"))
    if content_change and asset.status == "approved" and not is_admin:
        # What customers see changed (its name, its text, or where it may be used): an admin approves it again.
        asset.status, asset.approved_by_user_id, asset.approved_at = "draft", None, None
    if "title" in values:
        if not values["title"].strip():
            raise HTTPException(status_code=422, detail="Give the file a title.")
        asset.title = values["title"].strip()
    if "description" in values:
        asset.description = values["description"]
    if "folder_id" in values:
        target = _folder(db, values["folder_id"])
        asset.folder_id, asset.deal_id = target.id, target.deal_id
    try:
        if sharing_change:
            lib.set_sharing(asset, status=sharing_change.get("status"), sharing=sharing_change.get("sharing"),
                            review_date=sharing_change.get("review_date"), user_id=principal.user_id, today=_today())
            store.audit(db, "sales.asset_sharing", asset.title, sharing_change, principal.email)
    except lib.LibraryRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    asset.updated_at = datetime.utcnow()
    db.commit()
    return asset_out(asset, _today())


@router.post("/library/files/{asset_id}/replace", dependencies=[Depends(require(P.SALES))])
def replace(asset_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    asset = _asset(db, asset_id)
    try:
        lib.replace_file(db, asset, file.filename or asset.filename, file.file.read(lib.MAX_BYTES + 1))
    except lib.LibraryRefused as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return asset_out(asset, _today())


@router.delete("/library/files/{asset_id}", dependencies=[Depends(require(P.SALES_ADMIN))])
def delete_asset(asset_id: int, version: int = Body(..., embed=True), confirmation: str = Body("", embed=True),
                 title: str = Body("", embed=True), principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    asset = _asset(db, asset_id)
    if version != asset.version:
        raise HTTPException(status_code=409, detail="This file was replaced since you opened it. Reload, check it, then try again.")
    if confirmation != "DELETE":
        raise HTTPException(status_code=422, detail="Type DELETE to confirm.")
    if title.strip() != asset.title.strip():
        raise HTTPException(status_code=422, detail="Type the file's exact title, to be sure it is the right file.")
    title = asset.title
    try:
        lib.delete_file(db, asset)
    except lib.LibraryRefused as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.audit(db, "sales.asset_deleted", title, {}, principal.email)
    db.commit()
    return {"deleted": True}


MEDIA = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "txt": "text/plain", "md": "text/markdown"}


@router.get("/library/files/{asset_id}/download")
def download(asset_id: int, db: Session = Depends(get_db)):
    from app.storage import from_stored

    asset = _asset(db, asset_id)
    path = from_stored(asset.path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="The file is no longer on the server.")
    deal = db.get(SalesDeal, asset.deal_id) if asset.deal_id else None
    return FileResponse(path, filename=lib.download_name(asset, deal), media_type=MEDIA.get(asset.file_type, "application/octet-stream"),
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox", "Cache-Control": "private, no-store"})


# Product knowledge (Drive)


class RootBody(BaseModel):
    link: str = Field(min_length=10, max_length=500)
    category: str = "other"


def _root_out(r: SalesKnowledgeRoot, counts: dict[int, dict[str, int]]) -> dict:
    return {"id": r.id, "drive_id": r.drive_id, "name": r.name, "category": r.category, "status": r.status, "error": r.error,
            "last_crawl_at": _iso(r.last_crawl_at), "files": counts.get(r.id, {})}


@router.get("/knowledge")
def knowledge(db: Session = Depends(get_db)):
    from app.models import Run
    from app.services.google_auth import service_email

    counts: dict[int, dict[str, int]] = {}
    for root_id, file_status, n in (db.query(SalesKnowledgeFile.root_id, SalesKnowledgeFile.status, func.count(SalesKnowledgeFile.id))
                                    .group_by(SalesKnowledgeFile.root_id, SalesKnowledgeFile.status).all()):
        counts.setdefault(root_id, {})[file_status] = int(n)
    problems = (db.query(SalesKnowledgeFile).filter(SalesKnowledgeFile.status.in_(("failed", "unsupported", "too_large")))
                .order_by(SalesKnowledgeFile.updated_at.desc()).limit(50).all())
    run = db.query(Run).filter(Run.kind == "sales-knowledge").order_by(Run.id.desc()).first()
    return {**sales_knowledge.status(db), "service_account": service_email("") if sales_knowledge.configured() else "",
            "categories": list(sales_knowledge.CATEGORIES),
            "roots": [_root_out(r, counts) for r in db.query(SalesKnowledgeRoot).order_by(SalesKnowledgeRoot.id).all()],
            "problems": [{"id": f.id, "name": f.name, "folder_path": f.folder_path, "status": f.status, "error": f.error, "url": f.url}
                         for f in problems],
            "run": jobs.job_out(run)}


@router.post("/knowledge/roots", dependencies=[Depends(require(P.SALES_ADMIN))])
def add_root(body: RootBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    try:
        root = sales_knowledge.add_root(db, body.link, body.category)
    except sales_knowledge.KnowledgeError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.audit(db, "sales.knowledge_root_added", root.name, {}, principal.email)
    db.commit()
    return _root_out(root, {})


@router.delete("/knowledge/roots/{root_id}", dependencies=[Depends(require(P.SALES_ADMIN))])
def remove_root(root_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    root = db.get(SalesKnowledgeRoot, root_id)
    if root is None:
        raise HTTPException(status_code=404, detail="Source not found.")
    if jobs.active_run(db, "sales-knowledge") is not None:
        raise HTTPException(status_code=409, detail="Product sources are being refreshed. Try again when it finishes.")
    db.delete(root)  # its files and passages go with it
    store.audit(db, "sales.knowledge_root_removed", root.name, {}, principal.email)
    db.commit()
    return {"deleted": True}


@router.post("/knowledge/refresh", dependencies=[Depends(require(P.SALES_ADMIN))])
def refresh(db: Session = Depends(get_db)):
    if not db.query(SalesKnowledgeRoot.id).first():
        raise HTTPException(status_code=409, detail="Add a Drive folder or file first.")
    return {"run": jobs.job_out(jobs.enqueue(db, "sales-knowledge", task="sales-knowledge"))}
