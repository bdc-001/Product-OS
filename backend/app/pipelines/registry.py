"""The pipeline catalog: what each pipeline needs, how it runs, and where its output lives."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app import context
from app.models import PipelineConfig, Repository, Run

REPOSITORY = "repository"
# Pipelines that work on a member's own Jira and Cliq: each run acts for one member (their keys, their
# data). A schedule set by an admin starts one run per member who has connected what it needs.
PERSONAL_PIPELINES = frozenset({"jira-sync", "cliq-sync", "briefing", "roadmap", "fireflies-sync", "calendar-sync"})
# The workspace sync, one component per pipeline (AC-4626, docs/sync-pipeline.md). Each runs on its own schedule
# (Settings → Pipelines → Sync: off, manual only, hourly, daily, weekly) over every tracked repository, and brings
# the repository up to date itself, so no component waits for another. They are also the jobs "Sync everything"
# runs until a workspace changes its list, and they run inside its run.
SYNC_COMPONENTS: tuple[str, ...] = ("codebase", "release-notes", "feature-discovery", "sheet-sync", "market-watch")
# "Sync everything" (pipeline `daily-sync`): it is not scheduled on its own, it runs the workspace's chosen jobs.
SYNC_EVERYTHING = "daily-sync"
SYNC_RUNNERS = frozenset({SYNC_EVERYTHING})
# The jobs a workspace may put in Sync everything, in Loop's fixed run order (people never reorder them). The
# repository jobs run for each tracked repository: code first, because release notes and discovery read the code it
# brings in; discovery reads the Sheet tab before it starts and writes it when it ends, so the separate Sheet job runs
# only when discovery does not. Then the workspace jobs, once: market watch inside the run; any other job starts as
# its own run (its own settings, Off switch and one-run-at-a-time rule), Storage cleanup last because it deletes.
# A new pipeline joins by being added here, in its place.
SYNC_JOBS: tuple[str, ...] = (*SYNC_COMPONENTS, "sales-sync", "storage-cleanup")
SYNC_REPOSITORY_JOBS = frozenset(SYNC_COMPONENTS[:4])
SYNC_INLINE_JOBS = frozenset(SYNC_COMPONENTS)   # run inside the Sync everything run; the others start their own run
SYNC_JOBS_KEY = "sync_jobs"   # the list: {pipeline id: included} in the Sync everything row's settings


@dataclass(frozen=True)
class SettingField:
    key: str
    label: str
    kind: str = "text"  # text | number | bool | select | textarea
    default: Any = ""
    help: str = ""
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pipeline:
    id: str
    name: str
    category: str  # product | marketing | knowledge | system
    description: str
    output: str
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    task: str = ""
    schedule: str = ""
    settings: tuple[SettingField, ...] = ()
    steps: tuple[str, ...] = ()
    icon: str = "bolt"
    interactive: bool = False
    chain: tuple[str, ...] = field(default=())
    # Started once a day by the scheduler's maintenance whenever it is not off (it has no schedule of its own).
    auto_daily: bool = False

    @property
    def runnable(self) -> bool:
        return bool(self.task)


CATALOG: tuple[Pipeline, ...] = (
    Pipeline(
        id="daily-sync",
        name="Sync everything",
        category="system",
        description="Runs the jobs you choose in Settings → Pipelines → Sync, one after the other in a fixed order: code and branches, release notes, feature discovery, the Google Sheet and market watch, then Sales sync and Storage cleanup when you add them (they start as their own runs). Each job also keeps its own schedule. Jira, Cliq and the briefing run per member on their own schedules.",
        output="/releases",
        optional=(REPOSITORY, "google"),
        requires=("llm",),
        task="refresh",
        steps=("codebase", "branches", "fetch", "releases", "marketing", "sheet", "competitors", "sales-sync", "storage-cleanup"),
        icon="sync",
        chain=SYNC_COMPONENTS,
    ),
    Pipeline(
        id="sales-sync",
        name="Sales sync",
        category="sales",
        description="Imports HubSpot deals with the organization's key, then starts each salesperson's Fireflies and Google Calendar syncs. Needs no AI models, so Sales keeps working before AI is set up.",
        output="/sales",
        task="sales-sync",
        schedule="0 8 * * *",
        steps=("hubspot", "fireflies", "calendar"),
        icon="sync",
    ),
    Pipeline(
        id="sales-checks",
        name="Sales interaction checks",
        category="sales",
        description="Checks each prepared, open deal for new meetings, recordings and emails, with its owner's own connections. "
                    "Nothing new keeps the plan; new words from the customer make Loop understand the deal again and plan. "
                    "Off until an admin sets a schedule.",
        output="/sales/tasks",
        requires=("llm",),
        task="sales-checks",
        steps=("checks",),
        icon="sync",
    ),
    Pipeline(
        id="sales-reminders",
        name="Sales team reminders",
        category="sales",
        description="Sends each person on the reminder list their due steps and deals needing attention, at most once a day, "
                    "on working days at the chosen time (Settings → Sales → Reminders). Needs no AI models.",
        output="/settings/sales",
        task="sales-reminders",
        schedule="*/30 * * * *",
        steps=("reminders",),
        icon="bolt",
    ),
    Pipeline(
        id="fireflies-sync",
        name="Fireflies sync",
        category="sales",
        description="Log each salesperson's recent Fireflies meetings on the deal they were about, with their own Fireflies key. The Sales sync starts it for everyone who connected Fireflies.",
        output="/sales",
        requires=("fireflies",),
        task="fireflies-sync",
        steps=("fireflies",),
        icon="sync",
    ),
    Pipeline(
        id="calendar-sync",
        name="Google Calendar sync",
        category="sales",
        description="Log each salesperson's recent meetings with prospects from their own Google Calendar on the deal they were about (calls already logged from Fireflies are not repeated). The Sales sync starts it for everyone who connected Google Calendar.",
        output="/sales",
        requires=("google_calendar",),
        task="calendar-sync",
        steps=("calendar",),
        icon="sync",
    ),
    Pipeline(
        id="jira-sync",
        name="Jira sync",
        category="product",
        description="Pull tickets, epics and changelogs into each member's board, with their own Jira account.",
        output="/jira",
        requires=("jira",),
        task="refresh-jira",
        steps=("jira",),
        icon="jira",
    ),
    Pipeline(
        id="cliq-sync",
        name="Cliq sync",
        category="product",
        description="Read each member's recent Cliq chats (private to them) and link messages to tickets.",
        output="/cliq",
        requires=("cliq",),
        task="refresh-cliq",
        steps=("cliq",),
        icon="chat",
    ),
    Pipeline(
        id="briefing",
        name="Weekly briefing",
        category="product",
        description="Turn each member's tickets and chats into their own prioritised briefing. Members choose Cliq or email delivery in Settings → Your briefing.",
        output="/week",
        requires=("llm", "jira"),
        optional=("cliq", "smtp"),
        task="briefing",
        schedule="0 9 * * 1-5",
        settings=(
            SettingField("ingest", "Ingest Jira and Cliq first", "bool", True),
        ),
        steps=("briefing",),
        icon="briefing",
    ),
    Pipeline(
        id="roadmap",
        name="Roadmap",
        category="product",
        description="Keep each member's quarterly roadmap in step with their Jira epic and ticket statuses.",
        output="/roadmap",
        requires=("llm", "jira"),
        task="refresh-roadmap",
        steps=("roadmap",),
        icon="roadmap",
    ),
    Pipeline(
        id="codebase",
        name="Code and branches",
        category="product",
        description="For each tracked repository: fetch the mirror, pull the product branch, update the code index and list the recent branches. Releases and discovery read what this brings in.",
        output="/codebase",
        requires=("llm", REPOSITORY),
        task="index",
        schedule="0 8 * * *",
        settings=(SettingField("pull", "Fetch from the remote first", "bool", True),),
        steps=("codebase", "branches"),
        icon="code",
    ),
    Pipeline(
        id="release-notes",
        name="Release notes",
        category="product",
        description="For each tracked repository: one release of the product changes merged into the default branch since the previous one (at most one a day when scheduled). Extracts features, captures screenshots and drafts the notes.",
        output="/releases",
        requires=("llm", REPOSITORY),
        optional=("google", "smtp"),
        task="release-detect",
        schedule="15 8 * * *",
        steps=("fetch", "releases"),
        icon="release",
    ),
    Pipeline(
        id="prd",
        name="PRD",
        category="product",
        description="Draft product requirement documents grounded in tickets and the codebase.",
        output="/prd",
        requires=("llm",),
        optional=("jira", REPOSITORY),
        interactive=True,
        icon="doc",
    ),
    Pipeline(
        id="prototypes",
        name="Prototypes",
        category="product",
        description="Chat a clickable prototype into existence on your workspace's UI kit.",
        output="/prototype",
        requires=("llm",),
        interactive=True,
        icon="prototype",
    ),
    Pipeline(
        id="feature-discovery",
        name="Feature discovery",
        category="marketing",
        description="For each tracked repository: read the changes released since the last run and add the sellable, buyer-facing features to Launches and the repository's Google Sheet tab.",
        output="/launches",
        requires=("llm", REPOSITORY),
        optional=("google",),
        task="marketing-discovery",
        schedule="30 8 * * *",
        steps=("marketing",),
        icon="discover",
    ),
    Pipeline(
        id="sheet-sync",
        name="Google Sheet sync",
        category="marketing",
        description="For each tracked repository: bring edits made in its Google Sheet tab into Launches, then write Launches back to the tab. Needs no AI models.",
        output="/launches",
        requires=("google", REPOSITORY),
        task="sheet-sync",
        schedule="45 8 * * *",
        steps=("sheet",),
        icon="sync",
    ),
    Pipeline(
        id="campaigns",
        name="Campaign production",
        category="marketing",
        description="Produce posts, articles, one-pagers and films for each feature you start.",
        output="/launches",
        requires=("llm",),
        optional=("google", "cartesia"),
        task="marketing",
        steps=("marketing",),
        icon="campaign",
    ),
    Pipeline(
        id="launch-films",
        name="Launch films",
        category="marketing",
        description="Rendered product films with narration, built from a campaign.",
        output="/launches",
        requires=("llm", "cartesia"),
        interactive=True,
        icon="film",
    ),
    Pipeline(
        id="avatar-videos",
        name="Avatar videos",
        category="marketing",
        description="Presenter videos from your own photo avatar and cloned voice.",
        output="/avatar",
        requires=("llm", "heygen"),
        optional=("cartesia", "elevenlabs"),
        interactive=True,
        icon="avatar",
    ),
    Pipeline(
        id="market-watch",
        name="Competitor and market watch",
        category="marketing",
        description="Track competitor changelogs, blogs, pricing pages and industry news.",
        output="/competitors",
        requires=("llm",),
        task="competitive_refresh",
        schedule="0 8 * * *",
        steps=("competitive",),
        icon="radar",
    ),
    Pipeline(
        id="storage-cleanup",
        name="Storage cleanup",
        category="system",
        description="Deletes server copies of files that have been in Google Drive for the retention period. Files that never reached Drive are kept.",
        output="/launches",
        optional=("google",),
        task="storage-cleanup",
        settings=(
            SettingField("retention_days", "Delete server copies after (days)", "number", 30, help="Counted from the Drive upload. 0 turns cleanup off."),
            SettingField("dry_run", "Dry run: only list what would be deleted", "bool", False),
        ),
        steps=("campaigns", "artifacts", "release_notes"),
        icon="sync",
        auto_daily=True,
    ),
    Pipeline(
        id="notes",
        name="Notes",
        category="knowledge",
        description="Daily notes and learnings, exportable as PDF.",
        output="/notes",
        interactive=True,
        icon="notes",
    ),
    Pipeline(
        id="library",
        name="Library",
        category="knowledge",
        description="Upload PDFs and documents, then search and annotate them.",
        output="/lms",
        interactive=True,
        icon="library",
    ),
)

BY_ID: dict[str, Pipeline] = {p.id: p for p in CATALOG}
TASK_PIPELINE: dict[str, str] = {p.task: p.id for p in CATALOG if p.task}
CATEGORY_LABELS = {"system": "Automation", "product": "Product", "marketing": "Marketing", "sales": "Sales", "knowledge": "Knowledge"}


def get_pipeline(pipeline_id: str) -> Pipeline:
    pipeline = BY_ID.get(pipeline_id)
    if pipeline is None:
        raise KeyError(pipeline_id)
    return pipeline


def default_settings(pipeline: Pipeline) -> dict:
    return {f.key: f.default for f in pipeline.settings}


def seed_pipeline_configs(db: Session, *, enable_schedules: tuple[str, ...] = ()) -> None:
    existing = {row.pipeline_id for row in db.query(PipelineConfig).all()}
    for pipeline in CATALOG:
        if pipeline.id in existing:
            continue
        db.add(
            PipelineConfig(
                pipeline_id=pipeline.id,
                enabled=True,
                schedule=pipeline.schedule,
                schedule_enabled=pipeline.id in enable_schedules,
                settings=default_settings(pipeline),
            )
        )
    db.flush()


def saved_sync_jobs(row: PipelineConfig | None) -> dict[str, bool]:
    """The Sync everything list saved on its config row ({pipeline id: included}); without one, the five components,
    all included (the list before workspaces could change it). Unknown ids and non-boolean values are ignored."""
    saved = ((row.settings or {}) if row is not None else {}).get(SYNC_JOBS_KEY)
    if not isinstance(saved, dict):
        return {job: True for job in SYNC_COMPONENTS}
    return {job: value for job, value in saved.items() if job in SYNC_JOBS and isinstance(value, bool)}


def sync_everything_row(db: Session) -> PipelineConfig | None:
    return db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == SYNC_EVERYTHING).one_or_none()


def sync_jobs(db: Session, row: PipelineConfig | None = None, *, read: bool = True) -> list[dict]:
    """The workspace's Sync everything list in Loop's run order: [{"id", "included"}] (`row` saves a query when the
    caller has it; `read=False` uses `row` as it is, even when it is None)."""
    saved = saved_sync_jobs(row if row is not None or not read else sync_everything_row(db))
    return [{"id": job, "included": saved[job]} for job in SYNC_JOBS if job in saved]


def sync_everything_out(db: Session, visible: set[str] | None = None) -> dict:
    """The Sync panel's list: the jobs (included or not), the jobs that can still be added, and every sync job in Loop's
    run order (the panel's daily schedules), all limited to the pipelines this workspace shows."""
    visible = {p.id for p in visible_pipelines(db)} if visible is None else visible
    jobs = [job for job in sync_jobs(db) if job["id"] in visible]
    listed = {job["id"] for job in jobs}
    return {"jobs": jobs, "addable": [job for job in SYNC_JOBS if job in visible and job not in listed],
            "order": [job for job in SYNC_JOBS if job in visible]}


def config_for(db: Session, pipeline: Pipeline) -> PipelineConfig:
    row = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == pipeline.id).one_or_none()
    if row is None:
        row = PipelineConfig(pipeline_id=pipeline.id, enabled=True, schedule=pipeline.schedule, schedule_enabled=False, settings=default_settings(pipeline))
        db.add(row)
        db.flush()
    return row


