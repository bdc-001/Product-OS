"""Central PMM: released evidence -> decision -> independently checkpointed formats."""
from __future__ import annotations

from contextlib import contextmanager
from app.context import ContextThreadPoolExecutor as ThreadPoolExecutor
from copy import deepcopy
from queue import Queue, Empty
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import logging
import re
import time
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func

from app.clients.llm import LLMJsonError, chat_json, model_for
from app.errors import describe_error, error_detail
from app.config import ROOT, settings
from app.models import MarketingCampaign, MarketingFeature, MarketingScan, MarketingScanFailure
from app.storage import workspace_path

log = logging.getLogger(__name__)
FORMATS = {
    "linkedin_post": "LinkedIn post",
    "linkedin_carousel": "LinkedIn carousel",
    "linkedin_portrait_video": "LinkedIn portrait video",
    "youtube_short": "YouTube Short",
    "youtube_landscape_video": "YouTube landscape video",
    "article": "Two-pager",
    "feature_brief": "One-pager",
    "release_notes": "Release notes",
    "case_study": "Case study",
    "feature_image": "Supporting feature image",
}
FormatName = Literal["linkedin_post", "linkedin_carousel", "linkedin_portrait_video", "youtube_short", "youtube_landscape_video", "article", "feature_brief", "release_notes", "case_study", "feature_image"]
PENDING = ("queued", "planning", "generating", "rendering", "uploading")


class Assignment(BaseModel):
    format: FormatName
    reason: str = Field(min_length=20, max_length=1500)
    angle: str = Field(min_length=10, max_length=1500)
    objective: str = Field(min_length=10, max_length=1000)
    outline: list[str] = Field(min_length=2, max_length=12)


class SellingBrief(BaseModel):
    """The PMM's understanding of the feature; every format is written from this, so it must be plain and true."""
    problem: str = Field(min_length=20, max_length=600, description="The buyer's situation today, in plain words a customer-facing team would use")
    cost: str = Field(min_length=20, max_length=600, description="What that situation costs them: missed customers, wasted effort, lost revenue or risk. No invented numbers")
    cause: str = Field(min_length=15, max_length=400, description="Why it happens; the thing the feature removes")
    mechanism: list[str] = Field(min_length=2, max_length=4, description="How the feature removes the cause, as 2-4 plain ordered steps the evidence supports")
    why_it_matters: str = Field(min_length=20, max_length=500, description="The change for the team once the cause is gone, only as far as evidence goes")
    why_buy: list[str] = Field(min_length=2, max_length=4, description="Reasons a buyer would pay for it, each one line")
    story: str = Field(min_length=40, max_length=900, description="One concrete illustrative situation: who, the moment it goes wrong, why, and how the feature changes it")
    avoid: list[str] = Field(default_factory=list, max_length=6, description="Claims the evidence does not support and no format may make")


class Decision(BaseModel):
    verdict: Literal["approve", "skip", "defer"]
    selling: SellingBrief | None = Field(default=None, description="Required on approve: the feature understood as a buyer would buy it")
    rationale: str = Field(min_length=20, max_length=3000)
    audience: str = Field(min_length=3, max_length=500)
    buyer_problem: str = Field(min_length=10, max_length=2000)
    positioning: str = Field(min_length=10, max_length=2000)
    evidence_quotes: list[str] = Field(min_length=1, max_length=12)
    missing_evidence: list[str] = Field(default_factory=list)
    cta: str = Field(min_length=3, max_length=500)
    required_messages: list[str] = Field(default_factory=list, max_length=4, description="Short exact source-supported messages every selected format must carry, especially an explicitly confirmed free offer and its scope")
    assignments: list[Assignment] = Field(max_length=10)
    omitted_formats: dict[FormatName, str]

    @model_validator(mode="after")
    def consistent(self):
        selected = [a.format for a in self.assignments]
        if len(selected) != len(set(selected)):
            raise ValueError("Each format may be selected only once.")
        if (self.verdict == "approve") != bool(selected):
            raise ValueError("Only approved features have assignments; approval needs at least one.")
        if set(selected) & set(self.omitted_formats) or set(selected) | set(self.omitted_formats) != set(FORMATS):
            raise ValueError("Give a selection or an omission reason for every available format.")
        if any(len(reason.strip()) < 10 for reason in self.omitted_formats.values()):
            raise ValueError("Omitted formats need a meaningful reason.")
        if self.verdict == "defer" and not self.missing_evidence:
            raise ValueError("Deferral must explain what evidence is missing.")
        if self.verdict == "approve" and not self.selling:
            raise ValueError("An approved feature needs the selling brief: problem, cost, cause, mechanism, why it matters, why buy, story and claims to avoid.")
        return self


FORMAT_GUIDE = """LinkedIn post: the message that will be posted, not a designed image. Carousel: a saveable explanation where each slide carries one point.
LinkedIn portrait video: professional buyer pain/outcome; YouTube Short: immediate standalone discovery;
YouTube landscape video: a focused 45-80 second product launch story with a buyer situation, feature reveal and supported mechanism.
Article: a two-page visual artifact. Feature brief: a compact one-page buyer evaluation.
Release notes: a detailed operator manual with prerequisites, supported steps, embedded explanatory
feature images, result interpretation, limits and troubleshooting. Feature images are supporting assets,
not a launch format: omit feature_image unless it was explicitly requested. Label diagrams as conceptual,
never as product screenshots. Extract required_messages from explicit operator-confirmed offers and scope.
Never infer an offer (free use, a trial, a discount) the evidence or the workspace's rules do not state. Carry an
explicitly confirmed offer into every format.
The carousel and the brief stay layout-ready, so their outlines name structures, not paragraphs to fill.
"""

# Grounding itself (use only evidence, invent nothing) is in content_rules.rules_text(), which every PMM prompt
# starts with (AC-4589); these are the PMM-specific limits of that evidence.
EVIDENCE_RULES = """A release merge proves merged code, not deployment; do not claim 'live for everyone'. A manual brief is
operator-supplied, not independent verification. Testimonials, ROI and security promises need their own evidence."""

SELLING_RULES = """selling. Every writer builds its format from selling, so it decides how good the content is:
- problem: what the team lives with today, told in their words, not the product's.
- cost: why that hurts (customers not reached, effort wasted, revenue or trust lost). Felt, never a made-up number.
- cause: the one reason it happens. This is what the feature removes; name it plainly.
- mechanism: 2-4 ordered steps of how the feature removes that cause, only as the evidence shows it.
- why_it_matters and why_buy: why a buyer pays for this rather than living with the problem.
- story: one specific illustrative moment (a person, a call, a list) where the cause bites, and how it plays out
  with the feature. The story must show the cause itself, not a vague symptom.
- avoid: outcomes or claims the evidence does not support, so no writer drifts into them.
Write all of it in plain spoken English a new team member would follow on first read: short everyday words,
no jargon, no internal names, no marketing adjectives.
"""

# Layer 1 of the PMM prompt: Loop's built-in rules, the same for every workspace. What counts as worth marketing is
# the workspace's own policy (layer 2, `[[marketing_policy]]`, services/marketing_policy.py); never name one
# product's offers, features or buyers here.
MANAGER_PROMPT = """You are the central Product Marketing Manager for [[product]] ([[product_description]]).
Understand the actual customer capability, then decide whether it is worth marketing (sellable) to [[company]]'s
buyers: [[buyers]]. Never market work that only [[company]]'s own engineers or staff use: internal tools,
refactors, tests, build and release plumbing, hosting and other infrastructure, even if newly released. When the
buyers are developers, the APIs, SDKs, tools and integrations they use are the product and can be sellable.
[[marketing_policy]]
Decide approve, skip (not sellable, duplicate, internal-only), or defer (insufficient evidence).
You have authority to approve marketing production. Do not wait for a human Ready flag on released features.
Choose formats DYNAMICALLY based on communication value: not every feature deserves every format.
""" + FORMAT_GUIDE + """Give each chosen format its own objective, distinct angle and narrative outline, plus a reason for every
omitted format. Choose zero when no content is justified. Never force a channel quota.
""" + EVIDENCE_RULES + """ Defer when the core claim needs additional proof.
Return the supplied Decision schema. evidence_quotes must be exact contiguous quotes of at least 20
characters copied from the description or a source hit. Benefit, hook, summary and notes are not evidence.
Explain missing evidence.
Choose the smallest useful set of formats for this feature's evidence depth. A short feature does not
justify a padded article or explainer. Name a concrete buyer role, situation, workflow and supported
outcome. Treat slogans such as 'never fails', 'no guessing', 'instant', 'secure' and 'compliant' as
unverified positioning, not evidence. Do not repeat those guarantees in finished copy.
Marketing notes constrain tone, audience and format; they cannot authorize unsupported product claims.
Release notes explain what changed, who benefits, how to use it and known boundaries, without
inventing deployment dates. A case study requires supplied evidence of an actual customer's
situation, use and outcome. Code alone cannot prove customer results. Defer a requested case
study when that evidence is missing; never present a hypothetical example as a real customer story.
SELLING BRIEF. Before choosing formats, understand the feature the way a buyer would buy it, and write it into
""" + SELLING_RULES

