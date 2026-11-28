"""The launch film's script in three steps: story → voice → shots.

1. Story (`write_story`): one call with only the brief, the PMM decision, the product, the brand, the market and the
   voices. It writes the narration as lines per act (hook, stakes, promise, proof, payoff: five ordered arrays whose
   lengths are part of the schema), the reveal and the end card (required, always with the logo), who carries the film
   (footage, characters or none), the music and its two marks (the drop and the reveal hit). The model never sets
   timestamps. A separate script review (`review_story`, a short rubric) may send it back once with notes.
2. Voice: one take per act (consecutive narrator lines are spoken as one take), with word timings.
3. Shots (`write_shots`): a second call with the real word timings, the beat grid, the screenshots, the design system,
   the styles and footage availability. Each shot starts on a word; how many shots there are and how long each stays is
   the director's call. The builder (`build`) snaps every cut to the nearest beat and computes every frame. The film runs
   as long as its narration plus the thumbnail beat and the end card.

Every number lives in FILM_SPEC and is rendered into the prompts, so the prompts and the builder never disagree. None of
them sets pace (shot count, shot length, holds): that is the model's choice.
"""
from __future__ import annotations

import json
import logging
import math
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

log = logging.getLogger(__name__)

# One spec for length and structure: the prompts, the schema limits and the builder all read it (no pace numbers).
FILM_SPEC = {
    "seconds": (40, 60),               # target film length
    "words_per_second": 2.4,           # the narration rate the voices really speak at voice_speed 1.15 (v6 measured 2.33 at 1.1)
    "narration_words": (90, 125),      # total narration words: 37-52 s of speech, a 41-57 s film with the thumbnail, breaths and end card
    "acts": {"hook": (1, 2), "stakes": (2, 4), "promise": (1, 2), "proof": (3, 5), "payoff": (1, 2)},  # lines per act
    "line_words": (3, 16),
    "on_screen_words": 4,              # on-screen text besides the caption: keywords only
    "thumbnail_seconds": 0.6,          # the hook's first picture before the first word
    "act_gap_seconds": 0.25,           # breath between acts
    "end_card_seconds": 2.5,
    "voice_speed": (1.05, 1.2),
}
ACTS = ("hook", "stakes", "promise", "proof", "payoff")
ACT_NUMBER = {name: i + 1 for i, name in enumerate(ACTS)}


def _spec_text() -> str:
    s = FILM_SPEC
    lines = ", ".join(f"{a} {lo}-{hi}" for a, (lo, hi) in s["acts"].items())
    return (f"{s['seconds'][0]}-{s['seconds'][1]} s; narration {s['narration_words'][0]}-{s['narration_words'][1]} words in total (about "
            f"{s['words_per_second']} words a second); lines per act: {lines}; each line {s['line_words'][0]}-{s['line_words'][1]} words; "
            f"voice_speed {s['voice_speed'][0]}-{s['voice_speed'][1]}")


# --- step 1: the story -----------------------------------------------------------------------------------------

class StoryLine(BaseModel):
    speaker: str = Field(default="narrator", description="a role from voices")
    character: str = Field(default="", max_length=40, description="the character's name when a character speaks; empty for the narrator")
    text: str = Field(min_length=1, max_length=200, description="exactly what is said")
    highlight: int = Field(default=-1, ge=-1, le=40, description="position (0-based) of the one word the caption colours; -1 for none")
    language: str = Field(default="en", pattern=r"^[a-z]{2}$")
    subtitle: str = Field(default="", max_length=200, description="English subtitle when the line is not in English")
    drop: bool = Field(default=False, description="the music drops out just before this line (the consequence); one line in the film")


class StoryCharacter(BaseModel):
    """A drawn person. Portraits only change the expression: one setting and one outfit for the whole film."""
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    name: str = Field(max_length=40)
    role: str = Field(max_length=80, description="what they do, in the buyer's world")
    look: str = Field(max_length=200, description="age, skin tone, hair, build")
    outfit: str = Field(max_length=120, description="ONE outfit for the whole film")
    setting: str = Field(max_length=160, description="ONE place for the whole film (the background of every portrait)")
    expressions: list[str] = Field(min_length=1, max_length=3, description="the expressions the story needs (only the face changes)")


class PersonBrief(BaseModel):
    """Who the viewer sees at one beat (the shot step turns it into footage asks or drawn shots)."""
    who: str = Field(min_length=6, max_length=160, description="one line: who, where, doing what, in the buyer's world")
    search: list[str] = Field(default_factory=list, max_length=3, description="2-3 short stock-library tags (a subject, an action, a place; 1-3 words each), when people is footage")


