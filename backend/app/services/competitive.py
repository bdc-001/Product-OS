"""Competitor radar, parity matrix, pricing watch, and market sensing."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from datetime import datetime
from html.parser import HTMLParser
from html import unescape
from urllib.parse import urlparse, urljoin

from sqlalchemy.orm import Session

from app.errors import error_detail
from app.clients.http import UnsafeURL, fetch_public
from app.clients.jira import primary_project
from app.clients.llm import LLMClient
from app.models import (
    Competitor,
    CompetitorSignal,
    MarketSignal,
    MarketWatch,
    ParityCapability,
    PricingSnapshot,
)
from app.services.time_window import now_local

log = logging.getLogger(__name__)

USER_AGENT = "SourabhBot-PM-Platform/1.0 (+local; public-page fetch)"

# The AI radar every workspace gets: model and speech news that changes what a voice/CX agent can do.
# Generic AI chatter (viral repos, agent frameworks, Hacker News) is not watched; items are also checked
# for relevance before they are stored or shown (services/news_relevance.py). Rivals, capabilities and
# industry watches are the workspace's own rows; its market (topics, news words, region) is `news_relevance.load_market`.
DEFAULT_WATCHES: list[dict] = [
    {"category": "ai", "name": "OpenAI", "url": "https://openai.com/news/rss.xml", "notes": "Official model and product launches"},
    {"category": "ai", "name": "Google AI", "url": "https://blog.google/technology/ai/rss/", "notes": "Gemini, speech and audio models"},
    {"category": "ai", "name": "Anthropic / Claude",
     "url": "https://news.google.com/rss/search?q=Anthropic+Claude+(model+OR+API+OR+release+OR+launch)&hl=en-US&gl=US&ceid=US:en", "notes": "Claude model and API releases"},
    {"category": "ai", "name": "Hugging Face", "url": "https://huggingface.co/blog/feed.xml", "notes": "Open models, including speech and audio"},
    {"category": "ai", "name": "Voice and speech models",
     "url": "https://news.google.com/rss/search?q=(%22speech-to-text%22+OR+%22text-to-speech%22+OR+%22speech+model%22+OR+%22voice+model%22+OR+%22audio+model%22)+(launch+OR+release+OR+open-source)&hl=en-US&gl=US&ceid=US:en", "notes": "Speech-to-text, text-to-speech and realtime voice model releases"},
    {"category": "ai", "name": "Realtime voice agent tech",
     "url": "https://news.google.com/rss/search?q=%22realtime+API%22+OR+%22voice+agent%22+latency+OR+%22speech-to-speech%22+OR+LiveKit+OR+Pipecat&hl=en-US&gl=US&ceid=US:en", "notes": "Low-latency voice agent stacks and APIs"},
]

# Generic sources earlier versions watched. Switched off in existing workspaces (data is kept).
RETIRED_DEFAULT_WATCHES = {"Simon Willison", "Latent Space", "Viral GitHub / open-source AI", "Agent stacks & setups",
                           "New models & releases", "How builders use AI", "Hacker News AI"}

TAG_KEYWORDS = {
    "pricing": ("pricing", "price", "plan", "package", "seat", "add-on", "addon", "tier", "free trial"),
    "positioning": ("announce", "launch partnership", "rebrand", "position", "market", "leader", "g2"),
    "shipping": ("ship", "release", "changelog", "new feature", "now available", "ga ", "generally available"),
    "feature_parity": ("ai", "assist", "transcription", "coaching", "qa", "analytics", "crm", "whatsapp", "saml", "sso"),
}

# Publisher spam / fraud hosts — never ingest or show (Google News titles often append the source name).
BLOCKED_NEWS_DOMAINS = {
    "losgatan.com",
    "www.losgatan.com",
}
BLOCKED_NEWS_MARKERS = (
    "los gatan",
    "losgatan.com",
    "buy github stars",
    "buy github followers",
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.parts: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg", "nav", "header", "footer"}:
            self._skip += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg", "nav", "header", "footer"} and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        text = (data or "").strip()
        if not text:
            return
        if self._in_title and not self.title:
            self.title = text[:240]
        if self._skip:
            return
        self.parts.append(text)


def _now() -> datetime:
    """Naive UTC, like every other stored timestamp."""
    return datetime.utcnow()


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug[:64] or "rival"


def _hash_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", errors="ignore")).hexdigest()[:40]


def _strip_html(html: str) -> tuple[str, str]:
    parser = _TextExtractor()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        pass
    body = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    return parser.title.strip(), body[:12000]



class _ArticleLinks(HTMLParser):
    """Extract article permalinks from official listing pages, excluding navigation."""
    def __init__(self, base):
        super().__init__()
        self.base, self.href, self.words, self.items = base, "", [], []
        self.description = ""
    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            meta = dict(attrs)
            if meta.get("name", meta.get("property", "")) in {"description", "og:description"}:
                self.description = meta.get("content", "")
        if tag == "a":
            self.href = urljoin(self.base, dict(attrs).get("href", ""))
            self.words = []
    def handle_data(self, data):
        if self.href: self.words.append(data.strip())
    def handle_endtag(self, tag):
        if tag != "a" or not self.href: return
        title = re.sub(r"\s+", " ", " ".join(self.words)).strip()
        url = urlparse(self.href)
        base = urlparse(self.base)
        if (url.scheme in {"http", "https"} and url.netloc == base.netloc
            and url.path.rstrip("/") != base.path.rstrip("/")
            and re.search(r"/(blogs?|news|changelog|updates|releases)/.+", url.path)
            and not re.search(r"/(tag|category|author|page)/", url.path)
            and len(title) > 24 and len(title) < 400
            and self.href not in {i["url"] for i in self.items}):
            self.items.append({"title": title, "url": self.href, "summary": ""})
        self.href = ""


def feature_evidence(row):
    text = f"{row.title} {row.summary} {row.raw_excerpt or ''}".lower()
    voice = bool(re.search(r"voice|phone|calling|speech|telephony|ivr|sip|latency|interrupt", text))
    omni = bool(re.search(r"omnichannel|multi.channel|orchestrat|workflow|whatsapp|sms|journey|handoff|handover", text))
    focus = (["Voicebots"] if voice else []) + (["Omnichannel orchestration"] if omni else [])
    if not focus: focus = ["Platform"]
    path = urlparse(row.url or "").path.rstrip("/")
    snapshot = row.source in {"website", "pricing", "g2"} or path in {"", "/blog", "/blogs", "/news", "/resources/blog"}
    announcement = not snapshot and bool(re.search(r"\b(launch(?:es|ed|ing)?|introducing|release(?:s|d)?|now available|new feature|changelog|what.s new)\b", f"{row.title} {row.summary}".lower()))
    state = "Release announcement" if announcement else "Feature signal" if row.tag == "feature_parity" or row.source == "changelog" else "Market update"
    product = _product()
    return {"focus": focus, "release_status": state, "is_feature": announcement or row.tag == "feature_parity" or row.source == "changelog", "is_snapshot": snapshot,
            "product_relevance": f"Evaluate channel continuity, journey triggers, and human handoff in {product}." if omni else f"Evaluate voice quality, call automation, and agent reliability in {product}." if voice else f"Review platform impact before adding this to the {product} roadmap."}


def ai_capability(title, summary):
    """Classify AI radar items for a product builder exploring what to try next."""
    text = f"{title} {clean_summary(summary)}".lower()
    if re.search(
        r"funding grants|supporting.*journalism|support journalism|sponsorship|"
        r"crossword|olympics|\bnba\b|\bnfl\b|stock price|earnings|dividend|"
        r"weather forecast|horoscope",
        text,
    ):
        return None
    # Pure policy / markets chatter without a builder hook
    if re.search(r"\b(ai policy|regulation|congress|senate|lobbying|antitrust|stock|ipo)\b", text) and not re.search(
        r"\b(model|api|sdk|github|agent|open.?source|mcp|hermes|openclaw)\b", text
    ):
        return None
    if not re.search(
        r"\b(ai|llm|gpt|claude|gemini|llama|mistral|anthropic|openai|hugging.?face|"
        r"model|agent|github|open.?source|open.?weight|rag|mcp|hermes|openclaw|"
        r"langgraph|crewai|autogen|ollama|vllm|fine.?tun|voice|speech|codex|"
        r"cursor|copilot|tool.?use|multimodal|reasoning)\b",
        text,
    ):
        return None

    if re.search(r"speech|voice|audio|tts|asr|text-to-speech|speech-to-text|realtime", text) and re.search(r"model|release|launch|api|open.?source", text):
        news_tag = "Voice & speech"
    elif re.search(r"\b(github|stars|trending|viral.?repo|open.?source|hugging.?face)\b", text) and re.search(
        r"\b(repo|project|library|framework|stars|trending|space)\b", text
    ):
        news_tag = "Viral repo"
    elif re.search(
        r"\b(hermes|openclaw|open.?webui|aider|continue\.dev|langgraph|crewai|autogen|"
        r"ollama|self.?host|local.?llm|agent.?framework|mcp\b|tool.?calling|setup|stack|harness)\b",
        text,
    ):
        news_tag = "Agent setup"
    elif re.search(
        r"\b(gpt-?\d|claude\s?(?:3|4|sonnet|opus|haiku)|gemini|llama\s?\d|mistral|"
        r"sonnet|opus|flash|o[13]\b|frontier model|foundation model|language model|"
        r"new(?:\s+\w+){0,3}\s+model|model (?:release|launch|drop|announc)|open.?weight|"
        r"fine.?tun(?:ing|e)|training a .+ model)\b",
        text,
    ):
        news_tag = "New model"
    elif re.search(r"\b(research|paper|arxiv|clinical.*study|benchmark study|\bresearch\b)\b", text):
        news_tag = "Research"
    elif re.search(r"\b(sdk|api\b|eval|benchmark|observability|vector|embedding|inference|vllm|tokenizer|devtools|kernel|webgpu)\b", text):
        news_tag = "Tooling"
    else:
        news_tag = "Builder pattern"

    area = (
        "Voice & audio"
        if re.search(r"voice|speech|audio|phone.?agent|tts|asr", text)
        else "Agents & tools"
        if re.search(r"agent|tool|mcp|hermes|openclaw|coding|codex|workflow", text)
        else "Open source"
        if re.search(r"github|open.?source|open.?weight|hugging.?face|ollama", text)
        else "Multimodal"
        if re.search(r"image|video|multimodal|vision", text)
        else "Models & reasoning"
    )
    maturity = (
        "Research"
        if re.search(r"\bresearch\b|benchmark|experiment|arxiv|clinical.*study", text)
        else "Preview / upcoming"
        if re.search(r"preview|coming soon|early access|waitlist|beta|alpha", text)
        else "Try now"
        if news_tag in {"Viral repo", "Agent setup", "Tooling"}
        else "Announcement"
    )
    product = _product()
    lens = {
        "Voice & speech": f"Test it on real calls: accuracy on your customers' accents and languages, latency and interruptions — could it improve {product}'s voice agents?",
        "New model": f"Skim capabilities vs cost/latency — could this upgrade {product}'s models, reasoning, or BYOK options?",
        "Viral repo": f"Clone or star it this week. Note what builders are copying and whether {product} should ship a similar pattern.",
        "Agent setup": "Worth a weekend spike: does this stack change how we build agents or local demos?",
        "Builder pattern": f"Product pattern to borrow — map it to a {product} epic or discard with a one-line reason.",
        "Tooling": f"Check if this speeds evals, observability, or agent tooling in the {product} stack.",
        "Research": "Watch only unless it unlocks a concrete product bet in the next quarter.",
    }.get(news_tag, f"Decide if this is worth exploring for {product} this week.")
    return {"ai_area": area, "maturity": maturity, "news_tag": news_tag, "product_relevance": lens}


_STOP = set("a an the and or of for to in on at by with from as is are was be its it this that new how what why into over under vs".split())


def _story_words(title: str) -> set[str]:
    # Google News appends " - Publisher"; the same story from five outlets should read as one.
    head = re.sub(r"\s+-\s+[^-]{2,60}$", "", title or "").lower()
    return {w for w in re.findall(r"[a-z0-9.]+", head) if w not in _STOP and len(w) > 1}


def _collapse_similar(rows: list[dict]) -> list[dict]:
    """Keep the newest copy of a story covered by several outlets; `similar` counts the others."""
    kept: list[tuple[set, dict]] = []
    for row in rows:
        words = _story_words(row["title"])
        match = next((item for seen, item in kept if words and seen and len(words & seen) / len(words | seen) >= 0.45), None)
        if match is not None and not row.get("starred"):
            match["similar"] = match.get("similar", 0) + 1
            continue
        row["similar"] = 0
        kept.append((words, row))
    return [row for _, row in kept]


def _competitor_names(db) -> list[str]:
    names: list[str] = []
    for row in db.query(Competitor).filter(Competitor.active.is_(True)).all():
        names.append(row.name)
        names.extend(str(a) for a in (row.aliases or []))
    return names


def signal_feed(db, view="news", q="", rival=0, focus="all", offset=0, limit=20, snapshots=False, tag="all", starred_only=False, show_all=False):
    """The Market watch feed. Items not relevant to our market (services/news_relevance.py) are left out
    unless `show_all`; `hidden` counts them so the page can offer to show them."""
    from app.services.news_relevance import assess, name_patterns
    our_market = _market(db)
    rivals = name_patterns(_competitor_names(db), our_market.ambiguous_names)
    hidden = 0
    query = db.query(CompetitorSignal).join(Competitor, Competitor.id == CompetitorSignal.competitor_id).filter(Competitor.active.is_(True))
    if rival: query = query.filter(CompetitorSignal.competitor_id == rival)
    if q.strip():
        from sqlalchemy import or_
        needle = "%" + q.strip() + "%"
        query = query.filter(or_(CompetitorSignal.title.ilike(needle), CompetitorSignal.summary.ilike(needle), CompetitorSignal.competitor_name.ilike(needle)))
    rows = []
    seen = set()
    for row in query.order_by(CompetitorSignal.seen_at.desc(), CompetitorSignal.id.desc()).all():
        if is_blocked_news(row.title, row.summary, row.url or "", row.competitor_name or ""):
            continue
        evidence = feature_evidence(row)
        price_change = row.source == "pricing" and "changed" in row.title.lower()
        if evidence["is_snapshot"] and not snapshots and not price_change: continue
        if view == "features" and not evidence["is_feature"]: continue
        if focus != "all" and focus not in evidence["focus"]: continue
        key = (row.competitor_id, row.url or row.title)
        if key in seen: continue
        seen.add(key)
        rel = assess(row.title, f"{row.summary} {row.raw_excerpt or ''}", competitors=rivals, own_source=row.source in {"blog", "changelog"}, topics=our_market.topics)
        if price_change:
            rel.relevant = True
            rel.reasons.insert(0, "Pricing change")
        elif row.source == "news" and len(rel.reasons) < 2:
            # A news article that only names the rival (a stock-photo page, a passing mention) is not news about them.
            rel.relevant = False
        if not rel.relevant and not row.starred and not show_all:
            hidden += 1
            continue
        label = "Price Change" if price_change else "In the news" if row.source == "news" else "Feature Release" if evidence["release_status"] == "Release announcement" else "Pricing" if re.search(r"pric(?:e|ing)|cost|packaging", row.title.lower()) else "Feature Signal" if evidence["is_feature"] else "Industry News"
        rows.append({**signal_out(row), **evidence, "news_tag": label, "excerpt": row.raw_excerpt or row.summary,
                     **article_brief(row.title, row.raw_excerpt or row.summary, row.competitor_name or ""),
                     "relevance": rel.score, "relevant": rel.relevant, "why": rel.why})
    if view in {"ai", "industry"}: rows = []
    if view in {"ai", "industry", "all"} and not rival:
        market = db.query(MarketSignal).join(MarketWatch, MarketWatch.id == MarketSignal.watch_id).filter(MarketWatch.active.is_(True))
        if view == "ai": market = market.filter(MarketSignal.category == "ai")
        else: market = market.filter(MarketSignal.category != "ai")
        for item in market.order_by(MarketSignal.seen_at.desc()).all():
            if is_blocked_news(item.title, item.summary, item.url or "", item.source_name or ""):
                continue
            if q.lower().strip() not in f"{item.title} {item.summary} {item.source_name}".lower(): continue
            ai = ai_capability(item.title, item.summary) if item.category == "ai" else {}
            if ai is None: continue
            evidence = feature_evidence(type("Evidence", (), {"title":item.title, "summary":clean_summary(item.summary,item.title), "raw_excerpt":item.raw_excerpt, "url":item.url, "source":"article", "tag":"positioning"})())
            if view == "ai":
                # Product-builder focus: match product lenses loosely against the article text.
                blob = f"{item.title} {item.summary}".lower()
                if focus == "Voicebots" and not re.search(r"voice|speech|audio|phone|tts|asr|telephony", blob):
                    continue
                if focus == "Omnichannel orchestration" and not re.search(r"omni|whatsapp|sms|channel|orchestrat|workflow|handoff", blob):
                    continue
                if focus == "Platform" and not re.search(r"model|sdk|api|infra|platform|eval|tool|github|open.?source|llm|agent", blob):
                    continue
            elif focus != "all" and focus not in evidence["focus"]:
                continue
            key = (item.watch_id, item.url or item.title)
            if ("market", key) in seen: continue
            seen.add(("market", key))
            rel = assess(item.title, f"{item.summary} {item.raw_excerpt or ''}", competitors=rivals, topics=our_market.topics)
            # AI items also count when they change what an agent can do (realtime, latency, tool use).
            ok = rel.relevant or (item.category == "ai" and "LLMs for agents" in rel.reasons and rel.score >= 20)
            if not ok and not getattr(item, "starred", False) and not show_all:
                hidden += 1
                continue
            if item.category == "ai":
                label = ai.get("news_tag") or "Builder pattern"
                relevance = ai.get("product_relevance") or evidence["product_relevance"]
            else:
                label = {"industry":"Industry News", "compliance":"Compliance", "integration":"Integration"}.get(item.category,"Industry News")
                if item.category == "industry" and evidence["release_status"] == "Release announcement": label = "Feature Release"
                relevance = evidence["product_relevance"]
            rows.append({
                "id": -item.id,
                "competitor_name": item.source_name,
                "source": "builder feed" if item.category == "ai" else item.category,
                "title": item.title,
                "summary": clean_summary(item.summary, item.title),
                "url": item.url,
                "tag": item.category,
                "ask_eng": "",
                "seen_at": item.seen_at.isoformat() if item.seen_at else None,
                "starred": bool(getattr(item, "starred", False)),
                **evidence,
                "product_relevance": relevance,
                "news_tag": label,
                **{k: v for k, v in ai.items() if k != "news_tag" and k != "product_relevance"},
                "excerpt": clean_summary(item.raw_excerpt or item.summary, item.title),
                **article_brief(item.title, item.raw_excerpt or item.summary, getattr(item, "source_name", "") or ""),
                "relevance": rel.score, "relevant": ok, "why": rel.why,
            })
    if tag != "all": rows = [r for r in rows if r["news_tag"] == tag]
    rows.sort(key=lambda row: row["seen_at"] or "", reverse=True)
    rows = _collapse_similar(rows)
    # Actual articles precede landing-page snapshots; newest observations first within each group.
    rows.sort(key=lambda row: row["is_snapshot"] and row["news_tag"] != "Price Change")
    starred = [row for row in rows if row.get("starred")]
    if starred_only:
        return {"signals": starred[offset:offset + limit], "starred": [], "total": len(starred), "starred_total": len(starred), "offset": offset, "hidden": hidden}
    rest = [row for row in rows if not row.get("starred")]
    return {"signals": rest[offset:offset + limit], "starred": starred, "total": len(rest), "starred_total": len(starred), "offset": offset, "hidden": hidden}


def _fetch_public(url: str) -> dict:
    if not url or not url.startswith(("http://", "https://")):
        return {"ok": False, "error": "invalid url", "title": "", "text": "", "hash": ""}
    last_error = ""
    for attempt in range(2):
        try:
            # Competitor URLs are typed by users and links come from fetched pages: public hosts only.
            response = fetch_public(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/rss+xml,application/xml,text/xml,*/*"},
                timeout=15,
            )
            response.raise_for_status()
            raw = response.text or ""
            content_type = (response.headers.get("content-type") or "").lower()
            if "xml" in content_type or raw.lstrip().startswith("<?xml") or "<rss" in raw[:500].lower():
                items = _parse_rss_items(raw)
                joined = "\n".join(f"{item['title']}: {item.get('summary', '')}" for item in items[:12])
                return {
                    "ok": True,
                    "error": "",
                    "title": items[0]["title"] if items else "RSS feed",
                    "text": joined,
                    "hash": _hash_text(joined),
                    "rss_items": items[:20],
                }
            title, text = _strip_html(raw)
            links = _ArticleLinks(url)
            links.feed(raw)
            if not title:
                title = urlparse(url).netloc or url
            return {"ok": True, "error": "", "title": title, "text": text, "hash": _hash_text(text), "rss_items": [], "articles": links.items[:6], "description": links.description}
        except UnsafeURL as exc:
            return {"ok": False, "error": str(exc), "title": "", "text": "", "hash": "", "rss_items": []}
        except Exception as exc:
            last_error = error_detail(exc, 240)
            # One retry for transient gateway / rate-limit failures.
            if attempt == 0 and re.search(r"\b(502|503|504|429)\b", last_error):
                import time
                time.sleep(1.2)
                continue
            log.warning("Public fetch failed for host %s: %s", urlparse(url).hostname, error_detail(exc))
            break
    return {"ok": False, "error": last_error, "title": "", "text": "", "hash": "", "rss_items": []}


def is_blocked_news(title: str = "", summary: str = "", url: str = "", source: str = "") -> bool:
    """Drop known fraud / spam publishers that leak into Google News AI feeds."""
    host = urlparse(url or "").netloc.lower().removeprefix("www.")
    if host in {d.removeprefix("www.") for d in BLOCKED_NEWS_DOMAINS} or any(host.endswith("." + d.removeprefix("www.")) for d in BLOCKED_NEWS_DOMAINS):
        return True
    blob = f"{title} {summary} {url} {source}".lower()
    return any(marker in blob for marker in BLOCKED_NEWS_MARKERS)


def _parse_rss_items(xml_text: str) -> list[dict]:
    items: list[dict] = []
    for block in re.findall(r"<item\b[\s\S]*?</item>", xml_text or "", flags=re.I):
        title = re.search(r"<title[^>]*>(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?</title>", block, flags=re.I)
        link = re.search(r"<link[^>]*>(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?</link>", block, flags=re.I)
        desc = re.search(r"<description[^>]*>(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?</description>", block, flags=re.I)
        source = re.search(r"<source\b[^>]*url=[\"']([^\"']+)[\"'][^>]*>(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?</source>", block, flags=re.I)
        t = re.sub(r"<[^>]+>", "", (title.group(1) if title else "")).strip()
        u = re.sub(r"<[^>]+>", "", (link.group(1) if link else "")).strip()
        d = clean_summary(desc.group(1) if desc else "")
        d = re.sub(r"\s+", " ", d)[:400]
        publisher_url = (source.group(1) if source else "").strip()
        publisher = re.sub(r"<[^>]+>", "", (source.group(2) if source else "")).strip()
        if t and not is_blocked_news(t, d, publisher_url or u, publisher):
            items.append({"title": t[:300], "url": u[:500], "summary": d, "publisher": publisher, "publisher_url": publisher_url[:500]})
    return items


def _heuristic_tag(title: str, text: str) -> str:
    blob = f"{title} {text}".lower()
    scores = {tag: sum(1 for kw in kws if kw in blob) for tag, kws in TAG_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "positioning"


def _ask_eng_line(tag: str, title: str) -> str:
    product = _product()
    if tag == "pricing":
        return f"Compare packaging language vs {product} for: {title[:120]}"
    if tag == "feature_parity":
        project = primary_project()
        return f"Do we have {'a ' + project if project else 'an'} epic covering: {title[:120]}?"
    if tag == "positioning":
        return f"Update battlecard / messaging for: {title[:120]}"
    return f"Skim changelog impact on {product} roadmap: {title[:120]}"


def _llm_enrich(title: str, excerpt: str, competitor: str) -> dict | None:
    client = LLMClient()
    if not client.configured:
        return None
    try:
        data = client.complete_json(
            {
                "competitor": competitor,
                "title": title,
                "excerpt": excerpt[:2500],
                "return": {
                    "summary": "1-2 sentences",
                    "tag": "feature_parity|pricing|positioning|shipping",
                    "ask_eng": "one concrete eng/product question",
                },
            },
            system_prompt=(
                "You help a PM for [[product]] — [[product_description]]. "
                "[[competitor_focus]] "
                "Return only JSON with keys summary, tag, ask_eng. Be terse."
            ),
            surface="competitor_radar",
            max_chars=4000,
            timeout=45,
        )
        if isinstance(data, dict):
            return data
    except Exception as exc:
        log.info("competitor llm enrich skipped: %s", exc)
    return None


def _product() -> str:
    from app.services.profile import product_modules

    return product_modules()[0]


def _market(db: Session | None):
    """The workspace's market: its topics, ambiguous names and news settings (Settings → Market watch)."""
    from app.services.news_relevance import load_market

    return load_market(db)


