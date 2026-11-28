"""AC-4640 K1: Brand voices are the workspace's own library, picked from each provider's live list. No voice is
named in code; films take the voices pinned to their roles; the narrator is required."""

import re
import uuid
from pathlib import Path
from types import SimpleNamespace

from app.services import brand_voices
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)

APP = Path(__file__).resolve().parents[1] / "app"


def _add(client, who, **body):
    return client.post("/api/brand-voices", headers=_headers(who), json={"provider": "cartesia", "voice_id": "v-1", "name": "Ava", **body})


def test_the_library_is_edited_by_brand_managers_and_roles_are_unique(native, client):
    slug = f"voices-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    view = client.get("/api/brand-voices", headers=_headers(member)).json()
    assert view["voices"] == [] and view["has_narrator"] is False and view["can_edit"] is False
    assert _add(client, member).status_code == 403
    first = _add(client, owner, role="narrator", description="Female, warm, British English")
    assert first.status_code == 201 and first.json()["has_narrator"] is True
    assert _add(client, owner).status_code == 422                                      # already in the library
    assert _add(client, owner, voice_id="h-1", provider="heygen", role="narrator").status_code == 422  # films speak with Cartesia or ElevenLabs
    assert _add(client, owner, voice_id="v-2", name="Ben", speed=1.4).status_code == 422                   # unnatural pace
    second = _add(client, owner, voice_id="v-2", name="Ben", role="narrator").json()
    roles = {v["name"]: v["role"] for v in second["voices"]}
    assert roles == {"Ava": "", "Ben": "narrator"}                                      # one voice per role
    ava = next(v for v in second["voices"] if v["name"] == "Ava")
    edited = client.patch(f"/api/brand-voices/{ava['id']}", headers=_headers(owner), json={"role": "agent", "emotion": "calm"}).json()
    assert {v["name"]: (v["role"], v["emotion"]) for v in edited["voices"]}["Ava"] == ("agent", "calm")
    assert client.delete(f"/api/brand-voices/{ava['id']}", headers=_headers(owner)).status_code == 200
    assert [v["name"] for v in client.get("/api/brand-voices", headers=_headers(owner)).json()["voices"]] == ["Ben"]


def test_provider_lists_and_samples_use_the_workspaces_key_and_are_served_safely(native, client, monkeypatch):
    slug = f"vlist-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    page = {"data": [{"id": "c-1", "name": "Nora", "description": "Calm", "language": "en", "gender": "feminine", "is_owner": False,
                      "preview_file_url": "https://cdn.example/nora.mp3"}], "has_more": True, "next_page": "c-1"}
    monkeypatch.setattr("app.clients.cartesia.CartesiaClient.voices", lambda self, **kw: page)
    monkeypatch.setattr("app.clients.cartesia.CartesiaClient.voice", lambda self, voice_id, preview=False: page["data"][0])
    assert client.get("/api/brand-voices/providers/cartesia/voices", headers=_headers(member)).status_code == 403
    listed = client.get("/api/brand-voices/providers/cartesia/voices?q=nora", headers=_headers(owner)).json()
    assert listed == {"items": [{"voice_id": "c-1", "name": "Nora", "description": "Calm", "language": "en", "gender": "female",
                                 "own": False, "has_preview": True}], "next_cursor": "c-1"}
    fetched = []
    monkeypatch.setattr("app.clients.cartesia.CartesiaClient.file",
                        lambda self, url, max_bytes: fetched.append(url) or (b"ID3fake-mp3", "audio/mpeg"))
    for _ in range(2):
        sample = client.get("/api/brand-voices/providers/cartesia/voices/c-1/sample", headers=_headers(member))
        assert sample.status_code == 200 and sample.content == b"ID3fake-mp3", sample.text
        assert sample.headers["content-type"] == "audio/mpeg" and sample.headers["x-content-type-options"] == "nosniff"
    assert fetched == ["https://cdn.example/nora.mp3"]                                   # fetched once, then kept

    # A Cartesia voice without a sample file (most clones) is spoken once by Loop with the workspace's model.
    spoken = []
    monkeypatch.setattr("app.clients.cartesia.CartesiaClient.voice", lambda self, voice_id, preview=False: {"id": voice_id, "language": "en"})
    monkeypatch.setattr("app.clients.cartesia.CartesiaClient.speech", lambda self, voice_id, text, **kw: spoken.append((voice_id, kw["model_id"])) or b"ID3spoken")
    monkeypatch.setattr("app.services.marketing_video.voice_settings", lambda: SimpleNamespace(cartesia_model="sonic-x", cartesia_api_key="sk-test"))
    for _ in range(2):
        clone = client.get("/api/brand-voices/providers/cartesia/voices/clone-9/sample", headers=_headers(member))
        assert clone.status_code == 200 and clone.content == b"ID3spoken"
    assert spoken == [("clone-9", "sonic-x")]
    assert client.get("/api/brand-voices/providers/other/voices", headers=_headers(owner)).status_code == 404


