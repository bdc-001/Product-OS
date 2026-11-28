"""An extensive design system ("brand book") built from whatever a workspace has: a brand guide PDF, images (logo,
website or app screenshots, ads), a website URL and free-text notes. Settings → Design system → Create with AI.

Three steps, so nothing important is left to chance:
1. Extract (`extract`): one model call reads every input and returns the compact design system the renderers use
   (`collateral_design.DesignSystem`: colours, fonts, radius, voice) plus `facts`: what the inputs actually state.
2. Compute (`foundations`): everything that must be exact is calculated in code from the compact system: colour
   scales, light and dark semantic roles, a data-visualisation palette, a contrast table, the type, space, radius,
   elevation and motion scales. Marked "computed" (or "guide" where the inputs fixed the value).
3. Expand (`expand`): one model call writes the rest the way a brand team would (positioning, personality, voice and
   vocabulary, logo usage, writing rules, components with variants and states, layouts for every collateral,
   imagery, illustration, iconography, motion principles, accessibility). Entries the inputs state are marked
   "guide"; everything else is a suggestion, marked "inferred", for people to review.

The brand book is stored with the design system in the workspace profile (`collateral_design.brand_book`). It feeds
the collateral tokens (`tokens`), the content rules' brand voice (`voice_lines`) and launch films (`film_brief`).
Nothing here is specific to one company.
"""

from __future__ import annotations

import colorsys
import io
import json
import logging
import re
import zipfile
from datetime import datetime
from html import unescape
from typing import Literal
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, Field

from app.services import collateral_design as cd

log = logging.getLogger(__name__)

MAX_FILES = 8
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_NOTES = 2000
SURFACE = "marketing_manager"  # the same writing model as the rest of the PMM work
Source = Literal["guide", "inferred", "computed", "edited"]


# --- the brand book's shape ---------------------------------------------------------------------------------

class Entry(BaseModel):
    label: str = Field(max_length=80)
    value: str | list[str]
    source: Source = "inferred"


class Group(BaseModel):
    id: str = Field(max_length=40)
    title: str = Field(max_length=80)
    entries: list[Entry] = Field(default_factory=list, max_length=30)


class Section(BaseModel):
    id: Literal["brand", "components", "patterns"]
    title: str = Field(max_length=60)
    groups: list[Group] = Field(default_factory=list, max_length=30)


class BrandBook(BaseModel):
    version: int = 1
    sections: list[Section] = Field(default_factory=list, max_length=3)
    foundations: dict = Field(default_factory=dict)


# What every brand book covers, section by section: the expansion must fill all of it (entries may be inferred).
OUTLINE: dict[str, tuple[str, list[tuple[str, str, list[str]]]]] = {
    "brand": ("Brand", [
        ("positioning", "Positioning", ["One-liner", "Category", "Who it is for", "The problem it solves", "Differentiators", "Proof we can show"]),
        ("personality", "Personality", ["Traits", "We are", "We are not"]),
        ("voice", "Voice", ["Principles", "Launch announcements", "Release notes", "Social posts", "Sales collateral", "Words we use", "Words we avoid", "Sample lines"]),
        ("logo", "Logo", ["Versions", "Clear space", "Minimum size", "Placement", "Colour versions", "Misuse"]),
        ("writing", "Writing rules", ["Capitalisation", "Numbers and dates", "Product names", "Punctuation", "Inclusive language"]),
    ]),
    "components": ("Components", [
        (gid, title, ["Anatomy", "Variants", "States", "Do", "Don't"]) for gid, title in [
            ("buttons", "Buttons and calls to action"), ("cards", "Cards"), ("badges", "Badges and chips"), ("stats", "Stats and KPIs"),
            ("callouts", "Callouts and quotes"), ("tables", "Tables"), ("charts", "Charts"), ("bands", "Header, footer and CTA bands"),
            ("screens", "Product screenshot frames"), ("captions", "Film captions and lower thirds")]
    ]),
    "patterns": ("Patterns", [
        ("layouts", "Layouts", ["One-pager", "Article", "Carousel slide", "Release-note PDF", "Film: title card", "Film: product moment", "Film: end card"]),
        ("grid", "Grid and spacing", ["A4 documents", "1080p slides and films", "Square and portrait social", "Spacing rhythm"]),
        ("imagery", "Imagery and photography", ["Subjects", "Lighting and colour", "Composition", "Treatment", "Avoid"]),
        ("illustration", "Illustration", ["Style", "Line and fill", "Colour use", "When to use", "Avoid"]),
        ("iconography", "Iconography", ["Style", "Stroke and corners", "Sizes", "Colour", "Avoid"]),
        ("dataviz", "Data visualisation", ["Chart types", "Colour order", "Labels and numbers", "Avoid"]),
        ("motion", "Motion", ["Principles", "UI motion", "Launch-film motion", "Entrances and exits", "Transitions", "Pace", "Avoid"]),
        ("accessibility", "Accessibility", ["Contrast", "Type size", "Colour alone", "Motion sensitivity", "Alt text and captions"]),
    ]),
}


