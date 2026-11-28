"""The /brag input pack (scripts/brag_pack.py): outcome screens only, the script marked final, the capabilities brief."""

import pytest


from scripts import brag_pack

BRAND = {"primary": "#1a62f2", "deep": "#0b2a6f", "accent": "#5fe6eb", "ink": "#1f242e", "muted": "#5b6372", "surface": "#ffffff",
         "background": "#f8fafc", "dark_ground": "#040e22", "display": "Figtree", "body": "Figtree", "radius": 12,
         "effects": {"gradients": False, "shadows": "dialogs", "label_case": "sentence", "accent": "brand-only"}}


def parts(**over):
    data = {"title": "Ask your data", "seconds": 53.37, "width": 1920, "height": 1080, "brand": BRAND, "logos": ["brand-logo-dark.svg", "brand-logo-light.svg"],
            "music": [{"id": "close-up", "bpm": 105}], "sounds": [{"id": "click", "group": "click"}, {"id": "click-2", "group": "click"}, {"id": "whoosh", "group": "whoosh"}],
            "broll": [{"id": "team-review-pixabay-1", "use_cases": ["team-review"], "look": "Team at a laptop", "seconds": 12},
                      {"id": "hands-pixabay-2", "use_cases": ["hands-at-work"], "look": "Hands typing", "seconds": 9}],
            "screens": [{"file": "01.png", "id": "s4", "illustrative": True}], "facts": [{"id": "f1", "text": "Read-only, limited to your role."}]}
    data.update(over)
    return data


def test_only_outcome_screens_reach_the_pack():
    screens = [{"id": "s1", "caption": "Settings → MCP Server", "outcome": False}, {"id": "s3", "caption": "Revoking a client", "outcome": False},
               {"id": "s4", "caption": "Illustrative outcome", "outcome": True}]
    assert [s["id"] for s in brag_pack.pack_screens(screens)] == ["s4"]


def test_the_brief_lists_every_capability_and_the_rules():
    text = brag_pack.readme(parts())
    for heading in ("## 1. The film", "## 2. The design system", "## 3. The music library", "## 4. Sound effects", "## 5. The b-roll library",
                    "## 6. The product screens", "## 7. Facts", "## 8. The rules", "## 9. The motion library", "## 10. Storyboard and motion",
                    "## 11. What to write back"):
        assert heading in text
    assert "dark ground #040e22" in text and "gradients never" in text and "shadows dialogs" in text and "sentence case" in text
    assert "**team-review**: `team-review-pixabay-1` (Team at a laptop, 12 s)" in text and "click (2); whoosh (1)" in text
    assert "never invent such controls" in text and "line by line" in text and "Assets column" in text and "assets-used.json" in text
    assert "`f1`: Read-only, limited to your role." in text


def test_the_script_is_marked_final_with_its_highlights_reveal_and_end_card():
    story = {"title": "Ask your data", "hook": [{"text": "The morning review needs one answer.", "highlight": 5}],
             "reveal": {"on_screen": "Ask in your assistant"}, "end_card": {"line": "Your morning answer.", "cta": "Find it today."}}
    text = brag_pack.script_markdown(story)
    assert "Final and signed off" in text and "(caption highlight: answer.)" in text
    assert "- Ask in your assistant" in text and "Call to action: Find it today." in text


def test_facts_are_one_statement_each():
    facts = brag_pack.facts_from({"summary": "Ask about your data. It reads only your role's data."}, {"cta": "Find it today.", "required_messages": ["Read-only access."]})
    assert [f["text"] for f in facts] == ["Ask about your data.", "It reads only your role's data.", "Read-only access.", "Find it today."]


def test_the_run_brief_puts_the_studio_brief_first_and_asks_for_assets_per_scene():
    from pathlib import Path

    text = " ".join((Path(brag_pack.__file__).parent / "brag_run_brief.md").read_text().split())
    assert "First, read `{pack}/README.md`" in text and "which of the studio's assets serve each beat" in text
    assert "Sound | **Assets**" in text and "assets-used.json" in text and "animate in your own way" in text