class Reveal(BaseModel):
    logo: Literal[True] = True
    on_screen: str = Field(max_length=40, description="1-4 keywords shown with the logo at the reveal")


class EndCard(BaseModel):
    logo: Literal[True] = True
    line: str = Field(max_length=80, description="the closing line on the end card, echoing the hook")
    cta: str = Field(max_length=80, description="the call to action (manager.cta), short")


class StoryMusic(BaseModel):
    track: str = Field(max_length=80, description="an id from music_library")
    volume: float = Field(default=0.5, ge=0.05, le=0.9)


def _lines(act: str):
    lo, hi = FILM_SPEC["acts"][act]
    return Field(min_length=lo, max_length=hi, description=f"the {act} lines, in order ({lo}-{hi})")


class FilmStory(BaseModel):
    title: str = Field(min_length=3, max_length=90)
    body: str = Field(default="", max_length=900, description="the post text published with the film")
    decisions: str = Field(max_length=4000, description="why this story, angle, people and music, and what you left out; a few short lines")
    people: Literal["footage", "characters", "none"] = Field(description="who carries the buyer's world: stock footage of real people, drawn characters, or nobody")
    people_reason: str = Field(default="", max_length=300, description="why this choice of people, in one line")
    characters: list[StoryCharacter] = Field(default_factory=list, max_length=2, description="only when people is characters")
    stakes_person: PersonBrief | None = Field(default=None, description="who the stakes show: the person the problem lands on (unless people is none)")
    payoff_person: PersonBrief | None = Field(default=None, description="what the payoff shows: the same event going well, the team or the outcome (unless people is none)")
    payoff_return: str = Field(default="", max_length=200, description="what comes back changed in the payoff (the event going well, the person at ease); required unless people is none")
    hook: list[StoryLine] = _lines("hook")
    stakes: list[StoryLine] = _lines("stakes")
    promise: list[StoryLine] = _lines("promise")
    proof: list[StoryLine] = _lines("proof")
    payoff: list[StoryLine] = _lines("payoff")
    reveal: Reveal
    end_card: EndCard
    music: StoryMusic
    voice_speed: float = Field(default=1.15, ge=FILM_SPEC["voice_speed"][0], le=FILM_SPEC["voice_speed"][1])
    missing_info: list[str] = Field(default_factory=list, max_length=8, description="what the brief does not cover that the film would need, one short line each")

    @field_validator("hook", "stakes", "promise", "proof", "payoff")
    @classmethod
    def highlight_in_line(cls, lines: list[StoryLine]) -> list[StoryLine]:
        for line in lines:
            if line.highlight >= len(line.text.split()):
                raise ValueError(f"highlight {line.highlight} is past the end of {line.text!r}")
        return lines


def people_choices(footage: bool) -> list[str]:
    """Who may carry the film, from what this workspace has: stock footage only when a stock library is connected (and
    then first, the default)."""
    return (["footage"] if footage else []) + ["characters", "none"]


def story_schema(roles: list[str], *, footage: bool = False) -> dict:
    """The answer's JSON schema with the speaker limited to the workspace's own voice roles and `people` to what is
    available (footage first and the default when connected); the people fields are asked for in every answer."""
    schema = FilmStory.model_json_schema()
    line = (schema.get("$defs") or {}).get("StoryLine")
    if line:
        line["properties"]["speaker"]["enum"] = roles or ["narrator"]
    people = schema["properties"]["people"]
    people["enum"] = people_choices(footage)
    people.pop("const", None)
    if footage:
        people["default"] = "footage"
    schema["required"] = list(dict.fromkeys([*schema.get("required", []), "people_reason", "stakes_person", "payoff_person"]))
    return schema


PRECEDENCE = """Order of precedence, highest first: 1. the content rules above (grounding and brand); 2. the workspace's
film rules; 3. the design system and brand book; 4. the brief and the PMM decision; 5. the craft guidance below."""

LAUNCH_RULE = """This is launch marketing, never a product tour: the proof shows the outcome the buyer gets (the answer
arriving, the result), never the product's settings, access, permissions, admin or setup screens. Safety and controls
may be said briefly over outcome pictures; they are not proof and never take most of it."""