# --- inputs -----------------------------------------------------------------------------------------------------

class Inputs(BaseModel):
    text: str = ""
    colors: list[str] = Field(default_factory=list)
    fonts: list[str] = Field(default_factory=list)
    images: list[dict] = Field(default_factory=list)
    described: list[dict] = Field(default_factory=list)  # [{"kind", "name"}]


def _kind(name: str, data: bytes) -> str:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        return "raster"
    head = data[:512].lstrip().lower()
    if name.lower().endswith(".svg") and (head.startswith(b"<svg") or head.startswith(b"<?xml")) and b"<svg" in data[:4096].lower():
        return "svg"
    return ""


_HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")


def _colors_in(text: str) -> list[str]:
    counts: dict[str, int] = {}
    for m in _HEX.finditer(text):
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        counts["#" + h.upper()] = counts.get("#" + h.upper(), 0) + 1
    for m in _RGB.finditer(text):
        h = "#%02X%02X%02X" % tuple(min(255, int(v)) for v in m.groups())
        counts[h] = counts.get(h, 0) + 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: -kv[1]) if c not in ("#FFFFFF", "#000000")]


def _raster(data: bytes, name: str) -> tuple[dict | None, list[str]]:
    """An image block for the model (max 1280 px) and the image's dominant colours."""
    import base64

    from PIL import Image

    img = Image.open(io.BytesIO(data))
    img.load()
    if img.width * img.height > 40_000_000:
        raise ValueError(f"{name} is too large an image.")
    rgb = img.convert("RGB")
    rgb.thumbnail((1280, 1280))
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=85)
    block = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode("ascii")}, "name": name[:60]}
    small = rgb.copy()
    small.thumbnail((160, 160))
    quant = small.quantize(colors=8)
    palette = quant.getpalette() or []
    counts = sorted(quant.getcolors() or [], reverse=True)
    colors = ["#%02X%02X%02X" % tuple(palette[i * 3:i * 3 + 3]) for _, i in counts]
    return block, [c for c in colors if c not in ("#FFFFFF", "#000000")]


def _website(url: str) -> tuple[str, list[str], list[str]]:
    """A public website's own words, colours and font families (the page and up to 4 of its stylesheets)."""
    from app.clients.http import fetch_public

    page = fetch_public(url, headers={"User-Agent": "Mozilla/5.0 (design-system reader)"}, max_bytes=1_500_000)
    page.raise_for_status()
    html = page.text
    css = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I))
    host = urlparse(url).hostname or ""
    for href in re.findall(r"<link[^>]+rel=[\"']?stylesheet[^>]*>", html, re.I)[:12]:
        m = re.search(r"href=[\"']([^\"']+)", href)
        target = urljoin(url, m.group(1)) if m else ""
        if target and (urlparse(target).hostname or "").endswith(host.split(".", 1)[-1]) and css.count("{") < 40_000:
            try:
                sheet = fetch_public(target, max_bytes=800_000)
                if sheet.status_code < 400:
                    css += " " + sheet.text
            except Exception:
                log.info("stylesheet %s could not be read", target[:120])
        if len(css) > 3_000_000:
            break
    fonts: dict[str, int] = {}
    for decl in re.findall(r"font-family\s*:\s*([^;}{]+)", css, re.I):
        first = decl.split(",")[0].strip().strip("'\"")
        if first and not first.startswith("var(") and first.lower() not in ("inherit", "initial", "sans-serif", "serif", "monospace", "system-ui", "-apple-system"):
            fonts[first] = fonts.get(first, 0) + 1
    title = " ".join(re.findall(r"<title[^>]*>(.*?)</title>", html, re.S | re.I))
    meta = " ".join(re.findall(r"<meta[^>]+(?:name|property)=[\"'](?:description|og:description|og:title)[\"'][^>]*content=[\"']([^\"']+)", html, re.I))
    body = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    body = unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))).strip()
    words = f"Website {url}\nTitle: {unescape(title).strip()}\nDescription: {unescape(meta).strip()}\nPage text: {body[:9000]}"
    return words, _colors_in(css + html), [f for f, _ in sorted(fonts.items(), key=lambda kv: -kv[1])][:8]


LOGO_KINDS = ("logo-light", "logo-dark", "mark", "wordmark")


def workspace_inputs(db, *, room: int) -> list[tuple[str, bytes]]:
    """The workspace's own brand files as inputs (Settings → Design system): its uploaded logos and example pages,
    so a design system built with AI matches the logo the workspace already uses. At most `room` files."""
    from app.services import brand_files
    from app.services.brand import brand_asset

    out: list[tuple[str, bytes]] = []
    for kind in LOGO_KINDS:
        path = brand_asset(kind)
        if path is not None and path.is_file() and path.stat().st_size <= MAX_IMAGE_BYTES:
            out.append((f"workspace {kind}{path.suffix}", path.read_bytes()))
    try:
        for row in brand_files.references(db, "reference-brief"):
            path = brand_files.absolute(row)
            if path.is_file() and path.stat().st_size <= MAX_IMAGE_BYTES:
                out.append((f"workspace example page {row.name or row.id}"[:120] + path.suffix, path.read_bytes()))
    except Exception:
        log.exception("example pages could not be read for the design system")
    return out[:max(0, room)]


