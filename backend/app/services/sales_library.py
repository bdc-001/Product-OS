"""The Sales content library (docs/sales-deal-desk-plan.md, phase 5): folders and files the team shares with customers.

- Folders: "Shared sales content" (one per workspace), one folder per deal (made the first time it is used, named
  after the deal; it keeps its files when the deal is deleted), and custom folders anywhere below them. Files always
  live inside a folder; the root only lists folders.
- Files: uploads (PDF, Word, text and Markdown up to 10 MB, checked by their bytes) and files Loop generated
  (collateral PDFs a plan proposed, `source = generated`, `origin_ref` makes a second generation return the first).
  Originals are kept under `sales/library/<asset id>/`.
- Sharing: a file starts `draft` + `internal`. Only an `approved`, `external` file whose review date is today or later
  is eligible to be attached to a customer step (`eligible`); anything else fails the step's check. Approving is
  `sales.admin` work; editing a file's text or replacing it takes the approval back.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import SalesAsset, SalesDeal, SalesFolder

MB = 1024 * 1024
MAX_BYTES = 10 * MB
TYPES = ("pdf", "docx", "txt", "md")
SHARED_NAME = "Shared sales content"
MAX_DEPTH = 6


class LibraryRefused(ValueError):
    """The change is not allowed; the message says why."""


# Folders


def _get_or_create(db: Session, find, make) -> SalesFolder:
    """The folder, made once: a concurrent maker loses the unique index race and reads the winner's folder."""
    from sqlalchemy.exc import IntegrityError

    folder = find()
    if folder is not None:
        return folder
    try:
        with db.begin_nested():
            folder = make()
            db.add(folder)
            db.flush()
        return folder
    except IntegrityError:
        return find()


def shared_folder(db: Session) -> SalesFolder:
    return _get_or_create(db, lambda: db.query(SalesFolder).filter(SalesFolder.kind == "shared").first(),
                          lambda: SalesFolder(name=SHARED_NAME, kind="shared"))


def deal_folder(db: Session, deal: SalesDeal) -> SalesFolder:
    return _get_or_create(db, lambda: db.query(SalesFolder).filter(SalesFolder.kind == "deal", SalesFolder.deal_id == deal.id).first(),
                          lambda: SalesFolder(name=f"{deal.company} · {deal.use_case or deal.name}"[:200], kind="deal", deal_id=deal.id))


def subtree(db: Session, folder_id: int) -> set[int]:
    """The folder and every folder below it."""
    ids, frontier = {folder_id}, [folder_id]
    for _ in range(MAX_DEPTH + 1):
        frontier = [f for (f,) in db.query(SalesFolder.id).filter(SalesFolder.parent_id.in_(frontier)).all()] if frontier else []
        ids.update(frontier)
    return ids


def attachable(db: Session, deal: SalesDeal, also: list[int] | None = None, limit: int = 200):
    """Files a step of this deal may name: the deal's own and everything under Shared sales content, plus `also`
    (files its steps already attach, wherever they are)."""
    from sqlalchemy import or_

    shared = subtree(db, shared_folder(db).id)
    rows = (db.query(SalesAsset).filter(or_(SalesAsset.deal_id == deal.id, SalesAsset.folder_id.in_(shared)))
            .order_by((SalesAsset.status != "approved"), SalesAsset.updated_at.desc()).limit(limit).all())
    known = {a.id for a in rows}
    extra = [a for a in also or [] if a not in known]
    if extra:
        rows += db.query(SalesAsset).filter(SalesAsset.id.in_(extra)).all()
    return rows


# Files on disk change only once the database change is saved (a rolled-back request leaves nothing behind).


def _after(db: Session, on_commit, on_rollback=None) -> None:
    from sqlalchemy import event

    def committed(_session):
        if event.contains(db, "after_soft_rollback", rolled_back):
            event.remove(db, "after_soft_rollback", rolled_back)
        on_commit()

    def rolled_back(_session, _previous):
        if event.contains(db, "after_commit", committed):
            event.remove(db, "after_commit", committed)
        if on_rollback:
            on_rollback()

    event.listen(db, "after_commit", committed, once=True)
    event.listen(db, "after_soft_rollback", rolled_back, once=True)


