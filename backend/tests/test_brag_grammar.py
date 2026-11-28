"""The feature-launch motion grammar checker (scripts/brag_grammar.py): relations, limits, snapping and card words."""

from scripts import brag_grammar

GRAMMAR = brag_grammar.load_grammar()
MOTION = {k: v for k, v in GRAMMAR.items() if k != "storyboard"}   # the motion rules alone (storyboard rules have their own tests)
PHRASES = [(0.6, "hook", "Which campaign lags?"), (2.4, "stakes", "It waits, then waits,"), (7.4, "stakes", "and then it stalls."),
           (12.4, "promise", "Now ask, in plain words."), (17.4, "proof", "The answer comes back, fast."), (22.4, "payoff", "Done.")]
WORDS = [{"word": w, "start": s + 0.35 * i, "end": s + 0.35 * i + 0.3, "act": act} for s, act, text in PHRASES for i, w in enumerate(text.split())]
# line ends / commas: "lags?" ends 1.6 (next word 2.4); "waits," 3.05 (next 3.1) and 3.75 (next 7.4); "stalls." 8.75; "ask," 13.05;
# "words." 14.1; "back," 18.75; "fast." 19.1


def plan(*handovers, cards=()):
    keys = ("from", "to", "at", "relation", "transition", "duration")
    return {"handovers": [dict(zip(keys, h)) for h in handovers], "cards": list(cards)}


GOOD = plan(("S01", "S02", 2.0, "next-point", "cut-on-beat", 0), ("S02", "S03", 3.8, "container", "match-cut", 0.78),
            ("S03", "S04", 8.8, "reveal", "iris", 0.8), ("S04", "S05", 13.0, "topic", "fade-through", 0.5),
            ("S05", "S06", 19.1, "next-point", "cut-on-beat", 0))


def test_a_film_that_follows_the_grammar_passes():
    assert brag_grammar.check(GOOD, MOTION, WORDS) == []


def test_each_relation_allows_only_its_transitions_and_keeps_one_per_film():
    bad = plan(("S01", "S02", 1.9, "next-point", "glitch-slices", 0), ("S02", "S03", 3.0, "container", "match-cut", 0.78),
               ("S03", "S04", 8.0, "reveal", "iris", 0.8), ("S04", "S05", 13.0, "container", "ui-to-frame", 0.78), ("S05", "S06", 19.0, "vibes", "cut-on-beat", 0))
    problems = " ".join(brag_grammar.check(bad, MOTION, None))
    assert "a 'next-point' hand-over uses cut-on-beat, not 'glitch-slices'" in problems
    assert "'container' uses match-cut, ui-to-frame: one relation gets the same transition all film" in problems
    assert "relation 'vibes' is not one of" in problems


def test_limits_one_reveal_one_colour_moment_and_three_decorative_types():
    many = plan(("S01", "S02", 2, "container", "match-cut", 0.78), ("S02", "S03", 8, "same-screen", "macro-zoom", 1.0),
                ("S03", "S04", 14, "sequence", "push-slide", 0.5), ("S04", "S05", 20, "depth", "shared-axis-z", 0.5),
                ("S05", "S06", 26, "colour-moment", "curve-sweep", 0.8), ("S06", "S07", 32, "colour-moment", "curve-sweep", 0.8))
    problems = " ".join(brag_grammar.check(many, MOTION, None))
    assert "4 decorative transition types" in problems and "0 reveals; the film has exactly 1" in problems and "2 colour moments" in problems
    circle = plan(("S01", "S02", 1.9, "reveal", "shape-reveal", 0.8))
    assert any("only as a circle" in p for p in brag_grammar.check(circle, MOTION, None))
    circle["handovers"][0]["shape"] = "circle"
    assert not any("circle" in p for p in brag_grammar.check(circle, MOTION, None))


def test_hand_overs_land_on_line_ends_or_commas():
    mid = plan(("S01", "S02", 1.15, "next-point", "cut-on-beat", 0), ("S02", "S03", 3.0, "reveal", "iris", 0.8))
    problems = " ".join(brag_grammar.check(mid, MOTION, WORDS))
    assert "S01 → S02 at 1.15 s is mid-phrase" in problems and "S02 → S03 at" not in problems   # 3.0 s sits after the first "waits,"
    assert brag_grammar.check(mid, MOTION, None).count("S01 → S02 at 1.15 s is mid-phrase: move it to a line end or a comma.") == 0  # no voice yet


