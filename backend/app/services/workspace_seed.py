"""Apply a workspace seed (`scripts/<name>_seed.py`) to an existing workspace (AC-4481).

A seed holds a workspace's non-secret configuration: PROFILE, CONNECTION_DEFAULTS, LLM (providers and model
routes), REPOSITORIES (or one REPOSITORY), PEOPLE, TIMEZONE, MARKETING_ONLY, SCHEDULED_PIPELINES,
PIPELINE_SETTINGS, LAUNCH_AREAS (the Launches table's product areas, [{"name", "covers"}] in tie-break order) and
ASSETS (a `seed_assets/<name>` folder of its own brand and market content, AC-4640). Every name except PROFILE is
optional. `python -m app seed-workspace` runs it inside the workspace's context.

Rules:
- It never creates the workspace: internal staff create it from the console (workspace, owner invitation).
- It fills only values that are unset (missing, empty, or still the built-in default), so running it again
  changes nothing and never undoes an admin's edit. `overwrite=True` makes seeded values win.
- It never reads, writes or prints secrets. A seed that contains a secret field is refused. Personal
  connections (Jira, Cliq, SMTP) are skipped: each member connects their own.
- Repositories are added by display name (required, unique). An existing repository is never changed, so
  its Tracked switch stays as an admin set it. A seeded repository is tracked unless it says "tracked": False.
  The first repository of a workspace that has none takes the Google Sheet's existing tab.
- The seed never turns marketing-only mode off.
- The report lists what changed by name only, never values.
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from types import ModuleType
from typing import Any

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"


def load_seed(path: str = "") -> ModuleType:
    """The seed module at `path`, or the only `scripts/*_seed.py` when no path is given."""
    if path:
        seed_path = Path(path).expanduser()
        if not seed_path.is_absolute() and not seed_path.is_file():
            seed_path = SCRIPTS_DIR.parent / seed_path  # `scripts/<name>_seed.py` from any working directory
        seed_path = seed_path.resolve()
        if not seed_path.is_file():
            raise ValueError(f"Seed file not found: {path}")
    else:
        found = sorted(SCRIPTS_DIR.glob("*_seed.py"))
        if len(found) != 1:
            raise ValueError("Pass --seed scripts/<name>_seed.py (found %d seed files)." % len(found))
        seed_path = found[0]
    spec = importlib.util.spec_from_file_location(seed_path.stem, seed_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not isinstance(getattr(module, "PROFILE", None), dict):
        raise ValueError(f"{seed_path.name} has no PROFILE dict.")
    return module


def _unset(current: Any, default: Any) -> bool:
    return current is None or current == "" or current == {} or current == [] or current == default


def seed_repositories(seed: ModuleType) -> list[dict]:
    """The seed's repositories: REPOSITORIES (a list), else the single REPOSITORY of older seeds."""
    listed = getattr(seed, "REPOSITORIES", None)
    if listed is None:
        one = getattr(seed, "REPOSITORY", None) or {}
        listed = [one] if one else []
    return [dict(item) for item in listed]


