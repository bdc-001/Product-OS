"""AC-4640 K2/K5: the workspace's market (country, languages, currency, phone code, ID document) is its own; no
country is assumed in code. Only the country is needed: the other values follow it unless the workspace sets them."""

import uuid

import pytest

from app.services import market
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def test_values_follow_the_country_unless_the_workspace_sets_them():
    india = market.resolve({"country": "IN"})
    assert (india.country_name, india.phone_code, india.currency, india.id_document, india.languages, india.locale) == \
        ("India", "+91", "INR", "PAN card", ["en", "hi"], "en-IN")
    german = market.resolve({"country": "DE", "languages": ["de", "en"], "id_document": "Personalausweis"})
    assert (german.locale, german.id_document, german.phone_code) == ("de-DE", "Personalausweis", "+49")
    neutral = market.resolve({})
    assert (neutral.country, neutral.phone_code, neutral.currency, neutral.languages, neutral.id_document) == ("", "", "", ["en"], market.NEUTRAL_ID)
    assert market.country_from_locale("en-IN") == "IN" and market.country_from_locale("fr") == "" and market.country_from_locale("xx-ZZ") == ""


def test_bad_values_are_refused():
    for bad, why in (({"country": "ZZ"}, "country"), ({"languages": ["english"]}, "languages"), ({"currency": "rupees"}, "currency"),
                     ({"phone_code": "0091"}, "phone code")):
        with pytest.raises(market.MarketRejected, match=why):
            market.clean(bad)
    assert market.clean({"country": "gb", "languages": ["EN", "en", "cy"], "phone_code": "+44 "}) == \
        {"country": "GB", "languages": ["en", "cy"], "currency": "", "phone_code": "+44", "id_document": ""}


def test_admins_set_the_market_and_everyone_reads_it(native, client):
    slug = f"mkt-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    view = client.get("/api/workspace/market", headers=_headers(member)).json()
    assert view["can_edit"] is False and any(c["code"] == "IN" for c in view["countries"])
    body = {"country": "GB", "languages": ["en"], "currency": "", "phone_code": "", "id_document": ""}
    assert client.put("/api/workspace/market", headers=_headers(member), json=body).status_code == 403
    saved = client.put("/api/workspace/market", headers=_headers(owner), json=body).json()
    assert saved["country"] == "GB" and saved["in_use"]["phone_code"] == "+44" and saved["in_use"]["locale"] == "en-GB"
    assert client.put("/api/workspace/market", headers=_headers(owner), json={**body, "country": "ZZ"}).status_code == 422


def test_news_region_and_screenshots_follow_the_market(monkeypatch):
    from app.services import competitive

    monkeypatch.setattr(market, "current", lambda db=None: market.resolve({"country": "DE"}))
    assert competitive._news_region(None) == "DE"
    assert competitive._news_region(type("M", (), {"news_region": "gb"})()) == "GB"   # the workspace's own choice wins
    monkeypatch.setattr(market, "current", lambda db=None: market.resolve({}))
    assert competitive._news_region(None) == "US"
    names = [w["name"] for w in competitive.DEFAULT_WATCHES]
    assert not any("Indic" in name for name in names)   # a market's own watches come from its seed or Market watch


def test_avatar_voices_speak_the_market_locale_unless_set(monkeypatch):
    import inspect

    from app.services import marketing_avatar

    assert "current_market().locale" in inspect.getsource(marketing_avatar)
    assert not hasattr(marketing_avatar, "CARTESIA_LOCALE")
