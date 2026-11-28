"""The workspace sync (docs/sync-pipeline.md). Five components, each its own pipeline with its own schedule:
code and branches, releases, feature discovery, the Google Sheet and market watch. Each runs over every tracked
repository and brings the repository up to date itself. "Sync everything" (pipeline `daily-sync`) runs the jobs the
workspace chose (registry.SYNC_JOBS: the components, plus Sales sync and Storage cleanup) in Loop's fixed order:
the components inside its run, the others as their own runs. Members' Jira and Cliq sync separately, with their own
keys."""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.services.codebase import (
    checkout_lock,
    codebase_root,
    latest_snapshot,
    list_recent_branches,
    update_index,
)

from app.errors import describe_error

log = logging.getLogger(__name__)
StepFn = Callable[[str, dict], None]
# Shown as skipped in every daily sync: they run per member (see refresh_platform).
PERSONAL_STEPS = ("jira", "cliq", "roadmap")


def _step(ok: bool | None = None, **extra) -> dict:
    payload = dict(extra)
    if ok is not None:
        payload["ok"] = ok
    return payload


def _product_branch(db) -> str:
    """The branch the daily sync keeps indexed: the current repository's product branch.

    Never "whatever was indexed last": a release job indexes `release/X`, and following that would
    keep the workspace on an old release branch for good. A bare local checkout without a repository
    row keeps its current branch.
    """
    from app.services import repos

    repo = repos.current(db)
    if repo is not None:
        return repos.product_branch(repo)
    snap = latest_snapshot(db)
    return (snap.branch or "").strip() if snap else ""


REPOSITORY_STEPS = ("codebase", "branches", "releases", "marketing")


OFF = "Off in Settings → Pipelines → Sync."
NOT_INCLUDED = "Not included in Sync everything (Settings → Pipelines → Sync)."
SALES_OFF = "The Sales section is off for this workspace."


def sync_plan(db: Session) -> dict[str, str]:
    """What "Sync everything" runs now, in run order: {job: ""} for a job it runs, {job: reason} for one it skips.
    A job runs when it is in the workspace's list, Included, not Off (its own switch) and shown in this workspace.
    The five components are always listed (a removed one shows as not included); another job only when it is in the
    list. Read from the database when the run starts, never from the run's params."""
    from app.models import PipelineConfig
    from app.pipelines.registry import SYNC_COMPONENTS, SYNC_EVERYTHING, SYNC_JOBS, get_pipeline, sync_jobs, visible_pipelines

    rows = {row.pipeline_id: row for row in db.query(PipelineConfig).filter(
        PipelineConfig.pipeline_id.in_((*SYNC_JOBS, SYNC_EVERYTHING))).all()}
    listed = {job["id"]: job["included"] for job in sync_jobs(db, rows.get(SYNC_EVERYTHING), read=False)}
    visible = {p.id for p in visible_pipelines(db)}
    plan: dict[str, str] = {}
    for job in SYNC_JOBS:
        if job not in listed and job not in SYNC_COMPONENTS:
            continue
        if not listed.get(job):
            plan[job] = NOT_INCLUDED
        elif job in rows and not rows[job].enabled:
            plan[job] = OFF
        elif job not in visible:
            plan[job] = SALES_OFF if get_pipeline(job).category == "sales" else "Not available in this workspace."
        else:
            plan[job] = ""
    return plan


def components_on(db: Session) -> set[str]:
    """The jobs Sync everything runs now (see `sync_plan`)."""
    return {job for job, reason in sync_plan(db).items() if not reason}


