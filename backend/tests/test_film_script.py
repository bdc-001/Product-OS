"""The launch film's script in three steps: story → voice → shots (services/film_script.py)."""

import json

import pytest

from app.services import film_script as fsc
from app.services import film_studio

LINE = lambda text, **k: {"speaker": "narrator", "text": text, **k}  # noqa: E731
STORY = {
    "title": "Ask your campaign data", "body": "", "decisions": "Problem first.", "people": "none", "characters": [], "payoff_return": "",
    "hook": [LINE("Your ten a.m. review has one question that nobody can answer yet.", highlight=6)],
    "stakes": [LINE("The answer hides in exports, dashboards and an analyst's long queue."), LINE("So the review runs on a guess, again and again.", drop=True)],
    "promise": [LINE("Now ask Insights right inside the assistant your team already uses every day.", highlight=2)],
    "proof": [LINE("Ask in plain words about campaigns, conversations, agents and analytics."), LINE("It reads only what each person's role is allowed to see."),
              LINE("And admins can take that access back at once, for anyone.")],
    "payoff": [LINE("The review starts with the answer already on the table, in plain words."),
               LINE("Every lead walks in knowing which campaign dropped and exactly why it happened.")],
    "reveal": {"logo": True, "on_screen": "Ask Insights"}, "end_card": {"logo": True, "line": "Your question, answered.", "cta": "Find it today"},
    "music": {"track": "t1", "volume": 0.5}, "voice_speed": 1.1, "missing_info": [],
}


def test_the_story_schema_holds_the_structure():
    """Five ordered act arrays with fixed lengths, the reveal and the end card always with the logo, the caption word
    by its position, the speakers limited to the workspace's voices."""
    story = fsc.FilmStory.model_validate(STORY)
    assert story.reveal.logo is True and story.end_card.logo is True
    with pytest.raises(ValueError):
        fsc.FilmStory.model_validate({**STORY, "hook": [LINE("a b c d")] * 3})               # too many hook lines
    with pytest.raises(ValueError):
        fsc.FilmStory.model_validate({**STORY, "hook": [LINE("four words only here", highlight=9)]})  # highlight past the line
    with pytest.raises(ValueError):
        fsc.FilmStory.model_validate({**STORY, "end_card": {"logo": False, "line": "x", "cta": "y"}})
    schema = fsc.story_schema(["customer", "narrator"])
    assert schema["$defs"]["StoryLine"]["properties"]["speaker"]["enum"] == ["customer", "narrator"]
    assert "missing_info" in schema["properties"] and "decisions" in schema["properties"]


def test_people_are_offered_from_what_the_workspace_has():
    """Footage is offered only when a stock library is connected, and then first and the default; every answer gives
    the people choice's reason and a one-line brief for the stakes and the payoff."""
    with_footage = fsc.story_schema(["narrator"], footage=True)["properties"]["people"]
    assert with_footage["enum"] == ["footage", "characters", "none"] and with_footage["default"] == "footage"
    without = fsc.story_schema(["narrator"])
    assert without["properties"]["people"]["enum"] == ["characters", "none"] and "default" not in without["properties"]["people"]
    assert {"people_reason", "stakes_person", "payoff_person"} <= set(without["required"])
    footage = fsc.FilmStory.model_validate({**STORY, "people": "footage", "payoff_return": "the review goes well"})
    assert "not available here" in " ".join(fsc.check_story(footage, {"narrator": "v1"}, ["en"], footage=False))
    assert fsc.check_story(footage, {"narrator": "v1"}, ["en"], footage=True) == []
    assert "stock_footage" in fsc.STORY_PROMPT and "design_system" in fsc.STORY_PROMPT and "payoff shown through the event" in fsc.STORY_PROMPT


