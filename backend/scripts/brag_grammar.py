"""The feature-launch motion grammar's checker for /brag films (standard library only: it also ships in every launch pack
as `motion/check_grammar.py`, next to `motion/launch.json`).

    python check_grammar.py PACK_DIR RUN/brag-output/grammar.json

A run writes `grammar.json`: every hand-over with its relation and transition, and the words on each card:

    {"handovers": [{"from": "S01", "to": "S02", "at": 3.6, "duration": 0.0, "relation": "next-point", "transition": "cut-on-beat"},
                   {"from": "S02", "to": "S03", "at": 9.1, "duration": 0.78, "relation": "container", "transition": "match-cut"}, ...],
     "spine": {"object": "the buyer's question", "states": [{"act": "hook", "scene": "S01", "state": "asked, unanswered"}, ...]},
     "lines": [{"act": "hook", "line": "<the script line>", "idea": "<the picture that makes it true>", "scene": "S01"}, ...],
     "shots": [{"scene": "S01", "act": "hook", "start": 0.0, "end": 4.2, "size": "wide" | "medium" | "close" | "macro",
                "hero": "the question field", "hero_share": 0.5, "layers": {"ground": "...", "context": "...", "focal": "..."},
                "action": "typing", "tone": "dark" | "light" | "colour", "beat": "reveal" (optional), "screen": "screens/01.png"
                (when it shows a product screen), "end_card": false}, ...],
     "cards": [{"scene": "S01", "text": "Still waiting", "kind": "keyword" | "end-card"}, ...]}

It checks the grammar in `launch.json` (render/remotion/src/studio/fx/launch.json, the only source of truth):
- every hand-over names a known relation, and its transition is one that relation allows (shape-reveal only as a circle; a
  reveal marked `"colour": true` may use a colour-moment transition and counts as the film's colour moment too);
- one relation always gets the same transition in a film;
- at most `limits.decorative_types` decorative transition types, exactly `limits.reveals` reveal, at most
  `limits.colour_moments` colour moment;
- every hand-over sits on a line end or a comma of the recorded voice (`voice/words.json`), within `limits.snap_seconds`
  (skipped, with a note, while a brief pack has no voice yet);
- every designed transition (all but the default cut) lasts within its relation's token range (`duration`: the first
  token x the lowest film stretch to the second x the highest), starts at least `limits.designed_gap_seconds` after the
  previous designed one starts, and is followed by at least `limits.hold_after_seconds` before the next hand-over;
- the storyboard principles (`storyboard` in launch.json): a spine object with a state in every act; a visual idea for every
  script line (a picture, not a label); every shot with one hero filling `hero_share` of the frame, a ground, a context and
  a focal layer, one main action, a shot size (never three of the same in a row; product screens shown both wide or
  medium and close) and a tone following the colour script (dark before the reveal, light from it, at most one colour
  shot); the reveal, trust and admin beats on real product screens; keywords of `keyword_words` words or fewer (the end
  card `end_card_words`) that never repeat the caption spoken in their scene.
Prints one problem per line and exits 1 when there are any.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PUNCTUATION = re.compile(r"[,.;:?!]['\")\]]*$")


def load_grammar(path: Path | None = None) -> dict:
    """launch.json: next to this file in a pack, else the repository's copy."""
    for candidate in ([path] if path else []) + [Path(__file__).with_name("launch.json"),
                                                 Path(__file__).resolve().parents[2] / "render" / "remotion" / "src" / "studio" / "fx" / "launch.json"]:
        if candidate and candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))
    raise FileNotFoundError("launch.json not found")


def snap_windows(words: list[dict], tolerance: float) -> list[tuple[float, float]]:
    """The moments a cut may land: before the first word, after the last, and in the gap after any word that ends a line
    or a clause (a comma or a full stop), or the last word of an act."""
    if not words:
        return []
    windows = [(-1.0, float(words[0]["start"]) + tolerance)]
    for i, w in enumerate(words):
        text = str(w.get("word") or w.get("text") or "")
        last_in_act = i + 1 < len(words) and words[i + 1].get("act") != w.get("act")
        if i + 1 == len(words):
            windows.append((float(w["end"]) - tolerance, 1e9))
        elif PUNCTUATION.search(text) or last_in_act:
            windows.append((float(w["end"]) - tolerance, float(words[i + 1]["start"]) + tolerance))
    return windows


