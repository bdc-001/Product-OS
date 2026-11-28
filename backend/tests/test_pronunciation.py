"""AC-4640 K6: the pronunciation list is the workspace's own (word → how to say it). Loop builds the provider's
dictionary itself; nobody pastes a dictionary ID; films attach it only when a script uses one of the words."""

import uuid

import pytest

from app.services import pronunciation
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def test_the_list_is_plain_and_checked():
    assert pronunciation.clean([{"text": "  Acme ", "pronunciation": "ACK-mee"}, {"text": "", "pronunciation": ""}]) == \
        [{"text": "Acme", "pronunciation": "ACK-mee", "case_sensitive": False}]
    for bad, why in (([{"text": "Acme", "pronunciation": ""}], "how to say"), ([{"text": "a", "pronunciation": "x"}, {"text": "A", "pronunciation": "y"}], "twice"),
                     ([{"text": "x" * 61, "pronunciation": "y"}], "under")):
        with pytest.raises(pronunciation.PronunciationRejected, match=why):
            pronunciation.clean(bad)


def test_saving_builds_the_providers_dictionary_and_films_use_it(native, client, monkeypatch):
    slug = f"pron-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    body = {"items": [{"text": "Acme", "pronunciation": "ACK-mee", "case_sensitive": True}]}
    assert client.put("/api/brand-voices/pronunciation", headers=_headers(member), json=body).status_code == 403
    # Without a Cartesia key the list is kept, and nothing is attached to films yet.
    kept = client.put("/api/brand-voices/pronunciation", headers=_headers(owner), json=body).json()
    assert kept["items"][0]["text"] == "Acme" and kept["synced"] is False and kept["provider_connected"] is False

    calls = []
    store = {}

    class Fake:
        def __init__(self, *a, **k):
            pass

        def create_pronunciation_dict(self, name, items):
            calls.append(("create", items)); store["pdict_new"] = items
            return {"id": "pdict_new"}

        def update_pronunciation_dict(self, dict_id, items):
            calls.append(("update", items)); store[dict_id] = store.get(dict_id, []) + items   # a provider that merges
            return {}

        def pronunciation_dict(self, dict_id):
            return {"items": store.get(dict_id, [])}

    monkeypatch.setattr("app.clients.cartesia.CartesiaClient", Fake)
    monkeypatch.setattr(pronunciation, "_connected", lambda: True)
    synced = client.put("/api/brand-voices/pronunciation", headers=_headers(owner), json=body).json()
    assert synced["synced"] is True and calls[0][0] == "create"
    # An update the provider merged instead of replacing: a fresh dictionary is made, so removed words really go.
    calls.clear()
    edited = client.put("/api/brand-voices/pronunciation", headers=_headers(owner), json={"items": [{"text": "Beta", "pronunciation": "BAY-tuh"}]}).json()
    assert [c[0] for c in calls] == ["update", "create"] and edited["items"][0]["text"] == "Beta"
    assert client.get("/api/brand-voices/pronunciation", headers=_headers(member)).json()["synced"] is True