def _repository_pass(db: Session, repo, emit: Callable[[dict], None], *, seed: bool = False, on: set[str] | None = None,
                     plan: dict[str, str] | None = None) -> dict:
    """"Sync everything" for one repository (inside `repos.use_repository`): code and branches, its daily release,
    and its feature discovery with its Sheet tab, each only when that job runs (`plan`, else the jobs in `on`, else
    all). Each step is reported; none stops the next."""
    from app.pipelines.registry import SYNC_COMPONENTS

    if plan is not None:
        on = {job for job, reason in plan.items() if not reason}
    on = set(SYNC_COMPONENTS) if on is None else on

    def why(job: str) -> str:
        return (plan or {}).get(job) or OFF

    steps: dict[str, dict] = {}

    def step(name: str, payload: dict) -> None:
        steps[name] = payload
        emit(steps)

    if "codebase" in on:
        _code_steps(db, repo, step)
    else:
        step("codebase", _step(status="skipped", reason=why("codebase")))
        step("branches", _step(status="skipped", reason=why("codebase")))
        if on & {"release-notes", "feature-discovery"}:
            # Release notes and discovery read the code that Code and branches brings in: without it, they fetch first
            # (as their own runs do), so they never work on an old copy.
            step("fetch", _fetch_step())

    if "release-notes" in on:
        step("releases", _step(status="running"))
        try:
            from app.services.release_worker import detect_and_enqueue

            queued = detect_and_enqueue(db, triggered_by="refresh", repository=repo)  # today's release, once a day
            step("releases", _step(True, count=len(queued)))
        except Exception as exc:
            db.rollback()
            log.exception("release detect failed")
            step("releases", _step(False, error=describe_error(exc)))
    else:
        step("releases", _step(status="skipped", reason=why("release-notes")))

    if "feature-discovery" in on:
        # Discovery syncs its own Sheet tab around it (pull first, push after, never after a failed read).
        step("marketing", _step(status="running"))
        try:
            from app.services.marketing_manager import refresh_marketing_repository

            step("marketing", refresh_marketing_repository(db, seed=seed))
        except Exception as exc:
            db.rollback()
            log.exception("marketing release assessment failed")
            step("marketing", _step(False, error=f"Marketing step failed: {describe_error(exc)}. Saved work is kept "
                                                 "and it is retried on the next run."))
    elif "sheet-sync" in on:
        try:
            step("sheet", sheet_pass(db))
        except Exception as exc:
            db.rollback()
            log.exception("Google Sheet sync failed")
            step("sheet", _step(False, error=describe_error(exc)))
    else:
        step("marketing", _step(status="skipped", reason=why("feature-discovery")))
    return steps


def _code_steps(db: Session, repo, step: Callable[[str, dict], None]) -> None:
    """Code and branches for the current repository: clone when it was never synced, pull and index its product
    branch, then fetch and list its branches."""
    step("codebase", _step(status="running"))
    try:
        root = codebase_root()
        branch = _product_branch(db)
        if not root.is_dir() and repo is not None and repo.last_fetch_status != "checkout_failed":
            # Never synced yet (added by a seed, or its first sync did not run): clone it now, as Settings would.
            from app.services import repos

            repos.fetch(db, repo)
            root = codebase_root()
        if not root.is_dir():
            why = (repo.last_fetch_error or "") if repo is not None and repo.last_fetch_status == "checkout_failed" else ""
            step("codebase", _step(False, error=why or f"The product checkout does not exist yet: {root}. Sync the repository."))
        else:
            with checkout_lock():
                status = update_index(db, pull=True, branch=branch or None)
            pull_error = (status or {}).get("pull_error") or (status or {}).get("error") or ""
            step("codebase", _step(
                True,
                branch=(status or {}).get("indexed_branch") or (status or {}).get("branch") or branch,
                pulled=bool((status or {}).get("pulled")),
                already_up_to_date=bool((status or {}).get("already_up_to_date")),
                stashed=bool((status or {}).get("stashed")),
                error=pull_error,
                remote_blocked=bool((status or {}).get("remote_blocked")),
                clone_alert=(status or {}).get("clone_alert") or "",
            ))
    except Exception as exc:
        db.rollback()  # a failed step never leaves the session unusable for the next one
        step("codebase", _step(False, error=describe_error(exc)))

    step("branches", _step(status="running"))
    try:
        listed = list_recent_branches(fetch=True)
        error = listed.get("error") or ""
        step("branches", _step(not bool(error) or bool(listed.get("branches")), count=len(listed.get("branches") or []),
                               error=error, remote_blocked=bool(listed.get("remote_blocked"))))
    except Exception as exc:
        db.rollback()
        step("branches", _step(False, error=describe_error(exc)))