def gather(files: list[tuple[str, bytes]], url: str = "", notes: str = "") -> Inputs:
    """Read every input into text, colours, font names and images. Raises ValueError with a person-readable reason."""
    if len(files) > MAX_FILES:
        raise ValueError(f"Upload at most {MAX_FILES} files.")
    if not files and not url.strip() and not notes.strip():
        raise ValueError("Add a brand guide, images, your website or a few notes.")
    out = Inputs()
    texts, color_lists = [], []
    pdfs = 0
    for name, data in files:
        kind = _kind(name, data)
        if kind == "pdf":
            pdfs += 1
            if pdfs > 1:
                raise ValueError("Upload one brand guide PDF.")
            if len(data) > cd.MAX_PDF_BYTES:
                raise ValueError("The PDF is larger than 25 MB. Upload a smaller copy (the brand guide pages are enough).")
            text, colors, images = cd._pdf_inputs(data)
            texts.append(f"Brand guide {name}:\n{text[:30000]}")
            color_lists.append(colors)
            out.images += images
            out.described.append({"kind": "pdf", "name": name[:120]})
        elif kind == "raster":
            if len(data) > MAX_IMAGE_BYTES:
                raise ValueError(f"{name} is larger than 10 MB.")
            block, colors = _raster(data, name)
            if block:
                out.images.append(block)
            color_lists.append(colors)
            out.described.append({"kind": "image", "name": name[:120]})
        elif kind == "svg":
            if len(data) > MAX_IMAGE_BYTES:
                raise ValueError(f"{name} is larger than 10 MB.")
            svg = data.decode("utf-8", errors="replace")
            color_lists.append(_colors_in(svg))
            texts.append(f"Vector file {name} (likely a logo): colours {', '.join(_colors_in(svg)[:8])}")
            out.described.append({"kind": "image", "name": name[:120]})
        else:
            raise ValueError(f"{name}: upload a PDF or an image (PNG, JPEG, WebP or SVG).")
    if url.strip():
        try:
            words, colors, fonts = _website(url.strip())
        except Exception as exc:
            raise ValueError(f"The website could not be read ({str(exc)[:120]}). Check the address, or upload screenshots instead.") from exc
        texts.append(words)
        color_lists.insert(0, colors)
        out.fonts += fonts
        out.described.append({"kind": "url", "name": url.strip()[:200]})
    if notes.strip():
        texts.append("Notes from the team:\n" + notes.strip()[:MAX_NOTES])
        out.described.append({"kind": "notes", "name": notes.strip()[:60]})
    seen: list[str] = []
    for colors in color_lists:
        for c in colors[:16]:
            if c not in seen:
                seen.append(c)
    out.text = "\n\n".join(texts)[:60000]
    out.colors = seen[:32]
    out.images = out.images[:cd.MAX_IMAGES + 4]
    return out


# --- step 1: extract --------------------------------------------------------------------------------------------

EXTRACT_PROMPT = """You turn everything a company has about its brand into a design system for its marketing (one-pagers,
articles, carousels, release-note PDFs, launch films). The inputs may be a brand guide, images (logo, website or app
screenshots, ads), the company website's words, colours and fonts, and notes from the team. Read `text`,
`colors_found` (colours the inputs use, most frequent first), `fonts_found` and the attached images.

Return JSON {"name", "colors": {primary, deep, accent, ink, muted, surface, background, success, warning, danger},
"typography": {"display", "body", "heading_weight", "display_tracking", "display_family", "body_family"},
"shape": {"radius"}, "voice": {"tone", "do", "dont", "keywords"}, "effects": {"gradients", "shadows", "label_case", "accent", "dark_ground"},
"notes", "fonts_named": [...], "exact": {...},
"facts": {"positioning": [...], "personality": [...], "voice": [...], "logo": [...], "colour": [...], "typography": [...],
"imagery": [...], "layout": [...], "other": [...]}}.
- Every field of `colors`, `typography`, `shape` must be filled. Take them from the inputs; where the inputs do not
  give one, choose what fits the brand you see (a deep colour white text reads on; a near-black ink; a light surface).
- display / body: the closest of `available_fonts` (ids) to the brand's typefaces; display_family / body_family: the
  typefaces' exact names as the inputs write them. heading_weight 400-900. display_tracking in em.
- shape.radius: the corner radius in px the inputs show (0 sharp, 8-12 soft, 16-24 round).
- effects: what the inputs allow on screen. gradients false when they forbid gradients; shadows "none", "dialogs"
  (only menus and dialogs), "soft" or "rich"; label_case "sentence" when they forbid all-caps or letter-spaced labels,
  else "upper"; accent "brand-only" when the accent colour is reserved for the logo or brand fields, else "any". When
  the inputs say nothing about one, leave its permissive value (true, "soft", "upper", "any"). dark_ground: the hex of a
  dark surface the inputs use as a ground (dark slides, dark mode, a dark hero band), never the text colour; "" when
  they show none.
- voice: tone in one or two sentences; do / dont / keywords ONLY from what the inputs say (else empty).
- exact: shades the inputs name exactly: {"primary_scale": {"50".."900"}, "neutral_scale": {...}, "accents": [...],
  "info": hex, "gradient_dark": [from, to], "gradient_light": [from, to], "dataviz": [chart colours in series order]};
  omit what they do not give.
- facts: short statements the inputs actually make or show, one per line, grouped as listed (empty lists are fine).
  Never put a guess in facts.
- notes: anything a designer must respect, max 8 short lines."""


