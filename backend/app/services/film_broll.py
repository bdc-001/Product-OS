"""Stock b-roll for launch films: real people at work, from the workspace's stock video connections (Pexels, Pixabay).

Transcript rows ask for footage in plain words (`broll`: {id, look_for, moment, search}; the same id in several rows is
the same clip at different moments, so one person can come back). Before animation this stage searches every connected
provider (two pages of results per search term), drops the clips the workspace's last films used (`used.json` in the
cache), shuffles the rest by film so two films of one feature do not open on the same clip, lets the film model
(Claude, vision) pick one clip per id from the candidates' preview images (or reject them all: then the rows go without footage and the reason is recorded, nothing is invented), downloads
the chosen file (public addresses only, size-capped) and stages it as `broll-<id>.mp4` with its credits. Footage is
atmosphere only: product screens stay rebuilt UI, and the brand's imagery rules and the market decide what may be shown.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import shutil
import time
from pathlib import Path

from app.clients.stock_video import Clip, StockVideoError, download, search
from app.config import settings

log = logging.getLogger(__name__)

PROVIDERS = ("pexels", "pixabay")
MAX_CANDIDATES = 12
PAGES = 2               # result pages read per search term (more than the first page's most popular clips)
RECENT_FILMS = 3        # clips any of the workspace's last films used are not offered again
MIN_SECONDS = 3.0
PREVIEW_BYTES = 3 * 1024 * 1024

CHOOSE_PROMPT = """You choose stock footage for one b-roll moment of a product launch film. Attached: preview images of
the candidate clips, each labelled with its key. You get `need` (what the footage must show and the rows that use it,
each with the moment it plays), `candidates` (key, duration in seconds, size, tags), `imagery` (the brand's own rules for
pictures of people) and `market` (the workspace's country and languages).
Choose the ONE clip that best shows the need as real, credible work: people, setting and devices that fit the market,
nothing staged-looking, nothing that breaks the imagery rules (a brand that never shows customers in distress gets none),
no visible logo, brand name or readable screen of another product, no text burned into the video, and the subject in
sharp focus: never a blurred, soft or out-of-focus clip (it reads as a mistake, and many brands forbid blur). When no
candidate shows people who fit the market, prefer a sharp clip whose people are not recognisable (hands at work, a
figure from behind or in silhouette, a wide shot where faces are small) over people who do not fit; choose none only
when nothing fits even so: the film then goes without footage. For each row that uses the clip, give the seconds of the clip it plays
(`from` and `to`, inside the clip's duration, at least as long as the row needs when you can; different rows may use
different moments of the same clip). `aspect` is the film's frame: a portrait (9:16) film crops a landscape clip to a
narrow upright slice around its subject, so choose a portrait clip or one whose subject survives that crop, and give
`focus`: where the subject sits in the clip ([x, y] in percent of its width and height; [50, 50] when centred).
Return JSON {"choice": "<candidate key or empty>", "faces": true|false, "focus": [50, 50], "why": "...", "uses": [{"row": "<row id>", "from": 0, "to": 0}]}."""


def connected() -> list[str]:
    """The stock providers this workspace has a key for."""
    return [p for p in PROVIDERS if str(getattr(settings, f"{p}_api_key", "") or "").strip()]


def requests(content: dict) -> dict[str, dict]:
    """The film's b-roll asks, by id: {look_for, rows: [{row, moment, seconds}]}."""
    out: dict[str, dict] = {}
    for scene in content.get("scenes") or []:
        seconds = round(float(scene.get("end") or 0) - float(scene.get("start") or 0), 1)
        for ask in scene.get("broll") or []:
            bid = re.sub(r"[^a-z0-9-]+", "-", str(ask.get("id") or "").lower()).strip("-")[:40] or f"b{len(out) + 1}"
            entry = out.setdefault(bid, {"look_for": str(ask.get("look_for") or "").strip(), "search": [], "rows": []})
            entry["look_for"] = entry["look_for"] or str(ask.get("look_for") or "").strip()
            entry["search"] = list(dict.fromkeys(entry["search"] + [str(t).strip()[:60] for t in ask.get("search") or [] if str(t).strip()]))[:4]
            entry["rows"].append({"row": scene["id"], "moment": str(ask.get("moment") or "").strip(), "seconds": seconds})
    return {k: v for k, v in out.items() if v["look_for"]}


def _queries(look_for: str, terms: list[str] | None = None) -> list[str]:
    """What is searched: the director's own short terms first (stock libraries match tags, not sentences), then the
    first words of the description. No country name is appended: libraries tag few clips by nationality, and a bare
    country word matches places ("indian" finds beaches); the director puts market words in its terms when they help."""
    words = re.findall(r"[\w'-]+", look_for)
    out = [t for t in terms or [] if t] + [" ".join(words[:4]), " ".join(words[:6])]
    return list(dict.fromkeys(q for q in out if q))[:4]


SEARCH_CACHE_SECONDS = 24 * 3600  # Pixabay asks for search results to be cached for 24 hours; the same holds for Pexels


def _cached_search(provider: str, key: str, query: str, page: int = 1, orientation: str = "landscape") -> list[Clip]:
    """One provider search (one page), answered from the workspace's 24-hour cache when it ran recently."""
    from dataclasses import asdict

    from app.clients.stock_video import ClipFile

    tag = query.lower() + (f"#p{page}" if page > 1 else "") + (f"#{orientation}" if orientation != "landscape" else "")
    path = cache_root() / "search" / f"{provider}-{hashlib.sha1(tag.encode()).hexdigest()[:16]}.json"
    try:
        if path.is_file() and time.time() - path.stat().st_mtime < SEARCH_CACHE_SECONDS:
            rows = json.loads(path.read_text(encoding="utf-8"))
            return [Clip(**{**r, "files": [ClipFile(**f) for f in r.get("files") or []]}) for r in rows]
    except (OSError, ValueError, TypeError):
        log.warning("stock search cache %s unreadable; searching again", path.name)
    clips = search(provider, key, query, per_page=6, page=page, orientation=orientation)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([asdict(c) for c in clips]), encoding="utf-8")
    except OSError:
        log.warning("could not cache the stock search %s", path.name)
    return clips


