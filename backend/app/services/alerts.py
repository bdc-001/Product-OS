"""Failure alerts to a chat webhook (AC-4475 item 8; decision and setup in docs/runbook.md section 12).

When a run of a watched pipeline ends as failed, or when the day's scheduled Daily sync did not start, one short
message is posted to `ALERT_WEBHOOK_URL` as JSON `{"text": ...}`. For example, a Zoho Cliq channel
webhook-token URL (`.../channelsbyname/<channel>/message?zapikey=<token>`), which never expires and needs no sign-in.

Rules:
- Off when `ALERT_WEBHOOK_URL` is empty. The URL contains the token: it is never logged or shown.
- Best effort: sending runs in the background with a short timeout and two retries, and a failed send never
  changes the run it reports on.
- One alert per workspace and pipeline per `ALERT_COOLDOWN_MINUTES` (in this process), so a broken job does not
  flood the channel. "Completed with warnings" runs are not failures and send nothing.
- The error text is redacted (`error_detail`), so no tokens reach the channel.
- People in the app see only the polished message (app/failures.py). The alert carries what the team needs: the
  cause's category (customer setup, outside service, our bug), the raw errors kept in `runs.diagnostics` and a
  short trace. A bug on our side ("platform") is reported for every pipeline, watched or not, and also when the run
  itself completed (a campaign or step failed inside it).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_

from app import context
from app.config import settings
from app.errors import error_detail

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10
RETRY_DELAYS = (2, 5)              # two retries after the first try
MISSED_GRACE = timedelta(minutes=60)  # a scheduled sync component this late without a run is reported as missed
MISSED_WINDOW = timedelta(hours=6)   # older misses are not reported (a restart in the afternoon does not report the morning)
MISSED_MARKER_TTL = 3 * 24 * 3600    # seconds a reported miss is remembered across restarts (Redis)

_lock = threading.Lock()
_last_sent: dict[tuple[int, str], float] = {}   # (workspace id, pipeline key) -> monotonic time of the last alert
_missed_sent: set[tuple[int, str]] = set()      # (workspace id, "<pipeline>@<ISO fire time>") already reported as missed


def webhook_url() -> str:
    return (settings.env_value("alert_webhook_url") or "").strip()


def enabled() -> bool:
    return webhook_url().startswith("https://")


def watched() -> set[str]:
    return {item.strip() for item in (settings.env_value("alert_pipelines") or "").split(",") if item.strip()}


def run_key(pipeline_id: str, kind: str) -> str:
    """What a run is watched by: its pipeline id, else its kind without the user or id suffix
    (`release-job-17` -> `release-job`, `briefing-run:u3` -> `briefing-run`)."""
    if pipeline_id:
        return pipeline_id
    return re.sub(r"-\d+$", "", (kind or "").split(":", 1)[0])


def _cooled_down(workspace_id: int, key: str) -> bool:
    minutes = max(0, int(settings.env_value("alert_cooldown_minutes") or 0))
    now = time.monotonic()
    with _lock:
        last = _last_sent.get((workspace_id, key))
        if last is not None and now - last < minutes * 60:
            return False
        _last_sent[(workspace_id, key)] = now
        return True


def send(text: str) -> bool:
    """Post `text` to the webhook now. True when it was delivered. Never raises; never logs the URL."""
    url = webhook_url()
    if not url.startswith("https://"):
        return False
    from app.clients.http import post

    for attempt, delay in enumerate((0, *RETRY_DELAYS)):
        if delay:
            time.sleep(delay)
        try:
            response = post(url, json={"text": text[:3800]}, timeout=TIMEOUT_SECONDS)
        except Exception as exc:  # the exception text can contain the URL: log only its type
            log.warning("Alert not sent (attempt %s): %s", attempt + 1, type(exc).__name__)
            continue
        if 200 <= response.status_code < 300:
            return True
        log.warning("Alert not sent (attempt %s): HTTP %s", attempt + 1, response.status_code)
        if response.status_code in (400, 401, 403, 404):
            break  # a wrong URL or token does not fix itself by retrying
    return False


def _deliver(text: str, background: bool) -> None:
    if background:
        context.spawn(send, text, name="failure-alert")
    else:
        send(text)


def _local_time(moment: datetime | None, tz_name: str) -> str:
    if moment is None:
        return ""
    try:
        zone = ZoneInfo(tz_name or "UTC")
    except Exception:
        zone = ZoneInfo("UTC")
    local = moment.replace(tzinfo=dt_timezone.utc).astimezone(zone)
    return local.strftime("%d %b %Y, %H:%M ") + (local.tzname() or "")


def _run_link(slug: str, pipeline_id: str, run_id: int) -> str:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    if not base or not slug:
        return ""
    page = f"/settings/pipelines/{pipeline_id}?run={run_id}" if pipeline_id else "/settings/pipelines?tab=runs"
    return f"{base}/workspace/{slug}{page}"


def _pipeline_name(pipeline_id: str, kind: str) -> str:
    from app.pipelines.registry import get_pipeline

    try:
        return get_pipeline(pipeline_id).name if pipeline_id else kind
    except KeyError:
        return pipeline_id or kind


MAX_TEXT = 3800
CATEGORY_LABELS = {
    "setup": "Customer setup: they can fix it from the link in the message. No code change needed.",
    "service": "Outside service: it failed or was slow; Loop retries on its own.",
    "platform": "Our side: needs a look from a developer.",
}


def _category(failure: dict | None, incidents: list[dict]) -> str:
    """The most serious category of the run: platform beats service beats setup."""
    found = {item.get("category") for item in incidents} | ({(failure or {}).get("category")} if failure else set())
    return next((name for name in ("platform", "service", "setup") if name in found), "")


def failure_message(*, pipeline: str, workspace: str, error: str, run_id: int, when: str, link: str,
                    failure: dict | None = None, incidents: list[dict] | None = None, completed: bool = False) -> str:
    incidents = list(incidents or [])
    category = _category(failure, incidents)
    title = f"⚠️ *{pipeline} completed with problems*" if completed else f"❌ *{pipeline} failed*"
    lines = [f"{title} (workspace: {workspace})"]
    if category:
        code = (failure or {}).get("code") or next((i.get("code") for i in incidents if i.get("category") == category), "")
        lines.append(f"Cause: {CATEGORY_LABELS[category]}" + (f" [{code}]" if code else ""))
    if error:
        lines.append(f"Shown to people: {error_detail(error, 400)}")
    lines.append(f"Run #{run_id}" + (f" · {when}" if when else ""))
    if link:
        lines.append(link)
    if incidents:
        lines.append("Details:")
        for item in incidents[-4:]:
            where = f"{item.get('where')} " if item.get("where") else ""
            lines.append(f"• {where}[{item.get('category')}/{item.get('code')}]: {error_detail(item.get('detail') or '', 500)}")
        trace = next((i.get("trace") for i in reversed(incidents) if i.get("trace")), "")
        if trace:
            room = MAX_TEXT - len("\n".join(lines)) - 10
            if room > 200:
                lines.append("```" + error_detail(trace, room) + "```")
    return "\n".join(lines)[:MAX_TEXT]


def run_failed(run_id: int, *, background: bool = True) -> bool:
    """Report a failed run if its pipeline is watched (or the cause is a bug on our side) and not in cooldown.
    True when an alert was queued. Safe to call from any failure path: it never raises."""
    return _report(run_id, completed=False, background=background)


def run_incidents(run_id: int, *, background: bool = True) -> bool:
    """Report a run that completed although a bug on our side failed part of it (a campaign, a window, a step).
    True when an alert was queued. Never raises."""
    return _report(run_id, completed=True, background=background)


def _report(run_id: int, *, completed: bool, background: bool) -> bool:
    if not enabled():
        return False
    try:
        from app.database import SessionLocal
        from app.models import Run, Workspace

        with context.system():
            db = SessionLocal()
            try:
                run = db.get(Run, run_id)
                if run is None or run.status != ("completed" if completed else "failed"):
                    return False
                incidents = [item for item in (run.diagnostics or []) if isinstance(item, dict)]
                failure = (run.result or {}).get("failure") if isinstance(run.result, dict) else None
                bug = _category(failure, incidents) == "platform"
                key = run_key(run.pipeline_id or "", run.kind or "")
                if completed:
                    if not any(item.get("category") == "platform" for item in incidents):
                        return False
                elif not bug and key not in watched() and (run.pipeline_id or "") not in watched():
                    return False
                ws = db.get(Workspace, run.workspace_id)
                slug, tz_name = (ws.slug, ws.timezone) if ws else ("", "UTC")
                if not _cooled_down(run.workspace_id, key + ("#problems" if completed else "")):
                    return False
                text = failure_message(
                    pipeline=_pipeline_name(run.pipeline_id or "", run.kind or ""), workspace=slug or str(run.workspace_id),
                    error=run.error or "", run_id=run.id, when=_local_time(run.finished_at or run.created_at, tz_name),
                    link=_run_link(slug, run.pipeline_id or "", run.id), failure=failure,
                    incidents=[item for item in incidents if not completed or item.get("category") == "platform"],
                    completed=completed,
                )
            finally:
                db.close()
        _deliver(text, background)
        return True
    except Exception:
        log.exception("could not prepare the failure alert for run %s", run_id)
        return False


def check_missed_sync(db, now: datetime, *, background: bool = True) -> bool:
    """Inside a workspace (scheduler maintenance): for each scheduled sync job (AC-4626: the components, and the other
    jobs Sync everything may run) that is watched, alert once when today's first scheduled run is more than
    MISSED_GRACE late and no run of it exists (a Sync everything run counts only for a component it ran).
    Not reported: a schedule set after its due time, a miss older than MISSED_WINDOW, and a miss already reported
    (remembered in Redis, so a restart or a second pod does not report it again). True when an alert was queued."""
    if not enabled():
        return False
    from app.models import PipelineConfig
    from app.pipelines.registry import SYNC_JOBS, visible_pipelines

    # Only jobs this workspace shows: a Sales pipeline with the Sales section off never starts, by design.
    shown = {p.id for p in visible_pipelines(db)}
    watching = [pid for pid in SYNC_JOBS if pid in watched() and pid in shown]
    if not watching:
        return False
    configs = (db.query(PipelineConfig).filter(PipelineConfig.pipeline_id.in_(watching), PipelineConfig.enabled.is_(True),
                                               PipelineConfig.schedule_enabled.is_(True), PipelineConfig.schedule != "").all())
    sent = False
    for config in sorted(configs, key=lambda row: SYNC_JOBS.index(row.pipeline_id)):
        sent = _missed(db, config, now, background) or sent
    return sent


def _claim(marker: str) -> bool:
    """True the first time `marker` is claimed: in Redis when configured (survives restarts and is shared by pods),
    else in this process."""
    from app.rate_limit import _client

    try:
        client = _client()
        if client is not None:
            return bool(client.set(f"alerts:missed:{marker}", "1", nx=True, ex=MISSED_MARKER_TTL))
    except Exception as exc:  # Redis down: this process remembers instead
        log.warning("missed-sync marker not stored in Redis (%s)", type(exc).__name__)
    with _lock:
        if marker in _claimed_here:
            return False
        _claimed_here.add(marker)
        return True


_claimed_here: set[str] = set()


def _ran_in_sync_everything(db, job: str, since: datetime) -> bool:
    """A Sync everything run since `since` ran `job` inside it: by the jobs the run reports (`result.sync_jobs`), or,
    for a run still queued or running, by the workspace's list now. Jobs that start as their own run are found by
    their own run instead."""
    from app.models import Run
    from app.pipelines.registry import SYNC_INLINE_JOBS, SYNC_RUNNERS

    if job not in SYNC_INLINE_JOBS:
        return False
    planned = None
    for (result,) in db.query(Run.result).filter(Run.pipeline_id.in_(SYNC_RUNNERS), Run.created_at >= since):
        ran = (result or {}).get("sync_jobs") if isinstance(result, dict) else None
        if ran is None:
            if planned is None:
                from app.services.refresh import sync_plan

                planned = {name for name, reason in sync_plan(db).items() if not reason}
            ran = planned
        if job in ran:
            return True
    return False


def _missed(db, config, now: datetime, background: bool) -> bool:
    from app.models import Run
    from app.pipelines.registry import BY_ID
    from app.pipelines.scheduler import next_fire
    from app.connections.store import workspace_row

    ws = workspace_row(db)
    zone_name = ws.timezone or "UTC"
    try:
        zone = ZoneInfo(zone_name)
    except Exception:
        zone = ZoneInfo("UTC")
    local_midnight = now.replace(tzinfo=dt_timezone.utc).astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_day = local_midnight.astimezone(dt_timezone.utc).replace(tzinfo=None)
    due = next_fire(config.schedule, zone_name, start_of_day - timedelta(seconds=1))
    if due is None or due > now - MISSED_GRACE or due < now - MISSED_WINDOW:
        return False
    # A schedule set or changed after its due time did not exist then: nothing was missed.
    if config.updated_at is not None and config.updated_at > due:
        return False
    since = due - timedelta(minutes=10)
    # A run of it started near its due time, or one still running at that time (the scheduler then had nothing to
    # start: one run of a kind at a time), means it was not missed.
    if db.query(Run.id).filter(Run.pipeline_id == config.pipeline_id, or_(
            Run.created_at >= since,
            and_(Run.created_at >= due - MISSED_WINDOW, Run.created_at < due,
                 or_(Run.finished_at.is_(None), Run.finished_at >= due)))).first():
        return False
    # A Sync everything run counts for a component only when that component was in it.
    if _ran_in_sync_everything(db, config.pipeline_id, since):
        return False
    marker = (ws.id, f"{config.pipeline_id}@{due.isoformat()}")
    with _lock:
        if marker in _missed_sent:
            return False
    if not _claim(f"{ws.id}:{config.pipeline_id}@{due.isoformat()}"):
        return False
    with _lock:
        _missed_sent.add(marker)
    name = BY_ID[config.pipeline_id].name if config.pipeline_id in BY_ID else config.pipeline_id
    text = "\n".join(line for line in (
        f"⚠️ *{name} did not run* (workspace: {ws.slug})",
        f"It was due at {_local_time(due, zone_name)} and has not started. Check that the api pod and its scheduler are running.",
        _run_link(ws.slug, config.pipeline_id, 0).replace("?run=0", ""),
    ) if line)
    _deliver(text, background)
    return True


def test_message() -> str:
    ctx = context.current()
    when = _local_time(datetime.utcnow(), ctx.timezone if ctx is not None else "UTC")
    return f"✅ Test alert from Loop ({settings.env_value('public_app_url') or 'local'}), {when}. Failure alerts reach this channel."
