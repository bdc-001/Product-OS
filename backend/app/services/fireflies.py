"""Fireflies → Sales: each salesperson's recorded meetings recovered as evidence of the deal they were about (read only).

Fireflies is a personal connection: a key reads only its owner's meetings. Two paths use it:
- the daily sync (pipeline `fireflies-sync`, once per member with Fireflies connected) reads the member's meetings of
  the last DAYS days and offers each to the deal it fits (`sales_evidence.offer`, rules in services/sales_matching.py):
  a contact's email = accepted; only the company's domain, or several deals = waiting for a person to review;
- a deal's "Refresh sources" (services/sales_recovery.py) looks up the recordings of that deal's past calendar
  meetings, one meeting window at a time, and reads the full transcript.

Every request counts against the member's plan budget (services/sales_limits.py: a rolling 24 hours), the
connection test's too. Each meeting is recorded once per
deal (`external_id = "fireflies:<id>"`), however often it is read.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.errors import error_detail
from app.services.sales_matching import DealMatcher

log = logging.getLogger(__name__)

API = "https://api.fireflies.ai/graphql"
PAGE = 50
MAX_PAGES = 10
DAYS = 14
_FIELDS = """id title date duration transcript_url organizer_email participants
    meeting_attendees { email displayName }
    summary { overview action_items }"""
QUERY = """query Transcripts($fromDate: DateTime, $toDate: DateTime, $limit: Int, $skip: Int) {
  transcripts(fromDate: $fromDate, toDate: $toDate, limit: $limit, skip: $skip) {
    %s
  }
}""" % _FIELDS
ONE = """query Transcript($id: String!) {
  transcript(id: $id) {
    %s
    sentences { speaker_name text }
  }
}""" % _FIELDS
MAX_TRANSCRIPT = 1_500_000  # characters of one transcript kept


class FirefliesError(RuntimeError):
    """`status`: the HTTP status behind it (0 = Fireflies could not be reached or sent nothing readable), so
    app/failures.py tells a refused key (setup) from a passing outage (service)."""

    def __init__(self, message: str, *, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def api_key() -> str:
    """The member's own Fireflies key (a personal connection, resolved for the member the context acts for)."""
    return (settings.fireflies_api_key or "").strip()


def plan() -> str:
    return (getattr(settings, "fireflies_plan", "") or "free").strip().lower()


def _iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _post(key: str, query: str, variables: dict, *, user_id: int | None) -> dict:
    """One GraphQL request, counted against the member's budget when `user_id` is given."""
    from app.clients.http import post
    from app.services import sales_limits

    if user_id:
        sales_limits.take(user_id, "fireflies", plan())
    try:
        response = post(API, json={"query": query, "variables": variables}, headers={"Authorization": f"Bearer {key}"}, timeout=60)
    except Exception as exc:
        raise FirefliesError("Fireflies could not be reached: " + error_detail(exc)) from exc
    limited = response.status_code == 429
    body: dict = {}
    if not limited:
        if response.status_code in (401, 403):
            raise FirefliesError("Fireflies refused the key. Check it in Settings → Connections → Personal.",
                                 status=response.status_code)
        if response.status_code >= 400:
            raise FirefliesError(f"Fireflies request failed (HTTP {response.status_code}).", status=response.status_code)
        try:
            body = response.json() or {}
        except ValueError as exc:
            raise FirefliesError("Fireflies sent an unreadable answer.") from exc
        errors = body.get("errors") or []
        limited = any("too_many_requests" in str((e or {}).get("code") or (e.get("extensions") or {}).get("code") or "").lower()
                      or "rate limit" in str((e or {}).get("message") or "").lower() for e in errors if isinstance(e, dict))
        if errors and not limited:
            raise FirefliesError("Fireflies: " + error_detail(str(errors[0].get("message") or "request refused"), 300), status=400)
    if limited:
        if not user_id:
            raise FirefliesError("Fireflies is limiting requests for this key. Try again later.", status=429)
        try:
            retry_after = float(response.headers.get("Retry-After") or 0)
        except (TypeError, ValueError):
            retry_after = 0
        until = sales_limits.blocked(user_id, "fireflies", plan(), retry_after or None)
        raise sales_limits.ProviderWaiting("fireflies", until, f"Fireflies asked Loop to wait until {until:%H:%M} UTC.")
    return body.get("data") or {}


def transcripts(key: str, since: datetime, until: datetime | None = None, *, user_id: int | None = None,
                max_pages: int = MAX_PAGES) -> list[dict]:
    """The member's meetings between `since` and `until` (naive UTC), newest first (up to PAGE * max_pages)."""
    out: list[dict] = []
    for page in range(max_pages):
        variables = {"fromDate": _iso(since), "limit": PAGE, "skip": page * PAGE}
        if until is not None:
            variables["toDate"] = _iso(until)
        rows = (_post(key, QUERY, variables, user_id=user_id).get("transcripts")) or []
        out.extend(r for r in rows if isinstance(r, dict))
        if len(rows) < PAGE:
            break
    return out


def transcript(key: str, transcript_id: str, *, user_id: int | None = None) -> dict:
    """One meeting with its sentences (the full transcript)."""
    data = _post(key, ONE, {"id": transcript_id}, user_id=user_id).get("transcript")
    if not isinstance(data, dict) or str(data.get("id") or "") != transcript_id:
        raise FirefliesError("Fireflies did not return the requested transcript.", status=404)
    return data


def _emails(meeting: dict) -> set[str]:
    found: set[str] = set()
    for attendee in meeting.get("meeting_attendees") or []:
        if isinstance(attendee, dict) and attendee.get("email"):
            found.add(str(attendee["email"]).strip().lower())
    for item in meeting.get("participants") or []:
        for part in str(item).replace(";", ",").split(","):
            if "@" in part:
                found.add(part.strip().lower())
    if meeting.get("organizer_email"):
        found.add(str(meeting["organizer_email"]).strip().lower())
    return {e for e in found if "@" in e and "." in e.split("@")[-1]}


