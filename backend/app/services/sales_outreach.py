"""Outreach rules (docs/sales-deal-desk-plan.md, phase 4; the Deal Desk's nurture, readiness, coordination and
today rules). Everything here is plain code: the model proposes steps (services/sales_planning.py), these rules decide
what may be planned, when a step is ready, and what a reported outcome changes. Loop never sends anything: a person
copies a step, sends it themselves and reports it.

- Window: a plan covers `horizon_days` (7-180, default 120) from its start; step `day` 1 is the start date; a step is
  due at the workspace's local `due_time` on its day.
- Batch: at most `batch_size` (5) external steps per batch, Marketing included. The personal budget is `max_touches`
  (1-24) minus the non-Marketing steps reported sent in the window; Marketing has no budget but uses batch places.
  A batch review follows the last external step by 3 days; a step reaching the window's end becomes the internal
  "park, qualify or close" decision (`ends_sequence`). A batch never extends itself: the next one needs every
  external step accounted for (sent or skipped) and a confirmed "no reply" (`continue_batch`), or a reply.
- Stopped deals (paused, archived, opted out, rejected, won, lost) get internal work only.
- Readiness (`readiness`): every reason a step cannot be reviewed or copied now (global pause, paused, suppressed,
  missing or unconfirmed recipient, bad address, empty message, unconfirmed conditions or dependencies, a stale
  plan, its day not reached or passed, an unmet trigger, Marketing or Founder not allowed, "attached" without an
  attachment, another deal touching the same people that day without confirmation).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.models import (SalesAssessment, SalesAttentionReview, SalesConfig, SalesContact, SalesDeal, SalesIssue, SalesOutcome,
                        SalesPerson, SalesPlan, SalesSource, SalesSuppression, SalesTask)

ROLES = ("salesperson", "founder", "marketing")
CHANNELS = ("email", "whatsapp", "call", "internal")
PURPOSES = ("follow_up", "conditional_nurture", "customer_request", "customer_response", "milestone_support",
            "internal_commitment", "customer_commitment")
TOPICS = ("deal_progress", "product_education", "feature_update", "event_insight", "industry_insight", "customer_story",
          "relationship")
APPROACHES = ("original", "reuse", "adapt")
TRIGGERS = ("planned", "no_response", "after_reply", "internal")
OUTCOMES = ("reply", "conversation", "no_response", "sent", "complete", "skipped", "defer", "opt_out", "rejected")
ACTIVE = ("open", "reviewed")          # steps still to do
OPEN_STATES = ("open", "reviewed", "held")
DONE = ("done", "sent", "skipped")
PURPOSE_RANK = {"customer_request": 0, "customer_response": 2, "milestone_support": 3}
DEFAULTS = {"horizon_days": 120, "max_touches": 24, "batch_size": 5, "due_time": "10:00", "founder_enabled": True, "silence_limit": 2,
            "marketing_permission": "unknown", "signature": "",
            "roles": {"salesperson": {"label": "Salesperson"}, "founder": {"label": "Founder", "name": "", "email": ""},
                      "marketing": {"label": "Marketing", "name": "", "email": "", "whatsapp": ""}}}
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
E164 = re.compile(r"^\+[1-9]\d{7,14}$")
ATTACH = re.compile(r"\b(attach(ed|ment|ing)?|enclos(ed|ure))\b", re.I)
TERMINAL_STAGE = re.compile(r"\b(won|lost)\b", re.I)
REVIEW_GAP = 3
FUTURE_TOLERANCE = timedelta(seconds=60)
COORDINATION_DAYS = 30
COORDINATION_LIMIT = 40


class OutreachRefused(ValueError):
    """A rule refused the change; the message says why (shown as it is)."""


class RevisionConflict(RuntimeError):
    """Someone (or a run) changed the deal since it was read."""


# Settings and dates


def _today() -> date:
    from app.services.time_window import now_local

    return now_local().date()


def today_str() -> str:
    return _today().isoformat()


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def clean_settings(values: dict, *, partial: bool = False) -> dict:
    """Validated outreach settings (workspace defaults, or a deal's overrides with `partial`)."""
    out: dict = {}
    for key, low, high in (("horizon_days", 7, 180), ("max_touches", 1, 24), ("batch_size", 1, 5), ("silence_limit", 1, 5)):
        if key in values and values[key] is not None:
            try:
                number = int(values[key])
            except (TypeError, ValueError) as exc:
                raise OutreachRefused(f"{key.replace('_', ' ')} must be a number.") from exc
            if not low <= number <= high:
                raise OutreachRefused(f"{key.replace('_', ' ').capitalize()} must be between {low} and {high}.")
            out[key] = number
    if "due_time" in values and values["due_time"]:
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", str(values["due_time"])):
            raise OutreachRefused("Due time must look like 10:00.")
        out["due_time"] = str(values["due_time"])
    if "founder_enabled" in values and values["founder_enabled"] is not None:
        out["founder_enabled"] = bool(values["founder_enabled"])
    if "marketing_permission" in values and values["marketing_permission"]:
        if values["marketing_permission"] not in ("unknown", "allowed", "not_allowed"):
            raise OutreachRefused("Marketing permission must be unknown, allowed or not allowed.")
        out["marketing_permission"] = values["marketing_permission"]
    if "signature" in values and values["signature"] is not None:
        out["signature"] = str(values["signature"])[:2000]
    if "start_date" in values and values["start_date"] is not None:
        if values["start_date"] and _day(str(values["start_date"])) is None:
            raise OutreachRefused("Start date must be a date.")
        out["start_date"] = str(values["start_date"])
    if "roles" in values and isinstance(values["roles"], dict):
        roles: dict = {}
        for role in ROLES:
            given = values["roles"].get(role) or {}
            if not isinstance(given, dict):
                continue
            item = {k: str(given.get(k) or "").strip()[:200] for k in ("label", "name", "email", "whatsapp") if k in given}
            if item.get("email") and not EMAIL.match(item["email"]):
                raise OutreachRefused(f"The {role} email is not valid.")
            if item.get("whatsapp") and not E164.match(item["whatsapp"]):
                raise OutreachRefused(f"The {role} WhatsApp number must look like +15550001234.")
            roles[role] = item
        out["roles"] = roles
    if not partial:
        out = {**DEFAULTS, **out, "roles": {r: {**DEFAULTS["roles"][r], **(out.get("roles") or {}).get(r, {})} for r in ROLES}}
    return out


def settings_for(db: Session, deal: SalesDeal | None = None) -> dict:
    """Workspace defaults, then the deal's overrides."""
    config = db.query(SalesConfig).first()
    stored = dict((config.outreach if config else {}) or {})
    merged = {**DEFAULTS, **{k: v for k, v in stored.items() if k != "roles"}}
    merged["roles"] = {r: {**DEFAULTS["roles"][r], **((stored.get("roles") or {}).get(r) or {})} for r in ROLES}
    if deal is not None:
        own = dict(deal.plan_settings or {})
        merged.update({k: v for k, v in own.items() if k != "roles"})
        for role, values in (own.get("roles") or {}).items():
            if role in ROLES:
                merged["roles"][role] = {**merged["roles"][role], **values}
    merged["global_pause"] = bool(config.global_pause) if config else False
    return merged


def window(plan: SalesPlan | None, settings: dict) -> tuple[date, date]:
    if plan is not None and plan.start_date:
        start = _day(plan.start_date) or _today()
        return start, start + timedelta(days=plan.horizon_days - 1)
    today = _today()
    start = _day(str(settings.get("start_date") or "")) or today
    if (today - start).days >= int(settings["horizon_days"]):
        start = today  # a start date whose window already ended never makes an empty plan: the new window starts today
    return start, start + timedelta(days=int(settings["horizon_days"]) - 1)


def stopped(deal: SalesDeal) -> str:
    """Why the deal gets internal work only ("" when outreach may continue)."""
    if deal.archived:
        return "The deal is archived."
    if deal.paused:
        return f"The deal is paused{f' until {deal.review_date}' if deal.review_date else ''}."
    if deal.nurture_stopped:
        return "Outreach was stopped (opt-out, rejection or the end-of-window decision)."
    if TERMINAL_STAGE.search(deal.stage or ""):
        return f"The deal is {deal.stage}."
    left = left_pipeline(deal)
    if left:
        return left
    return ""


def left_pipeline(deal: SalesDeal) -> str:
    """A HubSpot deal now in another pipeline than the one the team tracks (moved to renewals, support, a dormant
    pipeline...): it gets a hold, not a fresh touch, until a person looks."""
    from sqlalchemy.orm import object_session

    pipeline = str((deal.hubspot or {}).get("pipeline") or "")
    if not deal.hubspot_deal_id or not pipeline:
        return ""
    session = object_session(deal)
    if session is None:
        return ""
    if "sales_tracked_pipeline" not in session.info:  # once per session: many deals are checked in one request
        config = session.query(SalesConfig.pipeline_id).first()
        session.info["sales_tracked_pipeline"] = str(config[0] or "") if config else ""
    tracked = session.info["sales_tracked_pipeline"]
    if tracked and pipeline != tracked:
        label = (deal.hubspot or {}).get("pipeline_label") or pipeline
        return f"The deal moved to another HubSpot pipeline ({label}). Check it before any outreach."
    return ""


def check_revision(deal: SalesDeal, revision: int | None) -> None:
    if revision is not None and int(revision) != int(deal.revision or 0):
        raise RevisionConflict("This deal changed since you opened it. Reload, check the change, then try again.")


def bump(deal: SalesDeal) -> None:
    deal.revision = int(deal.revision or 0) + 1
    deal.updated_at = datetime.utcnow()


def log(task: SalesTask, event: str, by: str = "", note: str = "") -> None:
    limit = 4000 if event == "previous_copy" else 500
    task.history = (list(task.history or []) + [{"at": datetime.utcnow().isoformat(timespec="seconds"), "event": event,
                                                 "by": by[:200], "note": note[:limit]}])[-50:]


def active_plan(db: Session, deal_id: int) -> SalesPlan | None:
    return (db.query(SalesPlan).filter(SalesPlan.deal_id == deal_id, SalesPlan.status == "active")
            .order_by(SalesPlan.version.desc()).first())


# Coordination across deals


def _phone(value: str) -> str:
    digits = re.sub(r"[^\d+]", "", value or "")
    return digits if E164.match(digits) else ""


def peers(db: Session, deal: SalesDeal) -> list[int]:
    """Other open deals of the same account, or sharing a contact's email or phone (never their transcripts)."""
    emails = {e.lower() for (e,) in db.query(SalesContact.email).filter(SalesContact.deal_id == deal.id, SalesContact.email != "").all()}
    phones = {p for (p,) in db.query(SalesContact.phone).filter(SalesContact.deal_id == deal.id, SalesContact.phone != "").all()}
    query = db.query(SalesDeal.id).filter(SalesDeal.id != deal.id, SalesDeal.archived.is_(False))
    same = {d for (d,) in query.filter(SalesDeal.account_key == deal.account_key).all()} if deal.account_key else set()
    # Only real shared addresses: an empty email or phone never links two deals.
    links = []
    if emails:
        links.append(and_(SalesContact.email != "", func.lower(SalesContact.email).in_(emails)))
    if phones:
        links.append(and_(SalesContact.phone != "", SalesContact.phone.in_(phones)))
    if links:
        shared = db.query(SalesContact.deal_id).filter(SalesContact.deal_id != deal.id, or_(*links)).distinct().all()
        same |= {d for (d,) in shared}
    if not same:
        return []
    return [d for (d,) in query.filter(SalesDeal.id.in_(same)).all()]


def peer_activity(db: Session, deal: SalesDeal) -> dict:
    """Other deals' open external steps and their sends of the last COORDINATION_DAYS days (at most
    COORDINATION_LIMIT, newest first; `partial` when more exist)."""
    ids = peers(db, deal)
    if not ids:
        return {"activities": [], "partial": False, "peer_deals": 0}
    since = datetime.utcnow() - timedelta(days=COORDINATION_DAYS)
    rows = (db.query(SalesTask.deal_id, SalesTask.due_date, SalesTask.recipient_email, SalesTask.recipient_name, SalesTask.channel,
                     SalesTask.status, SalesTask.title, SalesTask.reported_at)
            .filter(SalesTask.deal_id.in_(ids), SalesTask.kind == "external",
                    or_(SalesTask.status.in_(OPEN_STATES), (SalesTask.status == "sent") & (SalesTask.reported_at >= since)))
            .order_by(SalesTask.due_date.desc()).limit(COORDINATION_LIMIT + 1).all())
    activities = [{"deal_id": d, "day": due or (rep.date().isoformat() if rep else ""), "recipient": (email or "").lower(),
                   "recipient_name": name, "channel": channel, "status": status, "title": title}
                  for d, due, email, name, channel, status, title, rep in rows[:COORDINATION_LIMIT]]
    return {"activities": activities, "partial": len(rows) > COORDINATION_LIMIT, "peer_deals": len(ids)}


def coordination_warnings(task: SalesTask, activity: dict) -> list[str]:
    """Same-day touches of another deal on the same person (or both unknown), at most 3."""
    out = []
    for a in activity.get("activities") or []:
        if not task.due_date or a["day"] != task.due_date:
            continue
        same = bool(task.recipient_email and a["recipient"] == task.recipient_email.lower()) or \
               bool(task.recipient_name and a["recipient_name"] and a["recipient_name"].lower() == task.recipient_name.lower())
        if same:
            out.append(f"Another deal of this account also has “{a['title'][:80]}” ({a['channel']}) on {a['day']}.")
    return out[:3]


# Readiness


@dataclass
class Context:
    """What readiness needs, loaded once for many steps: each deal's own settings, its plans, whether its
    understanding is stale, and its replies and no-reply outcomes."""
    today: str
    settings: dict
    suppressed: set[str]
    plans: dict[int, SalesPlan] = field(default_factory=dict)
    stale_deals: set[int] = field(default_factory=set)
    outcomes: dict[int, list[SalesOutcome]] = field(default_factory=dict)
    deal_settings: dict[int, dict] = field(default_factory=dict)
    assets: dict[int, object] = field(default_factory=dict)  # library files the steps attach
    whatsapp_ok: dict[int, set[str]] = field(default_factory=dict)  # per deal: numbers whose owner agreed to WhatsApp

    def settings_of(self, deal: SalesDeal) -> dict:
        return self.deal_settings.get(deal.id) or self.settings

    def latest_since(self, deal_id: int, since: datetime | None) -> SalesOutcome | None:
        """The deal's latest reply, conversation or no-reply after `since` (a plan's creation)."""
        found = [o for o in self.outcomes.get(deal_id, []) if since is None or o.occurred_at >= since]
        return found[-1] if found else None


def phone_key(number: str) -> str:
    """A phone number compared by its digits only (+, spaces, dashes and brackets ignored)."""
    return re.sub(r"\D", "", number or "")


def suppressions(db: Session) -> set[str]:
    return {v for (v,) in db.query(SalesSuppression.value).all()}


def load_context(db: Session, tasks: list[SalesTask]) -> Context:
    deal_ids = {t.deal_id for t in tasks}
    plan_ids = {t.plan_id for t in tasks if t.plan_id}
    ctx = Context(today=today_str(), settings=settings_for(db), suppressed=suppressions(db))
    for deal in db.query(SalesDeal).filter(SalesDeal.id.in_(deal_ids or {0})).all():
        if deal.plan_settings:
            ctx.deal_settings[deal.id] = settings_for(db, deal)
    attached = {a for t in tasks for a in (t.attachments or []) if isinstance(a, int)}
    if attached:
        from app.models import SalesAsset

        ctx.assets = {a.id: a for a in db.query(SalesAsset).filter(SalesAsset.id.in_(attached)).all()}
    if plan_ids:
        ctx.plans = {p.id: p for p in db.query(SalesPlan).filter(SalesPlan.id.in_(plan_ids)).all()}
    if any(t.channel == "whatsapp" for t in tasks):
        from app.models import SalesPerson

        for deal_id, *numbers in db.query(SalesContact.deal_id, SalesContact.phone, SalesContact.mobile).filter(
                SalesContact.deal_id.in_(deal_ids), SalesContact.whatsapp_consent.is_(True)).all():
            ctx.whatsapp_ok.setdefault(deal_id, set()).update(phone_key(n) for n in numbers if n)
        for deal_id, number in db.query(SalesPerson.deal_id, SalesPerson.phone).filter(
                SalesPerson.deal_id.in_(deal_ids), SalesPerson.whatsapp_consent.is_(True)).all():
            if number:
                ctx.whatsapp_ok.setdefault(deal_id, set()).add(phone_key(number))
    if deal_ids:
        latest = (db.query(SalesAssessment.deal_id, func.max(SalesAssessment.version)).filter(SalesAssessment.deal_id.in_(deal_ids))
                  .group_by(SalesAssessment.deal_id).subquery())
        ctx.stale_deals = {d for (d,) in db.query(SalesAssessment.deal_id).join(
            latest, (SalesAssessment.deal_id == latest.c.deal_id) & (SalesAssessment.version == latest.c[1]))
            .filter(SalesAssessment.status == "stale").all()}
        for outcome in (db.query(SalesOutcome).filter(SalesOutcome.deal_id.in_(deal_ids), SalesOutcome.type.in_(("reply", "conversation", "no_response")))
                        .order_by(SalesOutcome.occurred_at.asc()).all()):
            ctx.outcomes.setdefault(outcome.deal_id, []).append(outcome)
    return ctx


def _attachment_versions(task: SalesTask, ctx: Context) -> dict[str, int]:
    return {str(a): int(getattr(ctx.assets.get(a), "version", 0) or 0) for a in task.attachments or []}


def readiness(task: SalesTask, deal: SalesDeal, ctx: Context, settings: dict | None = None) -> list[str]:
    """Every reason this step cannot be reviewed or copied now (empty = ready)."""
    s = settings or ctx.settings_of(deal)
    reasons: list[str] = []
    if task.status not in ACTIVE:
        return [{"held": f"On hold: {task.hold_reason or 'waiting'}", "superseded": "Replaced by a newer plan."}.get(task.status, "Already done.")]
    if s.get("global_pause"):
        reasons.append("Outreach is paused for the whole workspace (Settings → Sales).")
    if deal.archived:
        reasons.append("The deal is archived.")
    elif deal.paused:
        reasons.append(f"The deal is paused{f' until {deal.review_date}' if deal.review_date else ''}.")
    if deal.account_key and deal.account_key.lower() in ctx.suppressed:
        reasons.append("This account must not be contacted (suppression list).")
    if task.kind == "external":
        # Every customer message, a person's own included: only shareable files go out, and nothing claims one.
        from app.services.sales_library import eligible

        if ATTACH.search(task.body or "") and not task.attachments:
            reasons.append("The message mentions an attachment, but nothing approved is attached.")
        for asset_id in task.attachments or []:
            problem = eligible(ctx.assets.get(asset_id), ctx.today)
            if problem:
                reasons.append(f"Attachment: {problem}")
        if (task.channel == "whatsapp" and task.recipient_phone
                and phone_key(task.recipient_phone) not in ctx.whatsapp_ok.get(deal.id, set())):
            # A phone number is not consent (the handover): a person confirms this person agreed to WhatsApp.
            reasons.append("Confirm this person agreed to WhatsApp messages (on their contact or person card).")
        approved_files = (task.approval or {}).get("attachments")
        if task.status == "reviewed" and approved_files is not None and approved_files != _attachment_versions(task, ctx):
            reasons.append("An attached file changed after the review. Review the step again.")
    if task.kind == "external" and task.origin != "plan":
        pass  # a person's own task (also the ones from before plans existed): only the checks above and below apply
    elif task.kind == "external":
        if deal.nurture_stopped:
            reasons.append("Outreach was stopped for this deal.")
        if not (task.body or "").strip() and task.channel != "call":
            reasons.append("The message is empty.")
        if task.channel == "email":
            if not task.recipient_email:
                reasons.append("No recipient email.")
            elif not EMAIL.match(task.recipient_email):
                reasons.append("The recipient email is not valid.")
        elif task.channel in ("whatsapp", "call"):
            if not task.recipient_phone:
                reasons.append("No recipient phone number.")
            elif not E164.match(task.recipient_phone):
                reasons.append("The phone number must be in international form (+ and digits).")
        if task.recipient_email.lower() in ctx.suppressed or (task.recipient_phone and task.recipient_phone in ctx.suppressed):
            reasons.append("This person must not be contacted (suppression list).")
        if not task.recipient_confirmed:
            reasons.append("Confirm the recipient.")
        if task.sender_role == "marketing":
            if s.get("marketing_permission") != "allowed":
                reasons.append("Marketing may not contact this deal (plan settings).")
            role = (s.get("roles") or {}).get("marketing") or {}
            if not (role.get("whatsapp") if task.channel == "whatsapp" else role.get("email")):
                reasons.append("Marketing's shared sender is not set (Settings → Sales → Outreach).")
        if task.sender_role == "founder":
            if not s.get("founder_enabled", True):
                reasons.append("The founder takes no part in this plan (plan settings).")
            elif not task.conditions_confirmed:
                reasons.append("Coordinate the founder's message with the salesperson, then confirm the conditions.")
        plan = ctx.plans.get(task.plan_id or 0)
        if task.origin == "plan" and (plan is None or plan.status != "active"):
            reasons.append("This plan was replaced. Plan again.")
        if task.origin == "plan" and deal.id in ctx.stale_deals:
            reasons.append("The deal's understanding is out of date. Prepare again before sending.")
        if task.due_date:
            if task.due_date > ctx.today:
                reasons.append(f"Planned for {task.due_date}.")
            elif task.due_date < ctx.today:
                reasons.append(f"Its day ({task.due_date}) has passed. Move it to a new day or plan again.")
        # Only what happened after this plan was made counts (an old no-reply or reply never releases new steps).
        last = ctx.latest_since(deal.id, plan.created_at if plan is not None else None)
        if task.trigger == "no_response" and not (last and last.type == "no_response"):
            reasons.append("Waits until someone confirms there was no reply.")
        if task.trigger == "after_reply" and not (last and last.type in ("reply", "conversation")):
            reasons.append("Waits for the customer's reply.")
    if (task.conditions or "").strip() and not task.conditions_confirmed:
        reasons.append("Confirm the conditions.")
    if (task.dependencies or "").strip() and not task.dependencies_confirmed:
        reasons.append("Confirm the dependencies.")
    if task.coordination and not task.conditions_confirmed:
        reasons.append("Another deal touches the same people that day: confirm the conditions after checking.")
    return list(dict.fromkeys(reasons))


# Scheduling a plan's steps


@dataclass
class Proposed:
    title: str
    kind: str
    channel: str
    sender_role: str
    day: int
    recipient_name: str = ""
    subject: str = ""
    body: str = ""
    cta: str = ""
    purpose: str = "follow_up"
    topic_type: str = "deal_progress"
    content_approach: str = "original"
    trigger: str = "planned"
    reason: str = ""
    conditions: str = ""
    do_not_send: str = ""
    dependencies: str = ""
    branches: str = ""
    evidence: list = field(default_factory=list)
    attachments: list = field(default_factory=list)


def _recipient(db: Session, deal: SalesDeal, name: str) -> tuple[str, str, str]:
    """(name, email, phone) of a customer person on the deal by name, else ("", "", "")."""
    key = " ".join((name or "").lower().split())
    if not key:
        return "", "", ""
    for person in db.query(SalesPerson).filter(SalesPerson.deal_id == deal.id, SalesPerson.affiliation != "own_team").all():
        if " ".join(person.name.lower().split()) == key:
            phone = person.phone
            if not phone and person.contact_id:
                contact = db.get(SalesContact, person.contact_id)
                phone = contact.phone if contact else ""
            return person.name, person.email, _phone(phone)
    for contact in db.query(SalesContact).filter(SalesContact.deal_id == deal.id).all():
        if " ".join(contact.name.lower().split()) == key:
            return contact.name, contact.email, _phone(contact.phone)
    return name[:200], "", ""


def _sender(deal: SalesDeal, role: str, settings: dict, channel: str) -> tuple[str, str]:
    """(owner name, owner email) for a step's sender role."""
    roles = settings.get("roles") or {}
    if role == "founder":
        return str(roles.get("founder", {}).get("name") or roles.get("founder", {}).get("label") or "Founder"), str(roles.get("founder", {}).get("email") or "")
    if role == "marketing":
        r = roles.get("marketing", {})
        return str(r.get("name") or r.get("label") or "Marketing"), str(r.get("email") or "")
    return deal.owner_name, deal.owner_email


def sent_personal(db: Session, deal: SalesDeal, start: date, end: date) -> int:
    return db.query(func.count(SalesTask.id)).filter(
        SalesTask.deal_id == deal.id, SalesTask.status == "sent", SalesTask.sender_role != "marketing",
        SalesTask.due_date >= start.isoformat(), SalesTask.due_date <= end.isoformat()).scalar() or 0


def schedule(db: Session, deal: SalesDeal, plan: SalesPlan, proposed: list[Proposed], settings: dict, *, first_day: int = 1,
             by: str = "") -> tuple[list[SalesTask], list[dict]]:
    """Turn proposed steps into dated tasks under the rules; returns (tasks, omitted with reasons). Caller commits."""
    start, end = window(plan, settings)
    today = _today()
    why_stopped = stopped(deal)
    budget = int(settings["max_touches"]) - sent_personal(db, deal, start, end)
    # A re-plan inside the same batch keeps the places the batch already used.
    used = (db.query(func.count(SalesTask.id)).join(SalesPlan, SalesPlan.id == SalesTask.plan_id)
            .filter(SalesPlan.deal_id == deal.id, SalesPlan.batch_number == plan.batch_number, SalesPlan.id != plan.id,
                    SalesTask.kind == "external", SalesTask.status == "sent").scalar() or 0)
    places = max(0, int(settings["batch_size"]) - used)
    activity = peer_activity(db, deal)
    tasks: list[SalesTask] = []
    omitted: list[dict] = []
    last_external: date | None = None
    for item in sorted(proposed, key=lambda p: (p.day, p.kind != "external")):
        due = start + timedelta(days=max(1, item.day) - 1)
        if item.day < first_day or due < today:
            omitted.append({"title": item.title, "reason": "Its day has already passed."})
            continue
        if due > end:
            omitted.append({"title": item.title, "reason": "After the end of the plan window."})
            continue
        if item.kind == "external":
            if why_stopped:
                omitted.append({"title": item.title, "reason": why_stopped})
                continue
            if item.sender_role == "marketing" and settings.get("marketing_permission") == "not_allowed":
                omitted.append({"title": item.title, "reason": "Marketing may not contact this deal."})
                continue
            if item.sender_role == "founder" and not settings.get("founder_enabled", True):
                omitted.append({"title": item.title, "reason": "The founder takes no part in this plan."})
                continue
            if places <= 0:
                omitted.append({"title": item.title, "reason": f"The batch already has {settings['batch_size']} external steps."})
                continue
            if item.sender_role != "marketing":
                if budget <= 0:
                    omitted.append({"title": item.title, "reason": "The personal touch budget for this window is used up."})
                    continue
                budget -= 1
            places -= 1
            last_external = due if last_external is None or due > last_external else last_external
        owner_name, owner_email = _sender(deal, item.sender_role, settings, item.channel)
        name, email, phone = _recipient(db, deal, item.recipient_name) if item.kind == "external" else ("", "", "")
        body, dependencies, conditions = item.body, item.dependencies, item.conditions
        signature = str(settings.get("signature") or "").strip()
        if item.kind == "external" and item.channel == "email" and item.sender_role == "salesperson" and signature \
                and signature not in (body or ""):
            body = f"{(body or '').rstrip()}\n\n{signature}"  # the workspace's signature on the salesperson's emails
        if item.kind == "external" and ATTACH.search(body or "") and not item.attachments:
            dependencies = (dependencies + "\n" if dependencies else "") + "Attach an approved file before sending, or remove the mention."
        task = SalesTask(deal_id=deal.id, plan_id=plan.id, origin="plan", kind=item.kind, title=item.title[:300],
                         channel=item.channel if item.kind == "external" else "internal", due_date=due.isoformat(),
                         owner_name=(owner_name or "")[:200], owner_email=(owner_email or "")[:320], sender_role=item.sender_role,
                         recipient_name=name, recipient_email=email.lower(), recipient_phone=phone, subject=item.subject[:300],
                         body=body, cta=item.cta, purpose=item.purpose, topic_type=item.topic_type,
                         content_approach=item.content_approach, day=(due - start).days + 1, trigger=item.trigger,
                         reason=item.reason, conditions=conditions, do_not_send=item.do_not_send, dependencies=dependencies,
                         branches=item.branches, evidence=item.evidence, attachments=list(item.attachments or []), approval={}, status="open",
                         recipient_confirmed=False, conditions_confirmed=False, dependencies_confirmed=False, version=1,
                         history=[], coordination=[], note="", hold_reason="", reported_text="", batch_review=False,
                         ends_sequence=False)
        task.coordination = coordination_warnings(task, activity) if item.kind == "external" else []
        log(task, "planned", by)
        db.add(task)
        tasks.append(task)
    if last_external is not None:
        review = last_external + timedelta(days=REVIEW_GAP)
        ends = review >= end
        review = min(review, end)
        task = SalesTask(deal_id=deal.id, plan_id=plan.id, origin="plan", kind="internal", channel="internal",
                         title=("End-of-sequence decision: park, qualify or close" if ends else
                                "Batch review: check responses before asking for more"),
                         due_date=review.isoformat(), owner_name=deal.owner_name, owner_email=deal.owner_email,
                         sender_role="salesperson", day=(review - start).days + 1, trigger="internal", status="open",
                         batch_review=True, ends_sequence=ends, body="", note="", evidence=[], attachments=[], approval={},
                         coordination=[], history=[], version=1, purpose="internal_commitment", hold_reason="", reported_text="")
        log(task, "planned", by)
        db.add(task)
        tasks.append(task)
    db.flush()
    return tasks, omitted


def supersede_open_steps(db: Session, deal: SalesDeal, by: str = "") -> int:
    """A new plan replaces the old plan's steps nobody did (sent and done ones stay as history)."""
    count = 0
    for task in db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.origin == "plan",
                                           SalesTask.status.in_(OPEN_STATES)).all():
        task.status, task.approval = "superseded", {}
        log(task, "superseded", by)
        count += 1
    db.query(SalesPlan).filter(SalesPlan.deal_id == deal.id, SalesPlan.status == "active").update(
        {SalesPlan.status: "superseded"}, synchronize_session=False)
    return count