def test_the_run_brief_stops_after_the_storyboard_and_checks_readable_text():
    from pathlib import Path

    text = " ".join((Path(brag_pack.__file__).parent / "brag_run_brief.md").read_text().split())
    pass1, pass2 = text.index("## Pass 1"), text.index("## Pass 2")
    assert pass1 < pass2 and "storyboard.jpg" in text[pass1:pass2] and "**stop**" in text[pass1:pass2] and "Animate nothing yet" in text
    assert "Keyword | Action | Tone | **Relation** | Transition" in text and "check_grammar.py" in text and "text-boxes.json" in text and "UI text 28 px, headlines 96 px, captions 40-48 px" in text and "The beat sheet first" in text and "6 s" not in text and "Pacing is yours" in text


def test_the_brief_offers_storyboard_and_motion_devices_and_a_main_text_rule():
    text = brag_pack.readme(parts())
    assert " | ".join(brag_pack.STORYBOARD_COLUMNS) in text and "storyboard.jpg" in text and "text-boxes.json" in text
    assert "spine object" in text.lower() and "Pictures for problems" in text and "One reveal" in text and "never a checklist" in text
    assert "UI text 28 px or more, headlines 96 px or more" in text and "never repeating what is said" in text and "zoom in rather than shrink" in text
    assert "A label is not a picture" in text and "The spine object" in text and "Problems as labelled objects" not in text
    assert "this brand is flat: no glows" in text  # BRAND has no gradients
    glossy = brag_pack.readme(parts(brand={**BRAND, "effects": {"gradients": True}}))
    assert "No idle motion" in glossy and "this brand is flat" not in glossy


def test_a_transcript_pack_draws_labelled_illustrative_screens_from_the_script():
    text = brag_pack.readme(parts(screens=[], facts=[], transcript=True))
    assert "the director's transcript" in text and "cut to the voice" in text
    assert "No product screenshots" in text and '"Example" label' in text
    assert "## 7. On-screen words" in text and "Show the product UI the script describes and nothing else" in text
    assert "never invent such controls" not in text
    assert "flat motion graphic" in text and "never drawn people" not in text
    assert "never drawn people" in brag_pack.readme(parts())


def test_the_brief_offers_the_motion_library_by_group_or_says_there_is_none():
    effects = [{"id": "iris", "n": 9, "name": "Iris", "group": "transition"}, {"id": "type-caret", "n": 21, "name": "Typing", "group": "type"}]
    text = brag_pack.readme(parts(effects=effects))
    assert "motion/fx.js" in text and "StudioFx.render(stage, tree)" in text and "motion/catalog.md" in text
    assert "Transitions: `iris`." in text and "Type: `type-caret`." in text and "never a checklist" in text
    assert "No motion library in this pack" in brag_pack.readme(parts())


