"""Is a Market watch item relevant to this workspace's market?

A deterministic score, so the same item always gets the same answer, works on items stored before this
check existed, and needs no model call. Each topic counts once; an item must hit a *core* topic (the core
market or a named competitor) to be shown by default.

The topics are the workspace's own (`market_topics`, Settings → Market watch; AC-4640): plain words, never regular
expressions. A workspace without topics is scored against its own product profile (`profile_topics`: product
description and industries), so no workspace is scored against another's market. Nothing here names a market.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache

log = logging.getLogger(__name__)

STOPWORDS = frozenset("""a an and the for of to in on with by from as at or our your their its is are be we you they it this that
platform product products software tool tools solution solutions service services app apps based using use new best""".split())
# Clearly off-topic coverage that keyword overlap must not rescue.
OFF_TOPIC = re.compile(
    r"\b(cricket|football|ipl|nba|nfl|olympics|bollywood|movie|box office|celebrity|horoscope|recipe|weather|"
    r"crypto(?:currency)?|bitcoin|stock price|share price|sensex|nifty|quarterly results|q[1-4] results|dividend|"
    r"election|lottery)\b", re.I)

# A rival's own posts that are not product or market news (hiring, culture, events housekeeping).
OWN_NOISE = re.compile(r"\b(hiring|careers?|join (?:our|the) team|offsite|team outing|culture|life at|internship|holiday|"
                       r"employee|anniversary celebration|meet the team)\b", re.I)

# Words that make a rival's own post an announcement rather than a guide or opinion piece.
ANNOUNCEMENT = re.compile(r"\b(introduc\w*|launch\w*|announc\w*|releas\w*|now available|new in|what.s new|changelog|"
                          r"partner\w*|raises?|raised|funding|invest\w*|series [a-e]\b|acqui\w*|pricing|integrat\w*|available (?:on|in)|update[sd]?)\b", re.I)

SHOW_AT = 30      # shown by default (with an anchor topic)
STORE_AT = 15     # below this, not even stored (clearly unrelated)
COMPETITOR_BONUS = 35
CORE_WITH_BONUS = 20  # a topic that counts as core only next to one of its `core_with` words

# Limits for what a workspace may save (Settings → Market watch).
MAX_TOPICS = 30
MAX_POINTS = 100  # points one topic may add (an item's score is capped at 100 too)
MAX_WORDS = 80
MAX_WORD_CHARS = 60
WORD_RE = re.compile(r"[\w][\w .&+'/-]{0,58}\*?", re.UNICODE)


@dataclass
class Market:
    """What a workspace watches: its topics and its news settings (all its own data)."""

    topics: list[dict] = field(default_factory=list)
    ambiguous_names: set[str] = field(default_factory=set)
    news_terms: list[str] = field(default_factory=list)
    news_region: str = ""


def clean_word(raw) -> str:
    """One plain word or phrase as stored ("" when it is not usable): lower case, single spaces, an optional
    trailing * (any ending)."""
    word = " ".join(str(raw or "").lower().split())
    return word if WORD_RE.fullmatch(word) else ""


def word_pattern(word: str) -> str:
    """A plain word or phrase as a regular expression: case-insensitive whole words; a space or hyphen also matches
    the other or nothing ("call center" finds call-center and callcenter); each word may take a plural s/es; a
    trailing * matches any ending ("bank*" finds banking)."""
    star = word.endswith("*")
    tokens = [t for t in re.split(r"[\s-]+", word.rstrip("*")) if t]
    if not tokens:
        return ""
    parts = [re.escape(t) + ("" if star and i == len(tokens) - 1 else "(?:s|es)?") for i, t in enumerate(tokens)]
    return r"[\s-]?".join(parts) + (r"\w*" if star else "")


def words_regex(words) -> re.Pattern | None:
    patterns = [word_pattern(w) for w in dict.fromkeys(clean_word(w) for w in words or []) if w]
    patterns = [p for p in patterns if p]
    if not patterns:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(sorted(patterns, key=len, reverse=True)) + r")(?!\w)", re.I)


@dataclass
class Relevance:
    score: int
    reasons: list[str]
    relevant: bool

    @property
    def why(self) -> str:
        return " · ".join(self.reasons[:3])


@lru_cache(maxsize=32)
def _compiled(topics_key: tuple) -> list[tuple[str, int, bool, re.Pattern, re.Pattern | None]]:
    out = []
    for label, weight, core, words, core_with in topics_key:
        pattern = words_regex(words)
        if pattern is not None:
            out.append((label, weight, core, pattern, words_regex(core_with)))
    return out


def _phrases(text: str) -> list[str]:
    """Short phrases of a profile field ("HR software for payroll and onboarding" → payroll, onboarding, hr software)."""
    out: list[str] = []
    for part in re.split(r"[,;/()\n]|\band\b|\bfor\b|\bwith\b|\bor\b", str(text or "").lower()):
        words = [w for w in re.findall(r"[a-z0-9][a-z0-9+&.-]*", part) if w not in STOPWORDS and len(w) > 1]
        if words and len(words) <= 3:
            phrase = " ".join(words)
            if len(phrase) >= 3 and phrase not in out:
                out.append(phrase)
    return out[:24]


def profile_topics(profile: dict | None = None) -> list[dict]:
    """A workspace's market from its own product profile, for workspaces without topics of their own: its product
    description is the core topic, its industries a supporting one. Also offered as a start in Settings."""
    if profile is None:
        try:
            from app.services.profile import load_profile

            profile = load_profile()
        except Exception:
            profile = {}
    market = _phrases(" , ".join(str(profile.get(k) or "") for k in ("product_description", "product_modules", "pm_personas")))
    industries = _phrases(str(profile.get("industries") or ""))
    topics = []
    if market:
        topics.append({"label": "Your market", "weight": 35, "core": True, "words": market, "core_with": []})
    if industries:
        topics.append({"label": "Your industries", "weight": 15, "core": False, "words": industries, "core_with": []})
    return topics


def clean_topic(raw: dict) -> dict | None:
    """A topic as stored, or None when it has no label or no usable words."""
    label = " ".join(str(raw.get("label") or "").split())[:80]
    words = [w for w in dict.fromkeys(clean_word(w) for w in raw.get("words") or []) if w][:MAX_WORDS]
    core_with = [w for w in dict.fromkeys(clean_word(w) for w in raw.get("core_with") or []) if w][:MAX_WORDS]
    if not label or not words:
        return None
    try:
        weight = max(0, min(MAX_POINTS, int(raw.get("weight", 20))))
    except (TypeError, ValueError):
        weight = 20
    return {"label": label, "weight": weight, "core": bool(raw.get("core")), "words": words, "core_with": core_with}


def clean_settings(raw: dict | None) -> dict:
    """News settings as stored: lower-case names that are also everyday words, plain news words, a 2-letter region."""
    raw = raw or {}
    region = str(raw.get("news_region") or "").upper()
    return {
        "ambiguous_names": [w for w in dict.fromkeys(" ".join(str(n or "").lower().split())[:MAX_WORD_CHARS] for n in raw.get("ambiguous_names") or []) if w],
        "news_terms": [w for w in dict.fromkeys(" ".join(str(t or "").split()) for t in raw.get("news_terms") or []) if re.fullmatch(r"[\w .&+-]{1,40}", w)],
        "news_region": region if re.fullmatch(r"[A-Z]{2}", region) else "",
    }


def workspace_settings(db=None) -> dict:
    """The current workspace's news settings (its `market_*` columns); empty without a workspace."""
    from app import context
    from app.connections import store

    if context.current() is None:
        return clean_settings({})
    own = db is None
    if own:
        from app.database import SessionLocal

        db = SessionLocal()
    try:
        ws = store.workspace_row(db)
        return clean_settings({"ambiguous_names": ws.market_ambiguous_names, "news_terms": ws.market_news_terms,
                               "news_region": ws.market_news_region})
    except Exception:
        log.exception("market watch settings could not be read")
        return clean_settings({})
    finally:
        if own:
            db.close()