def hold_open_steps(db: Session, deal: SalesDeal, reason: str, by: str = "") -> int:
    """New customer context: unsent plan steps wait for a plan review (approvals are cleared)."""
    count = 0
    for task in db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.origin == "plan", SalesTask.kind == "external",
                                           SalesTask.status.in_(ACTIVE)).all():
        task.status, task.hold_reason, task.approval = "held", reason[:300], {}
        log(task, "held", by, reason)
        count += 1
    return count


# Batch state and continuation


def batch_state(db: Session, deal: SalesDeal) -> dict:
    plan = active_plan(db, deal.id)
    if plan is None:
        return {"plan_id": None, "external": 0, "accounted": 0, "completed": False, "outstanding": []}
    external = db.query(SalesTask).filter(SalesTask.plan_id == plan.id, SalesTask.kind == "external").all()
    outstanding = [t for t in external if t.status not in DONE and t.status != "superseded"]
    return {"plan_id": plan.id, "batch_number": plan.batch_number, "external": len(external),
            "accounted": len(external) - len(outstanding), "completed": bool(external) and not outstanding,
            "outstanding": [t.id for t in outstanding], "window_ended": plan.end_date < today_str()}


def continue_batch(db: Session, deal: SalesDeal, updates: list[dict], *, confirm_no_reply: bool, revision: int | None,
                   user_id: int | None, by: str) -> dict:
    """Account for the batch (each outstanding external step sent or skipped), confirm no reply, and ask for the next
    batch, in one check. Caller commits and queues the planning run."""
    check_revision(deal, revision)
    if not confirm_no_reply:
        raise OutreachRefused("Confirm that the customer did not reply. A reply goes in as an outcome instead.")
    if stopped(deal):
        raise OutreachRefused(stopped(deal))
    plan = active_plan(db, deal.id)
    if plan is None:
        raise OutreachRefused("There is no plan to continue.")
    if plan.end_date < today_str():
        raise OutreachRefused("The plan window has ended. Decide to park, qualify or close the deal.")
    if deal.next_batch_requested:
        raise OutreachRefused("The next batch is already being planned.")
    if len(updates) > int(plan.batch_size):
        raise OutreachRefused("Too many updates for one batch.")
    state = batch_state(db, deal)
    by_id = {u.get("task_id"): u for u in updates}
    if len(by_id) != len(updates):
        raise OutreachRefused("Each step can be reported once.")
    unknown = set(by_id) - set(state["outstanding"])
    if unknown:
        raise OutreachRefused("Only this batch's open external steps can be reported here.")
    missing = set(state["outstanding"]) - set(by_id)
    if missing:
        raise OutreachRefused("Report every open step of this batch as sent or skipped first.")
    for task_id, update in by_id.items():
        task = db.get(SalesTask, task_id)
        status = update.get("status")
        if status not in ("sent", "skipped"):
            raise OutreachRefused("Each step is either sent or skipped.")
        if status == "skipped" and not str(update.get("note") or "").strip():
            raise OutreachRefused("Say why a step was skipped.")
        apply_event(db, deal, task, "reported_sent" if status == "sent" else "skip", text=str(update.get("text") or ""),
                    note=str(update.get("note") or ""), user_id=user_id, by=by, bump_revision=False)
    record_outcome(db, deal, "no_response", note="No reply after the batch (confirmed).", user_id=user_id, by=by, bump_revision=False)
    deal.next_batch_requested = True
    bump(deal)
    return batch_state(db, deal)


