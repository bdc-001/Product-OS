"""The platform's b-roll library for films: stock footage of people at work, organised by use case.

Like the music library, it is a folder of clips plus `manifest.json`, outside the repository: `FILM_BROLL_DIR`, else
`/srv/film-broll` when present, else `backend/assets/film-broll/` (committed with the code). The use cases are data (`plan.json` in the folder:
what each must show and how to search for it); no market or company is named in code: each clip records which
markets its people fit (by country code), and clips whose people are not recognisable fit every market.

The library is filled by `scripts/film_broll_library.py` (`fill`): for each use case it searches the stock providers
with the film code's own search (`film_broll.candidates`), one vision call labels the candidates and keeps the sharp,
credible ones that fit, and each kept clip is downloaded (public addresses only, size-capped), stored at most
MAX_WIDTH wide with a preview frame and its licence record. A film's pack (`scripts/brag_pack.py`) offers the clips
for the workspace's market, the ones its last films used last.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

MAX_WIDTH = 2560
REQUIRED = ("id", "file", "preview", "use_cases", "look", "seconds", "width", "height", "licence")

LABEL_PROMPT = """You curate a stock b-roll library for business software launch films. Attached: preview frames of
candidate clips, each labelled with its key. You get `use_case` (what the footage must show), `candidates` (key,
seconds, size, tags), `keep` (how many to keep at most) and `market` (the country the films sell in).
For every candidate, judge it as a film editor would: is the subject in sharp focus (never a soft, blurred or
out-of-focus clip), is it real, credible work (not staged-looking, no visible logo, brand name or readable screen of
another product, no text burned into the video), does it show the use case, and do the people fit the market (people
who are not recognisable, such as hands, figures from behind or small in a wide shot, fit any market)?
Keep at most `keep` candidates: the sharp, credible ones that show the use case best, people who fit the market first.
Return JSON {"clips": [{"key": "<candidate key>", "keep": true|false, "sharp": true|false, "look": "<one line: who,
doing what, where>", "mood": "<one or two words>", "setting": "<office, home, call centre, ...>", "time_of_day":
"day|evening|night|unknown", "people": {"count": 0, "faces_visible": true|false}, "fits_market": true|false,
"why": "<short>"}]}."""


def library_dir() -> Path:
    configured = str(getattr(settings, "film_broll_dir", "") or "").strip()
    if configured:
        return Path(configured).expanduser()
    srv = Path("/srv/film-broll")
    return srv if srv.is_dir() else LIBRARY  # the library committed with the code


LIBRARY = Path(__file__).resolve().parents[2] / "assets" / "film-broll"


def manifest() -> dict:
    try:
        data = json.loads((library_dir() / "manifest.json").read_text(encoding="utf-8"))
        return data if isinstance(data.get("clips"), list) else {"clips": []}
    except (OSError, ValueError):
        return {"clips": []}


def save_manifest(data: dict) -> None:
    folder = library_dir()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "manifest.json.tmp"
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / "manifest.json")


def plan() -> list[dict]:
    """The library's use cases (`plan.json`): [{id, look_for, search: [...], clips: N}]."""
    try:
        data = json.loads((library_dir() / "plan.json").read_text(encoding="utf-8"))
        return [c for c in data.get("use_cases") or [] if isinstance(c, dict) and c.get("id") and c.get("look_for")]
    except (OSError, ValueError):
        return []


def _inside(rel: str) -> Path | None:
    root = library_dir().resolve()
    path = (root / str(rel or "")).resolve()
    return path if path.is_file() and root in path.parents else None


def file_of(clip: dict) -> Path | None:
    return _inside(clip.get("file"))


def preview_of(clip: dict) -> Path | None:
    return _inside(clip.get("preview"))


def fits(clip: dict, market: str | None) -> bool:
    """Whether a clip's people fit the market: recognisable people must fit it; unrecognisable people fit any market."""
    if not market:
        return True
    people = clip.get("people") or {}
    if not people.get("count") or not people.get("faces_visible"):
        return True
    return bool((clip.get("market_fit") or {}).get(market))


