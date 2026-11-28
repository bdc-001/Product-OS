"""Launch films in four stages, written and directed by Claude Opus 5.5 (high effort).

1. PMM (services/marketing_manager.py, before this module): the feature's description, the problem it solves, its
   selling points and the claims that may be marketed.
2. Transcript (`write_transcript`, one call): everything goes to one writer: the PMM's output, the design system, the
   voices (roles and languages), the sound library, the animation kit, the music library and the screenshots. It
   writes the film as a timestamped two-column transcript: Visual | Voiceover / Audio (narration, characters'
   lines in any language with an English subtitle, and the sounds on each moment), plus the look and the track.
   There is no human script review: the transcript goes straight into production.
3. Animation (`_animate`): the film is code split into one file per scene plus `shared.tsx` (the film's visual
   system, written first). Each scene is written by its own call (in parallel) from its transcript row, the voice's
   word timings and the shared file. Code is checked (`check_code`: allowed imports only, no network, no dynamic
   code) and the render page blocks every outside request (render/remotion/scripts/render-film.mjs).
4. Checks (`_auto_checks`): code checks on a check render (text placement and size, covered text, blank frames,
   bare-frame hand-overs, text too brief to read, the thumbnail, caption sync). Only the scenes that fail go back to
   stage 3, each with its own mistake points; the transcript and the scenes that passed are never redone. Up to
   AUDIT_ROUNDS rounds. A model audit of each scene's frames is an optional extra step (FILM_MODEL_AUDIT, off).
The look is the film's own choice: a preset from the kit's styles, pieces from several, or a custom look (`style`).
Then the picture is rendered, and sound is placed and mastered (services/film_sound.py, film_music.py).

Inputs to the model are the PMM's output and the workspace's design system (its only visual input: `design_brief`
says how much it defines; no reference designs). Base skills, the same for every workspace: the motion kit
(`@studio/kit`, no house style), the CC0 sound library (or ElevenLabs sounds when connected) and the platform's music
library (tracks a workspace used recently are not offered).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.config import ROOT, settings
from app.services.workspace import PINNED_MODELS

log = logging.getLogger(__name__)

SURFACE = "marketing_film"
FILM_MODEL = PINNED_MODELS[SURFACE]  # the one model a film is written with (workspace.PINNED_MODELS)
EFFORT = "high"
FPS = 30
CANVAS = {"landscape": (1920, 1080), "portrait": (1080, 1920)}
FORMAT_ASPECT = {"youtube_landscape_video": "landscape", "linkedin_portrait_video": "portrait", "youtube_short": "portrait"}
FORMAT_SECONDS = {"youtube_short": 58, "linkedin_portrait_video": 75, "youtube_landscape_video": 90}
AUDIT_ROUNDS = 3        # audit → fix only the failing scenes → audit those again
BUILD_REPAIRS = 3       # build or runtime errors sent back to the file that caused them
CODE_REPAIRS = 2        # refused code (imports, network) sent back to its writer
SCENE_WRITERS = 4       # scenes written in parallel
MAX_CODE_CHARS = 60_000  # per file
SCENE_PAD = 0.45        # seconds of air after a scene's last word
LINE_GAP = 0.3          # seconds between two spoken lines in one scene
IMPORTS = {"react", "remotion", "@remotion/lottie", "@remotion/paths", "@remotion/shapes", "@remotion/motion-blur", "@studio/runtime", "@studio/kit"}
KIT_CATALOG = ROOT / "render" / "remotion" / "src" / "studio" / "kit" / "catalog.json"


# --- stage 2: the transcript ----------------------------------------------------------------------------

class Music(BaseModel):
    """One track from the platform's music library (music_library), cut to the film by the pipeline."""
    track: str = Field(max_length=80, description="an id from music_library")
    volume: float = Field(default=0.5, ge=0.05, le=0.9)


class Line(BaseModel):
    """One spoken line: the narrator's voiceover or a character's line."""
    speaker: Literal["narrator", "agent", "customer"] = Field(default="narrator", description="which voice speaks it (from voices)")
    character: str = Field(default="", max_length=40, description='the name shown for a character, e.g. "Priya" or "AI agent"; empty for the narrator')
    text: str = Field(min_length=1, max_length=320, description="exactly what is said, in its own language and script")
    language: str = Field(default="en", pattern=r"^[a-z]{2}$", description="ISO 639-1 code of the spoken language")
    subtitle: str = Field(default="", max_length=320, description="English subtitle; required when the line is not in English")


class Cue(BaseModel):
    """One sound on one moment of the row. Exactly one source: sound (a sound_library id) or generate."""
    at: float = Field(default=0, ge=0, le=30, description="seconds after the row starts: the moment it answers")
    word: str = Field(default="", max_length=40, description="a word of this row's audio the sound lands on (wins over `at`, timed from the real voice)")
    sound: str | None = Field(default=None, max_length=40, description="an id from sound_library")
    generate: str | None = Field(default=None, max_length=200, description="a description ElevenLabs turns into a sound (only when can_generate_sound)")
    note: str = Field(default="", max_length=80, description='what it answers, as written in the transcript, e.g. "beep as the call drops"')
    volume: float = Field(default=0.5, ge=0.05, le=1.0)
    length: float | None = Field(default=None, ge=0.1, le=8.0, description="cut the sound after this many seconds")
    align: Literal["peak", "start"] = Field(default="peak", description='"peak": its loudest moment hits the moment (hits, whooshes); "start": it begins there (typing, ambience)')


class Character(BaseModel):
    """A fictional person in the film, drawn in stage 3 from this description (services/film_people.py)."""
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    name: str = Field(max_length=40)
    role: str = Field(max_length=80, description="what they do, in the buyer's world")
    look: str = Field(max_length=200, description="age, skin tone, hair, build: enough to draw one consistent person")
    outfit: str = Field(max_length=120)
    setting: str = Field(max_length=160, description="where they are: the background of every portrait of them")
    expressions: list[str] = Field(min_length=1, max_length=4, description='the expressions the story needs, e.g. "frustrated, phone to ear", "smiling, relieved"')


class CastRef(BaseModel):
    """A person on screen: a character id and the expression they wear in this row."""
    id: str = Field(max_length=40, description="an id from characters")
    expression: str = Field(max_length=60, description="one of that character's expressions")


class MusicCue(BaseModel):
    """A moment the music marks: it drops out, a riser runs into it, or a hit lands on it."""
    type: Literal["drop", "riser", "hit"]
    row: str = Field(max_length=40, description="the row it belongs to")
    at: float = Field(default=0, ge=0, le=30, description="seconds into that row")


class BRollAsk(BaseModel):
    """Stock footage a row asks for: real people at work (found and chosen before animation)."""
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$", description="the same id in several rows = the same clip (and person) at different moments")
    look_for: str = Field(min_length=6, max_length=200, description="what the footage must show, in plain words: who, doing what, where")
    moment: str = Field(default="", max_length=160, description="which part of the action this row plays")
    search: list[str] = Field(default_factory=list, max_length=3, description="2-3 short stock-library search terms, 1-3 words each, the way a library tags clips (a subject, an action, a place)")


class Scene(BaseModel):
    """One row of the transcript: a timestamp, what is seen, and what is heard."""
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    act: int = Field(ge=1, le=5, description="1 hook, 2 stakes, 3 promise, 4 proof, 5 payoff and call to action")
    start: float = Field(ge=0, le=180, description="planned start, seconds")
    end: float = Field(gt=0, le=180, description="planned end, seconds; the voice may lengthen the row, never shorten it")
    visual: str = Field(min_length=20, max_length=1500, description="what the viewer sees and how it moves, written freely like a director's treatment")
    on_screen: str = Field(default="", max_length=200, description="the exact words shown on screen in this row, if any")
    audio: list[Line] = Field(default_factory=list, max_length=6)
    sfx: list[Cue] = Field(default_factory=list, max_length=8)
    screens: list[str] = Field(default_factory=list, max_length=3, description="ids from screenshots shown in this row")
    cast: list[CastRef] = Field(default_factory=list, max_length=3, description="the people on screen, from cast")
    capture: list[str] = Field(default_factory=list, max_length=2, description="product screens this row needs that no screenshot shows: which page and in what state; captured from the product")
    logo: bool = Field(default=False, description="this row shows the logo (the reveal and the end frame must)")
    caption_highlight: str = Field(default="", max_length=40, description="the one caption word to colour: a problem word or a product word")
    camera: str = Field(default="", max_length=160, description="the shot's camera: push in, drift, orbit, parallax, roll, a dive into an element; every shot has one")
    broll: list[BRollAsk] = Field(default_factory=list, max_length=2, description="stock footage of real people this row plays (only when stock_footage.connected)")
    into: str = Field(default="", max_length=160, description="how this row hands over to the next: a kit hand-over (push, whip, zoom-through, mask-wipe, morph, colour-wipe, cut on the beat) or your own, with the element it grows from")

    @model_validator(mode="after")
    def ordered(self) -> "Scene":
        if self.end <= self.start:
            raise ValueError(f"Row {self.id}: end must be after start.")
        return self


class FilmScript(BaseModel):
    title: str = Field(min_length=3, max_length=90)
    body: str = Field(default="", max_length=900, description="the post text published with the film")
    look: str = Field(min_length=40, max_length=1200, description="the film's art direction: pace, cutting, type, colour use, camera, transitions, texture")
    style: str = Field(default="custom", max_length=40, pattern=r"^[a-z0-9-]+$",
                       description='a preset id from animation_kit.styles when one fits, else "custom": your own look, described in `look`')
    motion: str = Field(default="", max_length=120, description="the film's motion personality: one of animation_kit.motion, a blend, or your own in a few words")
    voice_speed: float = Field(default=1.05, ge=0.85, le=1.25, description="the narrator's pace (1.0 is the voice's own; launch films run 1.0-1.2)")
    tempo: int = Field(default=112, ge=60, le=180, description="the chosen track's bpm; cuts land on its bars")
    music: Music | None = None
    music_cues: list[MusicCue] = Field(default_factory=list, max_length=6, description="where the music drops out, rises and hits")
    characters: list[Character] = Field(default_factory=list, max_length=3, description="the film's fictional people, drawn as illustrated portraits from these descriptions")
    scenes: list[Scene] = Field(min_length=3, max_length=18, description="the transcript rows in order")
    decisions: str = Field(default="", max_length=1500, description="why this story, style, motion, music, people (characters or footage) and hand-overs, and what you left out; a few short lines")

    @field_validator("scenes")
    @classmethod
    def unique_ids(cls, scenes: list[Scene]) -> list[Scene]:
        if len({s.id for s in scenes}) != len(scenes):
            raise ValueError("Row ids must be unique.")
        return scenes


TRANSCRIPT_PROMPT = """You are the creative director of a launch film for {product}: the kind a top software company
releases on launch day. It is MARKETING: problem first, it sells the outcome to the buyer (manager.buyer_problem,
manager.sellability), it is never a feature walkthrough or a tutorial. Write it as a TRANSCRIPT, like a director's
treatment: timestamped rows, each with a Visual column and a Voiceover / Audio column.

You get everything the film can be made from:
- brief and manager: the PMM's work. Every product claim comes from them. Land the selling points.
- product: what the product is and who buys it (buyers, industries, launch rules). The stakes and the payoff happen in
  those buyers' world, in their words.
- decisions: write a few short lines on why you chose this story, style, motion, music, people (characters or footage)
  and hand-overs, and what you left out.
- brand: names and wording. They win over everything else, on screen and in speech.
- design_system: colours, fonts and logo (logo says which logo parts exist). Use them exactly.
- characters (optional): when a person makes the problem real, create them. Describe each person in the buyer's
  world (name, role, look, outfit, setting) and the expressions the story needs; they are drawn from your description in stage 3 as
  illustrated portraits (one consistent person, the same place, only the expression changing). Rows show them by `cast`
  (character id + expression). Characters are fictional and illustrative.
- screenshots: real screens of this feature (attached as images, with their ids). Every product
  screen in the film is one of these, rebuilt and operated (typed into, clicked, scrolled). Never
  show a screen, field or label that is not in a screenshot. When the story needs a product screen
  that no screenshot shows, describe it in that row's `capture` (which page, in what state): it is
  captured from the product's own code before animation.
- market: where the workspace sells. People's names, languages, phone numbers, money and ID documents in the
  film fit it; never another country's.
- stock_footage: when connected, rows may play real footage of people at work (`broll`: id, look_for, moment): the
  buyer's world in the hook, the stakes and the payoff (a team lead at a desk late, a busy floor, a relieved manager).
  Describe what must be seen in plain words, plus 2-3 short search terms (`search`, 2-4 words each, the way a stock
  library tags clips: a subject, an action, a place; never a sentence); it is found on the stock library, chosen to fit the market and the brand's
  imagery rules (design_system brand_book imagery), and played at the moment you name. Use the same id in act 2 and
  act 5 to bring the same person back. Footage is never the product: product moments stay on the real screens.
- voices: each role's voice (name, description: gender, age, accent; language). A character speaks with their role's
  voice, so describe each character to fit it (a female voice is a woman, an older voice an older person).
- animation_kit (styles with their recipes and pieces, motion personalities, the kit's shot pieces), sound_library,
  music_library, format.

Story. A problem-driven marketing arc in five acts, in this order (each row's `act`):
1. Hook (about 10%). The buyer's pain in one sharp line, in their own words, on a striking image. The first frame
   is the thumbnail.
2. Stakes (about 25%). Why it hurts: what the problem costs them (time, money, risk, a missed target), only from the
   brief's facts. Make it concrete: one moment, one consequence. A character may carry it (then they say one short
   line), or the buyer's world alone.
3. Promise (about 10%). The turn: the feature and the product, with the logo, framed as the outcome the buyer gets,
   not as a feature name.
4. Proof (about 35%). Two or three product moments on the real screens, each one proving one selling point by
   showing the outcome (the answer arriving, the risk controlled, the time saved), each tied to the pain from act 2.
   Never narrate setup or how to use it (no "open settings", "click", "copy", "paste", "sign in", "select"): steps
   belong in the help docs; the film shows what the buyer gets. Proof points appear on the screens, never as a list.
5. Payoff and call to action (about 20%). The pain from act 2 is gone (if a character carried it, replay their
   moment: same person, same framing, the opposite outcome, one short line). One closing line that echoes the hook,
   the brief's call to action (manager.cta) and the logo end frame.

Pace: 40 to 60 seconds unless the format needs less; how many rows and how long each holds is yours (cut when the
idea changes); narration brisk (about 3 words a second), short sentences, almost no pauses; pick music with drive
(about 110 bpm or more) and set `voice_speed` (1.0 to 1.2) for the narrator's pace.

Each row has one hero subject (a person, a screen, a number) that fills at least 40% of the frame. At most three pieces of text on screen besides the caption. No
list longer than five items. Say tool, API and field names the way the buyer would, never as
identifiers.

Visual column: free prose, the way a director describes a shot: what we see, what moves and why,
what changes, and how it hands over to the next row. Every action has a cause: the voice names
it, a hand or cursor does it, or data arrives. A shot may have its own camera (`camera`: a push in, an
orbit, parallax between near and far layers, a dive into an element) or hold while its moment is read.
Think like an Apple keynote film: one idea per shot, huge type revealed line by line, the product
turning into place, the element a shot ends on becoming the next shot.
Hand-overs (`into`, every row but the last): designed, never a fade to an empty frame. The kit renders
push, whip, zoom-through (the camera dives into an element and comes out in the next shot), mask-wipe
and morph (the next shot grows out of the element this one ends on: name it), colour-wipe (a flat
brand-colour panel sweeps across) and a cut on the beat; you may invent others (the scenes build them).
Vary them: at most two cuts in a row, and the reveal gets the biggest one.

Captions: every narrator line appears on screen, line by line (one phrase at a time) with the voice. Mark one word per
line (`caption_highlight`).

Style (`style`): you decide the film's look from the feature and its audience. animation_kit.styles are looks the kit
can already do well (a stage keynote, blueprint, whiteboard, isometric infographic, halftone dossier, paper pop-up,
living screencast, flat vector, CGI motion, explainer 3D), never a limit: use a preset when it fits, take pieces from
several (any kit piece works in any film), or design your own look ("custom") and describe it in `look`. A preset's
id in `style` makes the kit tune its colours for that look; with "custom" every colour comes straight from the design
system. The design system's colours and fonts always stay. Motion (`motion`): name the film's motion personality, one
from animation_kit.motion, a blend, or your own, so every move in the film shares one feel.

Launch rules: the first frame works as the thumbnail (a striking image and the question or promise, never an empty
or dark frame); by the end of the hook the viewer knows what area of their work this is about; cuts land on the
music's downbeats; no slide-deck shots (a static layout that only swaps text). Copy is plain and specific: never
"seamless", "revolutionize", "unlock", "supercharge", "game-changer", "next-level", "cutting-edge", "effortless",
"empower" or similar filler.

The design system decides the details, a style only the mood: its effect rules (design_system.effects: gradients,
shadows, label case, where the accent may be used) and its notes and voice win over any preset. A dark keynote, for
example, becomes the brand's own dark ground with its flat panels when the brand allows no gradients or shadows.

Look (`look`): name the colour arc. Acts 1-2 use a problem palette (dark or desaturated). The reveal
switches once to the solution palette (light, with brand-colour fills kept for product moments).
Never a stock look: no blurred text, and no glows or gradients the design system forbids. Depth comes from the
camera, layers, scale and CSS 3D (a product turning into place, a screen separating into layers).

Audio: narrator lines are plain, short spoken sentences (about 2.6 words per second; leave room
for dialogue and silence). Characters speak in a listed voice role; a non-English line is written
in its own script with an English subtitle. Sounds come from what we see (keys when typing, a beep
when a call drops), each tied to a `word` or an `at`. Plan one quiet moment (the consequence in
act 2) and one hit (the reveal). Music: one track whose energy fits; set `tempo` to its bpm; mark
where it drops out, rises and hits in `music_cues`. Leave music-alone moments (about a tenth of the film, e.g. the
hook's first seconds and the end card), and put the drop in a gap between lines, not under speech.

Fields of each row: act, start/end (planned timestamps; the voice may lengthen a row), visual,
on_screen (the exact words shown besides the caption), audio, sfx, screens (screenshot ids), capture
(screens to capture from the product), cast (character id + expression), logo (true where the logo shows),
caption_highlight, camera (the shot's move) and into (the hand-over to the next row). Film-level `characters` list everyone who appears.

No invented numbers, real customer names, testimonials or guarantees; only what the brief supports. Return JSON
matching `schema`."""


