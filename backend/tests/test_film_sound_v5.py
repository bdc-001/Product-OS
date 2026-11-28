"""Launch-film sound: dialogue ducking, music cues (drop, riser, hit), loudness range, sound variants, event snapping,
music rotation and tempo (services/film_sound.py, film_music.py). Synthetic audio only."""

import json
import wave

import numpy as np
import pytest

from app.services import film_music, film_sound

RATE = 44100


def _write(path, x, rate=RATE):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def _sine(path, freq, seconds, amp=0.3):
    t = np.arange(int(seconds * RATE)) / RATE
    return _write(path, amp * np.sin(2 * np.pi * freq * t))


def _beats(path, bpm, seconds=12.0, hats=0.0, rate=RATE):
    """Kicks on every beat (from 0.25 s) and, optionally, hats of strength `hats` on the off-beats."""
    t = np.arange(int(seconds * rate)) / rate
    beat = 60 / bpm
    x = 0.02 * np.sin(2 * np.pi * 220 * t)
    rng = np.random.default_rng(1)
    for k in range(int(seconds / beat)):
        i = int((0.25 + k * beat) * rate)
        n = int(0.08 * rate)
        x[i:i + n] += 0.8 * np.sin(2 * np.pi * 60 * t[:n]) * np.exp(-np.arange(n) / (0.02 * rate))
        if hats:
            j = int((0.25 + (k + 0.5) * beat) * rate)
            m = int(0.04 * rate)
            x[j:j + m] += hats * rng.standard_normal(m)[: len(x[j:j + m])] * np.exp(-np.arange(m) / (0.008 * rate))[: len(x[j:j + m])]
    return _write(path, x, rate)


@pytest.fixture(scope="module")
def raw_video(tmp_path_factory):
    """12 s of picture (one still, libx264)."""
    from PIL import Image

    from app.services.marketing_video import binary, run

    folder = tmp_path_factory.mktemp("video")
    still = folder / "still.png"
    Image.new("RGB", (320, 180), (20, 40, 90)).save(still)
    video = folder / "raw.mp4"
    run([binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(still), "-t", "12", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(video)])
    return video


def _band_db(x, rate, a, b, freq):
    """Level (dB) of one frequency in [a, b) seconds of a mono signal."""
    seg = x[int(a * rate):int(b * rate)]
    window = np.hanning(len(seg))
    spectrum = np.abs(np.fft.rfft(seg * window)) * 2 / window.sum()   # amplitude, whatever the length
    bins = np.fft.rfftfreq(len(seg), 1 / rate)
    k = int(np.argmin(np.abs(bins - freq)))
    return 20 * np.log10(spectrum[k - 2:k + 3].max() + 1e-9)


MUSIC_HZ = 1500   # the "music" is a pure tone the voices never reach
VOICE_HZ = 300


def test_dialogue_ducks_the_music_deeper_than_narration_and_the_master_hits_its_targets(tmp_path, raw_video):
    music = _sine(tmp_path / "bed.wav", MUSIC_HZ, 12.0, 0.3)
    narration = _sine(tmp_path / "narration.wav", VOICE_HZ, 2.5, 0.25)
    line = _sine(tmp_path / "line.wav", VOICE_HZ, 2.5, 0.25)
    final = tmp_path / "final.mp4"
    out = film_sound.master(raw_video, final, 11.0, voice=[(narration, 1.0)], dialogue=[(line, 5.5)], music=(music, 0.0, 0.5), sfx=[], work=tmp_path)
    print(f"master: {out['integrated_lufs']} LUFS, {out['true_peak_dbtp']} dBTP, LRA {out['lra']} LU, limited {out['limited_share']:.2%}")
    assert abs(out["integrated_lufs"] - film_sound.TARGET_LUFS) <= 1.0 and out["true_peak_dbtp"] <= -1.0
    assert isinstance(out["lra"], float) and out["lra"] > 0 and out["dialogue"] == 1
    x = film_sound._decode(final, 8000)
    gap = _band_db(x, 8000, 4.1, 4.9, MUSIC_HZ)             # music alone between the two lines
    under_narration = _band_db(x, 8000, 1.8, 3.0, MUSIC_HZ)
    under_dialogue = _band_db(x, 8000, 6.3, 7.5, MUSIC_HZ)
    print(f"music: alone {gap:.1f} dB, under narration {under_narration:.1f} dB, under dialogue {under_dialogue:.1f} dB")
    assert abs((gap - under_dialogue) - (film_sound.DIALOGUE_DUCK_DB + out["music_alone_db"])) < 1.5   # 12 dB under a character
    assert abs((gap - under_narration) - (9.1 + out["music_alone_db"])) < 1.5                          # about 9 dB under narration


def test_a_drop_takes_the_music_away_until_it_comes_back(tmp_path, raw_video):
    music = _sine(tmp_path / "bed.wav", MUSIC_HZ, 12.0, 0.3)
    final = tmp_path / "final.mp4"
    out = film_sound.master(raw_video, final, 10.0, voice=[], music=(music, 0.0, 0.5), sfx=[], work=tmp_path,
                            music_cues=[{"type": "drop", "at": 4.0}])
    assert out["cues"] == 1 and out["lra"] is not None
    x = film_sound._decode(final, 8000)
    before = _band_db(x, 8000, 1.5, 3.5, MUSIC_HZ)
    during = _band_db(x, 8000, 4.2, 6.6, MUSIC_HZ)
    after = _band_db(x, 8000, 7.15, 7.45, MUSIC_HZ)           # a drop with no later cue lasts DROP_HOLD (3 s)
    print(f"drop: before {before:.1f} dB, during {during:.1f} dB, after {after:.1f} dB")
    assert before - during >= 25.0 and abs(before - after) < 3.0
    # A later cue ends the drop instead: the music is back for the hit.
    drops, sounds, notes = film_sound.plan_cues([{"type": "hit", "at": 5.0}, {"type": "drop", "at": 3.0}], 10.0)
    assert drops == [(3.0, 5.0)] and len(sounds) == 1 and notes == []