def duration_range(grammar: dict, relation: str) -> tuple[float, float] | None:
    """Seconds a relation's transition may last: its token range with the film stretch (None for a cut)."""
    tokens = grammar["relations"][relation].get("duration")
    if not tokens:
        return None
    lo_stretch, hi_stretch = grammar.get("film_stretch_range") or [1.2, 1.5]
    table = grammar["durations_ms"]
    return table[tokens[0]] / 1000 * lo_stretch, table[tokens[1]] / 1000 * hi_stretch


def timing_problems(handovers: list[dict], grammar: dict) -> list[str]:
    """Durations within their token ranges, designed transitions spaced out, a hold after each."""
    relations, limits = grammar["relations"], grammar["limits"]
    problems, timed = [], []
    for h in handovers:
        relation = h.get("relation")
        if relation not in relations or relations[relation].get("kind") == "default":
            continue
        name = f"{h.get('from', '?')} → {h.get('to', '?')}"
        try:
            at, length = float(h["at"]), float(h["duration"])
        except (KeyError, TypeError, ValueError):
            problems.append(f"{name}: a '{relation}' hand-over needs `at` and `duration` (seconds).")
            continue
        lo, hi = duration_range(grammar, relation)
        if not lo - 1e-6 <= length <= hi + 1e-6:
            problems.append(f"{name}: {h.get('transition')} lasts {length:.2f} s; a '{relation}' transition lasts {lo:.2f}-{hi:.2f} s (its tokens).")
        timed.append((at, length, name))
    timed.sort()
    for (a_at, _, a_name), (b_at, _, b_name) in zip(timed, timed[1:]):
        if b_at - a_at < limits["designed_gap_seconds"] - 1e-6:
            problems.append(f"{a_name} and {b_name} start {b_at - a_at:.2f} s apart; designed transitions are at least {limits['designed_gap_seconds']:g} s apart.")
    starts = sorted(float(h["at"]) for h in handovers if isinstance(h.get("at"), (int, float)))
    for at, length, name in timed:
        end = at + length
        following = [s for s in starts if s > at + 1e-6]
        if following and following[0] - end < limits["hold_after_seconds"] - 1e-6:
            problems.append(f"{name}: only {max(0.0, following[0] - end):.2f} s of hold before the next hand-over; at least {limits['hold_after_seconds']:g} s after a designed transition.")
    return problems


def check(plan: dict, grammar: dict, words: list[dict] | None, script_lines: list[str] | None = None) -> list[str]:
    relations, limits = grammar["relations"], grammar["limits"]
    problems: list[str] = []
    handovers = plan.get("handovers") or []
    if not handovers:
        problems.append("grammar.json lists no hand-overs.")
    chosen: dict[str, set[str]] = {}
    for h in handovers:
        name = f"{h.get('from', '?')} → {h.get('to', '?')}"
        relation, transition = h.get("relation"), h.get("transition")
        if relation not in relations:
            problems.append(f"{name}: relation {relation!r} is not one of {', '.join(relations)}.")
            continue
        allowed = list(relations[relation]["transitions"])
        if relation == "reveal" and h.get("colour") and "colour-moment" in relations:
            allowed += relations["colour-moment"]["transitions"]  # the colour moment is the reveal: one transition, not two
        if transition not in allowed:
            problems.append(f"{name}: a '{relation}' hand-over uses {', '.join(allowed)}, not {transition!r}.")
            continue
        if transition == "shape-reveal" and str(h.get("shape") or "") != "circle":
            problems.append(f"{name}: shape-reveal is the reveal only as a circle (\"shape\": \"circle\").")
        chosen.setdefault(relation, set()).add(transition)
    for relation, used in chosen.items():
        if len(used) > 1:
            problems.append(f"'{relation}' uses {', '.join(sorted(used))}: one relation gets the same transition all film.")
    kind = lambda r: relations[r].get("kind")  # noqa: E731
    decorative = {t for r, used in chosen.items() if kind(r) == "decorative" for t in used}
    if len(decorative) > limits["decorative_types"]:
        problems.append(f"{len(decorative)} decorative transition types ({', '.join(sorted(decorative))}); the grammar allows {limits['decorative_types']}.")
    reveals = sum(1 for h in handovers if h.get("relation") in relations and kind(h["relation"]) == "reveal")
    if reveals != limits["reveals"]:
        problems.append(f"{reveals} reveals; the film has exactly {limits['reveals']} (the product reveal).")
    colour = sum(1 for h in handovers if h.get("relation") in relations and (kind(h["relation"]) == "colour" or (kind(h["relation"]) == "reveal" and h.get("colour"))))
    if colour > limits["colour_moments"]:
        problems.append(f"{colour} colour moments; at most {limits['colour_moments']} in a film.")
    if words:
        windows = snap_windows(words, float(limits["snap_seconds"]))
        for h in handovers:
            try:
                at = float(h["at"])
            except (KeyError, TypeError, ValueError):
                problems.append(f"{h.get('from', '?')} → {h.get('to', '?')}: no `at` time.")
                continue
            if not any(lo <= at <= hi for lo, hi in windows):
                problems.append(f"{h.get('from', '?')} → {h.get('to', '?')} at {at:.2f} s is mid-phrase: move it to a line end or a comma.")
    problems += timing_problems(handovers, grammar)
    if grammar.get("storyboard"):
        problems += storyboard_problems(plan, grammar, words, script_lines)
    return problems


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w%'.-]+", " ", str(text).lower()).replace(".", " ").split())


