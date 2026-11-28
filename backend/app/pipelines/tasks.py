"""Named tasks a worker can run. Each takes (session, set_step, params) and returns a result dict.

Tasks run inside the run's workspace context, so `settings`, file paths and queries already point
at that workspace.
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy.orm import Session

StepFn = Callable[[str, dict], None]
TaskFn = Callable[[Session, StepFn, dict], Any]

TASKS: dict[str, TaskFn] = {}


def task(name: str) -> Callable[[TaskFn], TaskFn]:
    def register(fn: TaskFn) -> TaskFn:
        TASKS[name] = fn
        return fn

    return register


@task("refresh")
def daily_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.refresh import refresh_platform

    return refresh_platform(db, set_step=set_step)


@task("sales-sync")
def sales_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.refresh import refresh_sales

    return refresh_sales(db, set_step=set_step)


def refresh_section(db: Session, set_step: StepFn, section: str) -> dict:
    from app.services.ingest import ingest_cliq, ingest_jira
    from app.services.time_window import briefing_window

    set_step(section, {"status": "running"})
    start, end = briefing_window().as_naive()
    result: dict = {"ok": True}
    if section == "jira":
        result["jira_count"] = ingest_jira(db, start)
        db.commit()
    elif section == "cliq":
        count, _relevant, error = ingest_cliq(db, start, end)
        db.commit()
        result.update(ok=not bool(error), cliq_count=count, error=error)
    elif section == "roadmap":
        from app.services.roadmap import sync_roadmap_statuses

        sync_roadmap_statuses(db, fetch_missing=True)
    elif section == "codebase":
        from app.services.codebase import git_status, latest_snapshot
        from app.services.profile import load_profile
        from app.services.source_index import build

        snapshot = latest_snapshot(db)
        branch = load_profile().get("data_branch") or (snapshot.branch if snapshot else "") or git_status().get("branch")
        result.update(build(branch))
    elif section == "competitors":
        from app.services.competitive import refresh_all

        news = refresh_all(db, include_ai=False)
        created = int(news.get("created") or 0)
        result.update(ok=True, count=created, created=created)
    else:
        from app.services.pipeline import run_pipeline

        run = run_pipeline(db, trigger="overview", ingest=False)
        result.update(ok=run.status == "completed", error=run.error)
    set_step(section, {**result, "status": "done"})
    return {"ok": result["ok"], "error": result.get("error", ""), "steps": {section: result}}


SECTIONS = ("jira", "cliq", "roadmap", "codebase", "overview", "competitors")
for _section in SECTIONS:
    TASKS[f"refresh-{_section}"] = (lambda name: lambda db, set_step, params: refresh_section(db, set_step, name))(_section)


@task("fireflies-sync")
def fireflies_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    """One member's recent Fireflies meetings, logged on their deals (services/fireflies.py)."""
    from app import context
    from app.services.fireflies import sync_member

    ctx = context.current()
    set_step("fireflies", {"status": "running"})
    result = sync_member(db, int(getattr(ctx, "user_id", 0) or 0), str(getattr(ctx, "user_email", "") or ""))
    set_step("fireflies", {**result, "status": result.get("status") or ("done" if result.get("ok") else "failed")})
    return result


@task("calendar-sync")
def calendar_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    """One member's recent Google Calendar meetings, logged on their deals (services/google_calendar.py)."""
    from app import context
    from app.services.google_calendar import sync_member, wait_for_fireflies

    ctx = context.current()
    user_id = int(getattr(ctx, "user_id", 0) or 0)
    set_step("calendar", {"status": "running"})
    wait_for_fireflies(db, user_id)  # Fireflies first: its calls are not logged twice from the calendar
    result = sync_member(db, user_id, str(getattr(ctx, "user_email", "") or ""))
    set_step("calendar", {**result, "status": result.get("status") or ("done" if result.get("ok") else "failed")})
    return result