def test_the_checker_runs_inside_a_pack(tmp_path):
    import json
    import shutil
    import subprocess
    import sys

    (tmp_path / "motion").mkdir()
    shutil.copyfile(brag_grammar.__file__, tmp_path / "motion" / "check_grammar.py")
    (tmp_path / "motion" / "launch.json").write_text(json.dumps(MOTION))
    (tmp_path / "grammar.json").write_text(json.dumps(GOOD))
    done = subprocess.run([sys.executable, "-I", str(tmp_path / "motion" / "check_grammar.py"), str(tmp_path), str(tmp_path / "grammar.json")],
                          capture_output=True, text=True)
    assert done.returncode == 0 and "grammar: ok" in done.stdout and "no recorded voice yet" in done.stdout


def test_designed_transitions_last_their_token_range_are_spaced_and_held():
    assert brag_grammar.duration_range(GRAMMAR, "container") == (0.5 * 1.2, 0.7 * 1.5)
    assert brag_grammar.duration_range(GRAMMAR, "next-point") is None
    crowded = plan(("S01", "S02", 2.0, "container", "match-cut", 0.1), ("S02", "S03", 3.4, "reveal", "iris", 2.0),
                   ("S03", "S04", 5.0, "next-point", "cut-on-beat", 0), ("S04", "S05", 13.0, "topic", "fade-through", None))
    problems = " ".join(brag_grammar.check(crowded, MOTION, None))
    assert "match-cut lasts 0.10 s; a 'container' transition lasts 0.60-1.05 s" in problems          # a 3-frame morph
    assert "iris lasts 2.00 s; a 'reveal' transition lasts 0.60-1.20 s" in problems                   # a slow wipe
    assert "start 1.40 s apart; designed transitions are at least 4 s apart" in problems
    assert "only 1.30 s of hold before the next hand-over" in problems                                 # match-cut ends 2.1, next at 3.4
    assert "a 'topic' hand-over needs `at` and `duration`" in problems


def test_a_colour_bloom_into_the_product_is_one_reveal_and_the_colour_moment():
    combined = plan(("S01", "S02", 2.0, "next-point", "cut-on-beat", 0), ("S02", "S03", 3.8, "reveal", "color-bloom", 0.8),
                    ("S03", "S04", 8.8, "colour-moment", "curve-sweep", 0.8))
    combined["handovers"][1]["colour"] = True
    problems = " ".join(brag_grammar.check(combined, MOTION, None))
    assert "2 colour moments" in problems and "uses" not in problems           # counted as the colour moment; a second one is too many
    combined["handovers"].pop()
    assert brag_grammar.check(combined, MOTION, None) == []                   # one reveal, one colour moment, one designed transition
    combined["handovers"][1].pop("colour")
    assert any("a 'reveal' hand-over uses iris, shape-reveal, not 'color-bloom'" in p for p in brag_grammar.check(combined, MOTION, None))


def test_spacing_covers_the_reveal_and_the_colour_moment_too():
    tight = plan(("S01", "S02", 2.0, "colour-moment", "color-bloom", 0.8), ("S02", "S03", 4.5, "reveal", "iris", 0.8),
                 ("S03", "S04", 6.0, "container", "match-cut", 0.78))
    problems = " ".join(brag_grammar.check(tight, MOTION, None))
    assert problems.count("designed transitions are at least 4 s apart") == 2