def test_footage_asks_carry_two_or_three_tags_and_no_prompt_gives_copyable_search_phrases():
    shot = {"id": "s1", "start_word": 0, "visual": "A team lead at her desk late."}
    with pytest.raises(ValueError):
        fsc.Shot.model_validate({**shot, "broll": [{"id": "lead", "look_for": "a team lead at a desk late", "search": ["desk"]}]})
    ok = fsc.Shot.model_validate({**shot, "broll": [{"id": "lead", "look_for": "a team lead at a desk late", "search": ["office night", "team lead"]}]})
    assert ok.broll[0].search == ["office night", "team lead"]
    assert "one id per beat" in fsc.SHOTS_PROMPT and "story.stakes_person" in fsc.SHOTS_PROMPT
    texts = [fsc.STORY_PROMPT, fsc.SHOTS_PROMPT, film_studio.TRANSCRIPT_PROMPT, json.dumps(film_studio.BRollAsk.model_json_schema()),
             json.dumps(fsc.ShotList.model_json_schema()), json.dumps(fsc.FilmStory.model_json_schema())]
    assert not any("stressed laptop" in t or "office night" in t for t in texts)   # examples get copied: none are given


def test_a_footage_story_no_clip_fits_is_written_again_without_footage(monkeypatch):
    seen = []
    footage_story = {**STORY, "people": "footage", "people_reason": "real people make the review real", "payoff_return": "the review goes well",
                     "stakes_person": {"who": "a team lead at her desk before a review", "search": ["team lead desk", "office review"]},
                     "payoff_person": {"who": "the team in the review, answer on screen", "search": ["team meeting", "office"]}}
    drawn = {**STORY, "people": "none", "people_reason": "no footage fits this market"}

    def model(surface, system, payload, **kw):
        seen.append(payload)
        if system.startswith(fsc.REVIEW_PROMPT[:40]):
            return {"pass": True, "notes": []}
        return drawn if payload.get("repair") and "No stock footage fits" in payload["repair"] else footage_story

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    monkeypatch.setattr(film_studio, "voices", lambda: {"narrator": "v1"})
    monkeypatch.setattr(film_studio, "_stock_footage", lambda: {"connected": True, "providers": ["pixabay"]})
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: [{"id": "s1", "caption": "Answer", "outcome": True}])
    monkeypatch.setattr("app.services.film_music.check_choice", lambda track: "")
    checked = []
    monkeypatch.setattr("app.services.film_broll.preflight", lambda beats, **k: checked.append(beats) or {"fits": False, "beats": {"stakes": "nothing fits (wrong market)"}})
    out = film_studio.write_transcript({"id": 1, "name": "MCP", "status": "approved"}, {"cta": "Find it today"}, "youtube_landscape_video")
    assert seen[0]["schema"]["properties"]["people"]["enum"][0] == "footage"
    assert set(checked[0]) == {"stakes", "payoff"} and checked[0]["stakes"]["search"] == ["team lead desk", "office review"]
    rewrite = next(p for p in seen if p.get("repair"))
    assert rewrite["stock_footage"]["connected"] is False and rewrite["schema"]["properties"]["people"]["enum"] == ["characters", "none"]
    assert "wrong market" in rewrite["repair"]
    assert out["people"] == "none" and out["footage_preflight"]["fits"] is False


def test_story_rules_the_schema_cannot_hold():
    cast = {"narrator": "v1"}
    ok = fsc.FilmStory.model_validate(STORY)
    assert fsc.check_story(ok, cast, ["en"]) == []
    talking = fsc.FilmStory.model_validate({**STORY, "people": "footage", "payoff_return": "the review goes well",
                                            "stakes": [STORY["stakes"][0], {"speaker": "customer", "character": "Ritika", "text": "Which campaign dropped last night?"}]})
    problems = " ".join(fsc.check_story(talking, {"narrator": "v1", "customer": "v2"}, ["en"]))
    assert "footage people never do" in problems
    short = fsc.FilmStory.model_validate({**STORY, "proof": [LINE("Ask in plain words."), LINE("Read only."), LINE("Revoke at once.")]})
    assert any("words in total" in p or "write 90-125" in p for p in fsc.check_story(short, cast, ["en"]))
    steps = fsc.FilmStory.model_validate({**STORY, "proof": [LINE("Open settings and click connect to add the server now."), *STORY["proof"][1:]]})
    assert any("usage steps" in p for p in fsc.check_story(steps, cast, ["en"]))