def ensure_seeded(db: Session) -> None:
    """Every workspace gets the general AI radar. Its competitors, capabilities and other watches are its own rows
    (added in Market watch, or once by its seed); seeding never brings them back or changes them."""
    _seed_watches(db, DEFAULT_WATCHES)
    for watch in db.query(MarketWatch).all():
        if watch.name in RETIRED_DEFAULT_WATCHES:
            watch.active = False
        if watch.category == "ai" and watch.name == "OpenAI capabilities":
            watch.name = "OpenAI"
            watch.notes = "Official model and product launches"
    db.commit()


def _seed_watches(db: Session, rows: list[dict]) -> None:
    existing_watch_urls = {w.url for w in db.query(MarketWatch).all()}
    for row in rows:
        if row["url"] in existing_watch_urls:
            continue
        # Avoid duplicate names when URL was migrated in place (e.g. Hacker News AI).
        if db.query(MarketWatch).filter(MarketWatch.name == row["name"], MarketWatch.category == row["category"]).first():
            continue
        db.add(
            MarketWatch(
                category=row["category"],
                name=row["name"],
                url=row["url"],
                notes=row.get("notes") or "",
                active=True,
                created_at=_now(),
            )
        )
        existing_watch_urls.add(row["url"])


def competitor_out(row: Competitor) -> dict:
    return {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "aliases": row.aliases or [],
        "website": row.website or "",
        "changelog_url": row.changelog_url or "",
        "blog_url": row.blog_url or "",
        "pricing_url": row.pricing_url or "",
        "g2_url": row.g2_url or "",
        "notes": row.notes or "",
        "active": bool(row.active),
        "last_fetched_at": row.last_fetched_at.isoformat() if row.last_fetched_at else None,
    }


