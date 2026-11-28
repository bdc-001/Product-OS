"""Collateral a plan proposes (docs/sales-deal-desk-plan.md, phase 5): a short document for a customer step, rendered
as an A4 PDF in the workspace's own design system (colours and fonts from Settings → Content design; nothing in
code), filed (services/sales_planning._file_collateral) as a `draft` + `internal` file in the deal's library folder. It reaches
a customer only after an admin approves it, shares it externally and gives it a review date.

The header shows the workspace's own uploaded logo (Settings → Content design → Logos: the logo for light
backgrounds, else the wordmark, else the mark), embedded as a data: URI so the isolated renderer can show it; with no
logo uploaded the header has none (never a placeholder or a generated wordmark).

The text is model-written: it is escaped and rendered with a fixed, script-free template; only headings (#, ##),
bullet lines (- or *), bold (**…**) and paragraphs are understood.
"""

from __future__ import annotations

import html
import re
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import SalesDeal

MAX_BODY = 12_000


def _inline(text: str) -> str:
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)


def logo_uri() -> str:
    """The uploaded logo as a data: URI, or "" when the workspace has none."""
    import base64

    from app.services.brand import MIME, brand_asset

    try:
        path = brand_asset("logo-light") or brand_asset("wordmark") or brand_asset("mark")
        if path is None:
            return ""
        return f"data:{MIME[path.suffix.lower()]};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except Exception:  # a missing or unreadable logo never stops the document
        return ""


def to_html(title: str, body: str, *, audience: str = "", language: str = "", logo: str | None = None) -> str:
    from app.services.collateral_design import css

    logo = logo_uri() if logo is None else logo
    header = (f'<header class="brand"><img src="{html.escape(logo, quote=True)}" alt=""></header>'
              if logo.startswith("data:image/") else "")

    blocks: list[str] = []
    bullets: list[str] = []

    def flush() -> None:
        if bullets:
            blocks.append("<ul>" + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>")
            bullets.clear()

    for line in (body or "")[:MAX_BODY].splitlines():
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if stripped.startswith(("- ", "* ")):
            bullets.append(_inline(stripped[2:]))
            continue
        flush()
        if stripped.startswith("## "):
            blocks.append(f"<h2>{_inline(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            blocks.append(f"<h2>{_inline(stripped[2:])}</h2>")
        else:
            blocks.append(f"<p>{_inline(stripped)}</p>")
    flush()
    lang = f' lang="{html.escape(language)}"' if re.match(r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$", language or "") else ""
    return f"""<!doctype html><html{lang}><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{css()}
@page {{ size: A4; margin: 18mm 16mm; }}
body {{ font-family: var(--body); color: var(--text-primary); font-size: 11pt; line-height: 1.5; }}
h1 {{ font-family: var(--display); color: var(--primary-700); font-size: 22pt; margin: 0 0 4mm; }}
h2 {{ font-family: var(--display); color: var(--primary-600); font-size: 13pt; margin: 6mm 0 2mm; }}
.audience {{ color: var(--text-secondary); font-size: 9pt; margin-bottom: 6mm; }}
ul {{ padding-left: 5mm; }} li {{ margin: 1mm 0; }}
.brand {{ margin: 0 0 6mm; }} .brand img {{ max-height: 12mm; max-width: 60mm; object-fit: contain; display: block; }}
</style></head><body>{header}<h1>{html.escape(title)}</h1>{f'<div class="audience">{html.escape(audience)}</div>' if audience else ''}
{''.join(blocks)}</body></html>"""


def render_pdf(title: str, body: str, *, audience: str = "", language: str = "") -> bytes:
    from app.services.artifact_pdf import html_to_pdf

    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "collateral.pdf"
        html_to_pdf(to_html(title, body, audience=audience, language=language), dest)
        return dest.read_bytes()