def connection_states(db: Session) -> dict[str, str]:
    """Connected providers: the workspace's shared ones plus the current user's personal ones."""
    from app.connections import store

    states = {
        row.provider: row.status
        for row in store.list_connections(db)
        if row.name == "default" and row.status != "incomplete"
    }
    if db.query(Repository.id).first():
        states[REPOSITORY] = "connected"
    if "llm" in states:
        # A saved AI connection counts only when it can work: a Default model and its provider's key.
        from app.services.workspace import ai_status

        if not ai_status()[0]:
            states.pop("llm")
    return states


# How Settings names each requirement (the "Needs …" chip and the not-ready message).
REQUIREMENT_LABELS = {"llm": "AI models", REPOSITORY: "a repository", "google": "Google Drive", "jira": "Jira", "cliq": "Zoho Cliq",
                      "smtp": "email (SMTP)", "fireflies": "Fireflies", "google_calendar": "Google Calendar", "hubspot": "HubSpot",
                      "cartesia": "Cartesia", "heygen": "HeyGen", "elevenlabs": "ElevenLabs"}


def not_ready_message(missing: list[str]) -> str:
    if missing == ["llm"]:
        from app.services.workspace import ai_status

        return ai_status()[1] or "Set up AI models first."
    names = [REQUIREMENT_LABELS.get(req, req) for req in missing]
    text = "Set up " + ", ".join(names) + " first"
    return text + (" (AI models: Settings → Connections → AI models)." if "llm" in missing else ".")