BRIEF_PROMPT = """You are the central Product Marketing Manager for [[product]].
The operator has already chosen to market this feature and picked the content types in requested_formats.
Do not judge whether it is sellable and do not add, drop or swap content types: write one assignment for
every requested format and nothing else. Your job is the brief every writer works from:
- description: the detailed feature description. What it does, who uses it, how it works step by step and
  where it stops, only as the evidence shows. Plain words a [[module]] buyer would follow.
- sellability: the selling points. Each names the buyer, the pain the feature removes and the payoff.
- marketable: the claims marketing may make about this feature, each backed by the evidence. Anything the
  evidence does not support belongs in selling.avoid instead.
Then positioning, audience, buyer_problem, cta, required_messages and, per requested format, its own
objective, distinct angle and narrative outline.
""" + FORMAT_GUIDE + EVIDENCE_RULES + """
Return the supplied FeatureBrief schema. evidence_quotes must be exact contiguous quotes of at least 20
characters copied from the description or a source hit. Benefit, hook, summary and notes are not evidence.
When a requested format needs proof the evidence lacks (a case study needs an actual customer's situation,
use and outcome), still write the brief, list the gap in missing_evidence, and never present a hypothetical
example as a real customer story. Treat slogans such as 'never fails', 'instant', 'secure' and 'compliant'
as unverified positioning, not evidence.
SELLING BRIEF. Understand the feature the way a buyer would buy it, and write it into
""" + SELLING_RULES


class FeatureBrief(BaseModel):
    """The PMM brief for content types the operator chose: no verdict, no format selection."""
    description: str = Field(min_length=80, max_length=2500, description="Detailed feature description: what it does, who uses it, how it works and its limits, as the evidence shows")
    sellability: list[str] = Field(min_length=2, max_length=5, description="Selling points: buyer, pain removed and payoff, one or two lines each")
    marketable: list[str] = Field(min_length=2, max_length=6, description="Claims marketing may make about this feature, each backed by the evidence")
    selling: SellingBrief
    audience: str = Field(min_length=3, max_length=500)
    buyer_problem: str = Field(min_length=10, max_length=2000)
    positioning: str = Field(min_length=10, max_length=2000)
    evidence_quotes: list[str] = Field(min_length=1, max_length=12)
    missing_evidence: list[str] = Field(default_factory=list)
    cta: str = Field(min_length=3, max_length=500)
    required_messages: list[str] = Field(default_factory=list, max_length=4, description="Short exact source-supported messages every format must carry, especially an explicitly confirmed free offer and its scope")
    assignments: list[Assignment] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def unique(self):
        selected = [a.format for a in self.assignments]
        if len(selected) != len(set(selected)):
            raise ValueError("Each format may be assigned only once.")
        return self


def bind_evidence_quotes(quotes, sources) -> list[str]:
    """Keep quotes that sit inside one source. A benefit line that is not in the evidence is dropped."""
    from app.services.marketing_content import _span_in
    bound = []
    for quote in quotes or []:
        found = ""
        for source in sources:
            span = _span_in(source, quote)
            if span and span in source and len(span) >= 20:
                found = span
                break
        if found and found not in bound:
            bound.append(found)
    if bound:
        return bound
    sample = " | ".join(repr(str(quote))[:180] for quote in (quotes or [])[:4])
    raise ValueError("PMM claims need exact supporting evidence quotes. Received: " + sample)


def validate_decision(raw, evidence: str) -> dict:
    decision = Decision.model_validate(raw).model_dump()
    if any(len(q) < 20 or q not in evidence for q in decision["evidence_quotes"]):
        raise ValueError("PMM claims need exact supporting evidence quotes.")
    return {**decision, "mode": "pmm", "model": model_for("marketing_manager"), "decided_at": datetime.utcnow().isoformat(), "prompt_version": 4}


def validate_brief(raw, evidence: str, requested) -> dict:
    """Manual selection: shaped like an approved decision so every format lane reads it unchanged."""
    brief = FeatureBrief.model_validate(raw).model_dump()
    if any(len(q) < 20 or q not in evidence for q in brief["evidence_quotes"]):
        raise ValueError("PMM claims need exact supporting evidence quotes.")
    assigned = {a["format"] for a in brief["assignments"]}
    if assigned != set(requested):
        raise ValueError("Write one assignment for exactly these content types: " + ", ".join(sorted(requested)) + ".")
    return {**brief, "verdict": "approve", "mode": "manual", "omitted_formats": {},
            "rationale": "You chose these content types, so the PMM wrote the feature brief for them without a format decision.",
            "model": model_for("marketing_manager"), "decided_at": datetime.utcnow().isoformat(), "prompt_version": 1}


def evidence_text(brief):
    return "\n".join(evidence_sources(brief))


def evidence_sources(brief):
    """Keep source boundaries: generated positioning and notes are never factual proof."""
    sources = [e.get("quote", "") for e in brief.get("evidence", [])]
    if brief.get("source") != "codebase":
        sources.insert(0, str(brief.get("description") or ""))
    sources.extend(hit.get("text", "") for hit in brief.get("source_context", {}).get("hits", []))
    return [s for s in sources if s.strip()]


def marketing_source(path, scopes=None):
    """`scopes` overrides the workspace path scopes (mainline commits carry their own)."""
    from app.services.repos import path_scopes
    from app.services.source_index import allowed
    p = PurePosixPath(path)
    scopes = path_scopes() if scopes is None else scopes
    return ((not scopes or path.startswith(tuple(scopes))) and allowed(path)
            and p.suffix.lower() in {".go", ".py", ".ts", ".tsx", ".js", ".jsx", ".sql", ".proto", ".graphql"}
            and not any(part in {"docs", "scripts", "tests", "__tests__", "mocks"} for part in p.parts)
            and not re.search(r"(?:_test\.go|\.(?:test|spec)\.[jt]sx?|\.generated\.[^.]+|\.pb\.go)$", path))


def research_feature(db, brief):
    """Read the existing committed product index; never checkout, pull or invent context."""
    if brief.get("research_version") == 3 or brief.get("source") == "codebase":
        return brief
    from app.services.codebase import latest_snapshot, codebase_root, _git
    from app.services.repos import primary_scope
    from app.services.source_index import search
    snapshot = latest_snapshot(db)
    if not snapshot:
        return {**brief, "research_note": "No product index available; manual description is the only factual source."}
    context = dict(brief.get("source_context") or search(snapshot.branch, brief["name"], scope=primary_scope(), limit=24))
    # Path matches can rank a trailing brace above the actual implementation. Read
    # bounded complete files at the SAME immutable SHA rather than using those tails.
    selected, seen, remaining = [], set(), 48000
    if not re.fullmatch(r"[0-9a-f]{40,64}", context.get("sha", "")):
        raise ValueError("Feature research requires an immutable source commit.")
    for hit in context.get("hits", []):
        path = hit["path"]
        if path in seen or not marketing_source(path):
            continue
        seen.add(path)
        result = _git(codebase_root(), "show", f"{context['sha']}:{path}", timeout=30)
        if result.returncode:
            raise RuntimeError("Could not read pinned feature evidence; retry research.")
        lines, size = [], 0
        for line in result.stdout.splitlines():
            if size + len(line) + 1 > min(12000, remaining):
                break
            lines.append(line)
            size += len(line) + 1
        text = "\n".join(lines)
        if len(text.strip()) < 200:
            continue
        selected.append({"path": path, "line": 1, "end_line": len(lines), "text": text})
        remaining -= size
        if remaining < 1000 or len(selected) >= 6:
            break
    context["hits"] = selected
    return {**brief, "source_context": context, "research_version": 3,
            "research_note": "Committed product-branch code corroborates behavior, not deployment or universal availability. Manual description remains operator-supplied."}


