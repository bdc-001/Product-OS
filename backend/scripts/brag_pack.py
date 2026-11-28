"""The input pack for a /brag film run, with its capabilities brief.

    python -m scripts.brag_pack feature --feature ID --out PACK_DIR [--format youtube_landscape_video] [--style dark-keynote] [--captions] [--workspace 1]
    python -m scripts.brag_pack voice --out PACK_DIR --script RUN/brag-output/script.json
    python -m scripts.brag_pack refresh --out PACK_DIR [--style dark-keynote] [--captions on|off]
    python -m scripts.brag_pack brief --from-pack PACK_DIR --out BRIEF_PACK [--style dark-keynote] [--seconds 45-60]
    python -m scripts.brag_pack record-use --out PACK_DIR [--workspace 1]

Every launch film goes through the brief pipeline (the app runs it: services/brag_film.py). `feature` writes what a
brag agent needs to make one feature's film from the PMM's output: the feature brief and the PMM decision with its
statements as facts (`brief.json`), the workspace's design system (tokens, brand book, effects, logos, fonts), the
feature's outcome screens with their text (settings and setup screens are left out), the music library, the sound
effects, the b-roll library for the workspace's market and the motion library. There is no script and no voice: the
run writes `script.json`, `voice` records it with the workspace's narrator, and the run builds the film on it.
`README.md` is the capabilities brief, generated from those parts: the run reads it first in its Inspect step (see
`scripts/brag_run_brief.md`). Nothing secret goes into the pack.

`record-use` reads the run's `assets-used.json` and records the film's music and b-roll in the workspace's used logs,
so its next films choose others. The hybrid `build` and `transcript` modes are retired (commented out below).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import wave
from pathlib import Path

ACTS = ("hook", "stakes", "promise", "proof", "payoff")
THUMB, GAP = 0.6, 0.25  # the film timeline's thumbnail beat and breath between acts (film_script.FILM_SPEC)
SFX = Path(__file__).resolve().parents[1] / "app" / "static" / "film" / "sfx"
FX = Path(__file__).resolve().parents[1] / "app" / "static" / "film" / "fx"  # the motion effects library (render/remotion/src/studio/fx)
FX_FILES = ("fx.js", "fx.mjs", "catalog.md", "catalog.json")
LAUNCH_FILES = {"fx.js": "fx-launch.js", "fx.mjs": "fx-launch.mjs", "catalog.md": "catalog-launch.md", "catalog.json": "catalog-launch.json"}
LAUNCH_JSON = Path(__file__).resolve().parents[2] / "render" / "remotion" / "src" / "studio" / "fx" / "launch.json"  # the feature-launch grammar
GRAMMAR_CHECKER = Path(__file__).with_name("brag_grammar.py")  # ships as motion/check_grammar.py
KIT_CATALOG = Path(__file__).resolve().parents[2] / "render" / "remotion" / "src" / "studio" / "kit" / "catalog.json"  # the film styles


def pack_screens(screens: list[dict]) -> list[dict]:
    """The screens a launch film may show: the ones marked as showing the outcome. Settings, access and setup screens
    never reach the pack, so the film cannot show them."""
    return [s for s in screens if s.get("outcome")]


def script_markdown(story: dict) -> str:
    lines = [f"# The approved script: {story.get('title', '')}", "",
             "Final and signed off. Do not rewrite, shorten, reorder or add to it: every word is already recorded in",
             "voice/narration.wav (word times in voice/words.json).", ""]
    for act in ACTS:
        lines.append(f"## {act.title()}")
        for line in story.get(act) or []:
            words = line["text"].split()
            k = line.get("highlight", -1)
            lines.append(f"- {line['text']}" + (f"  (caption highlight: {words[k]})" if 0 <= k < len(words) else ""))
        lines.append("")
    end = story.get("end_card") or {}
    lines += ["## Reveal (on screen with the logo, at the start of the promise)", f"- {(story.get('reveal') or {}).get('on_screen', '')}", "",
              "## End card (with the logo)", f"- Line: {end.get('line', '')}", f"- Call to action: {end.get('cta', '')}", ""]
    return "\n".join(lines)


def readme(parts: dict) -> str:
    """The capabilities brief: what the studio gives this film and the rules it follows, from the pack's parts."""
    brand, fx = parts["brand"], (parts["brand"].get("effects") or {})
    music, sounds, broll, screens, facts = parts["music"], parts["sounds"], parts["broll"], parts["screens"], parts["facts"]
    groups: dict[str, list[str]] = {}
    for s in sounds:
        groups.setdefault(s.get("group") or s["id"], []).append(s["id"])
    cases: dict[str, list[dict]] = {}
    for clip in broll:
        for case in clip.get("use_cases") or []:
            cases.setdefault(case, []).append(clip)
    out = [
        f"# The studio's brief for this film: {parts['title']}", "",
        "Read this first. It tells you what the film is, what the studio gives you to make it, and the rules it follows.",
        "Everything listed here is in this folder (or at the path given) and is licensed for this film.", "",
        "## 1. The film",
        *(write_lines(parts) if parts.get("write") else [
        f"- A launch film for one feature ({parts['seconds']:.2f} s, {parts['width']}x{parts['height']}, 30 fps): marketing, problem first, it sells the outcome the buyer gets; never a walkthrough or tutorial.",
        "- The script (`script.md`) and the voice (`voice/narration.wav`, word times in `voice/words.json`) are final. The narration starts at 0.0 s in the film; the end card holds after the last word.",
        *(["- The script is the director's transcript: build the visuals it describes, row by row. Its timestamps are the plan; the recorded voice is the truth (each line's real start and end, and its speaker, are in `voice/words.json`): cut to the voice."] if parts.get("transcript") else []),
        ]),
        "", "## 2. The design system (use it exactly)",
        f"- Colours: primary {brand.get('primary')}, deep {brand.get('deep')}, accent {brand.get('accent')}, ink {brand.get('ink')}, muted {brand.get('muted')}, surface {brand.get('surface')}, background {brand.get('background')}, dark ground {brand.get('dark_ground')} (for the problem acts).",
        f"- Fonts: display {brand.get('display')}, body {brand.get('body')} (files in `fonts/`, also embedded in `design-system/tokens.css`). Corner radius {brand.get('radius')} px.",
        f"- Effects: gradients {'never' if fx.get('gradients') is False else 'allowed'}; shadows {fx.get('shadows', 'allowed')}; labels in {fx.get('label_case', 'any')} case; the accent colour {('only for brand moments' if fx.get('accent') == 'brand-only' else 'anywhere')}.",
        "- Every token is a CSS variable in `design-system/tokens.css` (`var(--primary-500)` ...). The brand book (`design-system/brand.md`, `foundations.md`, `components.md`, `patterns.md`) gives the voice, imagery rules and logo use; `film-brand.json` is the palette and effects as data.",
        f"- Logos: {', '.join(parts['logos'])} in `logos/` (the light version on light grounds, the dark version on dark grounds; never recolour it).",
        *(["", *look_lines(parts["look"], brand, parts["logos"])] if parts.get("look") else []),
        "", "## 3. The music library (`music.json`)",
        f"- {len(music)} licensed tracks with mood, energy, bpm and sections (intro, build, drop...), each with its file path. Choose one whose energy fits; you may start it at a section. The voice always sits on top: keep the music well under it.",
        "- Tracks the workspace's recent films used are already left out.",
        "", "## 4. Sound effects (`sounds.json`)",
        f"- {len(sounds)} CC0 effects by group: " + "; ".join(f"{g} ({len(ids)})" for g, ids in sorted(groups.items())) + ".",
        "- Each has its length and the second of its peak: put the peak on the moment it belongs to. Repeats use different variants. Keep them soft and sparse, under the voice.",
        *guidance_lines((parts.get("grammar") or {}).get("storyboard", {}).get("sound_guidance"), "Avoid in the sound:"),
        "", "## 5. The b-roll library (`broll.json`, previews in `broll/`)",
        f"- {len(broll)} licensed stock clips of real people at work, sharp, for this market, by use case:",
    ]
    for case, items in sorted(cases.items()):
        out.append(f"  - **{case}**: " + "; ".join(f"`{c['id']}` ({c.get('look', '')}, {c.get('seconds', 0)} s)" for c in items[:6]))
    out += ["- Each clip's file path, length, size and licence are in `broll.json`; `broll/<use case>.jpg` shows its clips. Use a clip for the moment its use case describes; trim it to the seconds you need. People in footage never speak. Footage is the buyer's world, never the product.",
            "", "## 6. The product screens (`screens/`)"]
    if screens:
        out += [f"- {len(screens)} screen(s) that show the outcome, with their exact text in `screens/screen-text.json`. Rebuild them live in the brand's colours (the question typing, the answer arriving, the result highlighted). Never invent a field, label or number a screen does not show.",
                "- A screen marked illustrative holds example data: keep an \"Example\" label in view whenever its numbers are on screen."]
    else:
        out += ["- No product screenshots. Draw the product UI the script describes as illustrative screens in the brand's design system, each with an \"Example\" label in view, using only the names, fields and values the script gives; never a feature, field or number the script does not describe."]
    out += [f"- {LEGIBLE}"]
    out += ["", "## 7. Facts on-screen words may quote (`brief.json`)" if facts else "## 7. On-screen words"]
    out += [f"- `{f['id']}`: {f['text']}" for f in facts[:30]] or ["- Only the script's own words: its narration and dialogue, and the on-screen text it quotes (in quotation marks in the Visual column)."]
    out += ["", "## 8. The rules",
            *(["- Show the product UI the script describes and nothing else: never settings, access or admin screens and no controls the script does not name."] if parts.get("transcript") else
              ["- Never show settings, access, permissions, admin or setup screens, and never invent such controls (no switches, toggles, revoke buttons or connection panels): safety may be said by the narration over outcome pictures."]),
            (f"- Captions (the operator asked for them): the narration on screen line by line (one phrase at a time, in sync with `voice/words.json`), never word by word, at {TEXT_PX['caption'][0]}-{TEXT_PX['caption'][1]} px. Keywords on screen, sentences in captions: on-screen text is {KEYWORD_WORDS} words or fewer and never repeats the caption."
             if parts.get("captions") else
             f"- No captions: the operator did not ask for them, so the film has no burnt-in captions. The voice carries the sentences; on-screen text is keywords only, {KEYWORD_WORDS} words or fewer, never repeating what is said."),
            "- Pacing is yours: how many shots and how long each stays. Cut when the idea changes; one screen continues as one shot (move across its parts) rather than coming back with a new entrance.",
            "- No cross-fades: two busy pictures never overlap (fade-through fades the old scene out fully before the new one comes in).",
            "- On-screen words come only from the script, the screens and the facts above; small illustrative UI labels are labelled as examples.",
            ("- People: footage from the library where it fits the moment; what the script or its director's notes ask to be illustrated (an animated scene) is drawn as a flat motion graphic in the brand's colours."
             if parts.get("transcript") else "- People: footage from the library only; never drawn people."),
            "", "## 9. The motion library (`motion/`)",
            *[f"- {line}" for line in motion_lines(parts.get("effects") or [], launch=bool(parts.get("grammar")))],
            *(["", "## 10. The feature-launch motion grammar (follow it)", *[f"- {line}" for line in grammar_lines(parts["grammar"])]] if parts.get("grammar") else []),
            *(["", "## 11. Storyboard principles (follow them)", *[f"- {line}" for line in storyboard_lines(parts["grammar"], captions=bool(parts.get("captions")))]] if parts.get("grammar") else []),
            "", f"## {12 if parts.get('grammar') else 10}. Storyboard and motion: devices to pick from (options, never a checklist)",
            *[f"- {line}" for line in devices(fx)],
            "", f"## {13 if parts.get('grammar') else 11}. What to write back",
            "- In `brag-plan.md`, the storyboard with the columns " + " | ".join(STORYBOARD_COLUMNS) + ": the Assets column names the music section, the sound ids and the b-roll clip ids each scene uses.",
            "- `storyboard.jpg`: one key frame per scene, drawn at the film's size before anything is animated, labelled with its scene id, time, shot size and keyword.",
            "- `work/check/text-boxes.json`: the readable text on screen every 0.5 s (" + TEXT_BOXES + ").",
            "- In `brag-plan.md`, name the motion-library effects each scene uses (their ids) in its Motion or Transition column.",
            *(["- `grammar.json` (format in the grammar and storyboard sections): every hand-over, the spine object, the visual idea of every line, every shot and every card. "
               "Run `python motion/check_grammar.py <this pack> brag-output/grammar.json` until it prints `grammar: ok`."] if parts.get("grammar") else []),
            "- Write `assets-used.json`: {\"music\": \"<track id>\", \"sounds\": [\"<id>\", ...], \"broll\": [\"<clip id>\", ...]}.", ""]
    return "\n".join(out)


