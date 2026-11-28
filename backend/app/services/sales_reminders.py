"""Team reminders (docs/sales-deal-desk-plan.md, phase 6; the Deal Desk's reminders, plus a dispatcher it lacked).

Only for the workspace's own team (Settings → Sales → Reminders; never a customer contact): each recipient gets at
most one reminder a day across email and WhatsApp, with the steps due for their deals and what needs their attention,
and a link to Tasks. Email goes through Bark (template `sales_reminder`); WhatsApp through the workspace's own Meta
Cloud API connection (an approved template with three body parameters: name, summary, link).

`decide` (pure) says what to do for one recipient now, in order: paused (reminders off or outreach paused) → quiet
(nothing to say) → snoozed → needs_attention (an earlier delivery is uncertain: resolved by a person first) → wait
(already sent today; or the same work was sent twice in the last COOLDOWN hours) → the channel (WhatsApp escalation
when something is ESCALATE_DAYS days overdue and the last email went 24 h to 7 days ago; the other channel when the
preferred one is not set up; setup_needed when none is) → wait (weekend, outside WORK_HOURS, or before the chosen time,
in the workspace's time zone) → ready.

Sending (`send`) checks the preview's fingerprint (nothing changed since the person saw it), reserves the day's row
(the unique key stops a second send by another tab or the dispatcher), then calls the provider: accepted, failed, or
unknown when the answer was lost (a timeout); unknown blocks the recipient until a person checks the provider and
resolves it. The scheduled `dispatch` sends to every ready recipient.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import SalesConfig, SalesReminder

log = logging.getLogger(__name__)

MAX_RECIPIENTS = 30
MAX_ITEMS = 12
SUMMARY_CHARS = 850
COOLDOWN = timedelta(hours=72)
ESCALATE_DAYS = 2
WORK_HOURS = (9, 18)          # local hours a reminder may go out
SNOOZE_HOURS = (0, 24, 72, 168)
RESOLVE_AFTER = timedelta(minutes=2)
TIMEOUT = 25
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
E164 = re.compile(r"^\+[1-9]\d{7,14}$")
GRAPH = "https://graph.facebook.com"
DEFAULTS = {"enabled": False, "time": "10:00", "weekdays_only": True, "recipients": []}


class ReminderRefused(ValueError):
    pass


# Settings


def settings(db: Session) -> dict:
    config = db.query(SalesConfig).first()
    stored = dict((config.reminders if config else {}) or {})
    return {**DEFAULTS, **stored, "recipients": list(stored.get("recipients") or [])}


def clean(values: dict) -> dict:
    out = {"enabled": bool(values.get("enabled")), "weekdays_only": bool(values.get("weekdays_only", True))}
    time_value = str(values.get("time") or "10:00")
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", time_value) or not (WORK_HOURS[0] <= int(time_value[:2]) < WORK_HOURS[1]):
        raise ReminderRefused(f"Choose a time between {WORK_HOURS[0]:02d}:00 and {WORK_HOURS[1] - 1:02d}:59.")
    out["time"] = time_value
    recipients, seen = [], set()
    for raw in (values.get("recipients") or [])[:MAX_RECIPIENTS + 1]:
        if not isinstance(raw, dict):
            continue
        name = " ".join(str(raw.get("name") or "").split())[:200]
        email = str(raw.get("email") or "").strip().lower()
        whatsapp = re.sub(r"[^\d+]", "", str(raw.get("whatsapp") or ""))
        if not name:
            raise ReminderRefused("Every recipient needs a name.")
        if email and not EMAIL.match(email):
            raise ReminderRefused(f"{name}: the email is not valid.")
        if whatsapp and not E164.match(whatsapp):
            raise ReminderRefused(f"{name}: the WhatsApp number must look like +15550001234.")
        if not (email or whatsapp):
            raise ReminderRefused(f"{name}: add an email or a WhatsApp number.")
        key = str(raw.get("id") or uuid.uuid4().hex)[:32]
        for unique in (key, email, whatsapp):
            if unique and unique in seen:
                raise ReminderRefused(f"{name}: the same person or address is listed twice.")
            if unique:
                seen.add(unique)
        preferred = raw.get("preferred_channel") if raw.get("preferred_channel") in ("email", "whatsapp") else ("email" if email else "whatsapp")
        recipients.append({"id": key, "name": name, "email": email, "whatsapp": whatsapp, "preferred_channel": preferred,
                           "scope": "team" if raw.get("scope") == "team" else "own", "owner_name": str(raw.get("owner_name") or name)[:200],
                           "whatsapp_escalation": bool(raw.get("whatsapp_escalation", True)), "enabled": bool(raw.get("enabled", True)),
                           "snoozed_until": str(raw.get("snoozed_until") or "")[:25]})
    if len(recipients) > MAX_RECIPIENTS:
        raise ReminderRefused(f"At most {MAX_RECIPIENTS} recipients.")
    out["recipients"] = recipients
    return out


def save(db: Session, values: dict, *, keep_snoozes: bool = True) -> dict:
    """Save the settings. A snooze set meanwhile (by Snooze) is kept unless `keep_snoozes` is False. Turning
    reminders on or off also turns the "Sales team reminders" schedule on or off."""
    from app.pipelines.registry import config_for, get_pipeline

    config = db.query(SalesConfig).first()
    if config is None:
        config = SalesConfig()
        db.add(config)
    cleaned = clean(values)
    if keep_snoozes:
        stored = {r.get("id"): r for r in ((config.reminders or {}).get("recipients") or [])}
        for r in cleaned["recipients"]:
            if r["id"] in stored:
                r["snoozed_until"] = stored[r["id"]].get("snoozed_until", "")
    config.reminders = cleaned
    pipeline = config_for(db, get_pipeline("sales-reminders"))
    if bool(pipeline.schedule_enabled) != cleaned["enabled"]:
        pipeline.schedule_enabled = cleaned["enabled"]
        pipeline.next_fire_at = None  # recomputed by the scheduler
    return cleaned


def snooze(db: Session, recipient_id: str, hours: int) -> dict:
    if hours not in SNOOZE_HOURS:
        raise ReminderRefused("Snooze for 0, 24, 72 or 168 hours.")
    current = settings(db)
    for r in current["recipients"]:
        if r["id"] == recipient_id:
            r["snoozed_until"] = (datetime.utcnow() + timedelta(hours=hours)).isoformat(timespec="minutes") if hours else ""
            return save(db, current, keep_snoozes=False)
    raise ReminderRefused("Unknown recipient.")


# What each person gets


def _now_local() -> datetime:
    from app.services.time_window import now_local

    return now_local()


# Attention kinds that mean work is stuck: like an overdue step, they may move a reminder to WhatsApp.
STUCK = ("failed", "batch", "window", "silence")


def work_for(db: Session, recipient: dict) -> list[dict]:
    """Due and overdue steps of the recipient's deals (or the whole team's), then deals that need attention."""
    from sqlalchemy import and_, func, or_

    from app.models import SalesDeal, SalesTask
    from app.services.sales_outreach import ACTIVE, attention

    today = _now_local().date().isoformat()
    query = (db.query(SalesTask, SalesDeal).join(SalesDeal, SalesDeal.id == SalesTask.deal_id)
             .filter(SalesTask.status.in_(ACTIVE), SalesDeal.archived.is_(False), SalesDeal.paused.is_(False),
                     SalesTask.due_date != "", SalesTask.due_date <= today))
    if recipient["scope"] != "team":
        name, email = recipient["owner_name"].lower(), recipient["email"]
        query = query.filter(or_(and_(SalesTask.owner_email != "", func.lower(SalesTask.owner_email) == email),
                                 and_(SalesTask.owner_email == "", func.lower(SalesTask.owner_name) == name),
                                 and_(SalesTask.owner_name == "", func.lower(SalesDeal.owner_name) == name)))
    items = []
    for task, deal in query.order_by(SalesTask.due_date, SalesTask.id).limit(MAX_ITEMS).all():
        overdue = (date.fromisoformat(today) - date.fromisoformat(task.due_date)).days
        items.append({"key": f"task:{task.id}:{task.version}:{task.status}", "deal_id": deal.id, "title": task.title,
                      "detail": f"{deal.company}" + (f", {overdue} day(s) overdue" if overdue > 0 else ", due today"), "overdue_days": overdue})
    if len(items) < MAX_ITEMS:
        for item in attention(db):
            if item["reviewed_today"] or item["kind"] == "running":
                continue  # work in progress needs nobody yet (and would change the reminder's signature)
            if recipient["scope"] != "team" and item["owner_name"].lower() != recipient["owner_name"].lower():
                continue
            items.append({"key": f"attention:{item['key']}", "deal_id": item["deal_id"], "title": item["title"],
                          "detail": f"{item['company']}: {item['detail']}"[:300] if item.get("detail") else item["company"],
                          "overdue_days": 0, "stuck": item["kind"] in STUCK})
            if len(items) >= MAX_ITEMS:
                break
    return items


def message(recipient: dict, items: list[dict], workspace_name: str, base_url: str) -> dict:
    due = sum(1 for i in items if i["key"].startswith("task:"))
    late = sum(1 for i in items if i["overdue_days"] > 0)
    attention_count = len(items) - due
    parts = [f"{due} step(s) due" + (f" ({late} overdue)" if late else "")] if due else []
    if attention_count:
        parts.append(f"{attention_count} deal(s) need attention")
    lines = [f"- {i['title']} ({i['detail']})" for i in items]
    summary = (", ".join(parts) + ". " + " ".join(lines))[:SUMMARY_CHARS]
    return {"subject": f"{workspace_name} · " + ", ".join(parts), "summary": summary, "url": f"{base_url}/sales/tasks",
            "items": [{"title": i["title"], "detail": i["detail"], "url": f"{base_url}/sales/{i['deal_id']}"} for i in items]}


def _signature(items: list[dict]) -> str:
    return hashlib.sha256("|".join(sorted(i["key"] for i in items)).encode("utf-8")).hexdigest()


def fingerprint(recipient: dict, channel: str, msg: dict) -> str:
    return hashlib.sha256(json.dumps([recipient["id"], recipient["email"], recipient["whatsapp"], channel, msg["summary"]],
                                     sort_keys=True).encode("utf-8")).hexdigest()


def whatsapp_config() -> dict:
    """The workspace's WhatsApp connection (Settings → Connections → WhatsApp)."""
    from app.config import settings as cfg

    return {"phone_number_id": str(cfg.whatsapp_phone_number_id or "").strip(), "access_token": str(cfg.whatsapp_access_token or "").strip(),
            "template": str(cfg.whatsapp_template or "").strip(), "language": str(cfg.whatsapp_template_language or "").strip(),
            "version": str(cfg.whatsapp_api_version or "v21.0").strip()}


