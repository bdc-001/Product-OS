"""Build a prototype working tree into static files that the API serves as its preview.

The preview used to be a Vite dev server on a local port, which only worked when the browser ran on
the same machine as the API. Now `vite build` writes ordinary files to `<tree>/.preview/<version>/`
and `/api/prototypes/{id}/preview` serves them, so the preview works wherever the app is reached.

`version` is a hash of the source files, so an edit produces a new version and the next preview
request builds it in the background while the iframe shows a "Building preview…" page.

The built page runs code the model (or any workspace member) wrote, so it is served from a signed
link (`preview_link`) in a CSP sandbox: an origin of its own that cannot reach the app's cookies or
API. That link needs no session, which is why its key is an HMAC of the workspace and prototype.
"""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import logging
import os
import re
import shutil
import subprocess
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from app import context
from app.connections import crypto
from app.errors import error_detail
from app.services.prototype_lovable import kit_root, link_node_modules

log = logging.getLogger(__name__)

PREVIEW_DIR = ".preview"
BUILDING = "building"
READY = "ready"
FAILED = "failed"

BUILD_FORMAT = "3"          # bump when the build command changes, so old builds are not reused
BUILD_TIMEOUT = 180
KEEP_BUILDS = 2             # the previous build stays so an open page can still load its assets
MAX_PARALLEL_BUILDS = 2
ERROR_CHARS = 2000
SOURCE_SKIP = {"node_modules", PREVIEW_DIR, "dist", ".git", "logs", "__pycache__"}
GENERATED_FILES = {"pnpm-workspace.yaml"}  # written by the build itself, so not part of the version
VERSION_PATTERN = re.compile(r"^[0-9a-f]{16}$")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NODE_WARNING = re.compile(r"SecurityWarning: The flag --allow-|node --trace-warnings")
_JS_LOADING_CSS = re.compile(r"@(?:plugin|config)\b", re.I)

_LOCK = threading.Lock()
_BUILDING: set[tuple[str, str]] = set()
_SLOTS = threading.BoundedSemaphore(MAX_PARALLEL_BUILDS)
_INSTALLING = False


@dataclass
class PreviewState:
    status: str
    version: str
    index: Path | None = None
    error: str = ""


def preview_key(workspace_id: int, prototype_id: int) -> str:
    return crypto.digest(f"prototype-preview:{int(workspace_id)}:{int(prototype_id)}")[:32]


def valid_preview_key(workspace_id: int, prototype_id: int, key: str) -> bool:
    return hmac.compare_digest(preview_key(workspace_id, prototype_id), str(key or ""))


def preview_link(workspace_id: int, prototype_id: int) -> str:
    """The sandboxed preview page; its scripts and styles live under `<link>/b/<version>/`."""
    return f"/api/prototype-preview/{int(workspace_id)}/{int(prototype_id)}/{preview_key(workspace_id, prototype_id)}"


def source_version(root: Path, salt: str = "") -> str:
    """Hash of the source files. `salt` is the preview link, which Vite writes into the build."""
    digest = hashlib.sha256(f"{BUILD_FORMAT}:{salt}".encode())
    for path in sorted(_source_files(root)):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        try:
            digest.update(path.read_bytes())
        except OSError:
            continue
        digest.update(b"\0")
    return digest.hexdigest()[:16]


def _source_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SOURCE_SKIP]
        for name in filenames:
            if not name.endswith(".log") and name not in GENERATED_FILES:
                yield Path(dirpath) / name


def preview_state(root: Path, prototype_id: int, link: str, *, retry: bool = False) -> PreviewState:
    """The current build when it exists; otherwise start building it and say so."""
    version = source_version(root, link)
    builds = root / PREVIEW_DIR
    index = builds / version / "index.html"
    if index.is_file():
        return PreviewState(READY, version, index=index)
    failure = builds / f"{version}.error"
    if retry:
        failure.unlink(missing_ok=True)
    if failure.is_file():
        return PreviewState(FAILED, version, error=_read(failure))
    _start_build(root, int(prototype_id), link, version)
    return PreviewState(BUILDING, version)


def preview_asset(root: Path, version: str, rel: str) -> Path | None:
    """A file from a finished build, or None when it does not exist or escapes the build folder."""
    if not VERSION_PATTERN.match(version or ""):
        return None
    build = (root / PREVIEW_DIR / version).resolve()
    try:
        path = (build / rel).resolve()
    except (OSError, ValueError):
        return None
    if build not in path.parents or not path.is_file():
        return None
    return path