def test_the_story_call_sees_only_story_inputs_and_waits_for_a_sign_off(monkeypatch, tmp_path):
    seen = []

    def model(surface, system, payload, **kw):
        seen.append((system, payload, kw.get("images")))
        if system.startswith(fsc.REVIEW_PROMPT[:40]):
            return {"pass": False, "notes": ["hook: 'ten a.m.' is not in the brief; say 'morning review'"]} if len(seen) == 2 else {"pass": True, "notes": []}
        return STORY

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    monkeypatch.setattr(film_studio, "voices", lambda: {"narrator": "v1"})
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: [{"id": "s1", "caption": "Answer in Claude", "outcome": True}])
    monkeypatch.setattr("app.services.film_music.check_choice", lambda track: "")
    monkeypatch.setattr("app.services.brand_voices.film_casting", lambda: {"narrator": {"name": "Devi", "description": "female, Indian English"}})
    out = film_studio.write_transcript({"id": 1, "name": "MCP", "status": "approved"}, {"cta": "Find it today"}, "youtube_landscape_video", trace=tmp_path)
    system, payload, images = seen[0]
    assert set(payload) == {"brief", "manager", "product", "brand", "design_system", "stock_footage", "market", "voices", "music_library", "screens",
                            "suggested_questions", "format", "schema"}
    assert "colors" in payload["design_system"] or "effects" in payload["design_system"]       # the design system goes with every story
    assert payload["stock_footage"]["connected"] is False and payload["schema"]["properties"]["people"]["enum"] == ["characters", "none"]
    assert payload["screens"] == [{"caption": "Answer in Claude", "outcome": True, "illustrative": False}]  # captions only: no kit, images or sounds
    assert images is None and "timestamps" in system and fsc.PRECEDENCE[:40] in system and "never a product tour" in system
    assert len([c for c in seen if c[0].startswith(fsc.REVIEW_PROMPT[:40])]) == 2                  # the rewrite is reviewed again
    assert payload["schema"]["$defs"]["StoryLine"]["properties"]["speaker"]["enum"] == ["narrator"]
    assert seen[1][0].startswith(fsc.REVIEW_PROMPT[:40]) and "morning review" in seen[2][1]["repair"]  # one rewrite with the review's notes
    assert out["stage"] == "narration-review" and out["story"]["hook"] and out["script_review"]["rewritten"] is True
    assert out["screenshots"] == [{"id": "s1", "caption": "Answer in Claude", "outcome": True}]
    assert (tmp_path / "story-request.json").is_file() and json.loads((tmp_path / "story-attempts.json").read_text())["review"]["first_notes"]


def test_a_film_needs_a_screen_that_shows_the_outcome(monkeypatch):
    monkeypatch.setattr("app.services.film_outcome.make", lambda *a: None)
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: [{"id": "s1", "caption": "Settings", "outcome": False}] * 2)
    with pytest.raises(ValueError, match="Shows the outcome"):
        film_studio.write_transcript({"id": 1}, {}, "youtube_landscape_video")


def test_voice_is_one_take_per_act_and_the_timeline_follows_it():
    rows = fsc.voice_rows(STORY)
    assert [r["id"] for r in rows] == list(fsc.ACTS)
    stakes = rows[1]
    assert len(stakes["audio"]) == 1 and stakes["audio"][0]["text"].startswith("The answer hides") and "again and again" in stakes["audio"][0]["text"]
    assert fsc.highlights(STORY)["hook"] == ["question"] and fsc.highlights(STORY)["promise"] == ["Insights"]
    narrated = []
    for r in rows:
        words, t = [], 0.0
        for w in " ".join(a["text"] for a in r["audio"]).split():
            words.append({"word": w, "start": t, "end": t + 0.3, "line": 0})
            t += 0.35
        narrated.append({"id": r["id"], "act": r["act"], "words": words, "lines": [{**r["audio"][0], "start": 0.0, "end": t}], "spoken": t})
    timing = fsc.act_timeline(narrated, 120)
    assert timing["words"][0]["start"] == pytest.approx(fsc.FILM_SPEC["thumbnail_seconds"])
    assert timing["acts"][1]["start"] == pytest.approx(timing["acts"][0]["end"] + fsc.FILM_SPEC["act_gap_seconds"])
    assert timing["seconds"] == pytest.approx(timing["speech_end"] + 0.3 + fsc.FILM_SPEC["end_card_seconds"])
    assert timing["beat"] == pytest.approx(0.5)
    return timing