def extract(inputs: Inputs) -> tuple[cd.DesignSystem, dict, dict]:
    """The compact design system, the facts the inputs state, and extra (fonts_named, colors_found)."""
    from app.clients.llm import chat_json

    payload = {"text": inputs.text, "colors_found": inputs.colors[:24], "fonts_found": inputs.fonts,
               "available_fonts": {key: spec["label"] for key, spec in cd.FONTS.items()}}
    repair = ""
    for _ in range(2):
        raw = chat_json(SURFACE, EXTRACT_PROMPT, {**payload, "repair": repair}, max_chars=80000, timeout=240,
                        images=inputs.images or None, reasoning_effort="high")
        try:
            system = cd._coerce(raw)
            facts = {k: [str(x)[:300] for x in (v or [])][:20] for k, v in (raw.get("facts") or {}).items() if isinstance(v, list)}
            exact = raw.get("exact") if isinstance(raw.get("exact"), dict) else {}
            return system, facts, {"fonts_named": [str(f)[:60] for f in (raw.get("fonts_named") or [])][:8], "exact": exact}
        except Exception as exc:
            repair = f"Your answer was not valid: {str(exc)[:600]}. Return every field in the shape asked."
    raise ValueError("The AI could not turn these inputs into a design system. Add a brand guide, a logo or your website.")


# --- step 2: foundations, computed ---------------------------------------------------------------------------------

STEPS = ("50", "100", "200", "300", "400", "500", "600", "700", "800", "900")


def scale(base: str) -> dict[str, str]:
    """A 50-900 scale around a colour: tints towards white below 500, the colour at 500, shades towards black above."""
    tints = {"50": 0.06, "100": 0.14, "200": 0.3, "300": 0.5, "400": 0.75}
    out = {step: cd.mix("#FFFFFF", base, f) for step, f in tints.items()}
    out["500"] = base
    out.update({step: cd.mix(base, "#000000", f) for step, f in (("600", 0.16), ("700", 0.32), ("800", 0.48), ("900", 0.64))})
    return out


def _readable_on(fg: str, bg: str, target: float = 4.5) -> str:
    """`fg` lightened or darkened just enough to reach `target` contrast on `bg`."""
    if cd.contrast(fg, bg) >= target:
        return fg
    towards = "#FFFFFF" if cd._luminance(bg) < 0.4 else "#000000"
    for k in range(1, 21):
        c = cd.mix(fg, towards, k / 20)
        if cd.contrast(c, bg) >= target:
            return c
    return towards


def _rotate(hex_color: str, degrees: float, lightness: float | None = None) -> str:
    r, g, b = (v / 255 for v in cd._rgb(hex_color))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    h = (h + degrees / 360) % 1
    l = lightness if lightness is not None else l
    s = max(s, 0.45)
    return cd._hex(tuple(v * 255 for v in colorsys.hls_to_rgb(h, l, s)))