def _start_build(root: Path, prototype_id: int, link: str, version: str) -> None:
    key = (str(root), version)
    with _LOCK:
        if key in _BUILDING:
            return
        _BUILDING.add(key)
    # spawn() carries the workspace context, which picks the workspace's prototype kit.
    context.spawn(_build, root, prototype_id, link, version, name=f"preview-build-{prototype_id}")


def _build(root: Path, prototype_id: int, link: str, version: str) -> None:
    builds = root / PREVIEW_DIR
    try:
        with _SLOTS:
            builds.mkdir(parents=True, exist_ok=True)
            # One build per tree at a time, also across processes sharing the data volume.
            with (builds / ".lock").open("w") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                if (builds / version / "index.html").is_file():
                    return
                if source_version(root, link) != version:
                    return  # edited while queued; the next preview request builds the new version
                error = _run_build(root, prototype_id, f"{link}/b/{version}/", version)
                if error:
                    log.warning("prototype %s preview build failed: %s", prototype_id, error_detail(error, 400))
                    (builds / f"{version}.error").write_text(error, encoding="utf-8")
                else:
                    _prune(builds, version)
    except Exception as exc:
        log.exception("prototype %s preview build crashed", prototype_id)
        try:
            (builds / f"{version}.error").write_text(f"The preview build crashed: {error_detail(exc)}", encoding="utf-8")
        except OSError:
            log.exception("could not record the preview build failure")
    finally:
        with _LOCK:
            _BUILDING.discard((str(root), version))


def _run_build(root: Path, prototype_id: int, base: str, version: str) -> str:
    """Run `vite build`; return an error message, or "" when the build was written."""
    error = ensure_kit_install()
    if error and not (kit_root() / "node_modules" / "vite").exists():
        return error
    link_node_modules(root)
    if not (root / "package.json").is_file():
        return "The prototype folder has no package.json."
    refused = _refused_css(root)
    if refused:
        return refused
    node = shutil.which("node")
    vite = _vite_script()
    if not node or not vite:
        return "Vite is not installed. Install Node.js and the prototype kit packages to build the preview."

    builds = root / PREVIEW_DIR
    staging = builds / f".tmp-{version}-{uuid.uuid4().hex[:8]}"
    staging.mkdir(parents=True)
    config = _write_build_config(root)
    kit = kit_root().resolve()
    # The source is written by the model or a user, so Vite runs in Node's permission sandbox: it may
    # read only this prototype and the kit, write only its output folder, and sees no app secrets.
    # Without it, `import x from "../../../../proc/self/environ?raw"` would bundle any server file.
    command = [
        node, "--permission",
        f"--allow-fs-read={root.resolve()}", f"--allow-fs-read={kit}",
        f"--allow-fs-write={staging.resolve()}",
        "--allow-child-process", "--allow-addons", "--allow-worker",  # esbuild and rollup's native parts
        str(vite), "build",
        "--config", str(config), "--configLoader", "native",
        "--base", base,
        "--outDir", str(staging),
        "--emptyOutDir",
        "--logLevel", "warn",
    ]
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(builds.resolve()),
        "NODE_ENV": "production",
        "BROWSER": "none",
        "FORCE_COLOR": "0",
        "NO_COLOR": "1",
    }
    log.info("building prototype %s preview %s", prototype_id, version)
    try:
        result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
    except subprocess.TimeoutExpired:
        shutil.rmtree(staging, ignore_errors=True)
        return f"The preview build took longer than {BUILD_TIMEOUT} seconds and was stopped."
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        return f"Could not run Vite: {error_detail(exc)}"
    output = _ANSI.sub("", f"{result.stdout or ''}\n{result.stderr or ''}")
    output = "\n".join(line for line in output.splitlines() if not _NODE_WARNING.search(line)).strip()
    _write(builds / "build.log", output)
    if result.returncode != 0 or not (staging / "index.html").is_file():
        shutil.rmtree(staging, ignore_errors=True)
        detail = output[-ERROR_CHARS:] or f"vite build exited with code {result.returncode}."
        return f"The prototype code did not build.\n\n{detail}"
    try:
        os.replace(staging, builds / version)
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)  # another process finished the same version first
        if not (builds / version / "index.html").is_file():
            raise
    return ""