def recently_used(film: str) -> set[str]:
    from app.services import film_broll

    return {k.split(":", 1)[1] for k in film_broll.recently_used(film) if k.startswith("library:")}


def record_use(film: str, ids: list[str]) -> None:
    from app.services import film_broll

    film_broll.record_use(film, [f"library:{i}" for i in ids])


def clips(market: str | None = None, *, film: str = "") -> list[dict]:
    """The library's clips for a market (people who fit it, or who are not recognisable), each with its file present;
    clips the workspace's last films used come last."""
    recent = recently_used(film) if film else set()
    usable = [c for c in manifest()["clips"] if fits(c, market) and file_of(c)]
    return sorted(usable, key=lambda c: (c["id"] in recent, c["use_cases"][0] if c.get("use_cases") else "", c["id"]))


def check() -> list[str]:
    """Every clip complete, its file and preview present, its licence recorded; use cases known to the plan."""
    problems = []
    known = {c["id"] for c in plan()}
    for clip in manifest()["clips"]:
        name = clip.get("id") or "?"
        problems += [f"{name}: missing {k}" for k in REQUIRED if not clip.get(k)]
        if not file_of(clip):
            problems.append(f"{name}: file {clip.get('file')!r} is missing")
        if not preview_of(clip):
            problems.append(f"{name}: preview {clip.get('preview')!r} is missing")
        licence = clip.get("licence") or {}
        if not licence.get("provider") or not licence.get("page_url"):
            problems.append(f"{name}: licence record incomplete")
        problems += [f"{name}: use case {u!r} is not in plan.json" for u in clip.get("use_cases") or [] if known and u not in known]
    return problems


# --- filling ---------------------------------------------------------------------------------------------------

def labels(raw: dict, candidates: list, keep: int) -> list[tuple[object, dict]]:
    """The candidates the labelling call kept (sharp, fitting), at most `keep`, in the call's order."""
    by_key = {c.key: c for c in candidates}
    out = []
    for item in (raw or {}).get("clips") or []:
        if not isinstance(item, dict) or not item.get("keep") or not item.get("sharp"):
            continue
        clip = by_key.get(str(item.get("key") or ""))
        if clip is not None and all(clip is not c for c, _ in out):
            out.append((clip, item))
        if len(out) >= keep:
            break
    return out


def _store(clip, folder: Path, clip_id: str) -> tuple[Path, Path, dict]:
    """Download the clip, keep it at most MAX_WIDTH wide (no audio), write a preview frame; returns its facts."""
    from PIL import Image

    from app.clients.stock_video import download
    from app.services.film_sound import _env
    from app.services.marketing_video import binary, probe

    target = folder / "clips" / f"{clip_id}.mp4"
    preview = folder / "previews" / f"{clip_id}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    preview.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        raw = download(clip, Path(tmp) / "raw.mp4")
        info = probe(raw)
        video = next((s for s in info.get("streams") or [] if s.get("codec_type") == "video"), {})
        if int(video.get("width") or 0) > MAX_WIDTH:
            subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(raw), "-an", "-vf", f"scale={MAX_WIDTH}:-2",
                            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", str(target)],
                           check=True, capture_output=True, timeout=900, env=_env())
        else:
            shutil.copyfile(raw, target)
        info = probe(target)
        video = next((s for s in info.get("streams") or [] if s.get("codec_type") == "video"), {})
        seconds = float((info.get("format") or {}).get("duration") or 0)
        subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-y", "-ss", f"{seconds / 2:.2f}", "-i", str(target), "-frames:v", "1",
                        str(Path(tmp) / "mid.png")], check=True, capture_output=True, timeout=120, env=_env())
        Image.open(Path(tmp) / "mid.png").convert("RGB").save(preview, quality=85)
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    return target, preview, {"seconds": round(seconds, 2), "width": width, "height": height,
                             "orientation": "landscape" if width >= height else "portrait"}