@task("sales-recover")
def sales_recover(db: Session, set_step: StepFn, params: dict) -> dict:
    """Refresh one deal's sources from Calendar, Fireflies, Gmail and HubSpot (services/sales_recovery.py)."""
    from app import context
    from app.services.sales_issues import tracked
    from app.services.sales_recovery import recover

    ctx = context.current()
    deal_id, run_id = int(params.get("deal_id") or 0), getattr(ctx, "run_id", None)
    return tracked("sales-recover", deal_id, run_id, lambda: recover(
        db, deal_id, providers=list(params.get("providers") or []) or None, starter_id=getattr(ctx, "user_id", None),
        run_id=run_id, set_step=set_step))


@task("sales-prepare")
def sales_prepare(db: Session, set_step: StepFn, params: dict) -> dict:
    """Prepare one deal: recover its sources, read its evidence, write its understanding (services/sales_prepare.py)."""
    from app import context
    from app.services.sales_prepare import prepare

    ctx = context.current()
    return prepare(db, int(params.get("deal_id") or 0), mode=str(params.get("mode") or "all"),
                   starter_id=getattr(ctx, "user_id", None), run_id=getattr(ctx, "run_id", None), set_step=set_step)


@task("sales-knowledge")
def sales_knowledge_refresh(db: Session, set_step: StepFn, params: dict) -> dict:
    """Read the workspace's product sources from Drive into the Sales knowledge index (services/sales_knowledge.py)."""
    from app.services.sales_knowledge import refresh

    set_step("knowledge", {"status": "running"})
    result = refresh(db, set_step=set_step)
    set_step("knowledge", {**result, "status": result.get("status") or "done"})
    return result


@task("sales-check")
def sales_check(db: Session, set_step: StepFn, params: dict) -> dict:
    """One deal's interaction check (services/sales_check.py)."""
    from app import context
    from app.services.sales_check import check
    from app.services.sales_issues import tracked

    ctx = context.current()
    deal_id, run_id = int(params.get("deal_id") or 0), getattr(ctx, "run_id", None)
    return tracked("sales-check", deal_id, run_id, lambda: check(
        db, deal_id, starter_id=getattr(ctx, "user_id", None), run_id=run_id, set_step=set_step,
        trigger="schedule" if params.get("trigger") == "schedule" else "manual"))


@task("sales-checks")
def sales_checks(db: Session, set_step: StepFn, params: dict) -> dict:
    """The daily interaction checks: one check run per prepared deal, acting for its owner."""
    from app.services.sales_check import schedule_checks

    set_step("checks", {"status": "running"})
    result = schedule_checks(db)
    set_step("checks", {**result, "status": "done"})
    return result


@task("sales-reminders")
def sales_reminders_dispatch(db: Session, set_step: StepFn, params: dict) -> dict:
    """Send the team's due reminders (services/sales_reminders.py); each person at most once a day."""
    from app.services.sales_reminders import dispatch

    set_step("reminders", {"status": "running"})
    result = dispatch(db)
    set_step("reminders", {**result, "status": "done"})
    return result


@task("sales-import")
def sales_import(db: Session, set_step: StepFn, params: dict) -> dict:
    """Pull from HubSpot in the background: chosen deals in batches of 25, then (optionally) Prepare deal for the new
    ones. A HubSpot error on one batch is recorded and the next batch goes on; Stop ends it between batches."""
    from app import context
    from app.services.sales_issues import tracked
    from app.services.sales_sync import import_run

    return tracked("sales-import", None, getattr(context.current(), "run_id", None),
                   lambda: import_run(db, list(params.get("ids") or []), prepare=bool(params.get("prepare")), set_step=set_step))


@task("sales-learning")
def sales_learning(db: Session, set_step: StepFn, params: dict) -> dict:
    """Write, render and file one Improve item's learning note (services/sales_improve.py)."""
    from app.models import SalesImproveItem
    from app.services.sales_improve import ImproveRefused, learning_note

    item = db.get(SalesImproveItem, int(params.get("item_id") or 0))
    if item is None:
        return {"ok": False, "status": "failed", "error": "The item no longer exists."}
    set_step("note", {"status": "running"})
    try:
        asset_id = learning_note(db, item)
    except ImproveRefused as exc:
        db.rollback()
        return {"ok": False, "status": "failed", "error": str(exc)}
    db.commit()
    set_step("note", {"status": "done", "asset_id": asset_id})
    return {"ok": True, "status": "done", "asset_id": asset_id}


