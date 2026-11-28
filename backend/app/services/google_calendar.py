"""Google Calendar → Sales: each salesperson's meetings with prospects logged on the deal they were about (read only).

Google Calendar is a personal connection (`store.PERSONAL_PROVIDERS`): every member connects their own Google
account with OAuth (Settings → Connections → Personal → Sales). The OAuth client is the platform's
(`GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET`); without it the integration is not offered. The member's
refresh token, access token and its expiry are stored encrypted in their connection; the access token is refreshed
when it expires. Only Google's fixed hosts are called.

The sync (pipeline `calendar-sync`, started for every connected member by the daily sync) reads the member's primary
calendar for the last DAYS days (a deal's "Refresh sources" reads every calendar the member can read, `calendars`). Cancelled, all-day and declined events and events without anyone from outside the
member's company are skipped. Each remaining event is matched to exactly one deal with the same rules as Fireflies
(`sales_matching.DealMatcher`) and logged once (`SalesInteraction.external_id = "gcal:<event id>"`). An event is not
logged when a Fireflies meeting is already logged on the same deal within OVERLAP of its start (the same call).
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import error_detail

log = logging.getLogger(__name__)

PROVIDER = "google_calendar"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
EVENTS_URL = f"{CALENDAR_API}/calendars/primary/events"
CALENDAR_LIST_URL = f"{CALENDAR_API}/users/me/calendarList"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
SCOPES = f"openid email {CALENDAR_SCOPE}"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}

STATE_KIND = "gcal_oauth"  # auth_tokens.kind of the one-time OAuth nonce
STATE_TTL = timedelta(minutes=15)
DAYS = 14
PAGE = 250
MAX_EVENTS = 500
OVERLAP = timedelta(minutes=30)
DESCRIPTION_LIMIT = 1500
MAX_CALENDARS = 20            # calendars read per member by a deal's refresh (the primary first)
CALENDAR_LIST_PAGES = 5
RATE_WAIT = timedelta(minutes=5)   # Google said "too many requests" without a Retry-After
EXPIRY_MARGIN = timedelta(seconds=60)

UNAVAILABLE = ("Not available on this server yet: an operator must set GOOGLE_OAUTH_CLIENT_ID and "
               "GOOGLE_OAUTH_CLIENT_SECRET.")
RECONNECT = "Connect Google Calendar again in Settings → Connections → Personal."


class GoogleCalendarError(RuntimeError):
    """A problem a person can act on. `reconnect`: the stored grant no longer works. `status`: the HTTP status
    behind it (0 = Google could not be reached or sent nothing readable), so app/failures.py tells a refused grant
    (setup) from a passing outage (service)."""

    def __init__(self, message: str, *, reconnect: bool = False, status: int = 0, code: str = "") -> None:
        super().__init__(message)
        self.reconnect = reconnect
        self.status = 401 if reconnect and not status else status
        self.code = code


class CalendarRateLimited(GoogleCalendarError):
    """Google asked to slow down (HTTP 429, or 403 with a rate-limit reason): try again at `until` (naive UTC)."""

    def __init__(self, until: datetime) -> None:
        super().__init__(f"Google Calendar is limiting requests for this account; it is asked again after {until:%H:%M} UTC.",
                         status=429)
        self.until = until


def retry_at(response, default: timedelta = RATE_WAIT) -> datetime:
    """When a "too many requests" answer may be asked again: its Retry-After seconds (at most a day), else `default`."""
    try:
        seconds = float(response.headers.get("Retry-After") or 0)
    except (TypeError, ValueError, AttributeError):
        seconds = 0
    wait = timedelta(seconds=min(seconds, 86400)) if seconds > 0 else default
    return datetime.utcnow().replace(microsecond=0) + wait


# OAuth client (platform settings)


def client_credentials() -> tuple[str, str]:
    return (str(settings.env_value("google_oauth_client_id") or "").strip(),
            str(settings.env_value("google_oauth_client_secret") or "").strip())


def configured() -> bool:
    client_id, client_secret = client_credentials()
    return bool(client_id and client_secret)


def redirect_uri() -> str:
    """Same shape as the Cliq redirect: the app's public address, proxied to the API."""
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    return f"{base}/api/connections/{PROVIDER}/callback"


def _nonce_hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode("utf-8")).hexdigest()


