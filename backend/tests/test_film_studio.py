"""Launch films: PMM inputs plus the platform's base skills (services/film_studio.py, film_music.py, film_sound.py)."""

import json
from pathlib import Path
import struct
import wave

import pytest

from app.services import film_music, film_sound, film_studio


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A small music library (test tones) in a temporary folder, with its own film history."""
    root = tmp_path / "music"
    (root / "tracks").mkdir(parents=True)
    items = []
    for i, (bpm, seconds) in enumerate([(120, 20.0), (128, 6.0)] + [(100, 8.0)] * 30):
        name = f"t{i}.wav"
        _tone_track(root / "tracks" / name, bpm, seconds=seconds)
        items.append({"id": f"track-{i}", "file": f"tracks/{name}", "title": f"Track {i}", "genre": "modern electronic", "moods": ["confident"],
                      "energy": "high", "instruments": ["synths"], "bpm": bpm, "seconds": seconds, "downbeat": 0.25,
                      "sections": [{"name": "Intro", "start": 0, "end": 2}], "license": "test"})
    (root / "manifest.json").write_text(json.dumps({"version": 1, "tracks": items}))
    monkeypatch.setattr(film_music.settings, "film_music_dir", str(root))
    history = tmp_path / "history.json"
    monkeypatch.setattr(film_music, "_history_path", lambda: history)
    return root


def _wav(path, seconds=1.0, rate=44100):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * ((i // 50) % 2 * 2 - 1))) for i in range(int(seconds * rate))))
    return path


def test_films_always_use_opus_5_5_at_high_effort(monkeypatch):
    from app.services import workspace

    assert film_studio.FILM_MODEL == "claude-opus-5-5" == workspace.PINNED_MODELS["marketing_film"] and film_studio.EFFORT == "high"
    # whatever the workspace's routes say, through its Anthropic provider
    monkeypatch.setattr(workspace, "effective_llm", lambda: {
        "providers": {"main": {"protocol": "openai"}, "claude": {"protocol": "anthropic"}},
        "provider_keys": {"main": "k1", "claude": "k2"}, "routes": {"default": {"provider": "main", "model": "some-model"}}})
    got = workspace.resolve_llm("marketing_film")
    assert got["model"] == "claude-opus-5-5" and got["protocol"] == "anthropic" and got["provider"] == "claude"


def test_film_code_check_allows_only_safe_code():
    ok = """import React from 'react';
import {AbsoluteFill, Sequence} from 'remotion';
import {asset, useBrand} from '@studio/runtime';
export default function Film() { return <AbsoluteFill><svg xmlns="http://www.w3.org/2000/svg" /></AbsoluteFill>; }"""
    assert film_studio.check_code(ok) == []
    for bad, why in [
        ("import fs from 'fs';", "Import 'fs'"),
        ("const x = fetch('/a');", "fetch()"),
        ("const w = new WebSocket('wss://x');", "WebSocket"),
        ("eval('1');", "eval()"),
        ("const m = import('lodash');", "dynamic import"),
        ("<img src='https://evil.example/a.png'/>", "Remote URLs"),
        ("<iframe src='/x'/>", "iframe"),
        ("document.cookie", "document.cookie"),
    ]:
        problems = film_studio.check_code(ok + "\n" + bad)
        assert any(why.lower() in p.lower() for p in problems), (bad, problems)
    assert any("export default" in p for p in film_studio.check_code("const Film = () => null;"))


TRANSCRIPT = {"title": "Voice cloning", "look": "Problem palette (dark, desaturated) for acts 1-2, one switch to light brand colours at the reveal.",
              "music": {"track": "track-0"}, "music_cues": [{"type": "drop", "row": "call", "at": 4}, {"type": "hit", "row": "reveal", "at": 0}],
              "characters": [{"id": "meena", "name": "Meena", "role": "a bank customer in Chennai", "look": "woman in her forties, hair tied back",
                              "outfit": "a navy kurta", "setting": "her kitchen in the evening", "expressions": ["frustrated", "pleased"]}],
              "scenes": [
    {"id": "book", "act": 1, "start": 0, "end": 6, "visual": "A brand guidelines book flips open by itself; the last page, Voice, is blank.",
     "audio": [{"text": "You spent months on your logo, your colours, your fonts."}], "caption_highlight": "logo",
     "sfx": [{"at": 0.5, "sound": "swoosh", "note": "page flips"}]},
    {"id": "call", "act": 2, "start": 6, "end": 13, "visual": "Close on one call: Meena answers, frowns, and her thumb drifts to End Call.",
     "cast": [{"id": "meena", "expression": "frustrated"}],
     "audio": [{"speaker": "customer", "character": "Meena", "text": "Hmm, who is this?"},
               {"text": "A voice with no identity is easy to hang up on."}], "caption_highlight": "hang",
     "sfx": [{"at": 2.0, "sound": "error", "note": "beep as the call drops"}]},
    {"id": "reveal", "act": 3, "start": 13, "end": 16, "visual": "The blank Voice page fills with a waveform in brand colours; the logo builds from its mark.",
     "on_screen": "Voice Cloning by Acme", "logo": True},
    {"id": "how", "act": 4, "start": 16, "end": 24, "visual": "The voice studio screen: a line is recorded, the timer ring fills, a voice card appears.",
     "screens": ["s1"], "audio": [{"text": "Record a few clean seconds of the voice you want."}], "caption_highlight": "voice"},
    {"id": "again", "act": 5, "start": 24, "end": 30, "visual": "The same call again: Meena answers, smiles and stays on the line.",
     "cast": [{"id": "meena", "expression": "pleased"}], "audio": [{"speaker": "customer", "character": "Meena", "text": "Ah, yes. Tell me."}]},
    {"id": "end", "act": 5, "start": 30, "end": 33, "visual": "End frame: the logo and one line.", "logo": True,
     "audio": [{"text": "Every call, the same voice. Yours."}], "caption_highlight": "Yours"},
]}
SHOTS = [{"id": "s1", "caption": "Voice studio", "section": ""}]


@pytest.fixture(autouse=True)
def film_inputs(monkeypatch):
    """The film's inputs (cast, screenshots, logo parts) as a workspace would have them."""
    monkeypatch.setattr(film_studio, "logo_parts", lambda: {"mark": True, "wordmark": True, "logo_dark": True, "logo_light": True})
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: SHOTS)
    monkeypatch.setattr(film_studio, "screen_file", lambda sid: None)


def test_the_transcript_has_timestamps_visuals_characters_and_sounds(library):
    script = film_studio.FilmScript.model_validate(TRANSCRIPT)
    cast = {"narrator": "v1", "customer": "v2"}
    assert film_studio.check_script(script, SHOTS, cast, 60) is script
    assert "materials" not in film_studio.Scene.model_fields  # scenes take no visual materials: the model designs every visual
    bad = json.loads(json.dumps(TRANSCRIPT))
    bad["music"] = {"track": "not-a-track"}
    bad["scenes"][1]["audio"].append({"speaker": "agent", "character": "AI agent", "text": "வணக்கம் மீனா", "language": "ta"})  # no agent voice, no subtitle
    bad["scenes"][0]["sfx"] += [{"at": 1, "sound": "pop", "generate": "a pop"}, {"at": 1, "sound": "kazoo"}, {"at": 20, "sound": "pop"},
                                {"word": "banana", "sound": "pop"}]
    with pytest.raises(ValueError) as err:
        film_studio.check_script(film_studio.FilmScript.model_validate(bad), SHOTS, cast, 60)
    text = str(err.value)
    assert "not in music_library" in text and "no agent voice" in text and "needs an English subtitle" in text
    assert "exactly one of sound or generate" in text and "not in sound_library" in text and "outside the row" in text
    assert "word 'banana' is not in the row's audio" in text
    long = json.loads(json.dumps(TRANSCRIPT))
    long["scenes"][1]["audio"][1]["text"] = " ".join(["go"] * 100)
    with pytest.raises(ValueError, match="keep it under 30"):
        film_studio.check_script(film_studio.FilmScript.model_validate(long), SHOTS, cast, 30)
    with pytest.raises(ValueError):
        film_studio.FilmScript.model_validate({**TRANSCRIPT, "scenes": [{**TRANSCRIPT["scenes"][0], "start": 5, "end": 4}] * 3})