def _timing():
    return test_voice_is_one_take_per_act_and_the_timeline_follows_it()


def _shots(timing, every=4):
    words = timing["words"]
    firsts = {}
    for w in words:
        firsts.setdefault(w["act"], w["index"])
    starts = sorted(set(list(firsts.values()) + list(range(0, len(words), every))))
    act_of = {w["index"]: w["act"] for w in words}
    shots = [{"id": f"s{i}", "start_word": k, "visual": "a shot of the moment", "logo": k == firsts["promise"], "sfx": [{"word": k, "sound": "pop"}],
              "screens": ["s1"] if act_of[k] == "proof" else []} for i, k in enumerate(starts)]
    shots.append({"id": "end", "start_word": -1, "visual": "the end card with the logo", "logo": True})
    return shots


def test_shots_are_built_on_beats_with_captions_that_follow_the_voice():
    timing = _timing()
    rows, built = fsc.build(timing, _shots(timing, every=6), STORY, "landscape", 30, (1920, 1080))
    props = built["props"]
    beat_frames = {int(round(b * 30)) for b in timing["beats"]}
    assert props["scenes"][0]["from"] == 0
    assert all(s["from"] in beat_frames for s in props["scenes"][1:])                 # every cut on a beat
    assert all(b["from"] < a["from"] for b, a in zip(props["scenes"], props["scenes"][1:]))
    words = sum(len(s["words"]) for s in props["scenes"])
    assert words == len(timing["words"])                                             # every word in exactly one shot
    assert not any("reframes" in s for s in props["scenes"])                          # no camera move is added
    assert props["scenes"][-1]["id"] == "end" and props["durationInFrames"] >= props["scenes"][-1]["from"] + 30 * 2
    assert {c["type"] for c in built["cues"]} == {"hit", "drop"}
    hook = next(r for r in rows if r["id"] == "s0")
    assert hook["caption_highlight"] in ("question", "") and rows[0]["act"] == 1
    assert props["scenes"][0]["sfx"][0]["cue"] == 0 and rows[0]["sfx"][0]["sound"] == "pop"


def test_shot_plans_that_cannot_be_placed_go_back():
    timing = _timing()
    shots = _shots(timing, every=6)
    plan = fsc.ShotList.model_validate({"style": "dark-keynote", "look": "the brand's dark stage, product screens light", "motion": "apple-keynote", "shots": shots})
    ok = fsc.check_shots(plan, timing, STORY, screens={"s1"}, sounds={"pop"}, footage=False)
    assert ok == []
    bad = [dict(s) for s in shots]
    bad[0]["start_word"] = 2
    bad[1]["on_screen"] = "far too many words on this screen"
    bad[2]["screens"] = ["nope"]
    bad[3]["broll"] = [{"id": "x", "look_for": "people at work", "search": ["office", "team"]}]
    bad[-1]["logo"] = False
    problems = " ".join(fsc.check_shots(fsc.ShotList.model_validate({**plan.model_dump(), "shots": bad}), timing, STORY, screens={"s1"}, sounds={"pop"}, footage=False))
    for words in ("word 0", "on_screen has", "'nope'", "not connected", "end card shows the logo"):
        assert words in problems


def test_flat_brands_are_never_offered_gloss_pieces():
    kit = {"components": [{"name": "Glow", "group": "style"}, {"name": "PunchIn", "group": "motion"}], "styles": [{"id": "dark-keynote", "pieces": ["Glow", "Reflect", "Window"]}]}
    flat = film_studio.filter_kit(kit, {"gradients": False})
    assert [c["name"] for c in flat["components"]] == ["PunchIn"] and flat["styles"][0]["pieces"] == ["Window"]
    assert film_studio.filter_kit(kit, {"gradients": True}) is kit


def test_the_film_shell_guards_every_scene_and_applies_the_brand():
    shell = film_studio._film_shell(["a", "b"])
    assert "class Guard extends React.Component" in shell and "<SafeScene" in shell          # a crashing scene falls back
    assert "background-image: none" in shell and "text-transform: none" in shell              # the brand's effects as a stylesheet
    assert "Reframe" not in shell                                                             # the shell adds no camera move