def sheet_pass(db: Session) -> dict:
    """The Google Sheet for the current repository: take in edits made in its tab, then write Launches back.
    Never writes after a failed read (the tab's newer edits would be lost)."""
    from app.services import gsheets

    incoming = gsheets.pull_into(db)
    if incoming.get("skipped"):
        return _step(True, status="skipped", reason="No Google Sheet is set up (Settings → Connections → Google).")
    if not incoming.get("ok"):
        return _step(False, error=incoming.get("error") or "The Google Sheet could not be read.", pull=incoming)
    outgoing = gsheets.push_from(db)
    return _step(bool(outgoing.get("ok", True)), error=outgoing.get("error") or "", added=incoming.get("added", 0),
                 updated=incoming.get("updated", 0), written=outgoing.get("count", 0), url=incoming.get("url") or "")


def _each_repository(db: Session, set_step: StepFn | None, work: Callable[[object, Callable[[str, dict], None]], None]) -> dict:
    """Run one component for each tracked repository (inside `repos.use_repository`); each repository gets its
    own outcome and one failure never stops the others."""
    from app.services import repos

    steps: dict[str, dict] = {}

    def emit(name: str, payload: dict) -> None:
        steps[name] = payload
        if set_step:
            try:
                set_step(name, payload)
            except Exception:
                log.exception("job step update failed")

    targets = repos.work_targets(db)
    if not targets:
        emit("repositories", _step(status="skipped", reason="No repository is tracked. Turn one on in Settings → Repositories."))
    for repo in targets:
        rid = getattr(repo, "id", 0) or 0
        name = getattr(repo, "name", "") or "Local checkout"
        key = f"repository:{rid}"
        parts: dict[str, dict] = {}

        def step(part: str, payload: dict, key=key, rid=rid, name=name, parts=parts) -> None:
            parts[part] = payload
            emit(key, {"kind": "repository", "repository_id": rid or None, "repository": name, "status": "running", "steps": dict(parts)})

        with repos.use_repository(repo):
            try:
                work(repo, step)
            except Exception as exc:
                db.rollback()
                log.exception("sync component failed for repository %s", name)
                parts["error"] = _step(False, error=describe_error(exc))
        emit(key, {"kind": "repository", "repository_id": rid or None, "repository": name, "steps": parts, **repository_outcome(parts)})
    return summarize_steps(steps)


def sync_code(db: Session, set_step: StepFn | None = None) -> dict:
    """Component "Code and branches": every tracked repository's checkout, code index and branch list."""
    return _each_repository(db, set_step, lambda repo, step: _code_steps(db, repo, step))


def sync_releases(db: Session, set_step: StepFn | None = None, *, trigger: str = "schedule") -> dict:
    """Component "Releases": fetch each tracked repository, then queue its release (once a day when scheduled; a
    manual run releases whatever merged since the last one)."""
    from app.services.release_worker import detect_and_enqueue

    queued: list[dict] = []

    def work(repo, step) -> None:
        step("fetch", _fetch_step())
        jobs = detect_and_enqueue(db, triggered_by=trigger, force=trigger == "manual", repository=repo)
        queued.extend(jobs)
        step("releases", _step(True, count=len(jobs)))

    result = _each_repository(db, set_step, work)
    message = "" if queued else ("No product changes since the last release." if trigger == "manual"
                                 else "Today's release already exists, or nothing merged since the last one.")
    return {**result, "queued": len(queued), "jobs": queued, "message": message}


def sync_sheet(db: Session, set_step: StepFn | None = None) -> dict:
    """Component "Google Sheet sync": each tracked repository's tab, both ways."""
    return _each_repository(db, set_step, lambda repo, step: step("sheet", sheet_pass(db)))


