"""Refresh sources: recover one deal's customer evidence from Google Calendar, Fireflies, Gmail and HubSpot
(docs/sales-deal-desk-plan.md, phase 2; the Deal Desk's calendar → fireflies → gmail → hubspot steps).

A run (`sales-recover:d<deal id>`, task `sales-recover`) works on the server: closing the page never stops it; Stop
does (`RunCancelled` between items). Each provider is searched with the accounts of the deal's owner and of the
member who started the run (personal integrations: each member's own calendar, mailbox and Fireflies), and its
result is saved in `sales_recovery` (queries, window, accounts, counts, warnings, error), so the page can show what
was searched before anyone claims that nothing exists. A failed or waiting provider never stops the others.

Every found item goes through `sales_evidence` (accepted only by an exact rule, otherwise pending for review;
recorded once; a person's decision is never undone). Calendar runs first, so Fireflies looks only for recordings of
the deal's past meetings (CALENDAR_BACK days back), one meeting window at a time, with a cooldown per meeting
(`sales_meeting_checks`). Calendar reads every calendar the member can read (the primary first, `gcal.calendars`),
with a status per calendar; one calendar that fails leaves the coverage incomplete while the others are still read.
Emails and meeting titles found in accepted evidence become search clues (never contacts): when they grow, Calendar
and Gmail are searched again (at most MAX_REVISITS times each in a run), and when a Calendar revisit finds new past
meetings, Fireflies looks for their recordings in the same run (within FIREFLIES_PER_PASS and the budget).

A provider call that fails with a passing outage (app/failures.py "service") is tried again after a short backoff
(RETRY_BACKOFF); setup problems are not. A provider that asks Loop to slow down (Fireflies' budget, Google's HTTP 429)
is saved as `waiting` with `next_check_at`; the scheduler's sweep (`resume_waiting`) refreshes the deal again then,
acting for the member who started the waiting run.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Callable

from sqlalchemy.orm import Session

from app.errors import describe_error
from app.models import SalesDeal, SalesMeetingCheck, SalesRecovery, SalesSource
from app.services import sales_evidence
from app.services.sales_evidence import Found

log = logging.getLogger(__name__)

PROVIDERS = ("calendar", "fireflies", "gmail", "hubspot")
LABELS = {"calendar": "Google Calendar", "fireflies": "Fireflies", "gmail": "Gmail", "hubspot": "HubSpot"}
CALENDAR_BACK = timedelta(days=365)
CALENDAR_AHEAD = timedelta(days=90)
CALENDAR_PER_QUERY = 250
CALENDAR_QUERIES = 10
FIREFLIES_PER_PASS = 8          # meetings looked up per run (the rest wait for the next run)
FIREFLIES_SLACK = timedelta(minutes=30)
COOLDOWN_RECENT = timedelta(hours=6)   # a meeting that ended under a day ago: the recording may still be processing
COOLDOWN_OLDER = timedelta(hours=24)
MIN_TITLE = 6
MAX_REVISITS = 2                # each provider is searched again at most this often in one run (new clues)
RETRY_BACKOFF = (2.0, 6.0)      # seconds before the 2nd and 3rd try of a provider call that hit a passing outage
RESUME_PER_SWEEP = 10           # waiting deals queued again per scheduler sweep
StepFn = Callable[[str, dict], None]
_sleep = time.sleep


def _category(exc: BaseException) -> str:
    """"waiting" (a limit), or the app/failures.py category: only "service" problems are retried."""
    from app import failures
    from app.services import gmail, google_app, google_calendar as gcal, sales_limits

    if isinstance(exc, (sales_limits.ProviderWaiting, gcal.CalendarRateLimited, gmail.GmailRateLimited)):
        return "waiting"
    if getattr(exc, "reconnect", False):
        return failures.SETUP
    if isinstance(exc, google_app.GoogleAppError):
        status = getattr(exc, "status", None)
        if status is None:  # the sign-in app's own errors: only "not reached" passes by itself
            return failures.SERVICE if "could not be reached" in str(exc) else failures.SETUP
        return failures.SERVICE if status == 0 or status >= 500 else failures.SETUP
    return failures.classify(exc).category


def _call(fn, *args, **kwargs):
    """One provider call, tried again after RETRY_BACKOFF when it failed with a passing outage."""
    from app import failures

    for attempt in range(len(RETRY_BACKOFF) + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            if attempt >= len(RETRY_BACKOFF) or _category(exc) != failures.SERVICE:
                raise
            log.warning("source recovery: %s failed (attempt %s), trying again: %s", getattr(fn, "__name__", "call"),
                        attempt + 1, describe_error(exc))
            _sleep(RETRY_BACKOFF[attempt])


class Stats(dict):
    """Counts of one provider's search."""

    def add(self, outcome: str, status: str) -> None:
        self["read"] = self.get("read", 0) + 1
        if outcome == "created":
            self[status] = self.get(status, 0) + 1
        elif outcome == "updated":
            self["updated"] = self.get("updated", 0) + 1
        else:
            self["already"] = self.get("already", 0) + 1


