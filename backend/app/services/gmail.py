"""Gmail → Sales: emails with a deal's people, read from each member's own mailbox (read only).

Gmail is a personal connection (`store.PERSONAL_PROVIDERS`) connected through the workspace's own Google sign-in app
(services/google_app.py). Scope `gmail.readonly`: Loop can never send, change or delete mail. A deal's "Refresh
sources" (services/sales_recovery.py) searches the mailboxes of the deal's owner and of the member who asked, with at
most three queries (the deal's people; its company, deal names and domains; its meeting titles), reads each message
once (plain text, at most BODY_LIMIT characters; attachments are not read) and offers it to the deal by the usual
rules: a contact's email among the participants = accepted; anything weaker waits for a person. Only Google's fixed
hosts are called.
"""

from __future__ import annotations

import base64
import binascii
import logging
from datetime import datetime, timezone
from email.utils import getaddresses, parsedate_to_datetime

from app.errors import error_detail
from app.services import google_app
from app.services.google_app import GoogleAppError, OAuthIntegration

log = logging.getLogger(__name__)

PROVIDER = "gmail"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
INTEGRATION = OAuthIntegration(provider=PROVIDER, name="Gmail", scope=SCOPE, state_kind="gmail_oauth")
API = "https://gmail.googleapis.com/gmail/v1/users/me"
PER_QUERY = 30          # messages listed per query (more found = the coverage says the list was cut)
BODY_LIMIT = 40_000     # characters of one message kept
MAX_EMAILS_IN_QUERY = 20
MAX_NAMES_IN_QUERY = 8
MAX_TITLES_IN_QUERY = 4


class GmailRateLimited(GoogleAppError):
    """Gmail asked to slow down (HTTP 429, or 403 with a rate-limit reason): try again at `until` (naive UTC)."""

    def __init__(self, until: datetime) -> None:
        super().__init__(f"Gmail is limiting requests for this mailbox; it is asked again after {until:%H:%M} UTC.")
        self.until = until
        self.status = 429


def _error(message: str, status: int, *, reconnect: bool = False) -> GoogleAppError:
    """A Gmail problem with the HTTP status behind it (0 = not reached or unreadable: a passing outage)."""
    exc = GoogleAppError(message, reconnect=reconnect)
    exc.status = status
    return exc


def _rate_limited(response) -> bool:
    try:
        errors = ((response.json() or {}).get("error") or {}).get("errors") or []
    except (ValueError, AttributeError):
        return False
    return any(str((e or {}).get("reason") or "") in ("rateLimitExceeded", "userRateLimitExceeded") for e in errors if isinstance(e, dict))