@contextmanager
def exclusive(name):
    """OS lock also protects unattended CLI refreshes running beside the web server."""
    folder = workspace_path("marketing")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f".{name}.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def queue_feature(db, feature, decision=None, *, requested_format=None, requested_formats=None, user_prompt="", fresh=False,
                  captions=False):
    """`fresh` (a user prompt or Regenerate, AC-4589) always makes a new campaign: earlier content of the same
    feature version is kept, never reused, and the new run carries its own user prompt. `captions`: the person asked
    for burnt-in captions on its films (never otherwise)."""
    from app.services.marketing import feature_out
    selected = sorted(set(requested_formats or ([requested_format] if requested_format else [])))
    if any(key not in FORMATS for key in selected):
        raise ValueError("Unknown content type.")
    if len(selected) == 1:
        requested_format = selected[0]
    key = (f"pmm-set-v3:{feature.id}:{feature.revision}:" + hashlib.sha256(','.join(selected).encode()).hexdigest()[:24] if len(selected) > 1 else
           f"pmm-format-v1:{feature.id}:{feature.revision}:{requested_format}" if requested_format
           else f"pmm-v2:{feature.id}:{feature.revision}")
    if fresh:
        key += ":r" + hashlib.sha256(f"{user_prompt}|{time.time_ns()}".encode()).hexdigest()[:12]
    existing = db.query(MarketingCampaign).filter_by(run_key=key).first()
    if existing:
        return existing
    if selected and not fresh:
        owned = set()
        owner = None
        for prior in db.query(MarketingCampaign).filter_by(feature_id=feature.id, feature_revision=feature.revision).order_by(MarketingCampaign.id.desc()):
            prior_content = prior.content or {}
            covered = {name for name, state in prior_content.get("formats", {}).items() if state.get("status") == "completed"}
            if prior.status in PENDING:
                covered.update(prior_content.get("requested_formats", []))
                covered.update(a["format"] for a in prior_content.get("decision", {}).get("assignments", []))
            if covered & set(selected):
                owned.update(covered)
                owner = prior
        if set(selected) <= owned:
            return owner
        selected = [name for name in selected if name not in owned]
    if requested_format and not fresh:
        # A full campaign may already own this format. Reuse that work and retry only
        # the requested stage instead of paying for a second copy of the same revision.
        for prior in db.query(MarketingCampaign).filter_by(feature_id=feature.id, feature_revision=feature.revision).order_by(MarketingCampaign.id.desc()):
            state = (prior.content or {}).get("formats", {}).get(requested_format, {})
            if state.get("status") == "completed":
                return prior
    content = {"version": 2, "formats": {}}
    if selected:
        content["requested_formats"] = selected
    if decision:
        content["decision"] = decision
    if user_prompt:
        content["user_prompt"] = user_prompt
    if captions:
        content["captions"] = True
    row = MarketingCampaign(run_key=key, feature_id=feature.id, feature_revision=feature.revision,
                            feature_snapshot=feature_out(feature), content=content, status="queued")
    db.add(row)
    feature.sheet_status = "In Progress"
    feature.tag = "In pipeline"
    feature.updated_at = datetime.utcnow()
    db.flush()
    return row


def release_batches(release):
    """Read every eligible changed source hunk, pinned to the immutable release merge."""
    from app.services.codebase import _git, codebase_root
    from app.services.repos import path_scopes
    root = codebase_root()
    sha, base = release["sha"], release["base_sha"]
    if not re.fullmatch(r"[0-9a-f]{40,64}", sha) or not re.fullmatch(r"[0-9a-f]{40,64}", base):
        raise ValueError("Release commit references are missing or invalid.")
    # Release merges use the workspace path scopes; mainline commits (merged straight into the default branch) carry their own `paths`.
    scopes = release.get("paths") or path_scopes()
    paths = _git(root, "diff", "--name-only", "--diff-filter=AM", base, sha, "--", *(scopes or ["."]), timeout=60)
    if paths.returncode:
        raise RuntimeError("Could not read the released feature diff.")
    batch, size = [], 0
    for path in paths.stdout.splitlines():
        if not marketing_source(path, scopes):
            continue
        diff = _git(root, "diff", "--no-ext-diff", "--unified=12", base, sha, "--", path, timeout=60)
        if diff.returncode:
            raise RuntimeError("A released source file could not be read; scan remains retryable.")
        # Preserve complete lines in bounded windows. Deleted lines cannot support new capabilities.
        lines = [line[1:] for line in diff.stdout.splitlines() if line.startswith(("+", " ")) and not line.startswith("+++")]
        added_lines = [line[1:] for line in diff.stdout.splitlines() if line.startswith("+") and not line.startswith("+++")]
        chunk = ""
        for line in lines:
            if len(line) > 18000:
                raise ValueError("A source line exceeds the evidence budget; review the release source manually.")
            if len(chunk) + len(line) > 18000:
                if batch:
                    yield batch
                batch, size = [], 0
                yield [{"path": path, "text": chunk, "added_lines": [line for line in added_lines if line in chunk]}]
                chunk = ""
            chunk += line + "\n"
        if not chunk.strip():
            continue
        if size + len(chunk) > 24000 and batch:
            yield batch
            batch, size = [], 0
        batch.append({"path": path, "text": chunk, "added_lines": [line for line in added_lines if line in chunk]})
        size += len(chunk)
    if batch:
        yield batch


DISCOVERY_INSTRUCTION = """For this release batch return {features:[{name,module,summary,description,benefit,audience,evidence_quote,evidence_path,decision:Decision}]}.
Find distinct NEW customer capabilities worth marketing under the rules and the workspace marketing policy above,
not internal changes. A capability is worth marketing when [[company]]'s buyers would pay for or choose it.
Omit semantic duplicates of existing
features, including dismissed. Exact evidence must contain changed behavior from an added line.
Copy quotes literally, preserving tabs, whitespace and punctuation; never join noncontiguous lines.
module is the [[module]] product area (never 'Released'). summary is a two-sentence customer description,
max 280 characters. description is the supported use case. audience is the industries (kinds of businesses,
such as BFSI, EdTech, Healthcare, Retail) the feature matters most to, comma separated, or "All industries";
never a role, team or department ('Operations managers', 'Support team', 'Engineering'). Return features:[] when nothing qualifies. A skip/defer may be recorded for audit,
but will not become an actionable feature. Plans, tests, comments alone, and internal endpoints do not
prove a sellable feature.
"""


def assess_release_batch(release, batch, existing, rejected: list | None = None):
    """The window's features whose proof passes; never weakens the exact quotation check.

    Each feature is checked on its own. Features that pass are kept. Only the ones that fail go back
    to the AI with the reason (3 tries in total); the ones still failing are dropped and appended to
    `rejected` (for the discovery audit), so one weak feature never costs the good ones in the same
    window. Only an answer that is never well formed (no features array) fails the window.
    """
    from app.services.marketing import identity
    payload = {"release": release, "changed_source": batch,
               "existing_features": [{"id": f.id, "name": f.name, "module": f.module, "summary": f.summary,
                                      "description": f.description, "status": f.status}
                                     for f in existing if f.status == "dismissed" or not f.decision or f.decision.get("verdict") == "approve"],
               "decision_schema": Decision.model_json_schema()}
    accepted: dict[str, dict] = {}
    failing: list[tuple[dict, str]] = []
    previous, repair, well_formed = None, "", False
    for attempt in range(3):
        raw = chat_json("marketing_manager", MANAGER_PROMPT + DISCOVERY_INSTRUCTION,
                        {**payload, "previous": previous, "repair": repair},
                        max_chars=max(120000, len(json.dumps(payload)) * 2 + 12000), timeout=180, reasoning_effort="high")
        if not isinstance(raw, dict) or not isinstance(raw.get("features"), list):
            previous, repair = raw, "Return a features array."
            continue
        well_formed = True
        failing = []
        for item in raw["features"]:
            if not isinstance(item, dict):
                continue
            try:
                feature = _validated_feature(item, batch, release)
            except (ValueError, TypeError, AttributeError) as exc:
                failing.append((item, str(exc)[:500]))
                continue
            accepted.setdefault(identity(feature["name"]), feature)
        failing = [(item, why) for item, why in failing if identity(str(item.get("name") or "")) not in accepted]
        if not failing:
            break
        previous = {"features": [item for item, _ in failing]}
        repair = ("These features failed the evidence check. Return ONLY these features again, each with an exact "
                  "quote that contains an added line from its evidence_path, or leave a feature out if no added line "
                  "proves it. Do not repeat other features.\n"
                  + "\n".join(f"- {str(item.get('name') or '(no name)')[:120]}: {why}" for item, why in failing))[:2000]
    if not well_formed:
        raise ValueError(repair or "The AI returned no features array.")
    if rejected is not None:
        rejected.extend({"name": str(item.get("name") or "")[:180], "evidence_path": str(item.get("evidence_path") or ""),
                         "reason": why} for item, why in failing)
    return list(accepted.values())


