"""The prototype preview is a static `vite build` the API serves, built in the background."""

import time

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from contextlib import nullcontext

from app.api.routers import prototype_preview as public_routes
from app.api.routers import prototypes as routes
from app.database import Base
from app.models import Prototype
from app.services import prototype as proto
from app.services import prototype_lovable as kit_mod
from app.services import prototype_runtime as rt

# Stands in for `vite build` (run by node, like the real one): writes index.html into --outDir, or
# fails when the source says so.
FAKE_VITE = """
const fs = require("node:fs");
const args = process.argv.slice(2);
const value = (flag) => args[args.indexOf(flag) + 1];
const out = value("--outDir"), base = value("--base");
if (fs.readFileSync("src/App.tsx", "utf8").includes("BROKEN")) {
  console.error("error: Unexpected token in src/App.tsx");
  process.exit(1);
}
fs.mkdirSync(out + "/assets", { recursive: true });
fs.writeFileSync(out + "/index.html", `<script type=module src="${base}assets/app.js"></script>`);
fs.writeFileSync(out + "/assets/app.js", "console.log('ok')");
fs.writeFileSync(out + "/args.json", JSON.stringify({ args, env: Object.keys(process.env) }));
"""


@pytest.fixture
def tree(tmp_path, monkeypatch):
    kit = tmp_path / "kit"
    vite = kit / "node_modules" / "vite" / "bin" / "vite.js"
    vite.parent.mkdir(parents=True)
    vite.write_text(FAKE_VITE)
    (kit / "node_modules" / "vite" / "package.json").write_text('{"type": "commonjs"}')
    monkeypatch.setattr(kit_mod, "KIT_ROOT", kit)
    root = tmp_path / "proto"
    (root / "src").mkdir(parents=True)
    (root / "package.json").write_text("{}")
    (root / "src" / "App.tsx").write_text("export default function App() { return null }")
    return root


LINK = rt.preview_link(1, 7)