_BOILERPLATE = re.compile(
    r"\b(?:\d{1,2}\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b"
    r"|\b\d+\s*min(?:ute)?s?\s+read\b|\bshare\b(?=\s|$)|\bread more\b|\bsubscribe\b|\bcookie[s]?\b[^.]*\.",
    re.I)
_FACT = re.compile(r"\d|₹|\$|€|%|\blaunch\w*|\bintroduc\w*|\bavailable\b|\bnew\b|\bfaster\b|\bcheaper\b|\bpartner\w*|\bacquir\w*|\bfund\w*", re.I)


def display_title(title: str, *publishers: str) -> str:
    """A headline without the site's name tacked on ("Introducing X | Acme AI" → "Introducing X")."""
    title = re.sub(r"\s+", " ", title or "").strip()
    parts = re.split(r"\s+[|–—]\s+|\s+-\s+(?=[^-]{1,40}$)", title)
    if len(parts) > 1:
        tail = parts[-1].strip().lower()
        names = {p.strip().lower() for p in publishers if p}
        if tail in names or any(n and (n in tail or tail in n) for n in names) or len(tail) <= 24:
            return " | ".join(parts[:-1]).strip() or title
    return title


def article_brief(title: str, text: str, *publishers: str) -> dict:
    """A readable brief of a saved page instead of its raw text: two or three sentences and up to four
    sentences with concrete facts (figures, prices, launches). Deterministic; the original is one click away."""
    heading = display_title(title, *publishers)
    body = clean_summary(text or "", "")
    for repeat in {title, heading}:
        if repeat:
            body = body.replace(repeat, " ")
    body = _BOILERPLATE.sub(" ", body)
    # "Page title | Site" fragments and bare site names are page chrome, not content.
    for name in {p.strip() for p in publishers if p and p.strip()}:
        body = re.sub(r"(?:^|\s)[|–—-]\s*" + re.escape(name) + r"\b", ". ", body)
    body = re.sub(r"\s+\|\s+", ". ", body)
    body = re.sub(r"\s*·\s*", " ", body)
    body = re.sub(r"([.!?])(?:\s*\.)+", r"\1", body)
    body = re.sub(r"\s+", " ", body).strip(" .·|-")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹$\"'(])", body) if len(s.strip()) > 25]
    seen: set[str] = set()
    unique = []
    for sentence in sentences:
        key = sentence.lower()[:80]
        if key not in seen:
            seen.add(key)
            unique.append(sentence[:320])
    summary, used = "", 0
    for sentence in unique:
        if len(summary) + len(sentence) > 420 and summary:
            break
        summary = f"{summary} {sentence}".strip()
        used += 1
    points = [s for s in unique[used:] if _FACT.search(s)][:4]
    # A news headline arrives without the article (only the headline and the publisher): no brief, the drawer
    # sends the reader to the original instead of repeating the headline.
    return {"display_title": heading, "brief": summary, "points": points}


