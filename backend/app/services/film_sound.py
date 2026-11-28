"""Sound for launch films: sound effects, analysis and the final mix. Real sounds only; nothing is synthesised.

Music is chosen from the platform's library and cut to the film by services/film_music.py; `generate_music` here is
only used to build that library (scripts/film_music_library.py).

Sound effects (the film's `sfx` cues), each one of: the platform's CC0 library (static/film/sfx, `library()`) or a
sound ElevenLabs makes from the writer's prompt (`generate_sfx`, when the workspace has connected ElevenLabs).
Library sounds come in groups of variants; `variant(id, n)` gives the n-th use of a sound a different file, so
repeats are not heard. A cue tied to an action lands on that exact frame (`snap_to_events`: a click, a keypress),
else on the frame where the picture changes near it (`snap`, from `picture_events`), and the sound is placed so its
loudest moment hits that frame (`peak_offset`): a whoosh peaks on the cut, a pop on the label's arrival.

Mix and master (`master`): narration and characters' dialogue on their starts; the music set from measured levels
MUSIC_UNDER_VOICE dB under the voice, dipping about 9 dB further under narration and DIALOGUE_DUCK_DB under
dialogue (`music_curve`); music cues (a drop takes the music away, a riser builds into its cue, a hit lands on it);
effects on their frames. Then a look-ahead limiter that only touches peaks and an exact loudness of -14 LUFS (YouTube,
LinkedIn) with true peaks under -1 dBTP; the loudness range is measured and, when the film is flatter than
LRA_RANGE, the music-alone stretches step down a little so the voiced passages stand out.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

from app.config import settings

log = logging.getLogger(__name__)

RATE = 44100
LIBRARY_DIR = Path(__file__).resolve().parents[1] / "static" / "film" / "sfx"
TARGET_LUFS = -14.0
CEILING_DB = -1.5
MUSIC_UNDER_VOICE = 8.0  # dB the music sits under the voice between narrated lines
DIALOGUE_DUCK_DB = 12.0  # dB the music dips under a character's line (narration: about 9 dB, `music_curve`'s duck)
DROP_DB = 30.0           # dB the music falls on a "drop" cue
DROP_HOLD = 3.0          # seconds a drop lasts when no later cue ends it
DROP_RETURN = 0.15       # seconds the music takes to come back after a drop
HEADROOM_DB = 9.0        # the premaster's headroom before the limiter
LRA_RANGE = (8.0, 12.0)  # LU: the loudness range a film with real dynamics lands in
# Music cue -> (library sound whose group rotates, its loudest 400 ms relative to the voice in dB).
CUE_SOUNDS = {"riser": ("riser", -1.0), "hit": ("boom", 3.0)}
ALONE_MIN = 1.5          # seconds without a voice for the music to count as "alone" (intro, end card, a long gap)
ALONE_STEPS = (-3.0, -6.0)  # dB tried on music-alone stretches when the film is too flat (LRA under LRA_RANGE)
ELEVEN = "https://api.elevenlabs.io/v1"


def _rms_db(x) -> float:
    return 20 * math.log10(float(np.sqrt(np.mean(np.square(x)))) + 1e-9) if len(x) else -90.0


class SoundError(RuntimeError):
    pass


# --- sources ---------------------------------------------------------------------------------------------

WRITER_FIELDS = ("id", "category", "group", "seconds", "description")


def _sounds() -> list[dict]:
    """Every manifest entry (file, peak, source and licence included)."""
    try:
        return json.loads((LIBRARY_DIR / "manifest.json").read_text(encoding="utf-8"))["sounds"]
    except (OSError, ValueError, KeyError):
        return []


def library() -> list[dict]:
    """The platform's CC0 sound library as the writer sees it: id, category, group, seconds, description. Sounds in
    one group are variants of the same sound; repeats of a cue rotate through them (`variant`)."""
    return [{k: item.get(k) for k in WRITER_FIELDS} | {"group": item.get("group") or item["id"]} for item in _sounds()]


def library_file(sound_id: str) -> Path | None:
    for item in _sounds():
        if item["id"] == sound_id:
            path = LIBRARY_DIR / item["file"]
            return path if path.is_file() else None
    return None


def variant(sound_id: str, n: int) -> Path | None:
    """The n-th variant (round robin) of the sound's group, starting with the sound itself: the k-th use of "click" in
    a film gets a different file than the (k-1)-th. None when the id is not in the library."""
    items = _sounds()
    own = next((item for item in items if item["id"] == sound_id), None)
    if own is None:
        return None
    group = own.get("group") or own["id"]
    members = [own] + [item for item in items if (item.get("group") or item["id"]) == group and item["id"] != sound_id]
    files = [LIBRARY_DIR / item["file"] for item in members if (LIBRARY_DIR / item["file"]).is_file()]
    return files[n % len(files)] if files else None


def _peak_of(path: Path) -> float:
    """Seconds to the loudest moment: the manifest's measurement for library files, else measured now."""
    for item in _sounds():
        if LIBRARY_DIR / item["file"] == path and item.get("peak") is not None:
            return float(item["peak"])
    return peak_offset(path)