STORYBOARD_COLUMNS = ("Scene", "Time", "Line idea", "Shot size", "Layers (ground / context / focal)", "Hero (% of frame)", "Keyword", "Action",
                      "Tone", "Relation", "Transition", "Sound", "Assets")
_STORY = json.loads(LAUNCH_JSON.read_text(encoding="utf-8")).get("storyboard", {}).get("limits", {}) if LAUNCH_JSON.exists() else {}
TEXT_PX = _STORY.get("text_px") or {"ui": 28, "headline": 96, "caption": [40, 48]}   # on screen at 1080p, camera zoom included
KEYWORD_WORDS = int(_STORY.get("keyword_words") or 4)
MIN_TEXT_PX = TEXT_PX["ui"]   # the smallest readable text (UI); headlines and captions have their own floors
LEGIBLE = (f"One hero per frame, filling 40-60% of it: to show detail, zoom in rather than shrink the UI. On screen at 1080p, camera zoom included: "
           f"UI text {TEXT_PX['ui']} px or more, headlines {TEXT_PX['headline']} px or more, captions (when the film has them) {TEXT_PX['caption'][0]}-{TEXT_PX['caption'][1]} px. "
           "A whole-window shot is only a short establishing shot; then the camera goes close to the part that matters.")
TEXT_BOXES = ('{"frames": [{"t": seconds, "boxes": [{"text", "x", "y", "w", "h", "px": the rendered font size on screen, '
              '"role": "ui" | "headline" | "caption", "texture": true for words not meant to be read}]}]}')