def test_refresh_copies_the_motion_library_and_rewrites_the_readme(tmp_path, monkeypatch):
    import json

    fx = tmp_path / "fx"
    fx.mkdir()
    catalog = json.dumps({"effects": [{"id": "iris", "n": 9, "name": "Iris", "group": "transition", "demo_source": "x"}]})
    (fx / "catalog.json").write_text(catalog)
    (fx / "catalog-launch.json").write_text(catalog)
    for name in ("fx.js", "fx.mjs", "catalog.md", "fx-launch.js", "fx-launch.mjs", "catalog-launch.md"):
        (fx / name).write_text("//" + name)
    monkeypatch.setattr(brag_pack, "FX", fx)
    pack = tmp_path / "pack"
    for sub in ("design-system", "voice", "logos", "screens"):
        (pack / sub).mkdir(parents=True)
    (pack / "design-system" / "film-brand.json").write_text(json.dumps(BRAND))
    (pack / "voice" / "words.json").write_text(json.dumps({"film_seconds": 40.0, "words": []}))
    (pack / "logos" / "brand-logo-light.svg").write_text("<svg/>")
    (pack / "script.md").write_text("# The approved script: Ask your data\n")
    brag_pack.refresh(pack)
    assert (pack / "motion" / "fx.js").read_text() == "//fx-launch.js" and (pack / "motion" / "catalog.md").read_text() == "//catalog-launch.md"
    assert (pack / "motion" / "launch.json").exists() and (pack / "motion" / "check_grammar.py").exists()   # the launch subset by default
    text = (pack / "README.md").read_text()
    assert "# The studio's brief for this film: Ask your data" in text and "Transitions: `iris`." in text and "40.00 s" in text
    assert "## 10. The feature-launch motion grammar (follow it)" in text and "only these effects exist in this pack" in text
    brag_pack.refresh(pack, motion="full")
    assert (pack / "motion" / "fx.js").read_text() == "//fx.js" and not (pack / "motion" / "launch.json").exists()
    assert "motion grammar" not in (pack / "README.md").read_text() and json.loads((pack / "pack.json").read_text())["motion"] == "full"


def test_the_brief_sets_no_pace_the_director_decides_how_long_a_picture_stays():
    text = brag_pack.readme(parts())
    for pace in ("1.5-2.5 s", "held still", "6 s of camera", "new picture every", "one per beat"):
        assert pace not in text
    assert "Pacing is yours" in text and "cut when the idea changes" in text.lower() and "No cross-fades: two busy pictures never overlap" in text


def test_an_operator_picked_look_reaches_the_brief_and_none_by_default():
    keynote = brag_pack.style_entry("dark-keynote")
    text = brag_pack.readme(parts(look=keynote))
    assert "### The film's look: Dark keynote (the operator chose it for this film)" in text
    assert "dark ground #040e22" in text and "from the reveal onward the light ground" in text and "`brand-logo-dark.svg`" in text
    assert "This brand is flat" in text and "Recipe: " in text
    assert "The film's look" not in brag_pack.readme(parts())
    whiteboard = brag_pack.readme(parts(look=brag_pack.style_entry("whiteboard")))
    assert "The film's look: " in whiteboard and "from the reveal onward the light ground" not in whiteboard
    with pytest.raises(SystemExit):
        brag_pack.style_entry("neon-dreams")