# Step events


def apply_event(db: Session, deal: SalesDeal, task: SalesTask, event: str, *, text: str = "", note: str = "",
                snooze_to: str = "", user_id: int | None = None, by: str = "", ctx: Context | None = None,
                bump_revision: bool = True, occurred_at: datetime | None = None) -> SalesTask:
    """review | copied | opened | reported_sent | complete | skip | snooze | reopen. Caller commits."""
    now = datetime.utcnow()
    if event in ("review", "copied", "opened"):
        ctx = ctx or load_context(db, [task])
        reasons = readiness(task, deal, ctx, settings_for(db, deal))
        if reasons:
            raise OutreachRefused("Not ready: " + " ".join(reasons[:4]))
        if event == "review":
            if task.kind != "external":
                raise OutreachRefused("Only a message to the customer is reviewed.")
            task.status = "reviewed"
            task.approval = {"version": task.version, "by": by[:200], "at": now.isoformat(timespec="seconds"),
                             "recipient": task.recipient_email or task.recipient_phone, "subject": task.subject,
                             # who sends it, how and when, as checked (the handover's review snapshot)
                             "sender_role": task.sender_role, "owner": task.owner_email or task.owner_name, "channel": task.channel,
                             "due_date": task.due_date,
                             "body_hash": hashlib.sha256((task.body or "").encode("utf-8")).hexdigest(),
                             "attachments": _attachment_versions(task, ctx)}  # the files as they were when checked
        log(task, event, by)
        if event in ("copied", "opened"):
            bump_revision = False  # only a log line: nobody else's change is invalidated
    elif event == "reported_sent":
        if task.kind != "external":
            raise OutreachRefused("Only a message to the customer is reported as sent; mark internal work done.")
        if task.status not in OPEN_STATES:
            raise OutreachRefused("This step is not open.")
        when = occurred_at or now  # when the person really sent it (they may report later)
        if when - now > FUTURE_TOLERANCE:
            raise OutreachRefused("A message cannot have been sent in the future.")
        if when < task.created_at - timedelta(days=1):
            raise OutreachRefused("That is before this step was planned.")
        task.status, task.reported_text, task.reported_at, task.completed_at = "sent", (text or task.body or "")[:20000], when, now
        log(task, "reported_sent", by, note)
        record_outcome(db, deal, "sent", note=note or task.title, occurred_at=when, task=task, user_id=user_id, by=by, bump_revision=False)
    elif event == "complete":
        if task.kind == "external" and task.origin == "plan":
            raise OutreachRefused("Report a customer message as sent (or skipped), not done.")
        if task.status not in OPEN_STATES:
            raise OutreachRefused("This step is not open.")
        task.status, task.completed_at, task.note = "done", now, (note or task.note)[:4000]
        log(task, "complete", by, note)
        if task.ends_sequence:
            deal.nurture_stopped = True  # the end-of-window decision was made
        if task.origin == "plan":
            record_outcome(db, deal, "complete", note=note or task.title, task=task, user_id=user_id, by=by, bump_revision=False)
    elif event == "skip":
        if not note.strip():
            raise OutreachRefused("Say why it was skipped.")
        if task.status not in OPEN_STATES:
            raise OutreachRefused("This step is not open.")
        task.status, task.completed_at, task.note = "skipped", now, note[:4000]
        log(task, "skip", by, note)
        if task.origin == "plan":
            record_outcome(db, deal, "skipped", note=note, task=task, user_id=user_id, by=by, bump_revision=False)
    elif event == "snooze":
        day = _day(snooze_to)
        if day is None or day < _today():
            raise OutreachRefused("Choose a day from today on.")
        if task.status not in OPEN_STATES:
            raise OutreachRefused("This step is not open.")
        task.due_date, task.approval = day.isoformat(), {}
        if task.status == "reviewed":
            task.status = "open"
        log(task, "snooze", by, f"to {day.isoformat()}" + (f": {note}" if note else ""))
    elif event == "reopen":
        if task.status not in ("done", "skipped", "held") or task.origin == "plan" and task.status != "held":
            raise OutreachRefused("Only a person's own done or skipped task, or a held step, can be reopened.")
        task.status, task.completed_at, task.hold_reason = "open", None, ""
        log(task, "reopen", by)
    else:
        raise OutreachRefused("Unknown action.")
    task.updated_at = now
    if bump_revision:
        bump(deal)
    return task