def clean_summary(text, fallback=""):
    value = unescape(unescape(text or ""))
    value = re.sub(r"<[^>]*>|<[^>]*$", " ", value)
    cleaned = re.sub(r"\s+", " ", value).strip()
    return fallback if fallback and len(cleaned) < 20 else cleaned or fallback


def signal_out(row: CompetitorSignal) -> dict:
    return {
        "id": row.id,
        "competitor_id": row.competitor_id,
        "competitor_name": row.competitor_name,
        "source": row.source,
        "title": row.title,
        "summary": clean_summary(row.summary, row.title),
        "url": row.url,
        "tag": row.tag,
        "ask_eng": row.ask_eng,
        "seen_at": row.seen_at.isoformat() if row.seen_at else None,
        "starred": bool(getattr(row, "starred", False)),
    }


def market_signal_out(row: MarketSignal) -> dict:
    return {
        "id": row.id,
        "watch_id": row.watch_id,
        "category": row.category,
        "source_name": row.source_name,
        "title": row.title,
        "summary": clean_summary(row.summary, row.title),
        "url": row.url,
        "affects_roadmap": row.affects_roadmap or "watch",
        "seen_at": row.seen_at.isoformat() if row.seen_at else None,
    }


def _record_competitor_signal(
    db: Session,
    competitor: Competitor,
    *,
    source: str,
    url: str,
    title: str,
    text: str,
    content_hash: str,
    use_llm: bool = False,
) -> CompetitorSignal | None:
    if not content_hash:
        return None
    existing = (
        db.query(CompetitorSignal)
        .filter(CompetitorSignal.competitor_id == competitor.id, CompetitorSignal.content_hash == content_hash)
        .first()
    )
    if existing:
        return None
    enrich = _llm_enrich(title, text, competitor.name) if use_llm else None
    tag = str((enrich or {}).get("tag") or _heuristic_tag(title, text))
    if tag not in TAG_KEYWORDS:
        tag = _heuristic_tag(title, text)
    summary = str((enrich or {}).get("summary") or text[:280] or title)
    ask = str((enrich or {}).get("ask_eng") or _ask_eng_line(tag, title))
    row = CompetitorSignal(
        competitor_id=competitor.id,
        competitor_name=competitor.name,
        source=source,
        title=(title or source)[:500],
        summary=summary[:2000],
        url=(url or "")[:500],
        tag=tag,
        ask_eng=ask[:1000],
        content_hash=content_hash,
        seen_at=_now(),
        raw_excerpt=(text or "")[:4000],
    )
    db.add(row)
    return row


