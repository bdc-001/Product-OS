"""AC-4640: a workspace's market is its own data. Topics are plain words (never regular expressions) saved in
Settings → Market watch; news words, region and ambiguous names are its settings; nothing picks a market by company."""

import re
import uuid
from pathlib import Path

from app.services import news_relevance
from app.services.news_relevance import Market, assess, clean_topic, clean_word, words_regex
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

APP = Path(__file__).resolve().parents[1] / "app"


def test_plain_words_match_whole_words_plurals_separators_and_endings():
    pattern = words_regex(["call center", "bank*", "voice agent", "ai"])
    for text in ("Our call-centers grow", "a callcenter", "Banking news", "banks rally", "two Voice Agents", "AI wins"):
        assert pattern.search(text), text
    for text in ("recall centre", "embankment", "said", "invoice agent"):
        assert not pattern.search(text), text


def test_words_are_never_regular_expressions():
    assert clean_word("  Contact   Centre ") == "contact centre"
    assert clean_word("bank*") == "bank*"
    for raw in ("(.*)", "a|b", "x{1000}", "*bank", "[abc]", "", "a" * 80):
        assert clean_word(raw) == "", raw
    # Dots and plus signs are literal.
    assert words_regex(["gpt-5.1"]).search("GPT 5.1 ships") and not words_regex(["gpt-5.1"]).search("gpt 591")
    assert clean_topic({"label": "x", "words": ["(.*)"]}) is None
    assert clean_topic({"label": "  Payroll ", "weight": 500, "core": 1, "words": ["Payroll", "payroll", "pay run"]}) == \
        {"label": "Payroll", "weight": 100, "core": True, "words": ["payroll", "pay run"], "core_with": []}


def test_a_topic_counts_as_core_only_next_to_its_context_words():
    topics = [{"label": "Payroll rules", "weight": 25, "core": False, "words": ["labour code"], "core_with": ["payroll*", "salar*"]}]
    assert not assess("Parliament debates the new labour code", "", topics=topics).relevant
    rel = assess("New labour code changes salary slips", "", topics=topics)
    assert rel.relevant and rel.score == 45


def test_market_settings_are_saved_validated_and_used(native, client):
    slug = f"mkt-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    view = client.get("/api/competitors/settings", headers=_headers(member)).json()
    assert view["topics"] == [] and view["can_edit"] is False and view["news_region"] == ""
    body = {"focus": "HR software for mid-size firms",
            "topics": [{"label": "Payroll", "core": True, "weight": 35, "words": ["payroll", "pay run"]},
                       {"label": "Labour rules", "weight": 20, "words": ["labour code"], "core_with": ["payroll*"]}],
            "ambiguous_names": ["Gusto"], "news_terms": ["HR", "payroll"], "news_region": "gb"}
    assert client.put("/api/competitors/settings", headers=_headers(member), json=body).status_code == 403
    saved = client.put("/api/competitors/settings", headers=_headers(owner), json=body)
    assert saved.status_code == 200, saved.text
    out = saved.json()
    assert [t["label"] for t in out["topics"]] == ["Payroll", "Labour rules"] and out["topics"][1]["core_with"] == ["payroll*"]
    assert out["news_region"] == "GB" and out["ambiguous_names"] == ["gusto"] and out["focus"] == "HR software for mid-size firms"
    bad = dict(body, topics=[{"label": "Empty", "words": ["(.*)"]}])
    assert client.put("/api/competitors/settings", headers=_headers(owner), json=bad).status_code == 422
    too_many = dict(body, topics=[{"label": "A", "weight": 101, "words": ["x1"]}])
    assert client.put("/api/competitors/settings", headers=_headers(owner), json=too_many).status_code == 422
    twice = dict(body, topics=[{"label": "A", "words": ["x1"]}, {"label": "a", "words": ["x2"]}])
    assert client.put("/api/competitors/settings", headers=_headers(owner), json=twice).status_code == 422
    # The workspace's own topics are what the feed scores against.
    from app import context
    from app.database import SessionLocal
    from app.models import Workspace
    from app.workspaces import in_workspace

    with context.system(), SessionLocal() as db:
        workspace_id = db.query(Workspace.id).filter(Workspace.slug == slug).scalar()
    with SessionLocal() as db, in_workspace(db, workspace_id):
        market = news_relevance.load_market(db)
    assert [t["label"] for t in market.topics] == ["Payroll", "Labour rules"] and market.news_region == "GB"
    assert assess("Pay run errors hit thousands", "", topics=market.topics).relevant
    assert not assess("HDFC Bank pilots AI voice agents for loan collections", "", topics=market.topics).relevant


def test_without_topics_a_workspace_is_scored_against_its_profile(monkeypatch):
    monkeypatch.setattr("app.services.profile.load_profile", lambda: {"product_description": "Payroll software"})
    market = news_relevance.load_market(None)
    assert [t["label"] for t in market.topics] == ["Your market"] and market == Market(topics=market.topics)


def test_no_runtime_code_reads_a_competitor_pack_or_names_a_market():
    found = []
    for path in APP.rglob("*.py"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"get\([\"']competitor_pack|available_packs|app/packs|PACKS_DIR|_pack\(\)|Calling regulation", line):
                found.append(f"{path.relative_to(APP.parent)}:{number}: {line.strip()[:100]}")
    assert found == []
    assert not (APP / "packs").exists()