def _validated_feature(item: dict, batch: list[dict], release: dict) -> dict:
    """One discovered feature with its proof checked; raises ValueError with the reason when it fails."""
    from app.services.marketing import apply_sellability
    name = str(item.get("name") or "").strip()[:180]
    quote = str(item.get("evidence_quote") or "").strip()
    source = {}
    for candidate in batch:
        exact = locate_quote(quote, candidate["text"]) if candidate["path"] == item.get("evidence_path") else ""
        if exact:
            source, quote = candidate, exact
            break
    added = any(len(line.strip()) >= 8 and (_squash(line) in _squash(quote) or _squash(quote) in _squash(line))
                for line in source.get("added_lines", []))
    if not name or len(quote) < 20 or not source or not added:
        raise ValueError("Discovered feature has no verifiable released evidence: copy an exact quote containing an added behavioral line from its evidence_path.")
    raw_decision = dict(item.get("decision") or {}) if isinstance(item.get("decision"), dict) else item.get("decision")
    if isinstance(raw_decision, dict) and isinstance(raw_decision.get("evidence_quotes"), list):
        # Same whitespace tolerance for supporting quotes, stored as the source's exact text.
        raw_decision["evidence_quotes"] = [
            next((found for x in batch if (found := locate_quote(str(q), x["text"]))), str(q))
            for q in raw_decision["evidence_quotes"]]
    decision = validate_decision(raw_decision, "\n".join(x["text"] for x in batch))
    evidence = []
    for q in dict.fromkeys([quote] + decision["evidence_quotes"]):
        origin = next((x for x in batch if q in x["text"]), None)
        if not origin:
            raise ValueError("A supporting quote crosses source boundaries. Use one contiguous source excerpt.")
        evidence.append({"module": origin["path"].split("/", 1)[0], "paths": [origin["path"]], "quote": q,
                         "branch": release["branch"], "sha": release["sha"]})
    if len(str(item.get("description") or "").strip()) < 20:
        raise ValueError("Describe the specific supported customer workflow in at least 20 characters.")
    return apply_sellability({**item, "name": name, "decision": decision, "evidence": evidence})


def locate_quote(quote: str, text: str) -> str:
    """The exact text in `text` that `quote` copies, ignoring whitespace and diff `+` markers; "" when absent.

    Models often re-indent a copied line, collapse tabs to spaces or keep the diff's leading `+`. The words
    must still appear in order and contiguous, so nothing invented passes; the stored quote is the source's own text.
    """
    if not quote or not text:
        return ""
    if quote in text:
        return quote
    cleaned = re.sub(r"(?m)^\s*\+(?!\+)", "", quote)
    words = cleaned.split()
    if not words:
        return ""
    match = re.search(r"\s+".join(re.escape(word) for word in words), text)
    return match.group(0) if match else ""


def _squash(text: str) -> str:
    return " ".join((text or "").split())


RELEASE_SCAN_PREFIX = "pmm-release-v2:"
MAINLINE_SCAN_PREFIX = "pmm-mainline-v1:"  # commits merged straight into the default branch


def _rid() -> int:
    """The repository discovery runs for (`repos.use_repository`); 0 for a workspace without repositories."""
    return int(settings.repository_id or 0)


def _scans(db):
    """This repository's discovery history: each repository keeps its own checkpoints and baseline."""
    return db.query(MarketingScan).filter(MarketingScan.repository_id == _rid())


def _features(db):
    """This repository's features: a feature name is unique per repository."""
    return db.query(MarketingFeature).filter(MarketingFeature.repository_id == _rid())


def _unscanned(db, prefix, units):
    """(prefix, unit) pairs discovery still has to read; each prefix keeps its own first-run baseline.

    The first time a prefix is seen, every unit except the newest is checkpointed as already scanned,
    so connecting a repository does not assess its whole history. A "baseline" row is recorded at the
    same time, even when there is only one unit: if reading the newest unit then fails, the next run
    must not take a fresh baseline, which would mark that still-unread unit (and anything newer that
    arrived meanwhile) as scanned. Instead it stays pending and is retried.
    """
    units = sorted(units, key=lambda unit: unit.get("merged_at", ""), reverse=True)
    if units and not _scans(db).filter(MarketingScan.branch.like(prefix + "%")).first():
        db.add(MarketingScan(repository_id=_rid(), fingerprint=hashlib.sha256((prefix + "baseline").encode()).hexdigest(),
                            branch=prefix + "baseline", source_sha=units[0]["sha"]))
        for unit in units[1:]:
            db.add(MarketingScan(repository_id=_rid(), fingerprint=hashlib.sha256((prefix + unit["sha"]).encode()).hexdigest(),
                                branch=prefix + unit["branch"], source_sha=unit["sha"]))
        db.commit()
        units = units[:1]
        return [(prefix, unit) for unit in units]
    # History older than the baseline was checkpointed (or never seen by an older, narrower scan):
    # only the baseline's own unit and units merged after the baseline was taken are read.
    baseline = _scans(db).filter(MarketingScan.branch == prefix + "baseline").first()
    if baseline is None:
        # Scans recorded before baseline rows existed: scanning began with the oldest record, so
        # anything merged before it is history; anything merged later and unscanned stays pending.
        first = _scans(db).filter(MarketingScan.branch.like(prefix + "%")).with_entities(func.min(MarketingScan.created_at)).scalar()
        if first is not None:
            baseline = MarketingScan(repository_id=_rid(), fingerprint=hashlib.sha256((prefix + "baseline").encode()).hexdigest(),
                                     branch=prefix + "baseline", source_sha="", created_at=first)
            db.add(baseline)
            db.commit()
    if baseline is not None and baseline.created_at:
        since = baseline.created_at.replace(tzinfo=timezone.utc)
        units = [unit for unit in units if unit["sha"] == baseline.source_sha or _merged_since(unit, since)]
    return [(prefix, unit) for unit in units]


def merged_time(value) -> datetime | None:
    """A git or release-history time ("2026-11-19T10:00:00+05:30") as naive UTC, or None."""
    try:
        when = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return when.astimezone(timezone.utc).replace(tzinfo=None) if when.tzinfo else when


def fill_release_dates(db, limit: int = 200) -> int:
    """Give discovered features of the current repository without a release date the merge time of their evidence
    commit: from the release history, else the commit's own time in the checkout. Best effort; returns how many."""
    from app.models import ReleaseJob
    from app.services.codebase import _git, codebase_root

    rows = (_features(db).filter(MarketingFeature.released_at.is_(None), MarketingFeature.source == "codebase")
            .order_by(MarketingFeature.id.desc()).limit(limit).all())
    wanted = {row.id: next((str(e.get("sha")) for e in (row.evidence or []) if isinstance(e, dict) and e.get("sha")), "") for row in rows}
    if not any(wanted.values()):
        return 0
    known: dict[str, str] = {}
    from sqlalchemy import or_

    # Release jobs from before repositories were tracked separately have no repository: a commit id is unique anyway.
    for sha, merged, commits in db.query(ReleaseJob.sha, ReleaseJob.merged_at, ReleaseJob.commits).filter(
            or_(ReleaseJob.repository_id == _rid(), ReleaseJob.repository_id.is_(None))).all():
        known.setdefault(sha or "", merged or "")
        for commit in commits or []:
            if isinstance(commit, dict) and commit.get("sha"):
                known.setdefault(str(commit["sha"]), str(commit.get("merged_at") or ""))
    root, filled = None, 0
    for row in rows:
        sha = wanted.get(row.id)
        if not sha:
            continue
        when = merged_time(known.get(sha))
        if when is None:
            try:
                root = root or codebase_root()
                result = _git(root, "show", "-s", "--format=%cI", sha, timeout=15, exclusive=False)
                when = merged_time(result.stdout.strip()) if result.returncode == 0 else None
            except Exception:
                log.debug("no commit time for %s", sha[:12], exc_info=True)
        if when is not None:
            row.released_at = when
            filled += 1
    if filled:
        db.commit()
    return filled


