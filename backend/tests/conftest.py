import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="productos-tests-"))
os.environ["DATA_DIR"] = str(_TMP / "data")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'app.db'}"
os.environ["AUTH_MODE"] = "local"
os.environ["ENVIRONMENT"] = "test"
os.environ["RUN_WORKER"] = "off"
os.environ["RUN_SCHEDULER"] = "false"
os.environ["APP_ENCRYPTION_KEY"] = ""
# A developer's real git token in .env must never reach tests.
os.environ["GIT_HTTPS_TOKEN"] = ""
os.environ.setdefault("LOCAL_WORKSPACE_SLUG", "test-workspace")
# Tests make real commits in throwaway repositories; git refuses to commit without an identity, and a
# developer machine or CI runner may have none configured.
for _key, _value in (("GIT_AUTHOR_NAME", "Tests"), ("GIT_AUTHOR_EMAIL", "tests@example.com"),
                     ("GIT_COMMITTER_NAME", "Tests"), ("GIT_COMMITTER_EMAIL", "tests@example.com")):
    os.environ.setdefault(_key, _value)

import pytest  # noqa: E402

from app import context  # noqa: E402


def _browser_problem() -> str:
    """Why headless Chromium cannot start here ("" when it can)."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            playwright.chromium.launch().close()
    except Exception as exc:
        return (str(exc).strip().splitlines() or [type(exc).__name__])[0]
    return ""


def pytest_collection_modifyitems(config, items):
    # Rendering and PDF tests need Chromium (`python -m playwright install chromium`). Without it they skip
    # with the reason; CI sets REQUIRE_BROWSER=1 so a missing browser fails there instead of hiding them.
    marked = [item for item in items if item.get_closest_marker("requires_browser")]
    if not marked or os.environ.get("REQUIRE_BROWSER") == "1":
        return
    problem = _browser_problem()
    if problem:
        skip = pytest.mark.skip(reason=f"Chromium cannot start ({problem}); run `python -m playwright install chromium`")
        for item in marked:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def platform_database():
    from app.database import SessionLocal, run_migrations
    from app.workspaces import ensure_local_principal

    run_migrations()
    with context.system():
        db = SessionLocal()
        try:
            ensure_local_principal(db)
        finally:
            db.close()
    yield


@pytest.fixture(autouse=True)
def no_real_alerts(monkeypatch):
    """Tests never post to a real chat webhook (a developer's .env may hold one). Alert tests set their own fake URL."""
    from app.config import settings

    monkeypatch.setattr(settings._base, "alert_webhook_url", "")


@pytest.fixture(autouse=True)
def workspace_context():
    # Acting for the local owner (users.id 1): personal tables (Jira, Cliq, briefings) need a user.
    ctx = context.WorkspaceContext(id=1, slug=os.environ["LOCAL_WORKSPACE_SLUG"], name="Test workspace", role="owner", user_id=1)
    with context.use(ctx):
        yield ctx


def _acme_seed():
    import importlib.util

    spec = importlib.util.spec_from_file_location("acme_seed", Path(__file__).resolve().parent / "acme_seed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def acme_context(base: context.WorkspaceContext) -> context.WorkspaceContext:
    """The context `build_context` produces for the migrated Acme workspace, without touching the database."""
    from app.connections.registry import get_provider
    from app.workspaces import PROFILE_DEFAULTS, PROFILE_SETTINGS

    seed = _acme_seed()
    values: dict = {}
    for provider, extra in seed.CONNECTION_DEFAULTS.items():
        settings_for = {spec.key: spec.setting for spec in get_provider(provider).fields if spec.setting}
        for key, value in extra.items():
            if key in settings_for:
                values[settings_for[key]] = value
    repo = seed.REPOSITORY
    values.update(
        repo_default_branch=repo["default_branch"],
        repo_release_pattern=repo["release_pattern"],
        repo_merge_format=repo["merge_format"],
        repo_path_scopes=",".join(repo["path_scopes"]),
        repo_ui_path=repo["ui_path"],
    )
    profile = {
        **PROFILE_DEFAULTS,
        **seed.PROFILE,
        "pm_display_name": "Arsalaan",
        "pm_cliq_user_id": "10000000001",
        "pm_cliq_mentions": "arsalaan",
    }
    for key in PROFILE_SETTINGS:
        if profile.get(key) not in (None, ""):
            values[key] = profile[key]
    # The member the tests act for (their detected name and Cliq ID, their nicknames).
    for key in ("pm_display_name", "pm_cliq_user_id", "pm_cliq_mentions"):
        values[key] = profile[key]
    values["timezone"] = "Asia/Kolkata"
    profile["people"] = [
        {
            "short": person.get("short") or person["name"].split()[0],
            "name": person["name"],
            "email": person.get("email", ""),
            "account_id": person.get("jira_account_id", ""),
            "cliq_user_id": person.get("cliq_user_id", ""),
            "cliq_chat_id": person.get("cliq_chat_id", ""),
            "role": person["role"],
            "aliases": list(person.get("aliases") or []),
        }
        for person in seed.PEOPLE
    ]
    return context.WorkspaceContext(
        id=base.id, slug=base.slug, name="Acme", timezone="Asia/Kolkata", values=values, profile=profile, role=base.role,
        user_id=base.user_id,
    )


@pytest.fixture
def acme_workspace(workspace_context):
    """Run inside a workspace configured like the migrated Acme workspace (AC/PS, Voice, the Acme roster)."""
    ctx = acme_context(workspace_context)
    with context.use(ctx):
        yield ctx


TEST_LLM = {
    "providers": {"openai": {"label": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1", "project": ""},
                  "anthropic": {"label": "Anthropic", "protocol": "anthropic", "base_url": "https://api.anthropic.com/v1", "project": ""}},
    "provider_keys": {"openai": "sk-test", "anthropic": "sk-ant-test"},
    "routes": {"default": {"provider": "openai", "model": "test-default-model"},
               "docs": {"provider": "anthropic", "model": "claude-test-docs"},
               "marketing": {"provider": "anthropic", "model": "claude-test-marketing"},
               "copilot": {"provider": "openai", "model": ""}, "prototype": {"provider": "openai", "model": ""}},
}


@pytest.fixture
def ai_ready(monkeypatch, workspace_context):
    """A workspace that has set up AI models (models come only from the workspace: nothing defaults in code).
    Also counts AI as connected for pipeline readiness and for runs that build their own context (the CLI)."""
    import copy

    from app.pipelines import registry
    from app.services import workspace

    workspace_context.llm = copy.deepcopy(TEST_LLM)
    real_states = registry.connection_states
    monkeypatch.setattr(registry, "connection_states", lambda db: {**real_states(db), "llm": "connected"})
    monkeypatch.setattr(workspace, "ai_status", lambda: (True, ""))
    return workspace_context.llm


@pytest.fixture
def example_pages(monkeypatch, tmp_path):
    """A workspace that uploaded 4 example pages (Settings → Design system, AC-4640)."""
    from PIL import Image

    from app.services import brand_files

    files = {"reference-brief": []}
    for kind, names in (("reference-brief", ("page-1.png", "page-2.png", "masthead.png", "approved.png")),):
        for name in names:
            path = tmp_path / f"{kind}-{name}"
            Image.new("RGB", (40, 56), (40, 40, 40)).save(path, format="PNG" if name.endswith(".png") else "JPEG")
            files[kind].append((name, path))
    monkeypatch.setattr(brand_files, "reference_paths", lambda kind: list(files.get(kind, [])))
    return files


@pytest.fixture(autouse=True)
def film_voices(monkeypatch):
    """A Brand voices library for film tests (AC-4640 K1: no voice in code): one Cartesia voice per film role.
    Change a role's voice with `film_voices["narrator"].voice_id = ...`; remove one with `del film_voices[role]`."""
    from datetime import datetime
    from types import SimpleNamespace

    from app.services import brand_voices

    stamp = datetime(2026, 11, 1)
    library = {
        "narrator": SimpleNamespace(id=1, provider="cartesia", voice_id="voice-narrator", name="Narrator", language="en", speed=0.98, emotion="", role="narrator", updated_at=stamp, created_at=stamp),
        "example": SimpleNamespace(id=2, provider="cartesia", voice_id="voice-example", name="Example", language="en", speed=1.0, emotion="calm", role="example", updated_at=stamp, created_at=stamp),
        "agent": SimpleNamespace(id=3, provider="cartesia", voice_id="voice-agent", name="Agent", language="en", speed=0.95, emotion="", role="agent", updated_at=stamp, created_at=stamp),
        "customer": SimpleNamespace(id=4, provider="cartesia", voice_id="voice-customer", name="Customer", language="en", speed=1.0, emotion="", role="customer", updated_at=stamp, created_at=stamp),
    }
    monkeypatch.setattr(brand_voices, "_role_row", lambda role: library.get(role))
    return library