def whatsapp_ready() -> bool:
    c = whatsapp_config()
    return all(c[k] for k in ("phone_number_id", "access_token", "template", "language"))


def email_ready() -> bool:
    return True  # Bark is the platform's (its outbox stands in on a laptop)


def decide(recipient: dict, items: list[dict], history: list[SalesReminder], conf: dict, *, now_local: datetime, now_utc: datetime,
           paused: bool, channels: dict[str, bool]) -> dict:
    """{"decision", "reason", "channel"} for one recipient now. `history`: their reminders, newest first."""
    if not conf.get("enabled") or not recipient.get("enabled", True):
        return {"decision": "paused", "reason": "Reminders are off."}
    if paused:
        return {"decision": "paused", "reason": "Outreach is paused for the workspace."}
    if not items:
        return {"decision": "quiet", "reason": "Nothing is due."}
    if recipient.get("snoozed_until"):
        try:
            until = datetime.fromisoformat(recipient["snoozed_until"])
        except ValueError:
            until = None
        if until and until > now_utc:
            return {"decision": "snoozed", "reason": f"Snoozed until {until:%Y-%m-%d %H:%M} UTC."}
    if any(r.status in ("pending", "unknown") for r in history):
        return {"decision": "needs_attention", "reason": "An earlier reminder's delivery is unknown. Check the provider, then resolve it."}
    today = now_local.date().isoformat()
    if any(r.day == today and r.status in ("accepted", "pending", "unknown") for r in history):
        return {"decision": "wait", "reason": "Already sent today."}  # a failed send may be tried again
    signature = _signature(items)
    recent = [r for r in history if r.status == "accepted" and r.work_signature == signature and now_utc - r.created_at < COOLDOWN]
    if len(recent) >= 2:
        return {"decision": "wait", "reason": "The same work was sent twice in the last 3 days."}
    channel = recipient["preferred_channel"]
    overdue = max((i["overdue_days"] for i in items), default=0)
    last_email = next((r for r in history if r.channel == "email" and r.status == "accepted"), None)
    stuck = any(i.get("stuck") for i in items)  # failed preparation, finished batch, ended window, long silence
    if recipient.get("whatsapp_escalation") and recipient.get("whatsapp") and channels.get("whatsapp") and (overdue >= ESCALATE_DAYS or stuck) \
            and last_email and timedelta(hours=24) <= now_utc - last_email.created_at <= timedelta(days=7):
        channel = "whatsapp"
    usable = {"email": bool(recipient.get("email")) and channels.get("email", False),
              "whatsapp": bool(recipient.get("whatsapp")) and channels.get("whatsapp", False)}
    if not usable.get(channel):
        channel = next((c for c, ok in usable.items() if ok), "")
    if not channel:
        return {"decision": "setup_needed", "reason": "No channel is set up for this person (email, or WhatsApp in Settings → Connections)."}
    if conf.get("weekdays_only", True) and now_local.weekday() >= 5:
        return {"decision": "wait", "reason": "Weekend.", "channel": channel}
    if not WORK_HOURS[0] <= now_local.hour < WORK_HOURS[1]:
        return {"decision": "wait", "reason": "Outside working hours.", "channel": channel}
    if now_local.strftime("%H:%M") < conf.get("time", "10:00"):
        return {"decision": "wait", "reason": f"Goes out at {conf.get('time', '10:00')}.", "channel": channel}
    return {"decision": "ready", "reason": "", "channel": channel}