STORY_PROMPT = PRECEDENCE + """

You write the story of a launch film for {product}: marketing, problem first, selling the outcome to the buyer
(manager.buyer_problem, manager.sellability); never a feature walkthrough or a tutorial. You write only what is said
and who carries it; the shots are planned later on the real voice timings, so never write timestamps or shots.

You get: brief and manager (the PMM's work: every claim comes from them), product (what it is and who buys it), brand,
design_system (the brand's colours, voice and brand book, including its imagery rules for people), stock_footage
(whether a stock library of real footage is connected), market (names, languages, money and formats fit it), voices (each role's voice: gender, age, accent, language), screens
(the feature's screens and what they show; `outcome` marks the ones that show the result, `illustrative` the ones with
example data) and suggested_questions (the product's own example questions or prompts: prefer them as the proof's
example over listing capabilities).

{launch}

Write the narration as lines per act, in five ordered arrays:
- hook: the buyer's pain in their own words; the first picture is the thumbnail.
- stakes: what it costs them, only from the brief's facts; one concrete moment and one consequence.
- promise: the turn: the product and the outcome the buyer gets (the reveal carries the logo).
- proof: the selling points, each proven by its outcome for the buyer, each tied to the pain. Most proof lines show the
  outcome arriving; safety, access and controls take at most a third of the proof, said in one line where you can.
- payoff: the pain gone; then the end card (a closing line that echoes the hook, and the call to action).
Length and pace: {spec}. Short spoken sentences, no filler, no pauses written in.
A line spoken by a character uses that character's voice role; the character fits the voice (gender, age, accent).
A character's line is a short human line in their own words: never product copy, never the product's name, never a
testimonial; the narrator names the product. A drawn character has ONE setting and ONE outfit for the whole film (the
portraits change only the expression), so their stakes and payoff moments happen in the same place.
People (`people`, one of the schema's choices): footage (real people at work from the workspace's stock library;
they never speak, so every line is the narrator's) is the default whenever stock_footage is connected; characters (drawn;
they may speak one short line in the stakes and one in the payoff) when footage is not offered or the story needs a
person to speak; none only when the buyer's world is better shown without people. Say why in `people_reason`. Unless
none, write one line each for who we see: `stakes_person` (the person the problem lands on: who, where, doing what) and
`payoff_person` (the payoff shown through the event: the same moment going well, the team, the outcome arriving; never a
person smiling at nothing), each with 2-3 short stock-library tags when people is footage (a subject, an action, a
place). People, places and devices fit the market and the brand book's imagery rules (design_system.brand_book).
`payoff_return` says what comes back changed. Mark one word per line to colour in the caption (`highlight`, its position in the line), and the one line the
music drops out before (`drop`). Pick one music track whose energy fits (music_library).
Never narrate setup or usage steps (open, click, copy, paste, sign in, select, go to): the film shows the outcome.
No invented numbers, customers, quotes or guarantees: anything the brief does not support is left out, or said as an
example. What the film would need but the brief lacks goes in `missing_info`.
Explain your choices in `decisions`. Return JSON matching `schema`."""

REVIEW_PROMPT = """You review the story of a product launch film before any voice or picture is made. You get the story,
the brief and PMM decision it must be grounded in, and the brand terms. Check only these, strictly:
1. Grounding: every number, claim, name, time and quantity comes from the brief or the PMM decision, or is clearly an
   example. Invented specifics fail (a count, a percentage, a clock time, a queue length that the brief does not state).
2. Brand: product names and terms follow the brand lines; no banned words.
3. Not a tutorial: no setup or usage steps (open, click, copy, paste, sign in, select, go to settings).
4. Selling points: the PMM's required messages and selling points land, each proven by an outcome for the buyer;
   the proof is mostly the outcome arriving, safety and controls at most a third, settings and admin never the proof.
5. Story: problem first; the payoff answers the hook; the end card has the call to action.
6. Characters: a character's lines are short and human, never product copy or the product's name (no testimonial);
   one setting and one outfit for the whole film.
7. Wording: every line makes literal sense (questions are answered, not data) and fits the moment it is spoken in.
Return JSON {"pass": true|false, "notes": ["<line>: what is wrong and how to fix it", ...]} (notes empty when it passes)."""