EDITABLE = ("title", "channel", "due_date", "owner_name", "owner_email", "body", "note", "subject", "cta", "recipient_name", "recipient_email",
            "recipient_phone", "conditions", "do_not_send", "dependencies", "branches", "recipient_confirmed",
            "conditions_confirmed", "dependencies_confirmed", "attachments")
# Changing any of these after a review takes the review back (what was checked is no longer what would go out).
COPY_FIELDS = {"body", "subject", "recipient_name", "recipient_email", "recipient_phone", "channel", "due_date", "cta", "attachments",
               "owner_name", "owner_email"}


def edit_task(db: Session, deal: SalesDeal, task: SalesTask, values: dict, *, version: int | None, by: str) -> SalesTask:
    """A person edits a step. A reviewed step that changes copy, recipient or day goes back to open (its review no
    longer matches). `version` guards against two people editing at once. Caller commits."""
    if version is not None and int(version) != int(task.version or 1):
        raise RevisionConflict("This step changed since you opened it. Reload it, then edit.")
    if task.status in ("sent", "superseded"):
        raise OutreachRefused("A sent or replaced step is history and cannot change.")
    changed = [k for k, v in values.items() if k in EDITABLE and getattr(task, k) != v]
    if not changed:
        return task
    if "recipient_email" in values and values["recipient_email"] and not EMAIL.match(values["recipient_email"]):
        raise OutreachRefused("The recipient email is not valid.")
    if "recipient_phone" in values and values["recipient_phone"] and not E164.match(values["recipient_phone"]):
        raise OutreachRefused("The phone number must be in international form (+ and digits).")
    if "channel" in values and values["channel"] not in CHANNELS:
        raise OutreachRefused("Choose email, WhatsApp, call or internal.")
    if "channel" in changed and task.origin == "plan" and (values["channel"] == "internal") != (task.kind == "internal"):
        raise OutreachRefused("A plan step stays a customer message or internal work; skip it and add a task instead.")
    if {"subject", "body"} & set(changed):
        # The earlier copy stays readable in the step's history.
        log(task, "previous_copy", by, f"Subject: {task.subject}\n\n{task.body}"[:4000])
    for key in changed:
        setattr(task, key, values[key])
    if "owner_name" in changed and "owner_email" not in values:
        task.owner_email = ""  # the old owner's email must not keep the step in their list
    if "conditions" in changed and "conditions_confirmed" not in changed:
        task.conditions_confirmed = False
    if "dependencies" in changed and "dependencies_confirmed" not in changed:
        task.dependencies_confirmed = False
    if "channel" in changed:
        task.kind = "internal" if task.channel == "internal" else "external"
    if (COPY_FIELDS | {"conditions", "dependencies", "do_not_send"}) & set(changed) and task.status == "reviewed":
        task.status, task.approval = "open", {}
    if {"recipient_email", "recipient_phone", "recipient_name"} & set(changed) and "recipient_confirmed" not in changed:
        task.recipient_confirmed = False
    task.version = int(task.version or 1) + 1
    log(task, "edited", by, ", ".join(changed))
    task.updated_at = datetime.utcnow()
    bump(deal)
    return task