def candidates(look_for: str, providers: list[str], terms: list[str] | None = None, *, exclude: set[str] | None = None,
               film: str = "", aspect: str = "landscape") -> tuple[list[Clip], list[str]]:
    """Up to MAX_CANDIDATES distinct clips of 3 s or more from every connected provider (PAGES pages per term), without
    the `exclude` keys, shuffled by `film`; a portrait film also takes portrait clips, first. Plus notes on failures."""
    orientation = "any" if aspect == "portrait" else "landscape"
    seen: dict[str, Clip] = {}
    notes = []
    for provider in providers:
        key = str(getattr(settings, f"{provider}_api_key", "") or "").strip()
        failed = False
        for query in _queries(look_for, terms):
            for page in range(1, PAGES + 1):
                try:
                    found = _cached_search(provider, key, query, page, orientation)
                except StockVideoError as exc:
                    notes.append(str(exc))
                    failed = True
                    break
                for clip in found:
                    if clip.duration >= MIN_SECONDS and clip.key not in (exclude or set()):
                        seen.setdefault(clip.key, clip)
                if len(found) < 3:  # the last page of this term
                    break
            if failed:
                break
    clips = list(seen.values())
    random.Random(film or look_for).shuffle(clips)
    if aspect == "portrait":
        clips.sort(key=lambda c: c.width >= c.height)  # upright clips first (stable: the shuffle holds within each group)
    return clips[:MAX_CANDIDATES], notes


def _used_path() -> Path:
    return cache_root() / "used.json"


def recently_used(film: str, films: int = RECENT_FILMS) -> set[str]:
    """The clip keys the workspace's last `films` other films used."""
    try:
        log_rows = json.loads(_used_path().read_text(encoding="utf-8")).get("films") or []
    except (OSError, ValueError):
        return set()
    others = [r for r in log_rows if r.get("film") != film][-films:]
    return {k for r in others for k in r.get("keys") or []}


