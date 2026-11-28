"""Every launch film the app makes: the /brag brief pipeline.

The PMM gives the feature description, the marketable points, why it sells and the call to action (the campaign's
brief and decision); Brag does everything else, as the operator runs it (`scripts/brag_run_brief.md`):

1. pack: `brag_pack.feature_pack`: the brief and decision, the outcome screens, the design system, music, sounds,
   b-roll and the motion library, sized for the format (landscape 1920x1080, portrait 1080x1920).
2. pass 1 (one agent turn, `brag_runner`): Brag writes the script (`script.json`), the beat sheet, the storyboard and
   `grammar.json`; the studio checks the script and the grammar and sends problems back (up to `FIX_TURNS`).
3. voice: the studio records the script with the workspace's narrator (`brag_pack.record_voice`).
4. pass 2 (the same session resumed): Brag re-times to the real voice, builds, renders and delivers `brag.mp4`.

Nobody signs anything off on the way (the film's playback approval comes after, as for every content type). Burnt-in
captions only when the person asked for them (`captions`). The run keeps its state in `<work>/brag-state.json`, so a
retry continues from the last finished step. The in-app film pipeline (film_studio.write_transcript / produce) and the
hybrid pipeline (the in-app story animated by Brag) are retired.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from app.services import brag_runner

log = logging.getLogger(__name__)

FORMAT_FRAME = {"youtube_landscape_video": (1920, 1080), "linkedin_portrait_video": (1080, 1920), "youtube_short": (1080, 1920)}
FORMAT_LENGTH = {"youtube_landscape_video": (45, 60), "linkedin_portrait_video": (45, 60), "youtube_short": (40, 55)}  # Shorts stay under 58 s
FIX_TURNS = 2
RUN_BRIEF = Path(__file__).resolve().parents[2] / "scripts" / "brag_run_brief.md"
DELIVERABLES = ("script.json", "script.md", "storyboard.jpg", "brag-plan.md", "grammar.json", "share-copy.txt", "assets-used.json")


def frame(key: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """((width, height), (shortest, longest) seconds) for a film format."""
    return FORMAT_FRAME.get(key, (1920, 1080)), FORMAT_LENGTH.get(key, (45, 60))


def aspect(key: str) -> str:
    width, height = frame(key)[0]
    return "portrait" if height > width else "landscape"


def content_for(brief: dict, decision: dict, key: str, *, operator_request: str = "", captions: bool = False, style: str | None = None) -> dict:
    """A film format's content before production: what the PMM gives Brag. The script is Brag's (filled in after)."""
    from app.services.film_studio import film_brief_payload

    feature = {**film_brief_payload(brief), "id": brief.get("id"), "name": brief.get("market_name") or brief.get("name") or ""}
    summary = str(brief.get("summary") or brief.get("description") or "").strip()
    return {"engine": "brag", "format": key, "aspect": aspect(key), "title": feature["name"], "body": summary, "feature": feature,
            "decision": decision or {}, "captions": bool(captions), "style": style, "user_prompt": operator_request, "missing_info": []}


def run_brief(*, pack: Path, run: Path) -> str:
    """The operator's brief (`scripts/brag_run_brief.md`, the text after its rule) with this run's paths."""
    from app.services.marketing_video import binary

    text = RUN_BRIEF.read_text(encoding="utf-8").split("\n---\n", 1)[1].strip()
    node = shutil.which("node")
    values = {"skill": str(brag_runner.SKILL_DIR / "SKILL.md"), "pack": str(pack), "run": str(run), "python": sys.executable,
              "ffmpeg": binary("ffmpeg"), "node": str(Path(node).parent) if node else "/usr/local/bin"}
    for name, value in values.items():
        text = text.replace("{" + name + "}", value)
    return text


PASS_1 = """{brief}

---

This is pass 1. Loop's studio runs this film for the workspace with no person watching: when you stop, the studio
checks your script and grammar, records the voice and answers you. Never wait for a person or ask a question."""

PASS_2 = """Pass 2. The storyboard is approved with no notes. The studio recorded your script into the pack: `{pack}/script.md`
and `{pack}/voice/` (narration.wav; word times and `film_seconds` in words.json) are there now, and `{pack}/README.md`
was rewritten for the recorded film. Read README section 1 again, then build and deliver the film as the brief's
Pass 2 and Write back sections say. Never wait for a person."""

FIX = """The studio's checks found problems; fix them now (still {stage}), then stop with the same reply as before:
{problems}"""


def load_state(work: Path) -> dict:
    path = work / "brag-state.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        return {}


def save_state(work: Path, state: dict) -> None:
    (work / "brag-state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")


def new_root() -> Path:
    """A run's own folder, outside every workspace folder (the agent may read none of them): pack, run, home."""
    from app.config import data_root
    from app.context import current_workspace_id

    root = data_root() / "brag-runs" / f"ws-{current_workspace_id() or 0}-{secrets.token_hex(6)}"
    (root / "run").mkdir(parents=True)
    return root