# Outcomes


def record_outcome(db: Session, deal: SalesDeal, type_: str, *, note: str = "", occurred_at: datetime | None = None,
                   review_date: str = "", task: SalesTask | None = None, user_id: int | None = None, by: str = "",
                   bump_revision: bool = True) -> SalesOutcome:
    """Record what happened and apply its effects. Caller commits."""
    from app.services import sales_evidence
    from app.services.sales_understanding import mark_stale

    if type_ not in OUTCOMES:
        raise OutreachRefused("Unknown outcome.")
    when = occurred_at or datetime.utcnow()
    if when - datetime.utcnow() > FUTURE_TOLERANCE:
        raise OutreachRefused("An outcome cannot be in the future.")
    if type_ == "defer":
        day = _day(review_date)
        if day is None or day <= _today():
            raise OutreachRefused("A deferral needs a review date after today.")
    outcome = SalesOutcome(deal_id=deal.id, task_id=task.id if task else None, type=type_, note=(note or "")[:20000],
                           occurred_at=when, review_date=review_date if type_ == "defer" else "", created_by_user_id=user_id)
    db.add(outcome)
    db.flush()
    if type_ == "defer":
        deal.paused, deal.review_date = True, review_date
        hold_open_steps(db, deal, f"The deal is deferred until {review_date}.", by)
    elif type_ in ("opt_out", "rejected"):
        deal.paused, deal.nurture_stopped = True, True
        hold_open_steps(db, deal, "The customer opted out." if type_ == "opt_out" else "The customer said no.", by)
        if type_ == "opt_out":
            values = [(deal.account_key.lower(), "account")] if deal.account_key else []
            if task is not None:  # the person the step was for
                values += [(v, k) for v, k in ((task.recipient_email.lower(), "email"), (task.recipient_phone, "phone")) if v]
            for value, kind in values:
                if not db.query(SalesSuppression.id).filter(SalesSuppression.value == value[:320]).first():
                    db.add(SalesSuppression(value=value[:320], kind=kind, reason=f"Opted out ({deal.name})"[:300], created_by_user_id=user_id))
                    db.flush()
    elif type_ in ("reply", "conversation"):
        if not (note or "").strip():
            raise OutreachRefused("Write what the customer said.")
        from app.models import SalesInteraction

        interaction = SalesInteraction(deal_id=deal.id, kind="reply" if type_ == "reply" else "call", occurred_at=when,
                                       text=note.strip()[:20000], created_by_user_id=user_id)
        db.add(interaction)
        db.flush()
        sales_evidence.note_source(db, interaction, user_id)  # marks the understanding stale
        hold_open_steps(db, deal, "The customer's update needs a plan review.", by)
        if batch_state(db, deal)["completed"]:
            deal.next_batch_requested = True
    if type_ in ("defer", "opt_out", "rejected"):
        mark_stale(db, deal.id, "The deal's status changed.")
    if bump_revision:
        bump(deal)
    return outcome