def test_films_without_a_narrator_ask_for_one(film_voices):
    from app.services import marketing_video as video

    del film_voices["narrator"]
    status = video.video_status()
    assert status["ready"] is False and "Brand voices" in status["voice"]


def test_no_voice_is_named_in_app_code():
    found = []
    for path in APP.rglob("*.py"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"[\"'][0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}[\"']", line) or \
                    re.search(r"\b(VOICE_PROFILE|AGENT_VOICE|CUSTOMER_VOICE|EXAMPLE_VOICE)\b", line):
                found.append(f"{path.relative_to(APP.parent)}:{number}")
    assert found == []
    assert set(brand_voices.FILM_ROLES) == {"narrator", "example", "agent", "customer"} and set(brand_voices.ROLES) - set(brand_voices.FILM_ROLES) == {"presenter"}


def test_the_cartesia_key_goes_only_to_cartesia(monkeypatch):
    """Sample files need the key: it is sent only to Cartesia's HTTPS hosts and never along a redirect."""
    import httpx
    import pytest

    from app.clients.cartesia import CartesiaClient, CartesiaError

    client = CartesiaClient(api_key="sk-secret")
    with pytest.raises(CartesiaError):
        client.file("https://evil.example/files/x", max_bytes=1000)
    with pytest.raises(CartesiaError):
        client.file("http://files.cartesia.ai/files/x", max_bytes=1000)
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers.get("authorization")))
        return httpx.Response(302, headers={"location": "https://storage.example/sample.mp3"})

    monkeypatch.setattr("app.clients.cartesia.http_client", lambda **kw: httpx.Client(transport=httpx.MockTransport(handler)))
    public = []
    monkeypatch.setattr("app.clients.http.fetch_public", lambda url, **kw: public.append((url, kw.get("headers"))) or
                        SimpleNamespace(status_code=200, truncated=False, content=b"ID3x", headers={"content-type": "audio/mpeg"}))
    assert client.file("https://files.cartesia.ai/files/x", max_bytes=1000) == (b"ID3x", "audio/mpeg")
    assert seen == [("files.cartesia.ai", "Bearer sk-secret")] and public == [("https://storage.example/sample.mp3", None)]


def test_voices_are_cloned_in_brand_voices_and_join_the_library(native, client, monkeypatch):
    """Cloning lives in Settings → Brand voices only: the clone joins the library with the role chosen."""
    from app.services import marketing_avatar

    slug = f"clone-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    made = []

    class FakeCartesia:
        def clone_voice(self, name, clip, *, language, accent="", description=""):
            made.append(("cartesia", name, language, accent))
            return {"id": "ca-new"}

    class FakeEleven:
        def clone_voice(self, name, samples, *, remove_background_noise=False, description=""):
            made.append(("elevenlabs", name, len(samples)))
            return {"voice_id": "el-new", "requires_verification": True}

    monkeypatch.setattr(marketing_avatar, "CartesiaClient", FakeCartesia)
    monkeypatch.setattr(marketing_avatar, "ElevenLabsClient", FakeEleven)
    monkeypatch.setattr(marketing_avatar, "prepare_clip", lambda filename, data: (b"RIFFclip", 12.0))
    form = {"name": "Our Narrator", "description": "Female, warm", "language": "en", "role": "narrator"}
    files = {"sample": ("voice.wav", b"RIFFdata", "audio/wav")}
    assert client.post("/api/brand-voices/clone/cartesia", headers=_headers(member), data=form, files=files).status_code == 403
    assert client.post("/api/brand-voices/clone/cartesia", headers=_headers(owner), data={**form, "language": "xx"}, files=files).status_code == 422
    out = client.post("/api/brand-voices/clone/cartesia", headers=_headers(owner), data=form, files=files)
    assert out.status_code == 201, out.text
    voices_ = {v["name"]: v for v in out.json()["voices"]}
    assert voices_["Our Narrator"]["role"] == "narrator" and voices_["Our Narrator"]["voice_id"] == "ca-new"
    assert made[0] == ("cartesia", "Our Narrator", "en", "")                         # neutral: no accent added
    refused = client.post("/api/brand-voices/clone/elevenlabs", headers=_headers(owner), data={"name": "Eve", "role": "narrator"},
                          files=[("samples", ("a.mp3", b"ID3a", "audio/mpeg"))])
    assert refused.status_code == 422                                                 # films speak with Cartesia
    eleven = client.post("/api/brand-voices/clone/elevenlabs", headers=_headers(owner), data={"name": "Eve", "role": "presenter"},
                         files=[("samples", ("a.mp3", b"ID3a", "audio/mpeg")), ("samples", ("b.mp3", b"ID3b", "audio/mpeg"))]).json()
    assert {v["name"]: v["role"] for v in eleven["voices"]}["Eve"] == "presenter" and eleven["cloned"]["requires_verification"] is True
    # The avatar videos page no longer clones.
    assert client.post("/api/avatar-videos/voices/cartesia", headers=_headers(owner), data=form, files=files).status_code in (404, 405)