def _fetch_step() -> dict:
    """Fetch the current repository's remote branches (a component never waits for "Code and branches")."""
    try:
        listed = list_recent_branches(fetch=True)
    except Exception as exc:
        log.exception("repository fetch failed")
        return _step(False, error=describe_error(exc))
    error = listed.get("error") or ""
    # A blocked remote keeps the local history: report it, but the component still runs on what it has.
    return _step(True, fetched=bool(listed.get("fetched")), remote_blocked=bool(listed.get("remote_blocked")), note=error)


def refresh_platform(db: Session, set_step: StepFn | None = None) -> dict:
    """"Sync everything": the workspace's chosen jobs in Loop's order (`sync_plan`). The repository jobs run for each
    tracked repository on its own (passed, passed with warnings or failed); then the workspace jobs once: market
    watch inside this run, any other job started as its own run. One failed job never stops the next."""
    from app.pipelines.registry import SYNC_JOBS, SYNC_REPOSITORY_JOBS
    from app.services import repos

    steps: dict[str, dict] = {}

    def emit(name: str, payload: dict) -> None:
        steps[name] = payload
        if set_step:
            try:
                set_step(name, payload)
            except Exception:
                log.exception("job step update failed")

    # Jira, Cliq and the roadmap are each member's own (their keys, their data): they run per member on
    # the Jira sync / Cliq sync / Weekly briefing schedules, never in this workspace job. They are listed
    # as skipped so the run shows why, and they never decide the outcome (summarize_steps).
    from app import marketing_mode

    reason = ("Marketing-only mode: product-management sources are off." if marketing_mode.is_on(db)
              else "Runs per member on its own schedule, not in the daily sync.")
    for name in PERSONAL_STEPS:
        emit(name, _step(status="skipped", reason=reason))

    plan = sync_plan(db)
    on = {job for job, reason in plan.items() if not reason}
    repository_jobs = on & SYNC_REPOSITORY_JOBS
    targets = repos.work_targets(db) if repository_jobs else []
    if not targets:
        emit("repositories", _step(status="skipped", reason="No repository is tracked. Turn one on in Settings → Repositories."
                                   if repository_jobs else _none_reason(plan, SYNC_REPOSITORY_JOBS)))
    for index, repo in enumerate(targets):
        rid = getattr(repo, "id", 0) or 0
        name = getattr(repo, "name", "") or "Local checkout"
        key = f"repository:{rid}"

        def progress(parts: dict, key=key, rid=rid, name=name) -> None:
            emit(key, {"kind": "repository", "repository_id": rid or None, "repository": name, "status": "running", "steps": dict(parts)})

        with repos.use_repository(repo):
            # The legacy mastersheet CSV import runs once, for the first repository.
            parts = _repository_pass(db, repo, progress, seed=index == 0, plan=plan)
        outcome = repository_outcome(parts)
        emit(key, {"kind": "repository", "repository_id": rid or None, "repository": name, "steps": parts, **outcome})

    # Then the workspace jobs, once each, in Loop's order: inside this run when they have a runner here, else as their
    # own run (registry.SYNC_INLINE_JOBS names the ones that run inside).
    for job in SYNC_JOBS:
        if job in SYNC_REPOSITORY_JOBS or job not in plan:
            continue
        if plan[job]:
            emit(WORKSPACE_STEPS.get(job, job), _step(status="skipped", reason=plan[job]))
        elif job in INLINE_RUNNERS:
            INLINE_RUNNERS[job](db, emit)
        else:
            _start_own_run(job, emit)

    return {**summarize_steps(steps), "sync_jobs": [job for job in SYNC_JOBS if job in on]}


# The step name a workspace job reports in the Sync everything run (market watch keeps its old name).
WORKSPACE_STEPS = {"market-watch": "competitors"}