def resume(db: Session, deal: SalesDeal, *, revision: int | None, by: str) -> None:
    """Outreach may start again after an opt-out by mistake, a rejection that changed, or a "qualify" decision at the
    window's end. Refused while the account is on the do-not-contact list. Caller commits and audits."""
    check_revision(deal, revision)
    if deal.account_key and db.query(SalesSuppression.id).filter(SalesSuppression.value == deal.account_key.lower()).first():
        raise OutreachRefused("This account is on the do-not-contact list. An admin removes it there first.")
    if not (deal.nurture_stopped or deal.paused):
        raise OutreachRefused("Outreach is not stopped for this deal.")
    deal.nurture_stopped, deal.paused, deal.review_date = False, False, ""
    for task in db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.status == "held").all():
        log(task, "resumed", by, "Outreach was resumed; plan again before sending.")
    bump(deal)


# Needs attention


def attention(db: Session, deal_ids: list[int] | None = None) -> list[dict]:
    """Per-deal items that need a person, for open deals: a paused deal's review date, a failed preparation, an
    out-of-date understanding, a finished batch, an ended window, matches to review, open issue tickets, a deal with
    evidence but no plan. Each has a `key` that changes when the situation changes ("Reviewed today" hides it for the
    day while the key is the same)."""
    from app.models import Run

    today = today_str()
    from sqlalchemy.orm import load_only

    deals = db.query(SalesDeal).options(load_only(SalesDeal.id, SalesDeal.name, SalesDeal.company, SalesDeal.owner_name,
                                                  SalesDeal.owner_email, SalesDeal.paused, SalesDeal.review_date,
                                                  SalesDeal.nurture_stopped, SalesDeal.archived, SalesDeal.stage,
                                                  SalesDeal.plan_settings, SalesDeal.hubspot_deal_id, SalesDeal.hubspot)
                                       ).filter(SalesDeal.archived.is_(False))
    if deal_ids is not None:
        deals = deals.filter(SalesDeal.id.in_(deal_ids or [0]))
    deals = deals.all()
    ids = [d.id for d in deals]
    if not ids:
        return []
    plans = {p.deal_id: p for p in db.query(SalesPlan).options(load_only(SalesPlan.id, SalesPlan.deal_id, SalesPlan.batch_number,
                                                                         SalesPlan.end_date)).filter(SalesPlan.deal_id.in_(ids), SalesPlan.status == "active").all()}
    # Only each deal's newest understanding, without its large text columns.
    newest = (db.query(SalesAssessment.deal_id, func.max(SalesAssessment.version).label("version"))
              .filter(SalesAssessment.deal_id.in_(ids)).group_by(SalesAssessment.deal_id).subquery())
    latest_assessment = {a.deal_id: a for a in db.query(SalesAssessment).options(load_only(
        SalesAssessment.deal_id, SalesAssessment.version, SalesAssessment.status, SalesAssessment.stale_reason))
        .join(newest, (SalesAssessment.deal_id == newest.c.deal_id) & (SalesAssessment.version == newest.c.version)).all()}
    pending = dict(db.query(SalesSource.deal_id, func.count(SalesSource.id)).filter(SalesSource.deal_id.in_(ids), SalesSource.status == "pending")
                   .group_by(SalesSource.deal_id).all())
    issues = dict(db.query(SalesIssue.deal_id, func.count(SalesIssue.id)).filter(SalesIssue.deal_id.in_(ids), SalesIssue.state == "open")
                  .group_by(SalesIssue.deal_id).all())
    open_external = {}
    for plan_id, outstanding in (db.query(SalesTask.plan_id, func.count(SalesTask.id))
                                 .filter(SalesTask.plan_id.in_([p.id for p in plans.values()] or [0]), SalesTask.kind == "external",
                                         SalesTask.status.in_(OPEN_STATES)).group_by(SalesTask.plan_id).all()):
        open_external[plan_id] = outstanding
    planned_external = dict(db.query(SalesTask.plan_id, func.count(SalesTask.id))
                            .filter(SalesTask.plan_id.in_([p.id for p in plans.values()] or [0]), SalesTask.kind == "external")
                            .group_by(SalesTask.plan_id).all())
    kinds = [f"sales-prepare:d{i}" for i in ids] + [f"sales-check:d{i}" for i in ids]
    last_run = db.query(func.max(Run.id)).filter(Run.kind.in_(kinds)).group_by(Run.kind).subquery()
    runs = {kind: (status, error, finished) for kind, status, error, finished in
            db.query(Run.kind, Run.status, Run.error, Run.finished_at).filter(Run.id.in_(db.query(last_run))).all()}
    # Each deal's latest interaction check: one that could not search everything needs a person to look.
    from app.models import SalesCheck

    last_check_at = (db.query(SalesCheck.deal_id, func.max(SalesCheck.created_at).label("at"))
                     .filter(SalesCheck.deal_id.in_(ids)).group_by(SalesCheck.deal_id).subquery())
    checks = {c.deal_id: c for c in db.query(SalesCheck).options(load_only(SalesCheck.deal_id, SalesCheck.state, SalesCheck.summary,
                                                                            SalesCheck.created_at))
              .join(last_check_at, (SalesCheck.deal_id == last_check_at.c.deal_id) & (SalesCheck.created_at == last_check_at.c.at)).all()}
    today_s = today
    undated = dict(db.query(SalesTask.deal_id, func.count(SalesTask.id)).filter(
        SalesTask.deal_id.in_(ids), SalesTask.origin == "plan", SalesTask.status.in_(ACTIVE), SalesTask.due_date == "")
        .group_by(SalesTask.deal_id).all())
    commitments = dict(db.query(SalesTask.deal_id, func.count(SalesTask.id)).filter(
        SalesTask.deal_id.in_(ids), SalesTask.purpose == "customer_commitment", SalesTask.status.in_(ACTIVE),
        or_(SalesTask.due_date == "", SalesTask.due_date <= today_s)).group_by(SalesTask.deal_id).all())
    # Touches reported sent since the customer last spoke (a reply or a conversation).
    last_spoke = dict(db.query(SalesOutcome.deal_id, func.max(SalesOutcome.occurred_at)).filter(
        SalesOutcome.deal_id.in_(ids), SalesOutcome.type.in_(("reply", "conversation"))).group_by(SalesOutcome.deal_id).all())
    silence: dict[int, int] = {}
    for deal_id, reported in db.query(SalesTask.deal_id, SalesTask.reported_at).filter(
            SalesTask.deal_id.in_(ids), SalesTask.status == "sent", SalesTask.kind == "external").all():
        if reported and (last_spoke.get(deal_id) is None or reported > last_spoke[deal_id]):
            silence[deal_id] = silence.get(deal_id, 0) + 1
    base_settings = settings_for(db)
    deal_settings = {d.id: settings_for(db, d) for d in deals if d.plan_settings and "silence_limit" in d.plan_settings}
    items: list[dict] = []

    def add(deal: SalesDeal, kind: str, title: str, detail: str, priority: int, signature: str) -> None:
        key = hashlib.sha256(f"{deal.id}|{kind}|{signature}".encode("utf-8")).hexdigest()[:40]
        items.append({"key": key, "deal_id": deal.id, "deal_name": deal.name, "company": deal.company, "kind": kind,
                      "title": title, "detail": detail, "priority": priority, "owner_name": deal.owner_name,
                      "owner_email": deal.owner_email})

    for deal in deals:
        plan = plans.get(deal.id)
        assessment = latest_assessment.get(deal.id)
        if deal.paused:
            if deal.review_date and deal.review_date <= today:
                add(deal, "pause_review", "Review this paused deal", f"Its review date was {deal.review_date}.", 0, deal.review_date)
            continue
        run = runs.get(f"sales-prepare:d{deal.id}")
        check_run = runs.get(f"sales-check:d{deal.id}")
        if check_run and check_run[0] == "failed" and (not run or (check_run[2] or datetime.min) > (run[2] or datetime.min)):
            run = check_run  # the latest failure, whichever work it was
        if run and run[0] in ("failed",):
            add(deal, "failed", "Preparation failed", (run[1] or "")[:300], 1, str(run[2]))
        elif run and run[0] in ("queued", "running"):
            add(deal, "running", "Preparation is running", "Its steps appear when it finishes.", 3, "running")
        check = checks.get(deal.id)
        if check is not None and check.state == "incomplete":
            add(deal, "check", "The last check was not complete", (check.summary or "")[:300], 2, str(check.created_at))
        moved = left_pipeline(deal)
        if moved:
            add(deal, "pipeline", "The deal left the tracked HubSpot pipeline", moved, 1, str((deal.hubspot or {}).get("pipeline")))
        if undated.get(deal.id):
            add(deal, "undated", "Set the missing step dates", f"{undated[deal.id]} open step(s) have no day.", 2, str(undated[deal.id]))
        if commitments.get(deal.id):
            add(deal, "customer", "Check the customer's commitment", f"{commitments[deal.id]} commitment(s) are due.", 1,
                str(commitments[deal.id]))
        silent = silence.get(deal.id, 0)
        limit = int((deal_settings.get(deal.id) or base_settings).get("silence_limit") or 2)
        if silent >= limit and not deal.nurture_stopped:
            add(deal, "silence", f"{silent} touches without a reply", "Decide: continue, park or close (silence alone never closes a deal).",
                1, str(silent))
        if assessment is not None and assessment.status == "stale":
            add(deal, "stale", "The understanding is out of date", assessment.stale_reason or "The evidence changed.", 0,
                f"{assessment.version}|{assessment.stale_reason}")
        if plan is not None:
            if planned_external.get(plan.id) and not open_external.get(plan.id):
                add(deal, "batch", "Batch finished: report the results, then continue", f"Batch {plan.batch_number}.", 1, str(plan.id))
            if plan.end_date and plan.end_date < today and not deal.nurture_stopped:
                add(deal, "window", "The plan window has ended", "Decide to park, qualify or close the deal.", 1, plan.end_date)
        elif assessment is not None and assessment.status in ("draft", "accepted") and not stopped(deal):
            add(deal, "unprepared", "No outreach plan yet", "Make a plan from the understanding.", 2, str(assessment.version))
        if pending.get(deal.id):
            add(deal, "review", f"{pending[deal.id]} possible match(es) to review", "Pick the deal they belong to.", 2, str(pending[deal.id]))
        if issues.get(deal.id):
            add(deal, "issues", f"{issues[deal.id]} open preparation issue(s)", "See the deal's understanding card.", 2, str(issues[deal.id]))
    reviewed = {k for (k,) in db.query(SalesAttentionReview.key).filter(SalesAttentionReview.day == today).all()}
    for item in items:
        item["reviewed_today"] = item["key"] in reviewed
    items.sort(key=lambda i: (i["reviewed_today"], i["priority"], i["company"].lower()))
    return items


# The deal's decision trail (the handover's "source and decision trail"): who changed what on a deal, kept in the audit
# log under the deal's target, newest first on the deal page.


def trail_target(deal_id: int) -> str:
    return f"sales_deal:{deal_id}"


def record_trail(db: Session, deal_id: int, action: str, detail: dict | None = None, actor: str = "") -> None:
    from app.connections import store

    store.audit(db, f"sales.{action}", trail_target(deal_id), detail or {}, actor)


def take_back_reviews(db: Session, deal: SalesDeal, why: str, by: str) -> int:
    """The deal changed under reviewed steps: what was checked no longer matches, so each is checked again."""
    count = 0
    for task in db.query(SalesTask).filter(SalesTask.deal_id == deal.id, SalesTask.status == "reviewed").all():
        task.status, task.approval = "open", {}
        log(task, "review_taken_back", by, why)
        count += 1
    return count