def _merged_since(unit, since):
    try:
        when = datetime.fromisoformat(str(unit.get("merged_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return True
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)) > since


MAX_WINDOW_FAILURES = 3  # failed runs in a row before a window waits for an admin's Retry
# Per-run budget, sized from six months of a large product repository's history: 40 windows cover about 95% of days
# (normal commits: median 3, p95 34 windows a day) at about 20-25 s per window.
DISCOVERY_MAX_WINDOWS = 40
DISCOVERY_MAX_SECONDS = 20 * 60
# A change with more windows than this left to scan (bulk release merges, big imports) waits for an admin
# instead of eating weeks of daily budgets; once approved it is scanned over the next runs.
LARGE_CHANGE_WINDOWS = 60
REVIEW_HINT = "Marketing → More actions → Discovery windows to review"


def window_failure(branch, window, exc, *, needs_review=False):
    """Why one discovery window failed, in words that point at the real cause, and what happens next."""
    from app.failures import capture

    failure = capture(exc, where=f"discovery {branch} window {window}")  # the raw cause goes to the team
    if isinstance(exc, ValueError) and not isinstance(exc, LLMJsonError):
        why = "the AI's answer was not usable after 3 tries. A stronger model on the Marketing route usually fixes this"
    else:
        why = failure.message
    then = (f"It failed {MAX_WINDOW_FAILURES} runs in a row and now waits for review ({REVIEW_HINT})."
            if needs_review else "It is retried on the next run, after new windows.")
    return f"{branch} window {window}: {why.rstrip('.')}. {then}"


def _record_window_failure(db, failure, *, fingerprint, marker, prefix, release, error) -> MarketingScanFailure:
    row = failure or MarketingScanFailure(repository_id=_rid(), fingerprint=fingerprint, marker=marker, branch=(prefix + release["branch"])[:128],
                                          source_sha=release["sha"], attempts=0, last_error="", needs_review=False)
    row.attempts = (row.attempts or 0) + 1
    row.last_error = error[:2000]
    row.needs_review = row.attempts >= MAX_WINDOW_FAILURES
    row.updated_at = datetime.utcnow()
    db.add(row)
    db.commit()
    return row


def _hold_large_change(db, *, marker, prefix, release, windows: int) -> MarketingScanFailure:
    """Park a whole change (more than LARGE_CHANGE_WINDOWS windows left) for an admin's review."""
    message = (f"Large change {release['branch']} ({release['sha'][:12]}): {windows} evidence windows, about {windows} AI "
               f"calls. It is held for review so it does not use up the daily budget; approve it in {REVIEW_HINT} "
               f"to scan it over the next runs ({DISCOVERY_MAX_WINDOWS} windows per run).")
    row = MarketingScanFailure(repository_id=_rid(), fingerprint=marker, marker=marker, branch=(prefix + release["branch"])[:128],
                               source_sha=release["sha"], attempts=0, last_error=message, needs_review=True)
    db.add(row)
    db.commit()
    return row


def is_large_change_hold(row: MarketingScanFailure) -> bool:
    return bool(row.fingerprint) and row.fingerprint == row.marker


def review_windows_query(db):
    """Discovery windows that wait for an admin, newest first."""
    return (db.query(MarketingScanFailure).filter(MarketingScanFailure.needs_review.is_(True))
            .order_by(MarketingScanFailure.updated_at.desc(), MarketingScanFailure.id.desc()))


def retry_review_window(db, failure_id: int) -> MarketingScanFailure | None:
    """Admin Retry: the window gets one more try on the next discovery run; one more failure sends it
    straight back to review."""
    row = db.query(MarketingScanFailure).filter(MarketingScanFailure.id == failure_id).one_or_none()
    if row is None:
        return None
    row.needs_review = False
    row.attempts = MAX_WINDOW_FAILURES - 1
    row.updated_at = datetime.utcnow()
    db.commit()
    return row


def discover_released_features(db, set_step=None):
    from app.services.release_detect import detect_mainline_commits, detect_release_merges
    from app.services.marketing import apply_sellability, identity, product_module, two_liner, CAMPAIGN_DIR
    # A new workspace starts with no features: discovery still runs (the first run's baseline keeps it to the newest
    # change, so the repository's whole history is never assessed).
    with exclusive("discovery") as acquired:
        if not acquired:
            return {"ok": False, "status": "busy", "count": 0,
                    "error": "Marketing discovery is still running in another worker; this refresh did not verify it."}
        try:
            fill_release_dates(db)  # older discovered features get their release date (the Launches table shows it)
        except Exception:
            db.rollback()
            log.exception("could not fill release dates")
        releases = detect_release_merges(lookback=300)
        if releases is None:
            return {"ok": False, "count": 0, "error": "Release history unavailable. No unreleased code was used."}
        added, scanned, rejected, errors = 0, 0, 0, []
        started, attempted, budget_reached = time.monotonic(), 0, False
        pending = _unscanned(db, RELEASE_SCAN_PREFIX, releases)
        commits = detect_mainline_commits(lookback=300)
        if commits is None:
            errors.append("Default-branch history unavailable; the products merged straight into it were not checked.")
        else:
            # A release/<date> merge is read as a release above; the same commit also changes the
            # mainline paths, and must not be assessed (and paid for) a second time.
            release_shas = {release["sha"] for release in releases}
            pending += _unscanned(db, MAINLINE_SCAN_PREFIX, [c for c in commits if c["sha"] not in release_shas])
        # Oldest first, so a run that stops at its budget resumes from the right place.
        pending.sort(key=lambda item: item[1].get("merged_at", ""))
        audit = CAMPAIGN_DIR / "discovery"
        audit.mkdir(parents=True, exist_ok=True)
        # Windows that failed before: retried only in the second pass, after every new window, so old
        # failures never use the budget that new releases need. Windows waiting for review are skipped.
        failures = {row.fingerprint: row for row in db.query(MarketingScanFailure).filter(MarketingScanFailure.repository_id == _rid()).all()}
        retry_markers = {row.marker for row in failures.values() if not row.needs_review}
        tried: set[str] = set()

        def assess_window(prefix, release, batch, fingerprint, marker) -> bool:
            nonlocal added, scanned, rejected
            failure = failures.get(fingerprint)
            try:
                dropped: list[dict] = []
                items = assess_release_batch(release, batch, _features(db).all(), rejected=dropped)
                batch_added, batch_rejected = 0, 0
                for item in items:
                    item = apply_sellability(item)
                    decision = item["decision"]
                    if decision["verdict"] != "approve":
                        batch_rejected += 1
                        continue
                    if _features(db).filter_by(identity=identity(item["name"])).first():
                        continue
                    summary = two_liner(item.get("summary"), item.get("benefit"), item.get("description"))
                    db.add(MarketingFeature(
                        repository_id=_rid(), name=item["name"], identity=identity(item["name"]),
                        module=product_module(str(item.get("module") or "")),
                        summary=summary, description=str(item["description"])[:4000],
                        audience=str(item.get("audience") or decision["audience"])[:500],
                        benefit=str(item.get("benefit") or summary)[:2000],
                        hook=str(item.get("benefit") or summary)[:2000], priority="P2",
                        sheet_status="Not started", tag="New", source="codebase", status="candidate",
                        decision=decision, evidence=item["evidence"], released_at=merged_time(release.get("merged_at"))))
                    db.flush()
                    batch_added += 1
                # Keep all assessments outside the working feature sheet, without raw payloads. Features
                # dropped for missing proof are listed too, so a reviewer sees what the AI claimed.
                (audit / f"{fingerprint}.json").write_text(json.dumps({"release": release["branch"],
                    "sha": release["sha"], "assessments": items, "rejected_no_evidence": dropped}, indent=2), encoding="utf-8")
                db.add(MarketingScan(repository_id=_rid(), fingerprint=fingerprint, branch=prefix + release["branch"], source_sha=release["sha"]))
                if failure is not None:
                    db.delete(failure)
                    failures.pop(fingerprint, None)
                db.commit()
                added += batch_added
                rejected += batch_rejected + len(dropped)
                scanned += 1
                return True
            except Exception as exc:
                db.rollback()
                log.exception("PMM evidence window %s of %s failed", fingerprint[:12], release["branch"])
                try:
                    row = _record_window_failure(db, db.merge(failure) if failure is not None else None,
                                                 fingerprint=fingerprint, marker=marker, prefix=prefix, release=release,
                                                 error=window_failure(release["branch"], fingerprint[:12], exc))
                    failures[fingerprint] = row
                    errors.append(window_failure(release["branch"], fingerprint[:12], exc, needs_review=row.needs_review))
                except Exception:
                    db.rollback()
                    log.exception("could not record the failure of discovery window %s", fingerprint[:12])
                    errors.append(window_failure(release["branch"], fingerprint[:12], exc))
                return False

        for retry_pass in (False, True):
            for prefix, release in pending:
                marker = hashlib.sha256((prefix + release["sha"]).encode()).hexdigest()
                if retry_pass and marker not in retry_markers:
                    continue
                if _scans(db).filter_by(fingerprint=marker).first():
                    continue
                incomplete = False
                try:
                    windows = []
                    for batch in release_batches(release):
                        fingerprint = hashlib.sha256((marker + json.dumps(batch, sort_keys=True)).encode()).hexdigest()
                        if not _scans(db).filter_by(fingerprint=fingerprint).first():
                            windows.append((batch, fingerprint))
                    hold = failures.get(marker)  # a whole-change hold uses the change's marker as fingerprint
                    if len(windows) > LARGE_CHANGE_WINDOWS and (hold is None or hold.needs_review):
                        if hold is None:
                            failures[marker] = _hold_large_change(db, marker=marker, prefix=prefix, release=release,
                                                                  windows=len(windows))
                            errors.append(failures[marker].last_error)
                        continue  # waits for an admin; other changes still run
                    for batch, fingerprint in windows:
                        failure = failures.get(fingerprint)
                        due = (failure is not None and not failure.needs_review and fingerprint not in tried) if retry_pass \
                            else failure is None
                        if not due:
                            incomplete = True  # retried later in this run, waiting for review, or tried already
                            continue
                        if attempted >= DISCOVERY_MAX_WINDOWS or time.monotonic() - started >= DISCOVERY_MAX_SECONDS:
                            budget_reached = incomplete = True
                            errors.append("Discovery paused at its per-run budget; saved windows are complete and remaining evidence will resume next refresh.")
                            break
                        attempted += 1
                        tried.add(fingerprint)
                        if not assess_window(prefix, release, batch, fingerprint, marker):
                            incomplete = True  # later windows still get processed and checkpointed
                        if set_step:
                            set_step("marketing", {"status": "running", "count": added, "scanned": scanned, "rejected": rejected})
                    if not incomplete:
                        db.add(MarketingScan(repository_id=_rid(), fingerprint=marker, branch=prefix + release["branch"], source_sha=release["sha"]))
                        if hold is not None:  # an approved large change, now fully scanned
                            db.delete(db.merge(hold))
                            failures.pop(marker, None)
                        db.commit()
                except Exception as exc:
                    db.rollback()
                    log.exception("PMM release source read failed for %s", release["branch"])
                    errors.append(f"Could not read {release['branch']} ({release['sha'][:12]}): {describe_error(exc)}. "
                                  "It is retried on the next run.")
                if budget_reached:
                    break
            if budget_reached:
                break
        waiting = sum(1 for row in failures.values() if row.needs_review)
        message = "Only approved, buyer-facing capabilities enter the roadmap; engineer and internal assessments stay in the discovery audit."
        if waiting:
            message += f" {waiting} discovery window(s) wait for review ({REVIEW_HINT})."
        return {"ok": not errors, "count": added, "scanned": scanned, "rejected": rejected,
                "error": " ".join(errors), "failed_windows": len(errors), "needs_review": waiting, "message": message}


def release_feature(brief: dict) -> dict:
    """Campaign brief -> the release-note pipeline's feature input."""
    evidence = [item for item in brief.get("evidence") or [] if isinstance(item, dict)]
    return {
        "operator_request": brief.get("_operator_request") or "",
        "name": brief.get("market_name") or brief.get("name") or "",
        "what": brief.get("description") or brief.get("summary") or "",
        "why": brief.get("benefit") or "",
        "modules": [brief["module"]] if brief.get("module") else [],
        "evidence": "; ".join(str(item.get("quote") or "") for item in evidence)[:400],
        "evidence_paths": [str(p) for item in evidence for p in item.get("paths") or []],
    }


def _format_lane(brief, decision, assignment, saved, folder, events):
    """Pure worker: no ORM objects or database callbacks cross thread boundaries."""
    from app.services.marketing_content import VIDEO_FORMATS, write_format, render_format
    key = assignment["format"]
    state = deepcopy(saved)
    brief = {**brief, "_draft_path": str(folder / "drafts" / f"{key}.json")}

    def checkpoint(**changes):
        state.update(changes)
        events.put(("state", key, deepcopy(state)))

    def progress(name, payload):
        events.put(("progress", key, {**payload, "stage": name}))

    try:
        checkpoint(status="generating", error="")
        if key == "release_notes":
            from app.services.release_note import publish_feature_note
            result = publish_feature_note(release_feature(brief))
            (folder / "release_notes.json").write_text(json.dumps(result["note"], indent=2, ensure_ascii=False), encoding="utf-8")
            events.put(("assets", key, [{"filename": "release_notes.json", "mime": "application/json", "channel": key,
                                         "file_id": result["doc_id"], "drive_url": result["url"]}]))
            checkpoint(status="completed", error="", needs_revision="", design_version=brief.get("_design_version"),
                       content={**result["note"], "body": result["note"].get("dek", ""), "doc_url": result["url"],
                                "screenshots": result["screenshots"], "review": {"passed": None, "mode": "human"}})
            return
        for attempt in range(3):
            # A film saved by the retired in-app pipeline is made again by Brag from the brief.
            older_film = key in VIDEO_FORMATS and (state.get("content") or {}).get("engine") != "brag"
            if not state.get("content") or state.get("needs_revision") or older_film:
                repair = {"previous": state.get("content"), "repair": state["needs_revision"]} if state.get("needs_revision") else {}
                copy = write_format(brief, decision, assignment, **repair)
                checkpoint(status="rendering", content=copy, needs_revision="")
            else:
                checkpoint(status="rendering")
            # Retired with the in-app film pipeline: a film's narration waited here for a person's sign-off. Brag films
            # run straight through (the film's playback approval comes after).
            # if key in VIDEO_FORMATS and (state.get("content") or {}).get("stage") == "narration-review" and not state.get("narration_approved_at"):
            #     checkpoint(status="narration")
            #     return
            try:
                assets = render_format(key, state["content"], folder, progress)
                break
            except ValueError as exc:
                if key in VIDEO_FORMATS:
                    # A Brag film fixes its own problems inside the run (brag_film.fix_until_clean); nothing is rewritten here.
                    raise
                # Retired: the in-app film's FrameOverflow / StoryRevision rewrote its transcript here.
                # Copy problems, and film text too long for the frame: rewrite with the reason, up to 3 times.
                checkpoint(needs_revision=str(exc)[:2000])
                if attempt == 2:
                    raise
        events.put(("assets", key, assets))
        checkpoint(status="completed", error="", needs_revision="", design_version=brief.get("_design_version"))
    except Exception as exc:
        from app.failures import PLATFORM_MESSAGE, capture

        try:
            message = format_failure(key, state, exc, capture(exc, where=f"format {key}"))
        except Exception:  # describing the failure must never turn it into a success
            log.exception("could not describe the failure of format %s", key)
            message = PLATFORM_MESSAGE
        checkpoint(status="failed", error=message)
    finally:
        events.put(("finished", key, None))


def format_failure(key, state, exc, failure):
    """What people read when one content type failed: never the exception itself (the team gets it)."""
    from app.services.marketing_content import VIDEO_FORMATS

    if failure.category != "platform":
        return failure.message
    if isinstance(exc, ValueError) and not state.get("content"):
        return "The AI could not write a usable version after 3 tries. Retry, or add guidance in the user prompt."
    if key in VIDEO_FORMATS and isinstance(exc, ValueError):
        return "The film could not be rendered; its script is kept. Retry to render it again."
    return failure.message


def produce_formats(db, campaign, content, folder, set_step):
    """Fan out independent formats; the coordinator alone checkpoints and uploads."""
    from app.config import settings
    from app.services import marketing
    assignments = [a for a in content["decision"]["assignments"]
                   if content.get("formats", {}).get(a["format"], {}).get("status") != "completed"]
    if not assignments:
        return []
    events = Queue()
    # All lanes see the same immutable creative plan; none waits for a sibling writer.
    brief = deepcopy(campaign.feature_snapshot)
    # The design system version this run's outputs are made with (AC-4629); read here, not in the worker threads.
    from app.services.collateral_design import version as design_version

    brief["_design_version"] = design_version()
    brief["campaign_siblings"] = {a["format"]: {"angle": a["angle"], "outline": a["outline"]}
                                  for a in content["decision"]["assignments"]}
    if content.get("user_prompt"):
        brief["_operator_request"] = content["user_prompt"]
    brief["_captions"] = bool(content.get("captions"))  # films: burnt-in captions only when the person asked for them
    with ThreadPoolExecutor(max_workers=max(1, min(10, settings.marketing_parallel_formats)),
                            thread_name_prefix=f"marketing-{campaign.id}") as executor:
        for assignment in assignments:
            key = assignment["format"]
            executor.submit(_format_lane, deepcopy(brief), deepcopy(content["decision"]), assignment,
                            deepcopy(content.get("formats", {}).get(key, {})), folder, events)
        remaining = len(assignments)
        while remaining:
            event, key, value = events.get()
            if event == "finished":
                remaining -= 1
            elif event == "progress":
                set_step(key, value)
            elif event == "state":
                content["formats"] = {**content.get("formats", {}), key: value}
                campaign.content = deepcopy(content)
                campaign.status = "generating"
                campaign.updated_at = datetime.utcnow()
                db.commit()
                set_step(key, {"status": "done" if value["status"] in {"failed", "completed"} else "running",
                               "stage": value["status"], "ok": value["status"] != "failed"})
            elif event == "assets":
                existing = {a["filename"]: a for a in campaign.assets}
                existing.update({a["filename"]: a for a in value if a["filename"] not in existing})
                campaign.assets = list(existing.values())
                db.commit()
                # A fast post or PDF is delivered while a slower film is still rendering.
                try:
                    marketing.upload_campaign(db, campaign)
                except Exception:
                    db.rollback()
                    log.exception("Incremental Drive upload will retry at campaign completion")
    return [failed_format(a["format"], content["formats"][a["format"]]) for a in assignments
            if content["formats"][a["format"]]["status"] == "failed"]


def failed_format(key, state):
    """A failed content type for the campaign error: its name and the short reason it failed."""
    reason = error_detail(state.get("error") or "", 160)
    return f"{FORMATS[key]} ({reason})" if reason else FORMATS[key]


def update_feature_if_current(db, campaign, **values):
    """Write to the campaign's feature only while it is still the revision the campaign was made for.

    A campaign can run for many minutes. If the brief is edited meanwhile (a new revision), this
    run's decision and status describe the old brief and must not land on the new one. The check is
    in the UPDATE itself, so an edit committed by another request at any moment is respected; the
    worker's own copy of the feature may be stale.
    """
    return db.query(MarketingFeature).filter(
        MarketingFeature.id == campaign.feature_id, MarketingFeature.revision == campaign.feature_revision,
    ).update(values, synchronize_session=False)


def sync_feature_status(db, campaign, feature, ok=True):
    if not feature:
        return
    db.refresh(feature)
    if feature.revision != campaign.feature_revision:
        return
    from app.services.marketing_status import content_inventory
    db.flush()
    siblings = db.query(MarketingCampaign).filter_by(feature_id=feature.id, feature_revision=feature.revision).all()
    attention = any(v["status"] in (*PENDING, "failed", "review") for v in content_inventory(feature, siblings).values())
    finished = ok and not attention
    update_feature_if_current(db, campaign, tag="Done" if finished else "In pipeline",
                              sheet_status="Completed" if finished else "In Progress", updated_at=datetime.utcnow())


CAMPAIGN_STEPS = {
    "research": "Reading the feature's code context",
    "brief": "PMM brief",
    "decision": "PMM decision",
    "save": "Saving the PMM decision",
    "formats": "Content production",
    "finish": "Finishing the campaign",
}
RETRY_NOTE = "Saved decisions and finished formats are reused on retry."


def campaign_failure(step, exc):
    """The campaign error shown in the UI: which step failed and why in plain words. The raw error is logged and goes
    to the team (app/failures.py), never to the page."""
    from app.failures import capture

    label = CAMPAIGN_STEPS.get(step, "Campaign")
    failure = capture(exc, where=f"campaign {step}")
    detail = error_detail(exc)
    if step in {"brief", "decision"} and isinstance(exc, ValueError) and not isinstance(exc, LLMJsonError):
        if "quote" in detail.lower() or "evidence" in detail.lower():
            why = ("the AI could not back its claims with exact quotes from the feature's use case or code evidence "
                   "after 3 tries. Write a fuller use case, or pick a stronger model for the Marketing route, then retry")
        else:
            why = "the AI's answer was not usable after 3 tries. Retry, or pick a stronger model for the Marketing route"
    else:
        why = failure.message
    return f"{label} failed: {why.rstrip('.')}. {RETRY_NOTE}"

LOG_LIMIT = 200


def note(content: dict, step: str, stage: str, error: str = "") -> None:
    """Append one entry to the campaign's own execution log (content["log"]), newest last."""
    entries = content.setdefault("log", [])
    last = entries[-1] if entries else None
    if last and last.get("step") == step and last.get("stage") == stage and not error:
        return  # progress callbacks repeat the same stage; keep one line per change
    entry = {"at": datetime.utcnow().isoformat(timespec="seconds"), "step": step, "stage": stage}
    if error:
        entry["error"] = error_detail(error, 400)
    entries.append(entry)
    del entries[:-LOG_LIMIT]


def logged(content: dict, set_step):
    """The run's step callback, also recording every stage change in the campaign log."""
    def record(name, payload):
        data = payload if isinstance(payload, dict) else {}
        note(content, name, str(data.get("stage") or data.get("status") or ""), str(data.get("error") or ""))
        set_step(name, payload)
    return record


def produce(db, campaign, set_step=lambda *a: None):
    from app.services import marketing
    from app.services.marketing_content import write_format, render_format
    folder = marketing.CAMPAIGN_DIR / str(campaign.id)
    folder.mkdir(parents=True, exist_ok=True)
    content = dict(campaign.content or {"version": 2, "formats": {}})
    content["log"] = list(content.get("log") or [])
    set_step = logged(content, set_step)
    note(content, "run", "retry" if content["log"] else "started")
    feature = db.get(MarketingFeature, campaign.feature_id)
    errors = []
    step = ""
    try:
        if feature and feature.status == "dismissed":
            campaign.status = "cancelled"
            db.commit()
            return {"ok": True, "campaign_id": campaign.id}
        campaign.error = ""
        campaign.updated_at = datetime.utcnow()
        if not content.get("decision"):
            campaign.status = "planning"
            db.commit()
            step = "research"
            brief = research_feature(db, campaign.feature_snapshot)
            campaign.feature_snapshot = brief
            db.commit()
            requested = content.get("requested_formats")
            step = "brief" if requested else "decision"
            # Chosen content types skip the format decision; the PMM only writes their brief.
            set_step("brief" if requested else "manager", {"status": "running", "feature": brief["name"]})
            if requested:
                prompt, schema = BRIEF_PROMPT, FeatureBrief.model_json_schema()
                validate = lambda raw: validate_brief(raw, evidence_text(brief), requested)
            else:
                prompt, schema = MANAGER_PROMPT, Decision.model_json_schema()
                validate = lambda raw: validate_decision(raw, evidence_text(brief))
            from app.services.content_rules import rules_text
            prompt = rules_text() + prompt  # AC-4589: the shared content rules come first and win
            payload = {"feature": brief, "evidence": evidence_text(brief), "schema": schema, "requested_formats": requested}
            if content.get("user_prompt"):
                payload["operator_request"] = content["user_prompt"]
            previous, repair = None, ""
            for attempt in range(3):
                request = {**payload, "previous": previous, "repair": repair}
                raw = chat_json("marketing_manager", prompt, request,
                                max_chars=len(json.dumps(request)) + 1000, timeout=180, reasoning_effort="high")
                try:
                    if isinstance(raw, dict):
                        raw = {**raw, "evidence_quotes": bind_evidence_quotes(raw.get("evidence_quotes"), evidence_sources(brief))}
                    content["decision"] = validate(raw)
                    if any(not any(q in s for s in evidence_sources(brief)) for q in content["decision"]["evidence_quotes"]):
                        raise ValueError("Quotes must not cross source boundaries.")
                    break
                except ValueError as exc:
                    if attempt == 2:
                        raise
                    previous, repair = raw, str(exc)
            note(content, "brief" if requested else "decision", "brief ready" if requested else content["decision"]["verdict"])
            campaign.content = dict(content)
            if feature and not content.get("requested_formats"):
                update_feature_if_current(db, campaign, decision=content["decision"])
            db.commit()
        step = "save"
        decision = content["decision"]
        (folder / "pmm-decision.json").write_text(json.dumps(decision, indent=2), encoding="utf-8")
        if not any(a["filename"] == "pmm-decision.json" for a in campaign.assets):
            campaign.assets = [*campaign.assets, {"filename": "pmm-decision.json", "mime": "application/json", "channel": "strategy"}]
            db.commit()
        if decision["verdict"] != "approve":
            campaign.status = "skipped" if decision["verdict"] == "skip" else "deferred"
            campaign.error = ""
            note(content, "run", campaign.status)
            campaign.content = dict(content)
            if feature and not content.get("requested_formats"):
                update_feature_if_current(db, campaign, tag="Not selected",
                                          sheet_status="Not started", updated_at=datetime.utcnow())
            db.commit()
            from app.services.gsheets import best_effort_push
            db.expire_all()  # push what is in the database now, not this worker's older copies
            best_effort_push(db)
            return {"ok": True, "campaign_id": campaign.id, "verdict": decision["verdict"]}
        step = "formats"
        errors = produce_formats(db, campaign, content, folder, set_step)
        step = "finish"
        campaign.status = "uploading"
        db.commit()
        set_step("drive", {"status": "running", "feature": campaign.feature_snapshot["name"]})
        # Successful formats are delivered even when another format fails.
        drive_error = ""
        try:
            marketing.upload_campaign(db, campaign)
        except Exception as exc:
            log.exception("Marketing campaign %s files stayed local", campaign.id)
            drive_error = f"Files are saved locally; Drive upload failed: {describe_error(exc).rstrip('.')}. Retry to upload them."
        review = marketing.awaiting_review(campaign)
        narration = marketing.awaiting_narration(campaign)
        campaign.status = "partial" if errors or drive_error else "narration" if narration else "review" if review else "completed"
        campaign.error = "Needs retry: " + ", ".join(errors) if errors else drive_error
        campaign.updated_at = datetime.utcnow()
        note(content, "run", campaign.status, campaign.error)
        campaign.content = dict(content)
        sync_feature_status(db, campaign, feature, ok=not errors and not drive_error)
        db.commit()
        from app.services.gsheets import best_effort_push
        db.expire_all()  # push what is in the database now, not this worker's older copies
        best_effort_push(db)
        return {"ok": not errors and not drive_error, "campaign_id": campaign.id, "error": campaign.error, "awaiting_review": review}
    except Exception as exc:
        db.rollback()
        log.exception("PMM campaign %s failed at %s", campaign.id, step or "start")
        campaign.status = "partial" if content.get("decision") else "failed"
        campaign.error = campaign_failure(step, exc)
        campaign.updated_at = datetime.utcnow()
        note(content, step or "run", "failed", campaign.error)
        campaign.content = dict(content)
        db.commit()
        return {"ok": False, "campaign_id": campaign.id, "error": campaign.error}


def drain_queue(db, set_step=lambda *a: None):
    from app.services.marketing import produce_campaign
    from sqlalchemy.orm import sessionmaker
    with exclusive("production") as acquired:
        if not acquired:
            return {"ok": True, "message": "Another marketing worker is processing the saved queue."}
        results, submitted, running = [], set(), {}
        events = Queue()
        factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

        def run_campaign(campaign_id):
            # Campaigns own sessions; the job progress callback stays on its owner thread.
            from app.services import repos
            with factory() as session:
                row = session.get(MarketingCampaign, campaign_id)
                feature = session.get(MarketingFeature, row.feature_id) if row is not None and row.feature_id else None
                # Research, release notes and the Drive subfolder use the feature's own repository.
                with repos.use_repository(repos.get_repository(session, feature.repository_id if feature else 0)):
                    return produce_campaign(session, row, lambda name, value: events.put((f"{campaign_id}:{name}", value)))

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="marketing-campaign") as executor:
            while True:
                db.expire_all()
                pending = db.query(MarketingCampaign.id).filter(MarketingCampaign.status.in_(PENDING)).order_by(MarketingCampaign.id).all()
                for (campaign_id,) in pending:
                    if campaign_id not in submitted and len(running) < 2:
                        submitted.add(campaign_id)
                        running[campaign_id] = executor.submit(run_campaign, campaign_id)
                for campaign_id, future in list(running.items()):
                    if future.done():
                        results.append(future.result())
                        del running[campaign_id]
                        set_step("progress", {"status": "running", "count": len(results)})
                try:
                    name, value = events.get(timeout=0.2 if running else 0)
                    set_step(name, value)
                except Empty:
                    if not running and all(cid in submitted for (cid,) in pending):
                        break
            db.expire_all()
        failed = [r for r in results if not r["ok"]]
        # Name each failing campaign and its reason, so the run itself shows the cause.
        error = ""
        if failed:
            causes = "; ".join(f"campaign {r.get('campaign_id')}: {r.get('error') or 'failed'}" for r in failed[:3])
            more = f" (+{len(failed) - 3} more)" if len(failed) > 3 else ""
            error = f"Some campaigns need attention; completed formats are saved. {causes}{more}"
        return {"ok": not failed, "campaigns": results, "error": error}


