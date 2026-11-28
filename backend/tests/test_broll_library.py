"""The films' b-roll library (services/broll_library.py): the manifest, markets, recent use, labelling and checks."""

import json
from types import SimpleNamespace

import pytest

from app.services import broll_library, film_broll


@pytest.fixture
def library(tmp_path, monkeypatch):
    folder = tmp_path / "broll"
    monkeypatch.setattr(broll_library.settings, "film_broll_dir", str(folder), raising=False)
    monkeypatch.setattr(film_broll, "cache_root", lambda: tmp_path / "cache")
    (folder / "clips").mkdir(parents=True)
    (folder / "previews").mkdir()
    (folder / "plan.json").write_text(json.dumps({"use_cases": [{"id": "team-review", "look_for": "a team reviewing numbers", "search": ["team meeting"], "clips": 2},
                                                                {"id": "hands-at-work", "look_for": "hands typing", "search": ["hands typing"]}]}))
    return folder


def clip(folder, cid, case, *, faces=True, fits=None):
    (folder / "clips" / f"{cid}.mp4").write_bytes(b"mp4")
    (folder / "previews" / f"{cid}.jpg").write_bytes(b"jpg")
    return {"id": cid, "file": f"clips/{cid}.mp4", "preview": f"previews/{cid}.jpg", "use_cases": [case], "look": "x", "seconds": 8, "width": 1920,
            "height": 1080, "people": {"count": 3 if faces is not None else 0, "faces_visible": bool(faces)}, "market_fit": {"IN": fits} if fits is not None else {},
            "licence": {"provider": "pixabay", "page_url": "https://pixabay.com/videos/id-1/", "key": f"pixabay:{cid}"}}


def test_the_library_offers_clips_that_fit_the_market_and_recent_ones_last(library):
    clips = [clip(library, "team-in", "team-review", fits=True), clip(library, "team-other", "team-review", fits=False),
             clip(library, "hands", "hands-at-work", faces=False), clip(library, "team-in-2", "team-review", fits=True)]
    broll_library.save_manifest({"clips": clips})
    assert [c["id"] for c in broll_library.clips("IN")] == ["hands", "team-in", "team-in-2"]   # recognisable people must fit the market
    assert len(broll_library.clips(None)) == 4
    broll_library.record_use("film-a", ["team-in"])
    assert [c["id"] for c in broll_library.clips("IN", film="film-b")] == ["hands", "team-in-2", "team-in"]  # used by a recent film: last
    assert broll_library.recently_used("film-b") == {"team-in"}
    (library / "clips" / "hands.mp4").unlink()
    assert "hands" not in [c["id"] for c in broll_library.clips("IN")]                         # a missing file is never offered


def test_check_reports_missing_files_licences_and_unknown_use_cases(library):
    good = clip(library, "team-in", "team-review", fits=True)
    bad = {**clip(library, "lost", "nowhere"), "licence": {"provider": "pixabay"}}
    (library / "clips" / "lost.mp4").unlink()
    broll_library.save_manifest({"clips": [good, bad]})
    problems = " ".join(broll_library.check())
    assert "lost: file" in problems and "licence record incomplete" in problems and "'nowhere' is not in plan.json" in problems
    assert not any(p.startswith("team-in") for p in broll_library.check())


def test_labelling_keeps_only_sharp_kept_clips_up_to_the_limit():
    found = [SimpleNamespace(key=f"pixabay:{i}") for i in range(4)]
    raw = {"clips": [{"key": "pixabay:0", "keep": True, "sharp": False}, {"key": "pixabay:1", "keep": True, "sharp": True},
                     {"key": "pixabay:9", "keep": True, "sharp": True}, {"key": "pixabay:2", "keep": False, "sharp": True},
                     {"key": "pixabay:3", "keep": True, "sharp": True}, {"key": "pixabay:1", "keep": True, "sharp": True}]}
    assert [c.key for c, _ in broll_library.labels(raw, found, 5)] == ["pixabay:1", "pixabay:3"]
    assert [c.key for c, _ in broll_library.labels(raw, found, 1)] == ["pixabay:1"]
    assert "sharp focus" in broll_library.LABEL_PROMPT and "fit any market" in broll_library.LABEL_PROMPT


def test_filling_a_use_case_stores_labelled_clips_with_their_licence(library, monkeypatch):
    from app.clients import stock_video
    from app.services import film_studio

    candidates = [stock_video.Clip("pixabay", str(i), f"https://pixabay.com/videos/id-{i}/", "Ravi", 12, 1920, 1080, "https://cdn.pixabay.com/p.jpg", "team, office",
                                   [stock_video.ClipFile(f"https://cdn.pixabay.com/{i}.mp4", 1920, 1080)]) for i in range(3)]
    monkeypatch.setattr(film_broll, "connected", lambda: ["pixabay"])
    monkeypatch.setattr(film_broll, "candidates", lambda *a, **k: (candidates, []))
    monkeypatch.setattr(film_broll, "_preview", lambda c, folder: library / "p.jpg")
    (library / "p.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(film_studio, "_image_block", lambda path, name: {"name": name})

    def store(c, folder, cid):
        (folder / "clips" / f"{cid}.mp4").write_bytes(b"mp4")
        (folder / "previews" / f"{cid}.jpg").write_bytes(b"jpg")
        return folder / "clips" / f"{cid}.mp4", folder / "previews" / f"{cid}.jpg", {"seconds": 12.0, "width": 1920, "height": 1080, "orientation": "landscape"}

    monkeypatch.setattr(broll_library, "_store", store)
    asked = {}

    def model(surface, system, payload, **kw):
        asked.update(payload=payload, images=len(kw.get("images") or []))
        return {"clips": [{"key": "pixabay:2", "keep": True, "sharp": True, "look": "Three colleagues at a laptop", "mood": "focused", "setting": "office",
                           "time_of_day": "day", "people": {"count": 3, "faces_visible": True}, "fits_market": True},
                          {"key": "pixabay:0", "keep": True, "sharp": True, "look": "Hands on a keyboard", "people": {"count": 1, "faces_visible": False}, "fits_market": True}]}

    case = broll_library.plan()[0]
    added = broll_library.fill_use_case(case, "IN", model=model)
    assert asked["payload"]["keep"] == 2 and asked["images"] == 3 and asked["payload"]["market"] == "IN"
    assert [e["id"] for e in added] == ["team-review-pixabay-2", "team-review-pixabay-0"]
    entry = broll_library.manifest()["clips"][0]
    assert entry["licence"]["page_url"] == "https://pixabay.com/videos/id-2/" and entry["market_fit"] == {"IN": True} and entry["sharp"]
    assert broll_library.check() == []
    assert broll_library.fill_use_case(case, "IN", model=model) == []      # resumable: a full use case is skipped


def test_the_default_plan_names_no_company_or_market():
    from scripts.film_broll_library import DEFAULT_PLAN

    assert len(DEFAULT_PLAN) >= 8 and all({"id", "look_for", "search"} <= set(c) for c in DEFAULT_PLAN)
    text = json.dumps(DEFAULT_PLAN).lower()
    assert not any(word in text for word in ("india", "sense", "lending"))
