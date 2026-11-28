"""The motion effects library (render/remotion/src/studio/fx, built to static/film/fx): complete, numbered, documented,
and named in the kit's catalogue for the launch-film director."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "backend" / "app" / "static" / "film" / "fx"


def test_the_built_library_has_every_effect_once_with_its_documentation():
    effects = json.loads((FX / "catalog.json").read_text())["effects"]
    assert sorted(e["n"] for e in effects) == list(range(1, 72))
    assert len({e["id"] for e in effects}) == 71
    for e in effects:
        assert e["group"] in {"transition", "type", "ui", "shape"}
        assert e["what"] and e["call"] and e["flat"] and e["seconds"] > 0 and "=>" in e["demo_source"]
    assert (FX / "fx.js").exists() and (FX / "fx.mjs").exists() and "## Transitions between shots" in (FX / "catalog.md").read_text()


def test_the_kit_catalogue_names_the_library_and_every_effect():
    kit = json.loads((ROOT / "render" / "remotion" / "src" / "studio" / "kit" / "catalog.json").read_text())
    entry = next(c for c in kit["components"] if c["name"] == "fx")
    for e in json.loads((FX / "catalog.json").read_text())["effects"]:
        assert e["id"] in entry["props"]


def test_effects_are_pure_functions_of_time():
    """No clock, no unseeded randomness, no network in the effects (same arguments, same frame)."""
    src = ROOT / "render" / "remotion" / "src" / "studio" / "fx"
    for name in ("core.ts", "transitions.ts", "type.ts", "ui.ts", "shapes.ts"):
        text = (src / name).read_text()
        for banned in ("Math.random", "Date.now", "new Date", "performance.now", "fetch(", "XMLHttpRequest", "requestAnimationFrame"):
            assert banned not in text, f"{name} uses {banned}"


def test_the_launch_grammar_mirrors_the_motion_tokens():
    """launch.json's duration table and film stretch are the ones fx/tokens.ts uses (the checker reads launch.json)."""
    import re

    src = ROOT / "render" / "remotion" / "src" / "studio" / "fx"
    tokens = (src / "tokens.ts").read_text()
    launch = json.loads((src / "launch.json").read_text())
    table = dict(re.findall(r"^\s*(\w+):\s*(\d+),", tokens[tokens.index("export const DURATION"):tokens.index("};", tokens.index("export const DURATION"))], re.M))
    assert {k: int(v) for k, v in table.items()} == launch["durations_ms"]
    lo, hi = re.search(r"FILM_STRETCH_RANGE = \[([\d.]+), ([\d.]+)\]", tokens).groups()
    assert [float(lo), float(hi)] == launch["film_stretch_range"]
    built = {e["id"] for e in json.loads((FX / "catalog.json").read_text())["effects"]}
    assert set(launch["effects"]) <= built and set(launch["effects"]) == {e["id"] for e in json.loads((FX / "catalog-launch.json").read_text())["effects"]}
    for relation in launch["relations"].values():
        assert set(relation["transitions"]) <= set(launch["effects"])
        assert all(token in launch["durations_ms"] for token in relation.get("duration") or [])