def test_each_line_is_voiced_in_its_speakers_voice_and_joined(tmp_path, monkeypatch):
    spoken = []

    def speak(text, path, *, preview=False, profile=None):
        spoken.append((text, profile["voice_id"], profile["language"]))
        _wav(path, seconds=1.0)

    monkeypatch.setattr("app.services.marketing_video.speak", speak)
    rows = film_studio._narrate(TRANSCRIPT, tmp_path / "voice", preview=False)  # voices: Settings → Brand voices
    assert spoken[1] == ("Hmm, who is this?", "voice-customer", "en") and spoken[2][1] == "voice-narrator"
    call = rows[1]
    assert [round(l["start"], 2) for l in call["lines"]] == [0.0, 1.3] and abs(call["spoken"] - 2.3) < 0.01  # 1 s + 0.3 s gap + 1 s
    assert {w["line"] for w in call["words"]} == {0, 1} and rows[2]["audio"] is None


def test_timeline_cuts_on_the_beat_and_keeps_the_voice_whole():
    scenes = [{"id": "a", "start": 0, "end": 1, "visual": "v", "audio": "x.wav", "spoken": 2.0,
               "lines": [{"speaker": "customer", "character": "Meena", "text": "Hello there", "language": "en", "start": 0.1, "end": 1.0}],
               "words": [{"word": "Hello", "start": 0.1, "end": 0.5, "line": 0}, {"word": "there", "start": 0.6, "end": 1.0, "line": 0}],
               "sfx": [{"at": 0.5, "note": "beep"}, {"at": 0.0, "word": "there", "note": "lands on the word"}]},
              {"id": "b", "start": 1, "end": 3.5, "visual": "v", "audio": None, "spoken": 0, "words": [], "lines": []}]
    props = film_studio.timeline(scenes, "portrait", bpm=120)  # half bar = 1 s
    assert (props["width"], props["height"], props["fps"], props["bpm"]) == (1080, 1920, 30, 120)
    first, second = props["scenes"]
    assert first["frames"] == 90 and first["words"][1] == {"text": "there", "from": 18, "to": 30, "line": 0}  # 2.45 s → 3 s
    assert first["lines"][0]["character"] == "Meena"
    assert first["sfx"] == [{"at": 15, "note": "beep", "cue": 0}, {"at": 18, "note": "lands on the word", "cue": 1}]  # a word wins over `at`
    assert second["from"] == 90 and second["frames"] == 90 and props["durationInFrames"] == 180  # planned 2.5 s → 3 s
    odd = film_studio.timeline(scenes, "landscape", bpm=112)  # cuts stay on the grid without drift
    half = 120 / 112 * 30
    assert all(abs(s["from"] / half - round(s["from"] / half)) < 0.02 for s in odd["scenes"])


def test_the_final_transcript_and_captions_use_real_timestamps():
    props = {"scenes": [{"id": "call", "from": 180, "frames": 210, "lines": [
        {"speaker": "customer", "character": "Meena", "text": "Hmm, who is this?", "language": "en", "subtitle": "", "from": 0, "to": 30},
        {"speaker": "agent", "character": "AI agent", "text": "வணக்கம் மீனா", "language": "ta", "subtitle": "Hello Meena", "from": 40, "to": 80}]}]}
    content = {"title": "Voice cloning", "scenes": [{"id": "call", "visual": "Meena answers.", "on_screen": "", "sfx": [{"note": "beep"}]}]}
    md = film_studio.transcript_markdown(content, props)
    assert "| Timestamp | Visual | Voiceover / Audio |" in md
    assert '| 00:06–00:13 | Meena answers. | Meena: "Hmm, who is this?" AI agent: "வணக்கம் மீனா" (Hello Meena) (beep) |' in md
    srt = film_studio._srt(props)
    assert "00:00:06,000 --> 00:00:07,000\nMeena: Hmm, who is this?" in srt and "AI agent: Hello Meena" in srt