def pass_1_problems(pack: Path, run: Path) -> list[str]:
    """What the studio refuses after pass 1: an unrecordable script, a missing storyboard, a grammar that fails."""
    from scripts import brag_pack

    out = run / "brag-output"
    problems = []
    try:
        brag_pack.read_script(out / "script.json")
    except brag_pack.ScriptProblem as exc:
        problems.append(str(exc))
    if not (out / "storyboard.jpg").is_file():
        problems.append("`brag-output/storyboard.jpg` is missing.")
    grammar = out / "grammar.json"
    if not grammar.is_file():
        problems.append("`brag-output/grammar.json` is missing.")
    else:
        checked = subprocess.run([sys.executable, str(pack / "motion" / "check_grammar.py"), str(pack), str(grammar)],
                                 capture_output=True, text=True, timeout=120)
        if checked.returncode != 0:
            problems.append("The grammar checker says:\n" + (checked.stdout or checked.stderr).strip()[-3000:])
    return problems


def film_problems(run: Path, size: tuple[int, int]) -> list[str]:
    """What the studio refuses after pass 2: no film, or a film of the wrong size."""
    from app.services.marketing_video import probe

    film = run / "brag-output" / "brag.mp4"
    if not film.is_file():
        return ["`brag-output/brag.mp4` is missing: build and render the film."]
    try:
        video = next(s for s in probe(film).get("streams") or [] if s.get("codec_type") == "video")
    except Exception:
        log.exception("could not read the film's streams")
        return ["`brag-output/brag.mp4` cannot be read as a video: render it again."]
    if (int(video.get("width") or 0), int(video.get("height") or 0)) != tuple(size):
        return [f"`brag-output/brag.mp4` is {video.get('width')}x{video.get('height')}; the film is {size[0]}x{size[1]}."]
    return []


def fix_until_clean(check, *, stage: str, root: Path, run: Path, read_dirs: list[Path], session: str, costs: list[float]) -> str:
    """Send the studio's problems back to the agent, at most FIX_TURNS times; raise when they remain."""
    for attempt in range(FIX_TURNS + 1):
        problems = check()
        if not problems:
            return session
        if attempt == FIX_TURNS:
            break
        reply = brag_runner.turn(FIX.format(stage=stage, problems="\n".join(f"- {p}" for p in problems)), root=root, cwd=run,
                                 read_dirs=read_dirs, session=session)
        session = reply.session_id
        costs.append(reply.cost_usd)
    raise RuntimeError(f"The film agent left problems after {stage}: " + " ".join(problems)[:600])


def produce(content: dict, work: Path, key: str, set_step=lambda *a: None) -> list[dict]:
    """Make one film with Brag. Returns the files made (in `work`), as film_studio.produce did."""
    from scripts import brag_pack

    brag_runner.credentials()  # no Anthropic key: stop before anything is built
    brag_runner.isolation()
    work.mkdir(parents=True, exist_ok=True)
    size, seconds = frame(key)
    state = load_state(work)
    root = Path(state["root"]) if state.get("root") and Path(state["root"]).is_dir() else None
    if root is None:
        root = new_root()
        state = {"root": str(root), "stage": "new", "costs": []}
        save_state(work, state)
    pack, run = root / "pack", root / "run"
    read_dirs = [pack, brag_runner.SKILL_DIR.parent]
    costs: list[float] = list(state.get("costs") or [])

    def advance(stage: str, **more):
        state.update(stage=stage, costs=costs, **more)
        save_state(work, state)

    if state["stage"] == "new":
        set_step("brag", {"status": "running", "stage": "pack"})
        brag_pack.feature_pack(content["feature"], content.get("decision") or {}, pack, size=size, seconds=seconds, style=content.get("style"),
                               captions=bool(content.get("captions")), operator_request=str(content.get("user_prompt") or ""))
        advance("pack")
    if state["stage"] == "pack":
        set_step("brag", {"status": "running", "stage": "script and storyboard"})
        reply = brag_runner.turn(PASS_1.format(brief=run_brief(pack=pack, run=run)), root=root, cwd=run, read_dirs=read_dirs)
        costs.append(reply.cost_usd)
        session = fix_until_clean(lambda: pass_1_problems(pack, run), stage="pass 1", root=root, run=run, read_dirs=read_dirs,
                                  session=reply.session_id, costs=costs)
        advance("planned", session=session)
    if state["stage"] == "planned":
        set_step("brag", {"status": "running", "stage": "voice"})
        brag_pack.record_voice(pack, run / "brag-output" / "script.json")
        advance("voiced")
    if state["stage"] == "voiced":
        set_step("brag", {"status": "running", "stage": "build"})
        reply = brag_runner.turn(PASS_2.format(pack=pack), root=root, cwd=run, read_dirs=read_dirs, session=state["session"])
        costs.append(reply.cost_usd)
        session = fix_until_clean(lambda: film_problems(run, size), stage="pass 2", root=root, run=run, read_dirs=read_dirs,
                                  session=reply.session_id, costs=costs)
        advance("built", session=session)
    assets = deliver(pack, run, work, key, content, costs)
    record_use(pack, run)
    shutil.rmtree(root, ignore_errors=True)  # the run's frames and copies; the deliverables are in `work`
    state.update(stage="delivered", root="")
    save_state(work, state)
    set_step("brag", {"status": "done", "stage": "delivered"})
    return assets


