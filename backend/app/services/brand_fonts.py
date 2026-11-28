"""The workspace's own fonts (AC-4629, Settings → Content design → Fonts): uploaded font files or a Google Font.

A font is one family with one file per weight and style, kept in the workspace's `brand/fonts/<slug>/` folder and
tracked in `brand_files` (kind "font", name = the family). Its id is `ws-<slug>`; the design system's display or
body font may be one (`collateral_design.font_spec`). Every rendered page embeds the files as @font-face data, so
PDFs and slides carry them. Google Fonts are downloaded once when added (latin subset, regular and bold), then used
like an upload; Google Docs use the family name directly.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.models import BrandFile
from app.storage import workspace_path, workspace_root

log = logging.getLogger(__name__)

KIND = "font"
MAX_FONTS = 6
MAX_FONT_BYTES = 4 * 1024 * 1024
MAX_FILES_PER_FONT = 4
FAMILY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .&'-]{0,59}$")
# File signatures: what the bytes really are, whatever the name says.
SIGNATURES = {b"wOF2": ("woff2", "font/woff2"), b"wOFF": ("woff", "font/woff"), b"OTTO": ("otf", "font/otf"),
              b"\x00\x01\x00\x00": ("ttf", "font/ttf"), b"true": ("ttf", "font/ttf")}
FORMATS = {"woff2": "woff2", "woff": "woff", "otf": "opentype", "ttf": "truetype"}
STYLES = ("normal", "italic")
GOOGLE_CSS = "https://fonts.googleapis.com/css2?family={family}:ital,wght@0,400;0,700&display=swap"
GOOGLE_CSS_REGULAR = "https://fonts.googleapis.com/css2?family={family}&display=swap"
GOOGLE_FONT_HOST = "fonts.gstatic.com"
# Google serves woff2 to a modern browser; the user agent only picks the format.
BROWSER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


class FontRejected(ValueError):
    """The font cannot be added; the message says why."""


def slug(family: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", family.lower()).strip("-")[:50] or "font"


def font_id(family: str) -> str:
    return f"ws-{slug(family)}"


def _clean_family(family: str) -> str:
    family = " ".join(str(family or "").split())
    if not FAMILY.match(family):
        raise FontRejected("Give the font family a name: letters, numbers, spaces, dots, dashes (up to 60).")
    return family


def sniff(data: bytes) -> tuple[str, str]:
    """(extension, MIME type) from the file's own bytes; refuses anything that is not a font."""
    for magic, kind in SIGNATURES.items():
        if data.startswith(magic):
            return kind
    raise FontRejected("Use a WOFF2, WOFF, TTF or OTF font file.")


def rows(db: Session) -> list[BrandFile]:
    return db.query(BrandFile).filter(BrandFile.kind == KIND).order_by(BrandFile.name, BrandFile.position, BrandFile.id).all()


def _file_meta(row: BrandFile) -> tuple[str, str]:
    """(weight, style) from the stored file name `<weight>-<style>.<ext>`."""
    stem = Path(row.path).stem
    weight, _, style = stem.partition("-")
    return (weight if weight.isdigit() else "400"), (style if style in STYLES else "normal")