def start(db: Session, *, workspace_id: int, user_id: int, user_email: str) -> str:
    """The Google sign-in address for this member. The `state` is signed, expires, names the member and the
    workspace, and carries a one-time nonce (stored hashed in `auth_tokens`): only the sign-in started last works,
    and only once."""
    from app.connections import crypto
    from app.models import AuthToken

    if not configured():
        raise GoogleCalendarError(UNAVAILABLE, code="not_configured")
    now = datetime.utcnow()
    # A newer sign-in replaces any unfinished one.
    db.query(AuthToken).filter(AuthToken.kind == STATE_KIND, AuthToken.user_id == user_id, AuthToken.workspace_id == workspace_id,
                               AuthToken.used_at.is_(None)).update({AuthToken.used_at: now}, synchronize_session=False)
    nonce = secrets.token_urlsafe(24)
    db.add(AuthToken(kind=STATE_KIND, token_hash=_nonce_hash(nonce), email=(user_email or "").lower(), user_id=user_id,
                     workspace_id=workspace_id, created_by_user_id=user_id, created_at=now, expires_at=now + STATE_TTL))
    db.commit()
    state = crypto.sign({"ws": workspace_id, "u": user_id, "by": user_email, "p": PROVIDER, "n": nonce},
                        ttl_seconds=int(STATE_TTL.total_seconds()))
    client_id, _ = client_credentials()
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    if user_email and "@" in user_email:
        query["login_hint"] = user_email
    return f"{AUTH_URL}?{urlencode(query)}"


def claim_state(db: Session, raw_state: str) -> dict | None:
    """The state's payload when it is genuine, unexpired, unused, for this provider, and its member still belongs
    to the workspace; marks it used. None otherwise (tampered, expired, replayed, replaced or wrong member)."""
    from app import context
    from app.connections import crypto
    from app.models import AuthToken, Membership

    state = crypto.unsign(raw_state or "")
    if not state or state.get("p") != PROVIDER:
        return None
    nonce = str(state.get("n") or "")
    try:
        workspace_id, user_id = int(state.get("ws") or 0), int(state.get("u") or 0)
    except (TypeError, ValueError):
        return None
    if not (nonce and workspace_id and user_id):
        return None
    now = datetime.utcnow()
    claimed = db.execute(
        update(AuthToken)
        .where(AuthToken.kind == STATE_KIND, AuthToken.token_hash == _nonce_hash(nonce), AuthToken.used_at.is_(None),
               AuthToken.expires_at > now, AuthToken.user_id == user_id, AuthToken.workspace_id == workspace_id)
        .values(used_at=now)
    ).rowcount
    db.commit()
    if not claimed:
        return None
    with context.system():
        member = db.query(Membership.id).filter(Membership.user_id == user_id, Membership.workspace_id == workspace_id).first()
    return state if member else None


# Token endpoint


def _token_request(form: dict) -> dict:
    from app.clients.http import post

    client_id, client_secret = client_credentials()
    if not (client_id and client_secret):
        raise GoogleCalendarError(UNAVAILABLE, code="not_configured")
    try:
        response = post(TOKEN_URL, data={**form, "client_id": client_id, "client_secret": client_secret}, timeout=20)
    except Exception as exc:
        raise GoogleCalendarError("Google could not be reached: " + error_detail(exc)) from exc
    try:
        data = response.json() if response.content else {}
    except ValueError:
        data = {}
    if response.status_code >= 400 or not data.get("access_token"):
        error = str(data.get("error") or f"HTTP {response.status_code}")
        if error in {"invalid_grant", "unauthorized_client", "invalid_client"}:
            if error == "invalid_client":
                raise GoogleCalendarError("Google refused this server's OAuth client. An operator must check "
                                          "GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET.", status=401)
            raise GoogleCalendarError("Google no longer accepts this connection (access was removed or expired). " + RECONNECT,
                                      reconnect=True)
        raise GoogleCalendarError("Google did not return a token: " + error_detail(error, 120), status=response.status_code)
    return data


def _expiry(data: dict) -> str:
    try:
        seconds = int(data.get("expires_in") or 3600)
    except (TypeError, ValueError):
        seconds = 3600
    return (datetime.utcnow() + timedelta(seconds=seconds)).replace(microsecond=0).isoformat()


def _parse_expiry(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value or ""))
    except ValueError:
        return None