# Words that make a news story about a company (any market); a workspace may add its market's words (`news_terms`).
NEWS_TERMS = ("launch", "launches", "announces", "funding", "raises", "partnership", "acquires", "acquisition", "pricing", "customers")


def _news_region(market) -> str:
    """Google News edition: the workspace's (`news_region`), else its market country, else US."""
    region = str(getattr(market, "news_region", "") or "").upper()
    if re.fullmatch(r"[A-Z]{2}", region):
        return region
    try:
        from app.services.market import current as current_market

        country = current_market().country
    except Exception:
        log.exception("the workspace market could not be read for the news region")
        country = ""
    return country or "US"


def competitor_news_url(competitor: Competitor, market=None) -> str:
    """Google News for this competitor only: its exact name (and multi-word aliases) next to news words."""
    from urllib.parse import quote_plus
    market = _market(None) if market is None else market
    names = [competitor.name] + [a for a in (competitor.aliases or []) if len(str(a).split()) > 1 or "." in str(a)]
    exact = " OR ".join(f'"{n}"' for n in dict.fromkeys(names) if n)
    extra = [str(t) for t in market.news_terms if re.fullmatch(r"[\w .&+-]{1,40}", str(t))]
    terms = " OR ".join(dict.fromkeys([*extra, *NEWS_TERMS]))
    region = _news_region(market)
    query = f"({exact}) ({terms})"
    return f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-{region}&gl={region}&ceid={region}:en"