def devices(fx: dict) -> list[str]:
    """What hand-made launch films do well, as options for the storyboard and the animation. Generic: no product, brand or
    film is named, and nothing here is required."""
    flat = fx.get("gradients") is False
    return [
        "**Storyboard.** Columns " + ", ".join(STORYBOARD_COLUMNS) + ". Line idea is the picture that makes the line true; Keyword is the on-screen "
        f"text ({KEYWORD_WORDS} words or fewer, never the caption), or none; Action is the shot's one main action; Relation names how this scene "
        "relates to the next (the grammar's relations) and Transition the hand-over that relation allows.",
        "**The spine object.** One object travels through the film and changes state in every act: asked or empty in the hook, buried or failing in "
        "the stakes, working in the proof, solved in the payoff.",
        "**Pictures for problems.** Show what the line says happens: things pile on top of the spine object (\"buried\"), a clock or a progress bar "
        "visibly crawls (\"waiting\"), tabs multiply and shrink (\"digging\"), a value goes red (\"failing\"). A label is not a picture.",
        "**One reveal.** The product reveal, once, on the product's real screen: a circle that opens from the point where the last shot landed. "
        "Hold a beat before it.",
        "**Proof in several moments.** Two or three different product moments (do it, see the result, see what it changes). The pacing is yours: "
        "cut when the idea changes; the same screen continues as one shot (move across its parts) rather than coming back with a new entrance.",
        "**Payoff.** Short lines, one idea each, then the recurring object, solved.",
        "**Entrances and exits.** Elements decelerate into place and accelerate out (the motion tokens); springs settle with little or no overshoot; "
        "headlines rise line by line from behind a mask (`line-reveal`) with one accent word in a solid colour; nothing moves linearly.",
        "**The product in use.** Typing with uneven keystroke timing, pauses after punctuation and a blinking caret; answers that stream in word by word; "
        "a lookup whose spinner turns into a check; a cursor that travels on curves and shows a press and a ripple on each click; the camera pushing toward "
        "the input while typing, then moving to each answer at a readable scale.",
        "**On the word.** Elements land on the word that names them (`voice/words.json`): a number counts up, a bar fills, a status dot lights, a "
        "strike-through draws. Sounds land on words too: rising for a good state, neutral for a warning, low for a failure; a dropped note or a moment of "
        "silence can be a beat.",
        ("**No idle motion.** Nothing drifts without a purpose: a frame being read may hold still. The background is the brand's ground "
         "(this brand is flat: no glows, light sweeps or soft gradients)." if flat else
         "**No idle motion.** Nothing drifts without a purpose: a frame being read may hold still. The background is the brand's ground."),
    ]


def kit_styles() -> dict[str, dict]:
    """The studio's film styles (the kit catalogue's presets), by id."""
    return {s["id"]: s for s in json.loads(KIT_CATALOG.read_text(encoding="utf-8")).get("styles") or []}


def style_entry(style: str | None) -> dict | None:
    """The catalogue entry for the look an operator picked for this film (None for no pick); an unknown id is refused."""
    if not style:
        return None
    styles = kit_styles()
    if style not in styles:
        sys.exit(f"Unknown style {style!r}. Choose one of: {', '.join(sorted(styles))}.")
    return styles[style]


def look_lines(entry: dict, brand: dict, logos: list[str]) -> list[str]:
    """The README's section on the look the operator picked: the preset's use and recipe, for a page (not the kit)."""
    fx = brand.get("effects") or {}
    lines = [f"### The film's look: {entry['name']} (the operator chose it for this film)", f"- {entry['use']}"]
    if entry["id"] == "dark-keynote":
        ground = brand.get("dark_ground") or fx.get("dark_ground")
        dark_logo = next((name for name in logos if "dark" in name), "the logo made for dark grounds")
        lines.append(f"- The colour script: the problem acts stand on the brand's dark ground {ground or '(a near-black of the primary colour hue, never the ink colour)'} "
                     f"(panels one step up in the same hue, light type, the logo made for dark grounds, `{dark_logo}`); from the reveal onward the light ground. "
                     "The keynote staging (one idea per shot, huge type, the product turning into place) holds throughout.")
    lines.append(f"- Recipe: {entry['recipe']}")
    if fx.get("gradients") is False:
        lines.append("- This brand is flat: no glows, light pools, light sweeps, reflections or glass sheen; the recipe's flat-brand pieces "
                     "(hard-edged rings, floors and colour fields) stand in.")
    lines += ["- The pieces the recipe names (StyleStage, StageRings, DeviceTurn, ...) are the studio's Remotion components: build their look in "
              "your page or with `motion/` effects (rings: `logo-circle`, `dot-field`; floors: the grids in `rising-bars` and `ui-room`; reveals: "
              "`iris`, `pattern-to-logo`, `zoom-through`; type: `blur-focus`, `accent-word`).",
              "- The design system still decides colours, fonts and effects; the look decides the staging. Animate it in your own way."]
    return lines


WORDS_PER_SECOND = 2.4  # the narrator's real rate (film_script.FILM_SPEC words_per_second)
SCRIPT_ACTS = ("hook", "stakes", "promise", "proof", "payoff")


def write_lines(parts: dict) -> list[str]:
    """Section 1 of a brief pack's README: no script yet, the run writes it from the feature's brief."""
    lo, hi = parts["write"]["seconds"]
    words = (round((lo - 4) * WORDS_PER_SECOND), round((hi - 4) * WORDS_PER_SECOND))  # less the thumbnail beat, breaths and end card
    return [
        f"- A launch film for one feature, {lo}-{hi} s, {parts['width']}x{parts['height']}, 30 fps: marketing, problem first, it sells the outcome the "
        "buyer gets; never a walkthrough or tutorial.",
        "- **There is no script yet: you write it.** Its source is `brief.json`: the feature (`feature`: description, summary, audience, benefit), "
        "the PMM's decision (`pmm_decision`: the buyer's problem, why it sells, the marketable points, the positioning, the required messages and "
        "the call to action) and its statements as numbered facts (`facts`). Every claim comes from there and the required messages are said.",
        *guidance_lines((parts.get("grammar") or {}).get("storyboard", {}).get("script_guidance"), "Avoid in the script:"),
        f"- The narrator is the workspace's own voice. About {words[0]}-{words[1]} words in all (it speaks about {WORDS_PER_SECOND} words a "
        "second). The end card is shown, not spoken: if the call to action is said, it is the last spoken line, without menu paths.",
        "- Write `brag-output/script.json`: `{\"title\": \"...\", \"hook\": [{\"text\": \"...\", \"highlight\": <word position, optional>}], "
        "\"stakes\": [...], \"promise\": [...], \"proof\": [...], \"payoff\": [...], \"reveal\": {\"on_screen\": \"...\"}, "
        "\"end_card\": {\"line\": \"...\", \"cta\": \"...\"}, \"music\": \"<track id from music.json>\"}`. The five acts in that "
        "order, each with at least one line; how many lines each act has is yours. Also write `brag-output/script.md` for people to read.",
        "- After the storyboard is approved, the studio records your script: `script.md` and `voice/` (narration.wav, word times in "
        "`voice/words.json`) then appear in this pack, and the voice is final. Cut the film to the real word times.",
    ]


class ScriptProblem(ValueError):
    """A run's `script.json` cannot be recorded (the message says why; the run is asked to fix it)."""