def elevenlabs_key() -> str:
    return str(getattr(settings, "elevenlabs_api_key", "") or "").strip()


def can_generate() -> bool:
    return bool(elevenlabs_key())


def _eleven(path: str, body: dict, target: Path, *, query: str = "", timeout: int = 300, key: str = "") -> Path:
    from app.clients.http import post

    key = key or elevenlabs_key()
    if not key:
        raise SoundError("Connect ElevenLabs in Settings → Integrations to generate music and sound effects.")
    response = post(f"{ELEVEN}{path}{query}", headers={"xi-api-key": key, "Accept": "audio/mpeg"}, json=body, timeout=timeout)
    if response.status_code >= 400:
        detail = ""
        try:
            detail = str((response.json() or {}).get("detail") or "")[:300]
        except Exception:
            pass
        raise SoundError(f"ElevenLabs refused the request (HTTP {response.status_code}). {detail}".strip())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(response.content)
    return target


def _cached(cache: Path, kind: str, body: dict) -> Path:
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
    return cache / f"{kind}-{digest}.mp3"


def generate_sfx(prompt: str, seconds: float | None, cache: Path) -> Path:
    """A sound effect ElevenLabs makes from a description ("soft UI click", "whoosh into a reveal")."""
    body = {"text": prompt[:450], "prompt_influence": 0.5}  # the provider's current sound model
    if seconds:
        body["duration_seconds"] = max(0.5, min(30.0, float(seconds)))
    target = _cached(cache, "sfx", body)
    return target if target.is_file() else _eleven("/sound-generation", body, target, query="?output_format=mp3_44100_128", timeout=120)


def generate_music(plan: dict, target: Path, *, key: str = "") -> Path:
    """An instrumental composed by ElevenLabs from a composition plan (library building only)."""
    body = {"composition_plan": plan, "model_id": "music_v2_5"}
    return target if target.is_file() else _eleven("/music", body, target, query="?output_format=mp3_44100_192", timeout=900, key=key)


# --- analysis --------------------------------------------------------------------------------------------

def _decode(path: Path, rate: int = 11025) -> np.ndarray:
    """Mono float samples at `rate` (via a temporary WAV: minimal ffmpeg builds cannot write raw audio)."""
    import tempfile

    from app.services.marketing_video import binary

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "x.wav"
        proc = subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(out)],
                              capture_output=True, timeout=300, env=_env())
        if proc.returncode or not out.is_file():
            raise SoundError(f"Could not read {path.name}.")
        with wave.open(str(out)) as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def _env() -> dict:
    import os
    import platform

    from app.services.marketing_video import binary

    env = os.environ.copy()
    exe = binary("ffmpeg")
    if "@remotion" in exe:
        env["DYLD_LIBRARY_PATH" if platform.system() == "Darwin" else "LD_LIBRARY_PATH"] = str(Path(exe).parent)
    return env