def _fetch_competitor_news(db: Session, competitor: Competitor) -> int:
    from app.services.news_relevance import name_patterns
    our_market = _market(db)
    fetched = _fetch_public(competitor_news_url(competitor, our_market))
    if not fetched.get("ok"):
        raise RuntimeError(fetched.get("error") or "news search failed")
    mention = name_patterns([competitor.name] + list(competitor.aliases or []), our_market.ambiguous_names)
    created = 0
    for item in (fetched.get("rss_items") or [])[:12]:
        title, summary = str(item.get("title") or ""), str(item.get("summary") or "")
        # The search is broad; keep only articles that actually name this competitor.
        if mention is None or not mention.search(f"{title} {summary}"):
            continue
        row = _record_competitor_signal(db, competitor, source="news", url=str(item.get("url") or ""), title=title, text=summary,
                                        content_hash=_hash_text(f"news|{competitor.id}|{title}"), use_llm=False)
        if row:
            created += 1
    return created


def _fetch_competitor(db: Session, competitor: Competitor) -> dict:
    created = 0
    errors: list[str] = []
    try:
        created += _fetch_competitor_news(db, competitor)
    except Exception as exc:
        errors.append("news: " + error_detail(exc, 200))
    sources = [
        ("changelog", competitor.changelog_url),
        ("blog", competitor.blog_url),
        ("pricing", competitor.pricing_url),
        ("g2", competitor.g2_url),
        ("website", competitor.website if not competitor.blog_url else ""),
    ]
    for source, url in sources:
        if not url:
            continue
        fetched = _fetch_public(url)
        if not fetched.get("ok"):
            errors.append(f"{source}: {fetched.get('error')}")
            continue
        rss_items = fetched.get("rss_items") or []
        if not rss_items and source in {"blog", "changelog"}:
            for article in (fetched.get("articles") or [])[:4]:
                detail = _fetch_public(article["url"])
                if detail.get("ok"):
                    rss_items.append({"title": detail.get("title") or article["title"], "url": article["url"], "summary": ((detail.get("description") or "") + "\n\n" + detail.get("text", "")).strip()})
        if rss_items:
            for item in rss_items[:8]:
                h = _hash_text(f"{item.get('title')}|{item.get('url')}|{item.get('summary')}")
                row = _record_competitor_signal(
                    db,
                    competitor,
                    source=source,
                    url=str(item.get("url") or url),
                    title=str(item.get("title") or ""),
                    text=str(item.get("summary") or ""),
                    content_hash=h,
                    use_llm=False,
                )
                if row:
                    created += 1
        else:
            row = _record_competitor_signal(
                db,
                competitor,
                source=source,
                url=url,
                title=str(fetched.get("title") or source),
                text=str(fetched.get("text") or ""),
                content_hash=str(fetched.get("hash") or ""),
                use_llm=False,
            )
            if row:
                created += 1
        if source == "pricing" and fetched.get("ok"):
            _pricing_snapshot(db, competitor, url, fetched)
    competitor.last_fetched_at = _now()
    try:
        db.commit()
    except Exception as exc:
        log.exception("Commit failed after fetching competitor %s", competitor.name)
        db.rollback()
        errors.append(f"commit: {exc}")
    return {"competitor": competitor.name, "signals_created": created, "errors": errors}


def _pricing_snapshot(db: Session, competitor: Competitor, url: str, fetched: dict) -> None:
    content_hash = str(fetched.get("hash") or "")
    excerpt = str(fetched.get("text") or "")[:3000]
    previous = (
        db.query(PricingSnapshot)
        .filter(PricingSnapshot.competitor_id == competitor.id)
        .order_by(PricingSnapshot.fetched_at.desc())
        .first()
    )
    changed = bool(previous and previous.content_hash and previous.content_hash != content_hash)
    note = ""
    if changed:
        note = "Public pricing page text changed vs last snapshot (plan names, limits, or AI add-on language may have moved)."
        _record_competitor_signal(
            db,
            competitor,
            source="pricing",
            url=url,
            title=f"{competitor.name} pricing page changed",
            text=note + "\n" + excerpt[:800],
            content_hash=_hash_text(f"pricing-change|{content_hash}"),
        )
    db.add(
        PricingSnapshot(
            competitor_id=competitor.id,
            competitor_name=competitor.name,
            url=url,
            content_hash=content_hash,
            excerpt=excerpt,
            changed=changed,
            change_note=note,
            fetched_at=_now(),
        )
    )