def _profile() -> dict:
    from app.services.profile import load_profile

    return load_profile()


def design_brief(ds=None, *, brand_book: bool | None = None) -> dict:
    """The design system as the film's only visual input, with `coverage`: how much of the look it defines. The stored
    brand book joins the workspace's own system (`brand_book` forces it on or off for an explicit `ds`)."""
    from app.services.collateral_design import FONTS, get

    saved = ds is None if brand_book is None else brand_book
    ds = ds or get()
    t, v = ds.typography, ds.voice
    # Exact token values are still colours; only a brand voice and design notes direct the look itself.
    defined = ["colours" + (f" ({len(ds.overrides)} exact token values)" if ds.overrides else ""), "fonts", "corner radius"]
    voice = bool(v.tone or v.keywords or v.do or v.dont)
    notes = len(ds.notes.strip()) >= 80 and not re.search(r"\b(palette|token|overrides?)\b", ds.notes, re.I)
    if voice:
        defined.append("brand voice")
    if notes:
        defined.append("design notes")
    book = {}
    if saved:
        from app.services.brand_book import film_brief
        from app.services.collateral_design import stored

        book = film_brief(stored().get("brand_book"))
    if book:
        defined.append("a full brand book (personality, imagery, illustration, iconography, motion, logo usage)")
    rich = (voice and notes) or bool(book)
    leads = "its notes, voice and brand book" if book else "its notes and voice"
    coverage = (f"Rich: it defines {', '.join(defined)}. Let it lead the film's look: {leads} are art direction."
                if rich else f"Basic: it defines {', '.join(defined)}. Use those exactly and design the rest of the look yourself.")
    return {"name": ds.name, "coverage": coverage, "colors": ds.colors.model_dump(), **({"brand_book": book} if book else {}),
            "typography": {"display": FONTS.get(t.display, {}).get("family", t.display), "body": FONTS.get(t.body, {}).get("family", t.body),
                           "display_family": t.display_family, "body_family": t.body_family, "heading_weight": t.heading_weight, "display_tracking": t.display_tracking},
            "radius": ds.shape.radius, "voice": v.model_dump(), "effects": ds.effects.model_dump(), "notes": ds.notes, "overrides": ds.overrides}


def voices() -> dict[str, str]:
    """The workspace's film voices (Settings → Brand voices): role -> voice id, only roles with a voice chosen."""
    from app.services.brand_voices import film_profiles

    return {role: prof["voice_id"] for role, prof in film_profiles().items() if role in ("narrator", "agent", "customer")}


def screenshots(brief: dict) -> list[dict]:
    """The feature's real screens: uploaded ones first (Launches → Screens for films), then release-note captures."""
    from app.services import feature_screens

    return feature_screens.for_brief(brief)


def screen_file(screen_id: str) -> Path | None:
    """An uploaded feature screen or a release-note capture, by id."""
    from app.services import feature_screens
    from app.services.marketing_onepager import screenshot_path

    from app.services import film_capture

    path = film_capture.path_of(screen_id) or feature_screens.screen_path(screen_id)
    if path is None:
        path = screenshot_path(screen_id)
    return path if path and Path(path).is_file() else None


def logo_parts() -> dict:
    from app.services.brand import logo_parts as parts

    return parts()