def schedule_pending(db):
    from app.services.jobs import enqueue
    if db.query(MarketingCampaign).filter(MarketingCampaign.status.in_(PENDING)).first():
        return enqueue(db, "marketing", trigger="recovery")
    return None


def refresh_marketing_repository(db, set_step=None, *, seed: bool = False):
    """The current repository's marketing pass (`repos.use_repository`): pull its Google Sheet tab,
    discover sellable released capabilities in its code, then write both stores. Production stays manual."""
    from app.services.marketing import hide_unsellable_features, seed_mastersheet
    from app.services import gsheets
    seeded = seed_mastersheet(db) if seed else {"ok": True, "added": 0, "skipped": True}
    incoming = gsheets.pull_into(db)
    filtered = hide_unsellable_features(db)
    result = discover_released_features(db, set_step)
    after = hide_unsellable_features(db)
    # A failed read must not overwrite newer sheet edits with our stale local copy.
    outgoing = gsheets.push_from(db) if incoming.get("ok") else {"ok": False, "skipped": True,
        "error": "Sheet write deferred until its changes can be read successfully."}
    names = list(dict.fromkeys(filtered.get("names", []) + after.get("names", [])))
    errors = [part.get("error") for part in (result, incoming, outgoing) if part.get("error")]
    result["seed"] = seeded
    result["sheet_pull"] = incoming
    result["sheet_push"] = outgoing
    result["filtered"] = {"hidden": filtered["hidden"] + after["hidden"], "names": names,
                          "modules_cleaned": filtered.get("modules_cleaned", 0) + after.get("modules_cleaned", 0)}
    result["ok"] = bool(result.get("ok", True) and incoming.get("ok", True) and outgoing.get("ok", True))
    result["error"] = " ".join(errors)
    result["production"] = {"ok": True, "campaigns": [], "message": "Start a feature from the mastersheet to run the pipeline."}
    result["production_job_id"] = None
    return result


