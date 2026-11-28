"""Every launch film goes through Brag (services/brag_film.py), run by services/brag_runner.py with the workspace's own
Anthropic key, scrubbed of the server's environment and kept inside its run folder. No real agent runs here."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.failures import SetupRequired
from app.services import brag_film, brag_runner

BRIEF = {"id": 7, "name": "Ask your data", "market_name": "Ask your data", "summary": "Ask about your numbers in plain words.",
         "description": "Managers ask a question and get the answer from their own data.", "status": "approved", "revision": 3}
DECISION = {"buyer_problem": "The morning review waits for an analyst.", "cta": "Try it today.", "required_messages": ["Read-only access."]}


def test_each_film_format_has_its_frame_and_length():
    assert brag_film.frame("youtube_landscape_video") == ((1920, 1080), (45, 60))
    assert brag_film.frame("linkedin_portrait_video")[0] == (1080, 1920)
    assert brag_film.frame("youtube_short")[1][1] < 58  # Shorts stay under the platform's limit
    assert brag_film.aspect("youtube_short") == "portrait" and brag_film.aspect("youtube_landscape_video") == "landscape"


def test_the_pmm_gives_brag_the_brief_and_decision_and_captions_are_off_unless_asked():
    content = brag_film.content_for(BRIEF, DECISION, "youtube_landscape_video")
    assert content["engine"] == "brag" and content["feature"]["id"] == 7 and content["decision"] == DECISION
    assert content["captions"] is False and "status" not in content["feature"] and "revision" not in content["feature"]
    assert brag_film.content_for(BRIEF, DECISION, "youtube_short", captions=True)["captions"] is True


def test_the_content_writer_hands_films_to_brag_without_a_transcript(monkeypatch):
    from app.services import film_studio, marketing_content

    monkeypatch.setattr(film_studio, "write_transcript", lambda *a, **k: pytest.fail("the in-app film pipeline is retired"))
    content = marketing_content.write_format({**BRIEF, "_captions": True, "_operator_request": "Lead with the morning review."}, DECISION,
                                             {"format": "linkedin_portrait_video", "angle": "", "outline": []})
    assert content["engine"] == "brag" and content["captions"] is True and content["user_prompt"] == "Lead with the morning review."
    assert marketing_content.validate_format("linkedin_portrait_video", content)["engine"] == "brag"
    with pytest.raises(ValueError):
        marketing_content.validate_format("linkedin_portrait_video", {"title": "An in-app film script", "scenes": []})


def test_the_renderer_makes_films_with_brag(monkeypatch, tmp_path):
    from app.services import marketing_content

    def fake(content, work, key, set_step):
        (work / "portrait.mp4").write_bytes(b"film")
        (work / "share-copy.txt").write_text("Your morning answer, in seconds.")
        return [{"filename": "portrait.mp4", "channel": "video", "mime": "video/mp4"}]

    monkeypatch.setattr(brag_film, "produce", fake)
    content = brag_film.content_for(BRIEF, DECISION, "youtube_short")
    assets = marketing_content.render_format("youtube_short", content, tmp_path)
    assert {"filename": "youtube_short-portrait.mp4", "mime": "video/mp4", "channel": "youtube_short"} in assets
    assert (tmp_path / "youtube_short-description.txt").read_text().strip() == "Your morning answer, in seconds."


def test_the_run_brief_is_filled_for_this_run(tmp_path):
    text = brag_film.run_brief(pack=tmp_path / "pack", run=tmp_path / "run")
    assert str(tmp_path / "pack") in text and str(brag_runner.SKILL_DIR / "SKILL.md") in text and sys.executable in text
    assert not any("{" + name + "}" in text for name in ("skill", "pack", "run", "python", "ffmpeg", "node"))
    assert (brag_runner.SKILL_DIR / "SKILL.md").is_file() and (brag_runner.SKILL_DIR / "slim.md").is_file()  # the vendored skill


def test_films_need_the_workspaces_own_anthropic_key(monkeypatch):
    from app.services import workspace

    monkeypatch.setattr(workspace, "effective_llm", lambda: {"providers": {}, "provider_keys": {}, "routes": {}})
    with pytest.raises(SetupRequired, match="Anthropic provider"):
        brag_runner.credentials()
    bundle = {"providers": {"oa": {"protocol": "openai"}}, "provider_keys": {"oa": "sk-x"}, "routes": {"default": {"provider": "oa", "model": "m"}}}
    monkeypatch.setattr(workspace, "effective_llm", lambda: bundle)
    with pytest.raises(SetupRequired):
        brag_runner.credentials()  # an OpenAI-only workspace cannot make films
    bundle["providers"]["an"] = {"protocol": "anthropic"}
    bundle["provider_keys"]["an"] = "workspace-key"
    llm = brag_runner.credentials()
    assert llm["api_key"] == "workspace-key" and llm["model"] == workspace.PINNED_MODELS["marketing_film"]


def test_the_api_host_reaches_the_cli_and_the_sandbox():
    assert brag_runner.api_host("https://api.anthropic.com/v1") == ("", "api.anthropic.com")
    assert brag_runner.api_host("https://gateway.example.com/anthropic/v1") == ("https://gateway.example.com/anthropic", "gateway.example.com")


class _Settings:
    def __init__(self, isolation, auth):
        self.brag_isolation, self._auth = isolation, auth

    def env_value(self, name):
        return self._auth if name == "auth_mode" else ""


def test_films_run_sandboxed_unless_on_a_laptop(monkeypatch):
    monkeypatch.setattr(brag_runner, "settings", _Settings("", "native"))
    assert brag_runner.isolation() == "sandbox"
    monkeypatch.setattr(brag_runner, "settings", _Settings("open", "native"))
    with pytest.raises(RuntimeError, match="only for a laptop"):
        brag_runner.isolation()
    monkeypatch.setattr(brag_runner, "settings", _Settings("open", "local"))
    assert brag_runner.isolation() == "open"


def test_the_agent_writes_only_in_its_run_and_reads_only_its_inputs(tmp_path):
    run, pack, other = tmp_path / "run", tmp_path / "pack", tmp_path / "workspaces" / "ws-2"
    for folder in (run, pack, other):
        folder.mkdir(parents=True)
    rule = lambda name, payload, sandboxed=True: brag_runner.allow_tool(name, payload, cwd=run, readable=[pack], sandboxed=sandboxed)[0]  # noqa: E731
    assert rule("Write", {"file_path": str(run / "brag-output" / "script.json")})
    assert not rule("Write", {"file_path": str(pack / "README.md")}) and not rule("Edit", {"file_path": str(run / ".." / "pack" / "x")})
    assert rule("Read", {"file_path": str(pack / "README.md")}) and not rule("Read", {"file_path": str(other / "secret.json")})
    assert not rule("Grep", {"path": str(other)}) and not rule("WebFetch", {"url": "https://example.com"})
    assert rule("Bash", {"command": "ls"}) and not rule("Bash", {"command": "ls", "dangerouslyDisableSandbox": True})
    rules = brag_runner.denied_reads()
    assert any("workspaces/**" in r for r in rules) and any(r.endswith("*.db)") for r in rules) and "Read(//proc/*/environ)" in rules


def test_the_agent_sees_only_its_own_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://server-secret")
    env = brag_runner.environment({"api_key": "workspace-key", "base_url": "https://api.anthropic.com/v1"}, tmp_path / "root", tmp_path / "run")
    assert env["ANTHROPIC_API_KEY"] == "workspace-key" and "ANTHROPIC_BASE_URL" not in env
    assert env["CLAUDE_CONFIG_DIR"].startswith(str(tmp_path)) and env["HOME"].startswith(str(tmp_path)) and "DATABASE_URL" not in env
    # the launcher drops everything the server process has and keeps only what the runner passed
    launch = brag_runner.launcher(tmp_path)
    shown = subprocess.run([launch], capture_output=True, text=True, timeout=30,
                           env={"PATH": "/usr/bin:/bin", "DATABASE_URL": "postgresql://server-secret", "BRAG_CLI": "/usr/bin/env",
                                "BRAG_ENV_ANTHROPIC_API_KEY": "workspace-key", "CLAUDE_AGENT_SDK_VERSION": "0"}).stdout
    assert "ANTHROPIC_API_KEY=workspace-key" in shown and "CLAUDE_AGENT_SDK_VERSION=0" in shown
    assert "DATABASE_URL" not in shown and "BRAG_CLI" not in shown


def _fake_run(monkeypatch, tmp_path, problems_after_pass_1):
    """A fake agent: pass 1 writes the script and storyboard, pass 2 the film. Returns the prompts it got."""
    from scripts import brag_pack

    prompts = []

    def turn(prompt, *, root, cwd, read_dirs, session=None):
        prompts.append((prompt, session))
        out = cwd / "brag-output"
        out.mkdir(parents=True, exist_ok=True)
        if prompt.startswith("Pass 2"):
            (out / "brag.mp4").write_bytes(b"film")
            (out / "brag.jpg").write_bytes(b"poster")
            (out / "assets-used.json").write_text(json.dumps({"music": "close-up", "broll": []}))
            (out / "share-copy.txt").write_text("Post copy.")
        else:
            (out / "script.json").write_text("{}")
            (out / "storyboard.jpg").write_bytes(b"jpg")
        return brag_runner.Turn(session_id=f"s{len(prompts)}", text="done", cost_usd=1.5, turns=3, seconds=1.0)

    def feature_pack(feature, decision, out, **kw):
        (out / "voice").mkdir(parents=True)
        (out / "pack.json").write_text(json.dumps({"film": "brag:7", **{k: v for k, v in kw.items() if k != "operator_request"}}, default=list))
        return out

    def record_voice(out, script):
        (out / "voice" / "words.json").write_text(json.dumps({"film_seconds": 4.0, "words": [
            {"word": "Ask", "start": 0.0, "end": 0.4}, {"word": "today.", "start": 0.4, "end": 0.9}]}))
        return out

    checks = iter(problems_after_pass_1)
    monkeypatch.setattr(brag_runner, "turn", turn)
    monkeypatch.setattr(brag_runner, "credentials", lambda: {"model": "pinned", "api_key": "k", "protocol": "anthropic"})
    monkeypatch.setattr(brag_runner, "isolation", lambda: "sandbox")
    monkeypatch.setattr(brag_pack, "feature_pack", feature_pack)
    monkeypatch.setattr(brag_pack, "record_voice", record_voice)
    monkeypatch.setattr(brag_film, "pass_1_problems", lambda pack, run: next(checks, []))
    monkeypatch.setattr(brag_film, "film_problems", lambda run, size: [] if (run / "brag-output" / "brag.mp4").exists() else ["no film"])
    monkeypatch.setattr(brag_film, "record_use", lambda pack, run: None)
    roots = []
    monkeypatch.setattr(brag_film, "new_root", lambda: roots.append(tmp_path / f"root{len(roots)}") or (roots[-1] / "run").mkdir(parents=True) or roots[-1])
    return prompts, roots


def test_a_film_runs_straight_through_and_studio_problems_go_back_to_the_agent(monkeypatch, tmp_path):
    prompts, roots = _fake_run(monkeypatch, tmp_path, [["The grammar checker says: two reveals"]])
    work = tmp_path / "work"
    content = brag_film.content_for(BRIEF, DECISION, "youtube_landscape_video")
    assets = brag_film.produce(content, work, "youtube_landscape_video")
    assert "This is pass 1" in prompts[0][0] and prompts[0][1] is None
    assert "two reveals" in prompts[1][0] and prompts[1][1] == "s1"  # the fix resumes the same session
    assert prompts[2][0].startswith("Pass 2") and prompts[2][1] == "s2"  # no person's approval in between
    names = [a["filename"] for a in assets]
    assert names[:2] == ["landscape.mp4", "landscape-thumbnail.jpg"] and "captions.srt" in names and "quality.json" in names
    assert (work / "captions.srt").read_text().startswith("1\n00:00:00,000 --> 00:00:00,900\nAsk today.")
    quality = json.loads((work / "quality.json").read_text())
    assert quality["engine"] == "brag" and quality["cost_usd"] == 4.5 and quality["captions"] is False
    assert json.loads((work / "brag-state.json").read_text())["stage"] == "delivered" and not roots[0].exists()


def test_a_retry_continues_from_the_last_finished_step(monkeypatch, tmp_path):
    prompts, roots = _fake_run(monkeypatch, tmp_path, [])
    root = tmp_path / "kept"
    (root / "run" / "brag-output").mkdir(parents=True)
    (root / "pack" / "voice").mkdir(parents=True)
    (root / "pack" / "pack.json").write_text(json.dumps({"film": "brag:7"}))
    work = tmp_path / "work"
    work.mkdir()
    brag_film.save_state(work, {"root": str(root), "stage": "voiced", "session": "s-pass-1", "costs": [2.0]})
    brag_film.produce(brag_film.content_for(BRIEF, DECISION, "youtube_landscape_video"), work, "youtube_landscape_video")
    assert len(prompts) == 1 and prompts[0][0].startswith("Pass 2") and prompts[0][1] == "s-pass-1" and not roots


def test_a_film_stops_when_the_agent_cannot_fix_the_studios_problems(monkeypatch, tmp_path):
    _fake_run(monkeypatch, tmp_path, [["bad"]] * 5)
    with pytest.raises(RuntimeError, match="left problems after pass 1"):
        brag_film.produce(brag_film.content_for(BRIEF, DECISION, "youtube_short"), tmp_path / "work", "youtube_short")


def test_the_generate_request_asks_for_captions_only_explicitly():
    from app.api.routers.marketing import GenerateBody

    assert GenerateBody(feature_ids=[1]).captions is False and GenerateBody(feature_ids=[1], captions=True).captions is True


def test_agent_failures_are_classified_for_people():
    from types import SimpleNamespace

    from app.failures import ServiceUnavailable

    def result(**over):
        return SimpleNamespace(**{"subtype": "success", "errors": [], "result": "", "api_error_status": 0, "terminal_reason": "", **over})

    rejected = brag_runner.failure(result(api_error_status=401, errors=["Invalid API key"]), [])
    assert isinstance(rejected, SetupRequired) and rejected.code == "key_rejected" and "Settings → Connections → AI models" in str(rejected)
    assert brag_runner.failure(result(result="Your credit balance is too low"), []).code == "no_credit"
    assert isinstance(brag_runner.failure(result(api_error_status=529), []), ServiceUnavailable)
    assert "budget" in str(brag_runner.failure(result(subtype="error_max_budget_usd"), []))


def test_the_image_and_the_api_container_can_run_the_film_sandbox():
    """Brag's commands run in bubblewrap (docs/runbook.md section 13): the image installs it with socat, and the api
    container allows its namespaces and mounts. Without these every film fails at its first step."""
    import re

    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"apt-get install[^\n]*\bbubblewrap\b", dockerfile) and re.search(r"apt-get install[^\n]*\bsocat\b", dockerfile)
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    api = compose.split("\n  api:\n", 1)[1].split("\n  web:\n", 1)[0]
    for option in ("seccomp=./deploy/brag-seccomp.json", "apparmor=${FILM_SANDBOX_APPARMOR:-loop-film-sandbox}", "systempaths=unconfined"):
        assert f"- {option}" in api, option
    apparmor = (root / "deploy" / "loop-film-sandbox.apparmor").read_text(encoding="utf-8")
    assert "profile loop-film-sandbox " in apparmor and "allow userns," in apparmor
    assert "allow file ix /{**,}," in apparmor  # every exec stays in this profile: the host's bwrap profile never takes over
    assert "privileged" not in api and "cap_add" not in api  # the sandbox needs neither
    profile = json.loads((root / "deploy" / "brag-seccomp.json").read_text(encoding="utf-8"))
    assert profile["defaultAction"] == "SCMP_ACT_ERRNO"  # Docker's default: refuse what is not listed
    added = profile["syscalls"][0]
    assert added["action"] == "SCMP_ACT_ALLOW" and {"unshare", "clone", "mount", "pivot_root"} <= set(added["names"])
    assert not {"ptrace", "bpf", "kexec_load", "init_module"} & set(added["names"])


def test_the_agent_reads_messages_as_large_as_an_image_result():
    """A tool result with an image (the storyboard, a rendered frame) is larger than the SDK's 1 MB default: the turn
    must read it instead of failing with CLIJSONDecodeError."""
    import inspect

    assert brag_runner.MAX_MESSAGE_BYTES >= 16 * 1024 * 1024
    assert "max_buffer_size=MAX_MESSAGE_BYTES" in inspect.getsource(brag_runner._turn)

