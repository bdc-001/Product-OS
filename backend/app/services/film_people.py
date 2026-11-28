"""The people in a launch film, drawn in stage 3 by the film model from the transcript's own characters.

Stage 1 writes each character (`FilmScript.characters`: name, role, look, outfit, setting) and the expressions the story
needs (say frustrated in act 2, pleased in act 5). Here the film model (Claude, the same pinned model that writes the
film; the Claude API makes no photographs, so people are illustrated) draws each character once as an SVG portrait in
the brand's colours. Everything that changes with the expression (brows, eyes, mouth, hands, what they hold) sits in one
group, `<g id="expression">`; the model writes that group once per expression and the code swaps it into the same base
drawing, so the face, hair, clothes, background and framing are identical in every expression by construction.

Model-written SVG is rebuilt from an allow-list (shapes, paths, gradients, clip paths; no scripts, text, images, links,
styles, event attributes or outside references), staged as `cast-<id>-<expression>.svg` and shown through the kit's
PhotoCard. Portraits are cached by the character's description and palette, so a retried film draws nobody again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

log = logging.getLogger(__name__)

SURFACE = "marketing_film"  # pinned to the film model (workspace.PINNED_MODELS)
EFFORT = "high"
VERSION = "svg-2"  # bump to redraw cached portraits when the prompt or the sanitiser changes (2: professional brief)
WIDTH, HEIGHT = 800, 1000  # 4:5, PhotoCard's frame
MAX_SVG = 120_000  # characters per drawing
SVG_NS = "http://www.w3.org/2000/svg"

NEEDS_MODEL = ("This film has characters, and the film model draws them: connect an Anthropic provider in Settings → "
               "Integrations → AI models, then retry.")


class PeopleError(RuntimeError):
    pass


PORTRAIT_PROMPT = f"""You draw one fictional character for a product launch film as an SVG portrait. Answer JSON only:
{{"svg": "<svg ...>...</svg>", "expressions": {{"<expression label>": "<the inner content of the expression group>"}}}}

The drawing
- viewBox="0 0 {WIDTH} {HEIGHT}" (4:5), head-and-shoulders, eye level, the head in the upper half, filling the frame.
- This is a B2B software film for business buyers: a professional editorial illustration, the kind used in a
  serious company's product marketing and annual reports. Realistic adult proportions (a natural head-to-shoulder
  ratio, normal-size eyes, a defined jaw and neck), refined facial features drawn with a few precise shapes, calm
  and credible. Never cartoonish: no oversized head or eyes, no thick outlines, no blush circles, no exaggerated
  expressions, no mascot or emoji feel.
- Shading: two or three tones per surface (light, mid, shadow) with crisp shape edges and one consistent light
  source; subtle, not glossy. Hair as a few solid masses with one highlight shape.
- Draw exactly the person described: age, skin tone, hair, build, outfit; business attire sits cleanly on the
  shoulders. The background is their setting reduced to two or three calm, flat planes behind them.
- Colours: the person's own natural colours (skin, hair, clothes as described), slightly muted; the background takes
  the palette given, so the portrait sits in the film's world. No gradients behind the person when the palette's
  brand allows none.
- No text, letters, numbers, logos or brand names anywhere.

The expression group
- Put everything that changes with the expression in exactly one group, <g id="expression">: brows, eyes, mouth,
  cheeks, and hands or anything held (a phone at the ear). Everything else (head, hair, ears, neck, body, clothes,
  background) stays outside the group and never changes.
- The svg you return shows the first expression listed. In "expressions", give for EVERY label listed (the first one
  too) the inner content of <g id="expression"> for that expression, drawn to fit the same face exactly.
- Expressions stay professional and read clearly at small size: concern, focus, quiet relief live in the brows,
  the eyes and a small change of the mouth; never exaggerated.