# Accounts


def accounts(db: Session, deal: SalesDeal, starter_id: int | None) -> list[tuple[int, str]]:
    """(user id, email) of the member who started the run: personal connections are used only for their owner
    (store.PERSONAL_PROVIDERS), so a refresh reads the starter's own calendar, mailbox and Fireflies. The deal owner's
    accounts are read when the owner refreshes, and by their own daily syncs."""
    from app import context
    from app.models import Membership, User

    ws = context.require().id
    with context.system():
        rows = (db.query(User.id, User.email).join(Membership, Membership.user_id == User.id)
                .filter(Membership.workspace_id == ws).all())
    by_id = {uid: (uid, str(e or "").lower()) for uid, e in rows}
    return [by_id[starter_id]] if starter_id and starter_id in by_id else []


@contextmanager
def acting_as(db: Session, user_id: int, email: str):
    """The member's own context (their personal connections and settings) inside this run."""
    from app import context
    from app.workspaces import context_for

    current = context.require()
    ctx = context_for(db, current.id, user_id=user_id)
    ctx.user_email = email
    ctx.run_id = current.run_id
    with context.use(ctx):
        yield ctx


def _connected(db: Session, provider: str) -> dict:
    from app.connections import store

    row = store.get_connection(db, provider)
    if row is None or row.status == "error":
        return {}
    values = store.connection_values(db, row)
    return values if values.get("refresh_token") or values.get("api_key") else {}


# Saving a provider's search


def _save(db: Session, deal_id: int, provider: str, *, status: str, searched: dict, warnings: list[str],
          complete: bool, error: str = "", next_check_at: datetime | None = None, run_id: int | None = None) -> dict:
    row = db.query(SalesRecovery).filter(SalesRecovery.deal_id == deal_id, SalesRecovery.provider == provider).one_or_none()
    if row is None:
        row = SalesRecovery(deal_id=deal_id, provider=provider)
        db.add(row)
    row.status = status
    row.searched = searched
    row.coverage = {"complete": bool(complete and status == "done" and not warnings), "warnings": warnings[:20]}
    row.error = error[:1000]
    row.next_check_at = next_check_at
    row.run_id = run_id
    row.finished_at = datetime.utcnow()
    db.commit()
    return {"status": status, **{k: v for k, v in searched.items() if k not in ("queries", "window")},
            "warnings": warnings[:5], **({"error": error} if error else {}),
            **({"next_check_at": next_check_at.isoformat() + "Z"} if next_check_at else {})}


def _matcher_for(db: Session, email: str):
    from app.services.sales_matching import DealMatcher

    return DealMatcher(db, email)