def refresh_marketing(db, set_step=None):
    """The marketing pass for each tracked repository (Sheet tab, discovery, Sheet tab). One repository's
    failure never stops the others; the result lists each repository's own outcome."""
    from app.services import repos
    targets = repos.work_targets(db)
    if not targets:
        return {"ok": True, "count": 0, "repositories": [],
                "message": "No repository is tracked. Turn one on in Settings → Repositories."}
    parts = []
    for index, repo in enumerate(targets):
        with repos.use_repository(repo):
            try:
                part = refresh_marketing_repository(db, set_step, seed=index == 0)
            except Exception as exc:
                db.rollback()
                log.exception("marketing pass of repository %s failed", getattr(repo, "name", "local"))
                part = {"ok": False, "error": f"Marketing step failed: {describe_error(exc)}."}
        parts.append({"repository_id": getattr(repo, "id", None), "repository": getattr(repo, "name", "") or "Local checkout", **part})
    return _combined(parts)


def _combined(parts: list[dict]) -> dict:
    """Several repositories' marketing results as one. With one repository its own result is returned as is."""
    if len(parts) == 1:
        return {**parts[0], "repositories": [dict(parts[0])]}
    errors = [f"{part['repository']}: {part['error']}" for part in parts if part.get("error")]
    return {"ok": all(part.get("ok", True) for part in parts), "count": sum(int(part.get("count") or 0) for part in parts),
            "error": " ".join(errors), "repositories": parts}