def readiness(pipeline: Pipeline, states: dict[str, str]) -> dict:
    missing = [req for req in pipeline.requires if req not in states]
    failing = [req for req in pipeline.requires if states.get(req) == "error"]
    optional_missing = [opt for opt in pipeline.optional if opt not in states]
    if missing:
        status = "needs_connection"
    elif failing:
        status = "connection_error"
    else:
        status = "ready"
    return {"status": status, "missing": missing, "failing": failing, "optional_missing": optional_missing}


def _run_brief(run: Run | None) -> dict | None:
    if run is None:
        return None
    return {
        "id": run.id,
        "status": run.status,
        "trigger": run.trigger,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "error": (run.error or "")[:300],
    }


def visible_pipelines(db: Session) -> tuple[Pipeline, ...]:
    """The catalog without the product-management pipelines when the workspace is marketing-only, and without the
    Sales pipelines when its Sales section is off."""
    from app import marketing_mode, sales_mode

    pipelines = CATALOG
    if marketing_mode.is_on(db):
        pipelines = tuple(p for p in pipelines if p.id not in marketing_mode.HIDDEN_PIPELINES)
    if not sales_mode.is_on(db):
        pipelines = tuple(p for p in pipelines if p.category != "sales")
    return pipelines


def catalog(db: Session) -> list[dict]:
    states = connection_states(db)
    configs = {row.pipeline_id: row for row in db.query(PipelineConfig).all()}
    out = []
    uid = getattr(context.current(), "user_id", None)
    shown = visible_pipelines(db)
    visible = {p.id for p in shown}
    # What Sync everything runs here: its included jobs, in run order (Settings → Pipelines → Sync changes them).
    included = [job["id"] for job in sync_jobs(db, configs.get(SYNC_EVERYTHING), read=False) if job["included"] and job["id"] in visible]
    for pipeline in shown:
        query = db.query(Run).filter(Run.pipeline_id == pipeline.id)
        if pipeline.id in PERSONAL_PIPELINES:
            query = query.filter(Run.created_by_user_id == (uid or -1))  # your own latest run
        latest = query.order_by(Run.id.desc()).first() if pipeline.task else None
        ready = readiness(pipeline, states)
        status = ready["status"]
        if latest and latest.status in {"queued", "running"} and status == "ready":
            status = latest.status
        config = configs.get(pipeline.id)
        out.append(
            {
                "id": pipeline.id,
                "name": pipeline.name,
                "category": pipeline.category,
                "category_label": CATEGORY_LABELS[pipeline.category],
                "description": pipeline.description,
                "output": pipeline.output,
                "icon": pipeline.icon,
                "requires": list(pipeline.requires),
                "optional": list(pipeline.optional),
                "runnable": pipeline.runnable,
                "interactive": pipeline.interactive,
                "personal": pipeline.id in PERSONAL_PIPELINES,
                "status": status,
                "readiness": ready,
                "steps": list(pipeline.steps),
                "chain": included if pipeline.id == SYNC_EVERYTHING else list(pipeline.chain),
                "auto_daily": pipeline.auto_daily,
                "settings_schema": [f.__dict__ | {"options": list(f.options)} for f in pipeline.settings],
                "settings": {**default_settings(pipeline), **((config.settings if config else {}) or {})},
                "enabled": bool(config.enabled) if config else True,
                "schedule": (config.schedule if config else pipeline.schedule) or "",
                "default_schedule": pipeline.schedule,
                "schedule_enabled": bool(config.schedule_enabled) if config else False,
                "last_fired_at": config.last_fired_at.isoformat() if config and config.last_fired_at else None,
                "last_run": _run_brief(latest),
            }
        )
    return out