def access_token(values: dict) -> tuple[str, dict]:
    """A usable access token from a connection's values, and the refreshed tokens to store ({} when unchanged)."""
    token = str(values.get("access_token") or "")
    expires = _parse_expiry(values.get("expires_at"))
    if token and expires and expires > datetime.utcnow() + EXPIRY_MARGIN:
        return token, {}
    refresh = str(values.get("refresh_token") or "")
    if not refresh:
        raise GoogleCalendarError("Not connected yet. Use Connect with Google.", reconnect=True)
    data = _token_request({"grant_type": "refresh_token", "refresh_token": refresh})
    refreshed = {"access_token": data["access_token"], "expires_at": _expiry(data)}
    if data.get("refresh_token"):
        refreshed["refresh_token"] = data["refresh_token"]
    return data["access_token"], refreshed


def _id_token_email(id_token: str) -> str:
    """The verified email in the id_token Google's token endpoint returned to us over TLS (OIDC Core 3.1.3.7 lets a
    client that got it straight from the token endpoint skip the signature check); checks audience and issuer."""
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, AttributeError):
        return ""
    if not isinstance(claims, dict) or claims.get("iss") not in GOOGLE_ISSUERS or claims.get("aud") != client_credentials()[0]:
        return ""
    if claims.get("email_verified") not in (True, "true"):
        return ""
    return str(claims.get("email") or "").strip().lower()


def userinfo_email(token: str) -> str:
    from app.clients.http import get

    try:
        response = get(USERINFO_URL, headers={"Authorization": f"Bearer {token}"}, timeout=20)
        data = response.json() if response.status_code == 200 and response.content else {}
    except Exception as exc:
        log.warning("Google userinfo lookup failed: %s", error_detail(exc))
        return ""
    return str(data.get("email") or "").strip().lower() if isinstance(data, dict) else ""


def connect(db: Session, code: str, *, actor: str = ""):
    """Finish the OAuth round trip for the member in the current context: exchange the code, store the tokens in
    their personal connection, then test it. Returns the TestResult."""
    from app.connections import store

    if not code:
        raise GoogleCalendarError("Google did not send a sign-in code. Start Connect with Google again.", status=400)
    data = _token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri()})
    granted = set(str(data.get("scope") or "").split())
    if granted and CALENDAR_SCOPE not in granted:
        raise GoogleCalendarError("Google did not grant calendar access. Connect again and allow Loop to see your calendar events.", status=403)
    email = _id_token_email(str(data.get("id_token") or "")) or userinfo_email(data["access_token"])
    row = store.get_connection(db, PROVIDER)
    before = str((row.config or {}).get("email") or "") if row else ""
    values = {"access_token": data["access_token"], "expires_at": _expiry(data), "email": email}
    clear: list[str] = []
    if data.get("refresh_token"):
        values["refresh_token"] = data["refresh_token"]
    elif before and email and before != email:
        clear.append("refresh_token")  # a kept refresh token belongs to the other Google account
    store.save_connection(db, PROVIDER, values, clear=clear, actor=actor)
    store.audit(db, "connection.oauth", f"{PROVIDER}:default", {}, actor)
    db.commit()
    return store.test_connection(db, PROVIDER)


def revoke(token: str) -> bool:
    """Best effort: tell Google to forget the grant (Disconnect)."""
    from app.clients.http import post

    if not token:
        return False
    try:
        response = post(REVOKE_URL, data={"token": token}, timeout=10)
        return response.status_code == 200
    except Exception as exc:
        log.warning("Google token revoke failed: %s", error_detail(exc))
        return False


# Calendar API


def _rate_limited(response) -> bool:
    """Google's 403 "rateLimitExceeded" / "userRateLimitExceeded" is a limit, not a refusal."""
    try:
        errors = ((response.json() or {}).get("error") or {}).get("errors") or []
    except (ValueError, AttributeError):
        return False
    return any(str((e or {}).get("reason") or "") in ("rateLimitExceeded", "userRateLimitExceeded") for e in errors if isinstance(e, dict))