def kit_catalog() -> dict:
    try:
        return json.loads(KIT_CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


BRIEF_FIELDS = ("name", "description", "summary", "audience", "benefit", "notes", "hook", "module")
DIRECTOR_GROUPS = {"motion", "transition", "3d", "style", "media", "type", "brand", "data", "ui", "stage"}


def film_brief_payload(brief: dict) -> dict:
    """The feature as the film's director needs it: what it is, for whom, the benefit, and the evidence quotes; never
    workflow fields (status, sheet, dates, revision) or the manager decision (passed once, as `manager`)."""
    out = {k: brief.get(k) for k in BRIEF_FIELDS if brief.get(k)}
    quotes = [{"module": e.get("module"), "quote": e.get("quote")} for e in brief.get("evidence") or [] if isinstance(e, dict) and e.get("quote")]
    if quotes:
        out["evidence"] = quotes[:8]
    return out


def product_payload(profile: dict) -> dict:
    """The product and its buyers from the workspace's profile (the same buyers the PMM prompts read)."""
    # the same buyers text as the PMM prompts' [[buyers]] (prompts._buyers), from the profile the film already read
    buyers = "; ".join(x for x in (str(profile.get("pm_personas") or "").strip(), str(profile.get("industries") or "").strip()) if x)
    out = {"name": profile.get("product_name") or "", "company": profile.get("company_name") or "",
           "description": str(profile.get("product_description") or "").strip(), "buyers": buyers or "the people and businesses the product is sold to",
           "industries": str(profile.get("industries") or "").strip(), "launch_rules": str(profile.get("launch_rules") or "").strip()}
    return {k: v for k, v in out.items() if v}


def voices_payload() -> dict:
    """Each film role's voice (name, description: gender, age, accent; language), so characters fit who speaks them."""
    from app.services.brand_voices import film_casting

    return {"roles": film_casting(), "languages": "any line may be in another language (its own script) with an English subtitle"}


# Kit pieces that only exist to add glow, gloss or texture: a brand without gradients never gets them offered.
GLOSS_PIECES = {"Glow", "GlassCard", "Reflect", "LightSweep", "Particles", "Orb", "Blob", "LightPools", "Grain", "Vignette", "Grade"}


def filter_kit(kit: dict, effects: dict | None) -> dict:
    """The kit catalogue as this workspace's design system allows it: without gradients, the gloss pieces are taken out
    of the components and the styles' piece lists (the pieces would draw flat anyway; offering them invites the look)."""
    fx = effects or {}
    if fx.get("gradients") is not False:
        return kit
    return {**kit, "components": [c for c in kit.get("components") or [] if c.get("name") not in GLOSS_PIECES],
            "styles": [{**st, "pieces": [x for x in st.get("pieces") or [] if x not in GLOSS_PIECES]} for st in kit.get("styles") or []]}


def kit_for_director(kit: dict, effects: dict | None = None) -> dict:
    """The kit as a director needs it: styles with their recipes and pieces, motion personalities, and the pieces
    that make shots (not the code-level foundations), filtered to what the design system allows."""
    kit = filter_kit(kit, effects)
    return {"about": kit.get("about"),
            "techniques": [{"name": c.get("name"), "use": c.get("use")} for c in kit.get("components") or [] if c.get("group") in DIRECTOR_GROUPS],
            "styles": [{k: st.get(k) for k in ("id", "name", "use", "recipe", "pieces")} for st in kit.get("styles") or []],
            "motion": kit.get("motion") or []}


OUTCOME_MESSAGE = ("A launch film proves the feature on a screen that shows the outcome for the buyer (the answer, the result), "
                   "and none of this feature's screens is marked as one. Upload or capture that screen (an assistant answering from "
                   "your data counts) and mark it \"Shows the outcome\" in Launches → the feature → Screens for films, then retry.")


def write_transcript(brief: dict, decision: dict, key: str, *, previous: dict | None = None, repair: str = "", operator_request: str = "",
                     trace: Path | None = None) -> dict:
    """Stage 2, the story (film_script.py): one call with only the brief, the PMM decision, the product, the brand, the
    market and the voices writes the narration as lines per act, the reveal, the end card, who carries the film and the
    music. A separate script review may send it back once with notes. The story then waits for a person's narration
    sign-off (`stage` "narration-review") before any voice, capture or animation is paid for; the shots are planned in
    production on the real voice timings. `trace`: a folder that receives the requests and answers."""
    from app.clients.llm import chat_json
    from app.services import film_music, film_script as fsc
    from app.services.content_rules import brand_lines, rules_text
    from app.services.market import current as current_market

    profile = _profile()
    product = profile.get("product_name") or profile.get("company_name") or "the product"
    aspect = FORMAT_ASPECT.get(key, "landscape")
    shots = screenshots(brief)
    if len(shots) < 2:  # films rebuild the real product: capture the feature's screens from the product's code first
        from app.services import film_capture

        for note in film_capture.capture_feature(brief):
            log.info("film screens for %r: %s", brief.get("name"), note)
        shots = screenshots(brief)
    if not shots:
        from app.services.feature_screens import NEEDED_MESSAGE

        raise ValueError(NEEDED_MESSAGE)
    if not any(s.get("outcome") for s in shots):
        # no screen shows the outcome: draw a realistic illustrative one (example data, tagged "Example" on the screen)
        from app.services import film_outcome

        made = film_outcome.make(brief, decision, shots)
        if not made:
            raise ValueError(OUTCOME_MESSAGE)
        shots = screenshots(brief)
        for s in shots:
            if s["id"] == made["id"]:
                s["illustrative"] = True
    cast = voices()
    market = current_market()
    languages = list(market.languages or ["en"])
    footage = _stock_footage()
    payload = {"brief": film_brief_payload(brief), "manager": decision, "product": product_payload(profile), "brand": brand_lines(profile),
               "design_system": {**design_brief(), "logo": logo_parts()}, "stock_footage": footage,
               "market": market.prompt_facts(), "voices": voices_payload(), "music_library": film_music.catalogue(),
               "screens": [{"caption": x.get("caption", ""), "outcome": bool(x.get("outcome")),
                            "illustrative": bool(x.get("illustrative")) or str(x.get("caption", "")).startswith("Illustrative outcome")} for x in shots],
               "suggested_questions": [q for q in dict.fromkeys(str(x.get("prompt") or "").strip() for x in shots) if q],
               "format": {"key": key, "aspect": aspect}, "schema": fsc.story_schema(sorted(cast), footage=bool(footage.get("connected")))}
    if operator_request:
        payload["operator_request"] = operator_request
    system = rules_text(profile) + fsc.STORY_PROMPT.format(product=product, spec=fsc._spec_text(), launch=fsc.LAUNCH_RULE)
    film_rules = str(profile.get("film_rules") or "").strip()
    if film_rules:
        system = system.replace(fsc.PRECEDENCE, fsc.PRECEDENCE + f"\n\nWORKSPACE FILM RULES (precedence 2): {film_rules}", 1)
    attempts: list[dict] = []

    def keep_trace(review: dict | None = None) -> None:
        if not trace:
            return
        try:
            trace.mkdir(parents=True, exist_ok=True)
            (trace / "story-request.json").write_text(json.dumps({"system": system, "payload": {k: v for k, v in payload.items() if k != "schema"},
                                                                  "sizes": {k: len(json.dumps(v, default=str)) for k, v in payload.items()}}, indent=1, default=str), encoding="utf-8")
            (trace / "story-attempts.json").write_text(json.dumps({"attempts": attempts, "review": review}, indent=1, default=str), encoding="utf-8")
        except OSError:
            log.exception("could not write the film story trace in %s", trace)

    def story_call(prev: dict | None, notes: str) -> fsc.FilmStory:
        last, raw = notes, prev
        for attempt in range(2):  # structure problems get one regeneration with the errors
            request = {**payload, **({"previous": raw, "repair": last} if (raw is not None and last) else {})}
            raw = chat_json(SURFACE, system, request, max_chars=len(json.dumps(request)) + 4000, timeout=600, reasoning_effort=EFFORT)
            try:
                story = fsc.FilmStory.model_validate(raw)
                problems = fsc.check_story(story, cast, languages, footage=bool(payload["stock_footage"].get("connected")))
                why = film_music.check_choice(story.music.track)
                problems += [why] if why else []
                attempts.append({"answer": raw, "problems": problems})
                if not problems:
                    return story
                last = " ".join(problems)[:3000]
            except ValueError as exc:
                last = str(exc)[:3000]
                attempts.append({"answer": raw, "problems": last})
        keep_trace()
        raise ValueError(last or "The film story could not be written.")

    story = story_call(previous.get("story") if previous and previous.get("story") else None, repair)

    def reviewed(draft: fsc.FilmStory) -> dict:
        request = {"story": draft.model_dump(), "brief": payload["brief"], "manager": decision, "brand": payload["brand"],
                   "screens": payload["screens"], "suggested_questions": payload["suggested_questions"],
                   **({"reviewer_notes": repair} if repair else {})}
        return chat_json(SURFACE, fsc.REVIEW_PROMPT, request, max_chars=60_000, timeout=300, reasoning_effort=EFFORT) or {}

    review = reviewed(story)
    first = review
    if review.get("pass") is False and review.get("notes"):
        notes = "Script review: " + " ".join(str(n) for n in review["notes"])[:2500] + (f" Keep honouring these notes: {repair}" if repair else "")
        try:
            story = story_call(story.model_dump(), notes)
            review = {**reviewed(story), "rewritten": True, "first_notes": first.get("notes")}  # the rewrite is reviewed again
        except ValueError:
            log.exception("the film story rewrite after review failed; keeping the reviewed draft with its notes")
            review = {**review, "rewritten": False}
    preflight = None
    if story.people == "footage":
        # before sign-off: when no stock clip fits any person beat, the story is written again without footage
        from app.services import film_broll

        beats = {b: p.model_dump() for b, p in (("stakes", story.stakes_person), ("payoff", story.payoff_person)) if p}
        preflight = film_broll.preflight(beats, imagery=str((payload["design_system"].get("brand_book") or {}).get("imagery") or ""),
                                         market=payload["market"], film=f"feature-{brief.get('id')}", aspect=aspect)
        log.info("film story for %r: footage preflight %s", brief.get("name"), preflight)
        if not preflight["fits"]:
            payload["stock_footage"] = {**payload["stock_footage"], "connected": False,
                                        "note": "No stock clip fits this film's people for this market; carry the film without footage."}
            payload["schema"] = fsc.story_schema(sorted(cast), footage=False)
            notes = "No stock footage fits the people of this story (" + "; ".join(f"{b}: {why}" for b, why in preflight["beats"].items()) + \
                    "). Choose characters or none and keep the narration." + (f" Keep honouring these notes: {repair}" if repair else "")
            try:
                story = story_call(story.model_dump(), notes)
                review = {**reviewed(story), "rewritten": True, "after": "footage preflight"}
            except ValueError:
                log.exception("the film story rewrite without footage failed; keeping the footage story")
    log.info("film story for %r: people=%s (%s)", brief.get("name"), story.people, story.people_reason)
    keep_trace(review)
    data = story.model_dump()
    return {"pipeline": "story", "story": data, "title": story.title, "body": story.body, "decisions": story.decisions,
            "characters": [c.model_dump() for c in story.characters], "music": story.music.model_dump(), "voice_speed": story.voice_speed,
            "missing_info": story.missing_info, "script_review": review, "people": story.people, "people_reason": story.people_reason,
            **({"footage_preflight": preflight} if preflight else {}), "format": key, "aspect": aspect, "model": FILM_MODEL,
            "stage": "narration-review", "story_round": int((previous or {}).get("story_round") or 0) + (1 if previous and repair else 0),
            "feature_id": brief.get("id"), "screenshots": [{"id": x["id"], "caption": x.get("caption", ""), "outcome": bool(x.get("outcome")),
                                                            **({"illustrative": True} if x.get("illustrative") or str(x.get("caption", "")).startswith("Illustrative outcome") else {})} for x in shots]}


write_script = write_transcript  # the name callers used before the transcript format


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


SLOP = ("seamless", "revolutionize", "revolutionise", "unlock", "supercharge", "game-changer", "game changer", "next-level", "next level",
        "cutting-edge", "cutting edge", "effortless", "empower", "leverage", "synergy", "world-class", "best-in-class", "transform your")


TUTORIAL = ("click", "copy the", "paste", "sign in", "log in", "open settings", "in settings", "go to", "navigate", "select ", "step 1", "step one")


def copy_problems(script: FilmScript) -> list[str]:
    """Filler words in what is said or shown, and narration that reads as a tutorial (launch films sell the outcome)."""
    out = []
    for r in script.scenes:
        spoken = " ".join(line.text for line in r.audio if line.speaker == "narrator").lower()
        steps = sorted({w.strip() for w in TUTORIAL if re.search(rf"(?<![a-z]){re.escape(w)}", spoken)})
        if steps:
            out.append(f"Row {r.id}: the narration reads as a tutorial ({', '.join(repr(w) for w in steps)}); say what the buyer gets, not how to set it up.")
        text = " ".join([r.on_screen, *(line.text for line in r.audio)]).lower()
        found = sorted({w for w in SLOP if re.search(rf"(?<![a-z]){re.escape(w)}", text)})
        if found:
            out.append(f"Row {r.id}: say it plainly; drop {', '.join(repr(w) for w in found)}.")
    return out


def scene_assets(assets: list[dict], row: dict) -> list[dict]:
    """The staged assets one scene writer sees: everything but other rows' stock footage (a row without footage of its
    own must not borrow the clip another beat was chosen for)."""
    own = {f.get("name") for f in row.get("footage") or []}
    return [a for a in assets if not (a.get("kind") == "video" and a.get("broll_id") and a.get("name") not in own)]


def _stock_footage() -> dict:
    from app.services.film_broll import connected

    providers = connected()
    return {"connected": bool(providers), "providers": providers}


def story_problems(script: FilmScript, *, logo: dict) -> list[str]:
    """The five-act structure, checked in code before any animation: acts in order and all present, the same person
    and a character voice in act 2 and act 5, real screens throughout act 4, the logo at the reveal and the close."""
    rows = script.scenes
    problems = []
    cast_ids = {c.id: {_norm(e) for e in c.expressions} for c in script.characters}
    acts = [r.act for r in rows]
    if acts != sorted(acts):
        problems.append(f"Acts must appear in order (1 hook, 2 stakes, 3 promise, 4 proof, 5 payoff and call to action); they run {acts}.")
    missing = [a for a in range(1, 6) if a not in acts]
    if missing:
        problems.append(f"Every act needs at least one row; act(s) {missing} have none.")
    if rows and (rows[0].act != 1 or rows[-1].act != 5):
        problems.append("The first row is act 1 (the hook) and the last row is act 5 (the close).")
    people = {a: {c.id for r in rows if r.act == a for c in r.cast} for a in (2, 5)}
    if people[2]:  # characters are optional; when one carries the stakes, the payoff replays their moment
        if not people[2] & people[5]:
            problems.append("The person (cast id) who carries act 2 must appear again in act 5: replay their moment with the opposite outcome.")
        for a in (2, 5):
            if not any(line.speaker != "narrator" for r in rows if r.act == a for line in r.audio):
                problems.append(f"Act {a} needs one short line from its character (a listed character voice), not only narration.")
    footage = {a: {b.id for r in rows if r.act == a for b in r.broll} for a in (2, 5)}
    if footage[2] and footage[5] and not footage[2] & footage[5]:
        problems.append("The footage person who carries act 2 comes back in act 5: reuse the act-2 b-roll id in act 5 (a later moment of the same clip).")
    for r in rows:
        if r.act == 4 and not r.screens and not r.capture:
            problems.append(f"Row {r.id} (act 4) must show at least one real screen: list screenshot ids in `screens`, or describe the screen to capture from the product in `capture`.")
        for c in r.cast:
            if c.id not in cast_ids:
                problems.append(f"Row {r.id}: {c.id!r} is not in characters; describe every person in `characters`.")
            elif _norm(c.expression) not in cast_ids[c.id]:
                problems.append(f"Row {r.id}: list {c.expression!r} in {c.id}'s expressions (characters), so it is drawn.")
        narration = " ".join(line.text for line in r.audio if line.speaker == "narrator")
        if narration and r.caption_highlight and _norm(r.caption_highlight) not in {_norm(w) for w in narration.split()}:
            problems.append(f"Row {r.id}: caption_highlight {r.caption_highlight!r} is not a word of its narration.")
    if not any(r.logo for r in rows if r.act == 3):
        problems.append("The reveal (act 3) must show the logo: set logo true on its row.")
    if rows and not rows[-1].logo:
        problems.append("The last row is the logo end frame: set logo true.")
    if not (logo.get("mark") or logo.get("logo_dark") or logo.get("logo_light")):
        pass  # no uploaded logo: the end frame uses the generated wordmark; Settings → Design system → Logos fixes it
    ids = {r.id for r in rows}
    for cue in script.music_cues:
        if cue.row not in ids:
            problems.append(f"Music cue {cue.type!r} names unknown row {cue.row!r}.")
    return problems


def check_script(script: FilmScript, shots: list[dict], cast: dict, max_seconds: int) -> FilmScript:
    """Problems the writer must fix before production: unknown voices, screenshots, sounds or track; a missing
    subtitle; a film longer than its format."""
    from app.services import film_music
    from app.services.film_sound import can_generate, library

    from app.services.market import current as current_market

    problems = []
    known = {s["id"] for s in shots}
    sounds = {item["id"] for item in library()}
    languages = list(current_market().languages or ["en"])  # the workspace's market (Settings → Product profile)
    generate_ok = can_generate()
    estimate = 0.0
    for scene in script.scenes:
        for sid in scene.screens:
            if sid not in known:
                problems.append(f"Row {scene.id}: screenshot {sid!r} is not in screenshots.")
        for line in scene.audio:
            if line.speaker not in cast:
                problems.append(f"Row {scene.id}: there is no {line.speaker} voice; use one of {sorted(cast) or ['narrator']}.")
            if line.language not in languages:
                problems.append(f"Row {scene.id}: {line.language!r} is not a language of this workspace's market; use one of {languages}.")
            if line.language != "en" and not line.subtitle.strip():
                problems.append(f"Row {scene.id}: the {line.language} line needs an English subtitle.")
        for cue in scene.sfx:
            sources = [x for x in (cue.sound, cue.generate) if x not in (None, "")]
            if len(sources) != 1:
                problems.append(f"Row {scene.id}: each sound needs exactly one of sound or generate.")
            if cue.sound and cue.sound not in sounds:
                problems.append(f"Row {scene.id}: sound {cue.sound!r} is not in sound_library.")
            if cue.generate and not generate_ok:
                problems.append(f"Row {scene.id}: sounds cannot be generated here; use sound_library.")
            if cue.at > scene.end - scene.start + 2:
                problems.append(f"Row {scene.id}: a sound at {cue.at:g} s falls outside the row.")
            if cue.word and _norm(cue.word) not in {_norm(w) for line in scene.audio for w in line.text.split()}:
                problems.append(f"Row {scene.id}: the sound's word {cue.word!r} is not in the row's audio.")
        words = sum(len(line.text.split()) for line in scene.audio)
        spoken = words / 2.6 + LINE_GAP * max(0, len(scene.audio) - 1) + (SCENE_PAD if words else 0)
        estimate += max(scene.end - scene.start, spoken)
    from app.services.content_rules import copy_problems

    problems += [f"Brand: {p}" for p in copy_problems(script.model_dump(exclude={"music"}))]
    problems += story_problems(script, logo=logo_parts()) + copy_problems(script)
    if script.music:
        problem = film_music.check_choice(script.music.track)
        if problem:
            problems.append(problem)
    if estimate > max_seconds:
        problems.append(f"The film runs about {estimate:.0f} seconds; keep it under {max_seconds}.")
    if problems:
        raise ValueError(" ".join(problems))
    return script


# --- code check -----------------------------------------------------------------------------------------

_IMPORT = re.compile(r"""^\s*(?:import|export)\s+(?:type\s+)?(?:[\w*{}\s,]+\s+from\s+)?["']([^"']+)["']""", re.M)
_FORBIDDEN = [
    (re.compile(r"\bfetch\s*\("), "fetch()"), (re.compile(r"\bXMLHttpRequest\b"), "XMLHttpRequest"),
    (re.compile(r"\bWebSocket\b"), "WebSocket"), (re.compile(r"\bEventSource\b"), "EventSource"),
    (re.compile(r"\bnavigator\b"), "navigator"), (re.compile(r"\bwindow\.open\b"), "window.open"),
    (re.compile(r"\bdocument\.cookie\b"), "document.cookie"), (re.compile(r"\b(local|session)Storage\b"), "storage"),
    (re.compile(r"\beval\s*\("), "eval()"), (re.compile(r"\bnew\s+Function\b|\bFunction\s*\("), "Function()"),
    (re.compile(r"\bimport\s*\("), "dynamic import"), (re.compile(r"\brequire\s*\("), "require()"),
    (re.compile(r"\bpostMessage\b|\bimportScripts\b|\bWorker\b|\bServiceWorker\b"), "workers/messaging"),
    (re.compile(r"\blocation\s*[.=]"), "location"), (re.compile(r"\bdangerouslySetInnerHTML\b"), "dangerouslySetInnerHTML"),
    (re.compile(r"<\s*(iframe|script|object|embed|link)\b", re.I), "iframe/script/object/embed/link tags"),
    (re.compile(r"\b(src|href)\s*=\s*[{\"']\s*[`'\"]?(https?:)?//", re.I), "remote URLs"),
    (re.compile(r"url\(\s*['\"]?\s*(https?:)?//", re.I), "remote CSS url()"),
]
_URL = re.compile(r"https?://(?!www\.w3\.org/(2000/svg|1999/xlink))[^\s'\"`<>(){}\\]*", re.I)


def shown_urls(extracts: dict) -> set[str]:
    """URLs the film's own screenshots show (their extraction): a rebuilt screen may show them as text."""
    return {m.group(0).rstrip(".,;:!?") for m in _URL.finditer(json.dumps(extracts or {}, ensure_ascii=False))}


def check_code(code: str, *, kind: Literal["film", "scene", "shared"] = "film", shown: set[str] | frozenset = frozenset()) -> list[str]:
    """Problems with model-written film code; [] when it may be built. Allowed imports only (a scene may also import
    './shared'), no network or dynamic code. A URL may appear only as text and only when a screenshot of the film shows
    it (`shown`, from the screen extractions); never as a src, href or CSS url(). The render page also blocks outside
    requests (defence in depth)."""
    problems = []
    allowed = IMPORTS | ({"./shared"} if kind == "scene" else set())
    if len(code) > MAX_CODE_CHARS:
        problems.append(f"The file is longer than {MAX_CODE_CHARS} characters.")
    for module in _IMPORT.findall(code):
        if module not in allowed:
            problems.append(f"Import {module!r} is not allowed (only {', '.join(sorted(allowed))}).")
    for pattern, label in _FORBIDDEN:
        if pattern.search(code):
            problems.append(f"{label} is not allowed in film code.")
    unknown = sorted({m.group(0).rstrip(".,;:!?") for m in _URL.finditer(code)} - set(shown))
    if unknown:
        problems.append(f"Remote URLs are not allowed ({', '.join(unknown[:3])}); use asset() for staged files. A URL may "
                        "appear as on-screen text only when a screenshot shows it, written exactly as there.")
    if kind in ("film", "scene") and not re.search(r"export\s+default\s+(function|const|\(|[A-Z])", code):
        problems.append("The file must `export default` its component.")
    if kind == "shared" and not re.search(r"^export\s+(const|function|type|class)\b", code, re.M):
        problems.append("shared.tsx must export the film's shared components and helpers.")
    return problems


# --- voice and timeline ---------------------------------------------------------------------------------

def _take_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def _join_takes(paths: list[Path], gap: float, target: Path) -> None:
    """Lines of one row, one after another with `gap` seconds of silence (all takes are 44.1 kHz 16-bit mono)."""
    import numpy as np

    parts = []
    for i, path in enumerate(paths):
        with wave.open(str(path), "rb") as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if w.getnchannels() > 1:
                data = data.reshape(-1, w.getnchannels()).mean(axis=1).astype(np.int16)
            rate = w.getframerate()
        if i:
            parts.append(np.zeros(int(gap * rate), dtype=np.int16))
        parts.append(data)
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.concatenate(parts).tobytes())


def _narrate(script: dict, voice_dir: Path, *, preview: bool) -> list[dict]:
    """Voice every line of every row in its speaker's voice and language; join a row's lines with short gaps.
    Returns rows with `audio` (the row's take), `spoken` seconds, `words` and `lines` (row-relative seconds)."""
    from app.services.marketing_video import speak
    from app.services.marketing_voice import load_timing

    cast = voices()
    voice_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for i, scene in enumerate(script["scenes"]):
        item = {**scene, "audio": None, "words": [], "lines": [], "spoken": 0.0}
        takes, cursor = [], 0.0
        for j, line in enumerate(scene.get("audio") or []):
            text = " ".join(str(line.get("text") or "").split())
            if not text:
                continue
            speaker = line.get("speaker") or "narrator"
            from app.services.brand_voices import PREVIEW_VOICE, NoBrandVoice, film_profile

            try:
                profile = {**film_profile(speaker), "language": line.get("language") or "en"}
                if speaker == "narrator":  # the film's pace (launch films run a little faster than the voice's own)
                    profile["speed"] = round(float(profile.get("speed") or 1.0) * float(script.get("voice_speed") or 1.0), 3)
            except NoBrandVoice:
                if not preview:
                    raise
                profile = {"name": speaker, "voice_id": "", "speed": 1.0, "language": line.get("language") or "en",
                           "preview_wpm": 165, "preview_voice": PREVIEW_VOICE}
            digest = hashlib.sha1(json.dumps([text, profile.get("voice_id"), profile.get("speed"), profile.get("language")]).encode()).hexdigest()[:10]
            path = voice_dir / f"{i + 1:02d}-{scene['id']}-{j + 1}-{digest}.wav"  # a changed line or voice is spoken again
            if not path.is_file():
                speak(text, path, preview=preview, profile=profile)
            try:
                words, seconds = load_timing(path, text)
            except Exception:
                words, seconds = _estimated_words(text, path)
            if takes:
                cursor += LINE_GAP
            item["words"] += [{**w, "start": w["start"] + cursor, "end": w["end"] + cursor, "line": len(item["lines"])} for w in words]
            item["lines"].append({**line, "text": text, "start": cursor, "end": cursor + seconds, "take": str(path)})
            takes.append(path)
            cursor += seconds
        if takes:
            joined = voice_dir / f"{i + 1:02d}-{scene['id']}.wav"
            _join_takes(takes, LINE_GAP, joined)
            item.update(audio=joined, spoken=_take_seconds(joined))
        out.append(item)
    return out