def test_an_illustrative_outcome_is_drawn_from_content_never_from_model_html():
    from app.services import film_outcome

    page = film_outcome.page_html({"surface": "Assistant", "question": "Which campaign dropped? <script>alert(1)</script>", "tool_note": "Read campaigns",
                                   "answer_intro": "Campaign B had the lowest connect rate.", "table": {"columns": ["Campaign", "Connect rate"], "rows": [["B", "31%"]]},
                                   "answer_outro": "Want the funnel?"})
    assert "<script>" not in page and "&lt;script&gt;" in page                       # every value escaped
    assert ">Example<" in page and "<td>31%</td>" in page                            # example data is tagged on the screen


def test_a_feature_without_an_outcome_screen_gets_an_illustrative_one(monkeypatch):
    from app.services import film_outcome

    shots = [{"id": "s1", "caption": "Settings", "outcome": False}, {"id": "s2", "caption": "Tabs", "outcome": False}]
    made = {"id": "s3", "caption": "Illustrative outcome (example data): answer", "outcome": True, "illustrative": True}
    calls = []
    monkeypatch.setattr(film_outcome, "make", lambda brief, decision, screens: calls.append(len(screens)) or made)
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: shots + ([made] if calls else []))
    monkeypatch.setattr(film_studio, "voices", lambda: {"narrator": "v1"})
    monkeypatch.setattr("app.services.film_music.check_choice", lambda track: "")
    monkeypatch.setattr("app.services.brand_voices.film_casting", lambda: {})
    monkeypatch.setattr("app.clients.llm.chat_json", lambda surface, system, payload, **kw: {"pass": True} if system.startswith(fsc.REVIEW_PROMPT[:40]) else STORY)
    out = film_studio.write_transcript({"id": 1, "name": "MCP"}, {}, "youtube_landscape_video")
    assert calls == [2] and out["screenshots"][-1] == {"id": "s3", "caption": made["caption"], "outcome": True, "illustrative": True}
    monkeypatch.setattr(film_outcome, "make", lambda *a: None)                     # could not be made: the film says what is missing
    calls.clear()
    with pytest.raises(ValueError, match="Shows the outcome"):
        film_studio.write_transcript({"id": 1}, {}, "youtube_landscape_video")


def test_captions_are_lines_drawn_once_by_the_film_shell():
    timing = _timing()
    rows, built = fsc.build(timing, _shots(timing, every=6), STORY, "landscape", 30, (1920, 1080))
    caps = built["props"]["captions"]
    assert caps and all(len(c["text"].split()) <= fsc.CAPTION_WORDS for c in caps)            # a phrase at a time, never word by word
    assert all(a["from"] <= b["from"] for a, b in zip(caps, caps[1:]))
    assert " ".join(c["text"] for c in caps).split() == [w["text"] for w in timing["words"]]   # every spoken word, once
    assert caps[0]["tone"] == "problem" and caps[-1]["tone"] == "product"
    shell = film_studio._film_shell(["a"])
    assert "<FilmCaptions lines={props.captions} />" in shell and "ShellCaptionsProvider" in shell
    assert "line by line" in film_studio.SCENE_PROMPT and "Never draw captions" in film_studio.SCENE_PROMPT


def test_scene_changes_never_cross_fade():
    assert film_studio.handover("a slow dissolve into the next shot")["kind"] == "cut"
    assert film_studio.handover("fade to the logo")["kind"] == "cut"
    assert "dip" not in film_studio.HANDOVER_FRAMES and film_studio.HANDOVER_FRAMES["zoom-through"] >= 10 and film_studio.HANDOVER_FRAMES["morph"] >= 10
    assert "background: look.brand.background" in film_studio._film_shell(["a"]).split("<AbsoluteFill data-film-scene")[1]  # an opaque ground under every scene