def foundations(ds: cd.DesignSystem, exact: dict | None = None) -> dict:
    c, t = ds.colors, ds.typography
    exact = exact or {}
    primary = {**scale(c.primary), **{k: v for k, v in (exact.get("primary_scale") or {}).items() if k in STEPS and cd.HEX.match(str(v))}}
    neutral_base = cd.mix(c.ink, c.primary, 0.06)
    neutral = {**{s: cd.mix("#FFFFFF", neutral_base, f) for s, f in zip(STEPS, (0.03, 0.07, 0.14, 0.26, 0.42, 0.56, 0.68, 0.79, 0.88, 0.95))},
               **{k: v for k, v in (exact.get("neutral_scale") or {}).items() if k in STEPS and cd.HEX.match(str(v))}}
    accent = scale(c.accent)
    info = exact.get("info") if cd.HEX.match(str(exact.get("info") or "")) else _rotate(c.primary, 0, 0.45) if cd.contrast(c.primary, "#FFFFFF") >= 3 else "#2563EB"
    on_primary = "#FFFFFF" if cd.contrast("#FFFFFF", c.primary) >= cd.contrast(c.ink, c.primary) else c.ink
    light = {"background": c.background, "surface": c.surface, "raised": "#FFFFFF", "text": c.ink, "text_muted": c.muted,
             "border": neutral["200"], "primary": c.primary, "on_primary": on_primary, "accent": c.accent, "deep": c.deep,
             "success": c.success, "warning": c.warning, "danger": c.danger, "info": info,
             "success_fill": cd.mix(c.background, c.success, 0.12), "warning_fill": cd.mix(c.background, c.warning, 0.14),
             "danger_fill": cd.mix(c.background, c.danger, 0.12), "info_fill": cd.mix(c.background, info, 0.12)}
    dark_bg = cd.mix(c.deep, "#000000", 0.72)
    dark = {"background": dark_bg, "surface": cd.mix(dark_bg, "#FFFFFF", 0.05), "raised": cd.mix(dark_bg, "#FFFFFF", 0.09),
            "text": cd.mix("#FFFFFF", c.primary, 0.04), "text_muted": _readable_on(neutral["300"], dark_bg),
            "border": cd.mix(dark_bg, "#FFFFFF", 0.16), "primary": _readable_on(c.primary, dark_bg, 4.5),
            "accent": _readable_on(c.accent, dark_bg, 3.0), "deep": c.deep,
            "success": _readable_on(c.success, dark_bg), "warning": _readable_on(c.warning, dark_bg),
            "danger": _readable_on(c.danger, dark_bg), "info": _readable_on(info, dark_bg)}
    dark["on_primary"] = "#000000" if cd.contrast("#000000", dark["primary"]) > cd.contrast("#FFFFFF", dark["primary"]) else "#FFFFFF"
    for key in ("success", "warning", "danger", "info"):
        dark[f"{key}_fill"] = cd.mix(dark_bg, dark[key], 0.18)
    categorical = [c.primary, c.accent]
    for deg in (150, 210, 40, 280, 100, 330):
        cand = _rotate(c.primary, deg, 0.48)
        if all(abs(cd._luminance(cand) - cd._luminance(x)) > 0.02 or cd.contrast(cand, x) > 1.15 for x in categorical):
            categorical.append(cand)
    categorical = [_readable_on(x, c.background, 3.0) for x in categorical[:8]]
    given = [str(x) for x in exact.get("dataviz") or [] if cd.HEX.match(str(x))]
    if len(given) >= 3:  # the guide's own chart colours, in its series order
        categorical = list(dict.fromkeys(given))[:8]
    pairs = [("text", "background"), ("text_muted", "background"), ("text", "surface"), ("on_primary", "primary"),
             ("primary", "background"), ("danger", "background")]
    contrast = [{"fg": f"light.{a}", "bg": f"light.{b}", "ratio": round(cd.contrast(light[a], light[b]), 2), "pass": cd.contrast(light[a], light[b]) >= 4.5}
                for a, b in pairs]
    contrast += [{"fg": f"dark.{a}", "bg": f"dark.{b}", "ratio": round(cd.contrast(dark[a], dark[b]), 2), "pass": cd.contrast(dark[a], dark[b]) >= 4.5}
                 for a, b in pairs]
    contrast.append({"fg": "white", "bg": "light.deep", "ratio": round(cd.contrast("#FFFFFF", c.deep), 2), "pass": cd.contrast("#FFFFFF", c.deep) >= 4.5})
    display = cd.font_stack(t.display, t.display_family)
    body = cd.font_stack(t.body, t.body_family)
    ratio = 1.25
    sizes = [("Display", 140, display, t.heading_weight, 1.0, t.display_tracking), ("Headline 1", 108, display, t.heading_weight, 1.04, t.display_tracking),
             ("Headline 2", 84, display, t.heading_weight, 1.08, t.display_tracking), ("Headline 3", 64, display, t.heading_weight, 1.12, round(t.display_tracking / 2, 3)),
             ("Title", 52, body, min(700, t.heading_weight), 1.2, 0.0), ("Lead", 44, body, 400, 1.35, 0.0), ("Body", 40, body, 400, 1.45, 0.0),
             ("Label", 34, body, 600, 1.3, 0.01), ("Caption", 32, body, 500, 1.35, 0.0), ("Overline", 32, body, 700, 1.2, 0.08)]
    type_scale = [{"role": f"{role} (1080p)", "font": font, "size": size, "line_height": lh, "weight": weight, "tracking": tr}
                  for role, size, font, weight, lh, tr in sizes]
    type_scale += [{"role": f"{role} (A4, pt)", "font": font, "size": round(size / 4.4, 1), "line_height": lh, "weight": weight, "tracking": tr}
                   for role, size, font, weight, lh, tr in sizes if role in ("Headline 1", "Headline 2", "Title", "Body", "Caption")]
    r = ds.shape.radius
    return {
        "palettes": {"primary": primary, "accent": accent, "neutral": neutral},
        "semantic": {"light": light, "dark": dark},
        "dataviz": {"categorical": categorical, "sequential": [primary[s] for s in ("100", "200", "300", "400", "500", "600", "700", "800")]},
        "contrast": contrast,
        "type_scale": type_scale,
        "type_ratio": ratio,
        "space": [{"name": n, "px": v} for n, v in (("3xs", 4), ("2xs", 8), ("xs", 12), ("sm", 16), ("md", 24), ("lg", 32), ("xl", 48), ("2xl", 64), ("3xl", 96), ("4xl", 128))],
        "radius": [{"name": "none", "px": 0}, {"name": "sm", "px": max(0, round(r / 2))}, {"name": "md", "px": r}, {"name": "lg", "px": round(r * 1.5)}, {"name": "pill", "px": 999}],
        "elevation": [{"name": "flat", "shadow": "none"},
                      {"name": "raised", "shadow": f"0 1px 2px {cd._alpha(c.ink, 0.08)}, 0 2px 6px {cd._alpha(c.ink, 0.06)}"},
                      {"name": "floating", "shadow": f"0 6px 16px {cd._alpha(c.ink, 0.10)}, 0 2px 4px {cd._alpha(c.ink, 0.06)}"},
                      {"name": "overlay", "shadow": f"0 18px 48px {cd._alpha(c.ink, 0.16)}, 0 4px 12px {cd._alpha(c.ink, 0.08)}"}],
        "motion": {"durations": [{"name": "instant", "ms": 100}, {"name": "fast", "ms": 160}, {"name": "base", "ms": 240}, {"name": "slow", "ms": 400}, {"name": "film", "ms": 600}],
                   "easings": [{"name": "standard", "curve": "cubic-bezier(0.2, 0, 0, 1)"}, {"name": "enter", "curve": "cubic-bezier(0.16, 1, 0.3, 1)"},
                               {"name": "exit", "curve": "cubic-bezier(0.7, 0, 0.84, 0)"}, {"name": "move", "curve": "cubic-bezier(0.65, 0, 0.35, 1)"}],
                   "principles": []},
        "source": {"palettes": "guide" if exact.get("primary_scale") else "computed", "semantic": "computed",
                   "dataviz": "guide" if len([x for x in exact.get("dataviz") or [] if cd.HEX.match(str(x))]) >= 3 else "computed", "contrast": "computed",
                   "type_scale": "computed", "space": "computed", "radius": "computed", "elevation": "computed", "motion": "computed"},
    }