def _calendar_get(token: str, params: dict, url: str = EVENTS_URL) -> dict:
    from app.clients.http import get

    try:
        response = get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except Exception as exc:
        raise GoogleCalendarError("Google Calendar could not be reached: " + error_detail(exc)) from exc
    if response.status_code == 401:
        raise GoogleCalendarError("Google refused the calendar access. " + RECONNECT, reconnect=True)
    if response.status_code == 429 or (response.status_code == 403 and _rate_limited(response)):
        raise CalendarRateLimited(retry_at(response))
    if response.status_code == 403:
        try:
            reason = str(((response.json() or {}).get("error") or {}).get("message") or "")
        except (ValueError, AttributeError):
            reason = ""
        raise GoogleCalendarError("Google refused to read the calendar" + (f" ({error_detail(reason, 160)})" if reason else "")
                                  + ". The Google Calendar API must be enabled for this server's OAuth client, and the "
                                    "calendar permission allowed when connecting.", status=403)
    if response.status_code == 404:
        raise GoogleCalendarError("Google Calendar could not find this calendar (it was removed or is no longer shared).", status=404)
    if response.status_code >= 400:
        raise GoogleCalendarError(f"Google Calendar request failed (HTTP {response.status_code}).", status=response.status_code)
    try:
        body = response.json()
    except ValueError as exc:
        raise GoogleCalendarError("Google Calendar sent an unreadable answer.") from exc
    return body if isinstance(body, dict) else {}


def _rfc3339(when: datetime) -> str:
    return when.replace(microsecond=0).isoformat() + "Z"


def peek(token: str) -> list[dict]:
    """One event from the primary calendar (the connection test)."""
    return [i for i in _calendar_get(token, {"maxResults": 1}).get("items") or [] if isinstance(i, dict)]


def calendars(token: str) -> tuple[list[dict], list[str]]:
    """The calendars this member can read events of, the primary first (as id "primary"), at most MAX_CALENDARS,
    and warnings about the ones that cannot be read. Listing calendars is a separate permission from reading events:
    when the list fails, the primary calendar is still read (and the warning says the list is incomplete)."""
    found: list[dict] = [{"id": "primary", "summary": "Primary calendar", "primary": True}]
    warnings: list[str] = []
    page_token, pages = "", 0
    try:
        while True:
            params = {"maxResults": 250, **({"pageToken": page_token} if page_token else {})}
            body = _calendar_get(token, params, CALENDAR_LIST_URL)
            for item in body.get("items") or []:
                if not isinstance(item, dict) or item.get("deleted") or not item.get("id"):
                    continue
                name = str(item.get("summaryOverride") or item.get("summary") or item["id"])[:120]
                if item.get("primary"):
                    found[0] = {"id": "primary", "summary": name, "primary": True}
                    continue
                if item.get("accessRole") == "freeBusyReader":
                    warnings.append(f"{name}: only free/busy times can be read; meeting details need read access.")
                    continue
                if all(c["id"] != item["id"] for c in found):
                    found.append({"id": str(item["id"]), "summary": name, "primary": False})
            page_token, pages = str(body.get("nextPageToken") or ""), pages + 1
            if not page_token:
                break
            if pages >= CALENDAR_LIST_PAGES:
                warnings.append("The calendar list is incomplete; more calendars may exist.")
                break
    except CalendarRateLimited:
        raise
    except GoogleCalendarError as exc:
        if exc.reconnect:
            raise
        warnings.append(f"Could not list all calendars ({exc}); the primary calendar is still read.")
    if len(found) > MAX_CALENDARS:
        warnings.append(f"{len(found) - MAX_CALENDARS} more calendars were not read (at most {MAX_CALENDARS}).")
        found = found[:MAX_CALENDARS]
    return found, warnings


def events(token: str, since: datetime, until: datetime, *, limit: int = MAX_EVENTS, query: str = "",
           show_deleted: bool = False, calendar_id: str = "primary") -> list[dict]:
    """One calendar's events (the primary by default) that start between `since` and `until` (naive UTC), oldest
    first, at most `limit`. `query`: Google's free-text search (title, description, location, attendees' names and
    emails)."""
    from urllib.parse import quote

    url = EVENTS_URL if calendar_id == "primary" else f"{CALENDAR_API}/calendars/{quote(calendar_id, safe='')}/events"
    out: list[dict] = []
    page_token = ""
    while len(out) < limit:
        params = {"timeMin": _rfc3339(since), "timeMax": _rfc3339(until), "singleEvents": "true", "orderBy": "startTime",
                  "maxResults": min(PAGE, limit - len(out))}
        if query:
            params["q"] = query[:200]
        if show_deleted:
            params["showDeleted"] = "true"
        if page_token:
            params["pageToken"] = page_token
        body = _calendar_get(token, params, url)
        out.extend(i for i in body.get("items") or [] if isinstance(i, dict))
        page_token = str(body.get("nextPageToken") or "")
        if not page_token:
            break
    return out[:limit]