def _place(db: Session, deal: SalesDeal, matcher, found: Found, outside: set[str], clues: dict, stats: Stats) -> None:
    """Tie one found item to this deal (and to the other deals it equally fits, for a person to choose)."""
    deals, how = matcher.match(outside)
    if deals:
        # Filed where the people point, even when that is another deal (it is offered there, never here by name).
        placed = sales_evidence.offer(db, deals, how, found)
        if deal.id in placed:
            source, outcome = placed[deal.id]
            stats.add(outcome, source.status)
        elif placed:
            stats["elsewhere"] = stats.get("elsewhere", 0) + 1
        return
    # Only the company's own names count here: a generic deal name ("Renewal", "Pilot") would match any email.
    words = [w for w in (clues.get("companies") or []) if len(w.strip()) >= 3]
    haystack = f"{found.title}\n{found.text[:20000]}".lower()
    hit = next((w for w in words if re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", haystack)), "")
    if hit:
        source, outcome = sales_evidence.record(db, deal.id, found, status="pending", reason="company_name",
                                                detail=f"Mentions {hit}")
        stats.add(outcome, source.status)


# Google Calendar


def _calendar_queries(clues: dict) -> list[str]:
    """At most CALENDAR_QUERIES searches: contacts' emails, contacts' full names, the company, known meeting titles
    (from accepted evidence) and emails seen in accepted evidence, each kind its share first, then the rest."""
    titles = [t for t in clues.get("titles") or [] if len(t.strip()) >= MIN_TITLE]
    groups = [(clues.get("emails") or [], 4), (clues.get("names") or [], 2), (clues.get("companies") or [], 1),
              (titles, 2), (clues.get("seen_emails") or [], 1)]
    out: list[str] = []
    for values, share in groups:
        out.extend(v for v in values[:share] if v and v not in out)
    for values, share in groups:
        out.extend(v for v in values[share:] if v and v not in out)
    return out[:CALENDAR_QUERIES]


def _prefer(old: dict | None, new: dict) -> dict:
    """The same meeting seen in two calendars: a live copy wins over a cancelled one."""
    if old is None or (old.get("status") == "cancelled" and new.get("status") != "cancelled"):
        return new
    return old


def calendar(db: Session, deal: SalesDeal, members: list[tuple[int, str]], clues: dict, step: StepFn, run_id: int | None) -> dict:
    from app.connections import store
    from app.services import google_calendar as gcal
    from app.services.sales_sync import team_domains

    now = datetime.utcnow()
    since, until = now - CALENDAR_BACK, now + CALENDAR_AHEAD
    queries = _calendar_queries(clues)
    searched = {"queries": queries, "window": {"from": since.isoformat(), "to": until.isoformat()}, "accounts": [], "calendars": []}
    warnings: list[str] = []
    stats = Stats()
    if not gcal.configured():
        return _save(db, deal.id, "calendar", status="skipped", searched=searched, warnings=[gcal.UNAVAILABLE], complete=False, run_id=run_id)
    if not queries:
        return _save(db, deal.id, "calendar", status="skipped", searched=searched,
                     warnings=["Add a contact with an email address, or the company name, to search calendars."], complete=False, run_id=run_id)
    internal = team_domains(db)
    errors: list[str] = []
    read_accounts: list[str] = []
    waiting: datetime | None = None
    for user_id, email in members:
        with acting_as(db, user_id, email):
            values = _connected(db, gcal.PROVIDER)
            if not values:
                warnings.append(f"{email} has not connected Google Calendar.")
                continue
            searched["accounts"].append(email)
            events: dict[str, dict] = {}
            try:
                token, refreshed = _call(gcal.access_token, values)
                if refreshed:
                    store.store_tokens(db, gcal.PROVIDER, refreshed)
                    db.commit()
                found_calendars, listed = _call(gcal.calendars, token)
                warnings.extend(f"{email}: {w}" for w in listed)
            except gcal.CalendarRateLimited as exc:
                waiting = exc.until if waiting is None else min(waiting, exc.until)
                continue
            except gcal.GoogleCalendarError as exc:
                errors.append(f"{email}: {exc}")
                continue
            limited = False
            for cal in found_calendars:
                entry = {"account": email, "calendar": cal["summary"], "primary": bool(cal.get("primary")), "status": "read", "events": 0}
                searched["calendars"].append(entry)
                if limited:  # Google asked this account to slow down: its other calendars wait too
                    entry["status"] = "waiting"
                    continue
                try:
                    for query in queries:
                        step("calendar", {"status": "running", "account": email, "calendar": cal["summary"], "query": query})
                        found = _call(gcal.events, token, since, until, limit=CALENDAR_PER_QUERY, query=query, show_deleted=True,
                                      calendar_id=cal["id"])
                        if len(found) >= CALENDAR_PER_QUERY:
                            warnings.append(f"More than {CALENDAR_PER_QUERY} events match “{query}” in {cal['summary']}; the latest were not read.")
                        for event in found:
                            if event.get("id"):
                                key = gcal.meeting_key(event)  # one meeting in several calendars is read once
                                events[key] = _prefer(events.get(key), event)
                                entry["events"] += 1
                except gcal.CalendarRateLimited as exc:
                    waiting = exc.until if waiting is None else min(waiting, exc.until)
                    entry["status"], limited = "waiting", True
                    continue
                except gcal.GoogleCalendarError as exc:
                    entry.update(status="failed", error=str(exc)[:300])
                    if exc.reconnect or cal.get("primary"):
                        errors.append(f"{email}: {exc}")
                    else:
                        warnings.append(f"{email} · {cal['summary']} could not be read: {exc}")
                    if exc.reconnect:
                        break
                    continue
            if any(c["account"] == email and c["status"] == "read" for c in searched["calendars"]):
                read_accounts.append(email)
            matcher = _matcher_for(db, email)
            for event in events.values():
                external_id = gcal._external_id(str(event["id"]))
                if event.get("status") == "cancelled":
                    for source in db.query(SalesSource).filter(SalesSource.external_id == external_id).all():
                        if sales_evidence.retire(db, source, "The meeting was cancelled.") and source.deal_id == deal.id:
                            stats["retired"] = stats.get("retired", 0) + 1
                    continue
                if gcal._start(event) is None:
                    continue  # all-day: not a meeting
                people = gcal._people(event)
                if any((p.get("self") or p["email"] == email) and p.get("responseStatus") == "declined" for p in people):
                    continue
                outside = matcher.outside({p["email"] for p in people if not p.get("self") and p["email"] != email})
                outside = {e for e in outside if e.rsplit("@", 1)[-1] not in internal}
                if not outside:
                    continue  # internal-only or practice meeting: never customer evidence
                _place(db, deal, matcher, gcal.found_event(event, people, user_id, internal), outside, clues, stats)
            db.commit()
    failed_calendars = [c for c in searched["calendars"] if c["status"] == "failed"]
    if waiting is not None:
        warnings.append(f"Google Calendar asked Loop to slow down; the search continues after {waiting:%Y-%m-%d %H:%M} UTC.")
        status = "waiting"
    elif errors and not read_accounts:
        status = "failed"
    elif errors or failed_calendars:
        status = "partial"
    else:
        status = "done" if read_accounts else "skipped"
    if not searched["accounts"] and not errors:
        warnings.append("Nobody on this deal has connected Google Calendar.")
    return _save(db, deal.id, "calendar", status=status, searched={**searched, **stats}, warnings=warnings,
                 complete=not errors and not failed_calendars and waiting is None, error="; ".join(errors),
                 next_check_at=waiting, run_id=run_id)


# Fireflies (by the deal's past meetings)


def _fingerprint(source: SalesSource) -> str:
    emails = sorted(str((p or {}).get("email") or "") for p in source.participants or [])
    return hashlib.sha256(f"{source.title}|{','.join(emails)}".encode("utf-8")).hexdigest()


def _norm(title: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", (title or "").lower()).split())


def _eligible_meetings(db: Session, deal: SalesDeal, now: datetime) -> list[SalesSource]:
    """The deal's accepted past calendar meetings with someone from outside, newest first, without a recording yet."""
    meetings = (db.query(SalesSource)
                .filter(SalesSource.deal_id == deal.id, SalesSource.provider == "calendar", SalesSource.status == "accepted",
                        SalesSource.occurred_at.isnot(None), SalesSource.occurred_at >= now - CALENDAR_BACK,
                        SalesSource.occurred_at <= now)
                .order_by(SalesSource.occurred_at.desc()).all())
    # Only a full transcript counts as recorded: the daily sync keeps Fireflies' summary, and the refresh reads the
    # whole conversation then.
    recorded = [(s.occurred_at, (s.meta or {}).get("meeting_key")) for s in
                db.query(SalesSource).filter(SalesSource.deal_id == deal.id, SalesSource.provider == "fireflies",
                                             SalesSource.status.in_(("accepted", "pending"))).all()
                if (s.meta or {}).get("full_transcript")]
    keys = {k for _, k in recorded if k}
    out = []
    for meeting in meetings:
        end = meeting.ends_at or (meeting.occurred_at + timedelta(hours=1))
        if end > now:
            continue
        if not any(not (p or {}).get("internal") for p in meeting.participants or []):
            continue
        key = (meeting.meta or {}).get("meeting_key") or meeting.external_id
        if key in keys or any(when and abs(when - meeting.occurred_at) <= FIREFLIES_SLACK for when, _ in recorded):
            continue
        out.append(meeting)
    return out


def _recording_for(meeting: SalesSource, candidates: list[dict]) -> dict | None:
    from app.services import fireflies

    start = meeting.occurred_at
    end = meeting.ends_at or (start + timedelta(hours=1))
    outside = {str((p or {}).get("email") or "").lower() for p in meeting.participants or [] if not (p or {}).get("internal")}
    title = _norm(meeting.title)
    for row in candidates:
        when = fireflies._when(row)
        if not (start - FIREFLIES_SLACK <= when <= end):
            continue
        if fireflies._emails(row) & outside:
            return row
        if len(title) >= MIN_TITLE and _norm(str(row.get("title") or "")) == title:
            return row
    return None


def meeting_keys(db: Session, deal: SalesDeal) -> set[str]:
    """The keys of the deal's past meetings that still need a recording looked up."""
    return {(m.meta or {}).get("meeting_key") or m.external_id for m in _eligible_meetings(db, deal, datetime.utcnow())}


def fireflies_step(db: Session, deal: SalesDeal, members: list[tuple[int, str]], step: StepFn, run_id: int | None,
                   *, limit: int = FIREFLIES_PER_PASS) -> dict:
    from app.services import fireflies, sales_limits
    from app.services.sales_sync import team_domains

    now = datetime.utcnow()
    meetings = _eligible_meetings(db, deal, now)
    checks = {c.meeting_key: c for c in db.query(SalesMeetingCheck).filter(SalesMeetingCheck.deal_id == deal.id).all()}
    due = []
    for meeting in meetings:
        key = (meeting.meta or {}).get("meeting_key") or meeting.external_id
        check = checks.get(key)
        if check and check.next_check_at and check.next_check_at > now and check.fingerprint == _fingerprint(meeting):
            continue  # cooling down, and nothing about the meeting changed
        due.append((key, meeting))
    searched = {"meetings": len(meetings), "due": len(due), "accounts": [], "checked": 0, "found": 0}
    warnings: list[str] = []
    if not meetings:
        return _save(db, deal.id, "fireflies", status="skipped", searched=searched, complete=False, run_id=run_id,
                     warnings=["No past meeting with the customer is recorded for this deal yet (Calendar finds them), "
                               "so no Fireflies request was made."])
    keys = []
    for user_id, email in members:
        with acting_as(db, user_id, email):
            key = fireflies.api_key()
            if key:
                keys.append((user_id, email, key))
            else:
                warnings.append(f"{email} has not connected Fireflies.")
    if not keys:
        return _save(db, deal.id, "fireflies", status="skipped", searched=searched, warnings=warnings or ["Nobody on this deal has connected Fireflies."],
                     complete=False, run_id=run_id)
    searched["accounts"] = [email for _, email, _ in keys]
    limit = max(0, min(limit, FIREFLIES_PER_PASS))
    if len(due) > limit:
        warnings.append(f"{len(due) - limit} more meetings are checked on the next refresh.")
    internal = team_domains(db)
    stats = Stats()
    errors: list[str] = []
    waiting: datetime | None = None
    for meeting_key, meeting in due[:limit]:
        step("fireflies", {"status": "running", "meeting": meeting.title[:80]})
        start = meeting.occurred_at
        end = meeting.ends_at or (start + timedelta(hours=1))
        status, transcript_id = "not_found", ""
        for user_id, email, key in keys:
            with acting_as(db, user_id, email):
                try:
                    candidates = _call(fireflies.transcripts, key, start - FIREFLIES_SLACK, end + FIREFLIES_SLACK,
                                       user_id=user_id, max_pages=3)
                    row = _recording_for(meeting, candidates)
                    if row is None:
                        continue
                    full = _call(fireflies.transcript, key, str(row["id"]), user_id=user_id)
                except sales_limits.ProviderWaiting as exc:
                    waiting = exc.until if waiting is None else min(waiting, exc.until)
                    status = "unavailable"
                    continue
                except fireflies.FirefliesError as exc:
                    errors.append(f"{email}: {exc}")
                    status = "unavailable"
                    continue
            source, outcome = sales_evidence.record(db, deal.id, fireflies.found(full, user_id, internal, meeting_key=meeting_key),
                                                    status="accepted", reason="calendar_meeting",
                                                    detail=f"Recording of “{meeting.title[:120]}”")
            stats.add(outcome, source.status)
            status, transcript_id = "found", str(full.get("id") or "")
            break
        if status == "unavailable" and waiting is not None:
            break  # the budget is spent: the remaining meetings wait for the next refresh
        searched["checked"] += 1
        searched["found"] += status == "found"
        ended = end
        check = checks.get(meeting_key) or SalesMeetingCheck(deal_id=deal.id, meeting_key=meeting_key)
        check.fingerprint, check.status, check.transcript_id, check.checked_at = _fingerprint(meeting), status, transcript_id, now
        # A found recording needs no new check; a passing error ("unavailable") is asked again on the next refresh;
        # only "not recorded" waits out the cooldown.
        check.next_check_at = (now + (COOLDOWN_RECENT if now - ended < timedelta(hours=24) else COOLDOWN_OLDER)) if status == "not_found" else None
        db.add(check)
        checks[meeting_key] = check
        db.commit()
    if waiting is not None:
        warnings.append(f"Fireflies' request budget is used up; the next meetings are checked after {waiting:%Y-%m-%d %H:%M} UTC.")
    status = "waiting" if waiting is not None else ("failed" if errors and not searched["checked"] else ("partial" if errors else "done"))
    return _save(db, deal.id, "fireflies", status=status, searched={**searched, **stats}, warnings=warnings,
                 complete=not errors and waiting is None and len(due) <= limit, error="; ".join(errors),
                 next_check_at=waiting, run_id=run_id)


# Gmail


def gmail_step(db: Session, deal: SalesDeal, members: list[tuple[int, str]], clues: dict, step: StepFn, run_id: int | None) -> dict:
    from app.connections import store
    from app.services import gmail, google_app
    from app.services.sales_sync import team_domains

    queries = gmail.queries(clues)
    searched = {"queries": [q["label"] for q in queries], "accounts": []}
    warnings: list[str] = []
    if not google_app.configured():
        return _save(db, deal.id, "gmail", status="skipped", searched=searched, warnings=[google_app.UNAVAILABLE], complete=False, run_id=run_id)
    if not queries:
        return _save(db, deal.id, "gmail", status="skipped", searched=searched, complete=False, run_id=run_id,
                     warnings=["Add a contact, the company name or a meeting to search mailboxes."])
    internal = team_domains(db)
    # Decided items are not read again; pending ones are (a new contact may make them exact now).
    known = {e for (e,) in db.query(SalesSource.external_id).filter(
        SalesSource.deal_id == deal.id, SalesSource.provider == "gmail", SalesSource.status.in_(("accepted", "rejected", "retired"))).all()}
    seen_ids: set[str] = set()
    stats = Stats()
    errors: list[str] = []
    waiting: datetime | None = None
    for user_id, email in members:
        with acting_as(db, user_id, email):
            values = _connected(db, gmail.PROVIDER)
            if not values:
                warnings.append(f"{email} has not connected Gmail.")
                continue
            searched["accounts"].append(email)
            try:
                token, refreshed = _call(google_app.access_token, values, gmail.INTEGRATION)
                if refreshed:
                    store.store_tokens(db, gmail.PROVIDER, refreshed)
                    db.commit()
                ids: list[str] = []
                for query in queries:
                    step("gmail", {"status": "running", "account": email, "query": query["label"]})
                    found, more = _call(gmail.search, token, query["q"])
                    if more:
                        warnings.append(f"More than {gmail.PER_QUERY} emails match the {query['label']} search in {email}; older ones were not read.")
                    ids.extend(i for i in found if i not in ids)
                matcher = _matcher_for(db, email)
                for message_id in ids:
                    if message_id in seen_ids:
                        continue
                    seen_ids.add(message_id)
                    step("gmail", {"status": "running", "account": email, "reading": message_id})
                    found_item = gmail.parse(_call(gmail.message, token, message_id), email, internal, user_id)
                    if found_item.external_id in known:
                        stats.add("unchanged", "accepted")
                        continue
                    outside = {p["email"] for p in found_item.participants if not p["internal"]}
                    if not outside:
                        continue  # only the team: not customer evidence
                    _place(db, deal, matcher, found_item, outside, clues, stats)
                    db.commit()  # one message at a time: a later Gmail error never loses (or miscounts) earlier ones
                    known.add(found_item.external_id)
            except gmail.GmailRateLimited as exc:
                db.rollback()
                waiting = exc.until if waiting is None else min(waiting, exc.until)
            except google_app.GoogleAppError as exc:
                db.rollback()
                errors.append(f"{email}: {exc}")
    if not searched["accounts"] and not errors:
        warnings.append("Nobody on this deal has connected Gmail.")
    if waiting is not None:
        warnings.append(f"Gmail asked Loop to slow down; the search continues after {waiting:%Y-%m-%d %H:%M} UTC.")
        status = "waiting"
    else:
        status = "failed" if errors and not stats.get("read") else ("partial" if errors else ("done" if searched["accounts"] else "skipped"))
    return _save(db, deal.id, "gmail", status=status, searched={**searched, **stats}, warnings=warnings,
                 complete=not errors and waiting is None, error="; ".join(errors), next_check_at=waiting, run_id=run_id)


# HubSpot


def hubspot_step(db: Session, deal: SalesDeal, step: StepFn, run_id: int | None) -> dict:
    from app.services import hubspot
    from app.services.sales_sync import team_domains

    searched: dict = {"deal": deal.hubspot_deal_id or ""}
    if not deal.hubspot_deal_id:
        return _save(db, deal.id, "hubspot", status="skipped", searched=searched, complete=False, run_id=run_id,
                     warnings=["This deal is not linked to a HubSpot deal."])
    if not hubspot.connected():
        return _save(db, deal.id, "hubspot", status="skipped", searched=searched, complete=False, run_id=run_id,
                     warnings=["HubSpot is not connected."])
    step("hubspot", {"status": "running"})
    try:
        activities, warnings = _call(hubspot.deal_activities, deal.hubspot_deal_id)
    except hubspot.HubSpotError as exc:
        return _save(db, deal.id, "hubspot", status="failed", searched=searched, warnings=[], complete=False,
                     error=str(exc), run_id=run_id)
    internal = team_domains(db)
    stats = Stats()
    current_ids = {f"hubspot:{item['type']}:{item['id']}" for item in activities}
    if not warnings:  # a complete list: activities no longer on the deal stop counting
        for source in db.query(SalesSource).filter(SalesSource.deal_id == deal.id, SalesSource.provider == "hubspot").all():
            if source.external_id not in current_ids and sales_evidence.retire(db, source, "No longer linked to this deal in HubSpot."):
                stats["retired"] = stats.get("retired", 0) + 1
    for item in activities:
        emails = [e for e in [item["from"], *item["to"]] if e]
        people = [{"email": e, "name": "", "internal": e.rsplit("@", 1)[-1] in internal} for e in dict.fromkeys(emails)]
        label = {"note": "Note", "call": "Call", "meeting": "Meeting", "email": "Email"}[item["kind"]]
        title = item["title"] or f"HubSpot {label.lower()}"
        found = Found(provider="hubspot", external_id=f"hubspot:{item['type']}:{item['id']}",
                      kind="email" if item["kind"] == "email" else ("meeting" if item["kind"] == "meeting" else "crm_activity"),
                      title=title, text=f"{label}: {title}\n\n{item['text']}".strip(), occurred_at=item["when"],
                      ends_at=item["ends"], participants=people, direction=item["direction"],
                      meta={"hubspot_type": item["type"], "hubspot_id": item["id"]})
        source, outcome = sales_evidence.record(db, deal.id, found, status="accepted", reason="crm_association")
        stats.add(outcome, source.status)
    db.commit()
    return _save(db, deal.id, "hubspot", status="done", searched={**searched, **stats}, warnings=warnings,
                 complete=not warnings, run_id=run_id)


# The run


def _run_provider(db: Session, deal: SalesDeal, name: str, members: list[tuple[int, str]], clues: dict, step: StepFn,
                  run_id: int | None, fireflies_left: int) -> dict:
    """One provider's search. An unexpected passing outage that escaped the provider's own retries is tried once
    more after a backoff; anything else is saved as the provider's failure (the other providers still run)."""
    from app import failures

    for attempt in range(2):
        try:
            if name == "calendar":
                return calendar(db, deal, members, clues, step, run_id)
            if name == "fireflies":
                return fireflies_step(db, deal, members, step, run_id, limit=fireflies_left)
            if name == "gmail":
                return gmail_step(db, deal, members, clues, step, run_id)
            return hubspot_step(db, deal, step, run_id)
        except BaseException as exc:
            db.rollback()
            if not isinstance(exc, Exception):
                raise  # Stop (RunCancelled) and interpreter exits are not provider failures
            category = _category(exc)
            if category == failures.SERVICE and attempt == 0:
                log.warning("source recovery: %s failed for deal %s, trying again: %s", name, deal.id, describe_error(exc))
                _sleep(RETRY_BACKOFF[0])
                continue
            if category == "waiting":
                until = getattr(exc, "until", None) or datetime.utcnow() + timedelta(minutes=5)
                return _save(db, deal.id, name, status="waiting", searched={}, complete=False, run_id=run_id,
                             warnings=[f"{LABELS[name]} asked Loop to wait; the search continues after {until:%Y-%m-%d %H:%M} UTC."],
                             next_check_at=until)
            log.exception("source recovery failed: deal %s, %s", deal.id, name)
            return _save(db, deal.id, name, status="failed", searched={}, warnings=[], complete=False,
                         error=describe_error(exc), run_id=run_id)
    raise AssertionError("unreachable")


def recover(db: Session, deal_id: int, *, providers: list[str] | None = None, starter_id: int | None = None,
            run_id: int | None = None, set_step: StepFn | None = None) -> dict:
    """Search the chosen providers (all by default) for one deal. Returns {"ok", "status", "providers": {...}}."""
    from app import sales_mode

    def step(name: str, payload: dict) -> None:
        if set_step:
            set_step(name, payload)  # raises RunCancelled after Stop

    if not sales_mode.is_on(db):
        return {"ok": True, "status": "skipped", "reason": "The Sales section is off for this workspace."}
    deal = db.get(SalesDeal, deal_id)
    if deal is None:
        return {"ok": False, "status": "failed", "error": "The opportunity no longer exists."}
    wanted = [p for p in PROVIDERS if p in (providers or PROVIDERS)]
    if "fireflies" in wanted and "calendar" not in wanted:
        wanted = ["calendar", *wanted]  # recordings are looked up by the deal's calendar meetings
        wanted = [p for p in PROVIDERS if p in wanted]
    members = accounts(db, deal, starter_id)
    results: dict[str, dict] = {}
    clues = sales_evidence.deal_clues(db, deal)
    passes = {name: 0 for name in wanted}       # times each provider ran in this run
    fireflies_left = FIREFLIES_PER_PASS          # meetings Fireflies may still look up in this run
    looked_up: set[str] = set()                  # past meetings Fireflies already considered in this run
    queue = list(wanted)
    while queue:
        name = queue.pop(0)
        revisit = passes[name] > 0
        passes[name] += 1
        step(name, {"status": "running", **({"revisit": passes[name] - 1} if revisit else {})})
        if name == "fireflies":
            looked_up |= meeting_keys(db, deal)
        result = _run_provider(db, deal, name, members, clues, step, run_id, fireflies_left)
        if name == "fireflies":
            fireflies_left -= int(result.get("checked") or 0)
        if revisit and name in results:
            previous = results[name]
            for key in ("accepted", "pending", "updated", "read", "checked", "found"):
                if key in previous or key in result:
                    result[key] = previous.get(key, 0) + result.get(key, 0)
            result["revisits"] = passes[name] - 1
        results[name] = result
        step(name, {**result, "status": result.get("status", "done")})
        if name == "calendar" and revisit and "fireflies" in wanted and "fireflies" not in queue:
            # A Calendar revisit found past meetings Fireflies has not considered: look for their recordings now.
            if (meeting_keys(db, deal) - looked_up and passes["fireflies"] <= MAX_REVISITS and fireflies_left > 0
                    and results.get("fireflies", {}).get("status") != "waiting"):
                queue.insert(0, "fireflies")
        if queue:
            continue
        again = sales_evidence.deal_clues(db, deal)
        grew = set(again["seen_emails"]) - set(clues["seen_emails"]) or set(again["titles"]) - set(clues["titles"])
        if not grew:
            break
        clues = again
        queue = [p for p in ("calendar", "gmail") if p in wanted and passes[p] <= MAX_REVISITS
                 and results.get(p, {}).get("status") not in ("waiting", "failed")]
    failed = [n for n, r in results.items() if r.get("status") == "failed"]
    overall = "failed" if failed and len(failed) == len(results) else ("partial" if failed or any(
        r.get("status") in ("partial", "waiting") for r in results.values()) else "done")
    waits = [r["next_check_at"] for r in results.values() if r.get("status") == "waiting" and r.get("next_check_at")]
    return {"ok": overall != "failed", "status": overall, "providers": results, "counts": sales_evidence.counts(db, deal.id),
            **({"next_check_at": min(waits)} if waits else {}),
            **({"error": "; ".join(f"{LABELS[n]}: {results[n].get('error', '')}" for n in failed)} if failed else {})}


# Waiting work


def resume_waiting(db: Session, now: datetime | None = None, *, limit: int = RESUME_PER_SWEEP) -> dict:
    """The scheduler's sweep: deals whose provider search is `waiting` and due again get a new `sales-recover:d<id>`
    run for those providers, acting for the member who started the waiting run (their own connections). Only due
    rows are read; archived and paused deals, busy deals and deals already refreshed since they became due are left
    alone; at most `limit` runs a sweep."""
    from app import context, sales_mode
    from app.database import SessionLocal
    from app.models import Membership, Run
    from app.services import jobs
    from app.services.sales_runs import busy
    from app.workspaces import in_workspace

    now = now or datetime.utcnow()
    if not sales_mode.is_on(db):
        return {"queued": 0}
    rows = (db.query(SalesRecovery)
            .join(SalesDeal, SalesDeal.id == SalesRecovery.deal_id)
            .filter(SalesRecovery.status == "waiting", SalesRecovery.next_check_at.isnot(None), SalesRecovery.next_check_at <= now,
                    SalesDeal.archived.is_(False), SalesDeal.paused.is_(False))
            .order_by(SalesRecovery.next_check_at).limit(limit * 4).all())
    due: dict[int, dict] = {}
    for row in rows:
        entry = due.setdefault(row.deal_id, {"providers": [], "run_id": row.run_id, "since": row.next_check_at})
        entry["providers"].append(row.provider)
        entry["run_id"] = entry["run_id"] or row.run_id
        entry["since"] = min(entry["since"], row.next_check_at)
    ws = context.require().id
    queued, skipped = 0, []
    for deal_id, entry in due.items():
        if queued >= limit:
            break
        kind = f"sales-recover:d{deal_id}"
        started = db.get(Run, entry["run_id"]) if entry["run_id"] else None
        user_id = started.created_by_user_id if started is not None else None
        with context.system():
            member = user_id and db.query(Membership.id).filter(Membership.workspace_id == ws, Membership.user_id == user_id).first()
        if not member:
            skipped.append({"deal_id": deal_id, "reason": "The member who started the search is no longer known."})
            continue
        if db.query(Run.id).filter(Run.kind == kind, Run.created_at >= entry["since"]).first():
            continue  # already refreshed since it became due (it waits again, or its rows were not rewritten)
        session = SessionLocal()
        try:
            with in_workspace(session, ws, user_id=user_id):
                if busy(session, deal_id):
                    continue
                jobs.enqueue(session, kind, task="sales-recover", trigger="recovery", started_by="system",
                             params={"deal_id": deal_id, "providers": [p for p in PROVIDERS if p in entry["providers"]]})
                queued += 1
        except Exception:
            log.exception("could not queue the waiting source refresh of deal %s", deal_id)
        finally:
            session.close()
    return {"queued": queued, "skipped": skipped[:20]}
