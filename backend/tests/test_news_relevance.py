"""Market watch shows only news relevant to the workspace's market. These cases run as a fictional workspace's market
(tests/fixtures/market-example.json: field-service scheduling and dispatch software for trades businesses, news from
Great Britain). Workspaces without topics of their own are scored against their product profile (last tests)."""

import json
from pathlib import Path

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Competitor, CompetitorSignal, MarketSignal, MarketWatch
from app.services.competitive import signal_feed
from app.services.news_relevance import Market, assess, name_patterns

DATA = json.loads((Path(__file__).resolve().parent / "fixtures" / "market-example.json").read_text())
MARKET = Market(topics=DATA["topics"], ambiguous_names=set(DATA["ambiguous_names"]), news_terms=DATA["news_terms"],
                news_region=DATA["news_region"])
RIVALS = name_patterns(["Swift Dispatch", "swift", "CrewLine", "crew", "Beacon FSM", "beacon", "RouteWise"], MARKET.ambiguous_names)


@pytest.fixture(autouse=True)
def workspace_market(monkeypatch):
    """The feed tests read the workspace's market: run them with the fictional market."""
    from app.services import competitive

    monkeypatch.setattr(competitive, "_market", lambda db=None: MARKET)


def relevant(title: str, text: str = "", **kw) -> bool:
    kw.setdefault("topics", MARKET.topics)
    return assess(title, text, competitors=RIVALS, **kw).relevant


def test_market_news_is_shown():
    assert relevant("Regional utility pilots AI dispatch software for field technicians")
    assert relevant("RouteWise launches route optimization model for HVAC fleets")
    assert relevant("CrewLine raises funding to expand scheduling software for plumbers")
    assert relevant("OSHA tightens heat safety rules for outdoor technicians")
    assert relevant("Field service AI: smart scheduling cuts drive time at HVAC firms")


def test_unrelated_and_ambiguous_news_is_hidden():
    assert not relevant("Taylor Swift adds new stadium dates")                    # 'swift' alone is not Swift Dispatch
    assert not relevant("Crew of the space station returns to Earth")            # nor is 'crew'
    assert not relevant("Beacon Hill residents vote on a new park")              # nor 'beacon'
    assert not relevant("Viral GitHub repo hits 50k stars for a coding agent")   # generic AI chatter
    assert not relevant("Rates unchanged; small businesses welcome the move")    # small business alone is not enough
    assert not relevant("Football: Leeds win the cup", "dispatch software sponsor")  # off-topic headline
    assert relevant("Swift Dispatch adds outbound texting for contractors")      # the full name counts


def test_competitor_announcements_and_regulation_need_context():
    assert relevant("We raised our Series B", own_source=True)
    assert not relevant("Right to repair: the government names new board members")
    assert relevant("Right to repair: new rules for technicians servicing equipment", "contractors must share repair manuals")


def test_feed_hides_irrelevant_items_and_counts_them():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Competitor(name="Swift Dispatch", slug="swift-dispatch", aliases=["swift"], active=True))
        watch = MarketWatch(name="industry", category="industry", active=True, url="https://example.com/feed")
        db.add(watch)
        db.flush()
        for i, title in enumerate(["Swift Dispatch launches route planning for plumbers", "How to make a swift weeknight dinner",
                                   "Stock market today: shares climb"]):
            db.add(MarketSignal(watch_id=watch.id, category="industry", source_name="News", title=title, summary=title,
                                url=f"https://example.com/{i}"))
        db.commit()
        feed = signal_feed(db, view="industry")
        assert [r["title"] for r in feed["signals"]] == ["Swift Dispatch launches route planning for plumbers"]
        assert feed["hidden"] == 2 and "Mentions Swift Dispatch" in feed["signals"][0]["why"]
        assert signal_feed(db, view="industry", show_all=True)["total"] == 3


def test_rival_housekeeping_posts_are_hidden():
    assert not relevant("We're hiring: join our offsite in the Lake District", own_source=True)
    assert relevant("Hiring update: we launched dispatch software for plumbers", own_source=True)


def test_trades_and_facility_maintenance_are_kept_but_other_maintenance_is_not():
    assert relevant("OSHA moves to tighten heat rules for field technicians")
    assert relevant("ServiceBridge bags $12.5m to scale AI-led HVAC dispatch")
    assert relevant("Acme announces AI agent for plumbing contractors")
    assert relevant("Mapbox launches faster route optimization API")
    assert not relevant("Unlocking hidden maintenance records with AI")
    assert not relevant("GPT 5.1 vs GPT 5: what's different for enterprises", own_source=True)
    assert relevant("Introducing our technician scheduling assistant", own_source=True)


def test_the_same_story_from_several_outlets_shows_once():
    from app.services.competitive import _collapse_similar
    rows = [{"title": t, "starred": False} for t in (
        "OSHA flags 18.28 million heat-related injuries among technicians in Q2 - Trade Times",
        "OSHA flags 18.28 million heat-related injuries among technicians in Q2 FY27 - Field News",
        "Regional utility pilots AI dispatch for field crews - Daily Wire")]
    out = _collapse_similar(rows)
    assert [r["title"][:4] for r in out] == ["OSHA", "Regi"] and out[0]["similar"] == 1