def _fetch_watch(db: Session, watch: MarketWatch) -> dict:
    from app.services.news_relevance import STORE_AT, assess, name_patterns
    our_market = _market(db)
    rivals = name_patterns(_competitor_names(db), our_market.ambiguous_names)
    fetched = _fetch_public(watch.url)
    created = 0
    if not fetched.get("ok"):
        watch.last_fetched_at = _now()
        db.commit()
        return {"watch": watch.name, "signals_created": 0, "error": fetched.get("error")}
    items = fetched.get("rss_items") or []
    if not items:
        items = [
            {
                "title": fetched.get("title") or watch.name,
                "url": watch.url,
                "summary": (fetched.get("text") or "")[:400],
            }
        ]
    for item in items[:10]:
        title = str(item.get("title") or "")[:500]
        summary = str(item.get("summary") or "")[:2000]
        url = str(item.get("url") or watch.url)[:500]
        publisher = str(item.get("publisher") or "")
        publisher_url = str(item.get("publisher_url") or "")
        if is_blocked_news(title, summary, publisher_url or url, publisher):
            continue
        # Clearly unrelated items are not stored at all; borderline ones are kept but hidden by the feed.
        rel = assess(title, summary, competitors=rivals, topics=our_market.topics)
        if rel.score < STORE_AT and not (watch.category == "ai" and "LLMs for agents" in rel.reasons):
            continue
        h = _hash_text(f"{watch.id}|{title}|{url}")
        exists = db.query(MarketSignal).filter(MarketSignal.content_hash == h).first()
        if exists:
            continue
        affects = _guess_affects(watch.category, title, summary)
        db.add(
            MarketSignal(
                watch_id=watch.id,
                category=watch.category,
                source_name=watch.name,
                title=title,
                summary=summary,
                url=url,
                affects_roadmap=affects,
                content_hash=h,
                seen_at=_now(),
                raw_excerpt=summary[:2000],
            )
        )
        created += 1
    watch.last_fetched_at = _now()
    db.commit()
    return {"watch": watch.name, "signals_created": created, "error": ""}


def _guess_affects(category: str, title: str, summary: str) -> str:
    blob = f"{title} {summary}".lower()
    if category == "compliance":
        keys = ("dpdp", "consent", "recording", "residency", "gdpr", "ccpa", "tcpa", "privacy")
        return "yes" if any(k in blob for k in keys) else "watch"
    if category == "integration":
        keys = ("breaking", "deprecate", "api", "webhook", "oauth", "version", "migration")
        return "yes" if any(k in blob for k in keys) else "watch"
    if category == "ai":
        keys = ("model", "agent", "voice", "speech", "github", "open source", "hermes", "openclaw", "mcp", "llm")
        return "watch" if any(k in blob for k in keys) else "no"
    keys = ("contact center", "ccaas", "conversation ai", "agent assist", "transcription", "dialer")
    return "watch" if any(k in blob for k in keys) else "no"


def _news_row(db: Session, signal_id: int):
    if signal_id < 0:
        return db.query(MarketSignal).filter(MarketSignal.id == -signal_id).first()
    return db.query(CompetitorSignal).filter(CompetitorSignal.id == signal_id).first()


def set_starred(db: Session, signal_id: int, starred: bool) -> dict:
    row = _news_row(db, signal_id)
    if not row:
        raise ValueError("News item not found")
    row.starred = bool(starred)
    db.commit()
    return {"ok": True, "id": signal_id, "starred": bool(row.starred)}


def _refresh_summary(competitor_results: list, market_results: list) -> dict:
    created = sum(int(row.get("signals_created") or 0) for row in competitor_results + market_results)
    errors: list[str] = []
    for row in competitor_results:
        name = row.get("competitor") or "competitor"
        for err in row.get("errors") or []:
            errors.append(f"{name}: {err}")
    for row in market_results:
        if row.get("error"):
            errors.append(f"{row.get('watch') or 'source'}: {row['error']}")
    return {"created": created, "error": "; ".join(errors[:6])[:400]}


def refresh_all(db: Session, include_ai: bool = True) -> dict:
    ensure_seeded(db)
    competitor_results = []
    for row in db.query(Competitor).filter(Competitor.active.is_(True)).all():
        try:
            competitor_results.append(_fetch_competitor(db, row))
        except Exception as exc:
            log.warning("Competitor refresh failed for %s: %s", row.name, error_detail(exc))
            db.rollback()
            competitor_results.append({"competitor": row.name, "signals_created": 0, "errors": [str(exc)[:200]]})
    market_results = []
    watches = db.query(MarketWatch).filter(MarketWatch.active.is_(True))
    if not include_ai:
        watches = watches.filter(MarketWatch.category != "ai")
    for watch in watches.all():
        try:
            market_results.append(_fetch_watch(db, watch))
        except Exception as exc:
            log.warning("Market watch refresh failed for %s: %s", watch.name, error_detail(exc))
            db.rollback()
            market_results.append({"watch": watch.name, "signals_created": 0, "error": str(exc)[:200]})
    try:
        rebuild_parity_suggestions(db)
    except Exception as exc:
        log.warning("parity suggestions skipped: %s", exc)
        db.rollback()
    summary = _refresh_summary(competitor_results, market_results)
    return {
        "ok": True,
        "created": summary["created"],
        "competitors": competitor_results,
        "market": market_results,
        "error": summary["error"],
        "refreshed_at": _now().isoformat(),
    }


