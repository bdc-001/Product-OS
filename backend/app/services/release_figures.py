"""Draw a release-note figure (a short flow or a two-sided comparison) as a PNG with Pillow.

The note writer returns figures as data (release_note._figure): kind "flow" (2-4 steps) or "comparison"
(2 sides), a heading, and items with a short lead and text. Drawing them here needs no browser and runs no
model-written markup. Colours follow the workspace's Doc theme (gdocs_style.docs_theme); the font is the embedded Inter.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"
SCALE = 2                      # drawn at 2x the Doc width, so the image stays sharp when Docs scales it
WIDTH = 657 * SCALE            # FIGURE_WIDTH_PT (492.75 pt) at 96 dpi
PAD = 24 * SCALE
GAP = 14 * SCALE
CARD_PAD = 14 * SCALE
RADIUS = 10 * SCALE
ARROW = 22 * SCALE

PAGE = (255, 255, 255)


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _palette() -> tuple:
    """The workspace's Doc theme colours (gdocs_style.docs_theme): accent, deep, ink, muted, card tint, card line."""
    from app.services.collateral_design import mix
    from app.services.gdocs_style import docs_theme

    t = docs_theme()
    accent = "#" + t["accent"]
    return (_rgb(accent), _rgb(t["accent_dark"]), _rgb(t["ink"]), _rgb(t["muted"]),
            _rgb(mix(accent, "#FFFFFF", 0.92)), _rgb(mix(accent, "#FFFFFF", 0.75)))


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size * SCALE)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, line = [], ""
    for word in (text or "").split():
        trial = f"{line} {word}".strip()
        if line and draw.textlength(trial, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def _line_height(font: ImageFont.FreeTypeFont) -> int:
    ascent, descent = font.getmetrics()
    return int((ascent + descent) * 1.22)


def render_figure(figure: dict, out: Path) -> dict:
    """Draw `figure` into `out` (PNG). Returns {"width", "height"} in pixels."""
    ACCENT, ACCENT_DARK, INK, MUTED, CARD, LINE = _palette()
    kind = "comparison" if figure.get("kind") == "comparison" else "flow"
    items = [i for i in figure.get("items") or [] if isinstance(i, dict) and (i.get("lead") or "").strip()]
    items = items[:2] if kind == "comparison" else items[:4]
    if len(items) < 2:
        raise ValueError("A figure needs at least two items.")
    heading_font, lead_font, text_font, number_font = (
        _font("Inter-Medium.ttf", 15), _font("Inter-Medium.ttf", 12), _font("Inter-Regular.ttf", 11), _font("Inter-Medium.ttf", 11))
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    count = len(items)
    gaps = ARROW + 2 * GAP if kind == "flow" else GAP * 2
    card_w = (WIDTH - 2 * PAD - gaps * (count - 1)) // count
    inner = card_w - 2 * CARD_PAD
    heading_lines = _wrap(measure, str(figure.get("heading") or ""), heading_font, WIDTH - 2 * PAD)
    blocks = []
    for item in items:
        lead = _wrap(measure, str(item.get("lead") or ""), lead_font, inner)
        text = _wrap(measure, str(item.get("text") or ""), text_font, inner)
        blocks.append((lead, text))
    badge = 22 * SCALE if kind == "flow" else 0
    card_h = max(
        CARD_PAD * 2 + badge + (GAP // 2 if badge else 0)
        + len(lead) * _line_height(lead_font) + (6 * SCALE if text else 0) + len(text) * _line_height(text_font)
        for lead, text in blocks
    )
    heading_h = len(heading_lines) * _line_height(heading_font)
    height = PAD + heading_h + GAP + card_h + PAD

    image = Image.new("RGB", (WIDTH, height), PAGE)
    draw = ImageDraw.Draw(image)
    y = PAD
    for line in heading_lines:
        draw.text((PAD, y), line, font=heading_font, fill=ACCENT_DARK)
        y += _line_height(heading_font)
    top = y + GAP
    for index, (lead, text) in enumerate(blocks):
        left = PAD + index * (card_w + gaps)
        box = (left, top, left + card_w, top + card_h)
        draw.rounded_rectangle(box, radius=RADIUS, fill=CARD, outline=LINE, width=SCALE)
        draw.rounded_rectangle((left, top, left + 4 * SCALE, top + card_h), radius=2 * SCALE, fill=ACCENT)
        cy = top + CARD_PAD
        if kind == "flow":
            # Numbered: a flow is a real sequence of steps.
            draw.ellipse((left + CARD_PAD, cy, left + CARD_PAD + badge, cy + badge), fill=ACCENT)
            label = str(index + 1)
            tw = draw.textlength(label, font=number_font)
            asc, desc = number_font.getmetrics()
            draw.text((left + CARD_PAD + (badge - tw) / 2, cy + (badge - asc - desc) / 2), label, font=number_font, fill=PAGE)
            cy += badge + GAP // 2
        for line in lead:
            draw.text((left + CARD_PAD, cy), line, font=lead_font, fill=INK)
            cy += _line_height(lead_font)
        if text:
            cy += 6 * SCALE
        for line in text:
            draw.text((left + CARD_PAD, cy), line, font=text_font, fill=MUTED)
            cy += _line_height(text_font)
        if kind == "flow" and index < count - 1:
            mid = top + card_h // 2
            start, end = left + card_w + GAP, left + card_w + GAP + ARROW
            draw.line((start, mid, end - 6 * SCALE, mid), fill=ACCENT, width=2 * SCALE)
            draw.polygon([(end, mid), (end - 8 * SCALE, mid - 6 * SCALE), (end - 8 * SCALE, mid + 6 * SCALE)], fill=ACCENT)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out, "PNG", optimize=True)
    return {"width": image.width, "height": image.height}