def deliver(pack: Path, run: Path, work: Path, key: str, content: dict, costs: list[float]) -> list[dict]:
    """The film and its papers copied into `work` under the names the campaign uses."""
    out = run / "brag-output"
    side = aspect(key)
    shutil.copyfile(out / "brag.mp4", work / f"{side}.mp4")
    files = [(f"{side}.mp4", "video/mp4")]
    if (out / "brag.jpg").is_file():
        shutil.copyfile(out / "brag.jpg", work / f"{side}-thumbnail.jpg")
        files.append((f"{side}-thumbnail.jpg", "image/jpeg"))
    for name in DELIVERABLES:
        if (out / name).is_file():
            shutil.copyfile(out / name, work / name)
    if (work / "script.md").is_file():
        files.append(("script.md", "text/markdown"))
    if (work / "storyboard.jpg").is_file():
        files.append(("storyboard.jpg", "image/jpeg"))
    words = pack / "voice" / "words.json"
    if words.is_file():
        (work / "captions.srt").write_text(srt(json.loads(words.read_text(encoding="utf-8"))), encoding="utf-8")
        files.append(("captions.srt", "application/x-subrip"))
    used = json.loads((work / "assets-used.json").read_text(encoding="utf-8")) if (work / "assets-used.json").is_file() else {}
    quality = {"engine": "brag", "model": brag_runner.credentials()["model"], "aspect": side, "captions": bool(content.get("captions")),
               "style": content.get("style"), "cost_usd": round(sum(costs), 2), "assets": used,
               "film_seconds": (json.loads(words.read_text(encoding="utf-8")).get("film_seconds") if words.is_file() else None)}
    (work / "quality.json").write_text(json.dumps(quality, indent=2, default=str), encoding="utf-8")
    files.append(("quality.json", "application/json"))
    return [{"filename": name, "channel": "video", "mime": mime} for name, mime in files]


def record_use(pack: Path, run: Path) -> None:
    """The film's music and b-roll in the workspace's used logs, so its next films choose others."""
    from app.services import broll_library, film_music

    try:
        used = json.loads((run / "brag-output" / "assets-used.json").read_text(encoding="utf-8"))
        film = json.loads((pack / "pack.json").read_text(encoding="utf-8"))["film"]
        broll_library.record_use(film, [str(c) for c in used.get("broll") or []])
        if used.get("music"):
            film_music.remember(str(used["music"]), film)
    except Exception:
        log.exception("could not record the film's music and b-roll")


def srt(words: dict, per_line: int = 7) -> str:
    """Captions for the platforms (an .srt next to the film), from the recorded word times: never burnt in."""
    rows, line = [], []
    for word in words.get("words") or []:
        line.append(word)
        if len(line) >= per_line or re.search(r"[.!?,;:]$", str(word.get("word") or "")):
            rows.append(line)
            line = []
    if line:
        rows.append(line)

    def stamp(t: float) -> str:
        ms = int(round(max(0.0, t) * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    return "\n".join(f"{i}\n{stamp(r[0]['start'])} --> {stamp(r[-1]['end'])}\n{' '.join(str(w['word']) for w in r)}\n"
                     for i, r in enumerate(rows, 1))
