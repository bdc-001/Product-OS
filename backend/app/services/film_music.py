"""The platform's background-music library for launch films: one base skill, the same for every workspace.

The library is a folder of tracks plus `manifest.json` (built and checked by `scripts/film_music_library.py`). It
is committed with the code in `backend/assets/film-music/` (`FILM_MUSIC_DIR` or `/srv/film-music` override it).
Each track records what a music supervisor needs to choose it (genre, moods, energy, instruments, tempo) and what the
editor needs to cut it (first downbeat, section times).

A film's script names one track (`catalogue` is what the writer sees). Tracks this workspace used in its last
RECENT_FILMS films are refused, newest first, as long as MIN_CHOICES others remain: with a small library the oldest
uses are freed first, so consecutive films never share music. `fit` cuts the
chosen track to the film's exact length on its bars: it starts on the first downbeat, keeps the opening and the real
ending, and joins them (or repeats the middle) with short equal-power crossfades, so the music ends with the film
instead of fading out mid-phrase.
"""

from __future__ import annotations

import json
import logging
import math
import re
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

from app.config import settings

log = logging.getLogger(__name__)

RECENT_FILMS = 12          # a workspace's last N films' tracks are not reused...
MIN_CHOICES = 3            # ...while at least this many other tracks remain (the oldest uses are freed first)
RATE = 44100
CROSSFADE = 0.06           # seconds, equal power
ENERGIES = ("low", "medium", "high")


def music_dir() -> Path:
    configured = str(getattr(settings, "film_music_dir", "") or "").strip()
    if configured:
        return Path(configured).expanduser()
    srv = Path("/srv/film-music")
    return srv if srv.is_dir() else LIBRARY  # the library committed with the code


LIBRARY = Path(__file__).resolve().parents[2] / "assets" / "film-music"


def tracks() -> list[dict]:
    try:
        data = json.loads((music_dir() / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [t for t in data.get("tracks") or [] if isinstance(t, dict) and t.get("id") and t.get("file")]


def track(track_id: str) -> dict | None:
    return next((t for t in tracks() if t["id"] == track_id), None)


def file_of(item: dict) -> Path | None:
    root = music_dir().resolve()
    path = (root / str(item.get("file") or "")).resolve()
    return path if path.is_file() and root in path.parents else None


# --- choosing ---------------------------------------------------------------------------------------------

def _history_path() -> Path:
    from app.storage import workspace_path

    return workspace_path("marketing") / "film-music-history.json"


def recent() -> list[str]:
    """Track ids of this workspace's last RECENT_FILMS films, newest first."""
    try:
        rows = json.loads(_history_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(r.get("track")) for r in rows if isinstance(r, dict) and r.get("track")][:RECENT_FILMS]


def remember(track_id: str, film: str = "") -> None:
    path = _history_path()
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    rows = [{"track": track_id, "film": film[:120], "at": datetime.utcnow().isoformat(timespec="seconds")}] + list(rows)[:99]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1), encoding="utf-8")


def blocked() -> set[str]:
    """Recently used tracks, newest first, for as long as at least MIN_CHOICES other tracks remain to choose from."""
    ids = {t["id"] for t in tracks()}
    out: set[str] = set()
    for track_id in recent():
        if track_id in out or track_id not in ids:
            continue
        if len(ids) - len(out) - 1 < MIN_CHOICES:
            break
        out.add(track_id)
    return out


def catalogue() -> list[dict]:
    """What the film writer is told: every track it may choose (recently used ones are left out)."""
    skip = blocked()
    out = []
    for t in tracks():
        if t["id"] in skip:
            continue
        out.append({k: t.get(k) for k in ("id", "title", "genre", "moods", "energy", "instruments", "bpm", "seconds", "description")}
                   | {"sections": [{"name": s.get("name"), "start": s.get("start"), "end": s.get("end")} for s in t.get("sections") or []]})
    return out


def check_choice(track_id: str | None) -> str:
    """'' when the script's track is usable, else why not."""
    if not track_id:
        return ""
    if track(track_id) is None:
        return f"Music track {track_id!r} is not in music_library."
    if track_id in blocked():
        return f"Music track {track_id!r} was used in one of this workspace's recent films; choose another."
    return ""


# --- editing ----------------------------------------------------------------------------------------------

def _read(path: Path) -> np.ndarray:
    """Stereo float samples at RATE (via a temporary WAV: minimal ffmpeg builds cannot write raw audio)."""
    import subprocess
    import tempfile

    from app.services.film_sound import _env
    from app.services.marketing_video import binary

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "x.wav"
        subprocess.run([binary("ffmpeg"), "-y", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(wav)],
                       check=True, capture_output=True, timeout=300, env=_env())
        with wave.open(str(wav)) as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return data.reshape(-1, 2)