def touch_config(row: PipelineConfig) -> None:
    row.updated_at = datetime.utcnow()


class PipelineNotReady(Exception):
    def __init__(self, message: str, readiness: dict | None = None) -> None:
        super().__init__(message)
        self.readiness = readiness or {}


def personal_kind(task: str) -> str:
    """The run kind of a member's own run: one active run per member, not per workspace."""
    uid = getattr(context.current(), "user_id", None)
    if not uid:
        raise PipelineNotReady("This runs for a signed-in member, with their own Jira and Cliq.")
    return f"{task}:u{uid}"


def start_pipeline(
    db: Session,
    pipeline_id: str,
    *,
    trigger: str = "manual",
    params: dict | None = None,
    started_by: str = "",
    inline: bool = False,
    parent_run_id: int | None = None,
) -> Run:
    """Queue a run for the worker, or with `inline` lease it to this process and start it now. `parent_run_id` links a
    run another run started (Sync everything starts its own-run jobs this way, trigger "chained")."""
    from app.pipelines.tasks import TASKS
    from app.services.jobs import enqueue

    from app import marketing_mode

    pipeline = get_pipeline(pipeline_id)
    from app import sales_mode

    if pipeline.category == "sales" and not sales_mode.is_on(db):
        raise PipelineNotReady(f"{pipeline.name} runs only when the Sales section is on.")
    if marketing_mode.pipeline_hidden(db, pipeline.id):
        raise PipelineNotReady(f"{pipeline.name} is not available in marketing-only mode.")
    if not pipeline.task:
        raise PipelineNotReady(f"{pipeline.name} runs from its page.")
    ready = readiness(pipeline, connection_states(db))
    if ready["status"] == "needs_connection":
        raise PipelineNotReady(not_ready_message(ready["missing"]), ready)
    config = config_for(db, pipeline)
    if not config.enabled:
        raise PipelineNotReady(f"{pipeline.name} is turned off for this workspace.", ready)
    merged = {**default_settings(pipeline), **(config.settings or {}), **(params or {})}
    kind = personal_kind(pipeline.task) if pipeline.id in PERSONAL_PIPELINES else pipeline.task
    work = None
    if inline:
        fn, run_params = TASKS[pipeline.task], {**merged, "trigger": trigger}
        work = lambda session, set_step: fn(session, set_step, run_params)  # noqa: E731
    return enqueue(
        db,
        kind,
        work,
        task=pipeline.task,
        params=merged,
        pipeline_id=pipeline.id,
        trigger=trigger,
        started_by=started_by,
        max_attempts=3 if trigger == "schedule" and not inline else 1,
        parent_run_id=parent_run_id,
    )
