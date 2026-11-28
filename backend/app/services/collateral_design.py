"""The workspace's design system for marketing collaterals (Settings → Content design).

One template of fields drives every artifact the marketing pipeline renders: one-pagers, articles, release-note
PDFs, carousels and (through `video_brand`) launch films. It never styles the Loop app itself.

Fields (`DesignSystem`): colours (primary, secondary, deep, accent, ink, muted, surface, background, success,
warning, danger), typography (display and body font from `FONTS` or the workspace's own fonts, heading weight, a
size scale: base size and ratio), shape (corner radius, spacing density, button and card style) and voice (tone,
do, don't). Everything else is derived: a 50-900 primary scale, neutrals, hairlines, gradients, the type and space
scales, the CSS variables the stylesheets read (`tokens`). `overrides` pins exact token values.

Versions (AC-4629): every save is a numbered version (`design_system_versions`); outputs record the version they
were made with (`version()`), and an earlier version can be restored. Workspace fonts (uploaded files or Google
Fonts) are `services/brand_fonts.py`.

Where it comes from (`source`): "loop-default" (nothing saved: Loop's own branding), "ai" (filled from an uploaded
brand guide by `draft_from_pdf`, then reviewed), "custom" (edited by hand) or "seed" (a workspace seed).
Stored in the workspace profile under `collateral_design`.

Rendering: `css()` returns the embedded @font-face rules and an `html:root{...}` block. `html:root` outranks the
stylesheets' own `:root`, so wherever it sits in the page the design system wins.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from typing import Literal

from pydantic import BaseModel, Field, field_validator

log = logging.getLogger(__name__)

FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# Fonts a collateral can use. Embedded faces travel inside every PDF and slide; "helvetica" is the system stack.
FONTS: dict[str, dict] = {
    "figtree": {"label": "Figtree", "family": "Figtree", "files": [("Figtree-Variable.ttf", "300 900", "normal")], "fallback": "Inter, Arial, sans-serif"},
    "inter": {"label": "Inter", "family": "Inter", "files": [("Inter-Variable.ttf", "100 900", "normal")], "fallback": "Arial, sans-serif"},
    "nunito": {"label": "Nunito", "family": "Nunito", "files": [("Nunito-Regular.ttf", "400", "normal"), ("Nunito-Bold.ttf", "700", "normal")], "fallback": "Arial, sans-serif"},
    "instrument_serif": {"label": "Instrument Serif", "family": "Instrument Serif", "files": [("InstrumentSerif-Regular.ttf", "400", "normal"), ("InstrumentSerif-Italic.ttf", "400", "italic")], "fallback": "Georgia, serif"},
    "helvetica": {"label": "Helvetica Neue (system)", "family": "Helvetica Neue", "files": [], "fallback": "Helvetica, Arial, sans-serif"},
}
COLOR_FIELDS = ("primary", "deep", "accent", "ink", "muted", "surface", "background", "success", "warning", "danger")
OPTIONAL_COLORS = ("secondary",)  # empty = derived (secondary: between primary and accent)
# Type size scale: the body size and the ratio between steps (a "major third" is 1.25).
SCALE_RATIOS = {1.125: "Major second (1.125)", 1.2: "Minor third (1.2)", 1.25: "Major third (1.25)",
                1.333: "Perfect fourth (1.333)", 1.414: "Augmented fourth (1.414)", 1.5: "Perfect fifth (1.5)"}
DENSITIES = {"compact": 0.8, "regular": 1.0, "comfortable": 1.25}
BUTTON_STYLES = ("pill", "rounded", "square")
CARD_STYLES = ("outline", "shadow", "filled")
WORKSPACE_FONT = re.compile(r"^ws-[a-z0-9-]{1,50}$")
COLOR_HELP = {
    "primary": "The main brand colour: highlights, links, key numbers.",
    "secondary": "A second brand colour for charts, tags and alternate panels. Empty: a mix of primary and accent.",
    "deep": "A dark brand colour for heroes, footers and dark slides.",
    "accent": "A small secondary highlight: dots, tags, one detail per page.",
    "ink": "Body text.",
    "muted": "Secondary text and captions.",
    "surface": "Light panels and tinted backgrounds.",
    "background": "The page itself.",
    "success": "Positive status.", "warning": "Caution status.", "danger": "Negative status.",
}


class Colors(BaseModel):
    primary: str
    secondary: str = ""
    deep: str
    accent: str
    ink: str
    muted: str
    surface: str
    background: str = "#FFFFFF"
    success: str = "#1E7A4C"
    warning: str = "#B26A00"
    danger: str = "#C4352B"

    @field_validator("secondary")
    @classmethod
    def optional_color(cls, value: str) -> str:
        return cls.hex_color(value) if str(value or "").strip() else ""

    @field_validator(*COLOR_FIELDS)
    @classmethod
    def hex_color(cls, value: str) -> str:
        value = str(value or "").strip()
        if re.fullmatch(r"#?[0-9a-fA-F]{3}", value):
            value = "#" + "".join(ch * 2 for ch in value.lstrip("#"))
        value = value if value.startswith("#") else "#" + value
        if not HEX.match(value):
            raise ValueError("Use a colour like #3366CC.")
        return value.upper()


class Typography(BaseModel):
    display: str = "figtree"
    body: str = "inter"
    heading_weight: int = Field(default=700, ge=400, le=900)
    # Letter-spacing of display type in em (a guide's "-2px at 72px" is about -0.03).
    display_tracking: float = Field(default=-0.02, ge=-0.08, le=0.08)
    # The guide's own typeface names, tried first where installed (e.g. "Helvetica Now Display"); the embedded
    # `display` / `body` font is the guaranteed fallback.
    display_family: str = Field(default="", max_length=60)
    body_family: str = Field(default="", max_length=60)
    # Size scale (AC-4629): body size in px at document scale and the ratio between heading steps.
    base_size: float = Field(default=13.5, ge=11, le=20)
    scale: float = Field(default=1.25)

    @field_validator("scale")
    @classmethod
    def known_ratio(cls, value: float) -> float:
        value = round(float(value), 3)
        if value not in SCALE_RATIOS:
            raise ValueError("Choose one of the scale ratios.")
        return value

    @field_validator("display_family", "body_family")
    @classmethod
    def family_name(cls, value: str) -> str:
        value = " ".join(str(value or "").split())
        return value if re.fullmatch(r"[A-Za-z0-9 .&-]{0,60}", value) else ""
    @field_validator("display", "body")
    @classmethod
    def known_font(cls, value: str) -> str:
        # A built-in font, or one of the workspace's own (`ws-<id>`, checked against its fonts when saved).
        if value not in FONTS and not WORKSPACE_FONT.match(str(value or "")):
            raise ValueError("Choose one of the available fonts.")
        return value


class Shape(BaseModel):
    # Card corner radius at slide and screen scale (a guide's card radius); A4 documents use about half.
    radius: int = Field(default=16, ge=0, le=40)
    # Spacing density (AC-4629): how much room blocks, cards and cells get.
    density: str = "regular"
    # Button (calls to action, pills) and card styles.
    button: str = "pill"
    card: str = "outline"

    @field_validator("density")
    @classmethod
    def known_density(cls, value: str) -> str:
        if value not in DENSITIES:
            raise ValueError("Choose compact, regular or comfortable.")
        return value

    @field_validator("button")
    @classmethod
    def known_button(cls, value: str) -> str:
        if value not in BUTTON_STYLES:
            raise ValueError("Choose a pill, rounded or square button.")
        return value

    @field_validator("card")
    @classmethod
    def known_card(cls, value: str) -> str:
        if value not in CARD_STYLES:
            raise ValueError("Choose an outline, shadow or filled card.")
        return value


class Voice(BaseModel):
    tone: str = Field(default="", max_length=400)
    do: list[str] = Field(default_factory=list, max_length=8)
    dont: list[str] = Field(default_factory=list, max_length=8)
    # The brand's language: the ideas its content should evoke (e.g. "Precision", "Human + automation").
    keywords: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("do", "dont", "keywords")
    @classmethod
    def short_lines(cls, value: list[str]) -> list[str]:
        return [" ".join(str(v).split())[:160] for v in value if str(v).strip()][:8]


class Effects(BaseModel):
    """What the brand allows on screen, as rules every renderer follows (a guide's "no gradients, shadows only for
    dialogs, sentence case"). The defaults allow everything: a brand that says nothing is not restricted."""
    gradients: bool = True
    shadows: Literal["none", "dialogs", "soft", "rich"] = "soft"
    label_case: Literal["upper", "sentence"] = "upper"
    accent: Literal["any", "brand-only"] = "any"  # brand-only: the accent colour is for the logo and brand fields, not UI
    # a dark surface the brand uses as a ground (films' dark styles stand on it); "" = derived from the primary colour,
    # never the text colour
    dark_ground: str = Field(default="", pattern=r"^(#[0-9A-Fa-f]{6})?$")


class DesignSystem(BaseModel):
    name: str = Field(default="Loop", min_length=1, max_length=60)
    colors: Colors
    typography: Typography = Field(default_factory=Typography)
    shape: Shape = Field(default_factory=Shape)
    voice: Voice = Field(default_factory=Voice)
    effects: Effects = Field(default_factory=Effects)
    notes: str = Field(default="", max_length=1500)
    # Exact CSS token values that win over the derived ones (e.g. a hand-tuned palette). Keys are token names.
    overrides: dict[str, str] = Field(default_factory=dict)

    @field_validator("overrides")
    @classmethod
    def safe_overrides(cls, value: dict[str, str]) -> dict[str, str]:
        clean = {}
        for key, val in (value or {}).items():
            if re.fullmatch(r"--[a-z0-9-]{1,40}", str(key)) and re.fullmatch(r"[#a-zA-Z0-9 ,.()%\"'-]{1,300}", str(val)) and "url(" not in str(val).lower():
                clean[str(key)] = str(val)
        return clean


# Loop's own branding: ink and warm stone, with Ember as the signature (frontend/app/ui/tokens.ts).
LOOP_DEFAULT = DesignSystem(
    name="Loop",
    colors=Colors(primary="#F05A28", deep="#1B1A1F", accent="#F5A524", ink="#1B1A1F", muted="#67625B",
                  surface="#F7F5F2", background="#FFFFFF", success="#1E7A4C", warning="#8F5600", danger="#C4352B"),
    typography=Typography(display="figtree", body="figtree", heading_weight=700),
    shape=Shape(radius=16),
    voice=Voice(tone="Plain, confident and specific. Short sentences a new team member understands on first read.",
                do=["Lead with the customer's problem", "Use everyday words", "Name concrete outcomes the evidence supports"],
                dont=["Hype words like seamless or revolutionary", "Invented numbers", "Internal code names"]),
)


# --- colour maths --------------------------------------------------------------------------------------------

def _rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    """`t` of the way from colour a to colour b."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def _alpha(color: str, opacity: float) -> str:
    r, g, b = _rgb(color)
    return f"rgba({r},{g},{b},{opacity:g})"


def _luminance(color: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def font_spec(font_id: str) -> dict:
    """A built-in font, or one of the active workspace's own fonts (`ws-<id>`, services/brand_fonts.py)."""
    if font_id in FONTS:
        return FONTS[font_id]
    if WORKSPACE_FONT.match(str(font_id or "")):
        try:
            from app.services.brand_fonts import workspace_fonts

            spec = workspace_fonts().get(font_id)
            if spec:
                return spec
        except Exception:
            log.exception("workspace font %s could not be read", font_id)
    return FONTS["inter"]


def font_stack(font_id: str, family: str = "") -> str:
    spec = font_spec(font_id)
    first = f'"{family}", ' if family and family.lower() != spec["family"].lower() else ""
    return f'{first}"{spec["family"]}", {spec["fallback"]}'


def tokens(ds: DesignSystem | None = None) -> dict[str, str]:
    """Every CSS variable the collateral stylesheets read (brief.css, deck.css, the one-pager), derived from the
    design system, then `overrides`."""
    ds = ds or get()
    c = ds.colors
    white, black = "#FFFFFF", "#000000"
    scale = {50: mix(c.primary, white, .93), 100: mix(c.primary, white, .84), 200: mix(c.primary, white, .68),
             300: mix(c.primary, white, .5), 400: mix(c.primary, white, .25), 500: c.primary,
             600: mix(c.primary, c.deep, .25), 700: mix(c.primary, c.deep, .5), 800: mix(c.primary, c.deep, .75), 900: c.deep}
    neutral = {900: c.ink, 800: mix(c.ink, white, .02), 700: mix(c.ink, white, .04), 600: mix(c.ink, white, .06),
               500: mix(c.ink, white, .08), 400: mix(c.ink, c.muted, .5), 300: c.muted, 200: mix(c.muted, white, .4),
               100: mix(c.muted, white, .62), 50: mix(c.ink, white, .92)}
    radius = ds.shape.radius
    out = {f"--primary-{k}": v for k, v in scale.items()}
    out |= {f"--neutral-{k}": v for k, v in neutral.items()}
    out |= {
        "--tertiary-100": mix(c.primary, white, .82), "--tertiary-200": mix(c.primary, white, .72), "--tertiary-300": mix(c.primary, white, .6),
        "--accent-cyan": c.accent, "--accent-yellow": c.warning,
        "--accent-1": mix(c.primary, white, .1), "--accent-2": c.warning, "--accent-3": c.success, "--accent-4": c.danger,
        "--accent-5": c.warning, "--accent-6": c.accent,
        "--success": c.success, "--warning": c.warning, "--error": c.danger, "--info": "var(--primary-400)",
        "--status-success": c.success, "--status-warning": c.warning, "--status-error": c.danger, "--status-info": "var(--info)",
        "--hairline": mix(c.deep, white, .89), "--hairline-strong": mix(c.deep, white, .8), "--tint": mix(c.surface, c.background, .55),
        "--paper": c.background,
        "--text-primary": "var(--neutral-900)", "--text-secondary": "var(--neutral-500)", "--text-inverse": mix(c.background, c.ink, .05),
        "--text-brand": "var(--primary-500)",
        "--glow-hero": "radial-gradient(115% 85% at 80% -12%, var(--primary-500) 0%, color-mix(in srgb, var(--primary-500) 55%, transparent) 26%, "
                       "color-mix(in srgb, var(--primary-500) 0%, transparent) 62%)",
        "--glow-panel": "radial-gradient(85% 130% at 92% 115%, var(--primary-700) 0%, color-mix(in srgb, var(--primary-700) 0%, transparent) 62%)",
        "--grad-dark": "linear-gradient(157deg, var(--primary-500) 0%, var(--primary-500) 22%, var(--neutral-500) 100%)",
        "--display": font_stack(ds.typography.display, ds.typography.display_family),
        "--body": font_stack(ds.typography.body, ds.typography.body_family),
        "--heading-weight": str(ds.typography.heading_weight), "--display-tracking": f"{ds.typography.display_tracking:g}em",
        "--radius": f"{radius}px", "--r": f"{round(radius / 2)}px", "--r-sm": f"{max(0, round(radius * .35))}px",
        # One-pager extras: darker steps of the deep colour, a cool grey for quiet lines and icons.
        "--ds-deep-2": mix(c.deep, black, .4), "--ds-deep-3": mix(c.deep, black, .75), "--ds-rule": mix(c.deep, white, .89),
        "--ds-soft-line": mix(c.primary, white, .55),
        "--ds-line": mix(c.deep, white, .82), "--ds-quiet": mix(mix(c.muted, c.deep, .3), white, .3), "--ds-quiet-2": mix(mix(c.muted, c.deep, .2), white, .45),
        "--ds-tint": mix(c.surface, white, .5), "--ds-ink-2": "var(--neutral-500)", "--ds-text-2": "var(--neutral-400)",
    }
    out |= _secondary(c) | _type_scale(ds.typography) | _space(ds.shape) | _components(ds.shape)
    out.update(ds.overrides)
    return out


# Today's document sizes (brief.css) for the default scale; a changed scale replaces them.
DEFAULT_BASE, DEFAULT_RATIO = 13.5, 1.25
# Document roles: (step on the scale from the body size, line-height factor).
TYPE_ROLES = {"h1": (4.2, 1.1), "stat": (3, 1.15), "h2": (2.4, 1.26), "h3": (0.5, 1.33), "lede": (0.3, 1.58),
              "body": (0, 1.52), "small": (-0.35, 1.48), "table": (-0.55, 1.46), "label": (-1.15, 1.43)}
# Today's density values (brief.css :root) at "regular".
SPACE_BASE = {"--gap": 20, "--card-pad-y": 15, "--card-pad-x": 17, "--cell-pad-y": 9, "--cell-pad-x": 13,
              "--step-pad-y": 11, "--step-pad-x": 16}


def _px(value: float) -> str:
    return f"{round(value * 2) / 2:g}px"


def _secondary(c: Colors) -> dict[str, str]:
    return {"--secondary": c.secondary or mix(c.primary, c.accent, .5)}


def _type_scale(t: Typography) -> dict[str, str]:
    """The size scale (AC-4629): `--fs-xs` … `--fs-4xl` for every page, and, once the scale differs from the default,
    the document roles the stylesheets read (`--fs-h1`, `--lh-h1` …)."""
    base, ratio = t.base_size, t.scale
    out = {f"--fs-{name}": _px(base * ratio ** step) for name, step in
           (("xs", -2), ("sm", -1), ("base", 0), ("lg", 1), ("xl", 2), ("2xl", 3), ("3xl", 4), ("4xl", 5))}
    if (base, ratio) != (DEFAULT_BASE, DEFAULT_RATIO):
        for role, (step, leading) in TYPE_ROLES.items():
            size = base * ratio ** step
            out[f"--fs-{role}"] = _px(size)
            out[f"--lh-{role}"] = _px(size * leading)
    return out


def _space(shape: Shape) -> dict[str, str]:
    """Spacing density (AC-4629): an 8 px unit scaled by the density; documents' block, card and cell padding follow
    it once the density is not "regular"."""
    factor = DENSITIES.get(shape.density, 1.0)
    out = {"--space-unit": _px(8 * factor)} | {f"--space-{n}": _px(4 * n * factor) for n in (1, 2, 3, 4, 6, 8, 12)}
    if factor != 1.0:
        out |= {key: _px(value * factor) for key, value in SPACE_BASE.items()}
    return out


def _components(shape: Shape) -> dict[str, str]:
    """Button and card styles (AC-4629) as tokens the stylesheets and AI-written pages use."""
    button = {"pill": "999px", "rounded": f"{max(4, round(shape.radius / 2))}px", "square": "0px"}[shape.button]
    card = {
        "outline": ("1px solid var(--hairline)", "none", "var(--paper)"),
        "shadow": ("1px solid transparent", "0 6px 20px color-mix(in srgb, var(--neutral-900) 12%, transparent)", "var(--paper)"),
        "filled": ("1px solid transparent", "none", "var(--tint)"),
    }[shape.card]
    return {"--btn-radius": button, "--r-pill": button, "--card-border": card[0], "--card-shadow": card[1], "--card-bg": card[2]}


def _font_faces(ds: DesignSystem) -> str:
    """@font-face rules with the font files embedded (built-in fonts and the workspace's own)."""
    faces, seen = [], set()
    for font_id in (ds.typography.display, ds.typography.body):
        spec = font_spec(font_id)
        if not spec or spec["family"] in seen:
            continue
        seen.add(spec["family"])
        for name, weight, style in spec["files"]:
            path = name if isinstance(name, Path) else FONT_DIR / name
            if not path.is_file():
                continue
            ext = path.suffix.lstrip(".").lower()
            fmt = {"woff2": "woff2", "woff": "woff", "otf": "opentype"}.get(ext, "truetype")
            mime = {"woff2": "font/woff2", "woff": "font/woff", "otf": "font/otf"}.get(ext, "font/ttf")
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            faces.append(f'@font-face{{font-family:"{spec["family"]}";src:url(data:{mime};base64,{b64}) format("{fmt}");'
                         f"font-weight:{weight};font-style:{style};font-display:block;}}")
    return "\n".join(faces)


def css(ds: DesignSystem | None = None, *, fonts: bool = True) -> str:
    """Embedded fonts plus the design tokens (`html:root` beats a stylesheet's `:root` in any order); the saved system
    also carries its brand book's chart colours and elevation (`--chart-N`, `--shadow-*`)."""
    from app.services.brand_book import css_tokens

    extra = css_tokens(stored().get("brand_book")) if ds is None else {}
    ds = ds or get()
    body = ";".join(f"{key}:{value}" for key, value in {**tokens(ds), **extra}.items())
    return (_font_faces(ds) + "\n" if fonts else "") + f"html:root{{{body}}}"


# --- storage ---------------------------------------------------------------------------------------------

def stored() -> dict:
    from app.services.profile import load_profile

    value = load_profile().get("collateral_design")
    return value if isinstance(value, dict) else {}


def get() -> DesignSystem:
    """The workspace's saved design system, else Loop's default."""
    raw = stored()
    if raw.get("system"):
        try:
            return DesignSystem.model_validate(raw["system"])
        except Exception:
            log.exception("saved collateral design system is invalid; using the default")
    return LOOP_DEFAULT


def source() -> str:
    raw = stored()
    if raw.get("system"):
        return str(raw.get("source") or "custom")
    return "loop-default"


def default_system() -> DesignSystem:
    """What Reset goes back to: Loop's default."""
    return LOOP_DEFAULT


KEEP = object()  # save(brand_book=KEEP): leave the saved brand book as it is


def version() -> int:
    """The design system version new outputs are made with (0 = Loop's default, never saved)."""
    try:
        return int(stored().get("version") or 0)
    except (TypeError, ValueError):
        return 0


def _record(db, system: dict, *, source: str, actor: str, file_name: str) -> int:
    """Add the next numbered version (AC-4629) and return its number."""
    from sqlalchemy import func

    from app.models import DesignSystemVersion

    latest = db.query(func.max(DesignSystemVersion.version)).scalar() or 0
    number = max(int(latest), version()) + 1
    db.add(DesignSystemVersion(version=number, system=system, source=source[:32], file_name=file_name[:200],
                               created_by=(actor or "")[:320], created_at=datetime.utcnow()))
    db.flush()
    return number


def save(db, system: DesignSystem, *, source: str, actor: str = "", file_name: str = "", brand_book=KEEP,
         brand_book_meta: dict | None = None) -> dict:
    """Save the design system as the next numbered version (AC-4629). The brand book (services/brand_book.py) is kept
    (KEEP), replaced (a dict) or removed (None)."""
    from app.services.brand_book import BrandBook
    from app.workspaces import save_profile

    previous = stored()
    if brand_book is KEEP:
        book, brand_book_meta = previous.get("brand_book"), previous.get("brand_book_meta")
    else:
        book = BrandBook.model_validate(brand_book).model_dump() if brand_book else None
        brand_book_meta = brand_book_meta if book else None
    number = _record(db, system.model_dump(), source=source, actor=actor, file_name=file_name)
    value = {"system": system.model_dump(), "source": source, "file_name": file_name[:200], "version": number,
             "updated_at": datetime.utcnow().isoformat(timespec="seconds"), "updated_by": actor,
             "brand_book": book, "brand_book_meta": brand_book_meta}
    save_profile(db, {"collateral_design": value}, actor=actor or "design-system")
    return value


def reset(db, *, actor: str = "") -> None:
    """Back to Loop's default; the reset is a version of its own (its system is empty)."""
    from app.workspaces import save_profile

    number = _record(db, {}, source="loop-default", actor=actor, file_name="")
    save_profile(db, {"collateral_design": {"version": number, "updated_by": actor,
                                            "updated_at": datetime.utcnow().isoformat(timespec="seconds")}},
                 actor=actor or "design-system")


def versions(db, limit: int = 30) -> list[dict]:
    from app.models import DesignSystemVersion

    rows = db.query(DesignSystemVersion).order_by(DesignSystemVersion.version.desc()).limit(limit).all()
    return [{"version": r.version, "source": r.source, "file_name": r.file_name, "created_by": r.created_by,
             "created_at": r.created_at.isoformat() if r.created_at else None, "default": not r.system} for r in rows]


def restore(db, number: int, *, actor: str = "") -> dict | None:
    """Make an earlier version current again, as a new version (history is never rewritten)."""
    from app.models import DesignSystemVersion

    row = db.query(DesignSystemVersion).filter(DesignSystemVersion.version == int(number)).one_or_none()
    if row is None:
        return None
    if not row.system:
        reset(db, actor=actor)
        return stored()
    return save(db, DesignSystem.model_validate(row.system), source=f"restored-v{row.version}"[:32], actor=actor,
                file_name=row.file_name)


def contrast_warnings(ds: DesignSystem) -> list[str]:
    """Pairs people read on every output, below WCAG AA (4.5:1 text, 3:1 large text and links)."""
    c, white = ds.colors, "#FFFFFF"
    checks = [
        (c.ink, c.background, 4.5, "Body text (ink) on the page background"),
        (c.ink, c.surface, 4.5, "Body text (ink) on light panels (surface)"),
        (c.muted, c.background, 4.5, "Secondary text (muted) on the page background"),
        (white, c.deep, 4.5, "White text on the deep colour (heroes, footers)"),
        (white, c.primary, 3.0, "White text on the primary colour (buttons, pills)"),
        (c.primary, c.background, 3.0, "Primary-coloured links and numbers on the page background"),
    ]
    return [f"{label} is {contrast(a, b):.1f}:1, below {need:g}:1." for a, b, need, label in checks if contrast(a, b) < need]


def out() -> dict:
    """The page's view: fields, where they came from, derived tokens and the choices the editor offers."""
    ds, raw = get(), stored()
    t = tokens(ds)
    warnings = contrast_warnings(ds)
    from app.services.brand_fonts import fonts_out

    return {
        "system": ds.model_dump(), "source": source(), "file_name": raw.get("file_name") or "",
        "updated_at": raw.get("updated_at") or "", "updated_by": raw.get("updated_by") or "",
        "default": default_system().model_dump(), "loop_default": LOOP_DEFAULT.model_dump(),
        "scale": {k.split("-")[-1]: v for k, v in t.items() if k.startswith("--primary-")},
        "fonts": [{"id": key, "label": spec["label"], "embedded": bool(spec["files"]), "own": False} for key, spec in FONTS.items()]
                 + fonts_out(),
        "version": version(), "scale_ratios": [{"value": k, "label": v} for k, v in SCALE_RATIOS.items()],
        "densities": list(DENSITIES), "button_styles": list(BUTTON_STYLES), "card_styles": list(CARD_STYLES),
        "type_scale": {k.removeprefix("--fs-"): v for k, v in t.items() if k in {f"--fs-{n}" for n in ("xs", "sm", "base", "lg", "xl", "2xl", "3xl", "4xl")}},
        "color_help": COLOR_HELP, "warnings": warnings,
        "brand_book": raw.get("brand_book") or None, "brand_book_meta": raw.get("brand_book_meta") or None,
        "applies_to": ["One-pagers", "Articles", "Release-note PDFs", "LinkedIn carousels", "Launch films"],
    }


def video_brand(ds: DesignSystem | None = None) -> dict:
    """The film renderer's palette (render/remotion reads it from the composition props)."""
    ds = ds or get()
    t = tokens(ds)
    c = ds.colors
    return {"primary": c.primary, "deep": c.deep, "accent": c.accent, "ink": c.ink, "muted": c.muted, "surface": c.surface,
            "background": c.background, "soft": t["--primary-50"], "soft2": t["--primary-100"], "line": t["--primary-200"],
            "success": c.success, "warning": c.warning, "danger": c.danger,
            "display": font_spec(ds.typography.display)["family"], "body": font_spec(ds.typography.body)["family"],
            "radius": ds.shape.radius, "effects": ds.effects.model_dump(), "dark_ground": ds.effects.dark_ground, "fonts": _film_fonts(ds)}


def _film_fonts(ds: DesignSystem) -> list[dict]:
    """The workspace's own font files the film loads (AC-4629): family, staged file (marketing_video.design_font_files),
    weight and style. Built-in fonts are not listed: the film knows them."""
    out = []
    for font_id in dict.fromkeys((ds.typography.display, ds.typography.body)):
        spec = font_spec(font_id)
        for name, weight, style in spec.get("files", []):
            if isinstance(name, Path):
                out.append({"family": spec["family"], "file": f"brand-fonts/{font_id}-{weight.replace(' ', '_')}-{style}{name.suffix.lower()}",
                            "weight": weight, "style": style})
    return out


# --- create with AI from a brand guide ---------------------------------------------------------------------

MAX_PDF_BYTES = 25 * 1024 * 1024
PAGES_READ, PAGES_SEEN = 40, 6
MAX_IMAGES = 8
IMAGE_EDGE = 1568  # longest side in px: vision models downscale anything larger


def _page_images(page, room: int) -> list[dict]:
    """One page as model-sized PNGs: a whole-page overview, plus readable tiles when the page is a large canvas
    (design tools often export a whole design system as one huge page, whose swatches vanish when shrunk)."""
    import fitz  # PyMuPDF

    def shot(clip) -> dict:
        zoom = min(2.0, IMAGE_EDGE / max(clip.width, clip.height))
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip)
        return {"mime": "image/png", "data": base64.b64encode(pix.tobytes("png")).decode("ascii")}

    rect = page.rect
    out = [shot(rect)]
    longest = max(rect.width, rect.height)
    if longest > 2 * IMAGE_EDGE and room > 1:
        cols = 2 if rect.width > rect.height * 0.6 else 1
        rows = max(1, min((room - 1) // cols, round(rect.height / (rect.width / cols))))
        w, h = rect.width / cols, rect.height / rows
        pad_x, pad_y = w * 0.08, h * 0.08  # overlap, so a swatch or spec cut at one edge is whole in the next tile
        for r in range(rows):
            for c in range(cols):
                if len(out) < room:
                    out.append(shot(fitz.Rect(max(rect.x0, rect.x0 + c * w - pad_x), max(rect.y0, rect.y0 + r * h - pad_y),
                                              min(rect.x1, rect.x0 + (c + 1) * w + pad_x), min(rect.y1, rect.y0 + (r + 1) * h + pad_y))))
    return out[:max(room, 0)]

PDF_PROMPT = """You turn a company's brand guidelines into a design system for its marketing collaterals (one-pagers,
articles, carousels, release-note PDFs, short launch films). Read `text` (extracted from the guide), `colors_found`
(colours used in the PDF, most frequent first) and the attached page images.

Return {"name", "colors": {primary, deep, accent, ink, muted, surface, background, success, warning, danger},
"typography": {"display", "body", "heading_weight"}, "shape": {"radius"}, "voice": {"tone", "do", "dont"},
"notes", "fonts_named": [...], "exact": {...}}.
- Colours: #RRGGBB, taken from the guide. primary = the main brand colour. deep = a dark brand colour that white text
  reads on (for heroes and dark slides; derive a darker shade of primary only if the guide has none). accent = a
  secondary highlight. ink = body text colour (near black). muted = secondary text. surface = a light tint for
  panels. background = page colour (usually white). success/warning/danger: from the guide, else sensible ones.
- typography: if the guide has separate systems (e.g. "website" and "marketing" typography), use the MARKETING one.
  display / body: the closest of `available_fonts` (ids) to its display and body typefaces; display_family /
  body_family: those typefaces' exact names as the guide writes them ("Helvetica Now Display"). heading_weight:
  the weight of its headings (400-900). fonts_named lists every typeface the guide names.
- shape.radius: the corner radius of cards and panels in px as the guide specifies them (e.g. its elevation or card
  specs), else 0 for sharp, 8-12 soft, 16-24 round.
- voice: tone in one or two sentences, up to 6 do and 6 don't lines, only from the guide's own guidance.
- typography.display_tracking: display letter-spacing in em (a guide's "-2px" on 72px type is about -0.03); 0 if none.
- voice.keywords: the brand-language words or phrases the guide lists (up to 10).
- exact: the exact shades the guide specifies, only those it names: {"primary_scale": {"50".."900": hex},
  "neutral_scale": {"50".."900": hex}, "tertiary": {"100","200","300": hex}, "accents": [hex, ...] (the guide's
  numbered accent colours in its order, up to 6), "info": hex (its info/status-info colour), "text_secondary",
  "text_inverse", "gradient_dark": [from, to], "gradient_light": [from, to]}. Omit anything the guide does not give.
- notes: anything a designer must respect (logo clear space, colour ratios, imagery rules, elevation and shadow
  styles, spacing rules), max 8 short lines.
Never invent rules the guide does not support; leave voice lists empty when it says nothing.
"""


def _pdf_inputs(data: bytes) -> tuple[str, list[str], list[dict]]:
    """Text of the first pages, the colours the PDF uses (most frequent first) and small page images."""
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        if doc.needs_pass:
            raise ValueError("The PDF is password protected. Upload an unprotected copy.")
        text_parts, counts = [], {}
        for page in doc.pages(0, min(PAGES_READ, doc.page_count)):
            text_parts.append(page.get_text("text"))
            for drawing in page.get_drawings()[:400]:
                for key in ("fill", "color"):
                    rgb = drawing.get(key)
                    if rgb and len(rgb) == 3:
                        counts[_hex(tuple(v * 255 for v in rgb))] = counts.get(_hex(tuple(v * 255 for v in rgb)), 0) + 1
            for block in page.get_text("dict").get("blocks", [])[:200]:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        color = "#%06X" % int(span.get("color", 0))
                        counts[color] = counts.get(color, 0) + 1
        images = []
        for page in doc.pages(0, min(PAGES_SEEN, doc.page_count)):
            images += _page_images(page, room=MAX_IMAGES - len(images))
            if len(images) >= MAX_IMAGES:
                break
    finally:
        doc.close()
    text = re.sub(r"[ \t]+", " ", "\n".join(text_parts))[:40000]
    colors = [c for c, _ in sorted(counts.items(), key=lambda kv: -kv[1]) if c not in ("#FFFFFF", "#000000")][:24]
    return text, colors, images


def draft_from_pdf(data: bytes, file_name: str = "") -> dict:
    """A design system filled in by AI from a brand guide PDF. Not saved: the page shows it for review."""
    from app.clients.llm import chat_json

    if not data[:5] == b"%PDF-":
        raise ValueError("Upload a PDF file.")
    if len(data) > MAX_PDF_BYTES:
        raise ValueError("The PDF is larger than 25 MB. Upload a smaller copy (the brand guide pages are enough).")
    text, colors, images = _pdf_inputs(data)
    if not text.strip() and not images:
        raise ValueError("No pages could be read from this PDF.")
    payload = {"file_name": file_name, "text": text, "colors_found": colors,
               "available_fonts": {key: spec["label"] for key, spec in FONTS.items()}}
    repair = ""
    for _ in range(2):
        raw = chat_json("marketing_manager", PDF_PROMPT, {**payload, "repair": repair}, max_chars=60000, timeout=180, images=images)
        try:
            system = _coerce(raw)
            return {"system": system.model_dump(), "fonts_named": [str(f)[:60] for f in (raw.get("fonts_named") or [])][:6],
                    "colors_found": colors[:12], "file_name": file_name}
        except Exception as exc:
            repair = f"Your answer was not valid: {str(exc)[:600]}. Return every field in the shape asked."
    raise ValueError("The AI could not turn this PDF into a design system. Try a brand guide with its colours and fonts.")


def _coerce(raw) -> DesignSystem:
    if not isinstance(raw, dict):
        raise ValueError("Return a JSON object.")
    typography = dict(raw.get("typography") or {})
    for key in ("display", "body"):
        if typography.get(key) not in FONTS:
            typography[key] = _closest_font(str(typography.get(key) or ""))
    return DesignSystem.model_validate({
        "name": str(raw.get("name") or "Brand")[:60], "colors": raw.get("colors") or {}, "typography": typography,
        "shape": raw.get("shape") or {}, "voice": raw.get("voice") or {}, "effects": raw.get("effects") or {},
        "notes": "\n".join(raw["notes"]) if isinstance(raw.get("notes"), list) else str(raw.get("notes") or "")[:1500],
        "overrides": exact_overrides(raw.get("exact")),
    })


def _hex_or_none(value) -> str | None:
    try:
        return Colors.hex_color(str(value))
    except Exception:
        return None


def _is_yellow(color: str) -> bool:
    r, g, b = _rgb(color)
    return r > 200 and g > 180 and b < 120


def exact_overrides(exact) -> dict[str, str]:
    """The guide's own shades as token overrides, so the collaterals use them instead of derived ones."""
    if not isinstance(exact, dict):
        return {}
    out: dict[str, str] = {}
    for group, prefix in (("primary_scale", "--primary-"), ("neutral_scale", "--neutral-")):
        for step, value in (exact.get(group) or {}).items() if isinstance(exact.get(group), dict) else []:
            if str(step) in {"50", "100", "200", "300", "400", "500", "600", "700", "800", "900"} and (hexv := _hex_or_none(value)):
                out[f"{prefix}{step}"] = hexv
    for step, value in (exact.get("tertiary") or {}).items() if isinstance(exact.get("tertiary"), dict) else []:
        if str(step) in {"100", "200", "300"} and (hexv := _hex_or_none(value)):
            out[f"--tertiary-{step}"] = hexv
    accents = [hexv for v in (exact.get("accents") or [])[:6] if (hexv := _hex_or_none(v))] if isinstance(exact.get("accents"), list) else []
    for n, hexv in enumerate(accents, start=1):
        out[f"--accent-{n}"] = hexv
    yellow = next((h for h in accents if _is_yellow(h)), None)
    if yellow:
        out["--accent-yellow"] = yellow
    if info := _hex_or_none(exact.get("info")):
        out["--info"] = info
    # A guide's UI border colours are strokes, often dark; the collaterals' hairlines stay derived and light.
    for key, token in (("text_secondary", "--text-secondary"), ("text_inverse", "--text-inverse")):
        if hexv := _hex_or_none(exact.get(key)):
            out[token] = hexv
    for key, token in (("gradient_dark", "--grad-dark"), ("gradient_light", "--ds-grad-light")):
        pair = exact.get(key)
        if isinstance(pair, list) and len(pair) == 2 and all(_hex_or_none(v) for v in pair):
            a, b = (_hex_or_none(v) for v in pair)
            out[token] = f"linear-gradient(157deg, {a} 0%, {a} 22%, {b} 100%)" if key == "gradient_dark" else f"linear-gradient(157deg, {a} 0%, {b} 100%)"
    return out


def _closest_font(name: str) -> str:
    lowered = name.lower()
    for key, spec in FONTS.items():
        if key in lowered or spec["family"].lower() in lowered:
            return key
    if any(word in lowered for word in ("serif", "garamond", "times", "georgia", "playfair", "merriweather")) and "sans" not in lowered:
        return "instrument_serif"
    if any(word in lowered for word in ("rounded", "nunito", "quicksand", "poppins", "circular")):
        return "nunito"
    if any(word in lowered for word in ("helvetica", "arial", "neue")):
        return "helvetica"
    return "inter"


# --- preview --------------------------------------------------------------------------------------------------

# A neutral sample (no market, industry or company): the preview shows the design, not anyone's product.
SAMPLE_ONEPAGER = {
    "product": "Workspace", "feature": "Smart reminders", "title": "Get answers without chasing people",
    "dek": "Sends each reminder at the hour the person usually replies.",
    "audience": "Teams that wait on replies from customers or colleagues",
    "problem": {"heading": "Reminders at random times", "text": "Reminders go out whenever someone remembers, so most land when nobody is looking."},
    "solution": {"heading": "Remind when they reply", "text": "Each reminder is sent in the window the person usually answers, inside the hours you allow."},
    "visuals": [{"kind": "diagram", "heading": "How a reminder is timed", "diagram": {"kind": "flow", "nodes": [
        {"label": "No reply", "text": "Request sent at 10:05."}, {"label": "Best window", "text": "Usually replies 16:00 to 17:00."},
        {"label": "Reminder", "text": "Sent at 16:10."}]}}],
    "value": [{"icon": "layers", "title": "More replies", "text": "Reminders land when people look."},
              {"icon": "filter", "title": "Less chasing", "text": "Fewer follow-ups per request."},
              {"icon": "chart", "title": "Within your hours", "text": "Only inside the hours you allow."}],
    "cta": "Turn on smart reminders for your next request",
}


PREVIEW_SIZES = {"onepager": (794, 1123), "post": (1080, 1350), "slide": (1600, 900)}
# A neutral sample post (one carousel slide): the same layout real carousels start from.
SAMPLE_POST = {"slides": [{"layout": "hook", "visual": "statement", "headline": "Get answers without chasing people",
                           "body": "Each reminder goes out when the person usually replies.",
                           "points": ["Request sent", "Best window", "Reply in"]}]}


def _sample_slide(ds: DesignSystem) -> str:
    """A 16:9 sample slide: masthead, headline on the type scale, three cards and a button, all from the tokens."""
    import html as _html

    from app.services.brand import brand_name

    name = _html.escape(brand_name() or ds.name)
    cards = "".join(f'<div class="card"><b>{n}</b><strong>{t}</strong><span>{d}</span></div>' for n, t, d in (
        ("01", "Request", "Ask once, in the tool people already use."), ("02", "Best window", "Loop learns when each person replies."),
        ("03", "Reply", "Answers arrive without a chase.")))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}}body{{background:var(--paper)}}