def _wait(root, prototype_id=7, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = rt.preview_state(root, prototype_id, LINK)
        if state.status != rt.BUILDING:
            return state
        time.sleep(0.05)
    raise AssertionError("the preview build did not finish")


def test_first_request_builds_in_the_background_then_serves_the_files(tree):
    first = rt.preview_state(tree, 7, LINK)
    assert first.status == rt.BUILDING
    ready = _wait(tree)
    assert ready.status == rt.READY and ready.version == first.version
    page = ready.index.read_text()
    assert f"{LINK}/b/{ready.version}/assets/app.js" in page
    assert rt.preview_asset(tree, ready.version, "assets/app.js").read_text().startswith("console.log")


def test_an_edit_is_a_new_version_and_old_builds_are_pruned(tree):
    versions = []
    for n in range(4):
        (tree / "src" / "App.tsx").write_text(f"export default function App() {{ return {n} }}")
        versions.append(_wait(tree).version)
    assert len(set(versions)) == 4
    kept = {p.name for p in (tree / rt.PREVIEW_DIR).iterdir() if p.is_dir() and rt.VERSION_PATTERN.match(p.name)}  # not .config
    assert versions[-1] in kept and versions[0] not in kept and len(kept) <= rt.KEEP_BUILDS + 1


def test_build_output_does_not_change_the_version(tree):
    version = _wait(tree).version
    (tree / "node_modules").mkdir(exist_ok=True)
    (tree / "vite.log").write_text("noise")
    assert rt.source_version(tree, LINK) == version


def test_a_failed_build_shows_the_error_and_retry_rebuilds(tree):
    (tree / "src" / "App.tsx").write_text("BROKEN")
    failed = _wait(tree)
    assert failed.status == rt.FAILED and "Unexpected token" in failed.error
    assert rt.preview_state(tree, 7, LINK).status == rt.FAILED          # not rebuilt on every load
    assert rt.preview_state(tree, 7, LINK, retry=True).status == rt.BUILDING
    assert _wait(tree).status == rt.FAILED


def test_missing_vite_is_reported_not_hung(tree, monkeypatch):
    monkeypatch.setattr(rt, "_vite_script", lambda: None)
    state = _wait(tree)
    assert state.status == rt.FAILED and "Vite is not installed" in state.error


@pytest.mark.parametrize("version,path", [
    ("0123456789abcdef", "../../src/App.tsx"),
    ("../src", "App.tsx"),
    ("0123456789abcdef", "/etc/passwd"),
    ("0123456789abcdef", "missing.js"),
])
def test_asset_paths_cannot_leave_the_build(tree, version, path):
    (tree / rt.PREVIEW_DIR / "0123456789abcdef").mkdir(parents=True)
    assert rt.preview_asset(tree, version, path) is None


def test_preview_links_are_signed_per_workspace_and_prototype():
    key = rt.preview_key(1, 7)
    assert rt.valid_preview_key(1, 7, key)
    assert not rt.valid_preview_key(2, 7, key) and not rt.valid_preview_key(1, 8, key)
    assert not rt.valid_preview_key(1, 7, "") and LINK == f"/api/prototype-preview/1/7/{key}"


def test_the_link_is_part_of_the_version(tree):
    assert rt.source_version(tree, LINK) != rt.source_version(tree, rt.preview_link(2, 7))


@pytest.fixture
def db(tmp_path, monkeypatch, tree):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(Prototype(id=7, title="Campaigns", status="ready"))
    session.commit()
    real_workspace = public_routes._workspace

    def workspace(workspace_id, prototype_id, key):
        if not rt.valid_preview_key(workspace_id, prototype_id, key):
            return real_workspace(workspace_id, prototype_id, key)   # raises the 404
        return nullcontext()

    monkeypatch.setattr(public_routes, "_workspace", workspace)
    monkeypatch.setattr(public_routes, "SessionLocal", lambda: session)
    monkeypatch.setattr(public_routes, "prototype_tree", lambda _db, _id: tree)
    monkeypatch.setattr(proto, "prototype_tree", lambda _db, _id: tree)
    monkeypatch.setattr(session, "close", lambda: None)
    yield session
    engine.dispose()


KEY = rt.preview_key(1, 7)


def test_app_preview_url_redirects_to_the_signed_link(db):
    response = routes.live_preview(7, db=db)
    assert response.status_code == 302 and response.headers["location"] == LINK
    assert routes.live_preview(7, retry=True, db=db).headers["location"] == f"{LINK}?retry=1"


def test_preview_pages_are_sandboxed(db, tree):
    building = public_routes.preview_page(1, 7, KEY)
    body = building.body.decode()
    assert "Building preview" in body and f"{LINK}/status" in body
    assert building.headers["content-security-policy"].startswith("sandbox allow-scripts")
    assert "allow-same-origin" not in building.headers["content-security-policy"]
    _wait(tree)
    assert public_routes.preview_status(1, 7, KEY).body.startswith(b'{"status":"ready"')
    ready = public_routes.preview_page(1, 7, KEY)
    page = ready.body.decode()
    assert "assets/app.js" in page and "Building preview" not in page
    assert page.index("localStorage") < page.index("assets/app.js")     # storage shim runs first
    assert ready.headers["content-security-policy"].startswith("sandbox")
    assert ready.headers["cache-control"] == "no-store"


def test_a_wrong_key_is_not_found(db):
    for call in (lambda: public_routes.preview_page(1, 7, "0" * 32),
                 lambda: public_routes.preview_status(1, 8, KEY),
                 lambda: public_routes.preview_file(2, 7, KEY, "0123456789abcdef", "assets/app.js")):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 404


def test_preview_route_escapes_build_errors(db, tree):
    (tree / "src" / "App.tsx").write_text("BROKEN <img src=x onerror=alert(1)>")
    public_routes.preview_page(1, 7, KEY)
    _wait(tree)
    page = public_routes.preview_page(1, 7, KEY).body.decode()
    assert "could not be built" in page and "<img" not in page and "retry=1" in page


def test_asset_route_serves_build_files_with_cors_and_404s_otherwise(db, tree):
    version = _wait(tree).version
    found = public_routes.preview_file(1, 7, KEY, version, "assets/app.js")
    assert str(found.path).endswith("app.js") and "immutable" in found.headers["cache-control"]
    assert found.headers["access-control-allow-origin"] == "*"
    with pytest.raises(HTTPException) as missing:
        public_routes.preview_file(1, 7, KEY, version, "../../package.json")
    assert missing.value.status_code == 404


def test_build_runs_sandboxed_with_our_config_and_no_app_secrets(tree, monkeypatch):
    import json

    monkeypatch.setenv("APP_ENCRYPTION_KEY", "must-not-reach-the-build")
    (tree / "vite.config.ts").write_text("throw new Error('a prototype config must never run')")
    state = _wait(tree)
    assert state.status == rt.READY
    seen = json.loads((state.index.parent / "args.json").read_text())
    assert "APP_ENCRYPTION_KEY" not in seen["env"] and "DATABASE_URL" not in seen["env"]
    config = seen["args"][seen["args"].index("--config") + 1]
    assert config.endswith(".preview/.config/vite.config.mjs")
    assert (tree / "pnpm-workspace.yaml").is_file()
    assert rt.source_version(tree, LINK) == state.version          # the marker file is not source


def test_build_command_uses_the_node_permission_sandbox(tree, monkeypatch):
    calls = []
    real_run = rt.subprocess.run
    monkeypatch.setattr(rt.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or real_run(cmd, **kw))
    _wait(tree)
    command = calls[0]
    assert command[1] == "--permission"
    reads = [arg for arg in command if arg.startswith("--allow-fs-read=")]
    writes = [arg for arg in command if arg.startswith("--allow-fs-write=")]
    assert reads == [f"--allow-fs-read={tree.resolve()}", f"--allow-fs-read={(tree.parent / 'kit').resolve()}"]
    assert len(writes) == 1 and "/.preview/.tmp-" in writes[0]


@pytest.mark.parametrize("css", ['@plugin "./x.js";', '@config "../tailwind.config.js";', "@PLUGIN 'x';"])
def test_tailwind_directives_that_load_javascript_are_refused(tree, css):
    (tree / "src" / "index.css").write_text(f'@import "tailwindcss";\n{css}\n')
    state = _wait(tree)
    assert state.status == rt.FAILED and "@plugin or @config" in state.error
