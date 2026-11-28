"""One turn of the /brag film agent, on the Claude Agent SDK, with the workspace's own Anthropic key.

Loop is self-serve: each workspace brings its own AI keys (Settings → Connections → AI models), so a film is paid by
and run with the workspace's Anthropic provider (`workspace.resolve_llm("marketing_film")`, the pinned film model).
There is no server-wide key and no fallback to anyone's local Claude login: the agent gets its own config folder.

Isolation, because the agent writes and runs code from workspace-supplied text (the feature brief, screen text):
- The agent's process starts with an empty environment plus what this module passes (`launcher`): the workspace's
  key, its own HOME, config and temp folders, PATH. The server's variables (database, secrets) never reach it.
- Tools: Read, Write, Edit, Bash, Glob, Grep (no web tools, no subagents); `allow_tool` keeps writes inside the run
  folder and reads inside the run, the pack, the skill and the studio's libraries; the settings deny every read of the
  workspaces' folders, the database file, env files and the server user's credentials.
- `sandbox` (the default): Bash runs in the OS sandbox: writes only in the run folder, network only to the
  workspace's Anthropic host. `open` drops the OS sandbox (macOS blocks headless Chromium inside it) and is refused
  unless AUTH_MODE=local (a laptop, one user). Production also runs each film in its own container (docs/runbook.md).
- A budget and a turn cap per turn (`brag_max_budget_usd`, `brag_max_turns`).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import shutil
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from app.config import settings
from app.failures import AI_MODELS, ServiceUnavailable, SetupRequired

log = logging.getLogger(__name__)

SURFACE = "marketing_film"  # the pinned film model (workspace.PINNED_MODELS)
SKILL_DIR = Path(__file__).resolve().parents[2] / "vendor" / "brag" / "skills" / "brag"
TOOLS = ["Read", "Write", "Edit", "Bash", "Glob", "Grep"]
NO_TOOLS = ["WebFetch", "WebSearch", "Task", "Agent", "NotebookEdit", "TodoWrite"]
READ_TOOLS = {"Read", "Glob", "Grep"}
WRITE_TOOLS = {"Write", "Edit"}
EFFORT = "high"
# The largest message the SDK reads from the CLI. Its default (1 MB) is smaller than one tool result with an image
# (a storyboard sheet or a rendered frame the agent looks at, base64), which ends the turn with CLIJSONDecodeError.
MAX_MESSAGE_BYTES = 32 * 1024 * 1024
NEEDS_ANTHROPIC = ("Launch films are made with Claude: add an Anthropic provider with its API key in Settings → Connections → "
                   "AI models.")
KEY_REJECTED = "Anthropic rejected this workspace's API key. Check it in Settings → Connections → AI models."
NO_CREDIT = "The workspace's Anthropic account is out of credit. Top it up, then try again."

# The launcher the SDK starts instead of the CLI: it clears the inherited environment and keeps only BRAG_ENV_*
# (prefix removed) and the SDK's own CLAUDE_AGENT_SDK_* / CLAUDE_CODE_ENTRYPOINT, then execs the bundled CLI.
LAUNCHER = """import os, sys
cli = os.environ["BRAG_CLI"]
keep = {k[len("BRAG_ENV_"):]: v for k, v in os.environ.items() if k.startswith("BRAG_ENV_")}
keep.update({k: v for k, v in os.environ.items() if k == "CLAUDE_CODE_ENTRYPOINT" or k.startswith("CLAUDE_AGENT_SDK_")})
os.execve(cli, [cli, *sys.argv[1:]], keep)
"""


@dataclass
class Turn:
    session_id: str
    text: str
    cost_usd: float
    turns: int
    seconds: float


def credentials() -> dict:
    """The workspace's Anthropic provider for films: model, key and host. Raises SetupRequired when there is none."""
    from app.services.workspace import resolve_llm

    llm = resolve_llm(SURFACE)
    if llm.get("protocol") != "anthropic" or not llm.get("api_key") or not llm.get("model"):
        raise SetupRequired(NEEDS_ANTHROPIC, code="ai_not_configured", action_label="Set up AI models", action_href=AI_MODELS)
    return llm


def api_host(base_url: str) -> tuple[str, str]:
    """(ANTHROPIC_BASE_URL for the CLI, "" for Anthropic's own host; the host name the sandbox lets through)."""
    url = (base_url or "").rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    parsed = urlparse(url)
    host = parsed.hostname or "api.anthropic.com"
    return ("" if host == "api.anthropic.com" and parsed.path in ("", "/") else url), host