def board(**over):
    """A storyboard that follows every principle: a spine in every act, a picture per line, shots that vary in size."""
    shots = [   # cut at GOOD's hand-overs: the reveal (iris) at 8.8 s opens S04
        {"scene": "S01", "act": "hook", "start": 0.0, "end": 2.0, "size": "wide", "action": "typing", "tone": "dark"},
        {"scene": "S02", "act": "stakes", "start": 2.0, "end": 3.8, "size": "medium", "action": "building", "tone": "dark"},
        {"scene": "S03", "act": "stakes", "start": 3.8, "end": 8.8, "size": "close", "action": "footage", "tone": "dark"},
        {"scene": "S04", "act": "promise", "start": 8.8, "end": 13.0, "size": "close", "action": "reveal", "tone": "light", "beat": "reveal", "screen": "screens/01.png"},
        {"scene": "S05", "act": "proof", "start": 13.0, "end": 19.1, "size": "medium", "action": "camera", "tone": "light", "screen": "screens/01.png"},
        {"scene": "S06", "act": "payoff", "start": 19.1, "end": 22.0, "size": "close", "action": "counting", "tone": "light", "screen": "screens/01.png"},
    ]
    for s in shots:
        s.update({"hero": "the question", "hero_share": 0.5, "layers": {"ground": "dark ground", "context": "dimmed window", "focal": "the field"}})
    data = {"spine": {"object": "the buyer's question", "states": [{"act": a, "scene": "S0" + str(i + 1), "state": "a state"} for i, a in
                                                                   enumerate(("hook", "stakes", "promise", "proof", "payoff"))]},
            "lines": [{"act": "hook", "line": text, "idea": "the cards pile on top of the question field", "scene": "S01"} for _, _, text in PHRASES],
            "shots": shots, "cards": [{"scene": "S02", "text": "Still waiting", "kind": "keyword"},
                                      {"scene": "S06", "text": "Your data, in the assistant you already use.", "kind": "end-card"}]}
    data.update(over)
    return {**GOOD, **data}


SCRIPT = [text for _, _, text in PHRASES]


def test_a_storyboard_that_follows_the_principles_passes():
    assert brag_grammar.check(board(), GRAMMAR, WORDS, SCRIPT) == []


def test_spine_and_a_picture_for_every_line():
    plain = board(spine={"object": "", "states": []}, lines=[{"act": "hook", "line": SCRIPT[0], "idea": "Buried"}])
    problems = " ".join(brag_grammar.check(plain, GRAMMAR, WORDS, SCRIPT))
    assert "No spine object" in problems and 'its idea "Buried" is a label, not a picture' in problems
    assert f'Line "{SCRIPT[1]}" has no visual idea' in problems
    half = board(spine={"object": "a request", "states": [{"act": "hook", "state": "sent"}]})
    assert any("no state in: stakes, promise, proof, payoff" in p for p in brag_grammar.check(half, GRAMMAR, WORDS, SCRIPT))


def test_shots_need_one_hero_three_layers_one_action_and_varied_sizes():
    b = board()
    b["shots"][0].update(hero_share=0.2, layers={"ground": "ground", "context": "", "focal": "x"}, action="typing and pressing")
    b["shots"][1]["size"] = b["shots"][2]["size"] = "wide"
    problems = " ".join(brag_grammar.check(b, GRAMMAR, WORDS, SCRIPT))
    assert "fills 20% of the frame; one hero fills 40%-60%" in problems and "missing layer(s) context" in problems
    assert "one main action per shot" in problems and "three wide shots in a row" in problems


def test_colour_script_real_screens_and_keywords():
    b = board()
    b["shots"][0]["tone"] = "light"                       # before the reveal: dark
    b["shots"][4]["tone"] = "dark"                        # from the reveal: light
    b["shots"][3].pop("screen")                           # the reveal shows the real screen
    b["cards"] = [{"scene": "S02", "text": "So nobody knows what happens next week", "kind": "keyword"},
                  {"scene": "S01", "text": "Which campaign lags?", "kind": "keyword"}]
    problems = " ".join(brag_grammar.check(b, GRAMMAR, WORDS, SCRIPT))
    assert "S01: before the reveal the colour script is dark" in problems and "S05: from the reveal onward the colour script is light" in problems
    assert "a reveal beat shows the product's actual screen" in problems
    assert "has 7 words on screen; keywords are 4 words or fewer" in problems
    assert '"Which campaign lags?" repeats the caption' in problems
    one_size = board()
    for s in one_size["shots"]:
        if s.get("screen"):
            s["size"] = "medium"
    assert any("shown at one size only" in p for p in brag_grammar.check(one_size, GRAMMAR, WORDS, SCRIPT))