def sync_released_features(db, set_step=lambda *a: None):
    """Manual "Fetch released features": for each tracked repository, fetch its branches, then run the same
    marketing pass as the Daily sync. Each repository's outcome is listed in the result."""
    from app.services import repos
    from app.services.codebase import list_recent_branches
    targets = repos.work_targets(db)
    if not targets:
        return {"ok": True, "count": 0, "repositories": [],
                "message": "No repository is tracked. Turn one on in Settings → Repositories."}
    parts, blocked = [], False
    for index, repo in enumerate(targets):
        name = getattr(repo, "name", "") or "Local checkout"
        with repos.use_repository(repo):
            try:
                fetched = list_recent_branches(fetch=True)
                remote_error = fetched.get("error") or ("Remote fetch blocked; local release history may be stale."
                                                        if fetched.get("remote_blocked") else "")
                blocked = blocked or bool(fetched.get("remote_blocked"))
                part = refresh_marketing_repository(db, set_step, seed=index == 0)
                if remote_error:
                    part["ok"] = False
                    part["error"] = " ".join(filter(None, [remote_error, part.get("error")]))
            except Exception as exc:
                db.rollback()
                log.exception("feature discovery of repository %s failed", name)
                part = {"ok": False, "error": f"Feature discovery failed: {describe_error(exc)}."}
        parts.append({"repository_id": getattr(repo, "id", None), "repository": name, **part})
        set_step(f"repository:{getattr(repo, 'id', 0) or 0}", {"status": "done", "repository": name,
                 "ok": bool(part.get("ok", True)), "count": int(part.get("count") or 0), "error": part.get("error") or ""})
    return {**_combined(parts), "remote_blocked": blocked}


def start_recovery_worker():
    """Pending campaigns are re-queued per workspace by the worker on start and by scheduler maintenance."""
    from app.database import SessionLocal
    with SessionLocal() as db:
        schedule_pending(db)