def _specs(font_rows: list[BrandFile]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    root = workspace_root()
    for row in font_rows:
        path = root / row.path
        if not path.is_file():
            continue
        key = font_id(row.name)
        spec = out.setdefault(key, {"label": row.name, "family": row.name, "files": [], "fallback": "Arial, sans-serif",
                                    "source": "google" if "/google/" in row.path else "upload"})
        weight, style = _file_meta(row)
        spec["files"].append((path, weight, style))
    return out


def workspace_fonts() -> dict[str, dict]:
    """The active workspace's fonts as `collateral_design.FONTS`-shaped specs (files are absolute paths)."""
    from app import context
    from app.database import SessionLocal

    if context.current() is None:
        return {}
    db = SessionLocal()
    try:
        return _specs(rows(db))
    finally:
        db.close()


def fonts_out(db: Session | None = None) -> list[dict]:
    specs = _specs(rows(db)) if db is not None else workspace_fonts()
    return [{"id": key, "label": spec["label"], "embedded": True, "own": True, "source": spec["source"],
             "weights": sorted({f"{w} {s}".replace(" normal", "") for _, w, s in spec["files"]})} for key, spec in specs.items()]


def _store(db: Session, family: str, files: list[tuple[bytes, str, str]], *, origin: str, user_id: int | None) -> str:
    """Replace the family's files with `files` [(bytes, weight, style)] and track them."""
    if not files:
        raise FontRejected("No font files to add.")
    existing = {r.name.lower() for r in rows(db)}
    if family.lower() not in existing and len(existing) >= MAX_FONTS:
        raise FontRejected(f"Keep at most {MAX_FONTS} fonts. Remove one first.")
    remove(db, font_id(family))
    folder = workspace_path("brand", "fonts", origin, slug(family))
    folder.mkdir(parents=True, exist_ok=True)
    for position, (data, weight, style) in enumerate(files[:MAX_FILES_PER_FONT]):
        ext, mime = sniff(data)
        path = folder / f"{weight}-{style}.{ext}"
        path.write_bytes(data)
        db.add(BrandFile(kind=KIND, name=family, path=str(path.relative_to(workspace_root())), size=len(data), mime=mime,
                         position=position, uploaded_by_user_id=user_id, uploaded_at=datetime.utcnow()))
    db.flush()
    return font_id(family)


def add_upload(db: Session, family: str, data: bytes, *, weight: str = "400", style: str = "normal", user_id: int | None = None) -> str:
    """Add one uploaded file (one weight and style) to a family; other weights of it are kept."""
    family = _clean_family(family)
    if len(data) > MAX_FONT_BYTES:
        raise FontRejected("Keep each font file under 4 MB.")
    if not data:
        raise FontRejected("The file is empty.")
    sniff(data)
    weight = weight if weight in {str(w) for w in range(100, 1000, 100)} else "400"
    style = style if style in STYLES else "normal"
    keep = [(absolute_bytes(r), *_file_meta(r)) for r in rows(db) if r.name.lower() == family.lower()
            and _file_meta(r) != (weight, style)]
    return _store(db, family, [*[k for k in keep if k[0]], (data, weight, style)], origin="upload", user_id=user_id)


def absolute_bytes(row: BrandFile) -> bytes:
    path = workspace_root() / row.path
    return path.read_bytes() if path.is_file() else b""


def _google_blocks(css: str) -> list[tuple[str, str, str]]:
    """(weight, style, woff2 URL) of the latin @font-face blocks in a Google Fonts stylesheet."""
    blocks = re.findall(r"(/\*\s*([a-z-]+)\s*\*/\s*)?@font-face\s*\{([^}]*)\}", css)
    out, any_labels = [], any(label for _, label, _ in blocks)
    for _, label, body in blocks:
        if any_labels and label != "latin":
            continue
        url = re.search(r"url\((https://[^)]+)\)", body)
        weight = re.search(r"font-weight:\s*(\d{3})", body)
        style = re.search(r"font-style:\s*(normal|italic)", body)
        if url:
            out.append(((weight.group(1) if weight else "400"), (style.group(1) if style else "normal"), url.group(1)))
    return out


def add_google(db: Session, family: str, *, user_id: int | None = None) -> str:
    """Download a Google Font (regular and bold, latin) once and keep it as the workspace's own font."""
    from urllib.parse import urlparse

    from app.clients.http import fetch_public

    family = _clean_family(family)
    css = ""
    for template in (GOOGLE_CSS, GOOGLE_CSS_REGULAR):  # a family without bold answers 400 to the first form
        response = fetch_public(template.format(family=quote_plus(family)), headers={"User-Agent": BROWSER_AGENT}, max_bytes=200_000)
        if response.status_code == 200:
            css = response.text
            break
    if not css:
        raise FontRejected(f"Google Fonts has no font named \"{family}\". Check the name on fonts.google.com.")
    files = []
    for weight, style, url in _google_blocks(css)[:MAX_FILES_PER_FONT]:
        if urlparse(url).hostname != GOOGLE_FONT_HOST:
            continue
        data = fetch_public(url, max_bytes=MAX_FONT_BYTES + 1).content
        if len(data) > MAX_FONT_BYTES:
            raise FontRejected("That font file is too large.")
        files.append((data, weight, style))
    if not files:
        raise FontRejected("Google Fonts sent no files for that font.")
    return _store(db, family, files, origin="google", user_id=user_id)


def remove(db: Session, fid: str) -> bool:
    """Delete a workspace font and its files."""
    gone = False
    for row in rows(db):
        if font_id(row.name) == fid:
            (workspace_root() / row.path).unlink(missing_ok=True)
            db.delete(row)
            gone = True
    db.flush()
    return gone


def in_use(fid: str) -> bool:
    from app.services import collateral_design as design

    t = design.get().typography
    return fid in (t.display, t.body)
