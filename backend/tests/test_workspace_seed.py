"""`python -m app seed-workspace` (AC-4481): fill an existing workspace with a seed's settings, no secrets."""

import json
import types
import uuid

import pytest

from app import cli, context
from app.connections import store
from app.database import SessionLocal
from app.models import AuditEvent, Person, PipelineConfig, Repository, Workspace
from app.services import workspace_seed
from app.workspaces import create_workspace, in_workspace

GOOGLE = {"drive_root": "drive-root-1", "folder_id": "artifacts-1", "sheet_id": "sheet-1", "domain": "acme.test"}


def _seed(**overrides) -> types.ModuleType:
    seed = types.ModuleType("test_seed")
    seed.PROFILE = {"product_name": "Acme Voice", "company_name": "Acme", "prototype_kit": "sense", "brand": {"pack": "acme"}}
    seed.CONNECTION_DEFAULTS = {"google": dict(GOOGLE), "jira": {"projects": "AC"}, "smtp": {"release_notes_email": "pm@acme.test"}}
    seed.LLM = {
        "providers": {
            "openai": {"label": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1"},
            "anthropic": {"label": "Anthropic", "protocol": "anthropic", "base_url": "https://api.anthropic.com/v1"},
        },
        "routes": {
            "default": {"provider": "openai", "model": "gpt-6-sol"},
            "docs": {"provider": "anthropic", "model": "claude-opus-5-5"},
            "marketing": {"provider": "anthropic", "model": "claude-opus-5-5"},
        },
    }
    seed.REPOSITORY = {"name": "services", "provider": "bitbucket", "remote_url": "https://bitbucket.org/acme/services.git",
                       "mode": "managed", "default_branch": "main", "release_pattern": "release/YYYY-MM-DD",
                       "merge_format": "bitbucket", "path_scopes": ["engage/"], "mainline_path_scopes": ["engage/", "voice/"]}
    seed.PEOPLE = [{"name": "Dana Lee", "short": "Dana", "role": "pm", "email": "dana@acme.test", "aliases": ["dana"]}]
    seed.TIMEZONE = "Asia/Kolkata"
    seed.MARKETING_ONLY = True
    seed.SCHEDULED_PIPELINES = ("daily-sync",)
    seed.PIPELINE_SETTINGS = {"codebase": {"pull": False}}
    for key, value in overrides.items():
        setattr(seed, key, value)
    return seed


@pytest.fixture
def workspace():
    """A brand-new workspace, as the internal console creates it (no settings yet)."""
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            ws = create_workspace(db, "Acme", slug=f"acme-{uuid.uuid4().hex[:8]}")
            return ws.id, ws.slug
        finally:
            db.close()


def _apply(workspace_id: int, seed, **kwargs) -> dict:
    db = SessionLocal()
    try:
        with in_workspace(db, workspace_id):
            return workspace_seed.apply_seed(db, seed, **kwargs)
    finally:
        db.close()


def _read(workspace_id: int, fn):
    db = SessionLocal()
    try:
        with in_workspace(db, workspace_id):
            return fn(db)
    finally:
        db.close()


def _state(db) -> dict:
    ws = store.workspace_row(db)
    google = store.get_connection(db, "google")
    llm = store.get_connection(db, "llm")
    configs = {row.pipeline_id: row for row in db.query(PipelineConfig).all()}
    return {
        "profile": dict(ws.profile), "timezone": ws.timezone, "marketing_only": ws.marketing_only,
        "google": dict(google.config) if google else {}, "google_secrets": store.read_secrets(db, google) if google else {},
        "llm": dict(llm.config) if llm else {}, "llm_secrets": store.read_secrets(db, llm) if llm else {},
        "repos": [(r.name, r.mode, r.remote_url, r.tracked, list(r.mainline_path_scopes or [])) for r in db.query(Repository).all()],
        "scheduled": sorted(pid for pid, row in configs.items() if row.schedule_enabled),
        "codebase_settings": dict(configs["codebase"].settings or {}),
        "people": sorted(p.name for p in db.query(Person).all()),
        "jira": store.get_connection(db, "jira") is not None,
        "audits": db.query(AuditEvent).filter(AuditEvent.action == "workspace.seeded").count(),
    }


def test_seed_fills_a_new_workspace(workspace):
    workspace_id, _ = workspace
    report = _apply(workspace_id, _seed())
    assert report["changed"] is True
    assert report["connections"] == {"google": sorted(GOOGLE)}
    assert any("jira" in item for item in report["skipped"]) and any("smtp" in item for item in report["skipped"])
    state = _read(workspace_id, _state)
    assert state["profile"]["product_name"] == "Acme Voice" and state["profile"]["prototype_kit"] == "sense"
    assert state["marketing_only"] is True and state["timezone"] == "Asia/Kolkata"
    assert state["google"] == GOOGLE and state["google_secrets"] == {}
    assert state["llm"]["routes"]["default"] == {"provider": "openai", "model": "gpt-6-sol"}
    assert state["llm"]["routes"]["marketing"] == {"provider": "anthropic", "model": "claude-opus-5-5"}
    assert state["llm"]["routes"]["docs"] == {"provider": "anthropic", "model": "claude-opus-5-5"}
    assert state["llm"]["providers"]["anthropic"]["protocol"] == "anthropic"
    assert state["repos"] == [("services", "managed", "https://bitbucket.org/acme/services.git", True, ["engage/", "voice/"])]
    # An older seed's "daily-sync" schedules every sync component (AC-4626); "Sync everything" itself has none.
    assert state["scheduled"] == ["codebase", "feature-discovery", "market-watch", "release-notes", "sheet-sync"]
    assert state["codebase_settings"]["pull"] is False
    assert state["people"] == ["Dana Lee"]
    assert state["jira"] is False  # personal connections are never created by a seed
    assert state["audits"] == 1


def test_running_it_again_changes_nothing(workspace):
    workspace_id, _ = workspace
    _apply(workspace_id, _seed())
    before = _read(workspace_id, _state)
    again = _apply(workspace_id, _seed())
    assert again["changed"] is False
    assert _read(workspace_id, _state) == before  # not even a new audit row


def test_secrets_entered_in_settings_are_kept(workspace):
    workspace_id, _ = workspace

    def enter_secrets(db):
        store.save_connection(db, "google", {"service_account_json": '{"type": "service_account"}', "sheet_id": "typed-sheet"})
        store.save_connection(db, "llm", {"providers": {"openai": {"label": "OpenAI", "protocol": "openai",
                                                                   "base_url": "https://api.openai.com/v1", "api_key": "sk-test-1"}},
                                          "routes": {"default": {"provider": "openai", "model": ""}}})

    _read(workspace_id, enter_secrets)
    _apply(workspace_id, _seed())
    state = _read(workspace_id, _state)
    assert state["google_secrets"] == {"service_account_json": '{"type": "service_account"}'}
    assert state["google"]["sheet_id"] == "typed-sheet"  # an admin's value is not replaced
    assert state["google"]["folder_id"] == "artifacts-1"  # empty fields are filled
    assert state["llm_secrets"] == {"provider_keys": {"openai": "sk-test-1"}}
    assert state["llm"]["routes"]["default"]["model"] == "gpt-6-sol"


def test_admin_edits_are_kept_unless_overwrite(workspace):
    workspace_id, _ = workspace
    _apply(workspace_id, _seed())

    def edit(db):
        ws = store.workspace_row(db)
        ws.profile = {**ws.profile, "product_name": "Renamed by admin"}
        row = db.query(PipelineConfig).filter_by(pipeline_id="briefing").one()
        row.schedule_enabled = True
        db.commit()

    _read(workspace_id, edit)
    assert _apply(workspace_id, _seed())["changed"] is False
    assert _read(workspace_id, _state)["profile"]["product_name"] == "Renamed by admin"
    report = _apply(workspace_id, _seed(), overwrite=True)
    assert report["profile"] == ["product_name"] and report["schedules_off"] == ["briefing"]
    state = _read(workspace_id, _state)
    assert state["profile"]["product_name"] == "Acme Voice" and state["scheduled"] == ["codebase", "feature-discovery", "market-watch", "release-notes", "sheet-sync"]


def test_an_existing_repository_is_never_changed(workspace):
    workspace_id, _ = workspace
    _apply(workspace_id, _seed())
    moved = _seed(REPOSITORY={**_seed().REPOSITORY, "remote_url": "https://bitbucket.org/acme/moved.git", "tracked": False})
    report = _apply(workspace_id, moved, overwrite=True)
    assert "repositories" not in report and any("services" in item for item in report["skipped"])
    assert [(r[0], r[2], r[3]) for r in _read(workspace_id, _state)["repos"]] == [
        ("services", "https://bitbucket.org/acme/services.git", True)]


def test_a_seed_adds_each_new_repository_by_name(workspace):
    from app.models import Repository

    workspace_id, _ = workspace
    two = _seed(REPOSITORY=None, REPOSITORIES=[
        {**_seed().REPOSITORY},
        {"name": "Assistant", "remote_url": "https://bitbucket.org/acme/assistant.git", "tracked": False},
    ])
    report = _apply(workspace_id, two)
    assert report["repositories"] == ["add services", "add Assistant (not tracked)"]
    tabs = _read(workspace_id, lambda db: {r.name: (r.tracked, r.sheet_tab_id) for r in db.query(Repository)})
    # The first repository of a new workspace takes the Sheet's existing tab (-1); the next gets its own.
    assert tabs == {"services": (True, -1), "Assistant": (False, None)}
    assert "repositories" not in _apply(workspace_id, two)  # running it again changes nothing


def test_dry_run_writes_nothing(workspace):
    workspace_id, _ = workspace
    before = _read(workspace_id, _state)
    report = _apply(workspace_id, _seed(), dry_run=True)
    assert report["changed"] is True and report["dry_run"] is True and "repositories" in report
    assert _read(workspace_id, _state) == before


@pytest.mark.parametrize("overrides, message", [
    ({"CONNECTION_DEFAULTS": {"google": {"service_account_json": "{}"}}}, "is a secret"),
    ({"CONNECTION_DEFAULTS": {"google": {"no_such_field": "x"}}}, "unknown field"),
    ({"LLM": {"providers": {"openai": {"api_key": "sk-1"}}, "routes": {}}}, "API key"),
    ({"LLM": {"providers": {}, "routes": {"default": {"provider": "openai", "model": "gpt-6-sol"}}}}, "does not define"),
    ({"SCHEDULED_PIPELINES": ("no-such-pipeline",)}, "unknown pipeline"),
    ({"PIPELINE_SETTINGS": {"briefing": {"deliver_to_cliq": False}}}, "unknown setting"),
    ({"PROFILE": {"not_a_profile_key": "x"}}, "unknown key"),
    ({"REPOSITORIES": [{"remote_url": "https://bitbucket.org/acme/x.git"}]}, "display name is required"),
    ({"REPOSITORIES": [{"name": "A", "remote_url": "https://x/a.git"}, {"name": "a", "remote_url": "https://x/b.git"}]}, "listed twice"),
    ({"REPOSITORIES": [{"name": "A", "remote_url": "https://x/a.git", "access_token": "t"}]}, "credential"),
])
def test_bad_seeds_are_refused_before_anything_is_written(workspace, overrides, message):
    workspace_id, _ = workspace
    before = _read(workspace_id, _state)
    with pytest.raises(ValueError, match=message):
        _apply(workspace_id, _seed(**overrides))
    assert _read(workspace_id, _state) == before


def _run_cli(*argv: str) -> int:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(list(argv))
    return int(exit_info.value.code or 0)


def test_cli_seeds_then_reports_unchanged(workspace, tmp_path, capsys):
    _, slug = workspace
    seed_file = tmp_path / "acme_cli_seed.py"
    seed_file.write_text(
        "PROFILE = {'product_name': 'Acme Voice'}\n"
        f"CONNECTION_DEFAULTS = {{'google': {GOOGLE!r}}}\n"
        "SCHEDULED_PIPELINES = ('daily-sync',)\n"
    )
    assert _run_cli("seed-workspace", "--workspace", slug, "--seed", str(seed_file), "--dry-run") == 0
    assert json.loads(capsys.readouterr().out)["status"] == "dry_run"
    assert _run_cli("seed-workspace", "--workspace", slug, "--seed", str(seed_file)) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["status"] == "seeded" and "drive-root-1" not in out  # names only, never values
    assert _run_cli("seed-workspace", "--workspace", slug, "--seed", str(seed_file)) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "unchanged"


def test_cli_needs_an_existing_workspace(capsys, tmp_path):
    (tmp_path / "acme_seed.py").write_text('PROFILE = {"product_name": "Acme"}\n')
    assert _run_cli("seed-workspace", "--workspace", "no-such-workspace", "--seed", str(tmp_path / "acme_seed.py")) == 2
    assert "Create it first" in json.loads(capsys.readouterr().out)["error"]
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            assert db.query(Workspace).filter(Workspace.slug == "no-such-workspace").count() == 0
        finally:
            db.close()


def test_seeded_product_areas_replace_generated_ones_but_not_an_admins(workspace):
    from app.services import launch_text

    workspace_id, _ = workspace
    seeded = [{"name": "Campaigns", "covers": "Creating, scheduling and running outreach to a list of contacts."},
              {"name": "Analytics", "covers": "Dashboards, reports, transcripts and scores of what happened."}]
    generated = [{"name": "Outreach", "covers": "Everything about contacting customers, generated from the code."}]
    _read(workspace_id, lambda db: launch_text.save_areas(db, generated, "generated"))
    report = _apply(workspace_id, _seed(LAUNCH_AREAS=seeded))
    assert report["launch_areas"] == ["Campaigns", "Analytics"]
    assert _read(workspace_id, lambda db: (launch_text.area_names(db), launch_text.areas_source(db))) == \
        (["Campaigns", "Analytics", "Miscellaneous"], "seed")
    assert "launch_areas" not in _apply(workspace_id, _seed(LAUNCH_AREAS=seeded))   # nothing to do the second time
    admin = [{"name": "Voice", "covers": "Everything a caller hears and says, set by an admin."}]
    _read(workspace_id, lambda db: launch_text.save_areas(db, admin, "person"))
    _apply(workspace_id, _seed(LAUNCH_AREAS=seeded))
    assert _read(workspace_id, lambda db: launch_text.area_names(db)) == ["Voice", "Miscellaneous"]


def test_a_seed_brings_its_own_brand_assets_fill_only(workspace, monkeypatch, tmp_path):
    """AC-4640: `ASSETS` copies the seed's own logos, example pages and guides into its workspace, fill-only; a folder
    outside scripts/ is refused."""
    from PIL import Image

    from app.models import BrandFile
    from app.storage import workspace_root

    workspace_id, _ = workspace
    monkeypatch.setattr(workspace_seed, "SCRIPTS_DIR", tmp_path)
    assets = tmp_path / "seed_assets" / "acme"
    (assets / "logos").mkdir(parents=True)
    (assets / "logos" / "logo-dark.svg").write_text("<svg/>")
    (assets / "references" / "brief").mkdir(parents=True)
    Image.new("RGB", (20, 28)).save(assets / "references" / "brief" / "page-1.png")
    (assets / "guides").mkdir()
    (assets / "guides" / "marketing-design.md").write_text("ACME GUIDE")
    (assets / "market-watch.json").write_text(json.dumps({"topics": [{"label": "Payroll", "core": True, "weight": 35, "words": ["payroll"]}],
                                                         "news_region": "GB", "competitors": [{"slug": "gusto", "name": "Gusto"}]}))
    (assets / "voices.json").write_text(json.dumps({"provider": "cartesia", "voices": [{"role": "narrator", "voice_id": "acme-1", "name": "Ada"}]}))
    seed = _seed()
    seed.PROFILE = {k: v for k, v in seed.PROFILE.items() if k != "brand"}
    seed.ASSETS = "seed_assets/acme"
    report = _apply(workspace_id, seed)
    assert set(report["assets"]) == {"logo logo-dark", "reference-brief (1)", "guide marketing-design.md", "market topics (1)",
                                     "competitors (1)", "market watch settings", "brand voices (1)"}

    def state(db):
        rows = sorted((r.kind, r.name) for r in db.query(BrandFile).all())
        root = workspace_root(workspace_id)
        return rows, (root / "brand" / "logo-dark.svg").read_text(), db.get(Workspace, workspace_id).profile.get("collateral_guides")

    rows, logo, guides = _read(workspace_id, state)
    assert rows == [("logo-dark", "logo-dark.svg"), ("reference-brief", "page-1.png")] and logo == "<svg/>"
    assert guides == {"marketing-design.md": "ACME GUIDE"}
    (assets / "guides" / "marketing-design.md").write_text("CHANGED IN THE SEED")
    assert "assets" not in _apply(workspace_id, seed)                                      # fill-only: nothing replaced
    assert _read(workspace_id, state)[2] == {"marketing-design.md": "ACME GUIDE"}
    seed.ASSETS = "../outside"
    with pytest.raises(ValueError, match="not a folder under scripts"):
        _apply(workspace_id, seed)