def record_use(film: str, keys: list[str]) -> None:
    """Remember which clips a film used (the latest 30 films are kept)."""
    if not film or not keys:
        return
    path = _used_path()
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("films") or [] if path.is_file() else []
    except (OSError, ValueError):
        rows = []
    rows = [r for r in rows if r.get("film") != film] + [{"film": film, "keys": sorted(set(keys)), "at": int(time.time())}]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"films": rows[-30:]}), encoding="utf-8")
    except OSError:
        log.warning("could not record the b-roll clips film %s used", film)


def film_key(work: Path) -> str:
    """A film's id for the used-clip log: its work folder (a re-plan of the same film is the same film)."""
    return hashlib.sha1(str(work.resolve()).encode()).hexdigest()[:16]


def preflight(beats: dict[str, dict], *, imagery: str = "", market: dict | None = None, film: str = "", model=None, aspect: str = "landscape") -> dict:
    """Before a footage story is signed off: does any clip fit any of its person beats ({beat: {who, search}})? Searches
    and lets the film model choose as in production (nothing is downloaded). {"fits": bool, "beats": {beat: why}}."""
    providers = connected()
    out: dict[str, str] = {}
    if not providers:
        return {"fits": False, "beats": {b: "no stock library is connected" for b in beats}}
    exclude = recently_used(film)
    fits = False
    for beat, brief in beats.items():
        who = str((brief or {}).get("who") or "").strip()
        if not who:
            continue
        clips, failed = candidates(who, providers, (brief or {}).get("search"), exclude=exclude, film=film, aspect=aspect)
        if not clips:
            out[beat] = "no clip found" + (f" ({failed[0]})" if failed else "")
            continue
        raw = _choose(beat, {"look_for": who, "rows": [{"row": beat, "moment": "", "seconds": 3.0}]}, clips, imagery, market or {}, model, aspect)
        chosen = str(raw.get("choice") or "")
        out[beat] = (f"fits: {chosen}" if chosen else "nothing fits") + f" ({str(raw.get('why') or '')[:200]})"
        fits = fits or bool(chosen)
    return {"fits": fits, "beats": out}


def _preview(clip: Clip, folder: Path) -> Path | None:
    from app.clients.http import fetch_public

    if not clip.preview:
        return None
    path = folder / f"{clip.provider}-{clip.id}.jpg"
    if path.is_file():
        return path
    try:
        got = fetch_public(clip.preview, timeout=20, max_bytes=PREVIEW_BYTES)
        if got.status_code != 200 or got.truncated:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(got.content)
        return path
    except Exception:
        log.warning("b-roll preview %s could not be fetched", clip.key)
        return None


def cache_root() -> Path:
    from app.storage import workspace_path

    return workspace_path("marketing", "broll-cache")


def _choose(bid: str, need: dict, clips: list[Clip], imagery: str, market: dict, model=None, aspect: str = "landscape") -> dict:
    from app.services.film_studio import SURFACE, _image_block

    previews = cache_root() / "previews"
    images, listed = [], []
    for clip in clips:
        path = _preview(clip, previews)
        block = _image_block(path, f"candidate {clip.key}") if path else None
        if block:
            images.append(block)
            listed.append({"key": clip.key, "seconds": round(clip.duration, 1), "size": f"{clip.width}x{clip.height}", "tags": clip.tags[:160]})
    if not listed:
        return {"choice": "", "why": "no candidate preview could be shown"}
    if model is None:
        from app.clients.llm import chat_json as model
    payload = {"need": {"id": bid, **need}, "candidates": listed, "imagery": imagery, "market": market,
               "aspect": "portrait (9:16)" if aspect == "portrait" else "landscape (16:9)"}
    raw = model(SURFACE, CHOOSE_PROMPT, payload, max_chars=len(json.dumps(payload)) + 1500, timeout=300, images=images) or {}
    return raw if isinstance(raw, dict) else {}


def _focus(raw: dict) -> list[float]:
    """Where the chosen clip's subject sits ([x, y] percent), for cropping it into the frame (BRoll focus)."""
    try:
        x, y = (float(v) for v in (raw.get("focus") or [50, 50])[:2])
        return [round(min(100.0, max(0.0, x)), 1), round(min(100.0, max(0.0, y)), 1)]
    except (TypeError, ValueError):
        return [50.0, 50.0]