def isolation() -> str:
    """"sandbox" or "open" (see the module docstring). "open" only on a local laptop."""
    mode = str(getattr(settings, "brag_isolation", "") or "").strip().lower()
    local = (settings.env_value("auth_mode") or "").strip().lower() == "local"
    if not mode:
        mode = "open" if local and platform.system() == "Darwin" else "sandbox"
    if mode not in ("sandbox", "open"):
        raise RuntimeError(f"BRAG_ISOLATION must be sandbox or open, not {mode!r}.")
    if mode == "open" and not local:
        raise RuntimeError("BRAG_ISOLATION=open is only for a laptop (AUTH_MODE=local); signed-in workspaces make films sandboxed.")
    return mode


def bundled_cli() -> str:
    """The Claude Code CLI that ships with the SDK (never a CLI from the server's PATH, which may carry a login)."""
    import claude_agent_sdk

    cli = Path(claude_agent_sdk.__file__).parent / "_bundled" / ("claude.exe" if os.name == "nt" else "claude")
    if not cli.is_file():
        raise RuntimeError("The Claude Agent SDK has no bundled CLI; reinstall claude-agent-sdk.")
    return str(cli)


def launcher(root: Path) -> str:
    """The per-run launcher (`launch.sh` → `launch.py`) the SDK starts as its CLI."""
    script, shell = root / "launch.py", root / "launch.sh"
    script.write_text(LAUNCHER, encoding="utf-8")
    shell.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n', encoding="utf-8")
    shell.chmod(0o700)
    return str(shell)


def libraries() -> list[Path]:
    """The studio's read-only libraries a pack points into (music, b-roll, sound effects, motion library)."""
    from app.services import broll_library, film_music

    found = [Path(__file__).resolve().parents[1] / "static" / "film"]
    for getter in (film_music.music_dir, broll_library.library_dir):
        try:
            found.append(Path(getter()))
        except Exception:
            log.exception("could not resolve a film library folder")
    return [p.resolve() for p in dict.fromkeys(found)]


def denied_reads() -> list[str]:
    """Permission rules no tool and no sandboxed command may read: every workspace's files, the database, env files,
    the server user's credentials and other processes' environments."""
    from app.config import ROOT, data_root

    home = Path(os.environ.get("HOME") or Path.home())
    data = data_root().resolve()
    paths = [data / "workspaces", home / ".ssh", home / ".aws", home / ".claude", home / ".config", home / ".docker", home / ".kube"]
    rules = [f"Read(/{p}/**)" for p in paths]
    rules += [f"Read(/{data}/*.db)", f"Read(/{data}/*.db-*)", f"Read(/{Path(ROOT).resolve()}/**/.env*)", "Read(//proc/*/environ)"]
    return rules


def environment(llm: dict, root: Path, cwd: Path) -> dict[str, str]:
    """The agent's whole environment (passed through the launcher)."""
    base, _host = api_host(llm.get("base_url", ""))
    home = root / "home"
    tmp = cwd / ".tmp"  # inside the run folder: the sandbox lets commands write there
    for folder in (home / ".claude", tmp):
        folder.mkdir(parents=True, exist_ok=True)
    path = [str(Path(sys.executable).parent)]
    node = shutil.which("node")
    if node:
        path.append(str(Path(node).parent))
    path += ["/usr/local/bin", "/usr/bin", "/bin"]
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(
        Path.home() / ("Library/Caches/ms-playwright" if platform.system() == "Darwin" else ".cache/ms-playwright"))
    env = {
        "ANTHROPIC_API_KEY": llm["api_key"], "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"), "TMPDIR": str(tmp),
        "PATH": os.pathsep.join(dict.fromkeys(path)), "LANG": "en_US.UTF-8", "PLAYWRIGHT_BROWSERS_PATH": browsers,
        "PYTHONDONTWRITEBYTECODE": "1", "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    if base:
        env["ANTHROPIC_BASE_URL"] = base
    return env


def inside(path: str, roots: list[Path]) -> bool:
    try:
        target = Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    return any(target == r or r in target.parents for r in roots)


def allow_tool(name: str, payload: dict, *, cwd: Path, readable: list[Path], sandboxed: bool) -> tuple[bool, str]:
    """(allowed, why not) for one tool call the CLI asks about."""
    if name in WRITE_TOOLS:
        path = str(payload.get("file_path") or "")
        return (True, "") if path and inside(path, [cwd]) else (False, "Write only inside the run folder.")
    if name in READ_TOOLS:
        path = str(payload.get("file_path") or payload.get("path") or cwd)
        return (True, "") if inside(path, [cwd, *readable]) else (False, "Read only the run folder, the pack, the skill and the studio's libraries.")
    if name == "Bash":
        return (True, "") if not sandboxed or not payload.get("dangerouslyDisableSandbox") else (False, "Commands run in the sandbox.")
    return False, f"{name} is not available in a film run."


def turn(prompt: str, *, root: Path, cwd: Path, read_dirs: list[Path], session: str | None = None) -> Turn:
    """Run one agent turn (a new session, or `session` resumed) in `cwd` and return when the agent stops."""
    llm = credentials()
    mode = isolation()
    return asyncio.run(_turn(prompt, llm=llm, mode=mode, root=root, cwd=cwd, read_dirs=read_dirs, session=session))