def check_story(story: FilmStory, cast: dict, languages: list[str], *, footage: bool = True) -> list[str]:
    """Structural rules the schema cannot hold: voices and languages that exist, footage only when connected, footage
    people never speak, the length window, filler and tutorial words."""
    from app.services.film_studio import SLOP, TUTORIAL

    problems = []
    if story.people not in people_choices(footage):
        problems.append(f"people {story.people!r} is not available here; choose one of {people_choices(footage)}.")
    lines = [(act, i, line) for act in ACTS for i, line in enumerate(getattr(story, act))]
    for act, i, line in lines:
        if line.speaker not in cast:
            problems.append(f"{act}[{i}]: there is no {line.speaker!r} voice; use one of {sorted(cast) or ['narrator']}.")
        if line.speaker != "narrator" and story.people != "characters":
            problems.append(f"{act}[{i}]: only drawn characters speak; footage people never do (make it a narrator line).")
        if line.language not in languages:
            problems.append(f"{act}[{i}]: {line.language!r} is not a language of this market; use one of {languages}.")
        if line.language != "en" and not line.subtitle.strip():
            problems.append(f"{act}[{i}]: the {line.language} line needs an English subtitle.")
        lo, hi = FILM_SPEC["line_words"]
        n = len(line.text.split())
        if not lo <= n <= hi:
            problems.append(f"{act}[{i}]: {n} words; a line has {lo}-{hi}.")
        low = line.text.lower()
        problems += [f"{act}[{i}]: cut the filler word {w!r}." for w in SLOP if w in low]
        problems += [f"{act}[{i}]: no usage steps in a launch film ({w.strip()!r})." for w in TUTORIAL if w in low]
    words = sum(len(line.text.split()) for _, _, line in lines)
    lo, hi = FILM_SPEC["narration_words"]
    if not lo <= words <= hi:
        problems.append(f"The narration has {words} words; write {lo}-{hi} (about {FILM_SPEC['words_per_second']} words a second).")
    if story.people != "none" and not story.payoff_return.strip():
        problems.append("Say in payoff_return what comes back changed in the payoff.")
    if story.people == "characters" and not story.characters:
        problems.append("people is characters: describe them in characters.")
    if sum(1 for _, _, line in lines if line.drop) > 1:
        problems.append("Mark the music drop on one line only.")
    on = story.reveal.on_screen.split()
    if len(on) > FILM_SPEC["on_screen_words"]:
        problems.append(f"reveal.on_screen: {len(on)} words; keep it to {FILM_SPEC['on_screen_words']}.")
    return problems


# --- step 2: voice rows (one take per act) ---------------------------------------------------------------------

def voice_rows(story: dict) -> list[dict]:
    """One row per act for the narration step: consecutive narrator lines become one line (one take), character lines
    stay their own. Each row keeps which story line every word came from (for the caption highlight)."""
    rows = []
    for act in ACTS:
        audio, sources = [], []
        for i, line in enumerate(story.get(act) or []):
            speaker = line.get("speaker") or "narrator"
            if audio and speaker == "narrator" and audio[-1]["speaker"] == "narrator" and (line.get("language") or "en") == audio[-1]["language"]:
                audio[-1]["text"] += " " + line["text"].strip()
                sources[-1].append(i)
                continue
            audio.append({"speaker": speaker, "character": line.get("character") or "", "text": line["text"].strip(),
                          "language": line.get("language") or "en", "subtitle": line.get("subtitle") or ""})
            sources.append([i])
        rows.append({"id": act, "act": ACT_NUMBER[act], "audio": audio, "sources": sources})
    return rows


def highlights(story: dict) -> dict[str, list[str]]:
    """The caption words to colour, per act (from each line's highlight position)."""
    out: dict[str, list[str]] = {}
    for act in ACTS:
        for line in story.get(act) or []:
            words = line["text"].split()
            k = int(line.get("highlight", -1))
            if 0 <= k < len(words):
                out.setdefault(act, []).append(re.sub(r"[^\w'-]", "", words[k]))
    return out


def act_timeline(narrated: list[dict], bpm: int) -> dict:
    """Absolute times for every act, line and word (seconds), the beat grid and the film's length: the thumbnail beat,
    the acts back to back with a breath between, then the end card."""
    s = FILM_SPEC
    t = s["thumbnail_seconds"]
    acts, words = [], []
    for row in narrated:
        start = t
        for w in row.get("words") or []:
            words.append({"text": w["word"], "start": start + w["start"], "end": start + w["end"], "act": row["id"], "line": w.get("line", 0),
                          "speaker": (row["lines"][w.get("line", 0)] if row.get("lines") else {}).get("speaker", "narrator")})
        lines = [{**ln, "start": start + ln["start"], "end": start + ln["end"]} for ln in row.get("lines") or []]
        end = start + float(row.get("spoken") or 0)
        acts.append({"id": row["id"], "act": row["act"], "start": start, "end": end, "lines": lines})
        t = end + s["act_gap_seconds"]
    speech_end = acts[-1]["end"] if acts else t
    seconds = speech_end + 0.3 + s["end_card_seconds"]
    beat = 60.0 / max(60, min(180, bpm))
    beats = [round(i * beat, 3) for i in range(int(seconds / beat) + 2)]
    for i, w in enumerate(words):
        w["index"] = i
    return {"acts": acts, "words": words, "beats": beats, "beat": beat, "bpm": bpm, "speech_end": speech_end, "seconds": seconds}