def _uses(raw: dict, need: dict, clip: Clip) -> list[dict]:
    by_row = {str(u.get("row")): u for u in raw.get("uses") or [] if isinstance(u, dict)}
    out = []
    for r in need["rows"]:
        u = by_row.get(r["row"], {})
        start = max(0.0, min(float(u.get("from") or 0), max(0.0, clip.duration - 1)))
        end = float(u.get("to") or 0)
        end = min(clip.duration, end if end > start else start + max(1.0, r["seconds"]))
        out.append({"row": r["row"], "from": round(start, 2), "to": round(end, 2)})
    return out


def fulfil(content: dict, media: Path, *, imagery: str = "", market: dict | None = None, model=None, film: str = "",
           aspect: str = "landscape") -> tuple[list[dict], list[str]]:
    """Find, choose, download and stage the film's b-roll. Returns the staged assets and notes on what was not found.
    Each row that got footage gains `footage`: [{name, from, to, look_for}] (what its scene writer plays). Clips the
    workspace's last films used are not offered, and one clip serves one id; `film` names this film in that log
    (default: its work folder)."""
    asks = requests(content)
    if not asks:
        return [], []
    providers = connected()
    if not providers:
        return [], [f"B-roll '{bid}' was skipped: connect Pexels or Pixabay (Settings → Connections) to use stock footage." for bid in asks]
    market = market or {}
    film = film or film_key(media.parent)
    exclude = recently_used(film)
    assets, notes, used = [], [], []
    rows = {s["id"]: s for s in content["scenes"]}
    for bid, need in asks.items():
        clips, failed = candidates(need["look_for"], providers, need.get("search"), exclude=exclude | set(used), film=f"{film}:{bid}", aspect=aspect)
        notes += [f"B-roll '{bid}': {n}" for n in failed]
        if not clips:
            notes.append(f"B-roll '{bid}': no stock clip found for {need['look_for']!r}.")
            continue
        raw = _choose(bid, need, clips, imagery, market, model, aspect)
        clip = next((c for c in clips if c.key == str(raw.get("choice") or "")), None)
        if not clip:
            notes.append(f"B-roll '{bid}': no candidate fitted ({str(raw.get('why') or 'none chosen')[:200]}).")
            continue
        cached = cache_root() / "clips" / f"{clip.provider}-{clip.id}-{hashlib.sha1((clip.best_file().url if clip.best_file() else '').encode()).hexdigest()[:8]}.mp4"
        try:
            if not cached.is_file():
                download(clip, cached)
            cached.touch()  # most recently used clips are kept (prune)
        except StockVideoError as exc:
            notes.append(f"B-roll '{bid}': {exc}")
            continue
        used.append(clip.key)
        name = f"broll-{bid}.mp4"
        media.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, media / name)
        best = clip.best_file()
        uses = _uses(raw, need, clip)
        assets.append({"name": name, "kind": "video", "seconds": round(clip.duration, 2), "width": best.width if best else clip.width,
                       "height": best.height if best else clip.height, "broll_id": bid, "uses": uses, "look_for": need["look_for"],
                       "notes": need["look_for"], **{k: v for k, v in clip.out().items() if k in ("provider", "page_url", "author", "licence", "key")}})
        for u in uses:
            row = rows.get(u["row"])
            if row is not None:
                row.setdefault("footage", []).append({"name": name, "from": u["from"], "to": u["to"], "look_for": need["look_for"], "focus": _focus(raw)})
    record_use(film, used)
    prune()
    return assets, notes


KEEP_CLIPS = 40  # the cache keeps the most recently used clips (a film's own copies live in its work folder)


def prune(keep: int = KEEP_CLIPS) -> int:
    """Drop the least recently used cached clips beyond `keep`; returns how many were removed."""
    folder = cache_root() / "clips"
    if not folder.is_dir():
        return 0
    clips = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in clips[keep:]:
        old.unlink(missing_ok=True)
    return max(0, len(clips) - keep)


def credits(assets: list[dict]) -> list[dict]:
    """The stock clips a film uses, for its quality report and transcript (nothing is burned into the film)."""
    return [{k: a.get(k) for k in ("name", "provider", "author", "page_url", "licence", "key")} for a in assets if a.get("kind") == "video" and a.get("provider")]