def _prune(builds: Path, current: str) -> None:
    """Keep the newest builds, drop older ones, stale failures and leftover staging folders."""
    done = sorted(
        (path for path in builds.iterdir() if path.is_dir() and VERSION_PATTERN.match(path.name)),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    keep = {current, *(path.name for path in done[:KEEP_BUILDS])}
    for path in builds.iterdir():
        if path.is_dir() and (path.name.startswith(".tmp-") or (VERSION_PATTERN.match(path.name) and path.name not in keep)):
            shutil.rmtree(path, ignore_errors=True)
        elif path.suffix == ".error" and path.stem != current:
            path.unlink(missing_ok=True)


def _vite_script() -> Path | None:
    script = kit_root() / "node_modules" / "vite" / "bin" / "vite.js"
    return script if script.is_file() else None


def _write_build_config(root: Path) -> Path:
    """The build's Vite config, written by us; a prototype's own vite.config.* is never loaded.

    A Vite config is Node code, and prototype files are written by the model or users. The config
    lives in the tree so `vite` and the plugins resolve from its node_modules link. The empty
    pnpm-workspace.yaml stops Vite's workspace search at the prototype instead of walking up into
    folders the sandbox may not read.
    """
    kit_modules = kit_root() / "node_modules"
    tailwind = (kit_modules / "@tailwindcss" / "vite").is_dir()
    react = (kit_modules / "@vitejs" / "plugin-react").is_dir()
    lines = ['import { defineConfig } from "vite";']
    if react:
        lines.append('import react from "@vitejs/plugin-react";')
    if tailwind:
        lines.append('import tailwindcss from "@tailwindcss/vite";')
    plugins = ", ".join(name for name, present in (("react()", react), ("tailwindcss()", tailwind)) if present)
    lines += [
        "const root = process.cwd();",
        "export default defineConfig({",
        "  root,",
        f"  plugins: [{plugins}],",
        '  resolve: { alias: { "@": root + "/src" } },',
        "  css: { postcss: {} },  // inline, so no postcss.config.* file is searched for and run",
        "  server: { fs: { allow: [root] } },",
        "});",
        "",
    ]
    folder = root / PREVIEW_DIR / ".config"
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / "vite.config.mjs"
    config.write_text("\n".join(lines), encoding="utf-8")
    (root / "pnpm-workspace.yaml").write_text("", encoding="utf-8")
    return config


def _refused_css(root: Path) -> str:
    """Tailwind's @plugin and @config load JavaScript into the build, which would escape the sandbox."""
    for path in _source_files(root):
        if path.suffix.lower() != ".css":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _JS_LOADING_CSS.search(text):
            rel = path.relative_to(root).as_posix()
            return (
                f"The prototype code did not build.\n\n{rel} uses Tailwind @plugin or @config, which load "
                "JavaScript into the build. Prototypes can't use them; style with Tailwind classes and the "
                "theme tokens in src/index.css instead."
            )
    return ""


def ensure_kit_install() -> str:
    """Install the kit's packages once (the image normally ships them); return an error or ""."""
    global _INSTALLING
    root = kit_root()
    vite = root / "node_modules" / "vite"
    if vite.exists():
        return ""
    with _LOCK:
        if vite.exists():
            return ""
        if _INSTALLING:
            return "Installing preview dependencies…"
        _INSTALLING = True
    try:
        npm = shutil.which("npm")
        if not npm:
            return "npm is not installed. Install Node.js to build the preview."
        log.info("npm install in %s", root)
        try:
            result = subprocess.run(
                [npm, "install", "--no-audit", "--no-fund", "--loglevel=error"],
                cwd=root, capture_output=True, text=True, timeout=360,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"npm install failed: {error_detail(exc)}"
        if result.returncode != 0:
            return f"npm install failed: {error_detail((result.stderr or result.stdout or '')[-800:], 800)}"
        return ""
    finally:
        _INSTALLING = False


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[-ERROR_CHARS - 200:]
    except OSError:
        return ""


def _write(path: Path, text: str) -> None:
    try:
        path.write_text(text, encoding="utf-8")
    except OSError:
        log.warning("could not write %s", path)