def _validate(seed: ModuleType) -> None:
    """Refuse seeds that name unknown things or carry a secret, before anything is written."""
    from app.connections.registry import get_provider
    from app.connections.store import LLM_ROUTE_KEYS, is_personal
    from app.pipelines.registry import get_pipeline

    for provider_id, values in (getattr(seed, "CONNECTION_DEFAULTS", None) or {}).items():
        if is_personal(provider_id):
            continue  # skipped when applied (each member connects their own); the legacy migration reads them
        try:
            provider = get_provider(provider_id)
        except KeyError:
            raise ValueError(f"CONNECTION_DEFAULTS: unknown connection {provider_id!r}.") from None
        fields = {spec.key: spec for spec in provider.fields}
        for key in values:
            if key not in fields:
                raise ValueError(f"CONNECTION_DEFAULTS[{provider_id!r}]: unknown field {key!r}.")
            if fields[key].secret:
                raise ValueError(f"CONNECTION_DEFAULTS[{provider_id!r}][{key!r}] is a secret. Enter it in Settings, not in a seed.")
    llm = getattr(seed, "LLM", None) or {}
    providers = llm.get("providers") or {}
    for pid, meta in providers.items():
        if any(k in meta for k in ("api_key", "provider_keys", "key")):
            raise ValueError(f"LLM provider {pid!r} has an API key. Enter keys in Settings, not in a seed.")
    for route, item in (llm.get("routes") or {}).items():
        if route not in LLM_ROUTE_KEYS:
            raise ValueError(f"LLM route {route!r} is not one of {', '.join(LLM_ROUTE_KEYS)}.")
        if item.get("provider") not in providers:
            raise ValueError(f"LLM route {route!r} uses provider {item.get('provider')!r}, which LLM['providers'] does not define.")
        if not str(item.get("model") or "").strip():
            raise ValueError(f"LLM route {route!r} has no model.")
    from app.services.repos import check_name

    names: set[str] = set()
    for item in seed_repositories(seed):
        try:
            name = check_name(item.get("name") or "")
        except ValueError as exc:
            raise ValueError(f"REPOSITORIES: {exc}") from None
        if name.casefold() in names:
            raise ValueError(f"REPOSITORIES: {name!r} is listed twice. Display names must be unique.")
        names.add(name.casefold())
        if not (item.get("remote_url") or item.get("local_path")):
            raise ValueError(f"REPOSITORIES[{name!r}] needs a remote_url (or a local_path).")
        if any(key in item for key in ("token", "access_token", "ssh_private_key", "password")):
            raise ValueError(f"REPOSITORIES[{name!r}] has a credential. Link it in Settings → Repositories, not in a seed.")
    for pipeline_id in getattr(seed, "SCHEDULED_PIPELINES", ()) or ():
        try:
            get_pipeline(pipeline_id)
        except KeyError:
            raise ValueError(f"SCHEDULED_PIPELINES: unknown pipeline {pipeline_id!r}.") from None
    for pipeline_id, values in (getattr(seed, "PIPELINE_SETTINGS", None) or {}).items():
        try:
            pipeline = get_pipeline(pipeline_id)
        except KeyError:
            raise ValueError(f"PIPELINE_SETTINGS: unknown pipeline {pipeline_id!r}.") from None
        known = {field.key for field in pipeline.settings}
        for key in values:
            if key not in known:
                raise ValueError(f"PIPELINE_SETTINGS[{pipeline_id!r}]: unknown setting {key!r}.")


def _scheduled(seed: ModuleType) -> tuple[str, ...]:
    """The seed's scheduled pipelines. "daily-sync" (older seeds) means every sync component: "Sync everything" has
    no schedule of its own since each component got one (AC-4626)."""
    from app.pipelines.registry import SYNC_COMPONENTS, SYNC_RUNNERS

    out: list[str] = []
    for pipeline_id in getattr(seed, "SCHEDULED_PIPELINES", ()) or ():
        out.extend(SYNC_COMPONENTS if pipeline_id in SYNC_RUNNERS else (pipeline_id,))
    return tuple(dict.fromkeys(out))