def test_pacing_is_the_directors_call_no_shot_count_length_or_hold_is_imposed():
    timing = _timing()
    few = [s for s in _shots(timing, every=10_000)]                     # one shot per act and the end card: long shots
    many = _shots(timing, every=1)                                      # a shot on every word
    for shots in (few, many):
        rows, built = fsc.build(timing, shots, STORY, "landscape", 30, (1920, 1080))
        assert len(built["props"]["scenes"]) == len(shots) and not any("reframes" in s for s in built["props"]["scenes"])
    plan = lambda n: {"look": "the design system's own look, plainly", "shots": [{"id": f"s{i}", "start_word": i, "visual": "a moment of the story"} for i in range(n - 1)]  # noqa: E731
                      + [{"id": "end", "start_word": -1, "visual": "the end card with the logo", "logo": True}]}
    for n in (2, 40):
        assert len(fsc.ShotList.model_validate(plan(n)).shots) == n
    for key in ("shots", "shot_seconds", "reframe_after"):
        assert key not in fsc.FILM_SPEC
    prompt = fsc.SHOTS_PROMPT.format(onwords=4)
    assert "how long each stays is your call" in prompt and "new picture on almost every phrase" not in prompt and "reframe" not in prompt


def test_the_shell_owns_the_ground_and_the_styles_come_from_the_design_system():
    kit = {"styles": [{"id": "blueprint"}, {"id": "dark-keynote"}, {"id": "cgi-motion"}]}
    assert fsc.style_choices(kit, {"gradients": False}) == ["custom", "blueprint", "dark-keynote"]   # the design system's own look first; soft-light styles need gradients
    assert fsc.shots_schema(["dark-keynote", "custom"])["properties"]["style"]["enum"] == ["dark-keynote", "custom"]
    assert fsc.ShotList.model_fields["style"].default == "custom" and '"custom"' in fsc.SHOTS_PROMPT and "by default" in fsc.SHOTS_PROMPT
    shell = film_studio._film_shell(["a"])
    assert "sceneBrand(props.brand" in shell and "ShellGroundProvider value={true}" in shell        # the ground and palette per act
    assert "filter: none !important" in shell and "mix-blend-mode: normal" in shell                  # no blur or blend for flat brands
    assert "data-film-dialog" in shell                                                               # shadows only on dialogs
    assert "Grade" not in film_studio.SHARED_PROMPT and "never paint a full-frame background" in " ".join(film_studio.SHARED_PROMPT.split())
    assert film_studio.filter_kit({"components": [{"name": "Grade"}], "styles": []}, {"gradients": False})["components"] == []


def test_the_first_frame_carries_the_headline_and_scenes_never_wait_empty():
    """The shot plan names the thumbnail headline (required by the schema); the builder puts it on the first row and its
    scene, which shows it at frame 0; scenes never hold empty boxes and close-ups keep whole words in frame."""
    assert "thumbnail" in fsc.shots_schema(["custom"])["required"]
    timing = _timing()
    rows, built = fsc.build(timing, _shots(timing, every=6), STORY, "landscape", 30, (1920, 1080), thumbnail="One question nobody answers")
    first = built["props"]["scenes"][0]
    assert rows[0]["thumbnail"] == first["thumbnail"] == "One question nobody answers" and rows[0]["on_screen"]
    assert "thumbnail" not in built["props"]["scenes"][1]
    assert "frame 0" in film_studio.SCENE_PROMPT and "Nothing waits empty" in film_studio.SCENE_PROMPT and "never crop a word" in film_studio.SCENE_PROMPT
    assert "never crop a word" in fsc.SHOTS_PROMPT and "very first frame" in fsc.SHOTS_PROMPT


def test_captions_split_long_sentences_into_balanced_phrases_and_never_fade():
    """v7 round 1 showed 'about yesterday's' then 'campaigns.' alone (phrases filled to 8 words), and the card faded to a
    grey half-transparent plate at the end of each run. Long sentences now split evenly at a comma or before a joining
    word, never leaving under 3 words; the card stays opaque and leaves on a cut."""
    words = lambda t: [{"text": x} for x in t.split()]  # noqa: E731
    split = lambda t: [" ".join(w["text"] for w in ph) for ph in fsc.caption_phrases(words(t))]  # noqa: E731
    assert split("The morning review needs one answer about yesterday's campaigns. It's buried in dashboards and exports.") == [
        "The morning review needs one answer", "about yesterday's campaigns.", "It's buried in dashboards and exports."]
    assert split("Ask about customer conversations, agents and analytics the same way.") == ["Ask about customer conversations,", "agents and analytics the same way."]
    assert split("No waiting on a report. No digging through tabs.") == ["No waiting on a report.", "No digging through tabs."]
    for t in ("Read-only, limited to what your role can already see, and revocable anytime.",
              "Ask for yesterday's campaign funnel and the lowest connect rate today across every single campaign we run."):
        assert all(fsc.CAPTION_MIN_WORDS <= len(p.split()) <= fsc.CAPTION_WORDS for p in split(t))
    kit = (film_studio.ROOT / "render/remotion/src/studio/kit/type.tsx").read_text()
    body = kit[kit.index("export const FilmCaptions"):kit.index("export const Caption:")]
    assert "opacity:" not in body and "fps * 0.8" in body