def _none_reason(plan: dict[str, str], jobs) -> str:
    """Why none of `jobs` runs: "not included" when that is true of all of them, else Off."""
    reasons = {plan.get(job) for job in jobs}
    return NOT_INCLUDED if reasons == {NOT_INCLUDED} else OFF


def _market_watch(db: Session, emit: StepFn) -> None:
    """Market watch inside the Sync everything run: news for every competitor (no AI)."""
    emit("competitors", _step(status="running"))
    try:
        from app.services.competitive import refresh_all as refresh_competitors

        news = refresh_competitors(db, include_ai=False)
        emit("competitors", _step(True, count=int(news.get("created") or 0)))
    except Exception as exc:
        db.rollback()
        log.exception("competitor news refresh failed")
        emit("competitors", _step(False, error=describe_error(exc)))


# Workspace jobs that run inside the Sync everything run (the same set as registry.SYNC_INLINE_JOBS minus the repository
# jobs; tests/test_sync_jobs.py keeps the two in step).
INLINE_RUNNERS: dict[str, Callable[[Session, StepFn], None]] = {"market-watch": _market_watch}


def _start_own_run(job: str, emit: StepFn) -> None:
    """Start a workspace job as its own run, linked to this one (trigger "chained"): its own saved settings, Off
    switch, readiness and one-active-run rule apply exactly as for Run now. Sync everything does not wait for it; the
    run is listed under this run and reports (and alerts) on its own. A run of it that is already active is reported,
    never doubled."""
    from app import context
    from app.database import SessionLocal
    from app.pipelines.registry import PipelineNotReady, start_pipeline

    parent = getattr(context.current(), "run_id", None)
    session = SessionLocal()
    try:
        run = start_pipeline(session, job, trigger="chained", parent_run_id=parent)
        already = run.trigger != "chained" or run.parent_run_id != parent
        emit(job, _step(True, status="done", run_id=run.id,
                        note=f"Already running as run #{run.id}." if already else f"Started as run #{run.id}."))
    except PipelineNotReady as exc:
        emit(job, _step(status="skipped", reason=str(exc)))
    except Exception as exc:
        session.rollback()
        log.exception("could not start %s from Sync everything", job)
        emit(job, _step(False, error=describe_error(exc)))
    finally:
        session.close()


def refresh_sales(db: Session, set_step: StepFn | None = None) -> dict:
    """The Sales sync: HubSpot deals with the organization's key, then each salesperson's Fireflies and Google
    Calendar syncs. It needs no AI models and keeps its own schedule, so Sales keeps working in a workspace that has
    not set them up (Sync everything, which needs AI, may also start it as its own run)."""
    steps: dict[str, dict] = {}

    def emit(name: str, payload: dict) -> None:
        steps[name] = payload
        if set_step:
            try:
                set_step(name, payload)
            except Exception:
                log.exception("job step update failed")

    # Sales (docs/sales-plan.md): HubSpot deals with the organization's key, then one Fireflies run per salesperson
    # with their own key (Fireflies is personal: a key reads only its owner's meetings), then Google Calendar.
    emit("hubspot", _step(status="running"))
    try:
        from app.services.sales_sync import sync_hubspot

        emit("hubspot", sync_hubspot(db))
    except Exception as exc:
        db.rollback()
        log.exception("HubSpot sync failed")
        emit("hubspot", _step(False, status="failed", error=describe_error(exc)))
    try:
        from app import context, sales_mode
        from app.pipelines.scheduler import fire_for_members

        if sales_mode.is_on(db):
            started = fire_for_members(db, context.require().id, "fireflies-sync")
            emit("fireflies", _step(True, status="done", started=len(started),
                                    reason="" if started else "Nobody has connected Fireflies yet."))
        else:
            emit("fireflies", _step(status="skipped", reason="The Sales section is off for this workspace."))
    except Exception as exc:
        log.exception("could not start the Fireflies syncs")
        emit("fireflies", _step(False, status="failed", error=describe_error(exc)))
    # Then one Google Calendar run per salesperson with their own Google account (queued after Fireflies, so a call
    # Fireflies logs is not logged again from the calendar; services/google_calendar.py).
    try:
        from app import context, sales_mode
        from app.pipelines.scheduler import fire_for_members

        if sales_mode.is_on(db):
            started = fire_for_members(db, context.require().id, "calendar-sync")
            emit("calendar", _step(True, status="done", started=len(started),
                                   reason="" if started else "Nobody has connected Google Calendar yet."))
        else:
            emit("calendar", _step(status="skipped", reason="The Sales section is off for this workspace."))
    except Exception as exc:
        log.exception("could not start the Google Calendar syncs")
        emit("calendar", _step(False, status="failed", error=describe_error(exc)))

    return summarize_steps(steps)