# --- step 3: the shots -----------------------------------------------------------------------------------------

SHOTS_PROMPT = PRECEDENCE + "\n\n" + LAUNCH_RULE + """

You plan the shots of a launch film whose story and voice already exist. You get the narration with its real timing
(`timing.words`: every word with its index and the second it is spoken; `timing.acts`), the music's beat grid, the
reveal and end card, who carries the film (`people`, `payoff_return`, characters), the screenshots of the feature
(attached as images; `outcome` marks the ones that show the result for the buyer), the design system with its brand
book, the kit's styles and motion personalities, the sound library, whether stock footage is connected, and the frame
(`format`: a portrait film shows one subject at a time, stacked vertically, with the top fifth for the caption and the
bottom fifth clear for the platform's own buttons).

Each shot starts on a word (`start_word`, its index) and lasts until the next shot starts; the end card is the last
shot (`start_word` -1). Cuts land on the beat (the builder snaps each start to the nearest beat). How many shots and
how long each stays is your call: cut when the idea changes; one screen continues as one shot (the camera moves across
its parts) rather than coming back with a new entrance; a shot holds as long as its moment needs. The first shot starts at word 0 and is the thumbnail: `thumbnail` is its headline (the
hook's question or promise, 2-6 words), fully on screen in the very first frame; every act starts a new shot on
its first word; the first shot of the promise is the reveal (logo true) and the end card has the logo.
Per shot: `visual` (what we see and what happens on its beats), `camera` (one move at most: a punch-in on a beat, a
close-up on the part of a screen that matters, or "hold" while a table or chat is read; never a slow drift, never a
move on every beat), `into` (how it hands over: a cut on the beat, a push, a whip, a mask or morph from the element it ends on, a
zoom-through; never a fade),
`on_screen` (1-{onwords} keywords besides the caption, or nothing; whole words stay in frame in a close-up: zoom on a
region whose text fits, never crop a word at the frame edge), `screens` (screenshot ids), `capture` (a product
screen to capture when no screenshot shows it), `broll` (stock footage asks when connected: what must be seen, 2-3
short search terms you choose, and the moment), `cast` (drawn characters), `sfx` (sounds tied to a word), `logo`.
Proof shots show the outcome on the screens marked outcome; screens are rebuilt exactly, never invented. A screenshot
marked illustrative holds example data: keep an "Example" label in frame whenever its numbers are visible (also in a
close-up). Never show settings, access, permissions, admin or setup screens: the narration may mention controls over
outcome pictures. The film shell draws every shot's ground from the palette (the brand's dark ground in the problem acts,
the canvas in the product acts, dark throughout in a dark style): never ask for a full-frame grade, dim, glow or
lighting overlay. When people is footage, turn the story's person briefs into footage asks (`broll`), one id per beat:
the hook's place, the stakes person (`story.stakes_person`), the payoff's team or outcome (`story.payoff_person`); each
ask has 2-3 short tags of your own (start from the brief's), and an id comes back only to bring the same person back.
Footage is never the product: product moments stay on the screens. Characters only when people is characters. Choose the film's `style` from the schema's list: "custom" (the design
system's own look, described in `look`) by default; a preset such as dark keynote only when it fits the feature and
audience. Choose `motion` from the kit; the design system always decides colours, type and effects.
Return JSON matching `schema`."""


class ShotCue(BaseModel):
    word: int = Field(default=-1, ge=-1, description="the word index the sound lands on; -1 = the shot's start")
    sound: str = Field(max_length=40, description="an id from sound_library")
    volume: float = Field(default=0.5, ge=0.05, le=1.0)
    note: str = Field(default="", max_length=80)


class ShotFootage(BaseModel):
    """A stock-footage ask: real people at work, found and chosen before animation."""
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$", description="one id per beat; the same id again only brings the same person back")
    look_for: str = Field(min_length=6, max_length=200, description="what must be seen, in plain words: who, doing what, where")
    moment: str = Field(default="", max_length=160, description="which part of the action this shot plays")
    search: list[str] = Field(min_length=2, max_length=3, description="2-3 short stock-library tags, 1-3 words each (a subject, an action, a place)")