# Sync


def _start(event: dict) -> datetime | None:
    """Naive UTC start, or None for all-day events (only a `date`)."""
    value = (event.get("start") or {}).get("dateTime")
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _calendar_address(email: str) -> bool:
    """Rooms, resources and group calendars, not people."""
    return email.endswith("calendar.google.com")


def _people(event: dict) -> list[dict]:
    """The event's attendees who are people (not rooms), with the organizer when not listed."""
    people: list[dict] = []
    seen: set[str] = set()
    for item in list(event.get("attendees") or []) + [event.get("organizer") or {}]:
        if not isinstance(item, dict) or item.get("resource"):
            continue
        email = str(item.get("email") or "").strip().lower()
        if "@" not in email or "." not in email.split("@")[-1] or _calendar_address(email) or email in seen:
            continue
        seen.add(email)
        people.append({**item, "email": email})
    return people


_TAGS = re.compile(r"<[^>]+>")
_BREAKS = re.compile(r"<\s*(?:br|/p|/div|/li)\s*/?\s*>", re.I)


def plain_text(value: str) -> str:
    text = _BREAKS.sub("\n", str(value or ""))
    text = html.unescape(_TAGS.sub("", text))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _text(event: dict, people: list[dict]) -> str:
    parts = [str(event.get("summary") or "Meeting").strip()]
    description = plain_text(event.get("description") or "")
    if description:
        if len(description) > DESCRIPTION_LIMIT:
            description = description[:DESCRIPTION_LIMIT - 1].rstrip() + "…"
        parts.append(description)
    names = [f"{p['displayName']} <{p['email']}>" if p.get("displayName") else p["email"] for p in people]
    if names:
        parts.append("Attendees: " + ", ".join(names))
    return "\n\n".join(p for p in parts if p)[:4000]


def _external_id(event_id: str) -> str:
    external = f"gcal:{event_id}"
    if len(external) <= 120:
        return external
    return "gcal:h-" + hashlib.sha256(event_id.encode("utf-8")).hexdigest()[:48]


def _end(event: dict) -> datetime | None:
    value = (event.get("end") or {}).get("dateTime")
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo is not None else parsed


def meeting_key(event: dict) -> str:
    """The meeting's identity across calendars: its iCalendar UID and start (a recurring meeting's instances differ)."""
    start = _start(event)
    return f"{event.get('iCalUID') or event.get('id')}|{start.isoformat() if start else ''}"[:200]


def found_event(event: dict, people: list[dict], user_id: int | None, internal: set[str]):
    """A calendar event as a found source. A meeting record says who was invited when, never what was said."""
    from app.services.sales_evidence import Found

    own = {p["email"] for p in people if p.get("self")}
    participants = [{"email": p["email"], "name": str(p.get("displayName") or ""),
                     "internal": p["email"] in own or p["email"].rsplit("@", 1)[-1] in internal,
                     "response": str(p.get("responseStatus") or "")} for p in people]
    return Found(provider="calendar", external_id=_external_id(str(event.get("id") or "")), kind="meeting",
                 title=str(event.get("summary") or "Meeting")[:300], text=_text(event, people), occurred_at=_start(event),
                 ends_at=_end(event), participants=participants, url=str(event.get("htmlLink") or "")[:500],
                 found_by_user_id=user_id, meta={"meeting_key": meeting_key(event), "event_id": str(event.get("id") or "")})


def _fail(db: Session, row, exc: GoogleCalendarError) -> dict:
    if exc.reconnect and row is not None:
        # Out of the daily sync until the member connects again (scheduler.members_with skips errors).
        row.status = "error"
        row.last_error = str(exc)[:800]
        row.updated_at = datetime.utcnow()
        db.add(row)
        db.commit()
    return {"ok": False, "status": "failed", "error": str(exc)}