def _onset_flux(x: np.ndarray, rate: int, hop: int) -> np.ndarray:
    """Spectral flux (how much new sound starts in each hop), standardised."""
    frames = np.lib.stride_tricks.sliding_window_view(x, 1024)[::hop] * np.hanning(1024)
    spectrum = np.abs(np.fft.rfft(frames, axis=1))
    flux = np.maximum(0, np.diff(np.log1p(spectrum), axis=0)).sum(axis=1)
    return (flux - flux.mean()) / (flux.std() + 1e-9)


def beat_times(path: Path, *, bpm: float | None = None, seconds: float = 180) -> dict:
    """The track's beats and onsets in seconds, from librosa: {"beats", "onsets"}. The tempo comes from our own grid
    (`detect_tempo`, exact on the library) and steers librosa's beat tracker; the onsets are librosa's own (where new
    sounds start), so music cues can land on the music. {} when librosa is not installed or the file is unreadable."""
    try:
        import librosa
    except ImportError:
        return {}
    rate = 22050
    try:
        x = _decode(path, rate)[: int(rate * seconds)].astype(np.float32)
        if len(x) < rate * 2:
            return {}
        kw = {"start_bpm": float(bpm), "tightness": 400} if bpm else {}
        _, beats = librosa.beat.beat_track(y=x, sr=rate, units="time", **kw)
        onsets = librosa.onset.onset_detect(y=x, sr=rate, units="time", backtrack=True)
    except Exception:
        log.exception("beat tracking failed for %s", path)
        return {}
    return {"beats": [round(float(t), 3) for t in beats], "onsets": [round(float(t), 3) for t in onsets]}


def snap_cues(cues: list[dict], onsets: list[float], within: float = 0.25) -> list[dict]:
    """Hits and drops moved onto the nearest musical onset within `within` seconds (risers keep their time: they lead
    into a moment). Cues without an onset near them stay where the transcript put them."""
    out = []
    for cue in cues:
        at = float(cue.get("at") or 0.0)
        if cue.get("type") in ("hit", "drop") and onsets:
            near = min(onsets, key=lambda t: abs(t - at))
            if abs(near - at) <= within:
                at = near
        out.append({**cue, "at": round(at, 3)})
    return out


def detect_tempo(path: Path, lo: int = 70, hi: int = 170) -> tuple[int, float]:
    """(bpm, seconds to the first strong beat) of a music file. Our grid search below matches the library's published
    tempos exactly (librosa's tracker drifts on some tracks, e.g. 92 for a 140 bpm track), so it stays the tempo."""
    return _detect_tempo_grid(path, lo, hi)


def _detect_tempo_grid(path: Path, lo: int = 70, hi: int = 170) -> tuple[int, float]:
    """(bpm, seconds to the first strong beat) of a music file: the beat grid that lines up with the most onsets.

    A grid at half the tempo lands only on the strongest beats and scores as well as the real one, so between a tempo
    and its double (or half) the one in 90-150 bpm wins when its grid also fits the onsets (at least half the score)."""
    rate, hop = 11025, 256
    x = _decode(path, rate)[: rate * 180]
    if len(x) < rate * 4:
        return 120, 0.0
    flux = _onset_flux(x, rate, hop)
    fps = rate / hop

    def grid(bpm: float, f: np.ndarray) -> tuple[float, float]:
        """Mean onset strength on the best-phased grid at `bpm`, and that phase (seconds)."""
        period = 60 * fps / bpm
        phases = np.arange(0, period, 0.5)
        idx = np.round(phases[:, None] + np.arange(0, len(f) - 1 - period, period)[None, :]).astype(int)
        scores = f[idx].mean(axis=1)
        k = int(np.argmax(scores))
        return float(scores[k]), float(phases[k] / fps)

    def refine(bpm: float) -> tuple[float, float]:
        return max((grid(c, flux)[0], c) for c in np.arange(bpm - 0.3, bpm + 0.31, 0.02))

    # Coarse search on the first minute (a 0.1 bpm step drifts under a tenth of a beat there), then refine on it all.
    head = flux[: int(60 * fps)]
    score, best = refine(max((grid(b, head)[0], b) for b in np.arange(lo, hi + 0.05, 0.1))[1])
    pick = best
    if not 90 <= best <= 150:
        for other in (best * 2, best / 2):
            if 90 <= other <= 150:
                other_score, other = refine(other)
                if other_score >= 0.5 * score:
                    pick = other
                    break
    bpm = int(round(pick))
    # A flux frame peaks when the onset reaches the middle of its window: move the phase back to the onset itself.
    _, offset = grid(bpm, flux)
    return bpm, float((offset + (512 + hop) / rate) % (60 / bpm))