def test_a_hit_peaks_on_its_cue_and_a_riser_ends_on_it(tmp_path, raw_video):
    fps = 30
    frame = 96                                                # 3.2 s
    music = _sine(tmp_path / "bed.wav", MUSIC_HZ, 12.0, 0.3)
    final = tmp_path / "final.mp4"
    film_sound.master(raw_video, final, 8.0, voice=[], music=(music, 0.0, 0.02), sfx=[], work=tmp_path,
                      music_cues=[{"type": "hit", "at": frame / fps}])
    x = np.abs(film_sound._decode(final, 11025))
    envelope = np.convolve(x, np.ones(110) / 110, mode="same")
    assert abs(int(round(np.argmax(envelope) / 11025 * fps)) - frame) <= 1
    _, sounds, _ = film_sound.plan_cues([{"type": "riser", "at": 6.0}, {"type": "hit", "at": 6.0}, {"type": "hit", "at": 7.0}], 8.0)
    (riser, r_start, _, _), (hit1, h1, _, _), (hit2, h2, _, _) = sounds
    assert abs(r_start + film_sound._peak_of(riser) - 6.0) < 1e-6 and film_sound._peak_of(riser) > 1.0   # it builds into the cue
    assert abs(h1 + film_sound._peak_of(hit1) - 6.0) < 1e-6 and hit1 != hit2                               # repeats rotate


def test_variants_round_robin_within_a_group():
    files = [film_sound.variant("click", n) for n in range(4)]
    assert files[0].name == "click.mp3" and len({f.name for f in files[:3]}) == 3 and files[3] == files[0]
    assert film_sound.variant("click-2", 0).name == "click-2.mp3" and film_sound.variant("nope", 0) is None
    sounds = film_sound.library()
    assert all(set(s) == {"id", "category", "group", "seconds", "description"} for s in sounds)   # what the writer sees
    groups = {}
    for s in sounds:
        groups.setdefault(s["group"], []).append(s["id"])
    for group in ("click", "pop", "whoosh", "soft-whoosh", "paper-slide", "impact", "typing", "message-sent", "notification", "call-end", "tick"):
        assert len(groups.get(group, [])) >= 2, group
    manifest = json.loads((film_sound.LIBRARY_DIR / "manifest.json").read_text())
    for item in manifest["sounds"]:
        assert item["license"].startswith("CC0") and item["source"].startswith("https://") and item.get("peak") is not None
        assert not any(w in item["description"].lower() for w in ("failed build", "deploy", "terminal"))


def test_cues_snap_to_exact_events_else_fall_back():
    events = [30, 44, 47, 90]
    assert film_sound.snap_to_events(45, events) == 44          # nearest; a tie goes to the earlier frame
    assert film_sound.snap_to_events(46, events) == 47
    assert film_sound.snap_to_events(60, events) is None and film_sound.snap_to_events(60, events, window=30) == 47
    assert film_sound.snap_to_events(10, []) is None
    assert film_sound.snap(60, events) == 60                    # picture changes stay the fallback


@pytest.fixture
def ten_tracks(tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    items = [{"id": f"track-{i}", "file": f"tracks/t{i}.mp3", "title": f"Track {i}", "genre": "electronic", "moods": ["positive"], "energy": "medium",
              "bpm": 120, "seconds": 90} for i in range(10)]
    (root / "manifest.json").write_text(json.dumps({"version": 1, "tracks": items}))
    monkeypatch.setattr(film_music.settings, "film_music_dir", str(root))
    history = tmp_path / "history.json"
    monkeypatch.setattr(film_music, "_history_path", lambda: history)
    return root


def test_a_small_library_still_rotates(ten_tracks):
    assert len(film_music.catalogue()) == 10
    film_music.remember("track-3", "Launch A")
    assert "track-3" not in {t["id"] for t in film_music.catalogue()} and len(film_music.catalogue()) == 9
    assert "recent films" in film_music.check_choice("track-3") and film_music.check_choice("track-4") == ""
    for i in (4, 5, 6, 7, 8, 9, 0, 1):                          # nine films so far, newest last
        film_music.remember(f"track-{i}")
    blocked = film_music.blocked()
    assert len(blocked) == 10 - film_music.MIN_CHOICES          # three tracks always remain to choose from
    assert {"track-1", "track-0", "track-9"} <= blocked          # the newest are refused first...
    assert {"track-3", "track-4"}.isdisjoint(blocked)            # ...the oldest are free again
    assert len(film_music.catalogue()) == film_music.MIN_CHOICES


def test_a_half_time_reading_is_doubled_when_the_double_fits(tmp_path):
    bpm, _ = film_sound.detect_tempo(_beats(tmp_path / "half.wav", 70, hats=0.5))
    assert abs(bpm - 140) <= 2
    bpm, _ = film_sound.detect_tempo(_beats(tmp_path / "plain.wav", 128))
    assert abs(bpm - 128) <= 2
