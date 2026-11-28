"""Contact sheets of the motion effects library (`static/film/fx/fx.js`): every effect's demo at several moments.

    python -m scripts.fx_gallery --out DIR [--group transition|type|ui|shape] [--ids glitch-slices,iris] [--frames 5]
        [--brand film-brand.json] [--flat] [--footage IMG_OR_MP4] [--footage2 ...] [--screen PNG] [--logo SVG] [--font TTF]
        [--fx BUILD_DIR]

Writes `fx-<group>.jpg` (one row per effect: its frames left to right, labelled with the number, id and time),
`frames/<id>-<k>.jpg` and `errors.json` (effects whose demo threw, or that drew nothing). Build the library first
(`node render/remotion/scripts/build_fx.mjs`). Without `--brand` a neutral test palette is used; `--flat` turns gradients
off to check the hard-edged variants.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

FX_DEFAULT = Path(__file__).resolve().parents[1] / "app" / "static" / "film" / "fx"
FX = FX_DEFAULT
TEST_BRAND = {"primary": "#3A5BD9", "deep": "#16192B", "accent": "#22C3A6", "ink": "#16192B", "muted": "#5F6470", "surface": "#FFFFFF",
              "background": "#F4F6FB", "soft": "#EEF2FD", "soft2": "#D8E0FA", "line": "#C9D3F5", "success": "#1E9E5A", "warning": "#B7791F",
              "danger": "#D93636", "display": "Inter", "body": "Inter", "radius": 14, "dark_ground": "#0B1030",
              "effects": {"gradients": True, "shadows": "soft", "label_case": "sentence", "accent": "any"}}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
{font}
html,body{{margin:0;background:#000}} #stage{{position:relative;width:{w}px;height:{h}px;overflow:hidden}}
</style><script src="{fx}"></script></head><body><div id="stage"></div></body></html>"""


def build_page(out: Path, w: int, h: int, font: Path | None, family: str) -> Path:
    face = f"@font-face{{font-family:'{family}';src:url('{font.as_uri()}');font-weight:100 900;}}" if font else ""
    page = out / "gallery.html"
    page.write_text(PAGE.format(font=face, w=w, h=h, fx=(FX / "fx.js").as_uri()), encoding="utf-8")
    return page


def times(seconds: float, frames: int) -> list[float]:
    if frames <= 1:
        return [seconds / 2]
    return [round(min(seconds - 1 / 30, seconds * i / (frames - 1)), 3) for i in range(frames)]


def run(args) -> dict:
    global FX
    from PIL import Image, ImageDraw

    FX = Path(args.fx) if args.fx else FX_DEFAULT
    from playwright.sync_api import sync_playwright

    out = Path(args.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    brand = json.loads(Path(args.brand).read_text()) if args.brand else dict(TEST_BRAND)
    if args.flat:
        brand["effects"] = {**(brand.get("effects") or {}), "gradients": False, "shadows": "dialogs"}
    w, h = (1080, 1920) if args.portrait else (1920, 1080)
    env = {"w": w, "h": h, "brand": brand}
    for name in ("footage", "footage2", "screen", "logo"):
        value = getattr(args, name)
        if value:
            env[name] = Path(value).resolve().as_uri()
    catalog = json.loads((FX / "catalog.json").read_text())["effects"]
    wanted = [e for e in catalog if (not args.group or e["group"] == args.group) and (not args.ids or e["id"] in args.ids.split(","))]
    page_file = build_page(out, w, h, Path(args.font) if args.font else None, brand.get("display", "Inter"))
    errors, rows = {}, {}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--allow-file-access-from-files"])
        page = browser.new_page(viewport={"width": w, "height": h})
        logs: list[str] = []
        page.on("pageerror", lambda e: logs.append(str(e)))
        page.goto(page_file.as_uri())
        page.wait_for_function("window.StudioFx && window.StudioFx.catalog")
        for effect in wanted:
            shots = []
            for k, t in enumerate(times(effect["seconds"], args.frames)):
                logs.clear()
                result = page.evaluate("""async ([id, t, env]) => {
                    const e = StudioFx.catalog.find((x) => x.id === id);
                    const stage = document.getElementById('stage');
                    try { StudioFx.render(stage, e.demo(t, env)); await StudioFx.ready(stage); }
                    catch (err) { return String(err && err.stack || err); }
                    return stage.querySelectorAll('*').length ? '' : 'drew nothing';
                }""", [effect["id"], t, env])
                if result or logs:
                    errors.setdefault(effect["id"], []).append({"t": t, "error": (result or "; ".join(logs))[:500]})
                target = out / "frames" / f"{effect['id']}-{k}.jpg"
                page.locator("#stage").screenshot(path=str(target), type="jpeg", quality=82)
                shots.append((t, target))
            rows.setdefault(effect["group"], []).append((effect, shots))
        browser.close()
    cell_w = 384
    cell_h = round(cell_w * h / w)
    for group, items in rows.items():
        sheet = Image.new("RGB", (cell_w * args.frames, (cell_h + 26) * len(items)), "#111")
        draw = ImageDraw.Draw(sheet)
        for r, (effect, shots) in enumerate(items):
            y = r * (cell_h + 26)
            draw.text((6, y + 6), f"{effect['n']}. {effect['id']}" + ("  [ERROR]" if effect["id"] in errors else ""), fill="#ff6b6b" if effect["id"] in errors else "#fff")
            for c, (t, path) in enumerate(shots):
                sheet.paste(Image.open(path).convert("RGB").resize((cell_w, cell_h)), (c * cell_w, y + 26))
                draw.text((c * cell_w + 6, y + 30), f"t={t:.2f}", fill="#ffff66")
        sheet.save(out / f"fx-{group}.jpg", quality=85)
    (out / "errors.json").write_text(json.dumps(errors, indent=1), encoding="utf-8")
    return {"effects": len(wanted), "errors": errors, "sheets": sorted(str(out / f"fx-{g}.jpg") for g in rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--group", choices=("transition", "type", "ui", "shape"))
    parser.add_argument("--ids")
    parser.add_argument("--frames", type=int, default=5)
    parser.add_argument("--brand")
    parser.add_argument("--flat", action="store_true")
    parser.add_argument("--portrait", action="store_true")
    parser.add_argument("--fx", help="a private build folder (FX_OUT of build_fx.mjs); default static/film/fx")
    for name in ("footage", "footage2", "screen", "logo", "font"):
        parser.add_argument(f"--{name}")
    print(json.dumps(run(parser.parse_args()), indent=1))


if __name__ == "__main__":
    main()