def peak_offset(path: Path) -> float:
    """Seconds from the start of a sound to its loudest moment (where it should land on the picture)."""
    x = np.abs(_decode(path, 11025))
    if not len(x):
        return 0.0
    win = 110
    env = np.convolve(x, np.ones(win) / win, mode="same")
    return float(np.argmax(env) / 11025)


def picture_events(video: Path, fps: int = 30) -> list[int]:
    """Frames where the picture changes sharply (a cut, something arriving): where sounds belong."""
    from app.services.marketing_video import binary

    import tempfile

    from PIL import Image

    w, h = 96, 54
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h},format=gray", "-f", "image2",
                               str(Path(tmp) / "f%06d.png")], capture_output=True, timeout=900, env=_env())
        files = sorted(Path(tmp).glob("f*.png"))
        if proc.returncode or len(files) < 3:
            return []
        frames = np.stack([np.asarray(Image.open(f).convert("L"), dtype=np.float32) for f in files])
    diff = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    if not len(diff):
        return []
    rise = diff - np.convolve(diff, np.ones(9) / 9, mode="same")
    threshold = max(1.2, float(np.percentile(rise, 90)))
    events = [i + 1 for i in range(1, len(rise) - 1) if rise[i] > threshold and rise[i] >= rise[i - 1] and rise[i] >= rise[i + 1]]
    out: list[int] = []
    for e in events:
        if not out or e - out[-1] > 4:
            out.append(e)
    return out


def snap(frame: int, events: list[int], window: int = 8) -> int:
    """The picture change nearest `frame` (within `window` frames), else `frame`: the fallback for any cue."""
    near = [e for e in events if abs(e - frame) <= window]
    return min(near, key=lambda e: abs(e - frame)) if near else frame


def snap_to_events(frame: int, events: list[int], window: int = 6) -> int | None:
    """The exact event frame (a cursor click, a keypress) nearest `frame` within `window` frames, else None, so a
    cue tied to an action lands on the very frame it happens. Fall back to `snap` (picture changes) on None."""
    near = [e for e in events if abs(e - frame) <= window]
    return min(near, key=lambda e: (abs(e - frame), e)) if near else None


# --- mix -------------------------------------------------------------------------------------------------

def _windows(spans, ramp: float) -> str:
    """1 inside any of the spans, 0 outside, with `ramp`-second slopes either side (max of trapezoids)."""
    out = "0"
    for start, end in spans:
        out = f"max({out},clip((t-{start - ramp:.3f})/{ramp},0,1)*clip(({end + ramp:.3f}-t)/{ramp},0,1))"
    return out


def music_curve(spoken: list[tuple[float, float]], seconds: float, volume: float, *, duck: float = 0.35, ramp: float = 0.25,
                dialogue: list[tuple[float, float]] = (), dialogue_duck: float | None = None,
                drops: list[tuple[float, float]] = (), alone: list[tuple[float, float]] = (), alone_db: float = 0.0) -> str:
    """An ffmpeg volume expression: fade in and out, dip `duck` under every narrated stretch and `dialogue_duck`
    (deeper) under every character's line, and fall to DROP_DB under the bed for each drop (in, out) with a fast
    cut and a short return; `alone_db` shifts the music-alone stretches (`alone`, 0.5 s ramps). Plain expressions
    only, so it works with minimal ffmpeg builds (no sidechain or fades)."""
    fade = f"clip(t/0.6,0,1)*clip(({seconds:.3f}-t)/2.5,0,1)"
    shape = f"(1-{1 - duck:.3f}*{_windows(spoken, ramp)})"
    if dialogue:
        deep = 10 ** (-DIALOGUE_DUCK_DB / 20) if dialogue_duck is None else dialogue_duck
        shape = f"min({shape},(1-{1 - deep:.3f}*{_windows(dialogue, ramp)}))"
    if alone and alone_db:
        shift = 10 ** (alone_db / 20)
        shape = f"{shape}*(1{shift - 1:+.4f}*{_windows(alone, 0.5)})"
    floor = 10 ** (-DROP_DB / 20)
    for start, end in drops:
        # Down in 60 ms on the cue; back up over DROP_RETURN seconds, arriving on `end` (the next cue lands on full music).
        hole = f"clip((t-{start - 0.03:.3f})/0.06,0,1)*clip(({end:.3f}-t)/{DROP_RETURN},0,1)"
        shape = f"{shape}*(1-{1 - floor:.4f}*{hole})"
    # Commas are escaped: the expression sits inside a filter chain.
    return f"{volume:.3f}*{fade}*{shape}".replace(",", "\\,")