def storyboard_problems(plan: dict, grammar: dict, words: list[dict] | None, script_lines: list[str] | None) -> list[str]:
    """The storyboard principles: spine, a picture per line, shots (hero, layers, action, size, tone), proof on real
    screens, keywords that do not repeat the caption."""
    sb = grammar["storyboard"]
    limits, acts = sb["limits"], sb["acts"]
    problems: list[str] = []
    spine = plan.get("spine") or {}
    if not str(spine.get("object") or "").strip():
        problems.append("No spine object: name the one object that travels through the film (`spine.object`).")
    covered = {s.get("act") for s in spine.get("states") or [] if str(s.get("state") or "").strip()}
    missing = [a for a in acts if a not in covered]
    if spine and missing:
        problems.append(f"The spine object has no state in: {', '.join(missing)} (it changes state in every act).")
    lines = plan.get("lines") or []
    for ln in lines:
        idea = str(ln.get("idea") or "").strip()
        if len(idea.split()) < 4 or _norm(idea) == _norm(ln.get("line") or ""):
            problems.append(f"Line \"{str(ln.get('line'))[:60]}\": its idea \"{idea}\" is a label, not a picture (say what we see that makes it true).")
    if script_lines is not None:
        have = {_norm(ln.get("line") or "") for ln in lines}
        for text in script_lines:
            if _norm(text) not in have:
                problems.append(f"Line \"{text[:60]}\" has no visual idea in `lines`.")
    shots = plan.get("shots") or []
    if not shots:
        problems.append("grammar.json lists no shots.")
    lo, hi = limits["hero_share"]
    for s in shots:
        name = s.get("scene", "?")
        if s.get("size") not in sb["shot_sizes"]:
            problems.append(f"{name}: shot size {s.get('size')!r} is not one of {', '.join(sb['shot_sizes'])}.")
        if not s.get("end_card"):
            try:
                share = float(s.get("hero_share"))
                if not lo - 1e-6 <= share <= hi + 1e-6:
                    problems.append(f"{name}: the hero ({s.get('hero')}) fills {share:.0%} of the frame; one hero fills {lo:.0%}-{hi:.0%} (zoom in rather than shrink).")
            except (TypeError, ValueError):
                problems.append(f"{name}: no `hero_share`.")
        layers = s.get("layers") or {}
        empty = [k for k in ("ground", "context", "focal") if not str(layers.get(k) or "").strip()]
        if empty:
            problems.append(f"{name}: missing layer(s) {', '.join(empty)}; every frame has a ground, a context layer and a focal element.")
        if s.get("action") not in sb["actions"]:
            problems.append(f"{name}: one main action per shot, one of {', '.join(sb['actions'])} (got {s.get('action')!r}).")
        if s.get("tone") not in sb["tones"]:
            problems.append(f"{name}: tone {s.get('tone')!r} is not one of {', '.join(sb['tones'])}.")
        if s.get("beat") in sb["proof_beats"] and not str(s.get("screen") or "").strip():
            problems.append(f"{name}: a {s.get('beat')} beat shows the product's actual screen (`screen`), not icons.")
    sizes = [s.get("size") for s in shots]
    for i in range(2, len(sizes)):
        if sizes[i] == sizes[i - 1] == sizes[i - 2]:
            problems.append(f"{shots[i - 2].get('scene')}-{shots[i].get('scene')}: three {sizes[i]} shots in a row; move between wide, medium and close.")
            break
    on_screen = [s.get("size") for s in shots if str(s.get("screen") or "").strip()]
    if on_screen and not ({"wide", "medium"} & set(on_screen) and {"close", "macro"} & set(on_screen)):
        problems.append("Product screens are shown at one size only: establish them wide or medium, then go close for the detail.")
    if not any(s.get("beat") == "reveal" for s in shots):
        problems.append("No shot is the reveal beat (`beat`: \"reveal\").")
    reveal_at = next((float(h["at"]) for h in plan.get("handovers") or [] if h.get("relation") == "reveal" and isinstance(h.get("at"), (int, float))), None)
    if reveal_at is not None:
        for s in shots:
            try:
                start, end = float(s["start"]), float(s["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if end <= reveal_at + 1e-6 and s.get("tone") != "dark":
                problems.append(f"{s.get('scene')}: before the reveal the colour script is dark (got {s.get('tone')!r}).")
            if start >= reveal_at - 1e-6 and s.get("tone") == "dark":
                problems.append(f"{s.get('scene')}: from the reveal onward the colour script is light.")
    if sum(1 for s in shots if s.get("tone") == "colour") > 1:
        problems.append("More than one colour shot; the film has at most one colour moment.")
    spans = {s.get("scene"): (float(s["start"]), float(s["end"])) for s in shots if isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float))}
    for card in plan.get("cards") or []:
        text = str(card.get("text") or "")
        cap = limits["end_card_words"] if card.get("kind") == "end-card" else limits["keyword_words"]
        n = len(text.split())
        if n > cap:
            problems.append(f"{card.get('scene', '?')}: \"{text}\" has {n} words on screen; keywords are {cap} words or fewer (sentences go in the captions).")
        if words and card.get("kind") != "end-card" and n >= 2 and card.get("scene") in spans:
            a, b = spans[card["scene"]]
            spoken = _norm(" ".join(str(w.get("word") or "") for w in words if a - 0.05 <= float(w["start"]) < b))
            if _norm(text) and _norm(text) in spoken:
                problems.append(f"{card.get('scene')}: \"{text}\" repeats the caption; on-screen keywords add to the voice, never repeat it.")
    return problems