def _get(token: str, path: str, params: dict | None = None) -> dict:
    from app.clients.http import get

    try:
        response = get(f"{API}{path}", params=params or {}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except Exception as exc:
        raise _error("Gmail could not be reached: " + error_detail(exc), 0) from exc
    if response.status_code == 401:
        raise _error("Google refused the Gmail access. " + INTEGRATION.reconnect, 401, reconnect=True)
    if response.status_code == 429 or (response.status_code == 403 and _rate_limited(response)):
        from app.services.google_calendar import retry_at

        raise GmailRateLimited(retry_at(response))
    if response.status_code == 403:
        try:
            reason = str(((response.json() or {}).get("error") or {}).get("message") or "")
        except (ValueError, AttributeError):
            reason = ""
        raise _error("Google refused to read Gmail" + (f" ({error_detail(reason, 160)})" if reason else "")
                     + ". The Gmail API must be enabled in the workspace's Google Cloud project, and Gmail "
                       "access allowed when connecting.", 403)
    if response.status_code >= 400:
        raise _error(f"Gmail request failed (HTTP {response.status_code}).", response.status_code)
    try:
        body = response.json()
    except ValueError as exc:
        raise _error("Gmail sent an unreadable answer.", 0) from exc
    return body if isinstance(body, dict) else {}


def profile(token: str) -> str:
    """The mailbox's address (the connection test)."""
    return str(_get(token, "/profile").get("emailAddress") or "").lower()


def search(token: str, query: str, limit: int = PER_QUERY) -> tuple[list[str], bool]:
    """Message ids for one Gmail query, and whether more exist than `limit`."""
    body = _get(token, "/messages", {"q": query, "maxResults": limit})
    ids = [str(m.get("id")) for m in body.get("messages") or [] if isinstance(m, dict) and m.get("id")]
    return ids, bool(body.get("nextPageToken"))


def message(token: str, message_id: str) -> dict:
    return _get(token, f"/messages/{message_id}", {"format": "full"})


# Queries


def _quote(value: str) -> str:
    return '"' + value.replace('"', " ").strip() + '"'


def queries(clues: dict) -> list[dict]:
    """Up to three searches from a deal's clues: its people (emails and full names), its company (names, domains and
    deal names) and its meetings (titles). Each is {"label", "q"}."""
    out: list[dict] = []
    emails = (clues.get("emails") or []) + (clues.get("seen_emails") or [])
    emails = list(dict.fromkeys(emails))[:MAX_EMAILS_IN_QUERY]
    names = (clues.get("names") or [])[:MAX_NAMES_IN_QUERY]
    people = [f"from:{e} OR to:{e} OR cc:{e}" for e in emails] + [_quote(n) for n in names]
    if people:
        out.append({"label": "people", "q": "{" + " ".join(f"({p})" for p in people) + "}"})
    # Company names and domains only: a generic deal name ("Renewal", "Pilot") would match half the mailbox.
    company = [_quote(c) for c in clues.get("companies") or []]
    company += [f"from:{d} OR to:{d}" for d in clues.get("domains") or []]
    if company:
        out.append({"label": "company", "q": "{" + " ".join(f"({c})" for c in company) + "}"})
    titles = [_quote(t) for t in (clues.get("titles") or [])[:MAX_TITLES_IN_QUERY] if len(t.strip()) >= 6]
    if titles:
        out.append({"label": "meetings", "q": "{" + " ".join(titles) + "}"})
    return out


# Messages


def _header(headers: list[dict], name: str) -> str:
    for h in headers or []:
        if isinstance(h, dict) and str(h.get("name") or "").lower() == name.lower():
            return str(h.get("value") or "")
    return ""


def _decode(data: str) -> str:
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
    except (binascii.Error, ValueError):
        return ""


def _parts(part: dict):
    yield part
    for child in part.get("parts") or []:
        if isinstance(child, dict):
            yield from _parts(child)


def body_text(payload: dict) -> str:
    """The message's readable text: its text/plain part, else its HTML part as text. Attachments are skipped."""
    from app.services.google_calendar import plain_text

    plain, html_body = "", ""
    for part in _parts(payload or {}):
        if (part.get("filename") or "").strip():
            continue  # an attachment
        mime = str(part.get("mimeType") or "").lower()
        data = str((part.get("body") or {}).get("data") or "")
        if not data:
            continue
        if mime == "text/plain" and not plain:
            plain = _decode(data)
        elif mime == "text/html" and not html_body:
            html_body = _decode(data)
    text = plain.strip() or plain_text(_strip_active(html_body))
    return text[:BODY_LIMIT]


def _strip_active(html_text: str) -> str:
    """Drop scripts, styles and heads before turning HTML into text (their content is not message text)."""
    import re

    return re.sub(r"<(script|style|head)[^>]*>.*?</\1\s*>", " ", html_text or "", flags=re.I | re.S)


def _when(msg: dict, headers: list[dict]) -> datetime | None:
    try:
        millis = int(msg.get("internalDate") or 0)
        if millis:
            return datetime.utcfromtimestamp(millis / 1000)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        parsed = parsedate_to_datetime(_header(headers, "Date"))
        return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
    except (TypeError, ValueError):
        return None


def external_id(msg: dict, headers: list[dict]) -> str:
    """One email is one source in every mailbox it reached: its RFC 822 Message-ID (hashed); the Gmail id (which
    differs per mailbox) only when the header is missing."""
    import hashlib

    message_id = _header(headers, "Message-ID").strip().strip("<>").lower()
    if message_id:
        return "email:" + hashlib.sha256(message_id.encode("utf-8")).hexdigest()[:48]
    return f"gmail:{msg.get('id')}"


def parse(msg: dict, mailbox: str, internal: set[str], user_id: int | None):
    """A Gmail message as a found source, with its participants (internal = the workspace's own team)."""
    from app.services.sales_evidence import Found

    payload = msg.get("payload") or {}
    headers = payload.get("headers") or []
    people: list[dict] = []
    seen: set[str] = set()
    for role in ("From", "To", "Cc"):
        for name, address in getaddresses([_header(headers, role)]):
            email = (address or "").strip().lower()
            if "@" not in email or email in seen:
                continue
            seen.add(email)
            people.append({"email": email, "name": (name or "").strip()[:200], "role": role.lower(),
                           "internal": email == mailbox or email.rsplit("@", 1)[-1] in internal})
    labels = [str(label) for label in msg.get("labelIds") or []]
    sender = next((p for p in people if p["role"] == "from"), None)
    direction = "outbound" if "SENT" in labels or (sender and sender["internal"]) else ("inbound" if sender else "unknown")
    subject = _header(headers, "Subject").strip() or "(no subject)"
    text = body_text(payload)
    return Found(provider="gmail", external_id=external_id(msg, headers), kind="email", title=subject[:300],
                 text=f"Subject: {subject}\n\n{text}" if text else f"Subject: {subject}", occurred_at=_when(msg, headers),
                 participants=people, direction=direction, found_by_user_id=user_id,
                 meta={"thread_id": str(msg.get("threadId") or ""), "gmail_id": str(msg.get("id") or ""), "labels": labels[:20], "mailbox": mailbox,
                       "has_attachments": any((p.get("filename") or "").strip() for p in _parts(payload))})