def rebuild_parity_suggestions(db: Session) -> list[dict]:
    """Mark coverage hints from recent competitor signals; suggest gaps with no matching capability.

    Capabilities come from the seed and manual entries only. Jira and roadmaps are each member's own, so
    a workspace job never reads them."""
    ensure_seeded(db)
    competitors = db.query(Competitor).filter(Competitor.active.is_(True)).all()
    caps = db.query(ParityCapability).all()
    recent = (
        db.query(CompetitorSignal)
        .filter(CompetitorSignal.tag.in_(["feature_parity", "shipping"]))
        .order_by(CompetitorSignal.seen_at.desc())
        .limit(80)
        .all()
    )
    suggestions: list[dict] = []
    for signal in recent:
        title_l = (signal.title or "").lower()
        matched_cap = None
        for cap in caps:
            tokens = [t for t in re.split(r"[^a-z0-9]+", (cap.name or "").lower()) if len(t) > 3]
            if tokens and sum(1 for t in tokens if t in title_l) >= max(1, min(2, len(tokens) // 2)):
                matched_cap = cap
                break
        rival = next((c for c in competitors if c.id == signal.competitor_id), None)
        slug = rival.slug if rival else _slugify(signal.competitor_name)
        if matched_cap:
            coverage = dict(matched_cap.coverage or {})
            coverage[slug] = coverage.get(slug) or "partial"
            matched_cap.coverage = coverage
            matched_cap.updated_at = _now()
        else:
            suggestions.append(
                {
                    "signal_id": signal.id,
                    "competitor": signal.competitor_name,
                    "title": signal.title,
                    "url": signal.url,
                    "reason": f"Rival signal with no matching {_product()} capability",
                    "ask_eng": signal.ask_eng,
                }
            )
    db.commit()
    return suggestions[:40]


def digest(db: Session, days: int = 14) -> dict:
    ensure_seeded(db)
    signals = (
        db.query(CompetitorSignal)
        .order_by(CompetitorSignal.seen_at.desc())
        .limit(100)
        .all()
    )
    shipped = [signal_out(s) for s in signals if s.tag in {"shipping", "feature_parity"}][:30]
    messaging = [signal_out(s) for s in signals if s.tag == "positioning"][:20]
    pricing = [signal_out(s) for s in signals if s.tag == "pricing"][:20]
    ask_eng = [
        {"competitor": s.competitor_name, "ask_eng": s.ask_eng, "title": s.title, "id": s.id}
        for s in signals
        if s.ask_eng
    ][:25]
    return {
        "shipped": shipped,
        "messaging": messaging,
        "pricing": pricing,
        "ask_eng": ask_eng,
        "generated_at": _now().isoformat(),
    }


def parity_matrix(db: Session) -> dict:
    ensure_seeded(db)
    competitors = [competitor_out(c) for c in db.query(Competitor).filter(Competitor.active.is_(True)).all()]
    rows = []
    for cap in db.query(ParityCapability).order_by(ParityCapability.name.asc()).all():
        rows.append(
            {
                "id": cap.id,
                "name": cap.name,
                "source": cap.source,
                "epic_key": cap.epic_key,
                "coverage": cap.coverage or {},
                "notes": cap.notes or "",
            }
        )
    gaps = rebuild_parity_suggestions(db)
    return {"competitors": competitors, "capabilities": rows, "gap_suggestions": gaps}


def pricing_history(db: Session) -> dict:
    ensure_seeded(db)
    snaps = db.query(PricingSnapshot).order_by(PricingSnapshot.fetched_at.desc()).limit(60).all()
    return {
        "snapshots": [
            {
                "id": s.id,
                "competitor_id": s.competitor_id,
                "competitor_name": s.competitor_name,
                "url": s.url,
                "changed": bool(s.changed),
                "change_note": s.change_note,
                "excerpt": (s.excerpt or "")[:500],
                "fetched_at": s.fetched_at.isoformat() if s.fetched_at else None,
            }
            for s in snaps
        ]
    }


def market_overview(db: Session, category: str | None = None) -> dict:
    ensure_seeded(db)
    q = db.query(MarketSignal).order_by(MarketSignal.seen_at.desc())
    if category:
        q = q.filter(MarketSignal.category == category)
    signals = q.limit(80).all()
    watches = db.query(MarketWatch).filter(MarketWatch.active.is_(True)).all()
    if category:
        watches = [w for w in watches if w.category == category]
    return {
        "watches": [
            {
                "id": w.id,
                "category": w.category,
                "name": w.name,
                "url": w.url,
                "notes": w.notes,
                "last_fetched_at": w.last_fetched_at.isoformat() if w.last_fetched_at else None,
            }
            for w in watches
        ],
        "signals": [market_signal_out(s) for s in signals],
    }


def upsert_competitor(db: Session, body: dict, competitor_id: int | None = None) -> Competitor:
    ensure_seeded(db)
    existing = db.query(Competitor).filter(Competitor.id == competitor_id).first() if competitor_id else None
    if competitor_id and not existing:
        raise ValueError("competitor not found")
    name = " ".join(str(body.get("name") or (existing.name if existing else "")).split())[:120]
    if not name:
        raise ValueError("Enter the competitor's name.")
    for field in ("website", "changelog_url", "blog_url", "pricing_url", "g2_url"):
        value = str(body.get(field) or "").strip()
        if value and not re.match(r"^https?://[^\s/]+\.[^\s]+$", value):
            raise ValueError("Use a full web address starting with https:// for " + field.replace("_url", "").replace("_", " ") + ".")
    if existing is not None:
        row = existing
        slug = existing.slug
    else:
        slug = str(body.get("slug") or _slugify(name)).strip() or _slugify(name)
        row = db.query(Competitor).filter(Competitor.slug == slug).first()
        if row is None:
            row = Competitor(slug=slug, created_at=_now())
            db.add(row)
    row.name = name
    row.slug = slug
    if isinstance(body.get("aliases"), list):
        row.aliases = list(dict.fromkeys(" ".join(str(a).split())[:80] for a in body["aliases"] if str(a).strip()))[:10]
    elif row.aliases is None:
        row.aliases = []
    for field in ("website", "changelog_url", "blog_url", "pricing_url", "g2_url", "notes"):
        if field in body and body[field] is not None:
            setattr(row, field, str(body[field] or "")[:500 if field != "notes" else 4000])
    if "active" in body:
        row.active = bool(body["active"])
    db.commit()
    db.refresh(row)
    return row


def set_market_affects(db: Session, signal_id: int, value: str) -> MarketSignal:
    row = db.query(MarketSignal).filter(MarketSignal.id == signal_id).first()
    if not row:
        raise ValueError("signal not found")
    if value not in {"yes", "no", "watch"}:
        raise ValueError("affects_roadmap must be yes|no|watch")
    row.affects_roadmap = value
    db.commit()
    db.refresh(row)
    return row


def set_parity_cell(db: Session, capability_id: int, competitor_slug: str, level: str) -> ParityCapability:
    row = db.query(ParityCapability).filter(ParityCapability.id == capability_id).first()
    if not row:
        raise ValueError("capability not found")
    if level not in {"strong", "partial", "gap", "unknown", ""}:
        raise ValueError("invalid coverage level")
    coverage = dict(row.coverage or {})
    if level:
        coverage[competitor_slug] = level
    elif competitor_slug in coverage:
        del coverage[competitor_slug]
    row.coverage = coverage
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return row