async def _turn(prompt: str, *, llm: dict, mode: str, root: Path, cwd: Path, read_dirs: list[Path], session: str | None) -> Turn:
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKError, PermissionResultAllow, PermissionResultDeny,
                                  ResultError, ResultMessage, query)

    cwd, root = cwd.resolve(), root.resolve()
    readable = [p.resolve() for p in [*read_dirs, SKILL_DIR.parent]] + libraries()
    sandboxed = mode == "sandbox"
    _base, host = api_host(llm.get("base_url", ""))

    async def can_use_tool(name, payload, _context):
        ok, why = allow_tool(name, payload or {}, cwd=cwd, readable=readable, sandboxed=sandboxed)
        if not ok:
            log.info("film agent: refused %s (%s)", name, why)
        return PermissionResultAllow() if ok else PermissionResultDeny(message=why)

    stderr: deque[str] = deque(maxlen=40)
    options = ClaudeAgentOptions(
        cwd=str(cwd), model=llm["model"], effort=EFFORT, tools=list(TOOLS), disallowed_tools=list(NO_TOOLS),
        permission_mode="default", can_use_tool=can_use_tool, setting_sources=[], add_dirs=[str(p) for p in read_dirs],
        settings=json.dumps({"permissions": {"deny": denied_reads()}}), resume=session,
        max_turns=int(getattr(settings, "brag_max_turns", 400) or 400), max_budget_usd=float(getattr(settings, "brag_max_budget_usd", 40.0) or 40.0),
        cli_path=launcher(root), env={"BRAG_CLI": bundled_cli(), **{f"BRAG_ENV_{k}": v for k, v in environment(llm, root, cwd).items()}},
        sandbox={"enabled": True, "autoAllowBashIfSandboxed": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                 "network": {"allowedDomains": [host], "allowLocalBinding": True}} if sandboxed else None,
        stderr=stderr.append, max_buffer_size=MAX_MESSAGE_BYTES,
    )

    async def messages():
        yield {"type": "user", "message": {"role": "user", "content": prompt}, "parent_tool_use_id": None}

    result, tools = None, 0
    try:
        async for message in query(prompt=messages(), options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if getattr(block, "name", None):
                        tools += 1
                        if tools % 25 == 0:
                            log.info("film agent: %d tool calls so far", tools)
            elif isinstance(message, ResultMessage):
                result = message
    except ResultError as exc:  # the CLI ended on an error result (it carries the result's fields)
        raise failure(exc, list(stderr)) from exc
    except ClaudeSDKError as exc:
        log.error("film agent process failed: %s; CLI said: %s", type(exc).__name__, " | ".join(stderr))
        raise RuntimeError("The film agent could not run.") from exc
    if result is None:
        log.error("film agent ended without a result; CLI said: %s", " | ".join(stderr))
        raise RuntimeError("The film agent ended without a result.")
    if result.is_error:
        raise failure(result, list(stderr))
    return Turn(session_id=result.session_id, text=result.result or "", cost_usd=float(result.total_cost_usd or 0),
                turns=int(result.num_turns or 0), seconds=round((result.duration_ms or 0) / 1000, 1))


def failure(result, stderr: list[str]) -> Exception:
    """The exception for a failed turn, classified for app/failures.py (setup, service or platform)."""
    from app.errors import error_detail

    status = int(getattr(result, "api_error_status", 0) or 0)
    text = " ".join(str(e) for e in (getattr(result, "errors", None) or [])) + " " + str(getattr(result, "result", "") or "")
    log.error("film agent turn failed: subtype=%s status=%s reason=%s errors=%s cli=%s", getattr(result, "subtype", ""), status,
              getattr(result, "terminal_reason", ""), error_detail(text, 600), error_detail(" | ".join(stderr), 1200))
    if status in (401, 403) or "invalid x-api-key" in text.lower() or "invalid api key" in text.lower():
        return SetupRequired(KEY_REJECTED, code="key_rejected", action_label="Open AI models", action_href=AI_MODELS)
    if "credit balance" in text.lower():
        return SetupRequired(NO_CREDIT, code="no_credit", action_label="Open AI models", action_href=AI_MODELS)
    if status == 429 or status >= 500 or "overloaded" in text.lower():
        return ServiceUnavailable("Anthropic", f"HTTP {status}" if status else "overloaded")
    subtype = getattr(result, "subtype", "")
    if subtype == "error_max_budget_usd":
        return RuntimeError("The film agent reached its budget for one turn (BRAG_MAX_BUDGET_USD).")
    if subtype == "error_max_turns":
        return RuntimeError("The film agent reached its tool-call limit for one turn (BRAG_MAX_TURNS).")
    return RuntimeError(f"The film agent stopped with an error ({subtype}).")