def test_rival_seo_posts_and_facility_maintenance():
    assert not relevant("GPT 5.1 vs GPT 5: what is different", "A CrewLine guide to Swift Dispatch and models", own_source=True)
    assert relevant("Preventive maintenance may be the first real test of agentic AI in commercial buildings")


def test_competitor_news_search_and_team_owned_list(monkeypatch):
    from app.services import competitive
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        rival = Competitor(name="Swift Dispatch", slug="swift-dispatch", aliases=["swift"], active=True)
        db.add(rival)
        db.commit()
        url = competitive.competitor_news_url(rival)
        assert "%22Swift+Dispatch%22" in url and "%22swift%22" not in url  # one-word aliases are too ambiguous to search
        monkeypatch.setattr(competitive, "_fetch_public", lambda u: {"ok": True, "rss_items": [
            {"title": "Swift Dispatch raises Series C for technician scheduling", "summary": "", "url": "https://news.example/1"},
            {"title": "A swift start to the season", "summary": "", "url": "https://news.example/2"},
            {"title": "Free photo: Swift Dispatch logo - Stock site", "summary": "", "url": "https://news.example/3"}]})
        assert competitive._fetch_competitor_news(db, rival) == 2
        db.commit()
        feed = signal_feed(db, rival=rival.id)
        assert [r["title"] for r in feed["signals"]] == ["Swift Dispatch raises Series C for technician scheduling"] and feed["hidden"] == 1
        assert feed["signals"][0]["news_tag"] == "In the news"
        # Edits and pauses by the team are kept (seeding never re-activates a known competitor).
        competitive.upsert_competitor(db, {"active": False, "aliases": ["SwiftDispatch.io"]}, competitor_id=rival.id)
        competitive.ensure_seeded(db)
        db.refresh(rival)
        assert rival.active is False and rival.name == "Swift Dispatch" and rival.aliases == ["SwiftDispatch.io"]
        try:
            competitive.upsert_competitor(db, {"website": "not a url"}, competitor_id=rival.id)
            raise AssertionError("bad URL accepted")
        except ValueError as exc:
            assert "https://" in str(exc)


def test_articles_show_a_brief_not_the_raw_page():
    from app.services.competitive import article_brief, display_title

    assert display_title("Introducing Route Planner | RouteWise", "RouteWise") == "Introducing Route Planner"
    assert display_title("Dispatch for plumbers - Acme", "Acme") == "Dispatch for plumbers"
    assert display_title("What's new: pricing | plans") == "What's new: pricing"
    page = ("Introducing Route Planner | RouteWise Nov 16, 2026 11 min read Share Today, we are launching Route Planner for everyone. "
            "It plans a whole day of jobs for every van in seconds. It matches the leading tools on speed and cost. "
            "Pricing starts at $14 per technician a month for the Starter plan. Our team loves building things together.")
    brief = article_brief("Introducing Route Planner | RouteWise", page, "RouteWise")
    assert brief["display_title"] == "Introducing Route Planner"
    assert brief["brief"].startswith("Today, we are launching") and "min read" not in brief["brief"] and "Nov 16" not in brief["brief"]
    assert "$14" in brief["brief"] + " ".join(brief["points"]) and not any("loves building" in p for p in brief["points"])

    headline_only = article_brief("FieldPro offers AI scheduling for HVAC firms - PR Newswire", "FieldPro offers AI scheduling for HVAC firms PR Newswire", "")
    assert headline_only["brief"] == "" and headline_only["points"] == []


def test_other_workspaces_are_scored_against_their_own_market(monkeypatch):
    from app.services import news_relevance

    hr = {"product_description": "HR software for payroll, onboarding and leave management", "industries": "Manufacturing, Retail"}
    monkeypatch.setattr("app.services.profile.load_profile", lambda: hr)
    labels = [t["label"] for t in news_relevance.profile_topics()]
    assert labels == ["Your market", "Your industries"]
    assert assess("New payroll rules: what onboarding teams must change", "").relevant
    # The field-service market is not theirs: dispatch news is not relevant to an HR product.
    assert not assess("Regional utility pilots AI dispatch software for field technicians", "").relevant
    # A workspace's own topics win over the profile.
    assert assess("Regional utility pilots AI dispatch software for field technicians", "", topics=MARKET.topics).relevant
    monkeypatch.setattr("app.services.profile.load_profile", lambda: {})
    assert news_relevance.profile_topics() == []


def test_competitor_news_search_fits_each_workspace(monkeypatch):
    from urllib.parse import unquote_plus

    from app.services import competitive

    rival = Competitor(name="Rippling", slug="rippling", aliases=[])
    monkeypatch.setattr("app.services.profile.load_profile", lambda: {"timezone": "America/New_York"})
    generic = unquote_plus(competitive.competitor_news_url(rival, Market()))
    assert '"Rippling"' in generic and "funding" in generic and "dispatch" not in generic and "gl=US" in generic
    ours = unquote_plus(competitive.competitor_news_url(rival, MARKET))
    assert "dispatch" in ours and f"gl={DATA['news_region']}" in ours
