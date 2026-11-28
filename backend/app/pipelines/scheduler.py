"""Fires scheduled pipelines for every workspace. Replaces APScheduler jobs and the launchd sync.

Exactly one process is the leader (a Postgres advisory lock; SQLite installs are single-process).
Every tick it compares each enabled schedule (cron, in the workspace timezone) with the config's
`last_fired_at` and enqueues a run when a fire time has passed. Missed fires collapse into one run.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import text

from app import context
from app.database import SessionLocal, engine, is_postgres

log = logging.getLogger(__name__)

TICK_SECONDS = 30
LOCK_KEY = 72_900_001
MAINTENANCE_EVERY = timedelta(minutes=10)

_stop = threading.Event()
_thread: threading.Thread | None = None
_leader_conn = None
_last_maintenance: datetime | None = None
_last_retention: datetime | None = None
_last_auth_prune: datetime | None = None
AUTH_PRUNE_EVERY = timedelta(hours=6)


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def next_fire(schedule: str, tz_name: str, after: datetime) -> datetime | None:
    """Next fire time (naive UTC) strictly after `after` (naive UTC)."""
    tz = _tz(tz_name)
    trigger = CronTrigger.from_crontab(schedule, timezone=tz)
    anchor = after.replace(tzinfo=dt_timezone.utc).astimezone(tz)
    fire = trigger.get_next_fire_time(None, anchor + timedelta(seconds=1))
    return fire.astimezone(dt_timezone.utc).replace(tzinfo=None) if fire else None


def valid_schedule(schedule: str) -> bool:
    try:
        CronTrigger.from_crontab(schedule)
        return True
    except (ValueError, TypeError):
        return False


def is_leader() -> bool:
    global _leader_conn
    if not is_postgres():
        return True
    if _leader_conn is not None:
        return True
    conn = engine.connect()
    got = conn.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar()
    if got:
        _leader_conn = conn
        log.info("scheduler leadership acquired")
        return True
    conn.close()
    return False


NEVER = datetime(9999, 1, 1)


def due_configs(now: datetime) -> list[tuple[int, int, str]]:
    """(workspace_id, config_id, pipeline_id) for every schedule whose next fire time has passed.

    Only rows that are due or have no stored next fire time are read; the rest wait in the index.
    """
    from sqlalchemy import and_, not_, or_

    from app.marketing_mode import HIDDEN_PIPELINES
    from app.models import PipelineConfig, Workspace
    from app.pipelines.registry import SYNC_RUNNERS

    due = []
    with context.system():
        db = SessionLocal()
        try:
            rows = (
                db.query(PipelineConfig, Workspace.timezone)
                .join(Workspace, Workspace.id == PipelineConfig.workspace_id)
                .filter(PipelineConfig.schedule_enabled.is_(True), PipelineConfig.enabled.is_(True), PipelineConfig.schedule != "",
                        or_(PipelineConfig.next_fire_at.is_(None), PipelineConfig.next_fire_at <= now),
                        # Marketing-only mode: product-management schedules wait (kept, not fired).
                        not_(and_(Workspace.marketing_only.is_(True), PipelineConfig.pipeline_id.in_(HIDDEN_PIPELINES))),
                        # "Sync everything" starts the components by hand; each component has its own schedule.
                        PipelineConfig.pipeline_id.notin_(SYNC_RUNNERS))
                .all()
            )
            for config, tz_name in rows:
                anchor = config.last_fired_at or config.updated_at or now
                try:
                    fire = next_fire(config.schedule, tz_name, anchor)
                except (ValueError, TypeError):
                    fire = None
                if fire is not None and fire <= now:
                    due.append((config.workspace_id, config.id, config.pipeline_id))
                else:
                    config.next_fire_at = fire or NEVER  # an invalid schedule is not re-parsed every tick
            db.commit()
        finally:
            db.close()
    return due


def fire(workspace_id: int, config_id: int, pipeline_id: str, now: datetime) -> int | None:
    from app.models import PipelineConfig
    from app.pipelines.registry import PERSONAL_PIPELINES, PipelineNotReady, start_pipeline
    from app.workspaces import in_workspace

    db = SessionLocal()
    try:
        with in_workspace(db, workspace_id):
            config = db.get(PipelineConfig, config_id)
            if config is None:
                return None
            config.last_fired_at = now
            db.commit()
            if pipeline_id in PERSONAL_PIPELINES:
                started = fire_for_members(db, workspace_id, pipeline_id)
                return started[0] if started else None
            try:
                run = start_pipeline(db, pipeline_id, trigger="schedule", started_by="schedule")
            except PipelineNotReady as exc:
                log.info("skipped scheduled %s in workspace %s: %s", pipeline_id, workspace_id, exc)
                return None
            return run.id
    except Exception:
        log.exception("scheduled %s failed to start in workspace %s", pipeline_id, workspace_id)
        return None
    finally:
        db.close()


def members_with(db, workspace_id: int, providers: tuple[str, ...]) -> list[int]:
    """Members of the workspace who have connected every personal provider in `providers`."""
    from app.connections.store import is_personal
    from app.models import Connection, Membership

    personal = [p for p in providers if is_personal(p)]
    members = {row.user_id for row in db.query(Membership.user_id).filter(Membership.workspace_id == workspace_id).all()}
    for provider in personal:
        connected = {row.user_id for row in db.query(Connection.user_id).filter(
            Connection.provider == provider, Connection.name == "default", Connection.user_id != 0,
            Connection.status.notin_(("incomplete", "error"))).all()}
        members &= connected
    return sorted(members)


def fire_for_members(db, workspace_id: int, pipeline_id: str) -> list[int]:
    """A personal pipeline's schedule: one run per member, acting for them (their keys and data)."""
    from app.pipelines.registry import PipelineNotReady, get_pipeline, start_pipeline
    from app.workspaces import in_workspace

    started = []
    for user_id in members_with(db, workspace_id, get_pipeline(pipeline_id).requires):
        session = SessionLocal()
        try:
            with in_workspace(session, workspace_id, user_id=user_id):
                run = start_pipeline(session, pipeline_id, trigger="schedule", started_by="schedule")
                started.append(run.id)
        except PipelineNotReady as exc:
            log.info("skipped scheduled %s for user %s in workspace %s: %s", pipeline_id, user_id, workspace_id, exc)
        except Exception:
            log.exception("scheduled %s failed to start for user %s in workspace %s", pipeline_id, user_id, workspace_id)
        finally:
            session.close()
    return started