class Shot(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    start_word: int = Field(ge=-1, description="the word index this shot starts on; -1 for the end card")
    visual: str = Field(min_length=10, max_length=900)
    camera: str = Field(default="", max_length=160)
    into: str = Field(default="", max_length=160)
    on_screen: str = Field(default="", max_length=40)
    screens: list[str] = Field(default_factory=list, max_length=3)
    capture: list[str] = Field(default_factory=list, max_length=2)
    broll: list[ShotFootage] = Field(default_factory=list, max_length=2, description="stock footage this shot plays (only when stock_footage.connected)")
    cast: list[dict] = Field(default_factory=list, max_length=2, description="{id, expression}")
    sfx: list[ShotCue] = Field(default_factory=list, max_length=4)
    logo: bool = False


class ShotList(BaseModel):
    style: str = Field(default="custom", max_length=40, pattern=r"^[a-z0-9-]+$", description="custom (the design system's own look) by default, or a preset the design system allows")
    look: str = Field(min_length=20, max_length=1000)
    motion: str = Field(default="", max_length=120)
    thumbnail: str = Field(default="", max_length=48, description="the headline fully on screen in the film's first frame: the hook's question or promise, 2-6 words")
    shots: list[Shot] = Field(min_length=2)  # a shot and the end card; how many more is the director's call


def style_choices(kit: dict, effects: dict | None) -> list[str]:
    """The styles a film may take, as the shot schema's enum: "custom" (the design system's own look) first and the
    default, then the kit's presets the design system allows (a style built on soft light pools needs gradients).
    Whatever the style, the film shell draws the ground from the palette."""
    flat = (effects or {}).get("gradients") is False
    ids = [st["id"] for st in kit.get("styles") or [] if st.get("id") and st["id"] != "custom" and not (flat and st["id"] in {"cgi-motion"})]
    return ["custom"] + ids


def shots_schema(styles: list[str]) -> dict:
    schema = ShotList.model_json_schema()
    schema["properties"]["style"]["enum"] = styles
    schema["properties"]["thumbnail"]["minLength"] = 3
    schema["required"] = list(dict.fromkeys([*schema.get("required", []), "thumbnail"]))
    return schema


def check_shots(shots: ShotList, timing: dict, story: dict, *, screens: set[str], sounds: set[str], footage: bool) -> list[str]:
    """What the builder cannot place: unknown screens or sounds, shots out of order, acts that do not start a shot,
    a missing reveal or end card, footage without a connection, too many on-screen words."""
    problems = []
    words = timing["words"]
    starts = [s.start_word for s in shots.shots if s.start_word >= 0]
    if starts != sorted(starts) or len(set(starts)) != len(starts):
        problems.append("Shots must start on increasing, different word indexes.")
    if not starts or starts[0] != 0:
        problems.append("The first shot starts on word 0 (the thumbnail).")
    if shots.shots[-1].start_word != -1:
        problems.append("The last shot is the end card (start_word -1).")
    if not shots.shots[-1].logo:
        problems.append("The end card shows the logo (logo true).")
    first = {}
    for w in words:
        first.setdefault(w["act"], w["index"])
    for act, idx in first.items():
        if idx not in starts:
            problems.append(f"The {act} starts on word {idx}: start a shot there.")
    promise = first.get("promise")
    reveal = next((s for s in shots.shots if s.start_word == promise), None)
    if promise is not None and (reveal is None or not reveal.logo):
        problems.append(f"The first promise shot (word {promise}) is the reveal: logo true.")
    for s in shots.shots:
        if s.start_word >= len(words):
            problems.append(f"{s.id}: word {s.start_word} does not exist ({len(words)} words).")
        problems += [f"{s.id}: screenshot {x!r} is not in screenshots." for x in s.screens if x not in screens]
        problems += [f"{s.id}: sound {c.sound!r} is not in sound_library." for c in s.sfx if c.sound not in sounds]
        if s.broll and not footage:
            problems.append(f"{s.id}: stock footage is not connected; show the buyer's world another way.")
        if len(s.on_screen.split()) > FILM_SPEC["on_screen_words"]:
            problems.append(f"{s.id}: on_screen has {len(s.on_screen.split())} words; keep {FILM_SPEC['on_screen_words']} or fewer.")
        if s.cast and story.get("people") != "characters":
            problems.append(f"{s.id}: drawn characters only when people is characters.")
    proof = [s for s in shots.shots if s.start_word >= 0 and words[min(s.start_word, len(words) - 1)]["act"] == "proof"] if words else []
    if proof and not any(s.screens or s.capture for s in proof):
        problems.append("Proof shots show the outcome on the real screens (screens or capture).")
    return problems


def build(timing: dict, shots: list[dict], story: dict, aspect: str, fps: int, canvas: tuple[int, int], *, thumbnail: str = "") -> tuple[list[dict], dict]:
    """Shots → the film's rows (for the scene writers, sounds and the transcript) and props (frames for everything).
    Cuts snap to the nearest beat; words and lines are split across shots by time, so captions stay with the voice. No
    camera move is added: a shot moves as its own plan says."""
    from app.services.film_studio import handover

    fr = lambda seconds: int(round(seconds * fps))  # noqa: E731
    words, beats = timing["words"], timing["beats"]
    total = fr(timing["seconds"])
    beat_frames = [fr(b) for b in beats]

    def snap(seconds: float) -> int:
        target = fr(seconds)
        return min(beat_frames, key=lambda b: abs(b - target)) if beat_frames else target

    marks = []
    for s in shots:
        if s["start_word"] == -1:
            start = snap(timing["speech_end"] + 0.2)
        elif s["start_word"] == 0:
            start = 0
        else:
            start = snap(words[s["start_word"]]["start"] - 0.05)
        marks.append(start)
    for i in range(1, len(marks)):  # strictly increasing, at least half a second apart
        marks[i] = max(marks[i], marks[i - 1] + fr(0.5))
    total = max(total, marks[-1] + fr(FILM_SPEC["end_card_seconds"]))
    hot = highlights(story)
    drop_line = next(((act, i) for act in ACTS for i, ln in enumerate(story.get(act) or []) if ln.get("drop")), None)
    rows, placed = [], []
    for i, s in enumerate(shots):
        start, end = marks[i], (marks[i + 1] if i + 1 < len(marks) else total)
        mine = [w for w in words if start <= fr(w["start"]) < end]
        act = mine[0]["act"] if mine else (words[s["start_word"]]["act"] if 0 <= s["start_word"] < len(words) else "payoff")
        # lines: the parts of each spoken line inside this shot, with their own words (captions read them)
        line_keys, lines, local = [], [], []
        for w in mine:
            key = (w["act"], w["line"])
            if key not in line_keys:
                line_keys.append(key)
                src = next(a for a in timing["acts"] if a["id"] == w["act"])["lines"][w["line"]]
                lines.append({"speaker": src.get("speaker") or "narrator", "character": src.get("character") or "", "language": src.get("language") or "en",
                              "subtitle": src.get("subtitle") or "", "words": []})
            lines[line_keys.index(key)]["words"].append(w)
        props_lines = [{"speaker": ln["speaker"], "character": ln["character"], "text": " ".join(x["text"] for x in ln["words"]),
                        "language": ln["language"], "subtitle": ln["subtitle"], "from": fr(ln["words"][0]["start"]) - start,
                        "to": max(fr(ln["words"][-1]["end"]) - start, fr(ln["words"][0]["start"]) - start + 1)} for ln in lines]
        local = [{"text": w["text"], "from": fr(w["start"]) - start, "to": max(fr(w["end"]) - start, fr(w["start"]) - start + 1),
                  "line": line_keys.index((w["act"], w["line"]))} for w in mine]
        frames = end - start
        shot_beats = [b - start for b in beat_frames if start <= b < end]
        sfx_rows, sfx_props = [], []
        for c in s.get("sfx") or []:
            word = c.get("word", -1)
            at = (fr(words[word]["start"]) - start) if 0 <= word < len(words) and start <= fr(words[word]["start"]) < end else 0
            sfx_rows.append({"sound": c["sound"], "volume": c.get("volume", 0.5), "note": c.get("note") or c["sound"], "at": at / fps, "word": ""})
            sfx_props.append({"at": at, "note": c.get("note") or c["sound"], "cue": len(sfx_rows) - 1})
        caption_hot = [h for h in hot.get(act, []) if any(re.sub(r"[^\w'-]", "", w["text"]).lower() == h.lower() for w in mine)]
        row = {"id": s["id"], "act": ACT_NUMBER.get(act, 5), "start": start / fps, "end": end / fps, "visual": s["visual"], "camera": s.get("camera") or "",
               "into": s.get("into") or "", "on_screen": s.get("on_screen") or "", "screens": s.get("screens") or [], "capture": s.get("capture") or [],
               "broll": s.get("broll") or [], "cast": s.get("cast") or [], "logo": bool(s.get("logo")), "sfx": sfx_rows,
               "audio": [{"speaker": ln["speaker"], "character": ln["character"], "text": ln["text"], "language": ln["language"], "subtitle": ln["subtitle"]} for ln in props_lines],
               "caption_highlight": caption_hot[0] if caption_hot else ""}
        if i == 0 and thumbnail.strip():  # the film's first frame is its thumbnail: the headline is on screen at frame 0
            row["thumbnail"] = thumbnail.strip()
            row["on_screen"] = row["on_screen"] or row["thumbnail"]
        rows.append(row)
        placed.append({"id": s["id"], "from": start, "frames": frames, "visual": s["visual"], "onScreen": row["on_screen"], "lines": props_lines,
                       "words": local, "sfx": sfx_props, "screens": row["screens"], "narration": " ".join(w["text"] for w in mine if w["speaker"] == "narrator"),
                       "act": row["act"], "into": handover(row["into"]) if i + 1 < len(shots) else handover(""), "beats": shot_beats,
                       **({"thumbnail": row["thumbnail"]} if row.get("thumbnail") else {})})
    width, height = canvas
    cues = []
    promise_word = next((w for w in words if w["act"] == "promise"), None)
    if promise_word:
        cues.append({"type": "hit", "seconds": promise_word["start"]})
    if drop_line:
        w = next((w for w in words if w["act"] == drop_line[0]), None)
        if w:
            cues.append({"type": "drop", "seconds": max(0.0, w["start"] - 0.3)})
    props = {"fps": fps, "width": width, "height": height, "durationInFrames": total, "scenes": placed, "bpm": timing["bpm"],
             "captions": caption_lines(timing, story, fps, aspect)}
    return rows, {"props": props, "cues": cues}


CAPTION_WORDS = 8  # a caption shows one phrase at a time, line by line, at most this many words
PORTRAIT_CAPTION_WORDS = 5  # a portrait frame is 1080 px wide: shorter phrases keep the caption on one line
CAPTION_MIN_WORDS = 3  # never a phrase shorter than this when a sentence is split (no lone word on screen)
BREAK_BEFORE = {"and", "or", "but", "so", "to", "from", "with", "without", "about", "in", "on", "for", "that", "which", "where", "when",
                "while", "into", "than", "because", "by", "at", "of", "across", "through", "before", "after"}


def caption_phrases(words: list[dict], limit: int = CAPTION_WORDS) -> list[list[dict]]:
    """Split spoken words into caption phrases: every sentence on its own, and a sentence longer than CAPTION_WORDS into
    balanced phrases (never under CAPTION_MIN_WORDS words), broken after a comma or before a joining word where one is
    close to the even split. `limit`: the most words a phrase may have."""
    sentences, cur = [], []
    for w in words:
        cur.append(w)
        if w["text"].rstrip().endswith((".", "?", "!")):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)

    def split(sent: list[dict]) -> list[list[dict]]:
        n = len(sent)
        if n <= limit or n < 2 * CAPTION_MIN_WORDS:
            return [sent]
        target = n / math.ceil(n / limit)
        best, best_score = None, 0.0
        for i in range(CAPTION_MIN_WORDS, n - CAPTION_MIN_WORDS + 1):  # break before word i
            score = abs(i - target)
            if sent[i - 1]["text"].rstrip().endswith((",", ";", ":", "—", "–")):
                score -= 2.5
            elif re.sub(r"[^\w]", "", sent[i]["text"].lower()) in BREAK_BEFORE:
                score -= 1.5
            if best is None or score < best_score:
                best, best_score = i, score
        return split(sent[:best]) + split(sent[best:])

    return [phrase for sent in sentences for phrase in split(sent)]