def test_portrait_films_get_short_caption_phrases_a_framed_shot_plan_and_a_lower_caption():
    """Portrait films (Shorts, LinkedIn portrait) run the same pipeline on a 1080 x 1920 frame: caption phrases of at most
    PORTRAIT_CAPTION_WORDS, the shot plan told the frame, the scene prompt's portrait caption band, and the caption card
    below the platform's top bar and inside the narrow frame."""
    words = [{"text": x} for x in "The morning review needs one answer about yesterday's campaigns.".split()]
    assert all(len(p) <= fsc.PORTRAIT_CAPTION_WORDS for p in fsc.caption_phrases(words, fsc.PORTRAIT_CAPTION_WORDS))
    timing = _timing()
    _, built = fsc.build(timing, _shots(timing, every=6), STORY, "portrait", 30, (1080, 1920))
    assert built["props"]["captions"] and all(len(c["text"].split()) <= fsc.PORTRAIT_CAPTION_WORDS for c in built["props"]["captions"])
    assert "`format`: a portrait film" in fsc.SHOTS_PROMPT and "in a portrait film the top 20%" in film_studio.SCENE_PROMPT
    kit = (film_studio.ROOT / "render/remotion/src/studio/kit/type.tsx").read_text()
    body = kit[kit.index("export const FilmCaptions"):kit.index("export const Caption:")]
    assert "const portrait = H > W" in body and "maxWidth: maxW" in body


def test_a_scene_sees_only_its_own_rows_stock_footage():
    """v7: the hook had no fitting clip and its scene writer played the payoff's clip, so the same people opened and
    closed the film. Each scene writer now gets only its own row's footage among the staged assets."""
    assets = [{"name": "broll-payoff.mp4", "kind": "video", "broll_id": "payoff"}, {"name": "broll-stakes.mp4", "kind": "video", "broll_id": "stakes"},
              {"name": "screen-1.png", "kind": "image"}]
    assert [a["name"] for a in film_studio.scene_assets(assets, {"id": "hook"})] == ["screen-1.png"]
    assert [a["name"] for a in film_studio.scene_assets(assets, {"id": "stakes", "footage": [{"name": "broll-stakes.mp4"}]})] == ["broll-stakes.mp4", "screen-1.png"]
    assert "never another row's clip" in film_studio.SCENE_PROMPT and "`focus`" in film_studio.SCENE_PROMPT


def test_the_film_review_checks_the_story_people_plan_not_a_returning_person():
    """v7 round 1: the film review still asked for 'the act-2 character comes back in act 5' in a footage film whose
    payoff is shown through the event, called it a plan failure and re-planned every shot. The review now gets the
    story's people plan and checks it; its fix points never ask for fades or for different footage."""
    assert "act-2 character does not come back in act 5, or" not in film_studio.FILM_PROMPT
    assert "a footage film needs no same person" in film_studio.FILM_PROMPT and "`payoff_return`" in film_studio.FILM_PROMPT
    assert "never asks for a fade" in film_studio.FILM_PROMPT and "never asks a scene for different" in film_studio.FILM_PROMPT
    src = film_studio.film_pass.__code__.co_consts
    assert any("payoff_return" == c for c in src)


def test_a_replanned_film_drops_the_old_plans_scene_files():
    """v7 round 2 crashed: the review sent the film back for new shots, the previous plan's scene files stayed in the
    film folder and failed the type-check, and the repair got no scene of the new plan (a pool of zero writers). Old
    scene files are removed when the shell is written, and an empty repair is a no-op."""
    import inspect

    src = inspect.getsource(film_studio._animate)
    assert 'film.glob("scene-*.tsx")' in src and "old.unlink" in src
    assert "if not jobs:" in src