def load_market(db=None) -> Market:
    """The current workspace's market: its topics (else its profile's) and news settings."""
    try:
        from app.services.profile import load_profile

        profile = load_profile()
    except Exception:
        profile = {}
    topics: list[dict] = []
    if db is not None:
        from app.models import MarketTopic

        try:
            rows = db.query(MarketTopic).order_by(MarketTopic.position, MarketTopic.id).all()
        except Exception:
            log.exception("market topics could not be read")
            rows = []
        topics = [t for t in (clean_topic({"label": r.label, "weight": r.weight, "core": r.core, "words": r.words,
                                           "core_with": r.core_with}) for r in rows) if t]
    settings = workspace_settings(db)
    return Market(topics=topics or profile_topics(profile), ambiguous_names=set(settings["ambiguous_names"]),
                  news_terms=settings["news_terms"], news_region=settings["news_region"])


def _topics(topics: list[dict] | None) -> list[tuple[str, int, bool, re.Pattern, re.Pattern | None]]:
    rows = topics if topics is not None else profile_topics()
    key = tuple((r["label"], int(r.get("weight", 20)), bool(r.get("core")), tuple(r.get("words") or ()), tuple(r.get("core_with") or ()))
                for r in rows if r.get("words"))
    return _compiled(key)


def name_patterns(names: list[str], ambiguous: set[str] | None = None) -> re.Pattern | None:
    """Competitor names and aliases that prove a mention on their own. `ambiguous`: the workspace's names that are
    also everyday words ("bland", "air"); alone they prove nothing."""
    skip = {a.lower() for a in (ambiguous or set())}
    usable = []
    for name in names:
        clean = " ".join(str(name or "").split())
        if not clean or clean.lower() in skip:
            continue
        usable.append(re.escape(clean))
    if not usable:
        return None
    return re.compile(r"(?<![\w.])(?:" + "|".join(sorted(set(usable), key=len, reverse=True)) + r")(?![\w])", re.I)


