"""Format specialists and deterministic, brand-constrained artifact production."""
from __future__ import annotations

import logging
import json
import hashlib
import re
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.clients.llm import LLMJsonError, chat_json, model_for
from app.config import ROOT
from app.services.brand import artifact_text
from app.services.marketing_onepager import OnePager, onepager_markdown, onepager_units, recent_onepagers, record_onepager, verified_screenshots, visual_devices


log = logging.getLogger(__name__)


class Slide(BaseModel):
    layout: Literal["hook", "problem", "steps", "proof", "benefit", "cta"]
    visual: Literal["statement", "contrast", "steps", "spotlight", "stat"]
    headline: str = Field(min_length=4, max_length=55)
    body: str = Field(min_length=10, max_length=115, description="One short supporting line, never a paragraph")
    points: list[str] = Field(default_factory=list, max_length=3, description="Short diagram labels, not sentences")
    evidence: str = Field(min_length=10)

    @model_validator(mode="after")
    def bounds(self):
        if len(self.headline.split()) > 8 or any(not p.strip() or len(p.split()) > 7 for p in self.points):
            raise ValueError("Slide copy exceeds mobile reading limits; points are short labels, not sentences.")
        if len(self.body.split()) > 18:
            raise ValueError("A slide carries one short supporting line; let the visual do the explaining.")
        if self.layout == "steps" and len(self.points) < 2:
            raise ValueError("A process slide needs at least two supported steps.")
        if self.visual in {"steps", "contrast"} and len(self.points) < 2:
            raise ValueError("Sequence and contrast slides need at least two labelled points to compose.")
        if self.visual == "stat" and not any(c.isdigit() for c in self.headline + " ".join(self.points)):
            raise ValueError("A stat slide needs a real supported figure; do not fake one to get the layout.")
        return self