def _loudest_db(path: Path, window: float = 0.4) -> float:
    """Level (dB RMS) of the loudest `window` seconds of a sound."""
    x = _decode(path, 8000)
    n = max(1, int(window * 8000))
    if len(x) < n:
        return _rms_db(x)
    energy = np.convolve(np.square(x), np.ones(n) / n, mode="valid")
    return 10 * math.log10(float(energy.max()) + 1e-12)


def plan_cues(music_cues, seconds: float, lead_db: float = -15.0) -> tuple[list[tuple[float, float]], list[tuple[Path, float, float, float | None]], list[str]]:
    """Music cues ({"type": "drop"|"riser"|"hit", "at": seconds}) as drops (in, out) for `music_curve` and sounds for
    the mix: a riser ends (peaks) on its cue, a hit's impact peaks on its cue; repeats rotate through the variants, and
    each is set by measurement against `lead_db` (the voice's level) so every variant lands as loud.
    Returns (drops, sounds, notes)."""
    cues = sorted(({"type": str(c.get("type") or ""), "at": float(c.get("at") or 0.0)} for c in music_cues or () if isinstance(c, dict)),
                  key=lambda c: c["at"])
    drops, sounds, notes, used = [], [], [], {"riser": 0, "hit": 0}
    for i, cue in enumerate(cues):
        at, kind = cue["at"], cue["type"]
        if not 0 <= at < seconds:
            notes.append(f"Music cue {kind} at {at:.2f} s is outside the film.")
            continue
        if kind == "drop":
            later = [c["at"] for c in cues[i + 1:] if c["at"] > at + 0.2]
            drops.append((at, min(later[0] if later else at + DROP_HOLD, seconds)))
        elif kind in CUE_SOUNDS:
            sound_id, over_voice = CUE_SOUNDS[kind]
            path = variant(sound_id, used[kind])
            used[kind] += 1
            if path is None:
                notes.append(f"Music cue {kind}: the sound library has no {sound_id!r}.")
                continue
            volume = min(4.0, 10 ** ((lead_db + over_voice - _loudest_db(path)) / 20))
            sounds.append((path, at - _peak_of(path), volume, None))
        else:
            notes.append(f"Music cue type {kind!r} is not drop, riser or hit.")
    return drops, sounds, notes