DAILY = timedelta(hours=23)


def _daily_storage_cleanup(db, now: datetime) -> None:
    """Start Storage cleanup once a day; its on/off switch and settings live on the pipeline."""
    from app.models import Run
    from app.pipelines.registry import PipelineNotReady, start_pipeline

    recent = db.query(Run.id).filter(Run.pipeline_id == "storage-cleanup", Run.created_at >= now - DAILY).first()
    if recent:
        return
    try:
        start_pipeline(db, "storage-cleanup", trigger="maintenance", started_by="system")
    except PipelineNotReady:
        pass  # turned off for this workspace


def _daily_source_index_evict(db, now: datetime) -> None:
    """Drop stale branches from the source index once a day, only where an index exists (no empty runs)."""
    from app.models import Repository, Run
    from app.services.jobs import active_run, enqueue
    from app.services.source_index import index_path

    if not any(index_path(repo_id).is_file() for (repo_id,) in db.query(Repository.id).all()):
        return
    if active_run(db, "source-index-evict"):
        return
    if db.query(Run.id).filter(Run.kind == "source-index-evict", Run.created_at >= now - DAILY).first():
        return
    enqueue(db, "source-index-evict", trigger="maintenance", started_by="system")


LAUNCH_TEXT_IDLE = timedelta(hours=6)