def _context(db: Session) -> tuple[dict, bool, dict, str, str]:
    from app import context
    from app.config import settings as cfg
    from app.services.sales_outreach import settings_for

    ctx = context.require()
    conf = settings(db)
    paused = bool(settings_for(db).get("global_pause"))
    channels = {"email": email_ready(), "whatsapp": whatsapp_ready()}
    base = f"{(cfg.env_value('public_app_url') or '').rstrip('/')}/workspace/{ctx.slug}"
    return conf, paused, channels, ctx.name or ctx.slug, base


def preview(db: Session) -> list[dict]:
    conf, paused, channels, workspace_name, base = _context(db)
    out = []
    now_local, now_utc = _now_local(), datetime.utcnow()
    for r in conf["recipients"]:
        items = work_for(db, r)
        history = (db.query(SalesReminder).filter(SalesReminder.recipient_key == r["id"]).order_by(SalesReminder.created_at.desc()).limit(30).all())
        decision = decide(r, items, history, conf, now_local=now_local, now_utc=now_utc, paused=paused, channels=channels)
        msg = message(r, items, workspace_name, base)
        channel = decision.get("channel") or r["preferred_channel"]
        out.append({"recipient": {k: r[k] for k in ("id", "name", "email", "whatsapp", "preferred_channel", "scope", "snoozed_until", "enabled")},
                    **decision, "channel": channel, "items": msg["items"], "subject": msg["subject"], "summary": msg["summary"],
                    "fingerprint": fingerprint(r, channel, msg) if items else "",
                    "last": [{"id": h.id, "day": h.day, "channel": h.channel, "status": h.status, "error": h.error,
                              "created_at": h.created_at.isoformat()} for h in history[:5]]})
    return out