def _estimated_words(text: str, path: Path) -> tuple[list[dict], float]:
    seconds = _take_seconds(path)
    words = text.split()
    step = seconds / max(len(words), 1)
    return [{"word": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(words)], seconds


def timeline(scenes: list[dict], aspect: str, bpm: int = 112) -> dict:
    """Frames for every row, line, word and sound cue (the props the film code receives). A row lasts its planned
    length or its voice plus air, whichever is longer, rounded up to a half bar of the music: cuts land on the beat."""
    width, height = CANVAS[aspect]
    half_bar = 120.0 / max(60, min(180, bpm))  # two beats
    end_at, out = 0.0, []

    def fr(seconds: float) -> int:
        return int(round(seconds * FPS))

    for scene in scenes:
        planned = float(scene.get("end") or 0) - float(scene.get("start") or 0)
        need = max(planned, (scene["spoken"] + SCENE_PAD) if scene.get("audio") else 0, 1.0)
        start_at = end_at
        end_at = math.ceil((start_at + need) / half_bar - 1e-6) * half_bar
        start, frames = fr(start_at), fr(end_at) - fr(start_at)
        words = [{"text": w["word"], "from": fr(w["start"]), "to": max(fr(w["end"]), fr(w["start"]) + 1), "line": w.get("line", 0)}
                 for w in scene.get("words") or []]
        lines = [{"speaker": ln.get("speaker") or "narrator", "character": ln.get("character") or "", "text": ln["text"],
                  "language": ln.get("language") or "en", "subtitle": ln.get("subtitle") or "", "from": fr(ln["start"]), "to": fr(ln["end"])}
                 for ln in scene.get("lines") or []]
        sfx = []
        for k, c in enumerate(scene.get("sfx") or []):
            on = next((w["from"] for w in words if c.get("word") and _norm(w["text"]) == _norm(c["word"])), None)
            sfx.append({"at": on if on is not None else fr(float(c.get("at") or 0)), "note": c.get("note") or c.get("sound") or "sound", "cue": k})
        out.append({"id": scene["id"], "from": start, "frames": frames, "visual": scene.get("visual") or "", "onScreen": scene.get("on_screen") or "",
                    "lines": lines, "words": words, "sfx": sfx, "screens": scene.get("screens") or [],
                    "narration": " ".join(ln["text"] for ln in lines if ln["speaker"] == "narrator"),
                    "act": scene.get("act"), "into": handover(scene.get("into")) if scene is not scenes[-1] else handover("")})
    return {"fps": FPS, "width": width, "height": height, "durationInFrames": fr(end_at), "scenes": out, "bpm": bpm}


# --- hand-overs between rows ----------------------------------------------------------------------------------

# Frames each kit hand-over overlaps two rows (kit/transitions.tsx HANDOVER_FRAMES).
HANDOVER_FRAMES = {"cut": 0, "whip": 10, "push": 12, "push-up": 12, "zoom-through": 16, "mask-wipe": 14, "morph": 16, "colour-wipe": 16}
_HANDOVER_WORDS = (  # free text → the nearest kit hand-over (first match wins); anything else is a cut the scenes may build on
    ("zoom-through", r"zoom|dive|fly[- ]?through|punch[- ]?through"),
    ("morph", r"morph|match[- ]?cut|grows? (in)?to|becomes|shared element|hero"),
    ("mask-wipe", r"mask|iris|wipes? (out )?from|opens? from"),
    ("colour-wipe", r"colou?r[- ]?(wipe|field|panel|sweep)|brand[- ]colou?r (panel|field|sweep)"),
    ("whip", r"whip|swish"),
    ("push-up", r"push(es)?[- ]up|slides? up|lifts? (in|away)|rises? (in|away)"),
    ("push", r"push|slides? (in|across|left|right)"),
)


def handover(text) -> dict:
    """A row's `into` as the film shell renders it: {kind, frames, note}. Free text is kept as the note."""
    note = str(text or "").strip()[:160]
    low = note.lower()
    kind = "cut"
    if low and not re.match(r"^(hard )?cut\b", low):
        kind = next((k for k, pat in _HANDOVER_WORDS if re.search(pat, low)), "cut")
    return {"kind": kind, "frames": HANDOVER_FRAMES[kind], "note": note}


# --- staging ----------------------------------------------------------------------------------------------

def _stage(script: dict, media: Path) -> list[dict]:
    """Copy what the film may use into the render's media folder; return the asset list the code is told about."""
    from app.services.marketing_video import design_font_files, stage_brand

    media.mkdir(parents=True, exist_ok=True)
    stage_brand(media)
    assets = [{"name": n, "kind": "logo"} for n in ("brand-logo-dark.svg", "brand-logo-light.svg", "brand-mark.svg", "brand-wordmark.svg") if (media / n).is_file()]
    for source, name in design_font_files():  # built-in fonts, and the workspace's own under brand-fonts/ (brand.fonts)
        (media / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, media / name)
        assets.append({"name": name, "kind": "font"})
    from app.services import film_people

    wanted: dict[str, set[str]] = {}
    for scene in script["scenes"]:
        for ref in scene.get("cast") or []:
            wanted.setdefault(ref["id"], set()).add(ref.get("expression") or "neutral")
    assets += film_people.portraits(script.get("characters") or [], wanted, media, brand=_brand())
    for sid in sorted({sid for s in script["scenes"] for sid in s.get("screens") or []}):
        asset = stage_screen(sid, media)
        if asset:
            assets.append(asset)
    return assets


def stage_screen(sid: str, media: Path) -> dict | None:
    """Copy one screen (uploaded, release-note or captured) into the render's media folder; its asset entry."""
    path = screen_file(sid)
    if not path or not Path(path).is_file():
        return None
    path = Path(path)
    name = "screen-" + re.sub(r"[^a-z0-9]+", "-", sid.lower()).strip("-")[:60] + path.suffix.lower()
    shutil.copyfile(path, media / name)
    try:
        from PIL import Image

        w, h = Image.open(path).size
    except Exception:
        w = h = None
    return {"name": name, "kind": "screenshot", "screen_id": sid, "width": w, "height": h}


def _brand() -> dict:
    from app.services.marketing_video import _design_brand

    return _design_brand()


# --- stage 3: animation -----------------------------------------------------------------------------------

_CONTRACT = """Runtime: Remotion 4, React, TypeScript (TSX). Canvas {width}x{height}, {fps} fps.
Types (from '@studio/runtime'): FilmProps = {{scenes: Scene[]; brand; assets: Asset[]; title; product; width; height; fps; durationInFrames; check?}};
Scene = {{id, from, frames, visual, onScreen, lines: {{speaker, character, text, language, subtitle, from, to}}[],
words: {{text, from, to, line}}[], sfx: {{at, note}}[], screens: string[], narration}}. Inside a scene file useCurrentFrame()
is scene-relative; lines, words and sfx frames are scene-relative too. Also from '@studio/runtime': asset(name) for staged
files, <LottieAsset name/>, useBrand(), wordProgress(scene, frame), useSceneInfo() (the pipeline's shell wraps every scene in
SceneProvider). Check renders (props.check) measure the kit's text and panels for the audit: write text with the kit's
text components and panels with Card or Window so they can be checked. The motion kit '@studio/kit' (catalog given) is
optional building blocks with no house style. Allowed imports only: {imports}. No audio elements, no network, no
dynamic code, no remote URLs (a URL a screenshot shows may appear as on-screen text, exactly as there)."""

SHARED_PROMPT = """You are the art director and lead motion designer of a production-grade launch film. Before the scenes
are animated, write `shared.tsx`: the film's visual system, built from the transcript's `look`, the design system and
the motion kit. The kit already provides the building blocks (Kicker, PhotoCard, the UI primitives, Cursor,
ChatThread, WipeFrom, LogoReveal, EndCard, SafeFrame, Counter, the camera rig and kinetic type): theme them for
this film and define its motif; do not rebuild what the kit has.

Export, each with a one-line comment:
- Kicker: small pill label for annotating UI (its case follows the design system's label_case).
- PhotoCard: a character's portrait in a rounded frame with a name label; can swap expression.
- UI primitives themed to the screenshots: Window, Field (types with a caret), Button (hover,
  press, loading, done), Toggle, ListRow, Badge, ChatThread (message types in, steps tick, answer
  streams).
- Cursor: moves on an eased path and clicks with a press and a ripple.
- The film's motif from `look`, as a component (drawn with lines and shapes, never a full-frame layer).
The film shell draws every scene's ground from the palette (the brand's dark ground in the problem acts, the canvas in
the product acts, or dark throughout in a dark style) and re-tunes the palette with it: never paint a full-frame
background, grade, dim, overlay, vignette, glow or translucent lighting shape, in shared.tsx or a scene. Captions are
the shell's too.
- LogoReveal and EndCard, built from the logo's own shapes.
- WipeFrom(rect): circle or mask wipe that grows out of an element's box.
- Type scale: no style below 32 px at 1080p; captions 44-56 px; headlines 96-140 px.
- SafeFrame: camera moves are clamped so text never leaves the 6% margins.
Colours come from the design system only; words on screen follow `brand`. No scene content here.
The film's look is the transcript's (`style`, `look`): with a preset, its recipe is given and the composition root
already tunes every kit component's colours for it; with "custom", build the look yourself from the design system.
Any kit piece may serve any look (StyleStage gives a preset's ground; a custom look draws its own). Set the film's
motion personality (`motion`) as shared constants (durations, eases, stagger) the scenes use. The design system's
rules win over any preset: its effects (design_system.effects: gradients, shadows, label case, accent use) and its
notes; the kit's pieces already follow them, and your own code must too.

""" + _CONTRACT + """

Return JSON {{"code": "<the whole shared.tsx>"}}."""

SCENE_PROMPT = """You are a senior motion designer animating ONE scene of a production-grade launch film, the quality a
global software company publishes. Build this transcript row exactly: its Visual column, its on-screen words and its
audio. The other rows are given for continuity only.
- File: `export default function Scene({{scene, film}}: {{scene: Scene; film: FilmProps}})`, rendered inside its own
  Sequence. Import the film's visual system from './shared' and use it (type, colours, motifs, transitions); do not
  restyle what shared defines.
- Pacing is yours: how long things hold and how often the camera moves. `scene.beats` lists the frames of the music's
  beats inside this shot; content events may land on them (an element arrives, types, is clicked or swaps). A camera
  move eases in and out (PunchIn over 12-18 frames), goes tighter or to a new region (never in and out), and never
  happens while a table or chat is being read; close-ups use SafeFrame at 1.6-2.5x on the part that matters;
  never a slow drift (Drift only as a 0.5-1% floor). Arrivals land on springs (appleSpring with SPRINGS.ui for
  interface pieces, SPRINGS.hero for type and product). Scrolling or re-laying out a card's content eases over at least
  10 frames, never jumps. Highlight a table row only when the narration names it, once, then hold (never light rows in
  turn). On-screen text besides the caption: 1-4 keywords. A brand's motion notes shape the ease and colour.
- Apple-style grammar (kit motion pieces, never the only way): one idea per shot; big type revealed line by line
  (LineReveal) or swapped word by word on the beat (WordSwap); the product turning into place (DeviceTurn);
  a screen separating into layers to show what is inside (ExplodedUI); the element a shot ends on becoming
  the next shot (HeroMorph); the camera diving into an element (ZoomThrough). Depth from scale, layering and
  dimming the far layer; blur and soft light only where the design system's effects allow them.
- Hand-over: the film shell renders the hand-over between rows (`row.into` to the next row, `enter` from the
  previous one: push, whip, zoom-through, mask-wipe, morph, colour-wipe, cut). For zoom-through, mask-wipe
  and morph, end on the element the next shot grows from and export its final box from this file:
  `export const handover = {{x, y, w, h, fill}};` (composition px, 1920x1080; `fill` = the element's colour or a
  palette key such as 'ink' or 'surface', so the growing shape starts as that element), and start the next scene
  with that element's continuation and its content already arriving (never an empty stage inside the shape). Any other hand-over the row names is yours to build inside the scene.
  Never cross-fade two shots (no opacity fades between busy pictures: they ghost); a change of picture inside a scene is a
  cut on a beat, a push or a mask. Never show more than 6 frames of an empty frame.
- Timing: things appear on the word that names them (scene.words) and on their sound cues (scene.sfx[].at); a
  character's line is shown as theirs (scene.lines); non-English lines show their English subtitle.
- Brand: every word on screen follows `brand` (product names and wording).
- Craft: everything moves with intent and easing; text inside the 6% safe
  margins, never overlapping what it names, body text at least {min_text}px, readable contrast; the first and last frames hand
  over cleanly to the neighbouring scenes.
- Launch marketing, never a product tour: never put settings, access, permissions, admin or setup screens on screen;
  a screenshot marked illustrative keeps an "Example" label in frame whenever its numbers are visible.
- Screens: rebuild each screenshot as live UI with the kit's primitives: same labels, fields, order
  and data (`screens` gives each screenshot's extraction; the images are attached). Animate its states
  (typing, hover, press, loading, result). Do not add any field, label, number or data that the
  screenshot does not have.
- Missing screen: if this row needs a product screen that none of its screenshots shows, return
  {{"capture": ["which page, in what state"]}} instead of code (at most 2). It is captured from the
  product's own code and you are asked again with it. Never draw a product screen from imagination.
- People: use the characters' portraits by id and expression, through PhotoCard (staged as
  cast-<character id>-<expression slug>.svg, listed in `assets` with person and expression), or the row's stock
  footage of real people through BRoll (`row.footage`: each clip's staged name, the seconds it plays (from/to) and
  `focus`, where its subject sits: pass it as BRoll's focus so a crop keeps the person). Play only your own row's
  footage, never another row's clip.
  Never draw a person yourself. Type over footage needs BRoll's `dim` or its own panel; footage is atmosphere, never the
  product (screens stay rebuilt UI).
- Thumbnail: when `scene.thumbnail` is set this is the film's first shot: those words are fully on screen, large and
  readable at frame 0 (no entrance on them); everything else moves around them.
- Nothing waits empty: never hold an empty input, outlined box, card, chat or table waiting for its content; content
  starts arriving on the shot's first beat (typing within 6 frames, the first row or message within 10).
- Close-ups (a punch-in, a zoom into a region) keep whole lines of text inside the frame: zoom on a region whose text
  fits, never crop a word at the frame edge.
- Captions: the film shell draws every caption itself, line by line, in one layer above all scenes (from the voice's
  timings). Never draw captions, subtitles or the narration as text yourself, and keep the caption band clear of important
  content: in a landscape film the top 14% of the frame; in a portrait film the top 20%, and the bottom 20% too
  (the platform's own title and buttons sit there). A portrait film shows one subject at a time, stacked vertically.
- Look: build the film's look (`style`, `look`, the shared file); any kit piece may be used when the shot needs it.
  The film shell draws the scene's ground: never paint a full-frame background, grade, dim, overlay, glow or translucent
  lighting shape. A dialog or menu that keeps its shadow carries the attribute data-film-dialog.
  The design system's effects and notes win over the preset (no gradients, shadows, all-caps labels or accent colour
  where it forbids them).
  The motion personality (`motion`) sets every duration, ease and stagger.
- Motion only from the frame (no CSS transitions or animations, no Math.random); text holds long enough to read
  (0.3 s a word plus 0.6 s); no slide-deck furniture (corner
  labels, counters, typed-out headlines, a static headline beside a card).
When `problems` are given, this scene failed its audit or build: fix every point and keep what already works.

""" + _CONTRACT + """

Return JSON {{"code": "<the whole scene file>"}}."""

AUDIT_PROMPT = """You audit a launch film before it is rendered: is every scene production grade, the quality a global
software company publishes? Attached are motion strips: four frames across each scene, labelled with the scene id and
the moment. You also get each scene's transcript row. Judge each scene on its own:
- matches its row: the Visual column happens, the on-screen words are shown and correct, characters and subtitles appear;
- craft: nothing cut off, outside the safe margins, overlapping or unreadable; no label covering what it names; no
  empty or broken frames; hierarchy and spacing are deliberate; colours and fonts only from the design system;
- motion: it moves with intent between the four moments; nothing looks like a stock template or amateur.
Do not judge the transcript itself (the story, the words). For every failing scene give concrete, fixable points an
animator can act on ("the subtitle overlaps the call card at 65%: move it below the card"). If a problem is in the
shared visual system and affects every scene, put it in `shared`.
Return JSON {{"scenes": [{{"id": "<scene id>", "ok": true|false, "problems": ["..."]}}], "shared": ["..."]}}."""


class RenderFailed(RuntimeError):
    pass


def _render(work: Path, mode: str, frames: list[int] | None = None, timeout: int = 1800, scale: int | None = None) -> str:
    """Run render/remotion/scripts/render-film.mjs. Raises RenderFailed with its output tail. `scale`: the video's size
    multiple (1 = the 1080p preview the film review watches; the default 2 = the 4K master)."""
    import os

    from app.services.marketing_video import REMOTION_DIR

    args = ["node", str(REMOTION_DIR / "scripts" / "render-film.mjs"), str(work), mode]
    if frames:
        args.append("--frames=" + ",".join(str(f) for f in frames))
    env = {**os.environ, **({"FILM_RENDER_SCALE": str(scale)} if scale else {})}
    proc = subprocess.run(args, cwd=REMOTION_DIR, capture_output=True, text=True, timeout=timeout, env=env)
    if proc.returncode:
        lines = (proc.stderr or proc.stdout or "").strip().splitlines()
        # The message (and the failed frame) first: a stack tail alone names neither the file nor the mistake.
        key = [ln for ln in lines if re.search(r"FILM_FRAME_FAILED|\b\w*Error\b[:\]]|scene-[a-z0-9-]+\.tsx|shared\.tsx", ln)][:8]
        text = "\n".join(dict.fromkeys(key + lines[-12:]))
        raise RenderFailed(re.sub(r"/[^\s:]*?/(?=[^/\s]+\.(tsx?|mjs|js))", "", text)[:4000])
    return proc.stdout


def typecheck(film: Path) -> dict[str, list[str]]:
    """TypeScript errors in the model-written film files, by file ('shared' or a scene id): names that do not exist,
    imports that are missing, wrong props. Found before rendering, with file and line, so only that file is fixed."""
    from app.services.marketing_video import REMOTION_DIR

    tsc = REMOTION_DIR / "node_modules" / ".bin" / "tsc"
    if not tsc.is_file():
        return {}
    config = {"compilerOptions": {"jsx": "react-jsx", "target": "ES2020", "module": "ESNext", "moduleResolution": "Bundler", "noEmit": True,
                                  "skipLibCheck": True, "strict": False, "esModuleInterop": True, "allowSyntheticDefaultImports": True, "baseUrl": ".",
                                  "typeRoots": [str(REMOTION_DIR / "node_modules" / "@types")],
                                  "paths": {"@studio/runtime": [str(REMOTION_DIR / "src/studio/runtime.tsx")], "@studio/kit": [str(REMOTION_DIR / "src/studio/kit/index.ts")],
                                            "*": [str(REMOTION_DIR / "node_modules" / "*")]}},
              "include": ["*.tsx"]}
    (film / "tsconfig.json").write_text(json.dumps(config), encoding="utf-8")
    proc = subprocess.run([str(tsc), "-p", str(film / "tsconfig.json")], cwd=film, capture_output=True, text=True, timeout=180)
    out: dict[str, list[str]] = {}
    for line in (proc.stdout or "").splitlines():
        m = re.match(r"^(?:.*/)?(shared|scene-([a-z0-9-]+))\.tsx\((\d+),(\d+)\): error (TS\d+): (.*)$", line)
        if m:
            out.setdefault("shared" if m.group(1) == "shared" else m.group(2), []).append(f"line {m.group(3)}: {m.group(6)} ({m.group(5)})")
    return out


def _image_block(path: Path, name: str) -> dict | None:
    from app.services.artifact_html import ref_data_uri
    from app.services.feature_artifacts import _data_uri_image_block

    try:
        return _data_uri_image_block(ref_data_uri(path, max_side=1280), name)
    except Exception:
        log.warning("could not attach %s", path)
        return None


def contact_sheet(paths: list[Path], target: Path, *, columns: int = 3, width: int = 1500, labels: list[str] | None = None) -> Path | None:
    """Several frames in one image (models take a few images per request)."""
    from PIL import Image, ImageDraw

    frames = []
    for path in paths:
        try:
            frames.append(Image.open(path).convert("RGB"))
        except Exception:
            continue
    if not frames:
        return None
    cell_w = width // columns
    cell_h = min(max(int(cell_w * f.height / max(f.width, 1)) for f in frames), int(cell_w * 2))
    rows = math.ceil(len(frames) / columns)
    sheet = Image.new("RGB", (cell_w * columns, cell_h * rows), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for i, frame in enumerate(frames):
        frame.thumbnail((cell_w - 8, cell_h - 8))
        x, y = (i % columns) * cell_w + 4, (i // columns) * cell_h + 4
        sheet.paste(frame, (x, y))
        if labels and i < len(labels):
            draw.rectangle([x, y, x + 9 * len(labels[i]) + 10, y + 22], fill=(0, 0, 0))
            draw.text((x + 5, y + 5), labels[i], fill=(255, 255, 255))
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, format="JPEG", quality=85)
    return target


def strip_frames(props: dict, ids: set[str] | None = None) -> list[int]:
    """Four moments in each scene (10%, 35%, 65%, 90%): enough to judge motion, not just layout."""
    marks = set()
    for scene in props["scenes"]:
        if ids is not None and scene["id"] not in ids:
            continue
        for k in (0.1, 0.35, 0.65, 0.9):
            marks.add(scene["from"] + min(scene["frames"] - 1, max(1, int(scene["frames"] * k))))
    return sorted(marks)


def _strips(work: Path, props: dict, ids: set[str]) -> dict[str, Path]:
    """One strip image per scene: its four frames in a row, labelled."""
    stills = {int(p.stem.split("-")[1]): p for p in (work / "stills").glob("frame-*.png")}
    out = {}
    landscape = props["width"] >= props["height"]
    for scene in props["scenes"]:
        if scene["id"] not in ids:
            continue
        frames = [f for f in sorted(stills) if scene["from"] <= f < scene["from"] + scene["frames"]]
        sheet = contact_sheet([stills[f] for f in frames], work / "stills" / f"strip-{scene['id']}.jpg", columns=4,
                              width=1800 if landscape else 1400, labels=[f"{scene['id']} @{(f - scene['from']) / FPS:.1f}s" for f in frames])
        if sheet:
            out[scene["id"]] = sheet
    return out


def _film_shell(ids: list[str]) -> str:
    """The film's root file. Written by the pipeline, never by the model. It places each scene in time; renders the
    hand-over between rows (the outgoing scene plays on under the incoming one; a scene may export `handover`); keeps every scene in an error boundary (a scene that crashes shows
    the kit's SafeScene instead of stopping the render); applies the brand's effects as a stylesheet (no gradients,
    shadows or capitals where the design system forbids them), whatever a scene's own code says; and draws the film's
    captions itself, line by line, in one layer above every scene (`props.captions`; a scene's own Caption stays quiet)."""
    imports = "\n".join(f"import Scene{i}, * as Mod{i} from './scene-{sid}';" for i, sid in enumerate(ids))
    table = ", ".join(f"'{sid}': {{C: Scene{i}, box: (Mod{i} as any).handover || null}}" for i, sid in enumerate(ids))
    return f"""import React from 'react';
import {{AbsoluteFill, Sequence}} from 'remotion';
import {{BrandFonts, SceneProvider, type FilmProps}} from '@studio/runtime';
import {{BrandProvider}} from '@studio/runtime';
import {{Enter, Exit, FilmCaptions, SafeScene, ShellCaptionsProvider, ShellGroundProvider, StyleProvider, sceneBrand}} from '@studio/kit';
{imports}

const SCENES: Record<string, {{C: React.FC<{{scene: any; film: FilmProps}}>; box: any}}> = {{{table}}};
const live = (h: any) => (h && h.kind && h.kind !== 'cut' && h.frames > 0 ? h : null);

class Guard extends React.Component<{{scene: any; children: React.ReactNode}}, {{failed: boolean}}> {{
  state = {{failed: false}};
  static getDerivedStateFromError() {{ return {{failed: true}}; }}
  componentDidCatch(error: any) {{ console.error('FILM_SCENE_FAILED ' + this.props.scene.id + ': ' + String(error && error.message || error)); }}
  render() {{ return this.state.failed ? <SafeScene scene={{this.props.scene}} /> : this.props.children; }}
}}

function brandRules(brand: any): string {{
  const fx = (brand && brand.effects) || {{}};
  const rules: string[] = [];
  if (fx.gradients === false) {{
    // no gradients, glows or blur: CSS filters (a rule also overrides SVG filter attributes), backdrop blur and blend modes go too
    rules.push('[data-film-scene] * {{ background-image: none !important; filter: none !important; backdrop-filter: none !important; mix-blend-mode: normal !important; }}');
  }}
  if (fx.shadows === 'none') rules.push('[data-film-scene] * {{ box-shadow: none !important; text-shadow: none !important; }}');
  if (fx.shadows === 'dialogs') rules.push('[data-film-scene] *:not([data-film-dialog]) {{ box-shadow: none !important; text-shadow: none !important; }}');
  if (fx.label_case === 'sentence') rules.push('[data-film-scene] * {{ text-transform: none !important; }}');
  return rules.join('\\n');
}}

export default function Film(props: FilmProps) {{
  const list = props.scenes;
  return (
    <AbsoluteFill style={{{{background: (props.brand && props.brand.background) || '#ffffff'}}}}>
      <BrandFonts assets={{props.assets}} fonts={{(props.brand || {{}}).fonts}} />
      <style>{{brandRules(props.brand)}}</style>
      <ShellCaptionsProvider value={{!!(props.captions && props.captions.length)}}>
      {{list.map((scene: any, i: number) => {{
        const entry = SCENES[scene.id];
        const Scene = entry ? entry.C : null;
        const prev: any = i > 0 ? list[i - 1] : null;
        const out = i < list.length - 1 ? live(scene.into) : null;
        const enter = prev ? live(prev.into) : null;
        const look = sceneBrand(props.brand || {{}}, props.style, scene.act);  // the ground and palette this scene is drawn with
        return (
          <Sequence key={{scene.id}} from={{scene.from}} durationInFrames={{scene.frames + (out ? out.frames : 0)}}>
            <SceneProvider value={{{{id: scene.id, from: scene.from, frames: scene.frames, enter: enter ? enter.frames : 0}}}}>
              <Exit handover={{out}} frames={{scene.frames}} box={{entry ? entry.box : null}}>
                <Enter handover={{enter}} box={{prev && SCENES[prev.id] ? SCENES[prev.id].box : null}}>
                  <BrandProvider value={{look.brand}}><StyleProvider value={{look.style}}><ShellGroundProvider value={{true}}>
                  <AbsoluteFill data-film-scene="">
                    <AbsoluteFill style={{{{background: look.brand.background || '#ffffff'}}}} />
                    <Guard scene={{scene}}>{{Scene ? <Scene scene={{scene}} film={{props}} /> : <SafeScene scene={{scene}} />}}</Guard>
                  </AbsoluteFill>
                  </ShellGroundProvider></StyleProvider></BrandProvider>
                </Enter>
              </Exit>
            </SceneProvider>
          </Sequence>
        );
      }})}}
      </ShellCaptionsProvider>
      {{props.captions && props.captions.length ? <FilmCaptions lines={{props.captions}} /> : null}}
    </AbsoluteFill>
  );
}}
"""


_STRINGS = re.compile(r"""'([^'\n]{2,200})'|"([^"\n]{2,200})"|`([^`]{2,400})`|>\s*([^<>{}\n]{2,200}?)\s*<""")


def design_problems(code: str, effects: dict | None) -> list[str]:
    """Code that breaks the design system's effect rules (design system `effects`); [] when it follows them."""
    fx = effects or {}
    out = []
    if fx.get("gradients") is False and re.search(r"(linear|radial|conic)-gradient\(", code):
        out.append("The design system allows no gradients: use its flat colours (the kit's pieces already follow this).")
    if fx.get("label_case") == "sentence" and (re.search(r"textTransform:\s*['\"]uppercase", code) or re.search(r"letterSpacing:\s*['\"]0?\.(0[5-9]|[1-9])", code)):
        out.append("The design system forbids all-caps and letter-spaced labels: sentence case, normal spacing.")
    if fx.get("accent") == "brand-only" and re.search(r"\.accent\b", code):
        out.append("The design system keeps the accent colour for the logo and brand fields: use the primary or neutrals in the film.")
    if fx.get("shadows") == "none" and re.search(r"boxShadow:[^,}]*?\b\d+(?:px)?\s+-?\d+px\s+[1-9]\d*px", code):
        out.append("The design system allows no shadows: use its 1px dividers.")
    return out


def screen_text_problems(code: str) -> list[str]:
    """Brand problems (banned words, wrong product names) in the text a film file puts on screen."""
    from app.services.content_rules import copy_problems

    texts = [next(g for g in m.groups() if g) for m in _STRINGS.finditer(code)]
    texts = [t for t in texts if re.search(r"[A-Za-z]{3}", t) and " " in t.strip() or t[:1].isupper()]
    return [f"On-screen text: {p}" for p in copy_problems({"text": texts})]


def _culprits(error: str, ids: list[str], props: dict | None = None) -> set[str]:
    """Which files a build or runtime error points at: scene ids and/or 'shared' (a failed frame names its scene)."""
    found = {m for m in re.findall(r"scene-([a-z0-9-]+)\.tsx", error) if m in ids}
    for frame in re.findall(r"FILM_FRAME_FAILED (\d+)", error):
        found |= {s["id"] for s in (props or {}).get("scenes", []) if s["from"] <= int(frame) < s["from"] + s["frames"]}
    if "shared.tsx" in error:
        found.add("shared")
    return found


SCREEN_PROMPT = """You read product screenshots for animators who will rebuild each screen as live UI. For every
attached screenshot (named by its id), write down exactly what it shows, top to bottom, left to right: the window or
page title, navigation, every section, label, field and its value or placeholder, button, toggle and its state, list
row, table header and row, badge or status chip and its colour, and any numbers. Copy text exactly as written. Do not
describe anything that is not visible. Return JSON {"screens": [{"id": "<screenshot id>", "title": "...",
"regions": [{"kind": "nav|header|form|list|table|chat|card|button|toggle|badge|text", "label": "...", "items": [...]}]}]}."""


def _screen_extracts(script: dict, film: Path, ids: list[str] | None = None) -> dict[str, dict]:
    """One vision call per film (and one more per screen captured later): each used screenshot's exact labels, fields
    and values. Cached per screen id in film/screens.json."""
    from app.clients.llm import chat_json

    cache = film / "screens.json"
    try:
        known = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    wanted = sorted(set(ids if ids is not None else {sid for s in script["scenes"] for sid in s.get("screens") or []}))
    todo = [sid for sid in wanted if sid not in known and screen_file(sid)]
    blocks = [b for b in (_image_block(screen_file(sid), f"screenshot {sid}") for sid in todo) if b]
    if blocks:
        raw = chat_json(SURFACE, SCREEN_PROMPT, {"ids": todo}, max_chars=8000, timeout=600, reasoning_effort=EFFORT, images=blocks) or {}
        known.update({str(x.get("id")): x for x in raw.get("screens") or [] if isinstance(x, dict) and str(x.get("id")) in todo})
        film.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(known, indent=1), encoding="utf-8")
    return {sid: known[sid] for sid in wanted if sid in known}


SAFE = 0.06            # safe margin, share of the frame
MIN_FONT = 32          # px at 1080p
BLANK_STD = 4.0        # greyscale std (0-255) at 192x108 under which a frame is blank
MAX_BLANK = 6          # frames
MOVING_TEXT_PX = 6     # text that moved more than this between two samples (5 frames) is travelling: it may cross the margins
CAPTION_SLACK = 3      # frames a caption word may be off the voice
CHECK_STEP = 5         # check renders sample every 5th frame
BARE_STD = 14.0        # a frame this flat (greyscale std at 192x108) is a bare ground: no hand-over passes through one
BARE_WINDOW = 10       # frames either side of a cut where a bare ground is a dip, not a design
READ_SECONDS = (0.3, 0.6)  # statements need 0.3 s a word plus 0.6 s on screen to be read
READ_MIN_FONT = 48         # statements are caption size and up; smaller UI text in a rebuilt screen may pass with the camera
NOT_READ = ("Caption", "CaptionPlate", "Field", "Typed", "Counter", "Chat")  # timed to the voice or changing as it types


def _auto_checks(work: Path, props: dict, only: set[str]) -> dict[str, list[str]]:
    """Code checks on a check render, before any model call: text placement (safe area, font size, covered), blank
    frames, long holds and caption sync. Returns mistake points per scene, each naming the exact frame and box."""
    import numpy as np
    from PIL import Image

    scenes = [s for s in props["scenes"] if s["id"] in only]
    frames = sorted({f for s in scenes for f in range(s["from"], s["from"] + s["frames"], CHECK_STEP)})
    check = work / "check"
    shutil.rmtree(check, ignore_errors=True)
    _render(work, "check", frames, timeout=1800)
    try:
        records = json.loads((check / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        records = []
    W, H = props["width"], props["height"]
    out: dict[str, list[str]] = {}

    def add(sid: str, text: str) -> None:
        if sid in only and len(out.setdefault(sid, [])) < 12:
            out[sid].append(text)

    def when(scene: dict, f: int) -> str:
        return f"frame {f - scene['from']} ({(f - scene['from']) / FPS:.1f} s into the scene)"

    by_id = {s["id"]: s for s in scenes}
    texts = [r for r in records if r.get("kind") == "text"]
    opaque = [r for r in records if r.get("kind") == "opaque"]
    # where each text was at each sampled frame: text travelling with the camera may cross the margins, text at rest may not
    at: dict[tuple, dict[int, tuple[float, float]]] = {}
    for r in texts:
        at.setdefault((r.get("scene"), r.get("id")), {})[int(r.get("frame") or 0)] = (float(r.get("x") or 0), float(r.get("y") or 0))

    def travelling(r: dict) -> bool:
        seen = at.get((r.get("scene"), r.get("id")), {})
        f, here = int(r.get("frame") or 0), (float(r.get("x") or 0), float(r.get("y") or 0))
        near = [seen[g] for g in (f - CHECK_STEP, f + CHECK_STEP) if g in seen]
        return any(abs(here[0] - q[0]) + abs(here[1] - q[1]) > MOVING_TEXT_PX for q in near)

    for r in texts:
        scene = by_id.get(r.get("scene"))
        if not scene:
            continue
        x, y, w, h = (float(r.get(k) or 0) for k in ("x", "y", "w", "h"))
        box = f"'{str(r.get('text') or '')[:40]}' (box x={x:.0f} y={y:.0f} w={w:.0f} h={h:.0f})"
        if (x < SAFE * W - 1 or y < SAFE * H - 1 or x + w > (1 - SAFE) * W + 1 or y + h > (1 - SAFE) * H + 1) and not travelling(r):
            add(scene["id"], f"{when(scene, r['frame'])}: text {box} is outside the 6% safe area.")
        if float(r.get("fontSize") or 99) < MIN_FONT - 0.5:
            add(scene["id"], f"{when(scene, r['frame'])}: text {box} is set at {float(r['fontSize']):.0f} px; nothing below {MIN_FONT} px.")
        for o in opaque:
            if o.get("frame") == r.get("frame") and float(o.get("order") or 0) > float(r.get("order") or 0):
                ox, oy, ow, oh = (float(o.get(k) or 0) for k in ("x", "y", "w", "h"))
                inter = max(0, min(x + w, ox + ow) - max(x, ox)) * max(0, min(y + h, oy + oh) - max(y, oy))
                if w * h and inter / (w * h) > 0.3:
                    add(scene["id"], f"{when(scene, r['frame'])}: text {box} is covered by '{o.get('id')}'.")
                    break
    # text that leaves before it can be read (3 words or more)
    seen: dict[tuple[str, str], list] = {}
    for r in texts:
        if str(r.get("id") or "").split(":")[0] in NOT_READ or r.get("scene") not in by_id or float(r.get("fontSize") or 0) < READ_MIN_FONT - 0.5:
            continue
        key = (r["scene"], str(r.get("id")))
        first, last, text, rested = seen.get(key, [r["frame"], r["frame"], "", False])
        seen[key] = [min(first, r["frame"]), max(last, r["frame"]), max(text, str(r.get("text") or ""), key=len), rested or not travelling(r)]
    for (sid, _), (first, last, text, rested) in seen.items():
        words = len(text.split())
        need = (READ_SECONDS[0] * words + READ_SECONDS[1]) * FPS
        # text that only passes through with the camera is not a statement to read
        if words >= 3 and rested and last - first + CHECK_STEP < need:
            add(sid, f"{when(by_id[sid], first)}: '{text[:40]}' is on screen for {(last - first + CHECK_STEP) / FPS:.1f} s; "
                     f"{words} words need {need / FPS:.1f} s to be read.")
    # blank frames and long holds, from the small check frames
    images = {}
    for f in frames:
        path = check / f"frame-{f}.png"
        if path.is_file():
            images[f] = np.asarray(Image.open(path).convert("L").resize((192, 108) if W >= H else (108, 192)), dtype=np.float32)
    band = int(next(iter(images.values())).shape[0] * 0.17) if images else 0  # below the caption band

    for i, scene in enumerate(scenes):
        fs = [f for f in frames if scene["from"] <= f < scene["from"] + scene["frames"] and f in images]
        if scene["from"] == 0 and 0 in images and images[0].std() < BLANK_STD:
            add(scene["id"], "frame 0: the first frame is empty, and it is the film's thumbnail: open on a striking image and the hook's words.")
        # a hand-over that passes through a bare ground (a fade to nothing) instead of a designed transition
        # (a colour wipe is a flat brand panel by design: its frames are the transition, not a bare ground). The
        # neighbour is the row before in the film, not the one before among the scenes checked this round.
        order = [s["id"] for s in props["scenes"]]
        k = order.index(scene["id"])
        prev = props["scenes"][k - 1] if k > 0 else None
        if prev and (prev.get("into") or {}).get("kind") != "colour-wipe":
            near = [f for f in sorted(images) if abs(f - scene["from"]) <= BARE_WINDOW and images[f][band:].std() < BARE_STD]
            if near:
                f = near[0]
                owner = scene if f >= scene["from"] else prev
                add(owner["id"], f"{when(owner, f)}: the hand-over between '{prev['id']}' and '{scene['id']}' passes through a bare frame: "
                                 "carry an element across the cut (it grows into the next shot, the camera dives through it) or cut on the beat.")
        run = 0
        for f in fs:
            run = run + 1 if images[f].std() < BLANK_STD else 0
            if run * CHECK_STEP > MAX_BLANK:
                add(scene["id"], f"{when(scene, f)}: the frame is empty for more than {MAX_BLANK} frames.")
                break
    # caption sync: caption word frames against the voice's word frames
    captions = {}
    for r in records:
        if r.get("kind") == "caption" and r.get("scene") in by_id:
            captions.setdefault(r["scene"], {}).update({(w.get("text"), i): w.get("frame") for i, w in enumerate(r.get("words") or [])})
    for scene in scenes:
        narrated = [w for w in scene.get("words") or [] if any(l["speaker"] == "narrator" for l in (scene.get("lines") or [])[w.get("line", 0):w.get("line", 0) + 1])]
        if not narrated:
            continue
        shown = captions.get(scene["id"])
        if not shown:
            add(scene["id"], "The narration has no caption: the film shell draws every narrator line, line by line with the voice.")
            continue
        for i, w in enumerate(narrated):
            got = shown.get((w["text"], i))
            if got is not None and abs(got - (scene["from"] + w["from"])) > CAPTION_SLACK:
                add(scene["id"], f"Caption word '{w['text']}' appears at frame {got - scene['from']}, the voice says it at {w['from']}: keep within {CAPTION_SLACK} frames.")
                break
    return out


def events_from_check(work: Path) -> list[dict]:
    """Click and key events the kit reported in the last check render (absolute frames), for sound placement."""
    try:
        records = json.loads((work / "check" / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    seen, out = set(), []
    for r in records:
        if r.get("kind") == "events":
            for e in r.get("events") or []:
                key = (e.get("type"), e.get("frame"), e.get("from"))
                if key not in seen:
                    seen.add(key)
                    out.append(e)
    return out


def _animate(script: dict, props: dict, work: Path, set_step, *, fix: dict[str, list[str]] | None = None) -> dict:
    """Stages 3 and 4: write the shared visual system, then every scene (in parallel); build; audit; send only the
    failing scenes back with their mistake points. Returns the audit record."""
    from app.clients.llm import chat_json
    from app.context import ContextThreadPoolExecutor

    film = work / "film"
    film.mkdir(parents=True, exist_ok=True)
    (film / "props.json").write_text(json.dumps(props), encoding="utf-8")
    ids = [s["id"] for s in props["scenes"]]
    width, height = props["width"], props["height"]
    fmt = {"width": width, "height": height, "fps": FPS, "imports": ", ".join(sorted(IMPORTS)), "min_text": MIN_FONT}
    rows = {s["id"]: s for s in script["scenes"]}
    from app.services.content_rules import brand_lines

    kit = filter_kit(kit_catalog(), (props.get("brand") or {}).get("effects"))
    style_id = script.get("style") or "custom"
    context = {"title": script.get("title"), "look": script.get("look"), "tempo": props.get("bpm"), "design_system": design_brief(),
               "palette": props["brand"], "brand": brand_lines(), "assets": props["assets"], "kit": kit,
               "style": next((st for st in kit.get("styles") or [] if st.get("id") == style_id),
                             {"id": style_id, "recipe": "The film's own look (see `look`): build it from the design system and any kit pieces."}),
               "motion": next((m for m in kit.get("motion") or [] if m.get("id") == script.get("motion")), {"id": script.get("motion") or "", "about": "the film's own motion feel"})}
    transcript = [{k: r.get(k) for k in ("id", "act", "start", "end", "visual", "on_screen", "audio", "screens", "cast", "logo", "caption_highlight", "camera", "into")}
                  for r in script["scenes"]]
    following = {a["id"]: b for a, b in zip(transcript, transcript[1:])}
    preceding = {b["id"]: a for a, b in zip(transcript, transcript[1:])}
    entering = {b["id"]: a.get("into") for a, b in zip(props["scenes"], props["scenes"][1:])}
    extracts = _screen_extracts(script, film)
    staging = threading.Lock()  # scene writers run in parallel; captures they ask for update shared props
    code: dict[str, str] = {}

    def ask(system: str, request: dict, kind: str, images: list | None = None, on_capture=None) -> str:
        """One writing call, with refused code sent back to the same writer. A scene writer may answer with a capture
        request instead of code (once): `on_capture` fulfils it and returns the next request and images."""
        text, problems = "", []
        for _ in range(CODE_REPAIRS + 1):
            ask_ = {**request, **({"previous_code": text, "problems": problems} if problems else {})}
            raw = chat_json(SURFACE, system, ask_, max_chars=len(json.dumps(ask_)) + 4000, timeout=900, reasoning_effort=EFFORT, images=images or None)
            if on_capture and isinstance(raw, dict) and raw.get("capture") and not raw.get("code"):
                request, images = on_capture([str(x) for x in raw["capture"]][:2])
                on_capture = None
                raw = chat_json(SURFACE, system, request, max_chars=len(json.dumps(request)) + 4000, timeout=900, reasoning_effort=EFFORT, images=images or None)
            text = str((raw or {}).get("code") or "")
            # the security rail only (allowed imports, no network or dynamic code): brand effects are enforced by the
            # film shell's stylesheet, and invented screen text is for the reviews (and, next, scene specs) to stop
            problems = check_code(text, kind=kind, shown=shown_urls(extracts))
            if not problems:
                return text
        raise RuntimeError("The film code was refused: " + " ".join(problems)[:600])

    def write_shared(problems: list[str] | None = None) -> None:
        set_step("animate", {"status": "running", "detail": "Fixing the film's visual system" if problems else "Designing the film's visual system"})
        request = {**context, "transcript": transcript, **({"previous_code": code.get("shared", ""), "problems": problems} if problems else {})}
        code["shared"] = ask(SHARED_PROMPT.format(**fmt), request, "shared")
        (film / "shared.tsx").write_text(code["shared"], encoding="utf-8")

    def write_scene(sid: str, problems: list[str] | None = None, strip: Path | None = None) -> tuple[str, str]:
        scene = next(s for s in props["scenes"] if s["id"] == sid)
        shots = rows[sid].get("screens") or []
        before, after = preceding.get(sid), following.get(sid)
        request = {**context, "assets": scene_assets(props["assets"], rows[sid]), "transcript": transcript, "row": rows[sid], "previous_row": before, "next_row": after, "scene": scene,
                   "enter": entering.get(sid), "shared_code": code["shared"],
                   "screens": [extracts.get(x) or {"id": x} for x in shots],
                   **({"previous_code": code.get(sid, ""), "problems": problems,
                       # a fix sees its neighbours' code, so the hand-overs on both sides stay designed
                       "neighbour_code": {k: code[r["id"]] for k, r in (("previous", before), ("next", after)) if r and r["id"] in code}} if problems else {})}
        images = [b for b in (_image_block(screen_file(x), f"screenshot {x}") for x in shots if screen_file(x)) if b]
        images += [b for b in [_image_block(strip, f"strip_{sid}")] if b] if strip else []

        def on_capture(requests: list[str]):
            """The writer needs a screen no screenshot shows: capture it from the product, stage it, read it, ask again."""
            from app.services import film_capture

            got, missed = film_capture.capture(requests, film / "captures", context=f"{script.get('title') or ''}. {rows[sid].get('visual') or ''}")
            with staging:
                for item in got:
                    asset = stage_screen(item["id"], work / "media")
                    if asset and asset["name"] not in {a["name"] for a in props["assets"]}:
                        props["assets"].append(asset)
                rows[sid]["screens"] = list(dict.fromkeys((rows[sid].get("screens") or []) + [x["id"] for x in got]))[:4]
                (film / "props.json").write_text(json.dumps(props), encoding="utf-8")
                extracts.update(_screen_extracts(script, film, [x["id"] for x in got]))
            now = rows[sid]["screens"]
            note = ([f"Captured from the product for you: {', '.join(x['id'] for x in got)}."] if got else []) + \
                   [f"{m}. Build the row with the screenshots you have; do not draw a screen from imagination." for m in missed]
            again = {**request, "row": rows[sid], "screens": [extracts.get(x) or {"id": x} for x in now], "assets": scene_assets(props["assets"], rows[sid]), "capture_result": note}
            pics = [b for b in (_image_block(screen_file(x), f"screenshot {x}") for x in now if screen_file(x)) if b]
            return again, pics
        return sid, ask(SCENE_PROMPT.format(**fmt), request, "scene", images, on_capture=on_capture)

    def write_scenes(jobs: dict[str, list[str] | None], strips: dict[str, Path] | None = None) -> None:
        if not jobs:  # nothing of this plan to write (errors only in files the plan does not use)
            return
        set_step("animate", {"status": "running", "detail": f"{'Fixing' if any(jobs.values()) else 'Animating'} {len(jobs)} scene{'s' if len(jobs) != 1 else ''}"})
        with ContextThreadPoolExecutor(max_workers=min(SCENE_WRITERS, len(jobs)), thread_name_prefix="film-scene") as pool:
            for sid, text in pool.map(lambda j: write_scene(j, jobs[j], (strips or {}).get(j)), list(jobs)):
                code[sid] = text
                (film / f"scene-{sid}.tsx").write_text(text, encoding="utf-8")

    def build(only: set[str]) -> None:
        """Type-check, then render the strips of `only`; errors go back only to the files that caused them."""
        for attempt in range(BUILD_REPAIRS + 1):
            errors = typecheck(film)
            if errors and attempt < BUILD_REPAIRS:
                if "shared" in errors:
                    write_shared(["TypeScript: " + e for e in errors.pop("shared")][:12])
                if errors:
                    write_scenes({sid: ["TypeScript: " + e for e in errs][:12] for sid, errs in errors.items() if sid in ids})
                continue
            for f in strip_frames(props, only):
                (work / "stills" / f"frame-{f}.png").unlink(missing_ok=True)
            try:
                set_step("animate", {"status": "running", "detail": "Rendering stills to audit"})
                _render(work, "stills", strip_frames(props, only), timeout=900)
                return
            except RenderFailed as exc:
                if attempt == BUILD_REPAIRS:
                    raise RuntimeError(f"The film did not build: {exc}"[:800]) from exc
                bad = _culprits(str(exc), ids, props) or set(only)
                error = [f"The film did not build or render: {exc}"[:3000]]
                if "shared" in bad:
                    write_shared(error)
                scenes = {sid: error for sid in bad if sid != "shared"}
                if scenes:
                    write_scenes(scenes)

    (film / "Film.tsx").write_text(_film_shell(ids), encoding="utf-8")
    for old in film.glob("scene-*.tsx"):  # a re-plan's new shots: the previous plan's scenes would fail the type-check
        if old.stem[len("scene-"):] not in ids:
            old.unlink(missing_ok=True)
    if fix:  # a film-level craft failure: only the named scenes are animated again, the rest of the code stays
        code.update({"shared": (film / "shared.tsx").read_text(encoding="utf-8"),
                     **{sid: (film / f"scene-{sid}.tsx").read_text(encoding="utf-8") for sid in ids if (film / f"scene-{sid}.tsx").is_file()}})
        write_scenes({sid: problems for sid, problems in fix.items() if sid in ids})
        pending = {sid for sid in fix if sid in ids}
    else:
        write_shared()
        write_scenes({sid: None for sid in ids})
        pending = set(ids)
    history = []
    for round_ in range(1, AUDIT_ROUNDS + 1):
        build(pending)
        automatic: dict[str, list[str]] = {}  # per-scene code checks are retired: the scene-strip review judges each scene
        model_audit = bool(getattr(settings, "film_model_audit", True))
        strips = _strips(work, props, pending) if model_audit else {}
        if model_audit:
            set_step("audit", {"status": "running", "detail": f"Auditing {len(pending)} scene{'s' if len(pending) != 1 else ''} (round {round_})"})
        judged = (pending - set(automatic)) if model_audit else set()  # code-check failures go straight back, without a model call
        images = []
        ordered = [sid for sid in ids if sid in strips and sid in judged]
        for i in range(0, len(ordered), 4 if width >= height else 2):
            group = ordered[i:i + (4 if width >= height else 2)]
            if group:
                sheet = contact_sheet([strips[sid] for sid in group], work / "stills" / f"audit-{round_}-{i}.jpg", columns=1, width=1800)
                block = _image_block(sheet, f"audit_{i}") if sheet else None
                if block:
                    images.append(block)
        verdict = (chat_json(SURFACE, AUDIT_PROMPT, {"rows": [r for r in transcript if r["id"] in judged], "design_system": context["design_system"],
                                                    "look": script.get("look")},
                            max_chars=60_000, timeout=900, reasoning_effort=EFFORT, images=images or None) or {}) if judged else {}
        failing = {str(s.get("id")): [str(p) for p in s.get("problems") or []] for s in verdict.get("scenes") or []
                   if isinstance(s, dict) and s.get("ok") is False and str(s.get("id")) in judged}
        for sid, points in automatic.items():
            failing[sid] = points + failing.get(sid, [])
        shared_problems = [str(p) for p in verdict.get("shared") or []]
        history.append({"round": round_, "audited": sorted(pending), "automatic": automatic, "failing": failing, "shared": shared_problems})
        (film / f"audit-{round_}.json").write_text(json.dumps(history[-1], indent=2), encoding="utf-8")
        if not failing and not shared_problems:
            return {"passed": True, "rounds": history}
        if round_ == AUDIT_ROUNDS:
            break
        if shared_problems:
            write_shared(shared_problems)
            pending = set(ids)  # the visual system changed: every scene is audited again
        else:
            pending = set(failing)
        if failing:
            write_scenes({sid: failing[sid] for sid in failing}, strips)
    build(set(ids))  # the final code builds before the full render
    return {"passed": False, "rounds": history}


# --- render, sound, outputs -----------------------------------------------------------------------------------

def _music_source(content: dict) -> tuple[dict | None, int | None]:
    """The library track the transcript chose (its manifest entry) and its bpm; (None, None) when there is none."""
    from app.services import film_music

    chosen = film_music.track(str((content.get("music") or {}).get("track") or ""))
    if chosen is None or film_music.file_of(chosen) is None:
        return None, None
    return chosen, int(round(float(chosen.get("bpm") or 0))) or None


TAP_GROUPS = {"click", "tick", "typing"}      # sounds of a press or a keystroke: they land on the kit's click/key events
START_GROUPS = {"typing", "drone"}            # loops and beds start on their moment instead of peaking on it


def _sound(content: dict, scenes: list[dict], props: dict, work: Path, raw: Path, final: Path, chosen: dict | None,
           voice_starts: dict[str, int] | None = None) -> dict:
    """The mix: the library track cut to the film with its cues (drop, riser, hit), narration and character dialogue
    (the music ducks deeper under dialogue), and each row's sounds: a different variant for each repeat, clicks and
    keystrokes on the frames the animation reports, everything else on the nearest picture change. Mastered to
    -14 LUFS with a real loudness range."""
    from app.services import film_music, film_sound

    fps = props["fps"]
    seconds = props["durationInFrames"] / fps
    starts = {s["id"]: s["from"] for s in props["scenes"]}
    cache = work.parent.parent / "sound-cache" if work.parent.parent.name else work / "sound-cache"
    notes: list[str] = []
    music = content.get("music") or {}
    music_track = None
    if chosen:
        music_track = (film_music.fit(chosen, seconds, work / "music.wav"), 0.0, float(music.get("volume") or 0.5))
    elif music:
        notes.append(f"Music: track {music.get('track')!r} is not in the library; the film has no music.")
    cues = [{"type": c["type"], "at": starts[c["row"]] / fps + float(c.get("at") or 0)} for c in content.get("music_cues") or [] if c.get("row") in starts]
    cues += [{"type": c["type"], "at": float(c["seconds"])} for c in content.get("cue_seconds") or []]  # the story's drop and reveal hit
    if music_track and cues:  # hits and drops land on the music's own onsets (librosa), not just on the clock
        cues = film_sound.snap_cues(cues, film_sound.beat_times(music_track[0], bpm=(chosen or {}).get("bpm")).get("onsets") or [])
    events = film_sound.picture_events(raw, fps)
    taps = _tap_events(work, props)
    groups = {item["id"]: item.get("group") or item["id"] for item in film_sound.library()}
    used: dict[str, int] = {}
    fx = []
    rows = {s["id"]: s for s in content["scenes"]}
    for placed in props["scenes"]:
        for item in placed.get("sfx") or []:
            cue = (rows.get(placed["id"], {}).get("sfx") or [])[item.get("cue", 0)]
            path, group = None, ""
            try:
                if cue.get("sound"):
                    group = groups.get(cue["sound"], cue["sound"])
                    path = film_sound.variant(cue["sound"], used.get(cue["sound"], 0))
                    used[cue["sound"]] = used.get(cue["sound"], 0) + 1
                elif cue.get("generate"):
                    path = film_sound.generate_sfx(cue["generate"], cue.get("length"), cache)
            except film_sound.SoundError as exc:
                notes.append(f"Sound '{cue.get('generate') or cue.get('sound')}': {exc}")
            if not path:
                continue
            target = placed["from"] + int(item["at"])
            kind = "key" if group == "typing" else "click"
            exact = film_sound.snap_to_events(target, taps.get(kind, [])) if group in TAP_GROUPS else None
            frame = exact if exact is not None else film_sound.snap(target, events)
            align = "start" if group in START_GROUPS else cue.get("align", "peak")
            # A hit or whoosh peaks on the frame; typing, drones and beds start on it.
            start = frame / fps - (film_sound.peak_offset(path) if align == "peak" else 0.0)
            fx.append((path, start, float(cue.get("volume") or 0.5), cue.get("length")))
    voice, dialogue = [], []
    placed_at = voice_starts or starts  # story films: takes are per act, placed by the act's own start
    for scene in scenes:
        for line in scene.get("lines") or []:
            take = Path(line["take"]) if line.get("take") else None
            if take and take.is_file() and scene["id"] in placed_at:
                (voice if (line.get("speaker") or "narrator") == "narrator" else dialogue).append((take, placed_at[scene["id"]] / fps + float(line["start"])))
    measured = film_sound.master(raw, final, seconds, voice=voice, dialogue=dialogue, music=music_track, music_cues=cues, sfx=fx, work=work)
    spoken = [(start, start + _take_seconds(path)) for path, start in voice + dialogue]
    return {**measured, "voice_over_music_db": film_sound.voice_over_music_db(final, spoken, seconds), "picture_events": len(events),
            "tap_events": {k: len(v) for k, v in taps.items()}, "notes": notes + list(measured.get("notes") or [])}


def _tap_events(work: Path, props: dict) -> dict[str, list[int]]:
    """The click and keystroke frames the kit reports, for every scene (one check frame per scene is enough: the kit
    reports each scene's whole schedule on any frame)."""
    try:
        _render(work, "check", sorted({s["from"] + 1 for s in props["scenes"] if s["frames"] > 1}), timeout=900)
    except RenderFailed:
        log.warning("the event check render failed; sounds snap to picture changes only")
        return {}
    out: dict[str, list[int]] = {}
    for e in events_from_check(work):
        if e.get("type") in ("click", "key") and isinstance(e.get("frame"), int):
            out.setdefault(e["type"], []).append(e["frame"])
    return {k: sorted(set(v)) for k, v in out.items()}


def _stamp(frame: int, *, srt: bool = False) -> str:
    ms = int(frame * 1000 / FPS)
    if srt:
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}"


def _srt(props: dict) -> str:
    """Captions: every spoken line (a character's name first; a non-English line shows its English subtitle)."""
    blocks = []
    for scene in props["scenes"]:
        for line in scene.get("lines") or []:
            text = line["subtitle"] if line.get("language", "en") != "en" and line.get("subtitle") else line["text"]
            who = f"{line['character']}: " if line.get("character") and line.get("speaker") != "narrator" else ""
            blocks.append(f"{len(blocks) + 1}\n{_stamp(scene['from'] + line['from'], srt=True)} --> {_stamp(scene['from'] + line['to'], srt=True)}\n{who}{text}\n")
    return "\n".join(blocks)


def transcript_markdown(content: dict, props: dict) -> str:
    """The final transcript with the film's real timestamps: Timestamp | Visual | Voiceover / Audio."""
    rows = {s["id"]: s for s in content["scenes"]}
    out = [f"# {content.get('title') or 'Launch film'}", ""]
    if content.get("decisions"):  # the director's own reasons, so a film can be traced back to its choices
        out += ["## Why this film", "", str(content["decisions"]).strip(), ""]
    out += ["| Timestamp | Visual | Voiceover / Audio |", "| --- | --- | --- |"]
    for scene in props["scenes"]:
        row = rows.get(scene["id"], {})
        audio = []
        for line in scene.get("lines") or []:
            if line["speaker"] == "narrator":
                audio.append(line["text"])
            else:
                said = f'{line["character"] or line["speaker"].title()}: "{line["text"]}"'
                audio.append(said + (f' ({line["subtitle"]})' if line.get("subtitle") and line.get("language") != "en" else ""))
        audio += [f"({c.get('note') or c.get('sound') or 'sound'})" for c in row.get("sfx") or []]
        visual = (row.get("visual") or "") + (f' On screen: {row["on_screen"]}' if row.get("on_screen") else "")
        cell = lambda text: text.replace("|", "\\|").replace("\n", " ")  # noqa: E731
        out.append(f"| {_stamp(scene['from'])}–{_stamp(scene['from'] + scene['frames'])} | {cell(visual)} | {cell(' '.join(audio))} |")
    clips = [a for a in props.get("assets") or [] if a.get("kind") == "video" and a.get("provider")]
    if clips:  # stock footage credits (not shown in the film; the licences ask for none, the marketer may want them)
        out += ["", "## Stock footage", ""] + [f"- {a['name']}: {a.get('author') or 'unknown'} on {str(a.get('provider')).title()}, {a.get('page_url') or ''} ({a.get('licence') or ''})" for a in clips]
    return "\n".join(out) + "\n"


# --- the film-level pass ---------------------------------------------------------------------------------------

FILM_ROUNDS = 2  # film-level loops: a transcript failure rewrites the transcript, a scene failure re-animates named scenes

FILM_PROMPT = """You check a finished launch film for failures before it is published. Attached: contact sheets of the
whole film at 2 frames per second, each frame labelled with its time, and sheets of 7 frames across every cut (6 frames
either side), so each transition can be judged. You also get the transcript (each row with its
real time range in the film, its act, visual, on-screen words, audio, screens and cast) and a speech-to-text transcript
of the final audio. Look for anything broken, in these checks:
1. overflow: text cut off, running out of its box or the frame, outside the safe margins, overlapping other text or
   UI, or too small to read.
2. sync: captions that do not match the spoken words or run ahead of or behind them; what is shown not matching what
   is being said at that moment; a character's line shown for the wrong person.
3. missing: something a row calls for is not on screen (a screen, a character, the logo, its on-screen words, the
   caption); blank or empty frames; a scene that ends before its action finishes.
4. wrong animation: glitches, jumps, flicker, elements popping in or out abruptly, half-finished or broken
   transitions (a flash, an empty frame, a jump across a cut), things in the wrong order, motion with no cause.
5. wrong content: product screens that do not match their screenshots (invented fields, labels or numbers), wrong
   product names, colours that are not the brand's; stock footage that breaks the brand's imagery rules, does not fit
   the market, or shows another company's logo or product; settings, access, permissions, admin or setup screens shown
   (a launch film shows outcomes, never a configuration tour); example numbers on screen without an "Example" label.
6. structure: the logo is missing at the reveal or the close, or the film breaks its people plan (`people`): with
   drawn characters, the character who carries act 2 does not come back in act 5; with footage, the payoff does not show
   what `payoff_return` says comes back (the event going well, the team, the outcome). Footage beats use different
   clips and people on purpose: a footage film needs no same person in act 2 and act 5. With none, no person is needed.
For every failure give the time, the scene ids involved, and a concrete fix point. A fix point never asks for a fade or
cross-fade (hand-overs are cuts, pushes, whips, masks, morphs and zoom-throughs) and never asks a scene for different
stock footage (footage is chosen before animation): say what the scene should do with what it has. Set `cause` to "scene" when the
animation is wrong (it is fixed by re-animating those scenes) or "transcript" when the plan itself cannot work (it is
fixed by rewriting the transcript). Do not judge taste or style; only failures.
Return JSON {"checks": [{"n": 1, "pass": true|false, "failures": [{"at": "00:12.5", "scenes": ["<scene id>"],
"cause": "scene"|"transcript", "fix": "..."}]}]}."""


class StoryRevision(ValueError):
    """The film-level check found a failure in the transcript itself: it is rewritten with these notes and the film rebuilt."""


def film_sheets(video: Path, out: Path, *, fps: int = 2, per_sheet: int = 16, cuts: list[int] | None = None) -> list[Path]:
    """Contact sheets of a film at `fps` frames per second, each frame labelled with its time; with `cuts` (frames),
    also sheets of 7 frames across every cut (6 frames either side), so transitions are seen."""
    from app.services.film_sound import _env
    from app.services.marketing_video import binary

    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    from app.services.marketing_video import probe

    # Remotion's minimal ffmpeg has no fps/select filters and no JPEG encoder: decode every frame small, keep `fps` a second.
    subprocess.run([binary("ffmpeg"), "-v", "error", "-i", str(video), "-vf", "scale=480:-2", str(out / "f%05d.png")],
                   check=True, capture_output=True, timeout=900, env=_env())
    every = sorted(out.glob("f*.png"))
    seconds = float((probe(video).get("format") or {}).get("duration") or 0) or len(every) / 30
    rate = len(every) / max(seconds, 0.1)
    frames = [every[min(len(every) - 1, int(round(k * rate / fps)))] for k in range(int(seconds * fps))]
    sheets = []
    for i in range(0, len(frames), per_sheet):
        group = frames[i:i + per_sheet]
        labels = [f"{(i + k) // fps // 60:02d}:{(i + k) / fps % 60:04.1f}" for k in range(len(group))]
        sheet = contact_sheet(group, out / f"sheet-{i // per_sheet + 1:02d}.jpg", columns=4, width=1920, labels=labels)
        if sheet:
            sheets.append(sheet)
    film_fps = rate
    pairs = []
    for c in cuts or []:
        pick = [min(len(every) - 1, max(0, int(round((c + d) * film_fps / FPS)))) for d in (-6, -4, -2, 0, 2, 4, 6)]
        pairs.append(([every[k] for k in pick], [f"cut {c / FPS:05.2f}s {d:+d}f" for d in (-6, -4, -2, 0, 2, 4, 6)]))
    for i in range(0, len(pairs), 2):
        group = pairs[i:i + 2]
        sheet = contact_sheet([f for g in group for f in g[0]], out / f"cuts-{i // 2 + 1:02d}.jpg", columns=7, width=1920,
                              labels=[lab for g in group for lab in g[1]])
        if sheet:
            sheets.append(sheet)
    return sheets


def transcribe(video: Path, work: Path) -> str | None:
    """Speech-to-text of the final audio (Cartesia batch STT, ink-whisper); None when no Cartesia key is set."""
    from app.clients.http import post
    from app.services.film_sound import _env
    from app.services.marketing_video import binary, voice_settings

    key = str(getattr(voice_settings(), "cartesia_api_key", "") or "").strip()
    if not key:
        return None
    wav = work / "master-16k.wav"
    subprocess.run([binary("ffmpeg"), "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                   check=True, capture_output=True, timeout=300, env=_env())
    try:
        with wav.open("rb") as fh:
            response = post("https://api.cartesia.ai/stt", headers={"Cartesia-Version": "2026-03-01", "Authorization": f"Bearer {key}"},
                            data={"model": "ink-whisper", "language": "en", "timestamp_granularities[]": "word"},
                            files={"file": ("master.wav", fh, "audio/wav")}, timeout=300)
        response.raise_for_status()
        return str((response.json() or {}).get("text") or "").strip()
    except Exception:
        log.exception("speech-to-text of the film master failed")
        return None


def film_pass(content: dict, props: dict, final: Path, work: Path) -> dict:
    """Check the whole film for failures: 2 fps sheets of the master and speech-to-text of its audio.
    Returns {"checks", "story": [notes], "craft": {scene: [notes]}, "passed"}."""
    from app.clients.llm import chat_json

    sheets = film_sheets(final, work / "film-pass", cuts=[s["from"] for s in props["scenes"][1:]])
    regular = [p for p in sheets if p.stem.startswith("sheet")][:12]
    across = [p for p in sheets if p.stem.startswith("cuts")][:12]
    blocks = [b for b in (_image_block(p, f"film {p.stem}") for p in regular + across) if b]
    spoken = transcribe(final, work)
    placed = {s["id"]: s for s in props["scenes"]}
    rows = [{**{k: r.get(k) for k in ("id", "act", "visual", "on_screen", "audio", "screens", "cast", "logo")},
             "time": f"{_stamp(placed[r['id']]['from'])}-{_stamp(placed[r['id']]['from'] + placed[r['id']]['frames'])}" if r["id"] in placed else ""}
            for r in content["scenes"]]
    story = content.get("story") or {}
    people = {"people": story.get("people") or ("characters" if content.get("characters") else "none"),
              "payoff_return": story.get("payoff_return") or "", "characters": [c.get("id") for c in content.get("characters") or []]}
    verdict = chat_json(SURFACE, FILM_PROMPT, {"transcript": rows, **people, "speech_to_text": spoken or "(not available)"},
                        max_chars=80_000, timeout=900, reasoning_effort=EFFORT, images=blocks or None) or {}
    checks = [c for c in verdict.get("checks") or [] if isinstance(c, dict)]
    ids = {r["id"] for r in content["scenes"]}
    story: list[str] = []
    craft: dict[str, list[str]] = {}
    for c in checks:
        if c.get("pass") is not False:
            continue
        for f in c.get("failures") or []:
            if not isinstance(f, dict):
                continue
            note = f"Film check {c.get('n')} at {f.get('at')}: {f.get('fix')}"
            scenes = [x for x in f.get("scenes") or [] if x in ids]
            if f.get("cause") == "transcript" or not scenes:
                story.append(note)
            else:
                for sid in scenes:
                    craft.setdefault(sid, []).append(note)
    return {"checks": checks, "story": story, "craft": craft, "passed": not story and not craft, "speech_to_text": spoken}


def fulfil_captures(content: dict, work: Path) -> list[str]:
    """Capture the product screens transcript rows ask for (`capture`) and add them to those rows' screens.
    Returns notes on what could not be captured."""
    from app.services import film_capture

    notes = []
    for scene in content["scenes"]:
        requests = scene.get("capture") or []
        if not requests:
            continue
        shots, missed = film_capture.capture(requests, work / "film" / "captures", context=f"{content.get('title') or ''}. {scene.get('visual') or ''}")
        scene["screens"] = list(dict.fromkeys((scene.get("screens") or []) + [x["id"] for x in shots]))[:4]
        notes += [f"Row {scene['id']}: {m}" for m in missed]
    return notes


def route(verdict: dict, *, story_round: int, film_round: int):
    """What a film-level verdict leads to: ("done", None); ("story", notes) to rewrite the transcript and rebuild the
    film (at most FILM_ROUNDS times per film); ("craft", {scene: notes}) to re-animate only those scenes. The last
    round's findings are only recorded: whatever it would rebuild would reach the master without a review."""
    if verdict.get("passed") or film_round >= FILM_ROUNDS:
        return "done", None
    if verdict.get("story") and story_round < FILM_ROUNDS:
        return "story", "The finished film failed checks that the transcript has to fix; rewrite it: " + " ".join(verdict["story"])[:1800]
    if verdict.get("craft") and film_round < FILM_ROUNDS:
        return "craft", verdict["craft"]
    return "done", None


def write_shots(content: dict, timing: dict, aspect: str, *, notes: str = "", trace: Path | None = None) -> dict:
    """Stage 3a, the shots (film_script.py): a call with the real word timings, the beat grid, the story's reveal, end
    card and people, the screenshots (images attached; outcome screens marked), the design system with its brand book,
    the kit's styles and motion (filtered to what the design system allows), the sound library and footage availability.
    Returns the validated shot list; structure problems get one regeneration with the errors."""
    from app.clients.llm import chat_json
    from app.services import film_script as fsc
    from app.services.content_rules import rules_text
    from app.services.film_sound import library

    profile = _profile()
    story = content["story"]
    shots_in = screenshots({"id": content.get("feature_id")}) if content.get("feature_id") else []
    shots_in = shots_in or content.get("screenshots") or []
    known = {s["id"] for s in shots_in}
    sounds = library()
    footage = _stock_footage()
    kit = kit_for_director(kit_catalog(), effects=(design_brief().get("effects") or {}))
    payload = {
        "timing": {"acts": [{"id": a["id"], "start": round(a["start"], 2), "end": round(a["end"], 2),
                             "lines": [{"speaker": ln.get("speaker"), "text": ln.get("text")} for ln in a["lines"]]} for a in timing["acts"]],
                   "words": [{"index": w["index"], "text": w["text"], "at": round(w["start"], 2), "act": w["act"]} for w in timing["words"]],
                   "end_card_at": round(timing["speech_end"] + 0.2, 2), "seconds": round(timing["seconds"], 2)},
        "beats": {"bpm": timing["bpm"], "beat_seconds": round(timing["beat"], 3), "downbeat_every": 4},
        "story": {k: story.get(k) for k in ("reveal", "end_card", "people", "people_reason", "stakes_person", "payoff_person", "payoff_return", "characters", "decisions")},
        "screenshots": [{"id": x["id"], "caption": x.get("caption", ""), "outcome": bool(x.get("outcome")),
                         "illustrative": bool(x.get("illustrative")) or str(x.get("caption", "")).startswith("Illustrative outcome")} for x in shots_in],
        "design_system": {**design_brief(), "logo": logo_parts()}, "animation_kit": kit, "sound_library": sounds,
        "stock_footage": footage, "market": __import__("app.services.market", fromlist=["current"]).current().prompt_facts(),
        "format": {"aspect": aspect, "width": CANVAS[aspect][0], "height": CANVAS[aspect][1]},
        "schema": fsc.shots_schema(fsc.style_choices(kit_catalog(), design_brief().get("effects") or {})),
    }
    spec = fsc.FILM_SPEC
    system = rules_text(profile) + fsc.SHOTS_PROMPT.format(onwords=spec["on_screen_words"])
    images = [b for b in (_image_block(pth, f"screenshot {sid}") for sid, pth in ((x["id"], screen_file(x["id"])) for x in shots_in[:5]) if pth) if b]
    last, raw, attempts = notes, None, []
    for attempt in range(2):
        request = {**payload, **({"previous": raw, "repair": last} if last else {})}
        raw = chat_json(SURFACE, system, request, max_chars=len(json.dumps(request)) + 6000, timeout=900, reasoning_effort=EFFORT, images=images or None)
        try:
            plan = fsc.ShotList.model_validate(raw)
            problems = fsc.check_shots(plan, timing, story, screens=known, sounds={x["id"] for x in sounds}, footage=bool(footage.get("connected")))
            attempts.append({"answer": raw, "problems": problems})
            if not problems:
                break
            last = " ".join(problems)[:3000]
        except ValueError as exc:
            last = str(exc)[:3000]
            attempts.append({"answer": raw, "problems": last})
    else:
        if trace:
            (trace / "shots-attempts.json").write_text(json.dumps(attempts, indent=1, default=str), encoding="utf-8")
        raise ValueError(f"The film's shots could not be planned: {last}"[:800])
    if trace:
        trace.mkdir(parents=True, exist_ok=True)
        (trace / "shots-request.json").write_text(json.dumps({"system": system, "payload": {k: v for k, v in payload.items() if k != "schema"}}, indent=1, default=str), encoding="utf-8")
        (trace / "shots-attempts.json").write_text(json.dumps(attempts, indent=1, default=str), encoding="utf-8")
    return plan.model_dump()


def _from_story(content: dict, work: Path, aspect: str, set_step, *, preview: bool, notes: str = "") -> tuple[dict, list[dict], dict, dict]:
    """Story → voice (one take per act) → timeline on the beats → shots → rows and props."""
    from app.services import film_script as fsc

    story = content["story"]
    narrated = _narrate({"scenes": fsc.voice_rows(story), "voice_speed": content.get("voice_speed") or 1.1}, work / "voice", preview=preview)
    chosen, detected = _music_source(content)
    bpm = int(detected or 112)
    timing = fsc.act_timeline(narrated, bpm)
    set_step("voice", {"status": "running", "detail": "Planning the shots on the voice"})
    plan = write_shots(content, timing, aspect, notes=notes, trace=work / "trace")
    rows, built = fsc.build(timing, plan["shots"], story, aspect, FPS, CANVAS[aspect], thumbnail=plan.get("thumbnail") or "")
    content.update(scenes=rows, style=plan["style"], look=plan["look"], motion=plan["motion"], tempo=bpm, cue_seconds=built["cues"],
                   characters=story.get("characters") or [], music=story.get("music"))
    voice_starts = {a["id"]: int(round(a["start"] * FPS)) for a in timing["acts"]}
    return content, narrated, built["props"], {"chosen": chosen, "bpm": bpm, "voice_starts": voice_starts, "timing": timing}


def produce(content: dict, work: Path, key: str, set_step=lambda *a: None, *, preview: bool = False) -> list[dict]:
    """Voice, time on the beat, animate (shared + scenes), audit (failing scenes only), render, sound and master one
    film. Returns the files made (in `work`)."""
    from app.services.marketing_video import binary, probe, run, validate_master

    aspect = content.get("aspect") or FORMAT_ASPECT.get(key, "landscape")
    work.mkdir(parents=True, exist_ok=True)
    set_step("voice", {"status": "running"})
    cast = voices()
    story_film = bool(content.get("story")) and not content.get("scenes")
    lines = [ln for act in ("hook", "stakes", "promise", "proof", "payoff") for ln in (content.get("story") or {}).get(act) or []] if story_film else \
            [line for s in content["scenes"] for line in s.get("audio") or []]
    needed = {line.get("speaker") or "narrator" for line in lines}
    if not preview and needed - set(cast):
        raise RuntimeError(f"Choose a voice for {', '.join(sorted(needed - set(cast)))} in Settings → Brand voices to produce this film.")
    from app.services import film_capture

    film_capture.begin()
    voice_starts = None
    if story_film:
        content, scenes, props, meta = _from_story(content, work, aspect, set_step, preview=preview)
        chosen, bpm, voice_starts = meta["chosen"], meta["bpm"], meta["voice_starts"]
        capture_notes = fulfil_captures(content, work)
    else:
        capture_notes = fulfil_captures(content, work)
        scenes = _narrate(content, work / "voice", preview=preview)
        chosen, detected = _music_source(content)
        bpm = int(detected or content.get("tempo") or 112)
        props = timeline(scenes, aspect, bpm)
    set_step("voice", {"status": "done", "seconds": round(props["durationInFrames"] / FPS, 1), "bpm": bpm})
    props.update(brand=_brand(), assets=_stage(content, work / "media"), title=content.get("title") or "", product=_profile().get("product_name") or "",
                 style=content.get("style") or "custom", motion=content.get("motion") or "")
    from app.services import film_broll
    from app.services.market import current as current_market

    if film_broll.requests(content):
        set_step("voice", {"status": "running", "detail": "Finding stock footage"})
    broll, broll_notes = film_broll.fulfil(content, work / "media", imagery=str((design_brief().get("brand_book") or {}).get("imagery") or ""),
                                           market=current_market().prompt_facts(), aspect=aspect)
    props["assets"] += broll
    audit = _animate(content, props, work, set_step)
    raw = work / "film-raw.mp4"
    final = work / f"{aspect}.mp4"
    seconds = props["durationInFrames"] / FPS
    passes = []
    for film_round in range(1, FILM_ROUNDS + 1):
        # the review watches a 1080p preview; the 4K master is rendered once, after it
        set_step("render", {"status": "running", "detail": "Rendering the preview"})
        _render(work, "video", timeout=3600, scale=1)
        set_step("sound", {"status": "running"})
        sound = _sound(content, scenes, props, work, raw, final, chosen, voice_starts=voice_starts)
        if preview:
            break
        set_step("film", {"status": "running", "detail": f"Reviewing the whole film (round {film_round})"})
        verdict = film_pass(content, props, final, work)
        passes.append({k: v for k, v in verdict.items() if k != "speech_to_text"})
        (work / "film" / f"film-pass-{film_round}.json").write_text(json.dumps(verdict, indent=2, default=str), encoding="utf-8")
        action, detail = route(verdict, story_round=int(content.get("story_round") or 0), film_round=film_round)
        if action == "story":
            if not story_film:
                raise StoryRevision(detail)
            # a plan problem goes back to the shot call (the story and voice stay): new shots, every scene again
            story_only = {k: v for k, v in content.items() if k not in ("scenes",)}
            content, scenes, props, meta = _from_story(story_only, work, aspect, set_step, preview=preview, notes=detail)
            fulfil_captures(content, work)
            props.update(brand=_brand(), assets=_stage(content, work / "media"), title=content.get("title") or "",
                         product=_profile().get("product_name") or "", style=content.get("style") or "custom", motion=content.get("motion") or "")
            more, more_notes = film_broll.fulfil(content, work / "media", imagery=str((design_brief().get("brand_book") or {}).get("imagery") or ""),
                                                 market=current_market().prompt_facts(), aspect=aspect)
            props["assets"] += more
            broll_notes += more_notes
            audit = _animate(content, props, work, set_step)
            continue
        if action != "craft":
            break
        audit = _animate(content, props, work, set_step, fix=detail)
    if not preview:
        set_step("render", {"status": "running", "detail": "Rendering the 4K master"})
        _render(work, "video", timeout=3600)
        sound = _sound(content, scenes, props, work, raw, final, chosen, voice_starts=voice_starts)
    if chosen and not preview:
        from app.services import film_music

        film_music.remember(chosen["id"], content.get("title") or "")
    if sound.get("integrated_lufs") is not None:
        validate_master(probe(final), aspect, seconds)
    thumb = work / f"{aspect}-thumbnail.png"
    run([binary("ffmpeg"), "-y", "-v", "error", "-ss", f"{min(2.0, seconds / 3):.2f}", "-i", str(final), "-frames:v", "1", str(thumb)], timeout=60)
    (work / "captions.srt").write_text(_srt(props), encoding="utf-8")
    (work / "transcript.md").write_text(transcript_markdown(content, props), encoding="utf-8")
    quality = {"model": FILM_MODEL, "effort": EFFORT, "aspect": aspect, "duration_seconds": round(seconds, 2), "bpm": bpm, "scenes": len(props["scenes"]),
               "music_track": chosen["id"] if chosen else None, "sound": sound, "audit": audit, "film_passes": passes,
               "captures": [sid for s in content["scenes"] for sid in s.get("screens") or [] if sid.startswith("capture:")], "capture_notes": capture_notes,
               "broll": film_broll.credits(props["assets"]), "broll_notes": broll_notes}
    (work / "quality.json").write_text(json.dumps(quality, indent=2, default=str), encoding="utf-8")
    set_step("sound", {"status": "done", "lufs": sound.get("integrated_lufs"), "notes": sound.get("notes")})
    outputs = [(f"{aspect}.mp4", "video/mp4"), (f"{aspect}-thumbnail.png", "image/png"), ("captions.srt", "application/x-subrip"),
               ("transcript.md", "text/markdown"), ("quality.json", "application/json")]
    return [{"filename": name, "channel": "video", "mime": mime} for name, mime in outputs if (work / name).is_file()]