def sync_member(db: Session, user_id: int, user_email: str, *, days: int = DAYS) -> dict:
    """Log the member's recent calendar meetings on their deals. Returns the run result."""
    from app import sales_mode
    from app.connections import store
    from app.services.sales_matching import DealMatcher

    if not sales_mode.is_on(db):
        return {"ok": True, "status": "skipped", "reason": "The Sales section is off for this workspace."}
    if not configured():
        return {"ok": True, "status": "skipped", "reason": UNAVAILABLE}
    row = store.get_connection(db, PROVIDER)
    values = store.connection_values(db, row) if row else {}
    if not values.get("refresh_token"):
        return {"ok": True, "status": "skipped", "reason": "Connect Google Calendar in Settings → Connections → Personal."}
    now = datetime.utcnow()
    since = now - timedelta(days=days)
    try:
        token, refreshed = access_token(values)
        if refreshed:
            store.store_tokens(db, PROVIDER, refreshed)
        found = events(token, since, now, show_deleted=True)
    except CalendarRateLimited as exc:
        return {"ok": True, "status": "waiting", "reason": str(exc), "next_check_at": exc.until.isoformat() + "Z"}
    except GoogleCalendarError as exc:
        return _fail(db, row, exc)

    from app.models import SalesSource
    from app.services import sales_evidence
    from app.services.sales_sync import team_domains

    matcher = DealMatcher(db, user_email)
    internal = team_domains(db)
    own = (user_email or "").strip().lower()
    known = sales_evidence.known_statuses(db, [_external_id(str(e.get("id") or "")) for e in found if e.get("id")])
    recorded: dict[int, list[datetime]] = {}
    for deal_id, when in (db.query(SalesSource.deal_id, SalesSource.occurred_at)
                          .filter(SalesSource.provider == "fireflies", SalesSource.status == "accepted",
                                  SalesSource.occurred_at >= since - OVERLAP).all()):
        if when is not None:
            recorded.setdefault(deal_id, []).append(when)

    logged = pending = already = overlap = retired = 0
    skipped = {"cancelled": 0, "all_day": 0, "declined": 0, "internal": 0}
    unmatched: list[str] = []
    ambiguous: list[str] = []
    for event in found:
        event_id = str(event.get("id") or "")
        if not event_id:
            continue
        external_id = _external_id(event_id)
        if event.get("status") == "cancelled":
            skipped["cancelled"] += 1
            if known.get(external_id):
                for source in db.query(SalesSource).filter(SalesSource.external_id == external_id).all():
                    retired += sales_evidence.retire(db, source, "The meeting was cancelled.")
                db.commit()
            continue
        start = _start(event)
        if start is None:
            skipped["all_day"] += 1
            continue
        people = _people(event)
        if any((p.get("self") or p["email"] == own) and p.get("responseStatus") == "declined" for p in people):
            skipped["declined"] += 1
            continue
        emails = {p["email"] for p in people if not p.get("self") and p["email"] != own}
        if not matcher.outside(emails):
            skipped["internal"] += 1
            continue
        deals, how = matcher.match(emails)
        title = str(event.get("summary") or "Meeting")[:120]
        if not deals:
            if external_id in known:
                already += 1
            else:
                unmatched.append(title)
            continue
        if not sales_evidence.needs_offer(known.get(external_id, {}), deals):
            already += 1
            continue
        if len(deals) == 1 and external_id not in known and any(abs(when - start) <= OVERLAP for when in recorded.get(next(iter(deals)), [])):
            overlap += 1  # the same call, already recovered from Fireflies with its transcript
            continue
        before = dict(known.get(external_id, {}))
        placed = sales_evidence.offer(db, deals, how, found_event(event, people, user_id, internal))
        if not placed:
            ambiguous.append(title)
            continue
        db.commit()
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
    return {"ok": True, "status": "done", "read": len(found), "logged": logged, "to_review": pending, "already_logged": already,
            "fireflies_overlap": overlap, "retired": retired, "skipped": skipped,
            "unmatched": unmatched[:20], "ambiguous": ambiguous[:20], "unmatched_count": len(unmatched), "ambiguous_count": len(ambiguous)}


def wait_for_fireflies(db: Session, user_id: int, *, timeout: float = 180.0, poll: float = 5.0, sleep=time.sleep) -> bool:
    """Let the member's running Fireflies sync finish first, so a call it logs (with its transcript) is seen by the
    overlap check. The daily sync queues Fireflies before the calendar and the worker claims runs in order, so only a
    *running* Fireflies run is waited for (a queued one would never start while this waits on a single worker)."""
    from app.models import Run

    kind = f"fireflies-sync:u{user_id}"
    deadline = time.monotonic() + timeout
    while db.query(Run.id).filter(Run.kind == kind, Run.status == "running").first() is not None:
        if time.monotonic() >= deadline:
            return False
        sleep(poll)
    return True