# --- step 3: expand -----------------------------------------------------------------------------------------------

EXPAND_PROMPT = """You are a senior brand designer writing a company's full design system for its marketing (one-pagers,
articles, carousels, release-note PDFs, launch films), the way a brand team documents it. You get `facts` (what the
company's own materials state), the compact `system` (colours, fonts, radius, voice), `foundations` (scales already
calculated), `outline` (every section, group and entry the book must have) and some of the inputs' words and images.

Write every entry in `outline`. Each entry's value is concrete and usable: specific rules, sizes, examples, do and
don't, never placeholders or generic advice ("be consistent"). Keep it true to the brand you see: its audience, its
colours and type, its voice. Where `facts` state something, use it exactly and mark the entry "guide"; everything else
is your recommendation, consistent with the facts and the foundations, marked "inferred". Do not contradict facts.
Values are a sentence or two, or a list of short lines. Motion has two speeds: "UI motion" (the product and documents:
may be calm and brief) and "Launch-film motion" (films and animated posts: designed transitions where the element a
shot ends on becomes the next shot, confident springs, the brand's energy). The brand decides how film motion feels
(its ease, its colour, what never appears: glow, blur or gradients when the brand forbids them); never set shot lengths,
beat intervals or hold limits: each film decides its own pacing. Also return `motion_principles`: 3-5 short lines on how this brand
moves in launch films and animated posts (as above; calm UI rules belong under "UI motion", not here).

Return JSON {"sections": [{"id": "brand"|"components"|"patterns", "title", "groups": [{"id", "title",
"entries": [{"label", "value", "source": "guide"|"inferred"}]}]}], "motion_principles": [...]}."""


def _outline(sections: list[str] | None = None) -> list[dict]:
    return [{"id": sid, "title": title, "groups": [{"id": gid, "title": gt, "entries": labels} for gid, gt, labels in groups]}
            for sid, (title, groups) in OUTLINE.items() if not sections or sid in sections]


