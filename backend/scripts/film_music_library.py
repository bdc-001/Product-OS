"""Build and check the launch-film music library (services/film_music.py).

    python -m scripts.film_music_library plan                  # write the default plan (genres x moods x variants)
    python -m scripts.film_music_library generate [--limit N] [--genre ID]
                                                              # compose missing plan tracks with ElevenLabs
    python -m scripts.film_music_library import DIR --source NAME --license TEXT [--tags FILE]
                                                              # add licensed tracks (tags: {"file.mp3": {...}})
    python -m scripts.film_music_library reanalyse             # measure tempo, downbeat and sections again (tags kept)
    python -m scripts.film_music_library check                 # every file present, tempo and sections known, ids match titles
    python -m scripts.film_music_library verify-mixkit [--fix]  # each Mixkit track is byte-identical to its asset number's
                                                              # file; --fix renames ids/files to match their titles

The library folder is FILM_MUSIC_DIR (else /srv/film-music, else backend/assets/film-music, committed). `generate` reads the
platform key from the ELEVENLABS_API_KEY environment variable (never from a workspace, never printed) and is resumable:
it skips tracks already in the manifest. Imported tracks must be licensed for use in customers' published videos.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from app.logging_setup import configure_logging
from app.services import film_music, film_sound

# What a music supervisor reaches for in software launch films. Each genre: tempo range, instruments, what it suits.
GENRES = [
    {"id": "modern-electronic", "genre": "modern electronic", "bpm": (116, 124), "instruments": ["warm analog synths", "punchy electronic drums", "sub bass", "plucks"],
     "suits": "AI and data products, confident launches"},
    {"id": "future-bass", "genre": "future bass", "bpm": (140, 150), "instruments": ["supersaw chords", "vocal-free chops", "big snares", "808"],
     "suits": "bold, youthful launches with big reveals"},
    {"id": "light-house", "genre": "light deep house", "bpm": (118, 124), "instruments": ["four-on-the-floor kick", "warm keys", "shakers", "round bass"],
     "suits": "upbeat business SaaS, feel-good product tours"},
    {"id": "corporate-pop", "genre": "uplifting corporate pop", "bpm": (110, 122), "instruments": ["bright piano", "claps", "acoustic guitar strums", "light synth pads"],
     "suits": "friendly business tools, onboarding and explainer films"},
    {"id": "minimal-tech", "genre": "minimal tech", "bpm": (120, 126), "instruments": ["clicky percussion", "pulsing bass", "glassy synth stabs"],
     "suits": "developer tools, infrastructure, precise and modern"},
    {"id": "lofi", "genre": "lo-fi hip hop", "bpm": (80, 92), "instruments": ["dusty drums", "rhodes", "vinyl texture", "mellow bass"],
     "suits": "calm walkthroughs, productivity and developer features"},
    {"id": "cinematic-pulse", "genre": "cinematic pulse", "bpm": (96, 110), "instruments": ["pulsing synth ostinato", "low strings", "big hits", "risers"],
     "suits": "security, finance and enterprise announcements"},
    {"id": "synthwave", "genre": "synthwave", "bpm": (100, 112), "instruments": ["retro analog leads", "gated drums", "arpeggiated bass"],
     "suits": "playful or nostalgic launches, creative tools"},
    {"id": "indie-electronic", "genre": "indie electronic", "bpm": (104, 116), "instruments": ["glitchy percussion", "warm guitars", "airy synths"],
     "suits": "human, crafted products; design and collaboration features"},
    {"id": "ambient-tech", "genre": "ambient electronic", "bpm": (84, 96), "instruments": ["evolving pads", "soft pulses", "granular textures"],
     "suits": "premium, calm, thoughtful reveals and trust messages"},
    {"id": "nu-disco", "genre": "nu-disco funk", "bpm": (112, 120), "instruments": ["funky bass guitar", "disco strings", "clean guitar chops", "claps"],
     "suits": "fun consumer-facing and sales features"},
    {"id": "hybrid-orchestral", "genre": "hybrid orchestral", "bpm": (90, 104), "instruments": ["staccato strings", "brass swells", "electronic percussion"],
     "suits": "major platform launches, keynotes"},
    {"id": "acoustic-upbeat", "genre": "acoustic upbeat", "bpm": (100, 116), "instruments": ["acoustic guitars", "ukulele", "hand claps", "glockenspiel"],
     "suits": "small-business and customer-success stories"},
    {"id": "liquid-dnb", "genre": "liquid drum and bass", "bpm": (170, 174), "instruments": ["fast breakbeats", "lush pads", "rolling bass"],
     "suits": "speed and automation, fast-cut montages"},
    {"id": "trap-lite", "genre": "clean trap", "bpm": (136, 144), "instruments": ["808 bass", "crisp hats", "dark synth bells"],
     "suits": "bold, edgy social cut-downs"},
    {"id": "piano-minimal", "genre": "minimal piano and electronics", "bpm": (88, 100), "instruments": ["felt piano", "soft kick", "light glitch"],
     "suits": "human impact, care and support stories"},
]
MOODS = [
    {"id": "confident", "moods": ["confident", "driving"], "energy": "high"},
    {"id": "optimistic", "moods": ["optimistic", "bright"], "energy": "medium"},
    {"id": "energetic", "moods": ["energetic", "exciting"], "energy": "high"},
    {"id": "focused", "moods": ["focused", "calm"], "energy": "low"},
    {"id": "premium", "moods": ["premium", "elegant"], "energy": "medium"},
    {"id": "playful", "moods": ["playful", "fun"], "energy": "medium"},
]
# Two shapes per genre and mood: a build into a drop, and a steady groove that lifts.
SHAPES = [
    {"id": "drop", "sections": [("Intro", 0.10, ["sparse", "filtered"]), ("Build", 0.15, ["rising energy", "drums enter"]),
                                ("Main", 0.30, ["full arrangement", "big hit at the start"]), ("Breakdown", 0.15, ["stripped back", "no drums"]),
                                ("Main", 0.20, ["full arrangement, variation"]), ("Outro", 0.10, ["clean ending on the downbeat", "no fade out"])]},
    {"id": "groove", "sections": [("Intro", 0.10, ["light groove"]), ("Main", 0.35, ["steady groove"]),
                                  ("Lift", 0.25, ["new melodic layer", "more energy"]), ("Main", 0.20, ["full groove"]),
                                  ("Outro", 0.10, ["clean ending on the downbeat", "no fade out"])]},
]
TARGET_SECONDS = 96  # long enough for a 90 s film; shorter films are cut on bars, keeping the ending
NEGATIVE = ["vocals", "singing", "lyrics", "spoken word", "fade out ending", "lo-fi noise unless lo-fi"]


def plan() -> list[dict]:
    specs = []
    for g in GENRES:
        lo, hi = g["bpm"]
        for m in MOODS:
            for k, shape in enumerate(SHAPES):
                bpm = lo + (hi - lo) * k // max(1, len(SHAPES) - 1)
                specs.append({"id": f"{g['id']}-{m['id']}-{shape['id']}", "genre": g["genre"], "moods": m["moods"], "energy": m["energy"],
                              "instruments": g["instruments"], "bpm": bpm, "shape": shape["id"],
                              "description": f"{m['moods'][0].capitalize()} {g['genre']} ({shape['id']}); suits {g['suits']}."})
    return specs


def composition_plan(spec: dict) -> tuple[dict, list[dict]]:
    """The ElevenLabs plan for one track and its expected sections (start/end seconds on whole bars)."""
    bar = 240 / spec["bpm"]
    total_bars = max(16, round(TARGET_SECONDS / bar))
    shape = next(s for s in SHAPES if s["id"] == spec["shape"])
    bars = [max(2, round(total_bars * share)) for _, share, _ in shape["sections"]]
    chunks, sections, t = [], [], 0.0
    base = [spec["genre"], *spec["moods"], *spec["instruments"], f"{spec['bpm']} bpm", "instrumental", "4/4"]
    for (name, _, styles), n in zip(shape["sections"], bars):
        seconds = n * bar
        chunks.append({"text": f"[{name}]", "duration_ms": int(round(seconds * 1000)), "positive_styles": base + styles, "negative_styles": NEGATIVE})
        sections.append({"name": name, "start": round(t, 2), "end": round(t + seconds, 2)})
        t += seconds
    return {"chunks": chunks}, sections


def _manifest() -> dict:
    path = film_music.music_dir() / "manifest.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "tracks": []}


def _save(data: dict) -> None:
    path = film_music.music_dir() / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def cmd_plan(args) -> None:
    out = Path(args.out or film_music.music_dir() / "plan.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    specs = plan()
    out.write_text(json.dumps(specs, indent=1), encoding="utf-8")
    print(f"{len(specs)} tracks planned -> {out}")


def cmd_generate(args) -> None:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        sys.exit("Set ELEVENLABS_API_KEY (the platform's key) in the environment.")
    data = _manifest()
    have = {t["id"] for t in data["tracks"]}
    plan_file = film_music.music_dir() / "plan.json"
    specs = json.loads(plan_file.read_text()) if plan_file.is_file() else plan()
    todo = [s for s in specs if s["id"] not in have and (not args.genre or s["id"].startswith(args.genre))][: args.limit or None]
    print(f"{len(todo)} to compose ({len(have)} already in the library)")
    for i, spec in enumerate(todo, 1):
        cp, sections = composition_plan(spec)
        target = film_music.music_dir() / "tracks" / f"{spec['id']}.mp3"
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            film_sound.generate_music(cp, target, key=key)
        except film_sound.SoundError as exc:
            print(f"[{i}/{len(todo)}] {spec['id']}: failed: {exc}")
            continue
        found = film_music.analyse(target)
        drift = abs(found["bpm"] - spec["bpm"])
        entry = {**spec, "title": spec["id"].replace("-", " ").title(), "file": f"tracks/{target.name}", "seconds": found["seconds"],
                 "bpm": spec["bpm"] if drift <= 2 else found["bpm"], "downbeat": found["downbeat"], "sections": sections,
                 "source": "ElevenLabs Music (composed for this library)", "license": "Generated under the platform's ElevenLabs plan"}
        data["tracks"].append(entry)
        _save(data)
        print(f"[{i}/{len(todo)}] {spec['id']}: {found['seconds']:.0f} s, {entry['bpm']} bpm" + (f" (asked {spec['bpm']})" if drift > 2 else ""))


def cmd_import(args) -> None:
    folder = Path(args.dir)
    tags = json.loads(Path(args.tags).read_text()) if args.tags else {}
    data = _manifest()
    have = {t["id"] for t in data["tracks"]}
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in (".mp3", ".wav", ".m4a", ".flac", ".ogg"):
            continue
        meta = tags.get(path.name) or {}
        track_id = film_music.slug(meta.get("id") or f"{args.source}-{path.stem}")
        if track_id in have:
            continue
        target = film_music.music_dir() / "tracks" / f"{track_id}{path.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        found = film_music.analyse(target)
        entry = {"id": track_id, "title": meta.get("title") or path.stem, "genre": meta.get("genre") or "", "moods": meta.get("moods") or [],
                 "energy": meta.get("energy") or "", "instruments": meta.get("instruments") or [], "description": meta.get("description") or "",
                 "file": f"tracks/{target.name}", **found, "source": args.source, "license": args.license}
        data["tracks"].append(entry)
        have.add(track_id)
        _save(data)
        print(f"{track_id}: {found['seconds']:.0f} s, {found['bpm']} bpm, {len(found['sections'])} sections")


def cmd_reanalyse(_args) -> None:
    """Re-measure every track (after the analysis improves); genre, moods, source and licence are kept."""
    data = _manifest()
    for entry in data["tracks"]:
        path = film_music.file_of(entry)
        if path is None:
            print(f"{entry['id']}: file missing")
            continue
        found = film_music.analyse(path)
        old = entry.get("bpm")
        entry.update(found)
        _save(data)
        print(f"{entry['id']}: {old} -> {found['bpm']} bpm, downbeat {found['downbeat']} s, {len(found['sections'])} sections")


def cmd_check(_args) -> None:
    items = film_music.tracks()
    problems = []
    for t in items:
        if film_music.file_of(t) is None:
            problems.append(f"{t['id']}: file missing")
        for field in ("genre", "moods", "energy", "bpm", "seconds", "sections", "license"):
            if not t.get(field):
                problems.append(f"{t['id']}: no {field}")
        if t.get("energy") and t["energy"] not in film_music.ENERGIES:
            problems.append(f"{t['id']}: energy {t['energy']!r}")
        if t.get("mixkit_id") and t["id"] != mixkit_id_for(t):
            problems.append(f"{t['id']}: the id does not match its title {t.get('title')!r} (run verify-mixkit --fix)")
    by_genre: dict[str, int] = {}
    for t in items:
        by_genre[t.get("genre") or "?"] = by_genre.get(t.get("genre") or "?", 0) + 1
    print(f"{len(items)} tracks in {film_music.music_dir()}")
    for genre, n in sorted(by_genre.items()):
        print(f"  {n:4d}  {genre}")
    for p in problems:
        print("PROBLEM", p)
    sys.exit(1 if problems else 0)


def mixkit_id_for(entry: dict) -> str:
    """The id a Mixkit track should have: its title as a slug (titles come from Mixkit's own card for the asset)."""
    return "mixkit-" + film_music.slug(entry.get("title") or "")


def cmd_verify_mixkit(args) -> None:
    """Download each Mixkit track's asset (assets.mixkit.co/music/<id>/<id>.mp3, public, size-capped) and compare it
    with the local file; with --fix, rename ids and files whose slug does not match the title, and carry the old ids
    over in every workspace's recently-used history."""
    from app.clients.http import fetch_public
    from app.storage import data_root

    data = _manifest()
    renames, problems = {}, []
    for entry in data["tracks"]:
        mid = entry.get("mixkit_id")
        if not mid:
            continue
        path = film_music.file_of(entry)
        try:
            got = fetch_public(f"https://assets.mixkit.co/music/{int(mid)}/{int(mid)}.mp3", timeout=60, max_bytes=30_000_000)
            same = got.status_code == 200 and path is not None and got.content == path.read_bytes()
        except Exception as exc:
            problems.append(f"{entry['id']}: could not fetch Mixkit asset {mid} ({type(exc).__name__})")
            continue
        if not same:
            problems.append(f"{entry['id']}: the local file is not Mixkit asset {mid}")
            continue
        want = mixkit_id_for(entry)
        print(f"{entry['id']}: identical to Mixkit asset {mid} ({entry.get('title')!r})" + (f" -> id {want}" if want != entry["id"] else ""))
        if want != entry["id"]:
            renames[entry["id"]] = want
    if args.fix and renames:
        clash = set(renames.values()) & ({e["id"] for e in data["tracks"]} - set(renames))
        if clash:
            sys.exit(f"Refusing to rename: {sorted(clash)} already exist.")
        root = film_music.music_dir()
        staged = {}
        for entry in data["tracks"]:  # two steps (to temporary names first): ids may swap among themselves
            if entry["id"] in renames:
                old = root / entry["file"]
                tmp = old.with_name(old.name + ".renaming")
                old.rename(tmp)
                staged[entry["id"]] = tmp
        for entry in data["tracks"]:
            new_id = renames.get(entry["id"])
            if new_id:
                target = root / "tracks" / f"{new_id}{staged[entry['id']].suffix.replace('.renaming', '') or '.mp3'}"
                target = target.with_suffix(Path(entry["file"]).suffix)
                staged[entry["id"]].rename(target)
                entry["id"], entry["file"] = new_id, f"tracks/{target.name}"
        _save(data)
        for hist in Path(data_root()).glob("workspaces/*/marketing/film-music-history.json"):
            rows = json.loads(hist.read_text(encoding="utf-8"))
            for r in rows:
                if r.get("track") in renames:
                    r["track"] = renames[r["track"]]
            hist.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(f"renamed {len(renames)} tracks")
    for p_ in problems:
        print("PROBLEM", p_)
    sys.exit(1 if problems else 0)


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify-mixkit")
    v.add_argument("--fix", action="store_true")
    v.set_defaults(fn=cmd_verify_mixkit)
    p = sub.add_parser("plan")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_plan)
    g = sub.add_parser("generate")
    g.add_argument("--limit", type=int, default=0)
    g.add_argument("--genre", default="")
    g.set_defaults(fn=cmd_generate)
    i = sub.add_parser("import")
    i.add_argument("dir")
    i.add_argument("--source", required=True)
    i.add_argument("--license", required=True)
    i.add_argument("--tags")
    i.set_defaults(fn=cmd_import)
    r = sub.add_parser("reanalyse")
    r.set_defaults(fn=cmd_reanalyse)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