# Sending


class Uncertain(RuntimeError):
    """The provider may or may not have taken the message (the answer was lost)."""


def whatsapp_number(values: dict) -> str:
    from app.clients.http import get

    version = str(values.get("api_version") or "v21.0").strip()
    if not re.match(r"^v\d{1,3}\.\d$", version):
        raise ValueError("The Graph API version looks like v21.0.")
    number_id = str(values.get("phone_number_id") or "").strip()
    if not number_id.isdigit():
        raise ValueError("The phone number ID is digits only (Meta → WhatsApp → API setup).")
    response = get(f"{GRAPH}/{version}/{number_id}", params={"fields": "display_phone_number"},
                   headers={"Authorization": f"Bearer {values.get('access_token') or ''}"}, timeout=TIMEOUT)
    if response.status_code in (401, 403):
        raise ValueError("Meta refused the access token.")
    if response.status_code >= 400:
        raise ValueError(f"Meta answered HTTP {response.status_code}. Check the phone number ID.")
    return str((response.json() or {}).get("display_phone_number") or "")


def _send_whatsapp(to: str, name: str, summary: str, url: str) -> str:
    from app.clients.http import post

    cfg = whatsapp_config()
    version = cfg["version"] if re.match(r"^v\d{1,3}\.\d$", cfg["version"]) else "v21.0"
    if not cfg["phone_number_id"].isdigit():
        raise RuntimeError("The WhatsApp phone number ID is not set up.")
    body = {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
            "template": {"name": cfg["template"], "language": {"code": cfg["language"]},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": name[:60]},
                                                                         {"type": "text", "text": summary[:900]},
                                                                         {"type": "text", "text": url[:500]}]}]}}
    try:
        response = post(f"{GRAPH}/{version}/{cfg['phone_number_id']}/messages", json=body,
                        headers={"Authorization": f"Bearer {cfg['access_token']}"}, timeout=TIMEOUT)
    except Exception as exc:
        if "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower():
            raise Uncertain("WhatsApp did not answer in time; the message may have gone.") from exc
        raise RuntimeError("WhatsApp could not be reached.") from exc
    if response.status_code >= 500:
        raise Uncertain(f"WhatsApp answered HTTP {response.status_code}; the message may have gone.")
    if response.status_code >= 400:
        try:
            detail = str(((response.json() or {}).get("error") or {}).get("message") or "")[:200]
        except ValueError:
            detail = ""
        raise RuntimeError(f"WhatsApp refused the message (HTTP {response.status_code}{': ' + detail if detail else ''}).")
    ids = (response.json() or {}).get("messages") or [{}]
    return str(ids[0].get("id") or "")