def test_refresh_stores_the_look_and_keeps_it_when_none_is_given(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(brag_pack, "FX", tmp_path / "no-fx")
    pack = tmp_path / "pack"
    for sub in ("design-system", "voice", "logos", "screens"):
        (pack / sub).mkdir(parents=True)
    (pack / "design-system" / "film-brand.json").write_text(json.dumps(BRAND))
    (pack / "voice" / "words.json").write_text(json.dumps({"film_seconds": 40.0, "words": []}))
    (pack / "logos" / "brand-logo-dark.svg").write_text("<svg/>")
    (pack / "script.md").write_text("# The approved script: Ask your data\n")
    (pack / "pack.json").write_text(json.dumps({"film": "brag:x", "title": "Ask your data"}))
    brag_pack.refresh(pack, "dark-keynote")
    assert json.loads((pack / "pack.json").read_text())["style"] == "dark-keynote"
    brag_pack.refresh(pack)
    text = (pack / "README.md").read_text()
    assert "The film's look: Dark keynote" in text and "the director's transcript" in text  # a transcript pack stays one


def _built_pack(root):
    import json

    pack = root / "built"
    for sub in ("design-system", "voice", "logos", "screens"):
        (pack / sub).mkdir(parents=True)
    (pack / "design-system" / "film-brand.json").write_text(json.dumps(BRAND))
    (pack / "voice" / "words.json").write_text(json.dumps({"film_seconds": 40.0, "words": []}))
    (pack / "voice" / "narration.wav").write_bytes(b"RIFF")
    (pack / "logos" / "brand-logo-dark.svg").write_text("<svg/>")
    (pack / "script.md").write_text("# The approved script: Old script\n")
    (pack / "brief.json").write_text(json.dumps({"feature": {"name": "Ask your data"}, "pmm_decision": {"cta": "Find it today."},
                                                 "facts": [{"id": "f1", "text": "Read-only, limited to your role."}]}))
    (pack / "pack.json").write_text(json.dumps({"film": "brag:1", "feature_id": 1}))
    return pack


def test_a_brief_pack_drops_the_script_and_voice_and_asks_the_run_to_write_them(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(brag_pack, "FX", tmp_path / "no-fx")
    out = brag_pack.brief_pack(_built_pack(tmp_path), tmp_path / "brief", style="dark-keynote", seconds=(45, 60))
    assert not (out / "script.md").exists() and not (out / "voice").exists() and (out / "brief.json").exists()
    text = (out / "README.md").read_text()
    assert "# The studio's brief for this film: Ask your data" in text and "There is no script yet: you write it" in text
    assert "45-60 s" in text and "98-134 words" in text and "brag-output/script.json" in text and "required messages are said" in text
    assert "The film's look: Dark keynote" in text and "are final. The narration starts" not in text
    assert "The script sells" in text and "Avoid in the script:" in text and "settings paths, menus, connectors" in text
    assert "Sound follows picture" in text and "Avoid in the sound:" in text and "A sound on every element" in text
    assert "Lessons from earlier films: never repeat these." in text and "push-in added to every shot" in text
    assert json.loads((out / "pack.json").read_text())["write"] == {"seconds": [45, 60]}


def test_a_run_script_is_checked_before_it_is_recorded(tmp_path):
    import json

    good = {"title": "T", "hook": [{"text": "Your  morning answer is late."}], "stakes": [{"text": "It waits."}], "promise": [{"text": "Now ask."}],
            "proof": [{"text": "It answers."}], "payoff": [{"text": "Done."}], "reveal": {"on_screen": "Ask"}, "end_card": {"line": "Ask.", "cta": "Find it."}}
    path = tmp_path / "script.json"
    path.write_text(json.dumps(good))
    story = brag_pack.read_script(path)
    assert story["hook"] == [{"text": "Your morning answer is late.", "speaker": "narrator"}]
    path.write_text(json.dumps({**good, "proof": [], "end_card": {}}))
    with pytest.raises(brag_pack.ScriptProblem, match="`proof` needs at least one line.*end_card.line"):
        brag_pack.read_script(path)


def test_the_run_brief_explains_brief_packs():
    from pathlib import Path

    text = " ".join((Path(brag_pack.__file__).parent / "brag_run_brief.md").read_text().split())
    assert "A brief pack" in text and "you write the script from `brief.json` in Pass 1" in text and "re-time every scene to the recorded voice" in text


def test_the_launch_grammar_section_maps_every_relation_to_its_transitions():
    grammar = brag_pack.launch_grammar("launch")
    text = brag_pack.readme(parts(grammar=grammar, effects=[{"id": "iris", "n": 9, "name": "Iris", "group": "transition"}]))
    assert "## 10. The feature-launch motion grammar (follow it)" in text and "## 11. Storyboard principles (follow them)" in text
    assert "## 12. Storyboard and motion" in text and "## 13. What to write back" in text
    for principle in ("One hero per frame", "Every line gets a picture", "One spine object", "Shot sizes in sequence", "Three layers",
                      "A colour script", "Real product screens prove claims", "Keywords on screen", "One main action per shot"):
        assert f"**{principle}" in text
    assert '"spine"' in text and '"shots"' in text and "hero_share" in text
    assert "Avoid what spoils the experience" in text and "slow push-in on each screen" in text and "never with camera drift" in text
    assert "Choose your own moves" in text
    for relation in ("next-point", "container", "same-screen", "sequence", "depth", "topic", "reveal", "colour-moment"):
        assert f"`{relation}`" in text
    assert "Carry an object across every cut" in text and "4 words or fewer on screen" in text and "cubic-bezier(0.2, 0, 0, 1)" in text
    assert "line end or a comma" in text and "grammar.json" in text and "`line-reveal`" in text and "`device-frame`" in text
    assert "at least 4 s after the previous designed one" in text and "1.5 s of hold" in text and "Lasts 0.60-1.05 s (long2-extraLong1)" in text
    assert "duration" in text and "Never stretch a screen's proportions" in text
    assert "its text wraps inside the card" in text and "never cut through a line of text" in text and "scale it down rather than crop further" in text
    assert "it counts as the reveal and the colour moment" in text and '"colour": true' in text
    for gone in ("`glitch-slices`", "`static-flash`", "`radial-tunnel`", "`ribbon-3d`", "slight overshoot", "drifts slowly"):
        assert gone not in text


def test_captions_only_when_the_operator_asks_for_them(tmp_path, monkeypatch):
    import json

    grammar = brag_pack.launch_grammar("launch")
    off = brag_pack.readme(parts(grammar=grammar))
    on = brag_pack.readme(parts(grammar=grammar, captions=True))
    assert "No captions: the operator did not ask for them" in off and "Captions (the operator asked for them)" not in off
    assert "Captions (the operator asked for them)" in on and "line by line" in on and "No captions" not in on
    assert "never repeats what the voice says" in off and "sentences in captions" in on
    monkeypatch.setattr(brag_pack, "FX", tmp_path / "no-fx")
    pack = brag_pack.brief_pack(_built_pack(tmp_path), tmp_path / "brief")
    assert json.loads((pack / "pack.json").read_text())["captions"] is False and "No captions" in (pack / "README.md").read_text()
    brag_pack.refresh(pack, captions=True)
    assert json.loads((pack / "pack.json").read_text())["captions"] is True
    brag_pack.refresh(pack)                                                     # the pack keeps its choice
    assert "Captions (the operator asked for them)" in (pack / "README.md").read_text()


def test_a_feature_pack_comes_straight_from_the_pmm_output_in_the_formats_frame(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    from app.services import market

    def assets(out, *, film, market):
        (out / "design-system" / "film-brand.json").write_text(json.dumps(BRAND))
        (out / "logos" / "brand-logo-dark.svg").write_text("<svg/>")
        return {}

    monkeypatch.setattr(brag_pack, "FX", tmp_path / "no-fx")
    monkeypatch.setattr(brag_pack, "studio_assets", assets)
    monkeypatch.setattr(brag_pack, "stage_screens", lambda feature_id, out: (out / "screens" / "screens.json").write_text("[]") and [])
    monkeypatch.setattr(market, "current", lambda: SimpleNamespace(country="IN"))
    feature = {"id": 7, "name": "Ask your data", "summary": "Ask about your numbers. It reads only your role's data.", "status": "approved"}
    out = brag_pack.feature_pack(feature, {"cta": "Try it today."}, tmp_path / "pack", size=(1080, 1920), seconds=(40, 55),
                                 operator_request="Lead with the morning review.")
    meta = json.loads((out / "pack.json").read_text())
    assert meta["size"] == [1080, 1920] and meta["feature_id"] == 7 and meta["film"] == "brag:7" and meta["captions"] is False
    assert not (out / "script.md").exists() and not (out / "voice").exists()
    brief = json.loads((out / "brief.json").read_text())
    assert brief["operator_request"] == "Lead with the morning review." and "status" not in brief["feature"]
    assert {"id": "f3", "text": "Try it today."} in brief["facts"]
    text = (out / "README.md").read_text()
    assert "40-55 s, 1080x1920" in text and "There is no script yet: you write it" in text and "No captions" in text
    with pytest.raises(SystemExit):
        brag_pack.feature_pack(feature, {}, tmp_path / "bad", style="no-such-look")