@task("sales-extract")
def sales_extract(db: Session, set_step: StepFn, params: dict) -> dict:
    """Read the text of one evidence upload (services/sales_uploads.py)."""
    from app import context
    from app.models import SalesUpload
    from app.services.sales_issues import tracked
    from app.services.sales_uploads import extract

    upload_id = int(params.get("upload_id") or 0)
    upload = db.get(SalesUpload, upload_id) if upload_id else None

    def work() -> dict:
        set_step("extract", {"status": "running"})
        result = extract(db, upload_id)
        set_step("extract", {**result, "status": result.get("status") or ("done" if result.get("ok") else "failed")})
        return result

    return tracked("sales-extract", upload.deal_id if upload else None, getattr(context.current(), "run_id", None), work,
                   category="setup")


@task("briefing")
def briefing(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.pipeline import deliver_standup, email_standup, run_pipeline

    trigger = params.get("trigger") or "manual"
    set_step("briefing", {"status": "running"})
    run = run_pipeline(db, trigger="schedule" if trigger == "schedule" else "manual", ingest=bool(params.get("ingest", True)))
    ok = run.status == "completed"
    delivered: dict | None = None
    emailed: dict | None = None
    if ok and trigger == "schedule":
        # Each member turns their own delivery on or off (Settings → Your briefing).
        from app.services.preferences import get_preferences

        prefs = get_preferences(db)
        if prefs["briefing_cliq"]:
            delivered = deliver_standup(db, email=False)
        if prefs["briefing_email"]:
            emailed = email_standup(db)
    set_step("briefing", {"ok": ok, "status": "done", "run_id": run.id, "delivered": bool(delivered and delivered.get("ok")), "emailed": bool(emailed and emailed.get("ok"))})
    if not ok:
        raise RuntimeError(run.error or f"Briefing ended with status {run.status}")
    return {"ok": True, "run_id": run.id, "delivered": delivered, "emailed": emailed}


@task("index")
def codebase_index(db: Session, set_step: StepFn, params: dict) -> dict:
    """Sync component "Code and branches" (every tracked repository), or one branch of one repository when the
    run asks for it (`branch` / `repository_id`, e.g. a branch index from the Codebase page)."""
    from app.services.codebase import checkout_lock, update_index

    if not (params.get("branch") or params.get("repository_id")):
        from app.services.refresh import sync_code

        return sync_code(db, set_step)
    branch = (params.get("branch") or "").strip() or None
    set_step("index", {"ok": True, "status": "running", "branch": branch or ""})
    with checkout_lock():  # update_index switches and pulls the shared product checkout
        result = update_index(db, pull=bool(params.get("pull", True)), branch=branch)
    set_step("index", {"ok": True, "status": "done", "branch": (result or {}).get("indexed_branch") or branch or ""})
    return {"ok": True, **(result or {})}


@task("source-index")
def source_index(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.source_index import build

    branch = params.get("branch") or ""
    set_step("source", {"status": "running", "branch": branch})
    result = build(branch)
    set_step("source", {"ok": True, "status": "done", "count": result.get("file_count")})
    return {"ok": True, **result}


@task("release-detect")
def release_detect(db: Session, set_step: StepFn, params: dict) -> dict:
    """Sync component "Releases": fetch each tracked repository, then queue its release. Run now releases what
    merged since the last release; scheduled runs make at most one a day."""
    from app.services.refresh import sync_releases

    return sync_releases(db, set_step, trigger=params.get("trigger") or "manual")


@task("sheet-sync")
def sheet_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    """Sync component "Google Sheet sync": each tracked repository's tab, both ways."""
    from app.services.refresh import sync_sheet

    return sync_sheet(db, set_step)


@task("release-job")
def release_job(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.release_worker import run_job

    run_job(int(params["job_id"]), from_stage=params.get("from_stage") or None)
    return {"ok": True, "job_id": params["job_id"]}


@task("release-shots")
def release_shots(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.release_worker import recapture_shots

    recapture_shots(int(params["job_id"]), params.get("checked"))
    return {"ok": True, "job_id": params["job_id"]}


@task("marketing-discovery")
def marketing_discovery(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.marketing_manager import sync_released_features

    return sync_released_features(db, set_step)


@task("launch-text")
def launch_text(db: Session, set_step: StepFn, params: dict) -> dict:
    """The Launches table's short text and product area for launches waiting for it (services/launch_text.py).
    `regenerate_areas` (Settings → Product profile → Regenerate from code) first replaces the product areas."""
    from app.services.launch_text import generate_areas, write_pending

    if params.get("regenerate_areas"):
        set_step("areas", {"ok": True, "status": "running"})
        made = generate_areas(db)
        set_step("areas", {"ok": bool(made.get("ok")), "status": "done" if made.get("ok") else "failed",
                           **({"error": made["error"]} if made.get("error") else {"areas": [a["name"] for a in made.get("areas", [])]})})
        if not made.get("ok"):
            return {"ok": False, "written": 0, "error": made.get("error") or "Product areas could not be generated."}
    return write_pending(db, set_step=set_step)


@task("marketing")
def marketing_production(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.marketing_manager import drain_queue

    return drain_queue(db, set_step)


@task("competitive_refresh")
def competitive_refresh(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services import competitive

    set_step("competitive", {"ok": True, "status": "running"})
    result = competitive.refresh_all(db, include_ai=False)
    created = int(result.get("created") or 0)
    set_step(
        "competitive",
        {
            "ok": True,
            "status": "done",
            "competitors": len(result.get("competitors") or []),
            "market": len(result.get("market") or []),
            "count": created,
            "created": created,
        },
    )
    return result


@task("repo-sync")
def repo_sync(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.models import Repository
    from app.services import repos

    repo = db.get(Repository, int(params.get("repository_id") or 0)) if params.get("repository_id") else repos.current(db)
    if repo is None:
        return {"ok": False, "error": "Add a repository first."}
    set_step("fetch", {"status": "running", "repository": repo.name})
    fetched = repos.fetch(db, repo)
    set_step("fetch", {**{k: v for k, v in fetched.items() if k != "checkout"}, "status": "done"})
    checkout = fetched.get("checkout") or {}
    if checkout:
        set_step("checkout", {**checkout, "status": "done" if checkout.get("ok") else "failed",
                              **({} if checkout.get("ok") else {"error": fetched.get("error") or checkout.get("error") or ""})})
    branches = repos.refresh_branch_cache(db, repo) if repos.git_dir(repo) else []
    set_step("branches", {"ok": True, "status": "done", "count": len(branches)})
    pruned = repos.prune_stale_worktrees(repo)
    indexing: list[str] = []
    if fetched.get("ok") and repos.git_dir(repo):
        # The repository is reachable: index its product branch and the branches kept fresh in Settings.
        from app.services.code_index import refresh_repository

        try:
            indexing = refresh_repository(db, repo, trigger=str(params.get("trigger") or "repo-sync"))
        except Exception:
            import logging

            logging.getLogger(__name__).exception("could not queue code indexes for repository %s", repo.id)
        set_step("indexes", {"ok": True, "status": "done", "queued": indexing})
    return {
        "ok": bool(fetched.get("ok")),
        "error": fetched.get("error") or checkout.get("error") or "",
        "status": fetched.get("status"),
        "remote_blocked": bool(fetched.get("remote_blocked")),
        "branches": len(branches),
        "pruned_worktrees": pruned,
        "indexing": indexing,
    }


@task("code-index")
def code_index(db: Session, set_step: StepFn, params: dict) -> dict:
    """One repository branch's code index for Codebase questions (services/code_index.py)."""
    from app.services.code_index import run_index

    return run_index(db, set_step, params)


@task("source-index-evict")
def source_index_evict(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.models import Repository
    from app.services import repos
    from app.services.source_index import evict

    evicted = {}
    for repo in db.query(Repository).order_by(Repository.id).all():
        with repos.use_repository(repo):
            evicted[repo.name] = evict().get("evicted") or []
    return {"ok": True, "evicted": evicted}


@task("storage-cleanup")
def storage_cleanup(db: Session, set_step: StepFn, params: dict) -> dict:
    from app.services.storage_cleanup import cleanup

    try:
        days = int(params.get("retention_days", 30))
    except (TypeError, ValueError):
        days = 30
    return cleanup(db, retention_days=days, dry_run=bool(params.get("dry_run")), set_step=set_step)