def _send_email(to: str, recipient: dict, msg: dict, workspace_name: str, idempotency: str, tenant: str) -> str:
    from app.services import bark

    try:
        # Plain text fields only (Bark templates take no lists): one "• title: detail" line per item.
        items_text = "\n".join(f"• {i['title']}: {i['detail']}" for i in msg["items"])[:4000]
        bark.send_template(to, "sales_reminder", {"name": recipient["name"], "workspace": workspace_name, "subject": msg["subject"],
                                                 "summary": msg["summary"], "items_text": items_text, "url": msg["url"]},
                           idempotency_key=idempotency, tenant=tenant)
    except bark.BarkUnavailable as exc:
        if "reached" in str(exc) or "HTTP 5" in str(exc):  # no answer, or a server error: it may have gone out
            raise Uncertain("The email service did not answer clearly; the email may have gone.") from exc
        raise RuntimeError(f"The email was not sent: {exc}") from exc
    return idempotency


def send(db: Session, recipient_id: str, expected_fingerprint: str, *, trigger: str = "manual") -> SalesReminder:
    """Send one recipient's reminder now. Caller commits nothing: this commits the reservation and the result."""
    from app import context

    conf, paused, channels, workspace_name, base = _context(db)
    recipient = next((r for r in conf["recipients"] if r["id"] == recipient_id), None)
    if recipient is None:
        raise ReminderRefused("Unknown recipient.")
    items = work_for(db, recipient)
    history = (db.query(SalesReminder).filter(SalesReminder.recipient_key == recipient_id).order_by(SalesReminder.created_at.desc()).limit(30).all())
    now_local = _now_local()
    decision = decide(recipient, items, history, conf, now_local=now_local, now_utc=datetime.utcnow(), paused=paused, channels=channels)
    # A person may send by hand outside the timing rules; every other rule (one a day, cooldown, uncertain) holds.
    timing_only = decision["decision"] == "wait" and (decision["reason"] in ("Outside working hours.", "Weekend.")
                                                      or decision["reason"].startswith("Goes out at"))
    if decision["decision"] != "ready" and not (trigger == "manual" and timing_only):
        raise ReminderRefused(decision["reason"])
    channel = decision["channel"]
    msg = message(recipient, items, workspace_name, base)
    if fingerprint(recipient, channel, msg) != expected_fingerprint:
        raise ReminderRefused("The reminder changed since the preview. Look at it again, then send.")
    day = now_local.date().isoformat()
    row = SalesReminder(recipient_key=recipient_id, recipient_name=recipient["name"], day=day, channel=channel, status="pending",
                        fingerprint=expected_fingerprint, work_signature=_signature(items), items=len(items), summary=msg["summary"],
                        trigger=trigger)
    from sqlalchemy import update

    failed_today = db.query(SalesReminder).filter(SalesReminder.recipient_key == recipient_id, SalesReminder.day == day,
                                                  SalesReminder.status == "failed").one_or_none()
    if failed_today is not None:
        # A definite failure today may be tried again: claim that row (only one claimer wins).
        claimed = db.execute(update(SalesReminder).where(SalesReminder.id == failed_today.id, SalesReminder.status == "failed")
                             .values(status="pending", channel=channel, fingerprint=expected_fingerprint, error="",
                                     work_signature=row.work_signature, items=row.items, summary=row.summary, trigger=trigger,
                                     updated_at=datetime.utcnow())).rowcount
        db.commit()
        if not claimed:
            raise ReminderRefused("Someone is sending today's reminder to this person right now.")
        db.expire(failed_today)
        row = db.get(SalesReminder, failed_today.id)
    else:
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            db.commit()  # reserved: no second send today, from any tab or the dispatcher
        except IntegrityError as exc:
            db.rollback()
            raise ReminderRefused("Someone already sent today's reminder to this person.") from exc
    try:
        if channel == "whatsapp":
            row.provider_ref = _send_whatsapp(recipient["whatsapp"], recipient["name"], msg["summary"], msg["url"])
        else:
            row.provider_ref = _send_email(recipient["email"], recipient, msg, workspace_name,
                                           f"sales-reminder:{context.require().id}:{recipient_id}:{day}", context.require().slug)
        row.status = "accepted"
    except Uncertain as exc:
        row.status, row.error = "unknown", str(exc)[:500]
    except Exception as exc:
        from app.errors import error_detail

        row.status, row.error = "failed", error_detail(exc, 500)
    row.updated_at = datetime.utcnow()
    db.commit()
    return row