def expand(system: cd.DesignSystem, facts: dict, found: dict, inputs_text: str = "", images: list | None = None, *,
           sections: list[str] | None = None, instructions: str = "") -> tuple[list[Section], list[str]]:
    """The written sections (all, or only `sections`) and motion principles."""
    from app.clients.llm import chat_json

    payload = {"facts": facts, "system": system.model_dump(), "outline": _outline(sections),
               "foundations": {k: found.get(k) for k in ("palettes", "dataviz", "type_scale", "radius", "motion")},
               "inputs": inputs_text[:12000], **({"instructions": instructions[:1000]} if instructions else {})}
    repair = ""
    for _ in range(2):
        raw = chat_json(SURFACE, EXPAND_PROMPT, {**payload, "repair": repair}, max_chars=120000, timeout=420,
                        images=(images or [])[:6] or None, reasoning_effort="high") or {}
        try:
            got = [Section.model_validate(s) for s in raw.get("sections") or []]
            wanted = sections or list(OUTLINE)
            missing = [sid for sid in wanted if sid not in {s.id for s in got}]
            thin = [f"{s.id}/{g.id}" for s in got for g in s.groups if len(g.entries) < 2]
            if missing or thin:
                raise ValueError(f"missing sections {missing}, thin groups {thin[:6]}")
            principles = [str(x)[:200] for x in raw.get("motion_principles") or []][:6]
            return [s for s in got if s.id in wanted], principles
        except Exception as exc:
            repair = f"Your answer was not complete: {str(exc)[:600]}. Return every section, group and entry in the outline."
    raise ValueError("The AI could not write the full design system. Try again.")


def build(files: list[tuple[str, bytes]], url: str = "", notes: str = "") -> dict:
    """Create with AI: inputs → compact system + extensive brand book. Not saved: the page shows it for review."""
    inputs = gather(files, url, notes)
    system, facts, extra = extract(inputs)
    found = foundations(system, extra.get("exact") or {})
    sections, principles = expand(system, facts, found, inputs.text, inputs.images)
    found["motion"]["principles"] = principles
    book = BrandBook(sections=sections, foundations=found)
    return {"system": system.model_dump(), "brand_book": book.model_dump(), "inputs": inputs.described,
            "colors_found": inputs.colors[:12], "fonts_named": extra["fonts_named"] or inputs.fonts[:6],
            "file_name": next((d["name"] for d in inputs.described if d["kind"] == "pdf"), ""),
            "facts": facts}


def regenerate(section: str, system: cd.DesignSystem, book: dict, instructions: str = "") -> dict:
    """One section written again (or the foundations recomputed), not saved."""
    current = BrandBook.model_validate(book or {})
    if section == "foundations":
        found = foundations(system)
        found["motion"]["principles"] = (current.foundations.get("motion") or {}).get("principles") or []
        return {"foundations": found}
    if section not in OUTLINE:
        raise ValueError("Unknown section.")
    # What the guide stated or people edited is kept as fact; suggestions may change.
    facts = {"from_current_book": [f"{g.title} / {e.label}: {e.value if isinstance(e.value, str) else '; '.join(e.value)}"
                                   for sec in current.sections for g in sec.groups for e in g.entries if e.source in ("guide", "edited")][:80]}
    sections, _ = expand(system, facts, current.foundations or foundations(system), sections=[section], instructions=instructions)
    return {"section": sections[0].model_dump()}


# --- consumers ------------------------------------------------------------------------------------------------------

def _entry(book: dict, section: str, group: str, label: str) -> str:
    for s in (book or {}).get("sections") or []:
        if s.get("id") == section:
            for g in s.get("groups") or []:
                if g.get("id") == group:
                    for e in g.get("entries") or []:
                        if e.get("label") == label:
                            v = e.get("value")
                            return "; ".join(v) if isinstance(v, list) else str(v or "")
    return ""


def voice_lines(book: dict | None) -> list[str]:
    """Brand voice for every content prompt (content_rules.brand_lines): principles and vocabulary."""
    if not book:
        return []
    lines = []
    for label, prefix in (("Principles", "Voice principles"), ("Words we use", "Words we use"), ("Words we avoid", "Words we avoid")):
        value = _entry(book, "brand", "voice", label)
        if value:
            lines.append(f"{prefix}: {value[:500]}")
    return lines


def film_brief(book: dict | None) -> dict:
    """What a launch film needs from the brand book: personality, voice, imagery, illustration, iconography, motion,
    logo usage and the data-visualisation palette."""
    if not book:
        return {}
    pick = {
        "personality": _entry(book, "brand", "personality", "Traits"),
        "voice": _entry(book, "brand", "voice", "Principles"),
        "logo": "; ".join(x for x in (_entry(book, "brand", "logo", "Clear space"), _entry(book, "brand", "logo", "Misuse")) if x),
        "imagery": _entry(book, "patterns", "imagery", "Subjects") + " " + _entry(book, "patterns", "imagery", "Treatment"),
        "illustration": _entry(book, "patterns", "illustration", "Style"),
        "iconography": _entry(book, "patterns", "iconography", "Style"),
        # films take the brand's film motion only: a calm UI-motion rule never slows a launch film
        "motion": "; ".join(x for x in (_entry(book, "patterns", "motion", "Launch-film motion"),
                                        "; ".join((book.get("foundations") or {}).get("motion", {}).get("principles") or [])) if x)
                  or _entry(book, "patterns", "motion", "Principles"),
        "film_layouts": "; ".join(x for x in (_entry(book, "patterns", "layouts", "Film: title card"), _entry(book, "patterns", "layouts", "Film: product moment"),
                                               _entry(book, "patterns", "layouts", "Film: end card")) if x),
        "dataviz_palette": ((book.get("foundations") or {}).get("dataviz") or {}).get("categorical") or [],
    }
    return {k: v.strip() if isinstance(v, str) else v for k, v in pick.items() if v}


