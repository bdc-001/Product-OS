"""The active workspace's brand kit: display name, logos, and its own design and film guides.

Everything comes from the workspace (AC-4640), never from code chosen per company:
- Logos: `logo-dark`, `logo-light`, `mark` and `wordmark` uploaded in Settings into the workspace `brand/` folder
  (tracked in `brand_files`). Without uploads: a generated text wordmark.
- Guides: the built-in briefs and stylesheets under `static/artifacts/` are Loop's; a workspace may keep its own
  version of any of them (Settings → Content design → Custom guides, `profile.collateral_guides`), which wins.
- Example content (`profile.collateral_exemplars`), optional, replaces the built-in examples the writers follow.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

from app.storage import workspace_path

APP_DIR = Path(__file__).resolve().parents[1]
STATIC = APP_DIR / "static" / "artifacts"
MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".ico": "image/x-icon"}
# The built-in files a workspace may replace with its own guide (Settings → Content design → Custom guides).
GUIDE_FILES = {
    "marketing-design.md": "Design guide (one-pagers, documents, carousels)",
    "marketing-manual.md": "Manual guide",
    "release-note-rules.md": "Release note rules",
    "brief.css": "Document stylesheet (CSS)",
    "deck.css": "Deck stylesheet (CSS)",
}
MAX_GUIDE_CHARS = 200_000


def _profile() -> dict:
    from app.services.profile import load_profile

    return load_profile()


def guides() -> dict[str, str]:
    """The workspace's own guides (file name -> text); empty for a workspace that uses Loop's."""
    try:
        raw = _profile().get("collateral_guides") or {}
    except Exception:
        return {}
    return {name: str(text) for name, text in raw.items() if name in GUIDE_FILES and str(text or "").strip()} if isinstance(raw, dict) else {}


def artifact_text(name: str) -> str:
    """A design brief or stylesheet: the workspace's own guide when it has one, else Loop's built-in file."""
    own = guides().get(name)
    if own:
        return own
    path = STATIC / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def artifact_path(name: str) -> Path:
    """Loop's built-in file (for callers that need a path, e.g. fonts next to a stylesheet)."""
    return STATIC / name


def exemplars() -> dict:
    """The workspace's own example content for the writers (optional; see feature_artifacts._exemplar)."""
    try:
        raw = _profile().get("collateral_exemplars") or {}
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def brand_name() -> str:
    profile = _profile()
    return profile.get("company_name") or profile.get("product_name") or profile.get("workspace") or "Product"


def _uploaded(stem: str, exts: tuple[str, ...] = tuple(MIME)) -> Path | None:
    try:
        folder = workspace_path("brand")
    except Exception:
        return None
    for ext in exts:
        path = folder / f"{stem}{ext}"
        if path.is_file():
            return path
    return None


def _asset(stem: str, exts: tuple[str, ...] = tuple(MIME)) -> Path | None:
    return _uploaded(stem, exts)


def brand_asset(stem: str) -> Path | None:
    """The workspace's uploaded `logo-dark` / `logo-light` / `mark` / `wordmark` / `icon` file, if it has one."""
    return _asset(stem)


def logo_parts() -> dict:
    """Which real logo files the workspace has uploaded (the generated text wordmark and initial mark do not count),
    so a film knows whether it can build the logo from the mark and the wordmark."""
    return {"mark": brand_asset("mark") is not None, "wordmark": brand_asset("wordmark") is not None,
            "logo_dark": brand_asset("logo-dark") is not None, "logo_light": brand_asset("logo-light") is not None}


def mark_svg() -> str:
    """A generated mark (the name's first letter on the workspace's primary colour) when none is uploaded."""
    from app.services import collateral_design

    initial = html.escape((brand_name()[:1] or "P").upper())
    try:
        fill = collateral_design.get().colors.primary
    except Exception:
        fill = collateral_design.LOOP_DEFAULT.colors.primary
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 40 40">'
        f'<circle cx="20" cy="20" r="19" fill="{fill}"/>'
        f'<text x="20" y="27" text-anchor="middle" font-family="Inter, Helvetica, Arial, sans-serif" font-size="20" font-weight="700" fill="#FFFFFF">{initial}</text>'
        "</svg>"
    )


def wordmark_svg(*, dark: bool) -> str:
    name = html.escape(brand_name())
    fill = "#FFFFFF" if dark else "#050505"
    width = max(80, 15 * len(brand_name()) + 8)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="32" viewBox="0 0 {width} 32">'
        f'<text x="0" y="24" font-family="Inter, Helvetica, Arial, sans-serif" font-size="24" font-weight="700" fill="{fill}">{name}</text>'
        "</svg>"
    )


def logo_data_uri(*, dark: bool) -> str:
    path = _asset("logo-dark" if dark else "logo-light")
    if path is None:
        return "data:image/svg+xml;base64," + base64.b64encode(wordmark_svg(dark=dark).encode()).decode("ascii")
    return f"data:{MIME[path.suffix.lower()]};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def icon_data_uri() -> str:
    """The favicon of generated pages (AC-4629): the uploaded icon, else the mark, else a generated mark."""
    path = _asset("icon") or _asset("mark")
    if path is None:
        return "data:image/svg+xml;base64," + base64.b64encode(mark_svg().encode()).decode("ascii")
    return f"data:{MIME[path.suffix.lower()]};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def pdf_wordmark() -> Path | None:
    """Wordmark for fpdf release-note headers (PNG, JPEG or SVG), or None to print the name only."""
    return _asset("wordmark", (".png", ".jpg", ".jpeg", ".svg"))


def pdf_heading(kind: str = "Product release notes") -> str:
    return f"{brand_name().upper()}  ·  {kind}"