def _measure(path: Path) -> dict:
    """Integrated loudness (LUFS), true peak (dBTP) and loudness range (LU) of a file, from ffmpeg's loudnorm pass."""
    from app.services.marketing_video import binary

    proc = subprocess.run([binary("ffmpeg"), "-nostdin", "-hide_banner", "-i", str(path), "-vn", "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True, timeout=300, env=_env())
    start = proc.stderr.rfind("{")
    text = proc.stderr[start:proc.stderr.find("}", start) + 1] if start >= 0 else ""
    try:
        raw = json.loads(text)
        return {"integrated_lufs": float(raw["input_i"]), "true_peak_dbtp": float(raw["input_tp"]), "lra": float(raw["input_lra"])}
    except (ValueError, KeyError, TypeError) as exc:
        raise SoundError(f"Could not measure the loudness of {path.name}.") from exc


def _loudness(path: Path) -> float:
    try:
        return _measure(path)["integrated_lufs"]
    except SoundError:
        log.warning("Could not measure the loudness of %s; assuming -20 LUFS", path.name)
        return -20.0


def _running_min(x, width: int):
    """Minimum over a centred window of `width` samples (van Herk/Gil-Werman: linear time, any width)."""
    half = width // 2
    n = len(x)
    padded = np.concatenate([np.ones(half, x.dtype), x, np.ones(width + half, x.dtype)])
    blocks = padded[: (len(padded) // width) * width].reshape(-1, width)
    forward = np.minimum.accumulate(blocks, axis=1).ravel()
    backward = np.minimum.accumulate(blocks[:, ::-1], axis=1)[:, ::-1].ravel()
    i = np.arange(n)
    return np.minimum(backward[i], forward[i + width - 1])


def _limit(path: Path, gain_db: float, ceiling_db: float = CEILING_DB) -> dict:
    """Apply gain, then a look-ahead limiter (in place, 16-bit stereo): the gain eases down ~3 ms before a peak and back
    up after it, so the waveform keeps its shape. Clipping-style limiters make corners that overshoot after AAC encoding.
    Returns how hard it worked: the share of the film reduced by more than 1 dB, and the deepest reduction."""
    with wave.open(str(path)) as w:
        params = w.getparams()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    channels = params.nchannels
    x = data.reshape(-1, channels) * (10 ** (gain_db / 20))
    ceiling = 10 ** (ceiling_db / 20)
    level = np.abs(x).max(axis=1)
    need = np.minimum(1.0, ceiling / np.maximum(level, 1e-9))
    attack = max(8, int(params.framerate * 0.003))
    held = _running_min(need, 2 * attack + 1)
    box = np.ones(attack) / attack
    # Held over ±3 ms then averaged over 3 ms: never above what any nearby peak needs, and free of corners.
    gain = np.convolve(np.pad(held, (attack // 2, attack - 1 - attack // 2), mode="edge"), box, mode="valid")
    y = np.clip(x * gain[:, None], -ceiling, ceiling)
    with wave.open(str(path), "wb") as w:
        w.setparams(params)
        w.writeframes((y.ravel() * 32767).astype(np.int16).tobytes())
    return {"limited_share": round(float(np.mean(gain < 10 ** (-1 / 20))), 4), "max_reduction_db": round(float(-20 * np.log10(max(gain.min(), 1e-6))), 1)}


def _seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def _alone_spans(lines: list[tuple[float, float]], seconds: float) -> list[tuple[float, float]]:
    """Stretches of at least ALONE_MIN seconds where nobody speaks (the music plays alone), inset from the lines."""
    spans, cursor = [], 0.0
    for start, end in sorted(lines) + [(seconds + 1.0, seconds + 1.0)]:
        if min(start, seconds) - cursor >= ALONE_MIN:
            spans.append((cursor + 0.4 if cursor else 0.0, min(start, seconds) - 0.4))
        cursor = max(cursor, end)
    return spans


def _duration(path: Path) -> float:
    """Length in seconds of any audio file (WAV read directly, else probed)."""
    if path.suffix.lower() == ".wav":
        try:
            return _seconds(path)
        except (wave.Error, EOFError):
            pass
    from app.services.marketing_video import probe

    return float(probe(path).get("format", {}).get("duration") or 0.0)


def master(raw_video: Path, final: Path, seconds: float, *, voice: list[tuple[Path, float]], music: tuple[Path, float, float] | None,
           sfx: list[tuple[Path, float, float, float | None]], work: Path, dialogue: list[tuple[Path, float]] = (),
           music_cues: list[dict] = ()) -> dict:
    """Mix and master the film's sound onto `raw_video`, writing `final`.

    voice: narration (WAV file, start s); the music sits MUSIC_UNDER_VOICE dB under it between lines and dips about
      9 dB further under speech. dialogue: characters' lines (WAV file, start s), mixed like the voice, with the music
      dipping DIALOGUE_DUCK_DB under them. music: (file, start_in_track, volume; 0.5 neutral). sfx: (file, start,
      volume, max_length). music_cues: {"type": "drop"|"riser"|"hit", "at": seconds}: a drop takes the music down
      DROP_DB until the next cue (or DROP_HOLD s), a riser ends on its cue, a hit's impact peaks on it.
    Mastered to TARGET_LUFS integrated with true peaks at or under -1 dBTP; only peaks reach the limiter, so the
    arrangement keeps its dynamics. Returns integrated_lufs, true_peak_dbtp, lra (loudness range, LU), the limiter's
    work and what was mixed."""
    from app.services.marketing_video import binary, run

    inputs: list[str] = []
    filters, voice_labels, fx_labels = [], [], []
    notes: list[str] = []

    def add(args: list[str]) -> int:
        inputs.extend(args)
        return sum(1 for a in inputs if a == "-i") - 1

    lines = [(path, start, "v") for path, start in voice] + [(path, start, "d") for path, start in dialogue]
    for path, start, kind in lines:
        i = add(["-i", str(path)])
        ms = int(start * 1000)
        filters.append(f"[{i}:a]aresample={RATE},aformat=channel_layouts=stereo,adelay={ms}|{ms}[{kind}{i}]")
        voice_labels.append(f"[{kind}{i}]")
    spoken = [(start, start + _seconds(path)) for path, start in voice]
    said = [(start, start + _seconds(path)) for path, start in dialogue]
    leads = list(voice) or list(dialogue)
    voice_db = float(np.mean([_rms_db(_decode(p, 8000)) for p, _ in leads])) if leads else None
    drops, cue_sounds, cue_notes = plan_cues(music_cues, seconds, voice_db if voice_db is not None else -15.0) if music else ([], [], [])
    notes += cue_notes
    alone = _alone_spans(spoken + said, seconds) if music and leads else []
    parts = []
    if voice_labels:
        filters.append(f"{''.join(voice_labels)}amix=inputs={len(voice_labels)}:normalize=0:dropout_transition=0[voice]")
        parts.append("[voice]")
    bed = None
    if music:
        path, offset, volume = music
        # Levels from measurement: the bed sits MUSIC_UNDER_VOICE dB under the voice between lines (the script's
        # volume shifts it: 0.5 is neutral), and dips further under speech.
        gain = volume
        if voice_db is not None:
            music_db = _rms_db(_decode(path, 8000)[: int(seconds * 8000)])
            gain = 10 ** ((voice_db - MUSIC_UNDER_VOICE + 20 * math.log10(max(volume, 0.05) / 0.5) - music_db) / 20)
        # Repeated inputs joined by concat when the track is shorter than the film (-stream_loop with atrim never ends).
        offset = max(0.0, offset)
        copies = max(1, math.ceil((seconds + offset) / max(_duration(path), 0.5)))
        first = add(["-i", str(path)])
        for _ in range(copies - 1):
            add(["-i", str(path)])
        joined = "".join(f"[{first + k}:a]" for k in range(copies)) + f"concat=n={copies}:v=0:a=1," if copies > 1 else f"[{first}:a]"

        def bed(alone_db: float) -> str:
            curve = music_curve(spoken, seconds, gain, duck=0.35 if voice else 1.0, dialogue=said, drops=drops, alone=alone, alone_db=alone_db)
            return (f"{joined}aresample={RATE},aformat=channel_layouts=stereo,atrim={offset:.3f}:{offset + seconds:.3f},asetpts=PTS-STARTPTS,"
                    f"volume='{curve}':eval=frame[bed]")
        parts.append("[bed]")
    for path, start, volume, length in list(sfx) + cue_sounds:
        if start >= seconds:
            continue
        i = add(["-i", str(path)])
        head = max(0.0, -start)  # a sound whose peak lands before it could start loses its head instead
        trim = f"atrim={head:.3f}:{head + length:.3f}," if length else (f"atrim=start={head:.3f}," if head else "")
        ms = int(max(0.0, start) * 1000)
        filters.append(f"[{i}:a]aresample={RATE},aformat=channel_layouts=stereo,{trim}volume={volume:.2f},adelay={ms}|{ms}[x{i}]")
        fx_labels.append(f"[x{i}]")
    parts += fx_labels
    premaster = work / "premaster.wav"
    if not parts:
        run([binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-i", str(raw_video), "-c:v", "copy", "-an", "-movflags", "+faststart", str(final)], timeout=300)
        return {"integrated_lufs": None, "true_peak_dbtp": None, "lra": None, "music": False, "sfx": 0, "dialogue": 0, "cues": 0, "notes": notes}
    # The premaster keeps HEADROOM_DB of headroom (16-bit): stacked voice, music and hits never clip before the limiter.
    # apad has a fixed length: an endless apad cut by atrim sometimes never finishes (ffmpeg's threaded scheduler).
    out = (f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:dropout_transition=0,volume={10 ** (-HEADROOM_DB / 20):.4f},"
           f"apad=whole_len={int(round(seconds * RATE))},atrim=0:{seconds:.3f}[out]")

    def premix(alone_db: float) -> float:
        graph = filters + ([bed(alone_db)] if bed else []) + [out]
        run([binary("ffmpeg"), "-nostdin", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph), "-map", "[out]", "-ar", str(RATE), "-ac", "2",
             "-c:a", "pcm_s16le", str(premaster)], timeout=600)
        return _measure(premaster)["lra"]

    # Dynamics come from the arrangement. When a film is still flatter than LRA_RANGE, the music-alone stretches
    # (intro, long gaps, end card) step down a little so the voiced passages stand out; the voice and its music bed
    # between lines keep their levels.
    alone_db, lra = 0.0, premix(0.0)
    if alone and lra < LRA_RANGE[0]:
        for step in ALONE_STEPS:
            alone_db, lra = step, premix(step)
            if lra >= LRA_RANGE[0]:
                break
    # Two steps to an exact loudness with no overshoot: measure, apply gain under a limiter, then encode.
    limiter: dict = {}
    for _ in range(2):
        gap = TARGET_LUFS - _loudness(premaster)
        if abs(gap) < 0.4:
            break
        limiter = _limit(premaster, gap)

    def encode() -> dict:
        run([binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-i", str(raw_video), "-i", str(premaster), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "256k", "-t", f"{seconds:.3f}", "-movflags", "+faststart", str(final)], timeout=300)
        return _measure(final)

    measured = encode()
    # The encoder can still add a little overshoot: pull the ceiling down by what it added and encode once more.
    ceiling = CEILING_DB
    for _ in range(3):
        peak = measured.get("true_peak_dbtp")
        if peak is None or peak <= -1.0:
            break
        ceiling -= (peak + 1.0) + 0.4
        limiter = _limit(premaster, 0.0, ceiling)
        measured = encode()
    if measured["lra"] < LRA_RANGE[0] or measured["lra"] > LRA_RANGE[1]:
        log.info("Film master loudness range %.1f LU is outside %s LU", measured["lra"], LRA_RANGE)
    return {**measured, **limiter, "music": bool(music), "sfx": len(fx_labels), "dialogue": len(said), "cues": len(drops) + len(cue_sounds),
            "music_alone_db": alone_db, "notes": notes}


def voice_over_music_db(final: Path, spoken: list[tuple[float, float]], seconds: float) -> float | None:
    """How much louder speech passages are than the music-only gaps (dB): a quick check that the voice leads."""
    if not spoken:
        return None
    x = _decode(final, 8000)
    rate = 8000

    def rms(a: float, b: float) -> float:
        seg = x[int(a * rate):int(b * rate)]
        return 20 * math.log10(float(np.sqrt(np.mean(seg ** 2))) + 1e-9) if len(seg) else -90.0

    talk = [rms(a + 0.2, b - 0.2) for a, b in spoken if b - a > 0.6]
    def pauses(min_gap: float, pad: float) -> list[float]:
        out, cursor = [], 0.0
        for a, b in sorted(spoken):
            if a - cursor > min_gap:
                out.append(rms(cursor + pad, a - pad))
            cursor = b
        if seconds - cursor > min_gap:
            out.append(rms(cursor + pad, seconds - pad))
        return out

    # Long pauses first; dense narration (pauses under a second) is measured in its short breaths and the tail.
    gaps = pauses(1.2, 0.3) or pauses(0.5, 0.12)
    if not talk or not gaps:
        return None
    return round(float(np.mean(talk) - np.mean(gaps)), 1)