def read_script(path: Path) -> dict:
    """A run's `script.json` checked: the five acts in order, each with spoken lines, a reveal and an end card."""
    try:
        story = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ScriptProblem(f"The script cannot be recorded: `brag-output/script.json` is missing or not JSON ({type(exc).__name__}).") from exc
    if not isinstance(story, dict):
        raise ScriptProblem("The script cannot be recorded: `brag-output/script.json` is not a JSON object.")
    problems = [f"`{act}` needs at least one line with text" for act in SCRIPT_ACTS
                if not [ln for ln in story.get(act) or [] if isinstance(ln, dict) and str(ln.get("text") or "").strip()]]
    if not str((story.get("end_card") or {}).get("line") or "").strip():
        problems.append("`end_card.line` is missing")
    if problems:
        raise ScriptProblem("The script cannot be recorded: " + "; ".join(problems) + ".")
    for act in SCRIPT_ACTS:
        story[act] = [{**ln, "text": " ".join(str(ln["text"]).split()), "speaker": "narrator"} for ln in story[act] if str(ln.get("text") or "").strip()]
    return story


def brief_pack(source: Path, out: Path, *, style: str | None = None, seconds: tuple[int, int] = (45, 60), motion: str = "launch",
               captions: bool = False) -> Path:
    """A brief pack: a built pack's studio assets, screens and feature brief without its script and voice, so the run
    writes its own script from the brief. The voice is recorded later (`record_voice`)."""
    look = style_entry(style)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(source, out, ignore=shutil.ignore_patterns("voice", "script.md", "README.md", "motion"))
    meta = json.loads((source / "pack.json").read_text(encoding="utf-8")) if (source / "pack.json").exists() else {}
    meta = {k: v for k, v in meta.items() if k not in ("transcript",)} | {"style": style, "motion": motion, "captions": captions, "write": {"seconds": list(seconds)}}
    (out / "pack.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return refresh(out)


def record_voice(out: Path, script_path: Path) -> Path:
    """The run's approved script recorded into a brief pack with the workspace's narrator: `script.md`, `voice/`
    (one track, word times) and the README of a scripted pack. Needs the workspace's voice connection."""
    from app.services import film_music, film_script as fsc, film_studio as fs

    story = read_script(script_path)
    track = film_music.track(story["music"]) if story.get("music") else None
    bpm = int((track or {}).get("bpm") or 112)
    (out / "voice").mkdir(parents=True, exist_ok=True)
    work = out / "voice" / ".takes"
    narrated = fs._narrate({"scenes": fsc.voice_rows(story), "voice_speed": float(story.get("voice_speed") or 1.1)}, work, preview=False)
    timing = fsc.act_timeline(narrated, bpm)
    _voice(narrated, {a["id"]: a["start"] for a in timing["acts"]}, timing, out / "voice")
    shutil.rmtree(work, ignore_errors=True)
    (out / "script.md").write_text(script_markdown(story), encoding="utf-8")
    meta = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    meta.pop("write", None)
    (out / "pack.json").write_text(json.dumps({**meta, "scripted_by": "run"}, indent=1), encoding="utf-8")
    return refresh(out)


def grammar_lines(grammar: dict) -> list[str]:
    """The README's grammar section, from launch.json: principles, the relation table, the animations, the motion tokens
    and the limits the checker holds a run to."""
    limits = grammar["limits"]
    lines = [
        "**Carry an object across every cut.** A card becomes the next screen, a field becomes the window, a shape stays where it is while the "
        "scene changes around it. In a container transform the containers are the shared element: while they transform, their contents swap.",
        f"**Few transition types, always mapped the same way.** Use 3-4 types in the film: the default cut, at most {limits['decorative_types']} "
        f"decorative types and exactly {limits['reveals']} reveal; one relation always gets the same transition.",
        "**Motion follows physics.** Decelerate into place, accelerate out. Springs settle with little or no overshoot. Nothing moves linearly, and "
        "nothing drifts without a purpose.",
        f"**One idea per frame.** Large type, {KEYWORD_WORDS} words or fewer on screen, held long enough to read.",
        "**Edit to the music.** Cut on the beat; hold for a beat before the reveal. Every hand-over lands on a line end or a comma of the voice "
        f"(within {limits['snap_seconds']} s), never mid-phrase.",
        f"**Space the designed transitions.** Every transition but the default cut starts at least {limits['designed_gap_seconds']:g} s after the "
        f"previous designed one and is followed by at least {limits['hold_after_seconds']:g} s of hold, so they never land back to back; and it "
        "lasts within its relation's token range (below), so no 3-frame morphs and no slow 2-second wipes.",
        "**Real UI.** Pixel-perfect, the product's own screens at a realistic interaction speed, slightly sped up. In a portrait or square frame, "
        "rebuilt UI (a chat, a table, cards: drawn from the screen's extracted text) is rebuilt at the frame's width so its text wraps inside the card "
        "(`device-frame` takes a builder for this): nothing is cut and it looks native to the format. A real screenshot is cropped to the region the "
        "storyboard picks for that shot (the answer row, the input field), snapped to whole elements with some padding: never cut through a line of "
        "text, and when the region is wider than the frame, scale it down rather than crop further.",
        f"**Colour moments are rare.** At most {limits['colour_moments']} brand-colour wash in the whole film.",
        "**Every hand-over names its relation** (the Relation column and `grammar.json`), and uses only a transition that relation allows:",
    ]
    table, (lo_s, hi_s) = grammar.get("durations_ms") or {}, grammar.get("film_stretch_range") or (1.2, 1.5)
    for name, r in grammar["relations"].items():
        span = (f" Lasts {table[r['duration'][0]] / 1000 * lo_s:.2f}-{table[r['duration'][1]] / 1000 * hi_s:.2f} s "
                f"({r['duration'][0]}-{r['duration'][1]})." if r.get("duration") and table else "")
        lines.append(f"  - `{name}`: {r['when']}. Use {', '.join(f'`{x}`' for x in r['transitions'])}. {r.get('note', '')}{span}".rstrip())
    lines.append("**Animations by use** (all in this pack's library):")
    for a in grammar.get("animations") or []:
        lines.append(f"  - {a['use']}: {', '.join(f'`{x}`' for x in a['pieces'])}." + (f" {a['note']}" if a.get("note") else ""))
    lines += [
        "**Motion tokens** (in `fx.js`; every effect here already uses them): standard easing cubic-bezier(0.2, 0, 0, 1) for most movement; "
        "emphasized decelerate cubic-bezier(0.05, 0.7, 0.1, 1) for things entering (hero cards, the reveal); emphasized accelerate "
        "cubic-bezier(0.3, 0, 0.8, 0.15) for things leaving. Durations follow Material's scale (50-1000 ms) stretched about 1.3x for film (it is "
        "watched at a distance, not touched): about 300 ms for small UI, 500-650 ms for container transforms and the reveal. Stagger 30-50 ms "
        "between items. Your own motion uses the same tokens.",
        "**`grammar.json`** (write it in `brag-output/`): `{\"handovers\": [{\"from\": \"S01\", \"to\": \"S02\", \"at\": <film seconds>, "
        "\"duration\": <seconds, 0 for a cut>, \"relation\": \"next-point\", \"transition\": \"cut-on-beat\", \"shape\": \"circle\" (shape-reveal only), \"colour\": true (a reveal that is also the colour moment)}], \"cards\": [{\"scene\": "
        "\"S01\", \"text\": \"<the words on the card>\"}]}`. Check it with `motion/check_grammar.py` (it prints every problem and "
        "`grammar: ok` when there are none); hand-over snapping is checked once the voice is recorded.",
    ]
    return lines


def storyboard_lines(grammar: dict, *, captions: bool = False) -> list[str]:
    """The README's storyboard principles (launch.json `storyboard`) and the parts of grammar.json the checker reads.
    Without captions (the default) the keyword principle speaks of the voice, not of captions."""
    sb = grammar.get("storyboard") or {}
    principles = [p if captions or not p.startswith("Keywords on screen") else
                  f"Keywords on screen: on-screen text of {KEYWORD_WORDS} words or fewer that never repeats what the voice says. No captions: the "
                  "operator did not ask for them." for p in sb.get("principles") or []]
    lines = [f"**{p.split('.')[0]}.**{p[len(p.split('.')[0]) + 1:]}" for p in principles]
    lim = sb.get("limits") or {}
    lines += [
        "**Write the beat sheet first.** Before any layout: the spine object and its state in each act, then the visual idea for every script line "
        "(what we see that makes it true), then the shots.",
        "**In `grammar.json`** add: `\"spine\": {\"object\": \"...\", \"states\": [{\"act\", \"scene\", \"state\"}]}`, `\"lines\": [{\"act\", \"line\", "
        "\"idea\", \"scene\"}]` (every script line), `\"shots\": [{\"scene\", \"act\", \"start\", \"end\", \"size\": " + " | ".join(sb.get("shot_sizes") or [])
        + ", \"hero\", \"hero_share\": 0.4-0.6, \"layers\": {\"ground\", \"context\", \"focal\"}, \"action\": " + " | ".join(sb.get("actions") or [])
        + ", \"tone\": dark | light | colour, \"beat\": reveal | trust | admin (when it is one), \"screen\" (when it shows a product screen), "
        "\"end_card\": true (the end card only)}]` and `\"cards\": [{\"scene\", \"text\", \"kind\": keyword | end-card}]`. The checker holds every "
        f"principle above that can be counted (nearly still frames: measure them after the render and aim for {lim.get('still_share_aim', [0.3, 0.35])[1]:.0%} or less, "
        "with the content's own action).",
    ]
    guide = sb.get("motion_guidance") or {}
    if guide:
        lines.append(f"**{guide.get('intro', 'Motion that serves the shot.')}**")
        lines += [f"  - {x}" for x in guide.get("do") or []]
        lines.append("**Avoid what spoils the experience:**")
        lines += [f"  - {x}" for x in guide.get("avoid") or []]
    if sb.get("lessons"):
        lines.append("**Lessons from earlier films: never repeat these.**")
        lines += [f"  - {x}" for x in sb["lessons"]]
    return lines


def guidance_lines(guide: dict | None, avoid_title: str) -> list[str]:
    """A guidance block (intro, do, avoid) from launch.json as README bullets; nothing when the pack has no grammar."""
    if not guide:
        return []
    return [f"- **{guide.get('intro', '')}**", *[f"  - {x}" for x in guide.get("do") or []],
            f"- **{avoid_title}**", *[f"  - {x}" for x in guide.get("avoid") or []]]


def motion_lines(effects: list[dict], *, launch: bool = False) -> list[str]:
    """What the pack's motion library offers, for the README (effects from motion/catalog.json)."""
    if not effects:
        return ["No motion library in this pack: animate in your own way."]
    groups: dict[str, list[str]] = {}
    for e in effects:
        groups.setdefault(e.get("group", "other"), []).append(f"`{e['id']}`")
    titles = {"transition": "Transitions", "type": "Type", "ui": "Product UI", "shape": "Shapes, backgrounds and logos"}
    return [
        f"The studio's motion effects library: {len(effects)} effects, each a pure function of time that returns a tree of styled boxes, text, SVG "
        "and canvas drawings for one frame. Load `motion/fx.js` in the film page (the global `StudioFx`, or import `motion/fx.mjs`), then for "
        "every frame: `StudioFx.render(stage, tree)` and `await StudioFx.ready(stage)` before the capture.",
        "Every effect takes `env = {w, h, brand, footage?, screen?, logo?}` with `brand` = `design-system/film-brand.json`: it follows the design "
        "system (on a flat brand it draws its hard-edged variant) and never sets text under 32 px. Transitions take `{from, to, p, env}`: the two "
        "scenes as trees and the hand-over's progress 0..1.",
        "`motion/catalog.md` describes each effect (what it does, its call, its flat-brand behaviour) with a working example; read it in Inspect. "
        "Footage in a page: headless browsers often cannot decode H.264, so extract a clip to numbered frames once and use "
        "`StudioFx.sequenceFrame(pattern, fps, count, t)`.",
        *[f"{titles.get(g, g)}: " + ", ".join(ids) + "." for g, ids in groups.items()],
        ("This is the feature-launch set: only these effects exist in this pack, and the grammar below says which transition each hand-over uses. "
         "Your own motion follows the same grammar." if launch else
         "Capabilities, never a checklist: use what serves the shot, combine effects, or animate in your own way."),
    ]


def copy_motion(out: Path, motion: str = "launch") -> list[dict]:
    """The motion library into `out/motion`, and its effects (empty when the library was not built). `launch` (the default
    for every /brag film) ships only the feature-launch subset (fx-launch.js and its catalogue, renamed fx.js, catalog.md
    ...), its grammar (`launch.json`) and the grammar checker; `full` ships the whole library (for experiments)."""
    files = LAUNCH_FILES if motion == "launch" else {name: name for name in FX_FILES}
    if not (FX / files["catalog.json"]).exists():
        if motion == "launch" and (FX / "catalog.json").exists():
            sys.exit("The motion library's launch subset is not built: run `node render/remotion/scripts/build_fx.mjs`.")
        return []
    if (out / "motion").exists():
        shutil.rmtree(out / "motion")
    (out / "motion").mkdir(parents=True)
    for name, source in files.items():
        if (FX / source).exists():
            shutil.copyfile(FX / source, out / "motion" / name)
    if motion == "launch":
        shutil.copyfile(LAUNCH_JSON, out / "motion" / "launch.json")
        shutil.copyfile(GRAMMAR_CHECKER, out / "motion" / "check_grammar.py")
    return [{k: e.get(k) for k in ("id", "n", "name", "group")} for e in json.loads((FX / files["catalog.json"]).read_text(encoding="utf-8")).get("effects") or []]


def launch_grammar(motion: str) -> dict | None:
    """The feature-launch grammar for a launch pack's README (None for the full library)."""
    return json.loads(LAUNCH_JSON.read_text(encoding="utf-8")) if motion == "launch" else None


def refresh(out: Path, style: str | None = None, motion: str | None = None, captions: bool | None = None) -> Path:
    """An existing pack brought up to date with the studio's current library and brief (its script, voice, screens,
    b-roll and music choices are kept): the motion library is copied in and README.md is written again. `style` picks
    the film's look (a kit style id); without it the pack keeps the look it had."""
    meta = json.loads((out / "pack.json").read_text(encoding="utf-8")) if (out / "pack.json").exists() else {}
    style = style or meta.get("style")
    look = style_entry(style)
    motion = motion or meta.get("motion") or "launch"
    captions = bool(meta.get("captions", False)) if captions is None else captions  # burnt-in captions only when asked for
    brand = json.loads((out / "design-system" / "film-brand.json").read_text(encoding="utf-8"))
    words_file = out / "voice" / "words.json"
    words = json.loads(words_file.read_text(encoding="utf-8")) if words_file.exists() else {}
    read = lambda name, key: json.loads((out / name).read_text(encoding="utf-8")).get(key) or [] if (out / name).exists() else []  # noqa: E731
    screens = json.loads((out / "screens" / "screens.json").read_text(encoding="utf-8")) if (out / "screens" / "screens.json").exists() else []
    script = out / "script.md"
    title = re.sub(r"^# The approved script: ", "", (script.read_text(encoding="utf-8").splitlines() or [""])[0]).strip() if script.exists() else ""
    title = title or ((json.loads((out / "brief.json").read_text(encoding="utf-8")).get("feature") or {}).get("name", "") if (out / "brief.json").exists() else "")
    width, height = (meta.get("size") or [1920, 1080])[:2]  # the format's frame (landscape 1920x1080, portrait 1080x1920)
    parts = {"title": title, "seconds": float(words.get("film_seconds") or 0), "width": int(width), "height": int(height), "brand": brand,
             "logos": sorted(p.name for p in (out / "logos").iterdir()), "music": read("music.json", "tracks"), "sounds": read("sounds.json", "sounds"),
             "broll": read("broll.json", "clips"), "screens": screens, "facts": read("brief.json", "facts"), "effects": copy_motion(out, motion),
             "grammar": launch_grammar(motion),
             "transcript": bool(meta.get("transcript") or ("title" in meta and "feature_id" not in meta)), "look": look,
             "write": meta.get("write") if not words_file.exists() else None, "captions": captions}
    (out / "README.md").write_text(readme(parts), encoding="utf-8")
    (out / "pack.json").write_text(json.dumps({**meta, "style": style, "motion": motion, "captions": captions}, indent=1), encoding="utf-8")
    return out


def _voice(narrated: list[dict], acts: dict, timing: dict, out: Path) -> None:
    """One voice track (the act takes placed at their act starts) and absolute word times."""
    pcm, params, rate, width, channels = b"", None, 0, 0, 0
    cursor = 0.0
    for row in narrated:
        start = acts[row["id"]]
        for line in row.get("lines") or []:
            with wave.open(line["take"]) as w:
                if params is None:
                    params, rate, width, channels = w.getparams(), w.getframerate(), w.getsampwidth(), w.getnchannels()
                at = start + float(line["start"])
                pad = int(round((at - cursor) * rate))
                pcm += b"\x00" * max(0, pad) * width * channels
                frames = w.readframes(w.getnframes())
                pcm += frames
                cursor = at + w.getnframes() / rate
    with wave.open(str(out / "narration.wav"), "wb") as w:
        w.setparams(params)
        w.writeframes(pcm)
    words = [{"word": x["text"], "start": round(x["start"], 3), "end": round(x["end"], 3), "act": x["act"]} for x in timing["words"]]
    (out / "words.json").write_text(json.dumps({"seconds": round(timing["speech_end"], 3), "film_seconds": round(timing["seconds"], 3),
                                                "acts": [{"act": a["id"], "start": round(a["start"], 3), "end": round(a["end"], 3)} for a in timing["acts"]],
                                                "words": words}, indent=1), encoding="utf-8")


def studio_assets(out: Path, *, film: str, market: str | None) -> dict:
    """The studio's part of every pack: the design system, logos and fonts, the music library, the sound effects and
    the b-roll library for the market (recently used clips last), each written into `out`."""
    from app.services import broll_library, brand_book, collateral_design as cd, film_music, film_studio as fs
    from app.services.marketing_video import design_font_files, stage_brand

    ds = cd.get()
    brand = cd.video_brand()
    (out / "design-system" / "tokens.css").write_text(cd.css(ds), encoding="utf-8")
    (out / "design-system" / "design-system.json").write_text(cd.export_json(ds), encoding="utf-8")
    (out / "design-system" / "film-brand.json").write_text(json.dumps(brand, indent=1), encoding="utf-8")
    book = cd.stored().get("brand_book")
    for name, text in (brand_book.markdown(ds, book).items() if book else []):
        (out / "design-system" / name).write_text(text, encoding="utf-8")
    stage_brand(out / "logos")
    logos = sorted(p.name for p in (out / "logos").iterdir())
    for source, name in design_font_files():
        (out / "fonts" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, out / "fonts" / name)
    music = [{**t, "path": str(film_music.file_of(film_music.track(t["id"])) or "")} for t in film_music.catalogue()]
    (out / "music.json").write_text(json.dumps({"tracks": music}, indent=1, default=str), encoding="utf-8")
    manifest = json.loads((SFX / "manifest.json").read_text(encoding="utf-8"))
    sounds = [{k: s.get(k) for k in ("id", "group", "category", "seconds", "peak", "description")} | {"path": str(SFX / s["file"]), "licence": "CC0"}
              for s in manifest.get("sounds") or []]
    (out / "sounds.json").write_text(json.dumps({"sounds": sounds}, indent=1), encoding="utf-8")
    library = broll_library.clips(market, film=film)
    # absolute paths only: the library's own relative `file` and `preview` do not resolve from the pack
    broll = [{**{k: v for k, v in c.items() if k not in ("file", "preview")}, "path": str(broll_library.file_of(c))} for c in library]
    (out / "broll.json").write_text(json.dumps({"market": market, "clips": broll}, indent=1, default=str), encoding="utf-8")
    cases: dict[str, list[Path]] = {}
    for clip in library:
        preview = broll_library.preview_of(clip)
        for case in clip.get("use_cases") or []:
            if preview:
                cases.setdefault(case, []).append(preview)
    for case, previews in cases.items():
        fs.contact_sheet(previews[:8], out / "broll" / f"{case}.jpg", columns=4, width=1600, labels=[p.stem for p in previews[:8]])
    return {"brand": brand, "logos": logos, "music": music, "sounds": sounds, "broll": broll, "effects": copy_motion(out)}


def stage_screens(feature_id, out: Path) -> list[dict]:
    """The feature's outcome screens copied into `out/screens` (01.png, ...) with `screens.json` and their exact text
    (`screen-text.json`, one vision call per new screen). Settings screens never reach a pack."""
    from app.services import film_studio as fs

    (out / "screens").mkdir(parents=True, exist_ok=True)
    screens = pack_screens(fs.screenshots({"id": feature_id})) if feature_id else []
    listed = []
    for s in screens:
        src = fs.screen_file(s["id"])
        if src:
            name = f"{len(listed) + 1:02d}{Path(src).suffix}"
            shutil.copyfile(src, out / "screens" / name)
            listed.append({"file": name, "id": s["id"], "caption": s.get("caption", ""),
                           "illustrative": bool(s.get("illustrative")) or str(s.get("caption", "")).startswith("Illustrative outcome")})
    (out / "screens" / "screens.json").write_text(json.dumps(listed, indent=1), encoding="utf-8")
    extracts = fs._screen_extracts({"scenes": []}, out / "screens" / ".cache", [s["id"] for s in listed]) if listed else []
    (out / "screens" / "screen-text.json").write_text(json.dumps(extracts, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(out / "screens" / ".cache", ignore_errors=True)
    return listed


def feature_pack(feature: dict, decision: dict, out: Path, *, size: tuple[int, int] = (1920, 1080), seconds: tuple[int, int] = (45, 60),
                 style: str | None = None, motion: str = "launch", captions: bool = False, operator_request: str = "") -> Path:
    """The pack for one feature, straight from the PMM's output: the feature brief and the PMM decision (`brief.json`),
    the outcome screens, the studio's assets and the README. No script and no voice: the run writes the script, the
    studio records it (`record_voice`). Every film the app makes starts here (services/brag_film.py)."""
    from app.services import film_studio as fs
    from app.services.market import current as current_market

    style_entry(style)  # an unknown look is refused before anything is written
    if out.exists():
        shutil.rmtree(out)
    for sub in ("design-system", "logos", "fonts", "screens", "broll"):
        (out / sub).mkdir(parents=True)
    feature_id = feature.get("id")
    market = current_market().country or None
    film = f"brag:{feature_id or re.sub(r'[^a-z0-9]+', '-', str(feature.get('name') or 'film').lower()).strip('-')[:60]}"
    studio_assets(out, film=film, market=market)
    stage_screens(feature_id, out)
    payload = fs.film_brief_payload(feature)
    brief = {"feature": payload, "pmm_decision": decision or {}, "facts": facts_from(payload, decision or {})}
    if operator_request:
        brief["operator_request"] = operator_request  # the person's extra instruction for this film (the content rules still win)
    (out / "brief.json").write_text(json.dumps(brief, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    meta = {"film": film, "market": market, "feature_id": feature_id, "style": style, "motion": motion, "captions": captions,
            "size": [int(size[0]), int(size[1])], "write": {"seconds": [int(seconds[0]), int(seconds[1])]}}
    (out / "pack.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return refresh(out)


# ---------------------------------------------------------------------------------------------------------------------
# Retired (kept for reference, not wired): the hybrid pipeline, where the in-app pipeline wrote and voiced the story and
# Brag only animated it (`build`, from a campaign's signed-off content), and the director's-transcript pack
# (`transcript`). Every film now goes through the brief pipeline: `feature_pack` → the run writes the script →
# `record_voice` → the run builds (services/brag_film.py).
# ---------------------------------------------------------------------------------------------------------------------
def build_from_transcript(transcript: Path, voice_dir: Path, out: Path, *, title: str, style: str | None = None) -> Path:
    """A pack for a finished director's transcript (Timestamp | Visual | Voiceover) and its recording (`voice_dir`:
    narration.wav and words.json with each line's start, end and speaker). No story step: the transcript is final;
    without product screenshots the product UI is drawn as labelled illustrations."""
    from app.services.market import current as current_market

    words = json.loads((voice_dir / "words.json").read_text(encoding="utf-8"))
    look = style_entry(style)
    if out.exists():
        shutil.rmtree(out)
    for sub in ("voice", "design-system", "logos", "fonts", "screens", "broll"):
        (out / sub).mkdir(parents=True)
    head = (f"# The approved script: {title}\n\nFinal and signed off: the director's transcript. Do not rewrite, shorten, reorder or add to "
            "its voiceover and dialogue: every line is recorded in voice/narration.wav (each line's real time and speaker in voice/words.json).\n\n")
    (out / "script.md").write_text(head + transcript.read_text(encoding="utf-8"), encoding="utf-8")
    for name in ("narration.wav", "words.json"):
        shutil.copyfile(voice_dir / name, out / "voice" / name)
    (out / "screens" / "screens.json").write_text("[]", encoding="utf-8")
    (out / "brief.json").write_text(json.dumps({"facts": []}), encoding="utf-8")
    market = current_market().country or None
    film = "brag:" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    assets = studio_assets(out, film=film, market=market)
    parts = {"title": title, "seconds": float(words.get("film_seconds") or 0), "width": 1920, "height": 1080, **assets,
             "screens": [], "facts": [], "transcript": True, "look": look, "grammar": launch_grammar("launch")}
    (out / "README.md").write_text(readme(parts), encoding="utf-8")
    (out / "pack.json").write_text(json.dumps({"film": film, "market": market, "title": title, "transcript": True, "style": style, "motion": "launch"}, indent=1), encoding="utf-8")
    return out


def build_pack(content_path: Path, voice_dir: Path, out: Path, *, style: str | None = None) -> Path:
    """Write the pack for one feature's signed-off content into `out` (replaced)."""
    from app.services import film_script as fsc, film_studio as fs
    from app.services.market import current as current_market

    content = json.loads(content_path.read_text(encoding="utf-8"))
    story = content.get("story") or {}
    if not story.get("hook"):
        sys.exit("The content has no signed-off story.")
    look = style_entry(style)
    if out.exists():
        shutil.rmtree(out)
    for sub in ("voice", "design-system", "logos", "fonts", "screens", "broll"):
        (out / sub).mkdir(parents=True)
    (out / "script.md").write_text(script_markdown(story), encoding="utf-8")

    narrated = fs._narrate({"scenes": fsc.voice_rows(story), "voice_speed": content.get("voice_speed") or 1.1}, voice_dir, preview=False)
    chosen, bpm = fs._music_source(content)
    timing = fsc.act_timeline(narrated, int(bpm or 112))
    _voice(narrated, {a["id"]: a["start"] for a in timing["acts"]}, timing, out / "voice")

    market = current_market().country or None
    film = f"brag:{content.get('feature_id') or content_path.stem}"
    assets = studio_assets(out, film=film, market=market)
    brand, logos, music, sounds, broll = assets["brand"], assets["logos"], assets["music"], assets["sounds"], assets["broll"]
    screens = pack_screens(fs.screenshots({"id": content.get("feature_id")}) if content.get("feature_id") else content.get("screenshots") or [])
    if not screens:
        sys.exit("The feature has no screen marked as showing the outcome (Launches → Screens for films).")
    listed = []
    for s in screens:
        src = fs.screen_file(s["id"])
        if src:
            name = f"{len(listed) + 1:02d}{Path(src).suffix}"
            shutil.copyfile(src, out / "screens" / name)
            listed.append({"file": name, "id": s["id"], "caption": s.get("caption", ""),
                           "illustrative": bool(s.get("illustrative")) or str(s.get("caption", "")).startswith("Illustrative outcome")})
    (out / "screens" / "screens.json").write_text(json.dumps(listed, indent=1), encoding="utf-8")
    extracts = fs._screen_extracts({"scenes": []}, out / "screens" / ".cache", [s["id"] for s in listed])
    (out / "screens" / "screen-text.json").write_text(json.dumps(extracts, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(out / "screens" / ".cache", ignore_errors=True)

    from app.database import SessionLocal
    from app.models import MarketingFeature
    from app.services.marketing import feature_out

    facts, brief = [], {}
    if content.get("feature_id"):
        db = SessionLocal()
        try:
            row = db.get(MarketingFeature, int(content["feature_id"]))
            if row:
                brief = {"feature": fs.film_brief_payload(feature_out(row)), "pmm_decision": row.decision}
                facts = facts_from(brief["feature"], row.decision or {})
        finally:
            db.close()
    (out / "brief.json").write_text(json.dumps({**brief, "facts": facts}, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    parts = {"title": story.get("title", ""), "seconds": timing["seconds"], "width": 1920, "height": 1080, "brand": brand, "logos": logos,
             "music": music, "sounds": sounds, "broll": broll, "screens": listed, "facts": facts, "effects": assets["effects"], "look": look, "grammar": launch_grammar("launch")}
    (out / "README.md").write_text(readme(parts), encoding="utf-8")
    (out / "pack.json").write_text(json.dumps({"film": film, "market": market, "feature_id": content.get("feature_id"), "style": style, "motion": "launch"}, indent=1), encoding="utf-8")
    return out


def facts_from(brief: dict, decision: dict) -> list[dict]:
    """The brief's and the PMM decision's statements, one fact each (ids f1, f2, ...)."""
    def sentences(text) -> list[str]:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if len(s.strip()) > 3]

    items: list[str] = []
    for key in ("summary", "benefit", "description"):
        items += sentences(brief.get(key))
    for key in ("buyer_problem", "positioning", "description"):
        items += sentences((decision or {}).get(key))
    for key in ("sellability", "required_messages"):
        value = (decision or {}).get(key)
        for v in value if isinstance(value, list) else [value] if value else []:
            items += sentences(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    if (decision or {}).get("cta"):
        items.append(str(decision["cta"]))
    seen, out = set(), []
    for text in items:
        if text.lower() not in seen:
            seen.add(text.lower())
            out.append({"id": f"f{len(out) + 1}", "text": text[:400]})
    return out[:40]


def record_use(out: Path) -> dict:
    """The run's music and b-roll recorded in the workspace's used logs (its next films choose others)."""
    from app.services import broll_library, film_music

    used = json.loads((out / "assets-used.json").read_text(encoding="utf-8"))
    meta = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    clips = [str(c) for c in used.get("broll") or []]
    broll_library.record_use(meta["film"], clips)
    track = str(used.get("music") or "")
    if track:
        film_music.remember(track, meta["film"])
    return {"film": meta["film"], "music": track, "broll": clips}


def main() -> None:
    from app.logging_setup import configure_logging
    from app.database import SessionLocal
    from app.workspaces import in_workspace

    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    # Retired: the hybrid pipeline (`build`: the in-app story and voice, animated by Brag) and the director's-transcript
    # pack (`transcript`). Every film goes through the brief pipeline (`feature`, then `voice`).
    # b = sub.add_parser("build")
    # b.add_argument("--content", required=True)
    # b.add_argument("--voice", required=True)
    # b.add_argument("--out", required=True)
    # b.add_argument("--style", help="the film's look: a kit style id (e.g. dark-keynote); omit to let the run choose from the design system")
    # b.add_argument("--workspace", type=int, default=1)
    # t = sub.add_parser("transcript")
    # t.add_argument("--file", required=True, help="the director's transcript (Timestamp | Visual | Voiceover)")
    # t.add_argument("--voice", required=True, help="folder with narration.wav and words.json")
    # t.add_argument("--out", required=True)
    # t.add_argument("--title", required=True)
    # t.add_argument("--style", help="the film's look: a kit style id (e.g. dark-keynote); omit to let the run choose from the design system")
    # t.add_argument("--workspace", type=int, default=1)
    n = sub.add_parser("feature", help="a brief pack for one feature from its brief and PMM decision (what the app runs)")
    n.add_argument("--feature", type=int, required=True, help="the marketing feature id")
    n.add_argument("--out", required=True)
    n.add_argument("--format", choices=("youtube_landscape_video", "linkedin_portrait_video", "youtube_short"), default="youtube_landscape_video")
    n.add_argument("--style", help="the film's look: a kit style id (e.g. dark-keynote)")
    n.add_argument("--captions", action="store_true", help="burnt-in captions (only when the user asks for them)")
    n.add_argument("--workspace", type=int, default=1)
    f = sub.add_parser("refresh", help="bring an existing pack up to date with the current motion library and brief")
    f.add_argument("--out", required=True)
    f.add_argument("--style", help="the film's look: a kit style id (e.g. dark-keynote); omit to let the run choose from the design system")
    f.add_argument("--motion", choices=("launch", "full"), help="launch: the feature-launch subset and grammar (default); full: the whole library")
    f.add_argument("--captions", choices=("on", "off"), help="burnt-in captions: only when the user asks for them (default: keep the pack's choice, off)")
    f.add_argument("--workspace", type=int, default=1)
    w = sub.add_parser("brief", help="a brief pack from a built pack: no script or voice; the run writes the script from the feature brief")
    w.add_argument("--from-pack", required=True)
    w.add_argument("--out", required=True)
    w.add_argument("--style", help="the film's look: a kit style id (e.g. dark-keynote)")
    w.add_argument("--seconds", default="45-60", help="the film's length range, e.g. 45-60")
    w.add_argument("--motion", choices=("launch", "full"), default="launch")
    w.add_argument("--captions", action="store_true", help="burnt-in captions (only when the user asks for them)")
    w.add_argument("--workspace", type=int, default=1)
    v = sub.add_parser("voice", help="record the run's approved script.json into a brief pack with the workspace's narrator")
    v.add_argument("--out", required=True)
    v.add_argument("--script", required=True)
    v.add_argument("--workspace", type=int, default=1)
    r = sub.add_parser("record-use")
    r.add_argument("--out", required=True)
    r.add_argument("--workspace", type=int, default=1)
    args = parser.parse_args()
    db = SessionLocal()
    with in_workspace(db, args.workspace):
        # if args.cmd == "build":  # retired: the hybrid pipeline
        #     print(build_pack(Path(args.content), Path(args.voice), Path(args.out), style=args.style))
        if args.cmd == "feature":
            from app.models import MarketingFeature
            from app.services import brag_film
            from app.services.marketing import feature_out

            row = db.get(MarketingFeature, args.feature)
            if row is None:
                sys.exit(f"No marketing feature {args.feature}.")
            size, seconds = brag_film.frame(args.format)
            print(feature_pack(feature_out(row), row.decision or {}, Path(args.out), size=size, seconds=seconds, style=args.style,
                               captions=args.captions))
        elif args.cmd == "brief":
            lo, hi = (int(x) for x in args.seconds.split("-"))
            print(brief_pack(Path(args.from_pack), Path(args.out), style=args.style, seconds=(lo, hi), motion=args.motion, captions=args.captions))
        elif args.cmd == "voice":
            try:
                print(record_voice(Path(args.out), Path(args.script)))
            except ScriptProblem as exc:
                sys.exit(str(exc))
        elif args.cmd == "refresh":
            print(refresh(Path(args.out), args.style, args.motion, None if args.captions is None else args.captions == "on"))
        # elif args.cmd == "transcript":  # retired: the director's-transcript pack
        #     print(build_from_transcript(Path(args.file), Path(args.voice), Path(args.out), title=args.title, style=args.style))
        else:
            print(json.dumps(record_use(Path(args.out))))


if __name__ == "__main__":
    main()