def _write(samples: np.ndarray, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return target


def _join(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """a then b, overlapped by an equal-power crossfade."""
    n = min(int(CROSSFADE * RATE), len(a), len(b))
    if n <= 0:
        return np.concatenate([a, b])
    t = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    mixed = a[-n:] * np.cos(t * math.pi / 2) + b[:n] * np.sin(t * math.pi / 2)
    return np.concatenate([a[:-n], mixed, b[n:]])


def fit(item: dict, seconds: float, target: Path) -> Path:
    """The track cut to exactly `seconds` on its own beat grid, starting on its first downbeat, ending on its ending.

    Longer track: the opening runs to a bar line about 40% in, then the cut jumps to the bar from which the track's
    ending fills the rest. Shorter track: the middle repeats, bar-aligned. Either way the joins are on beats."""
    path = file_of(item)
    if path is None:
        raise FileNotFoundError(f"music track {item.get('id')} has no file")
    audio = _read(path)
    bpm = float(item.get("bpm") or 120)
    beat = 60.0 / bpm
    bar = 4 * beat
    start = int(round(float(item.get("downbeat") or 0) * RATE))
    audio = audio[start:]
    need = int(round(seconds * RATE))
    have = len(audio)
    on_beat = lambda s: int(round(round(s / beat) * beat * RATE))  # noqa: E731
    if have >= need:
        if have - need < int(bar * RATE):
            out = audio[:need]
        else:
            head = on_beat(max(bar, round(seconds * 0.4 / bar) * bar))
            tail_from = have - (need - head)
            tail_from = int(round(round(tail_from / RATE / beat) * beat * RATE))  # the jump lands on a beat too
            out = _join(audio[:head], audio[tail_from:])[:need]
    else:
        # Repeat the middle (from the second bar to the start of the last 4 bars) until it is long enough.
        lo, hi = on_beat(bar), max(on_beat(bar) + int(bar * RATE), have - on_beat(4 * bar))
        out = audio[:hi]
        while len(out) + (have - hi) < need:
            out = _join(out, audio[lo:hi])
        out = _join(out, audio[hi:])[:need]
    if len(out) < need:
        out = np.concatenate([out, np.zeros((need - len(out), 2), dtype=np.float32)])
    # A short tail fade only on the last 0.4 s, in case the cut did not land on the track's final hit.
    n = int(0.4 * RATE)
    out[-n:] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
    return _write(out, target)


# --- library building (scripts/film_music_library.py) --------------------------------------------------------

def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def analyse(path: Path) -> dict:
    """What the manifest needs from an audio file: length, tempo, first downbeat, loudness, sections by energy."""
    from app.services import film_sound

    x = film_sound._decode(path, 11025)
    seconds = len(x) / 11025
    bpm, offset = film_sound.detect_tempo(path)
    beat = 60 / bpm
    # Energy per bar; a section boundary where the level moves by more than 3 dB and stays there.
    bar = 4 * beat
    hop = int(bar * 11025)
    levels = [20 * math.log10(float(np.sqrt(np.mean(np.square(x[i:i + hop])))) + 1e-9) for i in range(int(offset * 11025), len(x) - hop + 1, hop)]
    bounds = [0]
    for i in range(1, len(levels) - 1):
        if abs(levels[i] - levels[bounds[-1]]) > 3 and abs(levels[i + 1] - levels[i]) < 2 and i - bounds[-1] >= 4:
            bounds.append(i)
    sections = []
    for k, b in enumerate(bounds):
        end = bounds[k + 1] if k + 1 < len(bounds) else len(levels)
        level = float(np.mean(levels[b:end])) if end > b else -60.0
        sections.append({"start": round(offset + b * bar, 2), "end": round(min(seconds, offset + end * bar), 2), "level_db": round(level, 1)})
    if sections:
        loudest = max(s["level_db"] for s in sections)
        names = []
        for i, s in enumerate(sections):
            if i == 0:
                names.append("Intro")
            elif i == len(sections) - 1:
                names.append("Outro")
            else:
                names.append("Main" if s["level_db"] >= loudest - 2 else "Breakdown" if s["level_db"] < loudest - 6 else "Build")
        for s, n in zip(sections, names):
            s["name"] = n
    return {"seconds": round(seconds, 2), "bpm": bpm, "downbeat": round(offset, 3), "sections": sections}