def _only_discovery_windows(step: dict) -> bool:
    """The marketing step's only problem is discovery windows left for the next run (none of its Sheet syncs failed)."""
    if "failed_windows" not in step:
        return False
    return all((step.get(part) or {}).get("ok", True) is not False for part in ("sheet_pull", "sheet_push"))


def _problems(steps: dict) -> tuple[list[str], list[str]]:
    """(failed, warning) step names. Skipped steps never count. Discovery that ran but could not verify some
    windows (or paused at its budget) is a warning, not a failure: those windows are retried next time. A
    failed Google Sheet read or write is a real failure, so it never hides behind that warning."""
    problems = [name for name, step in steps.items()
                if step.get("status") != "skipped" and (step.get("ok") is not True or step.get("error"))]
    warnings = [name for name in problems if name == "marketing" and _only_discovery_windows(steps[name])]
    return [name for name in problems if name not in warnings], warnings


def _describe(steps: dict, names: list[str]) -> str:
    from app.failures import sanitize

    return "; ".join(f"{STEP_NAMES.get(name, name)}: {sanitize(str(steps[name].get('error') or ''), where=f'step {name}') or 'step failed'}" for name in names)


# How steps are named in messages people read.
STEP_NAMES = {"codebase": "code", "branches": "branches", "releases": "release", "marketing": "discovery", "sheet": "Google Sheet",
              "competitors": "market watch", "fetch": "fetch", "hubspot": "HubSpot", "fireflies": "Fireflies", "calendar": "Google Calendar",
              "sales-sync": "Sales sync", "storage-cleanup": "storage cleanup"}


def repository_outcome(parts: dict) -> dict:
    """One repository's result in the Daily sync: status "passed", "warning" or "failed", with the reason."""
    failed, warnings = _problems(parts)
    if failed:
        return {"status": "failed", "ok": False, "error": _describe(parts, failed)}
    if warnings:
        return {"status": "warning", "ok": True, "error": _describe(parts, warnings)}
    return {"status": "passed", "ok": True, "error": ""}


def summarize_steps(steps: dict) -> dict:
    """The daily sync's outcome from its steps. A repository step carries its own outcome (passed / warning /
    failed); the run fails when any repository or workspace step failed, and names them."""
    repo_steps = {name: step for name, step in steps.items() if step.get("kind") == "repository"}
    other = {name: step for name, step in steps.items() if name not in repo_steps}
    failed, warnings = _problems(other)
    errors = [_describe(other, failed)] if failed else []
    notes = [_describe(other, warnings)] if warnings else []
    for step in repo_steps.values():
        if step.get("status") == "failed":
            errors.append(f"{step.get('repository')} failed ({step.get('error')})")
        elif step.get("status") == "warning":
            notes.append(f"{step.get('repository')}: {step.get('error')}")
    repositories = [{"repository_id": step.get("repository_id"), "repository": step.get("repository"),
                     "status": step.get("status"), "error": step.get("error") or ""} for step in repo_steps.values()]
    return {
        "ok": not errors,
        "error": "; ".join(errors) if errors else (f"Completed with warnings. {'; '.join(notes)}" if notes else ""),
        "warnings": warnings + [name for name, step in repo_steps.items() if step.get("status") == "warning"],
        "repositories": repositories,
        "steps": steps,
    }