def css_tokens(book: dict | None) -> dict[str, str]:
    """Extra CSS variables the brand book adds to the collateral tokens: chart colours and the elevation scale."""
    if not book:
        return {}
    found = book.get("foundations") or {}
    out = {f"--chart-{i + 1}": c for i, c in enumerate((found.get("dataviz") or {}).get("categorical") or [])}
    out.update({f"--shadow-{e['name']}": e["shadow"] for e in found.get("elevation") or [] if e.get("name") and e.get("shadow")})
    return out


# --- export -------------------------------------------------------------------------------------------------------

def _md_value(value) -> str:
    return "\n".join(f"- {x}" for x in value) if isinstance(value, list) else str(value)


def markdown(system: cd.DesignSystem, book: dict) -> dict[str, str]:
    """brand.md, foundations.md, components.md, patterns.md: the brand book as documents a team can keep."""
    b = BrandBook.model_validate(book or {})
    badge = {"guide": "from the guide", "inferred": "suggested", "computed": "calculated", "edited": "edited"}
    docs = {}
    for s in b.sections:
        parts = [f"# {s.title}", ""]
        for g in s.groups:
            parts += [f"## {g.title}", ""]
            for e in g.entries:
                parts += [f"**{e.label}** _({badge.get(e.source, e.source)})_", "", _md_value(e.value), ""]
        docs[f"{s.id}.md"] = "\n".join(parts)
    f = b.foundations or {}
    lines = [f"# Foundations: {system.name}", "", "## Colour", ""]
    for name, steps in (f.get("palettes") or {}).items():
        lines += [f"### {name.title()}", "", "| Step | Hex |", "| --- | --- |", *[f"| {k} | `{v}` |" for k, v in steps.items()], ""]
    for mode, roles in (f.get("semantic") or {}).items():
        lines += [f"### {mode.title()} roles", "", "| Role | Hex |", "| --- | --- |", *[f"| {k} | `{v}` |" for k, v in roles.items()], ""]
    dv = f.get("dataviz") or {}
    lines += ["### Data visualisation", "", "Categorical: " + ", ".join(f"`{c}`" for c in dv.get("categorical") or []),
              "", "Sequential: " + ", ".join(f"`{c}`" for c in dv.get("sequential") or []), ""]
    lines += ["### Contrast", "", "| Text | Background | Ratio | 4.5:1 |", "| --- | --- | --- | --- |",
              *[f"| {x['fg']} | {x['bg']} | {x['ratio']} | {'pass' if x['pass'] else 'fail'} |" for x in f.get("contrast") or []], ""]
    lines += ["## Typography", "", "| Role | Font | Size | Line height | Weight | Tracking |", "| --- | --- | --- | --- | --- | --- |",
              *[f"| {x['role']} | {x['font'].split(',')[0]} | {x['size']} | {x['line_height']} | {x['weight']} | {x['tracking']}em |" for x in f.get("type_scale") or []], ""]
    lines += ["## Space", "", ", ".join(f"{x['name']} {x['px']}px" for x in f.get("space") or []), "",
              "## Radius", "", ", ".join(f"{x['name']} {x['px']}px" for x in f.get("radius") or []), "",
              "## Elevation", "", *[f"- **{x['name']}**: `{x['shadow']}`" for x in f.get("elevation") or []], "",
              "## Motion", "", *[f"- {x['name']}: {x['ms']} ms" for x in (f.get("motion") or {}).get("durations") or []],
              *[f"- {x['name']}: `{x['curve']}`" for x in (f.get("motion") or {}).get("easings") or []], "",
              *[f"- {x}" for x in (f.get("motion") or {}).get("principles") or []], ""]
    docs["foundations.md"] = "\n".join(lines)
    return docs


def tokens_css(system: cd.DesignSystem, book: dict | None) -> str:
    t = {**cd.tokens(system), **css_tokens(book)}
    found = (book or {}).get("foundations") or {}
    for mode, roles in (found.get("semantic") or {}).items():
        for role, value in roles.items():
            t[f"--{mode}-{role.replace('_', '-')}"] = value
    return ":root {\n" + "\n".join(f"  {k}: {v};" for k, v in t.items()) + "\n}\n"


def export_zip(system: cd.DesignSystem, book: dict | None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in markdown(system, book or {}).items():
            z.writestr(name, text)
        z.writestr("tokens.json", cd.export_json(system) if not book else json.dumps({"system": system.model_dump(), "foundations": (book or {}).get("foundations")}, indent=2))
        z.writestr("tokens.css", tokens_css(system, book))
    return buf.getvalue()


def stamp(inputs: list[dict]) -> dict:
    return {"generated_at": datetime.utcnow().isoformat(timespec="seconds"), "inputs": inputs[:12]}
