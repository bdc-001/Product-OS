"""Launch-film b-roll: stock footage of real people from the workspace's Pexels / Pixabay keys (services/film_broll.py)."""

import json

import httpx
import pytest

from app.clients import stock_video
from app.services import film_broll, film_studio

PEXELS = {"videos": [
    {"id": 101, "width": 3840, "height": 2160, "duration": 12, "url": "https://www.pexels.com/video/101/", "image": "https://images.pexels.com/101.jpg",
     "user": {"name": "Asha"}, "video_files": [
         {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://videos.pexels.com/101-hd.mp4"},
         {"file_type": "video/mp4", "width": 3840, "height": 2160, "link": "https://videos.pexels.com/101-uhd.mp4"},
         {"file_type": "video/mp4", "width": 640, "height": 360, "link": "https://videos.pexels.com/101-sd.mp4"}]},
    {"id": 102, "width": 1080, "height": 1920, "duration": 9, "url": "https://www.pexels.com/video/102/", "image": "x", "user": {"name": "P"},
     "video_files": [{"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "https://videos.pexels.com/102.mp4"}]},  # portrait: skipped
    {"id": 103, "width": 1920, "height": 1080, "duration": 2, "url": "https://www.pexels.com/video/103/", "image": "https://images.pexels.com/103.jpg",
     "user": {"name": "Short"}, "video_files": [{"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://videos.pexels.com/103.mp4"}]},
]}
PIXABAY = {"hits": [{"id": 7, "pageURL": "https://pixabay.com/videos/id-7/", "tags": "office, team, laptop", "duration": 15, "user": "Ravi",
                     "videos": {"large": {"url": "https://cdn.pixabay.com/7-large.mp4", "width": 1920, "height": 1080, "thumbnail": "https://cdn.pixabay.com/7.jpg"},
                                "small": {"url": "https://cdn.pixabay.com/7-small.mp4", "width": 960, "height": 540}}}]}

CONTENT = {"title": "T", "scenes": [
    {"id": "hook", "act": 1, "start": 0, "end": 4, "visual": "v", "broll": [{"id": "lead", "look_for": "a team lead at her desk late at night", "moment": "staring at a spreadsheet",
                                                                     "search": ["woman stressed laptop", "businesswoman office night"]}]},
    {"id": "promise", "act": 3, "start": 4, "end": 8, "visual": "v"},
    {"id": "payoff", "act": 5, "start": 8, "end": 12, "visual": "v", "broll": [{"id": "lead", "look_for": "", "moment": "she leans back, relieved"}]},
]}


class _Response:
    def __init__(self, data, status=200):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


@pytest.fixture
def keys(monkeypatch, tmp_path):
    monkeypatch.setattr(film_broll.settings, "pexels_api_key", "pk", raising=False)
    monkeypatch.setattr(film_broll.settings, "pixabay_api_key", "", raising=False)
    monkeypatch.setattr(film_broll, "cache_root", lambda: tmp_path / "cache")
    return tmp_path


def test_provider_results_become_clips_and_the_best_file_is_4k():
    clips = stock_video._pexels(PEXELS)
    assert [c.key for c in clips] == ["pexels:101", "pexels:102", "pexels:103"]
    assert clips[0].best_file().width == 3840 and clips[0].author == "Asha" and clips[0].out()["licence"].startswith("Pexels License")
    pix = stock_video._pixabay(PIXABAY)[0]
    assert pix.key == "pixabay:7" and pix.preview.endswith("7.jpg") and pix.best_file().width == 1920 and "office" in pix.tags


def test_search_keeps_landscape_clips_and_never_leaks_the_key(monkeypatch):
    seen = {}

    def get(url, headers=None, params=None, timeout=0):
        seen.update(url=url, headers=headers, params=params)
        return _Response(PEXELS)

    monkeypatch.setattr(stock_video, "get", get)
    clips = stock_video.search("pexels", "pk", "team lead late at night")
    assert seen["url"] == stock_video.PEXELS_SEARCH and seen["headers"] == {"Authorization": "pk"} and seen["params"]["orientation"] == "landscape"
    assert [c.id for c in clips] == ["101", "103"]                       # the portrait clip is dropped

    def boom(url, **kw):
        raise httpx.ConnectError(f"cannot reach {url}?key=SECRET")

    monkeypatch.setattr(stock_video, "get", boom)
    with pytest.raises(stock_video.StockVideoError) as err:
        stock_video.search("pixabay", "SECRET", "x")
    assert "SECRET" not in str(err.value)                                # a network error never carries the key on


def test_downloads_are_capped_and_public_only(monkeypatch, tmp_path):
    class Stream:
        status_code = 200

        def iter_bytes(self, n):
            yield b"x" * 600
            yield b"x" * 600

    from contextlib import contextmanager

    @contextmanager
    def open_public(url, timeout=0):
        assert url == "https://videos.pexels.com/101-uhd.mp4"
        yield Stream()

    monkeypatch.setattr(stock_video, "open_public", open_public)
    clip = stock_video._pexels(PEXELS)[0]
    with pytest.raises(stock_video.StockVideoError):
        stock_video.download(clip, tmp_path / "a.mp4", max_bytes=1000)
    assert not (tmp_path / "a.mp4").exists() and not (tmp_path / "a.mp4.part").exists()
    assert stock_video.download(clip, tmp_path / "b.mp4", max_bytes=5000).stat().st_size == 1200


def test_one_clip_per_id_is_chosen_staged_and_played_by_each_row(keys, monkeypatch):
    content = json.loads(json.dumps(CONTENT))
    asks = film_broll.requests(content)
    assert list(asks) == ["lead"] and [r["row"] for r in asks["lead"]["rows"]] == ["hook", "payoff"]
    queries = []
    monkeypatch.setattr(film_broll, "search", lambda provider, key, q, per_page=6, page=1, orientation="landscape": queries.append((provider, q)) or stock_video._pexels(PEXELS)[:1])
    monkeypatch.setattr(film_broll, "_preview", lambda clip, folder: keys / "p.jpg")
    (keys / "p.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(film_studio, "_image_block", lambda path, name: {"name": name})
    monkeypatch.setattr(film_broll, "download", lambda clip, path: path.parent.mkdir(parents=True, exist_ok=True) or path.write_bytes(b"mp4") or path)
    asked = {}

    def model(surface, system, payload, **kw):
        asked.update(payload=payload, images=kw.get("images"), system=system)
        return {"choice": "pexels:101", "why": "fits", "uses": [{"row": "hook", "from": 1, "to": 4.5}, {"row": "payoff", "from": 8, "to": 11}]}

    assets, notes = film_broll.fulfil(content, keys / "media", imagery="Teams at work; never customers in distress.", market={"country": "India"}, model=model)
    assert notes == [] and {p for p, _ in queries} == {"pexels"} and not any("India" in q for _, q in queries)
    assert queries[0] == ("pexels", "woman stressed laptop")                 # the director's own short terms are searched first
    assert asked["payload"]["imagery"].startswith("Teams at work") and asked["payload"]["market"] == {"country": "India"}
    assert "imagery rules" in asked["system"] and asked["images"] == [{"name": "candidate pexels:101"}]
    [a] = assets
    assert a["name"] == "broll-lead.mp4" and a["kind"] == "video" and a["provider"] == "pexels" and a["author"] == "Asha"
    assert (keys / "media" / "broll-lead.mp4").is_file()
    assert content["scenes"][0]["footage"] == [{"name": "broll-lead.mp4", "from": 1.0, "to": 4.5, "look_for": "a team lead at her desk late at night", "focus": [50.0, 50.0]}]
    assert content["scenes"][2]["footage"][0]["from"] == 8.0                       # the same person, a later moment
    assert film_broll.credits(assets)[0]["page_url"] == "https://www.pexels.com/video/101/"


def test_without_a_stock_connection_or_a_fitting_clip_nothing_is_invented(keys, monkeypatch):
    content = json.loads(json.dumps(CONTENT))
    monkeypatch.setattr(film_broll.settings, "pexels_api_key", "", raising=False)
    assets, notes = film_broll.fulfil(content, keys / "media")
    assert assets == [] and "connect Pexels or Pixabay" in notes[0] and "footage" not in content["scenes"][0]
    monkeypatch.setattr(film_broll.settings, "pexels_api_key", "pk", raising=False)
    monkeypatch.setattr(film_broll, "search", lambda *a, **k: stock_video._pexels(PEXELS)[:1])
    monkeypatch.setattr(film_broll, "_preview", lambda clip, folder: keys / "p.jpg")
    (keys / "p.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(film_studio, "_image_block", lambda path, name: {"name": name})
    assets, notes = film_broll.fulfil(content, keys / "media", model=lambda *a, **k: {"choice": "", "why": "all show a visible brand"})
    assert assets == [] and "no candidate fitted (all show a visible brand)" in notes[0]


def test_transcripts_may_ask_for_footage_and_reuse_the_person_in_the_payoff():
    fields = film_studio.Scene.model_fields
    assert "broll" in fields and film_studio.BRollAsk.model_fields["look_for"].annotation is str
    assert "stock_footage" in film_studio.TRANSCRIPT_PROMPT and "never the product" in film_studio.TRANSCRIPT_PROMPT
    assert "BRoll" in film_studio.SCENE_PROMPT and "imagery rules" in film_studio.FILM_PROMPT


def test_the_stock_connections_are_marketing_integrations():
    from app.connections.registry import PROVIDERS

    for pid in ("pexels", "pixabay"):
        provider = PROVIDERS[pid]
        assert provider.area == "marketing" and [f.key for f in provider.fields] == ["api_key"] and provider.fields[0].secret


def test_clips_recent_films_used_are_not_offered_and_one_clip_serves_one_id(keys, monkeypatch):
    """Two pages per term, the last films' clips dropped before the vision call, one clip per id, and the order of the
    candidates shuffled by film (two films of one feature do not see the same first clip)."""
    many = {"videos": [{**PEXELS["videos"][0], "id": 200 + i, "url": f"https://www.pexels.com/video/{200 + i}/"} for i in range(8)]}
    pages = []
    monkeypatch.setattr(film_broll, "search", lambda provider, key, q, per_page=6, page=1, orientation="landscape": pages.append(page) or stock_video._pexels(many)[(page - 1) * 4:page * 4])
    monkeypatch.setattr(film_broll, "_preview", lambda clip, folder: keys / "p.jpg")
    (keys / "p.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(film_studio, "_image_block", lambda path, name: {"name": name})
    monkeypatch.setattr(film_broll, "download", lambda clip, path: path.parent.mkdir(parents=True, exist_ok=True) or path.write_bytes(b"mp4") or path)
    film_broll.record_use("older-film", ["pexels:200", "pexels:201"])
    offered = []

    def model(surface, system, payload, **kw):
        keys_ = [c["key"] for c in payload["candidates"]]
        offered.append(keys_)
        return {"choice": keys_[0], "why": "fits", "uses": []}

    content = {"title": "T", "scenes": [
        {"id": "hook", "act": 1, "start": 0, "end": 3, "visual": "v", "broll": [{"id": "place", "look_for": "a busy office floor", "search": ["office floor", "busy office"]}]},
        {"id": "stakes", "act": 2, "start": 3, "end": 6, "visual": "v", "broll": [{"id": "lead", "look_for": "a team lead at a desk", "search": ["office floor", "team lead"]}]}]}
    assets, notes = film_broll.fulfil(content, keys / "film-a" / "media", model=model)
    assert 2 in pages and not ({"pexels:200", "pexels:201"} & {k for o in offered for k in o})
    assert len({a["key"] for a in assets}) == 2 and offered[0][0] not in offered[1]          # a clip serves one id only
    assert {a["key"] for a in assets} <= film_broll.recently_used("film-b")                   # remembered for the next films
    a, _ = film_broll.candidates("office", ["pexels"], ["office floor"], film="one")
    b, _ = film_broll.candidates("office", ["pexels"], ["office floor"], film="two")
    assert sorted(c.key for c in a) == sorted(c.key for c in b) and [c.key for c in a] != [c.key for c in b]
    assert "people are not recognisable" in film_broll.CHOOSE_PROMPT and "sharp focus" in film_broll.CHOOSE_PROMPT
    assert "people out of focus" not in film_broll.CHOOSE_PROMPT                             # v7 round 1 chose soft clips for it


def test_the_preflight_says_whether_any_clip_fits_a_person_beat(keys, monkeypatch):
    monkeypatch.setattr(film_broll, "search", lambda *a, **k: stock_video._pexels(PEXELS)[:1])
    monkeypatch.setattr(film_broll, "_preview", lambda clip, folder: keys / "p.jpg")
    (keys / "p.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(film_studio, "_image_block", lambda path, name: {"name": name})
    beats = {"stakes": {"who": "a team lead at a desk", "search": ["team lead", "desk"]}}
    none = film_broll.preflight(beats, model=lambda *a, **k: {"choice": "", "why": "people do not fit the market"})
    assert none["fits"] is False and "people do not fit the market" in none["beats"]["stakes"]
    assert film_broll.preflight(beats, model=lambda *a, **k: {"choice": "pexels:101", "why": "fits"})["fits"] is True


def test_portrait_films_take_upright_clips_first_and_crop_around_the_subject(keys, monkeypatch):
    seen = []
    clips = [stock_video.Clip("pexels", str(i), f"https://www.pexels.com/video/{i}/", "A", 10, w, h, "", "office",
                              [stock_video.ClipFile(f"https://videos.pexels.com/{i}.mp4", w, h)]) for i, (w, h) in enumerate([(1920, 1080), (1080, 1920), (3840, 2160)])]
    monkeypatch.setattr(film_broll, "search", lambda provider, key, q, per_page=6, page=1, orientation="landscape": seen.append(orientation) or clips)
    got, _ = film_broll.candidates("office", ["pexels"], ["office"], aspect="portrait")
    assert set(seen) == {"any"} and got[0].height > got[0].width                      # upright clips first
    film_broll.candidates("office", ["pexels"], ["office"])
    assert seen[-1] == "landscape"
    assert film_broll._focus({"focus": [30, 140]}) == [30.0, 100.0] and film_broll._focus({}) == [50.0, 50.0]
    assert "portrait (9:16)" in film_broll.CHOOSE_PROMPT and "`focus`" in film_broll.CHOOSE_PROMPT