def _text(meeting: dict) -> str:
    """Title, summary, action items and, when read, every sentence with its speaker (Fireflies' own attribution)."""
    summary = meeting.get("summary") or {}
    parts = [str(meeting.get("title") or "Meeting").strip()]
    if summary.get("overview"):
        parts.append(str(summary["overview"]).strip())
    actions = summary.get("action_items")
    if actions:
        parts.append("Action items:\n" + (actions if isinstance(actions, str) else "\n".join(str(a) for a in actions)).strip())
    sentences = [s for s in meeting.get("sentences") or [] if isinstance(s, dict) and str(s.get("text") or "").strip()]
    if sentences:
        lines = [f"{str(s.get('speaker_name') or 'Speaker').strip()}: {str(s['text']).strip()}" for s in sentences]
        parts.append("Original transcript:\n" + "\n".join(lines))
    if meeting.get("transcript_url"):
        parts.append(f"Recording and transcript: {meeting['transcript_url']}")
    return "\n\n".join(p for p in parts if p)[:MAX_TRANSCRIPT]


def _when(meeting: dict) -> datetime:
    value = meeting.get("date")
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            return datetime.utcfromtimestamp(int(value) / 1000)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        return datetime.utcnow()


def _duration(meeting: dict) -> timedelta:
    try:
        minutes = float(meeting.get("duration") or 0)
    except (TypeError, ValueError):
        minutes = 0
    return timedelta(minutes=minutes) if 0 < minutes < 24 * 60 else timedelta(0)


def found(meeting: dict, user_id: int | None, internal: set[str] | None = None, *, meeting_key: str = ""):
    """A Fireflies meeting as a found source (the full transcript when its sentences were read)."""
    from app.services.sales_evidence import Found

    when = _when(meeting)
    internal = internal or set()
    names = {str(a.get("email") or "").strip().lower(): str(a.get("displayName") or "")
             for a in meeting.get("meeting_attendees") or [] if isinstance(a, dict)}
    people = [{"email": e, "name": names.get(e, ""), "internal": e.rsplit("@", 1)[-1] in internal} for e in sorted(_emails(meeting))]
    full = bool(meeting.get("sentences"))
    return Found(provider="fireflies", external_id=f"fireflies:{meeting.get('id')}", kind="transcript" if full else "meeting",
                 title=str(meeting.get("title") or "Meeting")[:300], text=_text(meeting), occurred_at=when,
                 ends_at=(when + _duration(meeting)) if _duration(meeting) else None, participants=people,
                 url=str(meeting.get("transcript_url") or "")[:500], found_by_user_id=user_id,
                 meta={"full_transcript": full, **({"meeting_key": meeting_key} if meeting_key else {})})


def sync_member(db: Session, user_id: int, user_email: str, *, days: int = DAYS) -> dict:
    """Recover the member's recent Fireflies meetings on the deals they fit. Returns the run result."""
    from app import sales_mode
    from app.services import sales_evidence, sales_limits
    from app.services.sales_sync import team_domains

    if not sales_mode.is_on(db):
        return {"ok": True, "status": "skipped", "reason": "The Sales section is off for this workspace."}
    key = api_key()
    if not key:
        return {"ok": True, "status": "skipped", "reason": "Connect Fireflies in Settings → Connections → Personal."}
    try:
        meetings = transcripts(key, datetime.utcnow() - timedelta(days=days), user_id=user_id)
    except sales_limits.ProviderWaiting as exc:
        return {"ok": True, "status": "waiting", "reason": str(exc), "next_check_at": exc.until.isoformat() + "Z"}
    except FirefliesError as exc:
        return {"ok": False, "status": "failed", "error": str(exc)}
    matcher = DealMatcher(db, user_email)  # same matching rules as the Google Calendar sync (sales_matching.py)
    internal = team_domains(db)
    known = sales_evidence.known_statuses(db, [f"fireflies:{m.get('id')}" for m in meetings if m.get("id")])
    logged, pending, already, unmatched, ambiguous = 0, 0, 0, [], []
    for meeting in meetings:
        if not meeting.get("id"):
            continue
        external_id = f"fireflies:{meeting.get('id')}"
        deals, how = matcher.match(_emails(meeting))
        title = str(meeting.get("title") or "Meeting")[:120]
        if not deals:
            if external_id in known:
                already += 1
            else:
                unmatched.append(title)
            continue
        if not sales_evidence.needs_offer(known.get(external_id, {}), deals):
            already += 1  # every deal it fits already has it decided or accepted
            continue
        before = dict(known.get(external_id, {}))
        placed = sales_evidence.offer(db, deals, how, found(meeting, user_id, internal))
        if not placed:
            ambiguous.append(title)  # fits too many deals to offer for review
            continue
        db.commit()  # one meeting at a time: a later failure never loses earlier ones
        known[external_id] = {**before, **{d: src.status for d, (src, _) in placed.items()}}
        if any(src.status == "accepted" and before.get(d) != "accepted" for d, (src, _) in placed.items()):
            logged += 1
        elif any(outcome == "created" for _, outcome in placed.values()):
            pending += 1
            if len(placed) > 1:
                ambiguous.append(title)
        else:
            already += 1
    db.commit()
    return {"ok": True, "status": "done", "read": len(meetings), "logged": logged, "to_review": pending, "already_logged": already,
            "unmatched": unmatched[:20], "ambiguous": ambiguous[:20], "unmatched_count": len(unmatched), "ambiguous_count": len(ambiguous)}