def test_a_failed_audit_reanimates_only_the_failing_scene(tmp_path, monkeypatch):
    """Stage 4 sends only the failing scene back to stage 3, with its points; the transcript and passing scenes stay."""
    props = {"width": 1920, "height": 1080, "bpm": 120, "brand": {}, "assets": [],
             "scenes": [{"id": sid, "from": i * 90, "frames": 90} for i, sid in enumerate(("a", "b", "c"))]}
    script = {"title": "t", "look": "flat", "scenes": [{"id": sid, "start": 0, "end": 3, "visual": "v", "audio": []} for sid in ("a", "b", "c")]}
    calls, renders = [], []

    def model(surface, system, payload, **kw):
        if system.startswith("You audit"):
            round_ = sum(1 for c in calls if c[0] == "audit") + 1
            calls.append(("audit", sorted(r["id"] for r in payload["rows"])))
            failing = [{"id": "b", "ok": False, "problems": ["the subtitle overlaps the card"]}] if round_ == 1 else []
            return {"scenes": failing + [{"id": r["id"], "ok": True} for r in payload["rows"] if not failing or r["id"] != "b"], "shared": []}
        if "shared.tsx" in system and "art director" in system:
            calls.append(("shared", None))
            return {"code": "import React from 'react';\nexport const Title = () => null;"}
        calls.append(("scene", payload["row"]["id"], payload.get("problems")))
        return {"code": "import React from 'react';\nimport {Title} from './shared';\nexport default function Scene() { return null; }"}

    def render(work, mode, frames=None, timeout=0):
        if mode == "check":  # the code checks' render: nothing to report in this film
            (work / "check").mkdir(exist_ok=True)
            (work / "check" / "report.json").write_text("[]")
            return ""
        renders.append(sorted({f // 90 for f in frames or []}))
        (work / "stills").mkdir(exist_ok=True)
        from PIL import Image
        for f in frames or []:
            Image.new("RGB", (192, 108), (f % 255, 0, 0)).save(work / "stills" / f"frame-{f}.png")
        return ""

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    monkeypatch.setattr(film_studio, "_render", render)
    monkeypatch.setattr(film_studio, "design_brief", lambda ds=None: {})
    # per-scene code checks are retired: the scene-strip review (on by default) is the per-scene judge
    monkeypatch.setattr(film_studio, "_auto_checks", lambda *a, **k: (_ for _ in ()).throw(AssertionError("code checks must not run")))
    monkeypatch.setattr(film_studio.settings, "film_model_audit", True)
    record = film_studio._animate(script, props, tmp_path, lambda *a: None)
    assert record["passed"] is True and len(record["rounds"]) == 2
    assert [c for c in calls if c[0] == "shared"] == [("shared", None)]                       # the visual system once
    scene_calls = [c for c in calls if c[0] == "scene"]
    assert sorted(c[1] for c in scene_calls[:3]) == ["a", "b", "c"] and all(c[2] is None for c in scene_calls[:3])
    assert scene_calls[3:] == [("scene", "b", ["the subtitle overlaps the card"])]            # only b, with its points
    assert [c for c in calls if c[0] == "audit"] == [("audit", ["a", "b", "c"]), ("audit", ["b"])]  # round 2 audits b only
    assert renders[:2] == [[0, 1, 2], [1]]                                                     # only b's stills again
    film = tmp_path / "film"
    assert {p.name for p in film.glob("*.tsx")} == {"Film.tsx", "shared.tsx", "scene-a.tsx", "scene-b.tsx", "scene-c.tsx"}
    assert "import Scene1, * as Mod1 from './scene-b';" in (film / "Film.tsx").read_text()               # the shell is ours, not the model's


def test_scene_files_may_import_only_the_shared_system():
    scene = "import React from 'react';\nimport {Title} from './shared';\nexport default function Scene() { return null; }"
    assert film_studio.check_code(scene, kind="scene") == []
    assert any("'./shared'" in p for p in film_studio.check_code(scene, kind="film"))
    assert any("'./other'" in p for p in film_studio.check_code(scene.replace("./shared", "./other"), kind="scene"))
    assert film_studio.check_code("export const Title = () => null;", kind="shared") == []
    assert film_studio._culprits("Error in scene-b.tsx: x is not defined", ["a", "b"]) == {"b"}


def test_no_sound_is_synthesised_in_code_and_the_library_is_real_and_licensed():
    from app.config import ROOT

    assert not hasattr(film_sound, "compose_bed") and not hasattr(film_sound, "compose_sfx")
    sounds = film_sound.library()
    assert {"pop", "click", "boom", "riser", "whoosh-alt1", "keyboard", "success"} <= {x["id"] for x in sounds}
    assert all(film_sound.library_file(x["id"]) for x in sounds)
    manifest = json.loads((ROOT / "backend/app/static/film/sfx/manifest.json").read_text())
    assert "CC0" in manifest["license"] and manifest["source"].startswith("Crafter Station Elements")


def test_the_music_library_plan_is_large_varied_and_ends_cleanly():
    from scripts.film_music_library import composition_plan, plan

    specs = plan()
    assert len(specs) >= 150 and len({s["id"] for s in specs}) == len(specs)
    assert len({s["genre"] for s in specs}) >= 12 and {s["energy"] for s in specs} == {"low", "medium", "high"}
    cp, sections = composition_plan(specs[0])
    bar = 240 / specs[0]["bpm"]
    assert all(abs((c["duration_ms"] / 1000) / bar - round((c["duration_ms"] / 1000) / bar)) < 0.01 for c in cp["chunks"])  # whole bars
    assert all("instrumental" in c["positive_styles"] and "vocals" in c["negative_styles"] for c in cp["chunks"])
    assert sections[-1]["name"] == "Outro" and 80 <= sections[-1]["end"] <= 115


def test_recent_tracks_are_not_offered_again(library):
    assert len(film_music.catalogue()) == 32 and "file" not in film_music.catalogue()[0]
    film_music.remember("track-3", "MCP launch")
    assert "track-3" not in {t["id"] for t in film_music.catalogue()}
    assert "recent films" in film_music.check_choice("track-3") and film_music.check_choice("track-4") == ""
    for i in range(4, 12):  # the last films' tracks stay blocked while at least 3 others remain
        film_music.remember(f"track-{i}")
    assert len(film_music.catalogue()) == 32 - 9


def test_a_track_is_cut_to_the_film_on_its_beats(library, tmp_path):
    long, short = film_music.track("track-0"), film_music.track("track-1")
    for item, seconds in ((long, 9.0), (short, 13.0), (long, 19.5)):
        out = film_music.fit(item, seconds, tmp_path / f"fit-{seconds}.wav")
        with wave.open(str(out)) as w:
            assert w.getnchannels() == 2 and abs(w.getnframes() / w.getframerate() - seconds) < 0.01
    # the cut track keeps the beat: its tempo is still found
    assert abs(film_sound.detect_tempo(tmp_path / "fit-9.0.wav")[0] - 120) <= 2


def _tone_track(path, bpm=128, seconds=12.0, rate=44100):
    import numpy as np

    t = np.arange(int(seconds * rate)) / rate
    beat = 60 / bpm
    x = 0.02 * np.sin(2 * np.pi * 220 * t)
    for k in range(int(seconds / beat)):
        i = int((0.25 + k * beat) * rate)
        n = int(0.08 * rate)
        x[i:i + n] += 0.8 * np.sin(2 * np.pi * 60 * t[:n]) * np.exp(-np.arange(n) / (0.02 * rate))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def test_tempo_and_sound_peaks_are_found(tmp_path):
    bpm, offset = film_sound.detect_tempo(_tone_track(tmp_path / "beat.wav", 128))
    assert abs(bpm - 128) <= 2 and abs((offset - 0.25) % (60 / 128)) < 0.06 or abs((offset - 0.25) % (60 / 128) - 60 / 128) < 0.06
    assert abs(film_sound.peak_offset(_tone_track(tmp_path / "one.wav", 60, seconds=2.0)) - 0.25) < 0.05


def test_sounds_land_where_the_picture_changes(tmp_path):
    from app.services.marketing_video import binary, run

    from PIL import Image

    video = tmp_path / "cuts.mp4"
    frames = tmp_path / "frames"
    frames.mkdir()
    # black for 1 s, white for 1 s, black again: two sharp changes at frames 30 and 60
    for i in range(90):
        Image.new("RGB", (320, 180), (255, 255, 255) if 30 <= i < 60 else (0, 0, 0)).save(frames / f"{i:03d}.png")
    run([binary("ffmpeg"), "-y", "-v", "error", "-framerate", "30", "-i", str(frames / "%03d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)])
    events = film_sound.picture_events(video)
    assert any(abs(e - 30) <= 1 for e in events) and any(abs(e - 60) <= 1 for e in events)
    assert film_sound.snap(33, events) in (30, 31) and film_sound.snap(100, events) == 100


def test_render_page_blocks_outside_requests():
    from app.config import ROOT

    script = (ROOT / "render/remotion/scripts/render-film.mjs").read_text()
    assert "Content-Security-Policy" in script and "connect-src 'self'" in script and "img-src 'self' data: blob:" in script
    assert not (ROOT / "render/remotion/src/marketing").exists()  # no film templates in the code


def test_master_hits_loudness_and_keeps_the_voice_on_top(tmp_path):
    import numpy as np
    from PIL import Image
    from app.services.marketing_video import binary, run

    rate = 44100
    frames = tmp_path / "f"
    frames.mkdir()
    for i in range(240):
        Image.new("RGB", (320, 180), (i, 40, 90)).save(frames / f"{i:03d}.png")
    raw = tmp_path / "raw.mp4"
    run([binary("ffmpeg"), "-y", "-v", "error", "-framerate", "30", "-i", str(frames / "%03d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(raw)])
    # a loud music bed and a quiet "voice" (a voiced-speech-like buzz): the mix must still put the voice on top
    music = _tone_track(tmp_path / "bed.wav", 120, seconds=8.0)
    t = np.arange(int(2.5 * rate)) / rate
    buzz = 0.08 * np.sign(np.sin(2 * np.pi * 140 * t)) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))
    voice = tmp_path / "line.wav"
    with wave.open(str(voice), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((buzz * 32767).astype(np.int16).tobytes())
    final = tmp_path / "final.mp4"
    out = film_sound.master(raw, final, 8.0, voice=[(voice, 2.0)], music=(music, 0.0, 0.5), sfx=[], work=tmp_path)
    assert abs(out["integrated_lufs"] - film_sound.TARGET_LUFS) < 1.0 and out["true_peak_dbtp"] < -0.9
    assert film_sound.voice_over_music_db(final, [(2.0, 4.5)], 8.0) > 3


def test_the_kit_is_building_blocks_not_a_house_style():
    catalog = film_studio.kit_catalog()
    text = json.dumps(catalog)
    assert "Every scene is a" not in text and "no house style" in " ".join(catalog["rules"])
    stage = (film_studio.ROOT / "render/remotion/src/studio/kit/stage.tsx").read_text()
    assert "transition = 'none'" in stage and "backdrop = 'plain'" in stage  # neutral unless the look asks
    assert "no house style" in film_studio.SCENE_PROMPT and "Never draw a person" in film_studio.SCENE_PROMPT
    assert "MeetSwap" not in film_studio.TRANSCRIPT_PROMPT and "stock look" in film_studio.TRANSCRIPT_PROMPT


def test_the_model_gets_no_reference_designs_and_knows_how_rich_the_design_system_is(library, monkeypatch):
    from app.services.collateral_design import LOOP_DEFAULT

    basic = film_studio.design_brief(LOOP_DEFAULT)
    assert basic["coverage"].startswith("Basic") and basic["colors"]["primary"]
    rich = LOOP_DEFAULT.model_copy(update={"notes": "Generous white space, one accent colour per frame, data shown as thin line diagrams, never photos.",
                                           "voice": LOOP_DEFAULT.voice.model_copy(update={"tone": "calm, exact", "keywords": ["Precision"]}),
                                           "overrides": {"--primary": "#123456"}})
    assert film_studio.design_brief(rich)["coverage"].startswith("Rich")

def test_transcripts_are_free_flowing_and_follow_the_brand(library, monkeypatch):
    assert not {"beats", "transition"} & set(film_studio.Scene.model_fields)  # the Visual column is free prose
    assert all(film_studio.Scene.model_fields[k].annotation is str for k in ("camera", "into"))  # camera and hand-over: free text too
    profile = {"product_names": "Insights = Outreach", "brand_rules": "Insights is the product name customers see."}
    monkeypatch.setattr("app.services.content_rules._profile", lambda: profile)
    named = json.loads(json.dumps(TRANSCRIPT))
    named["scenes"][2]["on_screen"] = "Outreach MCP"
    with pytest.raises(ValueError, match='Brand: Write "Insights", not "Outreach"'):
        film_studio.check_script(film_studio.FilmScript.model_validate(named), SHOTS, {"narrator": "v", "customer": "v2"}, 60)
    assert film_studio.screen_text_problems("<div>Introducing Outreach MCP</div>") == ['On-screen text: Write "Insights", not "Outreach".']
    assert film_studio.screen_text_problems("const k = interpolate(f, [0, 10], [0, 1]);") == []
    for words in ("problem first", "five acts", "free prose", "Every action has a cause", "how long each holds is yours"):
        assert words in film_studio.TRANSCRIPT_PROMPT
    assert "Nothing is ever still" not in film_studio.TRANSCRIPT_PROMPT and "1.5 s" not in film_studio.TRANSCRIPT_PROMPT
    for gone in ("highly visual, fast", "something is always moving", "pulls the viewer forward", "two or three vivid moments"):
        assert gone not in film_studio.TRANSCRIPT_PROMPT



def test_errors_go_back_to_the_file_that_caused_them(tmp_path):
    """A missing name is caught by the type-check with file and line; a frame that fails to render names its scene."""
    film = tmp_path / "film"
    film.mkdir()
    (film / "shared.tsx").write_text("import React from 'react';\nexport const MX = 115;\n")
    (film / "scene-a.tsx").write_text("import React from 'react';\nimport {MX} from './shared';\nexport default function Scene() { return <div style={{left: MX}} />; }\n")
    (film / "scene-b.tsx").write_text("import React from 'react';\nimport {MX} from './shared';\nexport default function Scene() { return <div style={{left: MX, top: MY}} />; }\n")
    errors = film_studio.typecheck(film)
    if errors or (film_studio.ROOT / "render/remotion/node_modules/.bin/tsc").is_file():
        assert list(errors) == ["b"] and "Cannot find name 'MY'" in errors["b"][0] and errors["b"][0].startswith("line 3:")
    props = {"scenes": [{"id": "a", "from": 0, "frames": 90}, {"id": "b", "from": 90, "frames": 60}]}
    assert film_studio._culprits("FILM_FRAME_FAILED 120: MY is not defined", ["a", "b"], props) == {"b"}
    assert film_studio._culprits("Module not found in scene-a.tsx", ["a", "b"], props) == {"a"}


def test_the_five_acts_are_checked_in_code_before_animation(library):
    cast = {"narrator": "v", "customer": "v2"}
    ok = film_studio.FilmScript.model_validate(TRANSCRIPT)
    assert film_studio.story_problems(ok, logo={"mark": True}) == []
    bad = json.loads(json.dumps(TRANSCRIPT))
    bad["scenes"][1]["act"], bad["scenes"][2]["act"] = 3, 2           # acts out of order
    bad["scenes"][2]["cast"] = TRANSCRIPT["scenes"][1]["cast"]          # the act-2 row (now scene 2) carries the character
    bad["scenes"][4]["cast"] = [{"id": "ravi", "expression": "pleased"}]  # a different person in act 5, and not in cast
    bad["scenes"][4]["audio"] = [{"text": "She stays on the line."}]   # no character voice in act 5
    bad["scenes"][3]["screens"] = []                                   # act 4 without a real screen
    bad["scenes"][2]["logo"] = bad["scenes"][5]["logo"] = False        # no logo at the reveal or the close
    bad["scenes"][0]["caption_highlight"] = "banana"
    bad["music_cues"].append({"type": "riser", "row": "nope", "at": 1})
    problems = " ".join(film_studio.story_problems(film_studio.FilmScript.model_validate(bad), logo={}))
    for words in ("Acts must appear in order", "who carries act 2 must appear again in act 5", "Act 5 needs one short line",
                  "(act 4) must show at least one real screen", "'ravi' is not in characters", "reveal (act 3) must show the logo",
                  "last row is the logo end frame", "caption_highlight 'banana'", "unknown row 'nope'"):
        assert words in problems, words
    with pytest.raises(ValueError, match="must appear again in act 5"):
        film_studio.check_script(film_studio.FilmScript.model_validate(bad), SHOTS, cast, 90)


def test_code_checks_send_exact_frames_and_boxes_back_to_the_scene(tmp_path, monkeypatch):
    """Text outside the safe area, too small or covered; blank stretches; captions off the voice. A shot may hold."""
    import numpy as np
    from PIL import Image

    props = {"width": 1920, "height": 1080, "scenes": [
        {"id": "a", "from": 0, "frames": 120, "words": [{"text": "Hello", "from": 10, "to": 20, "line": 0}], "lines": [{"speaker": "narrator"}]},
        {"id": "b", "from": 120, "frames": 120, "words": [], "lines": []}]}

    def render(work, mode, frames=None, timeout=0):
        assert mode == "check"
        check = work / "check"
        check.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(1)
        for f in frames:
            if f < 120:   # scene a moves (noise) the whole time
                img = (rng.random((108, 192)) * 255).astype("uint8")
            else:         # scene b: blank for 30 frames, then frozen
                img = np.zeros((108, 192), "uint8") if f < 150 else np.tile(np.arange(192, dtype="uint8"), (108, 1))
            Image.fromarray(img).save(check / f"frame-{f}.png")
        records = [
            {"kind": "text", "frame": 30, "scene": "a", "id": "t1", "text": "Too close", "x": 20, "y": 500, "w": 300, "h": 60, "fontSize": 48, "order": 1},
            {"kind": "text", "frame": 30, "scene": "a", "id": "t2", "text": "Tiny label", "x": 400, "y": 500, "w": 200, "h": 30, "fontSize": 20, "order": 2},
            {"kind": "text", "frame": 30, "scene": "a", "id": "t3", "text": "Hidden", "x": 900, "y": 500, "w": 200, "h": 60, "fontSize": 48, "order": 3},
            {"kind": "opaque", "frame": 30, "scene": "a", "id": "card", "x": 880, "y": 480, "w": 300, "h": 120, "order": 4},
            {"kind": "caption", "scene": "a", "words": [{"text": "Hello", "frame": 25}]},
            {"kind": "text", "frame": 40, "scene": "a", "id": "Words:ask", "text": "Ask your campaign data anything now", "x": 300, "y": 300, "w": 900, "h": 100, "fontSize": 96, "order": 5},
            {"kind": "text", "frame": 45, "scene": "a", "id": "Words:ask", "text": "Ask your campaign data anything now", "x": 300, "y": 300, "w": 900, "h": 100, "fontSize": 96, "order": 5},
            {"kind": "text", "frame": 40, "scene": "a", "id": "Caption:0-0", "text": "Hello there everyone today", "x": 600, "y": 80, "w": 600, "h": 60, "fontSize": 48, "order": 6},
            {"kind": "text", "frame": 40, "scene": "a", "id": "Text:dates", "text": "12 Nov 2026, 5:41 AM", "x": 600, "y": 600, "w": 300, "h": 40, "fontSize": 40, "order": 7},
        ]
        (check / "report.json").write_text(json.dumps(records))
        return ""

    monkeypatch.setattr(film_studio, "_render", render)
    found = film_studio._auto_checks(tmp_path, props, {"a", "b"})
    a, b = " ".join(found["a"]), " ".join(found["b"])
    assert "'Too close'" in a and "outside the 6% safe area" in a and "frame 30 (1.0 s into the scene)" in a
    assert "'Tiny label'" in a and "set at 20 px" in a and "'Hidden'" in a and "covered by 'card'" in a
    assert "Caption word 'Hello' appears at frame 25, the voice says it at 10" in a
    assert "the frame is empty" in b and "the row is static" not in b                  # a frozen shot is the director's call
    assert "'Ask your campaign data anything now' is on screen for 0.3 s; 6 words need 2.4 s" in a  # too brief to read
    assert "Hello there everyone" not in a                                   # captions are timed to the voice, not checked here
    assert "12 Nov 2026" not in a                                            # small UI text in a rebuilt screen may pass with the camera
    assert "reads as a slide" not in b and "reads as a slide" not in a       # no stillness check: pacing is free


def test_the_first_frame_is_the_thumbnail_and_copy_is_plain(tmp_path, monkeypatch):
    import numpy as np
    from PIL import Image

    props = {"width": 1920, "height": 1080, "scenes": [{"id": "hook", "from": 0, "frames": 60, "words": [], "lines": []}]}

    def render(work, mode, frames=None, timeout=0):
        (work / "check").mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(2)
        for f in frames:
            img = np.zeros((108, 192), "uint8") if f == 0 else (rng.random((108, 192)) * 255).astype("uint8")
            Image.fromarray(img).save(work / "check" / f"frame-{f}.png")
        (work / "check" / "report.json").write_text("[]")
        return ""

    monkeypatch.setattr(film_studio, "_render", render)
    assert "the first frame is empty" in " ".join(film_studio._auto_checks(tmp_path, props, {"hook"})["hook"])
    salesy = json.loads(json.dumps(TRANSCRIPT))
    salesy["scenes"][0]["on_screen"] = "Unlock seamless insights"
    problems = film_studio.copy_problems(film_studio.FilmScript.model_validate(salesy))
    assert problems and "'seamless'" in problems[0] and "'unlock'" in problems[0]
    assert film_studio.copy_problems(film_studio.FilmScript.model_validate(TRANSCRIPT)) == []
    # styles are presets, never a limit: no style means the film's own look; any look name is accepted
    assert film_studio.FilmScript.model_validate(TRANSCRIPT).style == "custom"
    assert film_studio.FilmScript.model_validate({**TRANSCRIPT, "style": "neon-noir", "motion": "slow and heavy"}).style == "neon-noir"
    for words in ("never a limit", "design your own look", "any kit piece works in any film"):
        assert words in film_studio.TRANSCRIPT_PROMPT
    assert "never mix styles" not in json.dumps(film_studio.kit_catalog())


def test_music_hits_land_on_the_musics_onsets():
    from app.services import film_sound

    cues = [{"type": "hit", "at": 10.0}, {"type": "riser", "at": 9.0}, {"type": "drop", "at": 30.0}]
    assert film_sound.snap_cues(cues, [9.9, 29.5]) == [{"type": "hit", "at": 9.9}, {"type": "riser", "at": 9.0}, {"type": "drop", "at": 30.0}]
    assert film_sound.snap_cues(cues, []) == cues


def test_film_level_failures_route_story_to_the_transcript_and_craft_to_scenes():
    passed = {"passed": True, "story": [], "craft": {}}
    story = {"passed": False, "story": ["7. The closing line does not echo the hook."], "craft": {"how": ["Film check 3: an invented field"]}}
    craft = {"passed": False, "story": [], "craft": {"how": ["Film check 3: an invented field"]}}
    assert film_studio.route(passed, story_round=0, film_round=1) == ("done", None)
    action, notes = film_studio.route(story, story_round=0, film_round=1)
    assert action == "story" and "closing line does not echo" in notes            # story first: the film is rebuilt
    assert film_studio.route(story, story_round=2, film_round=1)[0] == "craft"     # story loops capped at 2
    assert film_studio.route(craft, story_round=0, film_round=1) == ("craft", {"how": ["Film check 3: an invented field"]})
    assert film_studio.route(craft, story_round=0, film_round=2) == ("done", None)  # film-level loops capped at 2
    # v7: round 2 found plan problems and re-planned every shot, so the 4K master would have been a film nobody reviewed
    assert film_studio.route(story, story_round=0, film_round=2) == ("done", None)
    assert issubclass(film_studio.StoryRevision, ValueError)


def test_rows_can_ask_for_product_screens_to_be_captured(tmp_path, monkeypatch):
    from app.services import film_capture

    asked = json.loads(json.dumps(TRANSCRIPT))
    asked["scenes"][3]["screens"] = []
    asked["scenes"][3]["capture"] = ["the voice studio with a recording in progress"]
    script = film_studio.FilmScript.model_validate(asked)
    assert film_studio.story_problems(script, logo={"mark": True}) == []  # capture stands in for screens

    seen = []

    def capture(requests, out_dir, *, context=""):
        seen.append((requests, context))
        path = out_dir / "studio.png"
        out_dir.mkdir(parents=True, exist_ok=True)
        _wav(tmp_path / "x.wav")  # any file will do for the registry
        path.write_bytes(b"png")
        film_capture.register("capture:voice-studio", path)
        return [{"id": "capture:voice-studio", "caption": "Voice studio", "section": "captured from the product", "path": str(path)}], []

    monkeypatch.setattr(film_capture, "capture", capture)
    film_capture.begin()
    notes = film_studio.fulfil_captures(asked, tmp_path)
    assert notes == [] and asked["scenes"][3]["screens"] == ["capture:voice-studio"] and "voice studio" in seen[0][0][0]
    assert film_capture.path_of("capture:voice-studio") == tmp_path / "film" / "captures" / "studio.png"
    film_capture.begin()  # a new film does not see the last film's captures
    assert film_capture.path_of("capture:voice-studio") is None


def test_capture_reports_why_when_the_product_cannot_be_captured(tmp_path, monkeypatch):
    from app.services import film_capture, release_shots

    monkeypatch.setattr(release_shots, "readiness", lambda install=False: {"ok": False, "reason": "No frontend folder is set on the repository."})
    shots, notes = film_capture.capture(["the settings page"], tmp_path)
    assert shots == [] and "No frontend folder" in notes[0]


def test_a_scene_writer_can_ask_for_a_missing_screen(tmp_path, monkeypatch):
    from app.services import film_capture

    props = {"width": 1920, "height": 1080, "bpm": 120, "brand": {}, "assets": [],
             "scenes": [{"id": sid, "from": i * 90, "frames": 90} for i, sid in enumerate(("a", "b"))]}
    script = {"title": "t", "look": "flat", "scenes": [{"id": sid, "start": 0, "end": 3, "visual": "v", "audio": [], "screens": []} for sid in ("a", "b")]}
    (tmp_path / "media").mkdir()
    requests = []

    def model(surface, system, payload, **kw):
        if system.startswith("You audit"):
            return {"scenes": [{"id": r["id"], "ok": True} for r in payload["rows"]], "shared": []}
        if system.startswith("You read product screenshots"):
            return {"screens": [{"id": i, "title": "Studio", "regions": []} for i in payload["ids"]]}
        if "art director" in system:
            return {"code": "import React from 'react';\nexport const Title = () => null;"}
        requests.append(payload)
        if payload["row"]["id"] == "b" and "capture_result" not in payload:
            return {"capture": ["the studio page"]}
        return {"code": "import React from 'react';\nexport default function Scene() { return null; }"}

    def capture(reqs, out_dir, *, context=""):
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / "studio.png"
        from PIL import Image
        Image.new("RGB", (40, 30), (255, 255, 255)).save(path)
        film_capture.register("capture:studio", path)
        return [{"id": "capture:studio", "caption": "Studio", "section": "captured", "path": str(path)}], []

    def render(work, mode, frames=None, timeout=0):
        folder = work / ("check" if mode == "check" else "stills")
        folder.mkdir(exist_ok=True)
        if mode == "check":
            (folder / "report.json").write_text("[]")
        return ""

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    monkeypatch.setattr(film_capture, "capture", capture)
    monkeypatch.setattr(film_studio, "_render", render)
    monkeypatch.setattr(film_studio, "screen_file", lambda sid: film_capture.path_of(sid))
    monkeypatch.setattr(film_studio, "typecheck", lambda film: {})
    monkeypatch.setattr(film_studio, "design_brief", lambda ds=None: {})
    film_capture.begin()
    film_studio._animate(script, props, tmp_path, lambda *a: None)
    again = [r for r in requests if r["row"]["id"] == "b" and "capture_result" in r]
    assert again and again[0]["row"]["screens"] == ["capture:studio"] and again[0]["screens"][0]["title"] == "Studio"
    assert any(a["screen_id"] == "capture:studio" for a in props["assets"]) and (tmp_path / "media" / "screen-capture-studio.png").is_file()


def test_the_film_check_routes_failures_by_cause(tmp_path, monkeypatch):
    content = {"scenes": [{"id": "a", "act": 1}, {"id": "b", "act": 4}]}
    props = {"scenes": [{"id": "a", "from": 0, "frames": 90}, {"id": "b", "from": 90, "frames": 120}]}
    seen = {}

    def model(surface, system, payload, **kw):
        seen.update(payload=payload, images=kw.get("images"))
        return {"checks": [{"n": 1, "pass": False, "failures": [{"at": "00:04.0", "scenes": ["b"], "cause": "scene", "fix": "The field label runs out of its box."}]},
                           {"n": 6, "pass": False, "failures": [{"at": "00:06.5", "scenes": [], "cause": "transcript", "fix": "No act-5 row brings the character back."}]},
                           {"n": 2, "pass": True, "failures": []}]}

    monkeypatch.setattr("app.clients.llm.chat_json", model)
    monkeypatch.setattr(film_studio, "film_sheets", lambda video, out, **kw: [])
    monkeypatch.setattr(film_studio, "transcribe", lambda video, work: "hello")
    verdict = film_studio.film_pass(content, props, tmp_path / "x.mp4", tmp_path)
    assert verdict["craft"] == {"b": ["Film check 1 at 00:04.0: The field label runs out of its box."]}
    assert verdict["story"] == ["Film check 6 at 00:06.5: No act-5 row brings the character back."] and not verdict["passed"]
    assert seen["payload"]["transcript"][1]["time"] == "00:03-00:07" and "reference" not in json.dumps(seen["payload"])
    assert "overflow" in film_studio.FILM_PROMPT and "wrong animation" in film_studio.FILM_PROMPT and "reference" not in film_studio.FILM_PROMPT


def test_characters_are_drawn_by_the_film_model_on_one_base_and_sanitised(tmp_path, monkeypatch):
    """Stage 3 draws the transcript's own characters (Claude, SVG): one base drawing, only the expression group swapped."""
    from app.services import film_people

    base = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onload="alert(1)">'
            '<defs><linearGradient id="bg"><stop offset="0" stop-color="#1A62F2"/></linearGradient></defs>'
            '<rect width="800" height="1000" fill="url(#bg)" style="fill:red"/><circle cx="400" cy="380" r="160" fill="#C68B59"/>'
            '<image href="https://evil.example/x.png"/><text x="1" y="1">ACME</text><script>alert(1)</script>'
            '<path d="M0 0 L1 1" fill="url(https://evil.example/#a)"/><g id="expression"><path d="M350 450 Q400 420 450 450"/></g></svg>')
    calls = []

    def model(character, labels, palette, repair):
        calls.append((character, labels, palette, repair))
        if len(calls) == 1:
            return {"svg": base, "expressions": {"frustrated": "<path d='M1 1'/>"}}  # "pleased" missing: sent back
        return {"svg": base, "expressions": {"Frustrated": '<path d="M350 450 Q400 480 450 450"/>',
                                             "pleased": '<path d="M350 450 Q400 420 450 450"/><script>x()</script>'}}

    monkeypatch.setattr(film_people, "_cache_dir", lambda character, palette: tmp_path / "cache" / character["id"])
    character = TRANSCRIPT["characters"][0]
    assets = film_people.portraits([character], {"meena": {"frustrated", "pleased"}}, tmp_path / "media", brand={"primary": "#1A62F2", "ink": "#000"}, model=model)
    assert len(calls) == 2 and "pleased" in calls[1][3] and calls[0][2] == {"primary": "#1A62F2"} and calls[0][0]["outfit"] == "a navy kurta"
    assert sorted(a["name"] for a in assets) == ["cast-meena-frustrated.svg", "cast-meena-pleased.svg"]
    frustrated, pleased = ((tmp_path / "media" / a["name"]).read_text() for a in sorted(assets, key=lambda a: a["name"]))
    for svg in (frustrated, pleased):
        for bad in ("onload", "script", "<image", "evil.example", "ACME", "style="):
            assert bad not in svg
        assert 'viewBox="0 0 800 1000"' in svg and 'fill="url(#bg)"' in svg and 'r="160"' in svg
    assert "Q400 480" in frustrated and "Q400 420" in pleased  # only the expression group differs
    assert frustrated.replace("Q400 480", "") == pleased.replace("Q400 420", "")
    film_people.portraits([character], {"meena": {"frustrated", "pleased"}}, tmp_path / "media2", brand={"primary": "#1A62F2"}, model=model)
    assert len(calls) == 2  # cached: the same character is not drawn again
    with pytest.raises(film_people.PeopleError, match="could not be drawn"):
        film_people.portraits([dict(character, id="ravi")], {"ravi": {"calm"}}, tmp_path / "m3", model=lambda *a: {"svg": "<svg/>"})
    assert film_people.portraits([character], {}, tmp_path / "m4") == []  # no people on screen: nothing to draw


def test_the_mix_separates_dialogue_places_cues_rotates_variants_and_lands_clicks_on_events(tmp_path, monkeypatch):
    from app.services import film_sound

    for name in ("n.wav", "d.wav"):
        _wav(tmp_path / name, seconds=1.0)
    content = {"music": {}, "music_cues": [{"type": "hit", "row": "b", "at": 0.5}, {"type": "drop", "row": "nope", "at": 1}],
               "scenes": [{"id": "a", "sfx": [{"sound": "click", "at": 0.0}, {"sound": "click", "at": 1.0}]}, {"id": "b", "sfx": [{"sound": "keyboard", "at": 0.2}]}]}
    props = {"fps": 30, "durationInFrames": 180, "scenes": [{"id": "a", "from": 0, "frames": 90, "sfx": [{"at": 0, "cue": 0}, {"at": 30, "cue": 1}]},
                                                             {"id": "b", "from": 90, "frames": 90, "sfx": [{"at": 6, "cue": 0}]}]}
    scenes = [{"id": "a", "lines": [{"speaker": "narrator", "start": 0.2, "take": str(tmp_path / "n.wav")}]},
              {"id": "b", "lines": [{"speaker": "customer", "start": 0.1, "take": str(tmp_path / "d.wav")}]}]
    got = {}
    monkeypatch.setattr(film_sound, "picture_events", lambda raw, fps: [])
    monkeypatch.setattr(film_studio, "_tap_events", lambda work, props: {"click": [3, 33], "key": [97]})
    monkeypatch.setattr(film_sound, "variant", lambda sid, n: tmp_path / f"{sid}-{n}.wav")
    monkeypatch.setattr(film_sound, "library", lambda: [{"id": "click", "group": "click"}, {"id": "keyboard", "group": "typing"}])
    monkeypatch.setattr(film_sound, "peak_offset", lambda path: 0.05)
    monkeypatch.setattr(film_sound, "master", lambda raw, final, seconds, **kw: got.update(kw) or {"notes": ["cue note"]})
    monkeypatch.setattr(film_sound, "voice_over_music_db", lambda *a: 6.0)
    out = film_studio._sound(content, scenes, props, tmp_path, tmp_path / "raw.mp4", tmp_path / "final.mp4", None)
    assert [Path(p).name for p, _ in got["voice"]] == ["n.wav"] and [Path(p).name for p, _ in got["dialogue"]] == ["d.wav"]
    assert got["dialogue"][0][1] == pytest.approx(3.1) and got["music_cues"] == [{"type": "hit", "at": 3.5}]
    paths = [Path(p).name for p, *_ in got["sfx"]]
    assert paths == ["click-0.wav", "click-1.wav", "keyboard-0.wav"]                       # the second click is another variant
    starts = [round(s, 3) for _, s, *_ in got["sfx"]]
    assert starts == [round(3 / 30 - 0.05, 3), round(33 / 30 - 0.05, 3), round(97 / 30, 3)]  # on the reported click/key frames; typing starts there
    assert "cue note" in out["notes"]


def test_a_url_a_screenshot_shows_may_be_text_but_never_a_source():
    """Rebuilt screens show their URLs exactly; nothing else may name a remote URL, and none may be loaded."""
    shown = film_studio.shown_urls({"s": {"regions": [{"items": ["URL box: https://app.example.com/mcp with a Copy button"]}]}})
    assert shown == {"https://app.example.com/mcp"}
    ok = "export default function Scene() { return <Text>https://app.example.com/mcp</Text>; }"
    assert film_studio.check_code(ok, kind="scene", shown=shown) == []
    assert "Remote URLs" in film_studio.check_code(ok, kind="scene")[0]
    other = "export default function Scene() { return <Text>https://evil.example/x</Text>; }"
    assert "evil.example" in film_studio.check_code(other, kind="scene", shown=shown)[0]
    for bad in ("<img src='https://app.example.com/mcp' />", "const s = {background: 'url(https://app.example.com/mcp)'}"):
        assert film_studio.check_code("export default function Scene() { " + bad + " }", kind="scene", shown=shown)


def test_the_design_systems_rules_win_over_any_style():
    """A flat brand (no gradients, shadows only for dialogs, sentence case, accent for the logo only) is checked in code."""
    flat = {"gradients": False, "shadows": "none", "label_case": "sentence", "accent": "brand-only"}
    bad = ("const a = {background: 'linear-gradient(180deg, #000, #111)'}; const b = {textTransform: 'uppercase', letterSpacing: '0.12em'};"
           " const c = p.accent; const d = {boxShadow: '0 20px 60px rgba(0,0,0,0.4)'};")
    found = " ".join(film_studio.design_problems(bad, flat))
    for words in ("no gradients", "all-caps", "accent colour", "no shadows"):
        assert words in found
    assert film_studio.design_problems(bad, None) == [] and film_studio.design_problems(bad, {}) == []  # a brand that says nothing
    from app.services import collateral_design as cd
    assert cd.video_brand(cd.LOOP_DEFAULT)["effects"] == {"gradients": True, "shadows": "soft", "label_case": "upper", "accent": "any", "dark_ground": ""}


def test_films_are_marketing_not_tutorials_and_characters_are_optional():
    script = json.loads(json.dumps(TRANSCRIPT))
    script["scenes"][3]["audio"] = [{"speaker": "narrator", "text": "Open settings, click Connect and copy the URL."}]
    problems = " ".join(film_studio.copy_problems(film_studio.FilmScript.model_validate(script)))
    assert "reads as a tutorial" in problems and "'click'" in problems
    no_people = json.loads(json.dumps(TRANSCRIPT))
    no_people["characters"] = []
    for row in no_people["scenes"]:
        row["cast"] = []
        row["audio"] = [line for line in row.get("audio", []) if line.get("speaker", "narrator") == "narrator"] or [{"speaker": "narrator", "text": "Plain words."}]
    found = " ".join(film_studio.story_problems(film_studio.FilmScript.model_validate(no_people), logo={}))
    assert "must appear again in act 5" not in found and "needs one short line" not in found  # a film may have no character
    for words in ("problem first", "never a feature walkthrough", "Pace", "voice_speed"):
        assert words in film_studio.TRANSCRIPT_PROMPT


def test_a_film_can_speak_with_an_elevenlabs_voice(film_voices):
    from app.services import brand_voices

    film_voices["narrator"].provider, film_voices["narrator"].voice_id = "elevenlabs", "el-voice"
    profile = brand_voices.film_profile("narrator")
    assert profile["provider"] == "elevenlabs" and profile["voice_id"] == "el-voice"
    film_voices["narrator"].provider = "heygen"
    with pytest.raises(brand_voices.NoBrandVoice):
        brand_voices.film_profile("narrator")


def test_rows_hand_over_through_the_film_shell():
    """A row's free-text `into` becomes a kit hand-over the shell renders: the outgoing scene plays on under the
    incoming one for the hand-over's frames, and a scene may export the box the next shot grows from."""
    kinds = {t: film_studio.handover(t)["kind"] for t in (
        "", "cut on the downbeat", "zoom-through into the Revoke button", "the answer card grows into the full screen (morph)",
        "a flat brand-colour wipe", "whip pan right", "slides up into the dialog", "mask opens from the chip", "something of our own")}
    assert kinds == {"": "cut", "cut on the downbeat": "cut", "zoom-through into the Revoke button": "zoom-through",
                     "the answer card grows into the full screen (morph)": "morph", "a flat brand-colour wipe": "colour-wipe",
                     "whip pan right": "whip", "slides up into the dialog": "push-up", "mask opens from the chip": "mask-wipe",
                     "something of our own": "cut"}                     # unknown: a cut the scenes may build on themselves
    assert film_studio.handover("zoom into it")["frames"] == film_studio.HANDOVER_FRAMES["zoom-through"] > 0
    assert film_studio.handover("Zoom-through into the button")["note"] == "Zoom-through into the button"
    shell = film_studio._film_shell(["a", "b"])
    assert "import Scene0, * as Mod0 from './scene-a';" in shell and "(Mod0 as any).handover" in shell
    assert "durationInFrames={scene.frames + (out ? out.frames : 0)}" in shell  # the outgoing scene plays on under the next
    assert "<Exit handover={out}" in shell and "<Enter handover={enter}" in shell
    assert "frames: scene.frames" in shell  # the kit knows where a row ends (no checks or captions in the tail)


def test_a_shot_may_hold_but_never_hands_over_through_a_bare_frame(tmp_path, monkeypatch):
    """A hand-over through a bare frame goes back to the scene; a row that holds still is the director's call."""
    import numpy as np
    from PIL import Image

    props = {"width": 1920, "height": 1080, "durationInFrames": 270, "scenes": [
        {"id": "moving", "from": 0, "frames": 90, "words": [], "lines": [], "act": 4},
        {"id": "still", "from": 90, "frames": 90, "words": [], "lines": [], "act": 4},
        {"id": "end", "from": 180, "frames": 90, "words": [], "lines": [], "act": 5}]}
    yy, xx = np.mgrid[0:108, 0:192]

    def frame(f):
        if f < 90:      # a camera push: a pattern that slides every frame
            return ((np.sin((xx + f * 3) / 4.0) + 1) * 120).astype("uint8")
        if f < 96:      # the hand-over passes through the bare ground
            return np.full((108, 192), 20, "uint8")
        if f < 180:     # then a layout that never moves
            return ((np.sin(xx / 4.0) + 1) * 120).astype("uint8")
        return ((np.sin(yy / 5.0) + 1) * 120).astype("uint8")  # the end card holds by design

    def render(work, mode, frames=None, timeout=0):
        check = work / "check"
        check.mkdir(parents=True, exist_ok=True)
        for f in frames:
            Image.fromarray(frame(f)).save(check / f"frame-{f}.png")
        (check / "report.json").write_text("[]")
        return ""

    monkeypatch.setattr(film_studio, "_render", render)
    found = film_studio._auto_checks(tmp_path, props, {"moving", "still", "end"})
    still = " ".join(found.get("still", []))
    assert "stands still" not in still and "reads as a slide" not in still and "the row is static" not in still
    assert "passes through a bare frame" in still and "'moving' and 'still'" in still
    assert not [m for m in found.get("moving", []) if "still" in m or "static" in m or "bare" in m]
    assert not [m for m in found.get("end", []) if "still" in m or "static" in m]


def test_films_take_the_brands_film_motion_never_its_calm_ui_motion():
    from app.services import brand_book

    labels = dict((gid, entries) for _, (title, groups) in brand_book.OUTLINE.items() for gid, _, entries in groups)
    assert {"UI motion", "Launch-film motion"} <= set(labels["motion"])
    assert "each film decides its own pacing" in brand_book.EXPAND_PROMPT and "dark_ground" in brand_book.EXTRACT_PROMPT
    for pace in ("1.5", "never a slow pace", "camera on every shot", "a new beat every"):
        assert pace not in brand_book.EXPAND_PROMPT
    book = {"sections": [{"id": "patterns", "title": "Patterns", "groups": [{"id": "motion", "title": "Motion", "entries": [
        {"label": "Principles", "value": "Every move has a cause", "source": "guide"},
        {"label": "UI motion", "value": "Calm and quick, then still", "source": "guide"},
        {"label": "Launch-film motion", "value": "Fast and continuous; cut on the beat", "source": "edited"}]}]}],
        "foundations": {"motion": {"principles": ["A camera on every shot"]}}}
    motion = brand_book.film_brief(book)["motion"]
    assert "Fast and continuous" in motion and "A camera on every shot" in motion and "then still" not in motion
    assert "Pacing is yours" in film_studio.SCENE_PROMPT and "PunchIn" in film_studio.SCENE_PROMPT and "never a slow drift" in film_studio.SCENE_PROMPT
    assert "held at least 1.5 s" not in film_studio.SCENE_PROMPT and "reframes" not in film_studio.SCENE_PROMPT
    assert "Everything else settles" not in film_studio.SCENE_PROMPT


def test_text_travelling_with_the_camera_may_cross_the_margins(tmp_path, monkeypatch):
    import numpy as np
    from PIL import Image

    props = {"width": 1920, "height": 1080, "scenes": [{"id": "pile", "from": 0, "frames": 60, "words": [], "lines": []}]}

    def render(work, mode, frames=None, timeout=0):
        check = work / "check"
        check.mkdir(parents=True, exist_ok=True)
        for f in frames:
            Image.fromarray(((np.sin((np.mgrid[0:108, 0:192][1] + f * 3) / 4.0) + 1) * 120).astype("uint8")).save(check / f"frame-{f}.png")
        records = [{"kind": "text", "frame": f, "scene": "pile", "id": "Text:moving", "text": "Moving tab", "x": 200 - f * 4, "y": 500, "w": 200, "h": 50,
                    "fontSize": 40, "order": 1} for f in (20, 25, 30)]
        records += [{"kind": "text", "frame": f, "scene": "pile", "id": "Text:parked", "text": "Parked tab", "x": 40, "y": 600, "w": 200, "h": 50,
                     "fontSize": 40, "order": 2} for f in (20, 25, 30)]
        (check / "report.json").write_text(json.dumps(records))
        return ""

    monkeypatch.setattr(film_studio, "_render", render)
    found = " ".join(film_studio._auto_checks(tmp_path, props, {"pile"}).get("pile", []))
    assert "'Parked tab'" in found and "outside the 6% safe area" in found
    assert "'Moving tab'" not in found  # it is passing through the edge with the camera



def test_a_hand_over_is_judged_against_the_row_before_it_even_when_only_some_rows_are_checked(tmp_path, monkeypatch):
    import numpy as np
    from PIL import Image

    props = {"width": 1920, "height": 1080, "durationInFrames": 300, "scenes": [
        {"id": "a", "from": 0, "frames": 100, "words": [], "lines": [], "into": {"kind": "cut", "frames": 0}},
        {"id": "b", "from": 100, "frames": 100, "words": [], "lines": [], "into": {"kind": "morph", "frames": 14}},
        {"id": "c", "from": 200, "frames": 100, "words": [], "lines": []}]}
    xx = np.mgrid[0:108, 0:192][1]

    def render(work, mode, frames=None, timeout=0):
        check = work / "check"
        check.mkdir(parents=True, exist_ok=True)
        for f in frames:
            img = np.full((108, 192), 20, "uint8") if 200 <= f < 210 else ((np.sin((xx + f * 3) / 4.0) + 1) * 120).astype("uint8")
            Image.fromarray(img).save(check / f"frame-{f}.png")
        (check / "report.json").write_text("[]")
        return ""

    monkeypatch.setattr(film_studio, "_render", render)
    found = " ".join(film_studio._auto_checks(tmp_path, props, {"a", "c"}).get("c", []))
    assert "between 'b' and 'c'" in found and "'a' and 'c'" not in found


def test_no_live_prompt_or_kit_rule_sets_the_pace():
    """How many shots, how long each stays and how long a frame may hold are the director's call (2026-11-23)."""
    from app.services import brand_book, film_script

    kit = (film_studio.ROOT / "render" / "remotion" / "src" / "studio" / "kit" / "catalog.json").read_text()
    texts = {"SHOTS_PROMPT": film_script.SHOTS_PROMPT, "SCENE_PROMPT": film_studio.SCENE_PROMPT, "AUDIT_PROMPT": film_studio.AUDIT_PROMPT,
             "FILM_PROMPT": film_studio.FILM_PROMPT, "EXPAND_PROMPT": brand_book.EXPAND_PROMPT, "kit catalogue rules": json.dumps(json.loads(kit)["rules"])}
    for name, text in texts.items():
        for pace in ("1.5 s", "1.5 seconds", "new picture every", "new picture on almost every", "every shot moves", "never still",
                     "frozen for more than", "shot_seconds", "a camera on every shot"):
            assert pace not in text, f"{name} still says {pace!r}"