def _launch_text(db, now: datetime) -> None:
    """Write the Launches table's short text for launches waiting for it (services/launch_text.py).

    Runs every maintenance tick while launches wait and the last run wrote something; after a run that
    wrote nothing (model down, answers refused) it waits LAUNCH_TEXT_IDLE before trying again.
    """
    from app.models import Run
    from app.services import launch_text
    from app.services.jobs import active_run, enqueue

    if active_run(db, "launch-text") or not launch_text.has_pending(db) or not launch_text.configured():
        return
    last = db.query(Run).filter(Run.kind == "launch-text").order_by(Run.id.desc()).first()
    if last is not None and not int((last.result or {}).get("written") or 0) and last.created_at and now - last.created_at < LAUNCH_TEXT_IDLE:
        return
    enqueue(db, "launch-text", trigger="maintenance", started_by="system")


def _sales_waiting(db, now: datetime) -> None:
    """Refresh again the deals whose source search waits for a provider limit that has passed
    (services/sales_recovery.py `resume_waiting`; reads only due rows)."""
    from app.services.sales_recovery import resume_waiting

    try:
        resume_waiting(db, now)
    except Exception:
        db.rollback()
        log.exception("waiting sales source refreshes could not be resumed")


def prune_old_runs(now: datetime) -> int:
    """Finished runs past their retention (kept for callers; retention.run_retention does all policies)."""
    from app.services.retention import prune_runs

    with context.system():
        db = SessionLocal()
        try:
            return prune_runs(db, now)
        finally:
            db.close()


def maintenance(now: datetime) -> None:
    """Pick up queued marketing campaigns, evict old source indexes (daily), start storage cleanup and resume
    waiting Sales source refreshes."""
    from app.models import MarketingCampaign, Workspace
    from app.services.jobs import active_run, enqueue
    from app.services.marketing_manager import PENDING
    from app.workspaces import in_workspace

    with context.system():
        db = SessionLocal()
        try:
            workspace_ids = [row.id for row in db.query(Workspace.id).all()]
        finally:
            db.close()
    for workspace_id in workspace_ids:
        db = SessionLocal()
        try:
            with in_workspace(db, workspace_id):
                if db.query(MarketingCampaign.id).filter(MarketingCampaign.status.in_(PENDING)).first() and not active_run(db, "marketing"):
                    enqueue(db, "marketing", trigger="recovery", started_by="system")
                _daily_source_index_evict(db, now)
                from app.services.code_index import daily_refresh

                daily_refresh(db, now)
                _daily_storage_cleanup(db, now)
                _launch_text(db, now)
                _sales_waiting(db, now)
                from app.services.alerts import check_missed_sync

                check_missed_sync(db, now)
        except Exception:
            log.exception("maintenance failed for workspace %s", workspace_id)
        finally:
            db.close()


def auth_prune(now: datetime) -> None:
    """Delete sign-in sessions and one-time links that ended more than a week ago (app/native_auth.py)."""
    from app import native_auth

    with context.system():
        db = SessionLocal()
        try:
            native_auth.prune(db, now)
        except Exception:
            log.exception("sign-in session cleanup failed")
        finally:
            db.close()


def tick(now: datetime | None = None) -> list[int]:
    global _last_maintenance, _last_retention, _last_auth_prune
    now = now or datetime.utcnow()
    if not is_leader():
        return []
    started = []
    for workspace_id, config_id, pipeline_id in due_configs(now):
        run_id = fire(workspace_id, config_id, pipeline_id, now)
        if run_id:
            started.append(run_id)
    if _last_maintenance is None or now - _last_maintenance >= MAINTENANCE_EVERY:
        _last_maintenance = now
        try:
            maintenance(now)
        except Exception:
            log.exception("scheduler maintenance failed")
    if _last_auth_prune is None or now - _last_auth_prune >= AUTH_PRUNE_EVERY:
        _last_auth_prune = now
        auth_prune(now)
    if _last_retention is None or now - _last_retention >= DAILY:
        _last_retention = now
        from app.services.retention import run_retention

        run_retention(now)
    return started


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick()
        except Exception:
            log.exception("scheduler tick failed")
        _stop.wait(TICK_SECONDS)


def start() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="scheduler", daemon=True)
    _thread.start()


def stop() -> None:
    global _leader_conn
    _stop.set()
    if _leader_conn is not None:
        try:
            _leader_conn.close()
        except Exception:
            pass
        _leader_conn = None