def apply_seed(db: Session, seed: ModuleType, *, overwrite: bool = False, dry_run: bool = False, actor: str = "seed") -> dict:
    """Apply `seed` to the active workspace. Returns what changed (names only); `dry_run` writes nothing."""
    from app.connections import store
    from app.models import Person, PipelineConfig, Repository
    from app.pipelines.registry import CATALOG, default_settings, get_pipeline, seed_pipeline_configs
    from app.services.repos import save_repository
    from app.workspaces import PROFILE_DEFAULTS

    _validate(seed)
    ws = store.workspace_row(db)
    report: dict[str, Any] = {"workspace": ws.slug, "dry_run": dry_run, "overwrite": overwrite}

    # Workspace: profile, timezone, marketing-only mode.
    profile = {**PROFILE_DEFAULTS, **(ws.profile or {})}
    profile_keys = []
    for key, value in seed.PROFILE.items():
        if key not in PROFILE_DEFAULTS:
            raise ValueError(f"PROFILE: unknown key {key!r}.")
        if profile.get(key) != value and (overwrite or _unset(profile.get(key), PROFILE_DEFAULTS[key])):
            profile[key] = value
            profile_keys.append(key)
    timezone = str(getattr(seed, "TIMEZONE", "") or "").strip()
    # UTC is the built-in default of a new workspace, so it counts as unset.
    set_timezone = bool(timezone) and timezone != ws.timezone and (overwrite or (ws.timezone or "UTC") == "UTC")
    set_marketing_only = bool(getattr(seed, "MARKETING_ONLY", False)) and not ws.marketing_only
    if profile_keys:
        report["profile"] = profile_keys
    if set_timezone:
        report["timezone"] = timezone
    if set_marketing_only:
        report["marketing_only"] = True

    # Workspace connections: only non-secret fields, never personal providers.
    connections: dict[str, dict] = {}
    for provider_id, values in (getattr(seed, "CONNECTION_DEFAULTS", None) or {}).items():
        if store.is_personal(provider_id):
            report.setdefault("skipped", []).append(f"{provider_id} (personal: each member connects their own)")
            continue
        row = store.get_connection(db, provider_id)
        current = dict(row.config or {}) if row is not None else {}
        todo = {k: v for k, v in values.items() if current.get(k) != v and (overwrite or _unset(current.get(k), None))}
        if todo:
            connections[provider_id] = todo
    if connections:
        report["connections"] = {pid: sorted(todo) for pid, todo in connections.items()}

    # AI models: merge providers and routes into the saved ones. Saved keys stay with their provider.
    llm_update = None
    llm = getattr(seed, "LLM", None) or {}
    if llm:
        row = store.get_connection(db, "llm")
        current = dict(row.config or {}) if row is not None else {}
        providers = {pid: dict(meta) for pid, meta in (current.get("providers") or {}).items()}
        routes = {key: dict(item) for key, item in (current.get("routes") or {}).items()}
        changed = []
        for pid, meta in (llm.get("providers") or {}).items():
            wanted = {"label": meta.get("label") or pid, "protocol": meta.get("protocol") or "openai",
                      "base_url": str(meta.get("base_url") or "").rstrip("/"), "project": meta.get("project") or ""}
            if pid not in providers or (overwrite and providers[pid] != wanted):
                providers[pid] = wanted
                changed.append(f"provider:{pid}")
        for key, item in (llm.get("routes") or {}).items():
            wanted = {"provider": item["provider"], "model": str(item["model"]).strip()}
            have = routes.get(key) or {}
            if have != wanted and (overwrite or not str(have.get("model") or "").strip()):
                routes[key] = wanted
                changed.append(f"route:{key}")
        if changed:
            llm_update = {"providers": providers, "routes": routes}
            report["llm"] = changed

    # Repositories: added by display name; an existing one is never changed.
    have_names = {name.casefold() for (name,) in db.query(Repository.name).all()}
    first_repository = not have_names
    add_repositories = [item for item in seed_repositories(seed) if str(item["name"]).strip().casefold() not in have_names]
    kept = [item["name"] for item in seed_repositories(seed) if item not in add_repositories]
    if add_repositories:
        report["repositories"] = [f"add {item['name']}" + ("" if item.get("tracked", True) else " (not tracked)")
                                  for item in add_repositories]
    if kept:
        report.setdefault("skipped", []).append(f"repositories {', '.join(kept)} (already in the workspace; never changed)")

    # Pipelines: schedules and settings.
    configs = {row.pipeline_id: row for row in db.query(PipelineConfig).all()}
    scheduled = _scheduled(seed)
    schedule_on = [p.id for p in CATALOG if p.id in scheduled and not getattr(configs.get(p.id), "schedule_enabled", False)]
    schedule_off = [p.id for p in CATALOG if overwrite and p.id not in scheduled and getattr(configs.get(p.id), "schedule_enabled", False)]
    settings_todo: dict[str, dict] = {}
    for pipeline_id, values in (getattr(seed, "PIPELINE_SETTINGS", None) or {}).items():
        defaults = default_settings(get_pipeline(pipeline_id))
        have = {**defaults, **((configs[pipeline_id].settings or {}) if pipeline_id in configs else {})}
        todo = {k: v for k, v in values.items() if have.get(k) != v and (overwrite or _unset(have.get(k), defaults.get(k)))}
        if todo:
            settings_todo[pipeline_id] = todo
    if schedule_on:
        report["schedules_on"] = schedule_on
    if schedule_off:
        report["schedules_off"] = schedule_off
    if settings_todo:
        report["pipeline_settings"] = {pid: sorted(todo) for pid, todo in settings_todo.items()}

    # Product areas: ones the agent generated are a stand-in until a seed or an admin sets them, so a seed replaces
    # them; an admin's or an earlier seed's list is kept (unless overwrite).
    from app.services import launch_text

    seed_areas = launch_text._clean_areas(getattr(seed, "LAUNCH_AREAS", None) or [])
    current_areas = [{"name": r["name"], "covers": r["covers"]} for r in launch_text.areas(db) if r["name"] != launch_text.FALLBACK_AREA]
    if seed_areas and seed_areas != current_areas and (overwrite or launch_text.areas_source(db) in ("", "generated")):
        report["launch_areas"] = [a["name"] for a in seed_areas]

    # People (the team roster): added by name, never changed.
    columns = set(Person.__table__.columns.keys()) - {"id", "workspace_id", "created_at"}
    known = {name for (name,) in db.query(Person.name).all()}
    people = [p for p in (getattr(seed, "PEOPLE", None) or []) if p.get("name") and p["name"] not in known]
    if people:
        report["people"] = [p["name"] for p in people]

    changes = [key for key in ("profile", "timezone", "marketing_only", "connections", "llm", "repositories",
                               "schedules_on", "schedules_off", "pipeline_settings", "people", "launch_areas") if key in report]
    report["changed"] = bool(changes)
    if dry_run or not changes:
        db.rollback()
        if not dry_run:
            _apply_assets(db, seed, report)
        return report

    # Write. Connections and the repository commit on their own; a failure part-way is safe to re-run.
    for provider_id, todo in connections.items():
        store.save_connection(db, provider_id, todo, actor=actor)
    if llm_update is not None:
        store.save_connection(db, "llm", llm_update, actor=actor)
    for index, item in enumerate(add_repositories):
        row = save_repository(db, {**item, "tracked": item.get("tracked", True)})
        if first_repository and index == 0:
            row.sheet_tab_id = -1  # the workspace's first repository takes the Sheet's existing tab
            db.commit()
    if "launch_areas" in report:
        launch_text.save_areas(db, seed_areas, "seed")  # commits
    ws = store.workspace_row(db)
    if profile_keys:
        profile.pop("people", None)
        ws.profile = profile
    if set_timezone:
        ws.timezone = timezone
        db.query(PipelineConfig).filter(PipelineConfig.workspace_id == ws.id).update(
            {PipelineConfig.next_fire_at: None}, synchronize_session=False)
    if set_marketing_only:
        ws.marketing_only = True
    seed_pipeline_configs(db)  # rows for pipelines added to the catalog since the workspace was created
    for row in db.query(PipelineConfig).all():
        if row.pipeline_id in schedule_on:
            row.schedule_enabled = True
        elif row.pipeline_id in schedule_off:
            row.schedule_enabled = False
        if row.pipeline_id in settings_todo:
            row.settings = {**default_settings(get_pipeline(row.pipeline_id)), **(row.settings or {}), **settings_todo[row.pipeline_id]}
    for person in people:
        db.add(Person(**{k: v for k, v in person.items() if k in columns}))
    db.add(ws)
    store.bump_version(db, ws.id)
    store.audit(db, "workspace.seeded", ws.slug, {"changed": {k: report[k] for k in changes}}, actor)
    db.commit()
    log.info("Seeded workspace %s: %s", ws.slug, ", ".join(changes))
    _apply_assets(db, seed, report)
    return report


def _apply_assets(db: Session, seed: ModuleType, report: dict) -> None:
    """`ASSETS` (a folder under scripts/, e.g. seed_assets/<name>): the workspace's own logos, example pages, guides, example content and
    pronunciation, copied in fill-only (services/workspace_assets.py)."""
    from app.connections import store
    from app.services.workspace_assets import apply_assets
    from app.storage import workspace_root

    name = str(getattr(seed, "ASSETS", "") or "").strip()
    if not name:
        return
    folder = (SCRIPTS_DIR / name).resolve()
    if SCRIPTS_DIR.resolve() not in folder.parents or not folder.is_dir():
        raise ValueError(f"ASSETS: {name!r} is not a folder under scripts/.")
    ws = store.workspace_row(db)
    done = apply_assets(db.connection(), ws.id, folder, workspace_root(ws.id))
    db.commit()
    if done:
        report["assets"] = done
        report["changed"] = True