class Carousel(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    body: str = Field(min_length=100, max_length=1800, description="Finished LinkedIn caption, hook, CTA and 2-4 relevant hashtags")
    slides: list[Slide] = Field(min_length=6, max_length=8)

    @model_validator(mode="after")
    def arc(self):
        if self.slides[0].layout != "hook" or self.slides[-1].layout != "cta":
            raise ValueError("Carousel needs a hook and a single closing CTA.")
        if len({s.layout for s in self.slides}) < 4:
            raise ValueError("Carousel needs at least four distinct narrative layouts.")
        if len({s.visual for s in self.slides}) < 3:
            raise ValueError("Carousel needs at least three distinct visual treatments, not one card repeated.")
        if len({s.headline.casefold() for s in self.slides}) != len(self.slides):
            raise ValueError("Each slide needs a distinct message.")
        return self


class Section(BaseModel):
    heading: str = Field(min_length=4, max_length=80)
    body: str = Field(min_length=60, max_length=2200)


class Document(BaseModel):
    title: str = Field(min_length=5, max_length=90)
    dek: str = Field(min_length=30, max_length=260)
    sections: list[Section] = Field(min_length=4, max_length=8)
    cta: str = Field(min_length=10, max_length=220)
    body: str = Field(default="", description="Leave empty; Markdown is assembled from the approved sections.")


class ManualSection(Section):
    role: Literal["overview", "prerequisites", "workflow", "results", "action", "troubleshooting", "limits"]
    body: str = Field(min_length=60, max_length=5000)


class ManualFigureItem(BaseModel):
    lead: str = Field(min_length=2, max_length=32)
    text: str = Field(min_length=5, max_length=85)


class ManualFigure(BaseModel):
    after_role: Literal["overview", "workflow", "results"]
    kind: Literal["flow", "comparison"]
    heading: str = Field(min_length=5, max_length=65)
    caption: str = Field(min_length=15, max_length=180, description="Explain this conceptual diagram; never call it a product screenshot")
    items: list[ManualFigureItem] = Field(min_length=2, max_length=4)


class ReleaseNotes(Document):
    dek: str = Field(default="", max_length=400, description="Leave empty; the overview is the opening paragraph")
    sections: list[ManualSection] = Field(min_length=6, max_length=10)
    figures: list[ManualFigure] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def coverage(self):
        required = {"overview", "prerequisites", "workflow", "results", "troubleshooting", "limits"}
        if required - {s.role for s in self.sections}:
            raise ValueError("The manual needs overview, prerequisites, workflow, result interpretation, troubleshooting and limits.")
        if not self.figures:
            raise ValueError("The manual needs at least one explanatory feature image, grounded in the supported workflow.")
        return self


class CaseStudy(Document):
    customer_evidence: str = Field(min_length=40, description="Exact source quotation proving the actual customer situation and use; code is not customer evidence.")
    outcome_evidence: str = Field(min_length=40, description="Exact source quotation proving the reported customer outcome. No hypothetical outcomes.")


class Stat(BaseModel):
    value: str = Field(min_length=1, max_length=18)
    label: str = Field(min_length=4, max_length=44, description="Completes the value into a claim")


class VisualItem(BaseModel):
    lead: str = Field(min_length=2, max_length=38, description="Bold label the reader scans first")
    text: str = Field(min_length=10, max_length=130, description="One sentence of support")

    @model_validator(mode="after")
    def terse(self):
        if len(self.text.split()) > 22 or len(self.lead.split()) > 6:
            raise ValueError("Layout items stay scannable: a short lead and one sentence.")
        return self


class VisualBlock(BaseModel):
    """One device on the designed page, using the release artifact's block vocabulary."""
    kind: Literal["why", "cards", "flow", "steps", "comparison", "panel"]
    heading: str = Field(min_length=4, max_length=60)
    risk: str = Field(default="", max_length=160, description="Only for kind=why: the cost of doing nothing")
    items: list[VisualItem] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def shape(self):
        if (self.kind == "why") != bool(self.risk.strip()):
            raise ValueError("Only a why block carries a risk line, and it must have one.")
        if self.kind == "why" and len(self.risk.split()) < 6:
            raise ValueError("A why block needs a real cost of doing nothing.")
        if self.kind in {"flow", "steps"} and len(self.items) < 3:
            raise ValueError("An ordered flow or step sequence needs at least three stages.")
        if self.kind == "comparison" and len(self.items) != 2:
            raise ValueError("A comparison has exactly two sides.")
        return self


class Brief(BaseModel):
    """A visual A4 pack: the designer composes devices, so copy stays layout-ready."""
    title: str = Field(min_length=5, max_length=90)
    dek: str = Field(min_length=30, max_length=180)
    stats: list[Stat] = Field(default_factory=list, max_length=3, description="Only real supported figures; omit when the feature has none")
    blocks: list[VisualBlock] = Field(min_length=2, max_length=3)
    cta: str = Field(min_length=10, max_length=140)
    body: str = Field(default="", description="Leave empty; Markdown is assembled from the approved pack.")

    @model_validator(mode="after")
    def visual_first(self):
        kinds = [block.kind for block in self.blocks]
        if len(set(kinds)) < 2:
            raise ValueError("A visual artifact needs different devices, not one card grid repeated.")
        if not {"flow", "steps", "comparison"} & set(kinds):
            raise ValueError("A brief needs one structural device: an ordered flow, a step sequence or a comparison.")
        if len({stat.value.casefold() for stat in self.stats}) != len(self.stats):
            raise ValueError("Each stat must make a different point.")
        if len({block.heading.casefold() for block in self.blocks}) != len(self.blocks):
            raise ValueError("Each block needs a distinct heading.")
        return self


class TwoPager(Brief):
    """Two visual pages, each with two purposeful devices instead of prose sections."""
    blocks: list[VisualBlock] = Field(min_length=4, max_length=4)


class Post(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    body: str = Field(min_length=400, max_length=2600)


class FeatureImage(BaseModel):
    title: str = Field(min_length=5, max_length=65)
    dek: str = Field(min_length=15, max_length=130)
    blocks: list[VisualBlock] = Field(min_length=1, max_length=2)
    illustration_label: Literal["Conceptual workflow"] = "Conceptual workflow"
    body: str = Field(min_length=40, max_length=500, description="Accessible description of the illustration; not drawn on the image")


def _flat(value):
    if isinstance(value, list):
        return "\n".join(_flat(item) for item in value)
    return str(value or "")


def _screen_strings(screen):
    """Every visible string on an illustrative product screen is public copy and must be reviewed."""
    out = []
    for key, item in screen.items():
        if key in {"view", "changed"}:
            continue
        if isinstance(item, dict):
            out += _screen_strings(item)
        elif isinstance(item, list):
            for entry in item:
                out += _screen_strings(entry) if isinstance(entry, dict) else [str(entry)]
        elif item:
            out.append(str(item))
    return out


def content_units(value):
    """Review every public-facing unit, not only the caption or an overall score."""
    units = {"body": value["title"] + "\n" + value["body"]}
    if "capabilities" in value:
        units.update(onepager_units(value))
    for collection in ("slides", "scenes", "sections", "blocks", "figures"):
        for index, item in enumerate(value.get(collection, [])):
            parts = [_flat(item.get(k, "")) for k in
                     ("heading", "headline", "body", "narration", "points", "labels", "risk", "caption")]
            parts += [f"{row.get('lead', '')} {row.get('text', '')}" for row in item.get("items", [])]
            parts += [" ".join(str(ex.get(k, '')) for k in ('label', 'before_label', 'before', 'after_label', 'after', 'context')) for ex in item.get('examples', [])]
            if item.get("screen"):
                parts.append(_flat(_screen_strings(item["screen"])))
            units[f"{collection}[{index}]"] = "\n".join(parts)
    return units


def _norm_quote(text):
    text = str(text or "").replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    return " ".join(text.split())


_CHARMAP = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}


def _span_in(unit, quote):
    """Return a real substring of unit when the quote matches aside from whitespace or dash/quote glyphs."""
    if quote and quote in unit:
        return quote
    wanted = _norm_quote(quote)
    if len(wanted) < 15:
        return ""
    folded, starts, pending = [], [], False
    for index, char in enumerate(unit):
        mapped = _CHARMAP.get(char, char)
        if mapped.isspace():
            pending = bool(folded)
            continue
        if pending:
            folded.append(" ")
            starts.append(index)
        folded.append(mapped)
        starts.append(index)
        pending = False
    at = "".join(folded).find(wanted)
    if at < 0:
        return ""
    start = starts[at]
    end = starts[at + len(wanted) - 1] + 1
    return unit[start:end]


VIDEO_FORMATS = {"linkedin_portrait_video", "youtube_short", "youtube_landscape_video"}
SCHEMAS = {"linkedin_post": Post, "linkedin_carousel": Carousel, "article": TwoPager, "feature_brief": OnePager, "feature_image": FeatureImage,
           "release_notes": ReleaseNotes, "case_study": CaseStudy,
           **{key: None for key in VIDEO_FORMATS}}  # launch films: the brief for Brag (brag_film.content_for)
VISUAL_FORMATS = {"linkedin_carousel", "article", "feature_brief", "feature_image"}


# AC-4589: added to the writer prompt only for the formats that use them (see write_format).
VISUAL_RULES = """The feature brief and the carousel are designed, not written. You supply layout-ready fragments that our
designer turns into a stat band, a connected flow, split panels, a comparison and labelled cards, so the
page argues visually. Never send paragraphs, section essays or restated prose into a visual pack: pick the
device that already encodes the meaning, then write the shortest copy that device needs. Choose a device
only when the evidence supports it, keep every block making a different point, and omit the stat band when
the feature has no real figures rather than inventing decorative ones.
No repeating anonymous bars, fake graphs or decorative filler.
"""
DIRECTIONS = {
    "linkedin_post": "Write the LinkedIn message itself, 120-240 words, ready to paste into LinkedIn. Concrete first two lines, one buyer problem, one supported use case, concise payoff, one conversational CTA, 2-4 targeted hashtags. When the supplied brief explicitly confirms a free offer and its scope, make that offer prominent. Scheduled does not imply free. No empty hype and no description of a graphic.",
    "linkedin_carousel": "Design 6-8 swipeable slides for a phone screen. Hook, recognizable problem, how it works, supported proof, benefit, CTA. One idea per slide: the headline carries the message, body is a single short line, and points are short diagram labels rather than sentences. Pick each slide's visual treatment so the composition means something: statement for the hook and CTA, contrast for pain against outcome, steps for a supported sequence, spotlight for one benefit, stat only when a real figure exists. Use at least three treatments and no fake statistics. When the supplied brief explicitly confirms a free offer and its scope, give it a dedicated prominent slide. Scheduled does not imply free. Add a standalone LinkedIn caption.",
    "linkedin_portrait_video": "Create a 9:16 professional feed launch film (filmKind launch), 10-12 scenes. Tell one universal story: the situation and what it costs, the turn, the feature solving it on one product screen, the same situation resolved, and the end card. Silent viewers follow the kinetic headlines. Industry-neutral. Do not recycle YouTube phrasing.",
    "youtube_short": "Create a 9:16 discovery Short (filmKind launch), 8-10 scenes. Open inside the story, let the problem land, then resolve it with the feature on one product screen and end on the end card with one useful takeaway. Speed comes from what you cut, not from clipping every line into fragments. No long brand introduction. Industry-neutral. Make this standalone, not a cropped landscape script.",
    "youtube_landscape_video": "Create a story-led 16:9 launch film (filmKind launch), 10-13 scenes, about 40-60 seconds. Most of the film is one universal situation any customer-facing team recognises, told as it happens: the hook, the moment it goes wrong, what it costs and who finds out too late. Then the turn, the feature named once, at most two product beats that show only how it solves that exact problem, the same situation resolved, and the end card. Target 8-14 spoken words per shot, usually one sentence that runs its thought to the end; keep a 3-4 word beat for the reveal. Industry-neutral. Include a search-focused title and complete YouTube description.",
    "article": "Create a visual two-page buyer artifact with 180-280 words total. Supply exactly four visual blocks: two per page. Page one communicates the outcome and mechanism; page two shows operator control and the important access/offer boundary. Use a connected workflow, a genuine comparison and a compact offer panel. No prose sections, field catalogue, repeated facts or decorative statistics. A short title, precise dek and one CTA. Make any explicitly supplied free offer and its exact scope prominent. The manual holds the detailed instructions.",
    "release_notes": "Write a detailed operator product manual, 600-1200 useful words, for Google Docs. Use the feature name as title and an empty dek. Include sections with roles overview, prerequisites, workflow, results, action, troubleshooting and limits. Begin with one direct overview paragraph; plan/access requirements only where supported; a numbered sequence of supported actions and expected results; how to interpret output; failure/empty-state guidance grounded in evidence; known boundaries and a next step. State any explicitly supplied free offer and its exact scope, distinguishing it from supported paid additions; scheduled alone never implies free. Clearly distinguish recommended human checks from product behavior. If exact navigation, access or error behavior is not evidenced, say that it is not specified and explain the supported conceptual action instead. Never fabricate menu paths, buttons, screenshots, rollout dates, fixes or automatic actions. Use plain numbered steps separated by newlines in the workflow section. No engineering internals or padding. Supply two explanatory figures: one supported workflow and one meaningful decision/comparison. Each has a heading, short node labels, a conceptual-diagram caption, and after_role specifying its section placement. They become embedded images in both the Google Doc and PDF. Never invent screenshots. Typography is Nunito.",
    "feature_image": "Create a compact visual explanation of this feature on a landscape 1600x900 board. Supply one or two visual blocks with short labels and relationships that teach the supported workflow. Keep drawn copy under 100 words including title, dek and blocks. It must say Conceptual workflow, never pretend to be a screenshot. No invented charts, metrics or interface controls. Supply body as an accessible image description.",
    "case_study": "Write a 400-800 word actual customer case study, with 4-6 sections covering customer context, challenge, supported use, observed outcome and limitations. Supply exact customer_evidence and outcome_evidence quotations from the provided sources. Never invent a customer, testimonial, metric or outcome. Hypothetical examples are not case studies. Include only results explicitly documented in the supplied evidence.",
    "feature_brief": "Write a clean, breathable one-page A4 SALES one-pager a seller hands to a buyer, 120-260 words. Think before writing: in positioning (never printed) state the costly problem in the buyer's world, who signs for it and who uses it, and why that buyer would pay (time, money, risk or revenue at stake). Everything printed must serve that case; drop anything that does not. Sell the problem being solved, not the settings, and do not highlight everything: few points, each relevant. product is the [[module]] area for the pill; feature is the buyer-facing name. title is a short outcome headline in the buyer's words (at most 9 words, never the feature name). dek: one sentence on what it does and why it matters. audience completes 'For ...'. problem: a short heading and 1-2 sentences on the buyer's situation today and what it costs them. solution: a short heading and 1-2 sentences on how the feature removes that problem. visuals: 1-2 that show the problem being solved. Prefer real product captures from verified_screenshots: the first visual is the capture that best proves the solution; a second visual is either a different capture of the next step or a diagram. Without a fitting capture, use one or two diagrams of different kinds. Pick the diagram device that carries THIS feature's mechanism and gives the buyer content, not boxes: flow (3-4 ordered stages), timeline (3-4 moments; each label is the time marker, e.g. '9:00', 'Day 2', 'Before dialling'), split (two sides), compare (two sides, each with 2-3 concrete points: today vs with the feature, or two options), hub (one source serving 3-4 places), cards (2-4 capabilities or rules that are not a sequence, each a short line and up to 3 points), exchange (2-4 turns of an illustrative conversation between two speakers, e.g. Customer and AI agent; label is the speaker; a tool or system step such as a calendar check is its own turn with event=true and renders as a centred event; its caption says it is an illustrative example). A flow is right only when order is the point. BATCH VARIETY: recent_one_pagers lists the visual devices and headlines of the last few one-pagers shipped; choose a different device or device pairing than they used unless only one honestly fits this feature, and do not echo their headline pattern. Visual headings are plain and short (at most 7 words). Captions say what the capture shows and that its data is illustrative. Callouts are optional, at most 2, only for an element a buyer would miss. value: exactly 3 reasons teams pay for it, each a payoff title of a few words and one line; never invent performance figures. cta: one next step. Keep caveats that change a buying decision; leave operating detail to the release note. Make any explicitly supplied free offer and its exact scope prominent; scheduled alone never implies free.",
}


def market_aliases(name: str) -> list[str]:
    """The wrong names the workspace lists for `name` (Correct product names)."""
    from app.services.content_rules import product_names

    return next((item["wrong"] for item in product_names() if item["name"].lower() == (name or "").lower()), [])


def apply_market_name(value, name, aliases=None, *, _key=""):
    """Buyer-facing copy uses the marketed name instead of the workspace's wrong names. Source quotations stay verbatim."""
    aliases = market_aliases(name) if aliases is None else aliases
    if _key in {"customer_evidence", "outcome_evidence", "evidence", "evidence_quote"} or not aliases:
        return value
    if isinstance(value, str):
        # Longest first, so "A / B" is replaced before "A"; never inside the right name itself.
        for wrong in sorted(aliases, key=len, reverse=True):
            value = re.sub(rf"(?<!\w){re.escape(wrong)}(?!\w)(?:\s+feature)?" if " / " in wrong or "/" in wrong
                           else rf"(?<!\w){re.escape(wrong)}(?!\w)", name, value, flags=re.I)
        return value
    if isinstance(value, list):
        return [apply_market_name(item, name, aliases, _key=_key) for item in value]
    if isinstance(value, dict):
        return {key: apply_market_name(item, name, aliases, _key=key) for key, item in value.items()}
    return value


def brief_markdown(value):
    """Markdown deliverable for the approved visual pack; the PDF is designed separately."""
    parts = [value["dek"]]
    if value["stats"]:
        parts.append(" | ".join(f"**{stat['value']}** {stat['label']}" for stat in value["stats"]))
    for block in value["blocks"]:
        section = [f"## {block['heading']}"]
        if block["risk"]:
            section.append(block["risk"])
        section.append("\n".join(f"- **{item['lead']}** {item['text']}" for item in block["items"]))
        parts.append("\n\n".join(section))
    parts.append(value["cta"])
    return "\n\n".join(parts)


def validate_format(key, raw):
    """Schema shape only: the renderers depend on it. Quality is the PM's review."""
    if key in VIDEO_FORMATS:
        # Films are made by Brag (services/brag_film.py): the content is what the PMM gives it, the script is Brag's.
        if not isinstance(raw, dict) or raw.get("engine") != "brag" or not isinstance(raw.get("feature"), dict):
            raise ValueError("A launch film's content is the brief for Brag (engine, feature, decision).")
        return dict(raw)
        # Retired: the in-app film pipeline's script schema.
        # from app.services.film_studio import FilmScript
        #
        # return {**FilmScript.model_validate(raw).model_dump(), **{k: raw[k] for k in ("format", "aspect", "model") if k in raw}}
    value = SCHEMAS[key].model_validate(raw).model_dump()
    if key in {"release_notes", "case_study"}:
        value["body"] = value["dek"] + "\n\n" + "\n\n".join(f"## {s['heading']}\n\n{s['body']}" for s in value["sections"]) + "\n\n" + value["cta"]
    if key in {"feature_brief", "article"}:
        value["body"] = onepager_markdown(value) if key == "feature_brief" else brief_markdown(value)
    return value


# AC-4589: word limits stated in DIRECTIONS that no schema enforces; checked in code like the brand terms.
WORD_LIMITS = {"linkedin_post": (120, 240)}


def length_problems(key, value) -> list[str]:
    limits = WORD_LIMITS.get(key)
    if not limits:
        return []
    words = len(str(value.get("body") or "").split())
    low, high = limits
    if words > high:
        return [f"The body has {words} words; cut it to at most {high} words without dropping a required message."]
    if words < low:
        return [f"The body has {words} words; write at least {low} words."]
    return []


def _profile_value(key: str):
    from app.services.profile import load_profile

    try:
        return load_profile().get(key) or ""
    except Exception:
        return ""


def write_format(brief, decision, assignment, *, previous=None, repair=""):
    from app.services.content_rules import copy_problems, rules_text
    brief = dict(brief)
    draft_path = Path(brief.pop("_draft_path")) if brief.get("_draft_path") else None
    operator_request = str(brief.pop("_operator_request", "") or "")
    captions = bool(brief.pop("_captions", False))  # films only: burnt-in captions when the person asked for them
    resume_review = False
    if draft_path and draft_path.is_file() and previous is None:
        saved = json.loads(draft_path.read_text())
        previous, repair = saved.get("content"), saved.get("repair", "")
        resume_review = bool(previous and (saved.get("stage") == "review" or not repair))
    key = assignment["format"]
    if key in VIDEO_FORMATS:
        # Every launch film is made by Brag (services/brag_film.py): the PMM gives it the feature, the marketable points,
        # why it sells and the call to action; Brag writes the script, storyboards, builds and renders. Burnt-in captions
        # only when the person asked for them.
        from app.services.brag_film import content_for

        if resume_review and isinstance(previous, dict) and previous.get("engine") == "brag":
            return previous
        script = content_for(brief, decision, key, operator_request=operator_request, captions=captions)
        if draft_path:
            draft_path.parent.mkdir(parents=True, exist_ok=True)
            draft_path.write_text(json.dumps({"content": script, "repair": "", "stage": "produce"}, indent=2))
        return script
        # Retired: the in-app film pipeline (film_studio.py) wrote and reviewed the story here, then waited for a person's
        # narration sign-off (the format lane paused on stage "narration-review").
        # from app.services.film_studio import write_transcript
        #
        # old_format = not (isinstance(previous, dict) and (previous.get("story") or (previous.get("scenes") and "visual" in previous["scenes"][0])))
        # if old_format:
        #     previous, repair = None, ""  # a script from an older film pipeline: write the transcript fresh
        # elif resume_review:
        #     return previous
        # script = write_transcript(brief, decision, key, previous=previous, repair=repair, operator_request=operator_request,
        #                           trace=draft_path.parent / "film-trace" if draft_path else None)
        # if draft_path:
        #     draft_path.parent.mkdir(parents=True, exist_ok=True)
        #     draft_path.write_text(json.dumps({"content": script, "repair": "", "stage": "produce"}, indent=2))
        # return {**script, "missing_info": [], "user_prompt": operator_request}
    design = artifact_text("marketing-design.md")[:16000]
    if key == "release_notes":
        design = artifact_text("marketing-manual.md")
    # AC-4589: one core for every type; the film rules only for videos and the design rules only for visual types
    # (before, a LinkedIn post carried ~60 lines of film direction it can never use). Grounding is stated once,
    # in rules_text(), so it is not repeated here.
    prompt = rules_text() + f"""You are the specialist writer and creative director for {key}. Execute only the central PMM's assignment.
{DIRECTIONS[key]}
Build the piece from manager.selling, the PMM's understanding of this feature: show its problem, make its cost felt,
name its cause, show the mechanism removing that cause, and land why a buyer pays for it. Never make a claim listed
in selling.avoid. When the manager supplies description, sellability and marketable, describe the feature from
description, land the sellability points, and market only claims listed in marketable. PLAIN LANGUAGE: write the way a person explains this to a colleague out loud. Short everyday
words and sentences a new team member follows on first read. No jargon or internal names (say "your calling
numbers", not "DID inventory"), no marketing adjectives, no metaphors.
Carry each required_messages phrase from the decision or feature verbatim in visible copy. These are supported
messaging requirements, not extra claims. Manager positioning and discovered descriptions are interpretation; source
evidence decides every fact. No em/en dashes. Give ready-to-publish copy. Follow the structured schema only.
Write for one named buyer situation, not 'businesses' or 'all verticals'. Show a concrete before/after
workflow using only supported behavior.
Apply the substitution test: if another feature name could replace this one without changing the copy,
rewrite around this feature's actual mechanism, constraints and buyer decision. Each selected format must
teach something distinct from campaign_siblings. Reusing the same feature facts is fine; recycling its
opening, example and narrative is not. Put technical implementation detail in sales copy only when it
helps the buyer decide. Never turn code paths, authentication plumbing or source citations into a CTA.
Never print data formats, field values, IDs or timestamps (such as YYYY-MM-DD HH:MM:SS) in customer copy; say what
the person sees in plain words ("the time the customer asked for").
"""
    if key in VISUAL_FORMATS:
        prompt += VISUAL_RULES
    prompt += f"Approved writing and design standard:\n{design}\n"
    market = str(brief.get("market_name") or "").strip()
    if key == "release_notes":
        prompt += "\nThe manual standard overrides generic marketing-document instructions: feature-name title, empty dek, direct opening overview, and a separate action section. Follow its section order and specific operator detail."
    if market:
        prompt += (
            f"\nThe buyer-facing product name is exactly \"{market}\". Use it in the title and in the body, headlines, captions and narration. "
            + (f"Do not write {', '.join(market_aliases(market))} in finished copy. " if market_aliases(market) else "")
            + "Source evidence may still use internal names; leave evidence quotations unchanged."
        )
    schema = SCHEMAS[key].model_json_schema()
    schema.setdefault("properties", {})["missing_info"] = {
        "type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 10,
        "description": "What the evidence does not cover that this piece would need; empty when nothing is missing"}
    format_contract = DIRECTIONS[key]
    prompt += ("\nCanonical format contract takes precedence over older PMM outline/length wording. "
               "The API key article means a visual TWO-PAGER, not a prose article. "
               "feature_brief means a visual SALES ONE-PAGER. The body field is their alternate Markdown export, "
               "not a second copy block to print. Adapt legacy PMM angles to these current contracts.")
    payload = {"brief": brief, "manager": decision, "assignment": assignment, "format_contract": format_contract,
               "schema": schema, "previous_layout_failure": repair, "previous_content": previous}
    if operator_request:
        payload["operator_request"] = operator_request
    shots = verified_screenshots(brief.get("market_name") or "", brief.get("name") or "") if key == "feature_brief" else []
    recent = recent_onepagers(brief.get("market_name") or brief.get("name") or "") if key == "feature_brief" else []
    if key == "feature_brief":
        payload["verified_screenshots"] = shots
        payload["recent_one_pagers"] = recent
        if shots:
            prompt += ("\nverified_screenshots are real product captures for this feature. Lead with the one that best shows the "
                       "problem being solved, as a screenshot visual.")
        if len(recent) >= 2:
            prompt += "\nrecent_one_pagers lists the latest one-pagers' diagram devices; pick a different device mix from the last two."
    last_error = ""
    for attempt in range(3):
        request = {**payload, **({"previous": raw, "repair": last_error} if attempt else {})}
        stage = "write"
        raw = previous if attempt == 0 and resume_review else chat_json("marketing_writer", prompt, request,
                        max_chars=len(json.dumps(request)) + 1000, timeout=180, reasoning_effort="high")
        if draft_path:
            draft_path.parent.mkdir(parents=True, exist_ok=True)
            draft_path.write_text(json.dumps({"content": raw, "repair": ""}, indent=2))
        missing = raw.get("missing_info") if isinstance(raw, dict) else None
        missing = [" ".join(str(m).split())[:200] for m in missing if str(m).strip()][:10] if isinstance(missing, list) else []
        try:
            value = validate_format(key, raw)
            if key == "feature_brief":
                chosen = [v["screenshot"] for v in value["visuals"] if v["kind"] == "screenshot"]
                if any(shot not in {s["id"] for s in shots} for shot in chosen):
                    raise ValueError("Every screenshot visual must use an id from verified_screenshots; use a diagram when none fits.")
            if market:
                value = apply_market_name(value, market)
            problems = copy_problems(value) + length_problems(key, value)
            if problems:  # banned words, product names (Settings -> Product profile) and word limits, checked in code
                raise ValueError("Brand terms: " + " ".join(problems))
            # The PM reviews every artifact; no model editor gates the copy.
            return {**value, "missing_info": missing, "user_prompt": operator_request,
                    "review": {"passed": None, "mode": "human"}, "model": model_for("marketing_writer")}
        except (ValueError, LLMJsonError) as exc:
            last_error = str(exc)[:3000]
            if draft_path:
                draft_path.write_text(json.dumps({"content": raw, "repair": last_error,
                                                 "stage": stage if isinstance(exc, LLMJsonError) else "write"}, indent=2))
    raise ValueError(last_error or "Content could not be written.")


def render_format(key, content, folder: Path, set_step=lambda *a: None):
    if key == "release_notes":
        raise ValueError("Release notes are produced only by release_note.publish_feature_note (template Doc with screenshots).")
    if key in {"feature_brief", "article"}:
        # Old saved narrative drafts may exceed the two-page copy budget.
        # Ask the writer/editor to adapt them before design; never clip them.
        validate_format(key, content)
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    (folder / f"{key}.json").write_text(json.dumps(content, indent=2), encoding="utf-8")
    (folder / f"{key}.md").write_text(f"# {content['title']}\n\n{content['body']}\n", encoding="utf-8")
    files += [(f"{key}.json", "application/json"), (f"{key}.md", "text/markdown")]
    if key == "linkedin_carousel" or key in VIDEO_FORMATS:
        suffix = "caption" if key == "linkedin_carousel" else "description"
        name = f"{key}-{suffix}.txt"
        (folder / name).write_text(content["body"].strip() + "\n", encoding="utf-8")
        files.append((name, "text/plain"))
    if key == "linkedin_post":
        (folder / f"{key}.txt").write_text(content["body"].strip() + "\n", encoding="utf-8")
        files.append((f"{key}.txt", "text/plain"))
        return [{"filename": name, "mime": mime, "channel": key} for name, mime in files]
    if key in {"article", "feature_brief", "linkedin_carousel", "case_study", "feature_image"}:
        from app.services.marketing_design import render_artifact_design
        files += render_artifact_design(key, content, folder, set_step)
        assets = [{"filename": name, "mime": mime, "channel": key} for name, mime in files]
        if key == "feature_brief":
            record_onepager(content)
        return assets
    elif key in VIDEO_FORMATS:
        import hashlib

        from app.services.brag_film import produce  # every film is made by Brag
        # from app.services.film_studio import produce  # retired: the in-app film pipeline
        digest = hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()[:16]
        work = folder / key / digest
        work.mkdir(parents=True, exist_ok=True)
        generated = produce(content, work, key, set_step)
        for asset in generated:
            name = f"{key}-{asset['filename']}"
            shutil.copyfile(work / asset["filename"], folder / name)
            files.append((name, asset["mime"]))
        if (work / "share-copy.txt").is_file():  # Brag's post copy is the film's description
            (folder / f"{key}-description.txt").write_text((work / "share-copy.txt").read_text(encoding="utf-8").strip() + "\n", encoding="utf-8")
    return [{"filename": name, "mime": mime, "channel": key} for name, mime in files]