def assess(title: str, text: str = "", *, competitors: re.Pattern | None = None, own_source: bool = False,
           topics: list[dict] | None = None) -> Relevance:
    """Score one item. `own_source`: it came from a competitor's own blog or changelog (their product news)."""
    blob = f"{title or ''} {text or ''}"
    score = 0
    reasons: list[str] = []
    anchored = False
    for label, weight, core, pattern, core_with in _topics(topics):
        if pattern.search(blob):
            score += weight
            reasons.append(label)
            anchored = anchored or core
            # A topic that counts as core only next to its context words (e.g. a regulation next to the activity it rules).
            if core_with is not None and core_with.search(blob):
                score += CORE_WITH_BONUS
                anchored = True
    # A rival's own post always names the rival; that is not news by itself.
    mention = competitors.search(blob) if competitors and not own_source else None
    if mention:
        score += COMPETITOR_BONUS
        reasons.insert(0, f"Mentions {mention.group(0)}")
        anchored = True
    if own_source and ANNOUNCEMENT.search(title or "") and not OWN_NOISE.search(title or ""):
        # The rival's own announcement (launch, release, pricing, funding, partnership) is competitive news.
        score += SHOW_AT
        reasons.insert(0, "Competitor announcement")
        anchored = True
    elif own_source:
        # Their other posts (guides, opinion, SEO articles) count like any other article.
        score += 10
    if OFF_TOPIC.search(title or ""):
        score -= 50
        anchored = False
    score = max(0, min(100, score))
    return Relevance(score=score, reasons=reasons, relevant=anchored and score >= SHOW_AT)