def fill_use_case(case: dict, market: str, *, keep: int | None = None, model=None) -> list[dict]:
    """Search, label and store up to `keep` clips for one use case; returns the manifest entries added or extended."""
    from app.services import film_broll
    from app.services.film_studio import SURFACE, _image_block

    providers = film_broll.connected()
    if not providers:
        raise RuntimeError("No stock library key: set PIXABAY_API_KEY or PEXELS_API_KEY.")
    keep = int(keep or case.get("clips") or 4)
    data = manifest()
    by_key = {(c.get("licence") or {}).get("key"): c for c in data["clips"]}
    have = [c for c in data["clips"] if case["id"] in (c.get("use_cases") or [])]
    if len(have) >= keep:
        return []
    found, notes = film_broll.candidates(case["look_for"], providers, case.get("search") or [], film=f"library:{case['id']}", aspect="portrait")
    for note in notes:
        log.info("b-roll library %s: %s", case["id"], note)
    found = [c for c in found if c.width >= c.height]  # films are cut from landscape clips; portrait films crop them
    images, listed = [], []
    for clip in found:
        path = film_broll._preview(clip, film_broll.cache_root() / "previews")
        block = _image_block(path, f"candidate {clip.key}") if path else None
        if block:
            images.append(block)
            listed.append({"key": clip.key, "seconds": round(clip.duration, 1), "size": f"{clip.width}x{clip.height}", "tags": clip.tags[:160]})
    if not listed:
        return []
    if model is None:
        from app.clients.llm import chat_json as model
    payload = {"use_case": {k: case.get(k) for k in ("id", "look_for", "search")}, "candidates": listed, "keep": keep - len(have), "market": market}
    raw = model(SURFACE, LABEL_PROMPT, payload, max_chars=len(json.dumps(payload)) + 1500, timeout=300, images=images) or {}
    audit = library_dir() / "labels" / f"{case['id']}.json"  # why each candidate was kept or not
    audit.parent.mkdir(parents=True, exist_ok=True)
    audit.write_text(json.dumps({"at": datetime.utcnow().isoformat(timespec="seconds"), "market": market, "candidates": listed, "answer": raw},
                                indent=1, ensure_ascii=False), encoding="utf-8")
    added = []
    for clip, label in labels(raw, found, keep - len(have)):
        existing = by_key.get(clip.key)
        if existing:  # the same clip already serves another use case
            if case["id"] not in existing["use_cases"]:
                existing["use_cases"].append(case["id"])
                added.append(existing)
            continue
        clip_id = f"{case['id']}-{clip.provider}-{clip.id}"[:80]
        try:
            target, preview, facts = _store(clip, library_dir(), clip_id)
        except Exception:
            log.exception("b-roll library: could not store %s", clip.key)
            continue
        people = label.get("people") if isinstance(label.get("people"), dict) else {}
        entry = {"id": clip_id, "file": str(target.relative_to(library_dir())), "preview": str(preview.relative_to(library_dir())),
                 "use_cases": [case["id"]], "look": str(label.get("look") or "")[:200], "mood": str(label.get("mood") or "")[:40],
                 "setting": str(label.get("setting") or "")[:60], "time_of_day": str(label.get("time_of_day") or "unknown")[:12],
                 "people": {"count": int(people.get("count") or 0), "faces_visible": bool(people.get("faces_visible"))},
                 "market_fit": {market: bool(label.get("fits_market"))}, "sharp": True, **facts,
                 "licence": {k: v for k, v in clip.out().items() if k in ("provider", "page_url", "author", "licence", "key")},
                 "added_at": datetime.utcnow().isoformat(timespec="seconds")}
        data["clips"].append(entry)
        by_key[clip.key] = entry
        added.append(entry)
        save_manifest(data)
    save_manifest(data)
    return added
