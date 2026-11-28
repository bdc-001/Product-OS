"""The workspace's brand files (AC-4640): logos and the optional example pages.

Everything here belongs to one workspace and is set in Settings by its admins and owners. Nothing is shipped
in code: a workspace without uploads gets a generated wordmark, and design follows its Design system alone.

- Logos (`logo-dark`, `logo-light`, `mark`, `wordmark`): one file each, in `brand/<kind>.<ext>`.
- Example pages (`reference-brief`): up to MAX_REFERENCES images in `brand/references/brief/`. The AI matches their
  layout and craft, never their words. Films take no references: they are designed from the design system alone.
- Templates (AC-4629): one cover image (`template-cover`, the first page of A4 documents) and one page image
  (`template-page`, the later pages: a letterhead) in `brand/references/<cover|page>/`. They are page backgrounds,
  never shown to the AI.
- Fonts (`font`): the workspace's own font files, see services/brand_fonts.py.

Each file is tracked in `brand_files` (size, type, uploader, time), so caps and storage totals see it.
"""

from __future__ import annotations

import io
import re
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import BrandFile
from app.storage import workspace_path, workspace_root

LOGO_KINDS = ("logo-dark", "logo-light", "mark", "wordmark", "icon")
REFERENCE_KINDS = {"reference-brief": "brief", "template-cover": "cover", "template-page": "page"}
TEMPLATE_KINDS = ("template-cover", "template-page")
# Kinds that hold one file: a new upload replaces the old one.
SINGLE_KINDS = frozenset(TEMPLATE_KINDS)
MAX_REFERENCES = 6
MAX_REFERENCE_BYTES = 5 * 1024 * 1024
MAX_REFERENCE_PIXELS = 6000 * 6000
IMAGE_MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class BrandFileRejected(ValueError):
    """The upload cannot be kept; the message says why."""


def _relative(path: Path) -> str:
    return str(path.relative_to(workspace_root()))


def absolute(row: BrandFile) -> Path:
    return workspace_root() / row.path


def record_logo(db: Session, kind: str, path: Path, *, mime: str, user_id: int | None, name: str = "") -> BrandFile:
    """Track an uploaded logo (one per kind: the previous row goes)."""
    db.query(BrandFile).filter(BrandFile.kind == kind).delete(synchronize_session=False)
    row = BrandFile(kind=kind, name=(name or path.name)[:200], path=_relative(path), size=path.stat().st_size,
                    mime=mime, position=0, uploaded_by_user_id=user_id, uploaded_at=datetime.utcnow())
    db.add(row)
    return row


def forget_logo(db: Session, kind: str) -> None:
    db.query(BrandFile).filter(BrandFile.kind == kind).delete(synchronize_session=False)


def references(db: Session, kind: str) -> list[BrandFile]:
    """The workspace's example pages, in their order; only files that still exist."""
    if kind not in REFERENCE_KINDS:
        return []
    rows = db.query(BrandFile).filter(BrandFile.kind == kind).order_by(BrandFile.position, BrandFile.id).all()
    return [row for row in rows if absolute(row).is_file()]


def _image(data: bytes) -> str:
    """The MIME type of a real PNG, JPEG or WebP image (checked by decoding it), else BrandFileRejected."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as probe:
            kind = probe.format
            width, height = probe.size
            probe.verify()
    except Exception as exc:
        raise BrandFileRejected("Upload a PNG, JPEG or WebP image.") from exc
    if kind not in IMAGE_MIME:
        raise BrandFileRejected("Upload a PNG, JPEG or WebP image.")
    if width * height > MAX_REFERENCE_PIXELS:
        raise BrandFileRejected("The image is too large. Keep it under 6000 × 6000 pixels.")
    return IMAGE_MIME[kind]


def add_reference(db: Session, kind: str, data: bytes, *, name: str, user_id: int | None) -> BrandFile:
    """Keep one example page or film reference (capped, images only). The caller commits."""
    if kind not in REFERENCE_KINDS:
        raise BrandFileRejected("Unknown reference kind.")
    if not data:
        raise BrandFileRejected("The file is empty.")
    if len(data) > MAX_REFERENCE_BYTES:
        raise BrandFileRejected("Keep each image under 5 MB.")
    if kind in SINGLE_KINDS:
        for old in references(db, kind):
            remove_reference(db, old.id)
    elif len(references(db, kind)) >= MAX_REFERENCES:
        raise BrandFileRejected(f"Keep at most {MAX_REFERENCES} images here. Remove one first.")
    mime = _image(data)
    folder = workspace_path("brand", "references", REFERENCE_KINDS[kind])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{EXT[mime]}"
    path.write_bytes(data)
    position = (db.query(BrandFile.position).filter(BrandFile.kind == kind).order_by(BrandFile.position.desc()).limit(1).scalar() or 0) + 1
    clean = re.sub(r"[^\w.\- ]+", "", Path(name or "").name)[:200] or path.name
    row = BrandFile(kind=kind, name=clean, path=_relative(path), size=len(data), mime=mime, position=position,
                    uploaded_by_user_id=user_id, uploaded_at=datetime.utcnow())
    db.add(row)
    db.flush()
    return row


def remove_reference(db: Session, file_id: int) -> bool:
    row = db.get(BrandFile, file_id)
    if row is None or row.kind not in REFERENCE_KINDS:
        return False
    absolute(row).unlink(missing_ok=True)
    db.delete(row)
    return True


def reference_out(row: BrandFile) -> dict:
    return {"id": row.id, "kind": row.kind, "name": row.name, "size": row.size, "mime": row.mime,
            "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at else None}


def reference_paths(kind: str) -> list[tuple[str, Path]]:
    """(name, path) of the active workspace's example pages, in order (for the AI steps,
    which run outside a request session)."""
    from app import context
    from app.database import SessionLocal

    if context.current() is None:
        return []
    db = SessionLocal()
    try:
        return [(row.name, absolute(row)) for row in references(db, kind)]
    finally:
        db.close()


def template_data_uris() -> dict[str, str]:
    """{"template-cover"|"template-page": data URI} of the active workspace's page templates (AC-4629)."""
    import base64

    out = {}
    for kind in TEMPLATE_KINDS:
        paths = reference_paths(kind)
        if paths:
            _, path = paths[0]
            mime = IMAGE_MIME.get({".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}.get(path.suffix.lower(), ""), "image/png")
            out[kind] = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return out
