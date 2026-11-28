"""
Brand theme for Google Docs (release notes, manuals, sheet notes): the workspace's own Design system
(services/collateral_design.py). Colours, heading and body fonts come from it; no company's palette is in code.
"""

# Sizes and page geometry (the same for every workspace; colours and fonts are each workspace's own).
DOCS_LAYOUT = {
    "title_size": 22,
    "h2_size": 14,
    "h3_size": 12,
    "body_size": 11,
    "margin_top": 72.0,
    "margin_bottom": 72.0,
    "margin_left": 72.0,
    "margin_right": 72.0,
    "image_width_pt": 420.0,
}
# Google Docs has no Helvetica; a design system using the system face gets Docs' closest one.
DOCS_FALLBACK_FONT = "Arial"


def _docs_font(key: str) -> str:
    """The family Google Docs can show: a built-in embedded font, or a workspace font taken from Google Fonts (Docs
    has every Google Font); an uploaded font or the system Helvetica fall back to Arial."""
    from app.services.collateral_design import FONTS, font_spec

    font = FONTS.get(key) or (font_spec(key) if key.startswith("ws-") else {})
    if key.startswith("ws-") and font.get("source") != "google":
        return DOCS_FALLBACK_FONT
    return DOCS_FALLBACK_FONT if not font.get("files") else str(font.get("family") or DOCS_FALLBACK_FONT)


def _docs_sizes(typography) -> dict:
    """Heading and body sizes in pt from the design system's size scale (AC-4629); today's sizes for the default."""
    from app.services.collateral_design import DEFAULT_BASE, DEFAULT_RATIO

    if (typography.base_size, typography.scale) == (DEFAULT_BASE, DEFAULT_RATIO):
        return {}
    body = round(11 * typography.base_size / DEFAULT_BASE * 2) / 2
    ratio = typography.scale
    return {"body_size": body, "h3_size": round(body * ratio ** 0.4 * 2) / 2,
            "h2_size": round(body * ratio ** 1.1 * 2) / 2, "title_size": round(body * ratio ** 3.1 * 2) / 2}


def docs_theme() -> dict:
    """The active workspace's Doc theme: hex colours without '#', font families and the shared layout."""
    from app.services import collateral_design as design

    ds = design.get()
    c = ds.colors
    hexs = lambda value: value.lstrip("#").upper()  # noqa: E731
    return {
        **DOCS_LAYOUT,
        "accent": hexs(c.primary),
        "accent_dark": hexs(c.deep),
        "ink": hexs(c.ink),
        "muted": hexs(c.muted),
        "chip_orange_bg": hexs(design.mix(c.primary, "#FFFFFF", 0.9)),
        "chip_orange_tx": hexs(c.primary),
        "chip_green_bg": hexs(design.mix(c.success, "#FFFFFF", 0.88)),
        "chip_green_tx": hexs(c.success),
        "font": _docs_font(ds.typography.body),
        "heading_font": _docs_font(ds.typography.display),
    } | _docs_sizes(ds.typography)


def chip_style(kind: str) -> dict:
    """kind: 'orange' | 'green' — brand info chip vs success."""
    t = docs_theme()
    return {
        "orange": {"bg": t["chip_orange_bg"], "tx": t["chip_orange_tx"]},
        "green": {"bg": t["chip_green_bg"], "tx": t["chip_green_tx"]},
    }[kind]


def rgb_color(hexs: str) -> dict:
    raw = (hexs or "050505").strip().lstrip("#")
    if len(raw) != 6:
        raw = "050505"
    return {
        "color": {
            "rgbColor": {
                "red": int(raw[0:2], 16) / 255,
                "green": int(raw[2:4], 16) / 255,
                "blue": int(raw[4:6], 16) / 255,
            }
        }
    }


def pt(magnitude: float) -> dict:
    return {"magnitude": float(magnitude), "unit": "PT"}


def font_family(bold: bool = False, family: str | None = None) -> dict:
    return {"fontFamily": family or docs_theme()["font"], "weight": 700 if bold else 400}


def named_style_request(style_type: str, *, size: float, bold: bool, fg: str, space_below: float = 6, family: str | None = None) -> dict:
    """Pin a Docs named style so HEADING_* does not snap back to Arial."""
    return {
        "updateNamedStyle": {
            "namedStyle": {
                "namedStyleType": style_type,
                "textStyle": {
                    "weightedFontFamily": font_family(bold, family),
                    "fontSize": pt(size),
                    "foregroundColor": rgb_color(fg),
                    "bold": bold,
                },
                "paragraphStyle": {"spaceBelow": pt(space_below)},
            },
            "fields": "namedStyleType,textStyle.weightedFontFamily,textStyle.fontSize,textStyle.foregroundColor,textStyle.bold,paragraphStyle.spaceBelow",
        }
    }


def theme_named_style_requests() -> list[dict]:
    t = docs_theme()
    head = t["heading_font"]
    body = t["font"]
    return [
        named_style_request("NORMAL_TEXT", size=t["body_size"], bold=False, fg=t["ink"], space_below=8, family=body),
        named_style_request("TITLE", size=t["title_size"], bold=True, fg=t["ink"], space_below=8, family=head),
        named_style_request("SUBTITLE", size=t["body_size"], bold=False, fg=t["muted"], space_below=6, family=body),
        named_style_request("HEADING_1", size=t["title_size"], bold=True, fg=t["ink"], space_below=8, family=head),
        named_style_request("HEADING_2", size=t["h2_size"], bold=True, fg=t["accent"], space_below=6, family=head),
        named_style_request("HEADING_3", size=t["h3_size"], bold=True, fg=t["ink"], space_below=4, family=head),
    ]