def depth(db: Session, folder: SalesFolder) -> int:
    n, current = 0, folder
    while current.parent_id is not None and n <= MAX_DEPTH + 1:
        current = db.get(SalesFolder, current.parent_id)
        n += 1
    return n


def create_folder(db: Session, name: str, parent_id: int | None) -> SalesFolder:
    name = " ".join((name or "").split())[:200]
    if not name:
        raise LibraryRefused("Give the folder a name.")
    parent = None
    if parent_id is not None:
        parent = db.get(SalesFolder, parent_id)
        if parent is None:
            raise LibraryRefused("The parent folder no longer exists.")
        if depth(db, parent) >= MAX_DEPTH:
            raise LibraryRefused(f"Folders go at most {MAX_DEPTH} levels deep.")
    clash = db.query(SalesFolder.id).filter(SalesFolder.parent_id.is_(parent_id) if parent_id is None else SalesFolder.parent_id == parent_id,
                                            SalesFolder.name == name).first()
    if clash:
        raise LibraryRefused("A folder with this name is already here.")
    folder = SalesFolder(name=name, kind="custom", parent_id=parent_id, deal_id=parent.deal_id if parent else None)
    db.add(folder)
    db.flush()
    return folder


def path(db: Session, folder: SalesFolder) -> list[dict]:
    out, current, n = [], folder, 0
    while current is not None and n <= MAX_DEPTH + 1:
        out.append({"id": current.id, "name": current.name})
        current = db.get(SalesFolder, current.parent_id) if current.parent_id else None
        n += 1
    return list(reversed(out))


# Files


def file_type(filename: str) -> str:
    return Path(filename or "").suffix.lower().lstrip(".")


def check(filename: str, data: bytes) -> str:
    from app.services.sales_uploads import _looks_like

    kind = file_type(filename)
    if kind not in TYPES:
        raise LibraryRefused("Add a PDF, Word (.docx), text or Markdown file.")
    if not data:
        raise LibraryRefused("The file is empty.")
    if len(data) > MAX_BYTES:
        raise LibraryRefused("The file is too large: at most 10 MB.")
    if not _looks_like(kind, data):
        raise LibraryRefused(f"The file's content is not a {kind.upper()} file.")
    return kind


def _store(db: Session, asset: SalesAsset, filename: str, data: bytes) -> None:
    """Write the new file next to the old one; the old one goes after commit, the new one after a rollback."""
    import uuid

    from app.storage import to_stored, workspace_path

    folder = workspace_path("sales", "library", str(asset.id))
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\- ]+", "_", Path(filename or "file").name).strip(" .") or "file"
    target = folder / f"{uuid.uuid4().hex[:8]}-{safe[:110]}"
    target.write_bytes(data)
    asset.path = to_stored(target)

    def keep_only_new():
        for old in folder.iterdir():
            if old.is_file() and old != target:
                old.unlink(missing_ok=True)

    _after(db, keep_only_new, lambda: target.unlink(missing_ok=True))


def add_file(db: Session, folder: SalesFolder, filename: str, data: bytes, *, title: str = "", description: str = "",
             source: str = "upload", origin_ref: str | None = None) -> SalesAsset:
    """Keep a file in a folder (draft, internal). With `origin_ref`, an existing file of that origin is returned."""
    if origin_ref:
        existing = db.query(SalesAsset).filter(SalesAsset.origin_ref == origin_ref).first()
        if existing is not None:
            return existing
    kind = check(filename, data)
    if origin_ref:  # two makers at once: the unique origin keeps one file
        from sqlalchemy.exc import IntegrityError

        try:
            with db.begin_nested():
                asset = SalesAsset(folder_id=folder.id, deal_id=folder.deal_id, title=(title or Path(filename).stem)[:300],
                                   description=description[:4000], filename=Path(filename).name[:255], file_type=kind, size=len(data),
                                   sha256=hashlib.sha256(data).hexdigest(), source=source, origin_ref=origin_ref, status="draft",
                                   sharing="internal", review_date="", version=1)
                db.add(asset)
                db.flush()
        except IntegrityError:
            return db.query(SalesAsset).filter(SalesAsset.origin_ref == origin_ref).one()
        _store(db, asset, filename, data)
        return asset
    asset = SalesAsset(folder_id=folder.id, deal_id=folder.deal_id, title=(title or Path(filename).stem)[:300],
                       description=description[:4000], filename=Path(filename).name[:255], file_type=kind, size=len(data),
                       sha256=hashlib.sha256(data).hexdigest(), source=source, origin_ref=origin_ref, status="draft",
                       sharing="internal", review_date="", version=1)
    db.add(asset)
    db.flush()
    _store(db, asset, filename, data)
    return asset