def resolve(db: Session, reminder_id: int, status: str, note: str, user_id: int | None) -> SalesReminder:
    row = db.get(SalesReminder, reminder_id)
    if row is None:
        raise ReminderRefused("Unknown reminder.")
    if row.status not in ("pending", "unknown"):
        raise ReminderRefused("Only an uncertain delivery is resolved by hand.")
    if datetime.utcnow() - row.created_at < RESOLVE_AFTER:
        raise ReminderRefused("Wait two minutes: the provider may still answer.")
    if status not in ("accepted", "failed"):
        raise ReminderRefused("Say whether it arrived (accepted) or not (failed).")
    if len(note.strip()) < 10:
        raise ReminderRefused("Say what you checked (at least 10 characters).")
    row.status, row.resolved_note, row.resolved_by_user_id, row.updated_at = status, note.strip()[:2000], user_id, datetime.utcnow()
    return row


def dispatch(db: Session) -> dict:
    """The scheduled run: send to every ready recipient (each decides on its own; one failure never stops the rest)."""
    sent, waiting, problems = 0, 0, []
    for item in preview(db):
        if item["decision"] != "ready":
            waiting += 1
            continue
        try:
            row = send(db, item["recipient"]["id"], item["fingerprint"], trigger="schedule")
            sent += row.status == "accepted"
            if row.status != "accepted":
                problems.append(f"{item['recipient']['name']}: {row.status} {row.error}".strip())
        except ReminderRefused as exc:
            db.rollback()
            problems.append(f"{item['recipient']['name']}: {exc}")
    return {"ok": True, "status": "done", "sent": sent, "waiting": waiting, "problems": problems[:20]}