def caption_lines(timing: dict, story: dict, fps: int, aspect: str = "landscape") -> list[dict]:
    """The film's captions, line by line: each spoken line split into phrases (`caption_phrases`: sentences, long ones
    into balanced phrases), each shown whole from its first word to its last. The film shell draws them in one layer
    above every scene, so the caption never blinks at a cut or mid-sentence."""
    fr = lambda seconds: int(round(seconds * fps))  # noqa: E731
    hot = {act: {h.lower() for h in words} for act, words in highlights(story).items()}
    lines: dict[tuple, list[dict]] = {}
    for w in timing["words"]:
        lines.setdefault((w["act"], w["line"]), []).append(w)
    out = []
    for (act, line), words in lines.items():
        src = next(a for a in timing["acts"] if a["id"] == act)["lines"][line]
        label = (src.get("character") or src.get("speaker") or "").strip() if (src.get("speaker") or "narrator") != "narrator" else ""
        for chunk in caption_phrases(words, PORTRAIT_CAPTION_WORDS if aspect == "portrait" else CAPTION_WORDS):
            text = " ".join(x["text"] for x in chunk)
            marked = [re.sub(r"[^\w'-]", "", x["text"]) for x in chunk if re.sub(r"[^\w'-]", "", x["text"]).lower() in hot.get(act, set())]
            out.append({"from": fr(chunk[0]["start"]), "to": fr(chunk[-1]["end"]), "text": text, "label": label,
                        "tone": "problem" if act in ("hook", "stakes") else "product", "highlight": marked[:1]})
    return sorted(out, key=lambda c: c["from"])


def payload_size(payload: dict) -> int:
    return len(json.dumps(payload, default=str))