def replace_file(db: Session, asset: SalesAsset, filename: str, data: bytes) -> SalesAsset:
    kind = check(filename, data)
    if kind != asset.file_type and file_type(asset.filename) != kind:
        asset.file_type = kind
    _store(db, asset, filename, data)
    asset.filename, asset.size, asset.sha256 = Path(filename).name[:255], len(data), hashlib.sha256(data).hexdigest()
    asset.version = int(asset.version or 1) + 1
    asset.status, asset.approved_by_user_id, asset.approved_at = "draft", None, None  # a new file needs a new approval
    asset.updated_at = datetime.utcnow()
    return asset


def set_sharing(asset: SalesAsset, *, status: str | None, sharing: str | None, review_date: str | None, user_id: int | None,
                today: str) -> SalesAsset:
    if status is not None:
        if status not in ("draft", "approved"):
            raise LibraryRefused("Status is draft or approved.")
        if status == "approved" and asset.status != "approved":
            asset.approved_by_user_id, asset.approved_at = user_id, datetime.utcnow()
        asset.status = status
    if sharing is not None:
        if sharing not in ("internal", "external"):
            raise LibraryRefused("Sharing is internal or external.")
        asset.sharing = sharing
    if review_date is not None:
        if review_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", review_date):
            raise LibraryRefused("Use a date like 2027-03-31.")
        asset.review_date = review_date
    if asset.sharing == "external" and asset.status == "approved" and (not asset.review_date or asset.review_date < today):
        raise LibraryRefused("A file shared with customers needs a review date from today on.")
    asset.updated_at = datetime.utcnow()
    return asset


def eligible(asset: SalesAsset | None, today: str) -> str:
    """Why this file cannot go to a customer now ("" when it can)."""
    from app.storage import from_stored

    if asset is None:
        return "The attached file no longer exists."
    if asset.status != "approved":
        return f"“{asset.title}” is not approved for sharing."
    if asset.sharing != "external":
        return f"“{asset.title}” is internal only."
    if not asset.review_date or asset.review_date < today:
        return f"“{asset.title}” is past its review date."
    stored = from_stored(asset.path)
    if stored is None or not stored.is_file():
        return f"“{asset.title}” is missing on the server."
    return ""


def download_name(asset: SalesAsset, deal: SalesDeal | None) -> str:
    """A customer-safe file name: company, the deal's use case, title (never internal ids or paths)."""
    parts = [(deal.company or "").strip(), (deal.use_case or "").strip()] if deal else []
    base = " - ".join(p for p in [*parts, asset.title.strip()] if p)
    safe = re.sub(r"[^\w.\- ]+", "", base, flags=re.UNICODE).strip() or "document"
    return f"{safe[:120]}.{asset.file_type}"


def delete_file(db: Session, asset: SalesAsset) -> None:
    import shutil

    from app.models import SalesTask
    from app.storage import workspace_path

    open_steps = db.query(SalesTask.id, SalesTask.attachments).filter(SalesTask.status.in_(("open", "reviewed", "held")))
    used = [task_id for task_id, attachments in open_steps.yield_per(500) if asset.id in (attachments or [])]
    if used:
        raise LibraryRefused("An open step attaches this file. Remove it from the step first.")
    folder = workspace_path("sales", "library", str(asset.id))
    db.delete(asset)
    db.flush()
    _after(db, lambda: shutil.rmtree(folder, ignore_errors=True))