def read_script_lines(pack: Path, plan_path: Path) -> list[str] | None:
    """The film's spoken lines: the run's script.json next to grammar.json, else the pack's script.md."""
    script_json = plan_path.with_name("script.json")
    if script_json.exists():
        story = json.loads(script_json.read_text(encoding="utf-8"))
        return [str(ln.get("text") or "").strip() for act in ("hook", "stakes", "promise", "proof", "payoff") for ln in story.get(act) or [] if str(ln.get("text") or "").strip()]
    script_md = pack / "script.md"
    if script_md.exists():
        lines, in_act = [], False
        for raw in script_md.read_text(encoding="utf-8").splitlines():
            if raw.startswith("## "):
                in_act = raw[3:].strip().lower() in ("hook", "stakes", "promise", "proof", "payoff")
            elif in_act and raw.startswith("- "):
                lines.append(re.sub(r"\s+\(caption highlight:.*\)$", "", raw[2:]).strip())
        return lines
    return None


def run(pack: Path, plan_path: Path) -> list[str]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    grammar = load_grammar(pack / "motion" / "launch.json")
    words_file = pack / "voice" / "words.json"
    words = json.loads(words_file.read_text(encoding="utf-8")).get("words") if words_file.exists() else None
    problems = check(plan, grammar, words, read_script_lines(pack, plan_path))
    if words is None:
        print("note: no recorded voice yet; hand-over snapping is checked after the recording.")
    return problems


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    problems = run(Path(sys.argv[1]), Path(sys.argv[2]))
    for p in problems:
        print(p)
    print("grammar: ok" if not problems else f"grammar: {len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