.page{{width:1600px;height:900px;padding:var(--space-12) calc(var(--space-12) * 1.5);display:flex;flex-direction:column;gap:var(--space-8);
  background:var(--paper);color:var(--text-primary);font-family:var(--body)}}
header{{display:flex;justify-content:space-between;align-items:center;font:600 var(--fs-sm)/1 var(--body);letter-spacing:.12em;
  text-transform:uppercase;color:var(--text-secondary)}}header img{{height:34px}}
h1{{font:var(--heading-weight) calc(var(--fs-4xl) * 1.9)/1.05 var(--display);letter-spacing:var(--display-tracking);color:var(--primary-900);max-width:1150px}}
p.lede{{font-size:calc(var(--fs-lg) * 1.6);line-height:1.45;color:var(--text-secondary);max-width:1050px}}
.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--space-6);margin-top:auto}}
.card{{border:var(--card-border);background:var(--card-bg);box-shadow:var(--card-shadow);border-radius:var(--radius);padding:var(--space-6)}}
.card b{{display:block;font:700 calc(var(--fs-sm) * 1.5)/1 var(--body);color:var(--primary-500);letter-spacing:.08em}}
.card strong{{display:block;margin-top:var(--space-3);font:var(--heading-weight) calc(var(--fs-xl) * 1.45)/1.2 var(--display);color:var(--primary-900)}}
.card span{{display:block;margin-top:var(--space-2);font-size:calc(var(--fs-base) * 1.45);line-height:1.45;color:var(--text-secondary)}}
.cta{{align-self:flex-start;padding:var(--space-3) var(--space-6);border-radius:var(--btn-radius);background:var(--primary-500);color:#fff;
  font:600 calc(var(--fs-base) * 1.45)/1 var(--body)}}.cta i{{font-style:normal;color:var(--secondary)}}