Allowed: svg, g, path, circle, ellipse, rect, line, polyline, polygon, defs, linearGradient, radialGradient, stop,
clipPath, mask; geometry, fill, stroke, opacity and transform attributes; references only as url(#id) to your own
gradients, clip paths and masks. Not allowed (removed): text, image, use, foreignObject, script, style, links,
event attributes, outside references. Keep each drawing under {MAX_SVG // 1000}k characters."""


# --- the sanitiser -------------------------------------------------------------------------------------------

TAGS = {"svg", "g", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "defs", "linearGradient",
        "radialGradient", "stop", "clipPath", "mask", "title", "desc"}
ATTRS = {"id", "d", "cx", "cy", "r", "rx", "ry", "x", "y", "x1", "y1", "x2", "y2", "fx", "fy", "width", "height", "points",
         "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray",
         "opacity", "fill-opacity", "stroke-opacity", "fill-rule", "clip-rule", "transform", "viewBox", "offset",
         "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod", "clip-path", "clipPathUnits",
         "mask", "maskUnits", "maskContentUnits", "preserveAspectRatio"}
_VALUE = re.compile(r"^[\w\s#%.,()+\-:/]*$")
_URL = re.compile(r"url\(\s*([^)]*)\)")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _parse(text: str) -> ET.Element:
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I) or len(text) > MAX_SVG:
        raise ValueError("The drawing is too long or declares entities.")
    return ET.fromstring(text)


def _clean(node: ET.Element) -> ET.Element | None:
    """A copy of `node` with only allowed elements and attribute values; None when the element itself is not allowed."""
    tag = _local(node.tag)
    if tag not in TAGS:
        return None
    out = ET.Element(f"{{{SVG_NS}}}{tag}")
    for key, value in node.attrib.items():
        name = _local(key)
        value = str(value).strip()
        if name not in ATTRS or len(value) > 20_000 or not _VALUE.match(value):
            continue
        if any(not ref.strip().startswith("#") for ref in _URL.findall(value)):
            continue
        out.set(name, value)
    if tag in {"title", "desc"}:
        return out  # no readable text in a portrait
    for child in node:
        kept = _clean(child)
        if kept is not None:
            out.append(kept)
    return out


def _expression_groups(root: ET.Element) -> list[ET.Element]:
    return [el for el in root.iter() if _local(el.tag) == "g" and el.get("id") == "expression"]


def sanitise(svg: str) -> ET.Element:
    """Parse and rebuild a model-written portrait; raises ValueError when it is not one drawing with one expression group."""
    root = _clean(_parse(svg))
    if root is None or _local(root.tag) != "svg":
        raise ValueError("The answer is not an <svg> drawing.")
    if len(_expression_groups(root)) != 1:
        raise ValueError('The drawing needs exactly one <g id="expression">.')
    root.set("viewBox", f"0 0 {WIDTH} {HEIGHT}")
    root.set("width", str(WIDTH))
    root.set("height", str(HEIGHT))
    root.set("preserveAspectRatio", "xMidYMid slice")
    return root


def with_expression(base: ET.Element, inner: str) -> str:
    """The base drawing with its expression group's content replaced by `inner` (sanitised)."""
    import copy

    fragment = _clean(_parse(f'<g xmlns="{SVG_NS}">{inner}</g>'))
    if fragment is None or not len(fragment):
        raise ValueError("An expression is empty.")
    drawing = copy.deepcopy(base)
    group = _expression_groups(drawing)[0]
    for child in list(group):
        group.remove(child)
    for child in fragment:
        group.append(child)
    ET.register_namespace("", SVG_NS)
    return ET.tostring(drawing, encoding="unicode")


# --- drawing -------------------------------------------------------------------------------------------------

def _expression(label: str) -> str:
    return " ".join(str(label).replace("_", " ").split())[:60] or "neutral, calm"


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(label).lower()).strip("-")[:40] or "neutral"


def _palette(brand: dict | None) -> dict:
    keys = ("primary", "deep", "accent", "surface", "background", "soft", "soft2", "line", "muted")
    return {k: (brand or {})[k] for k in keys if (brand or {}).get(k)}


def _cache_dir(character: dict, palette: dict) -> Path:
    from app.storage import workspace_path

    key = {k: character.get(k) for k in ("name", "role", "look", "outfit", "setting")} | {"palette": palette, "v": VERSION}
    return workspace_path("marketing", "film-people", hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16])


def _ask_model(character: dict, labels: list[str], palette: dict, repair: str = "") -> dict:
    from app.clients.llm import chat_json

    payload = {"character": {k: character.get(k) for k in ("name", "role", "look", "outfit", "setting")},
               "expressions": labels, "palette": palette}
    if repair:
        payload["repair"] = repair
    try:
        return chat_json(SURFACE, PORTRAIT_PROMPT, payload, max_chars=8000, timeout=600, reasoning_effort=EFFORT) or {}
    except Exception as exc:
        from app.errors import describe_error

        log.exception("portrait of %r could not be drawn", character.get("id"))
        raise PeopleError(f"{NEEDS_MODEL} ({describe_error(exc)[:200]})") from exc


def draw(character: dict, labels: list[str], palette: dict, *, model=None) -> dict[str, str]:
    """{label: full SVG} for one character, every expression on the same base drawing. One repair round."""
    model = model or _ask_model
    labels = [_expression(x) for x in labels]
    repair = ""
    for _ in range(2):
        answer = model(character, labels, palette, repair)
        try:
            base = sanitise(str(answer.get("svg") or ""))
            given = {_expression(k).lower(): v for k, v in (answer.get("expressions") or {}).items() if isinstance(v, str)}
            missing = [x for x in labels if x.lower() not in given]
            if missing:
                raise ValueError(f"No expression group for: {', '.join(missing)}.")
            return {x: with_expression(base, given[x.lower()]) for x in labels}
        except (ValueError, ET.ParseError) as exc:
            repair = f"Your last answer was refused: {exc} Answer again with the whole drawing and every expression."
            log.warning("portrait of %r refused: %s", character.get("id"), exc)
    raise PeopleError(f"The portrait of {character.get('name') or 'a character'} could not be drawn: {repair}")


def portraits(characters: list[dict], wanted: dict[str, set[str]], media: Path, *, brand: dict | None = None, model=None) -> list[dict]:
    """Portraits for every (character, expression) the rows use, staged in the render's media folder as
    `cast-<id>-<expression>.svg`. Returns asset dicts. Raises PeopleError when they are needed but cannot be drawn."""
    if not any(wanted.values()):
        return []
    palette = _palette(brand)
    media.mkdir(parents=True, exist_ok=True)
    assets = []
    for character in characters:
        labels = sorted(wanted.get(character["id"]) or [])
        if not labels:
            continue
        folder = _cache_dir(character, palette)
        folder.mkdir(parents=True, exist_ok=True)
        todo = [x for x in labels if not (folder / f"{_slug(x)}.svg").is_file()]
        if todo:
            # draw the whole set at once, so every expression shares one base drawing
            for label, svg in draw(character, labels, palette, model=model).items():
                (folder / f"{_slug(label)}.svg").write_text(svg, encoding="utf-8")
        for label in labels:
            name = f"cast-{character['id']}-{_slug(label)}.svg"
            shutil.copyfile(folder / f"{_slug(label)}.svg", media / name)
            assets.append({"name": name, "kind": "cast", "person": character["id"], "expression": label, "width": WIDTH, "height": HEIGHT,
                           "notes": f"{character.get('name')}, {character.get('role')}: illustrated portrait"})
    return assets