</style></head><body><section class="page"><header><img src="{{{{brand_on_light}}}}" alt="{name}"><span>Product update</span></header>
<h1>Get answers without chasing people</h1><p class="lede">Each reminder goes out at the hour the person usually replies, inside the hours you allow.</p>
<div class="cards">{cards}</div><span class="cta">See how it works <i>→</i></span></section></body></html>"""


def preview_html(ds: DesignSystem | None = None, kind: str = "onepager") -> str:
    """A sample in the design system for the Settings preview (served in a sandboxed frame): an A4 one-pager, a social
    post (one carousel slide) or a 16:9 slide (AC-4629)."""
    from app.services.marketing_onepager import onepager_html
    from app.services.marketing_design import prepare_design

    ds_now = ds or get()
    if kind == "post":
        from app.services.marketing_compositions import carousel_seed

        html, key = carousel_seed(SAMPLE_POST), "linkedin_carousel"
    elif kind == "slide":
        html, key = _sample_slide(ds_now), "feature_image"
    else:
        html, key = onepager_html(SAMPLE_ONEPAGER), "feature_brief"
    try:
        return prepare_design(html, system=ds_now, key=key)
    except Exception:
        log.exception("design system preview could not be prepared")
        return html


def export_json(ds: DesignSystem | None = None) -> str:
    """The template as JSON (fields plus derived tokens), e.g. to hand to an agency."""
    ds = ds or get()
    return json.dumps({"design_system": ds.model_dump(), "tokens": tokens(ds)}, indent=2)
