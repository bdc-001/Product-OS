"""Read-only HubSpot CRM client for Sales (docs/sales-plan.md).

Uses the workspace's HubSpot private-app token (Settings → Connections → HubSpot) against the fixed
host api.hubapi.com. Loop never writes to the CRM. Searches are paged completely or refused: a partial
result is never presented as the full list. One HubSpot search returns at most 10,000 records, so a larger
match is refused with a request to add deals gradually (one stage or one owner at a time).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from app.clients.http import get, post
from app.config import settings
from app.errors import error_detail

BASE = "https://api.hubapi.com"
DEAL_FIELDS = ["dealname", "dealstage", "pipeline", "hubspot_owner_id", "amount", "deal_currency_code", "closedate",
               "description", "createdate", "hs_lastmodifieddate"]
CONTACT_FIELDS = ["firstname", "lastname", "email", "phone", "mobilephone", "jobtitle", "department", "hs_linkedin_url"]
MAX_SEARCH = 10000   # HubSpot's own limit for one search
SEARCH_PAGE = 200    # the largest page HubSpot's search returns
RATE_LIMIT_TRIES = 4


class HubSpotError(RuntimeError):
    pass


def connected() -> bool:
    return bool((settings.hubspot_access_token or "").strip())


def _headers() -> dict:
    token = (settings.hubspot_access_token or "").strip()
    if not token:
        raise HubSpotError("Connect HubSpot in Settings → Connections first.")
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _call(method: str, path: str, **kwargs) -> dict:
    """One request, retrying on HubSpot's rate limit (it asks for at most ~10 s): a large pull pages through
    up to 50 searches, and search is limited to a few requests a second per account."""
    for attempt in range(RATE_LIMIT_TRIES):
        try:
            response = (get if method == "GET" else post)(BASE + path, headers=_headers(), timeout=30, **kwargs)
        except HubSpotError:
            raise
        except Exception as exc:
            raise HubSpotError("HubSpot could not be reached: " + error_detail(exc)) from exc
        if response.status_code == 429 and attempt < RATE_LIMIT_TRIES - 1:
            try:
                wait = min(10.0, float(response.headers.get("Retry-After") or 1 + attempt))
            except ValueError:
                wait = 1.0 + attempt
            time.sleep(max(0.5, wait))
            continue
        if response.status_code == 429:
            break
        if response.status_code in (401, 403):
            raise HubSpotError("HubSpot refused access (HTTP %s). Check the private app token and its read scopes in Settings → Connections." % response.status_code)
        if response.status_code == 404:
            raise HubSpotError("HubSpot record not found. It may have been deleted or merged.")
        if response.status_code >= 400:
            try:
                message = response.json().get("message") or ""
            except Exception:
                message = ""
            raise HubSpotError(error_detail(f"HubSpot request failed (HTTP {response.status_code}). {message}"))
        return response.json() if response.content else {}
    raise HubSpotError("HubSpot is rate limiting requests. Wait a few seconds and try again.")


def portal_id() -> str:
    return str(_call("GET", "/account-info/v3/details").get("portalId") or "")


def pipelines() -> list[dict]:
    rows = _call("GET", "/crm/v3/pipelines/deals").get("results") or []
    return [{"value": str(p.get("id")), "label": str(p.get("label") or p.get("id")),
             "stages": [{"value": str(s.get("id")), "label": str(s.get("label") or s.get("id"))}
                        for s in sorted(p.get("stages") or [], key=lambda s: s.get("displayOrder") or 0)]}
            for p in sorted(rows, key=lambda p: p.get("displayOrder") or 0)]


OWNERS_SCOPE_HELP = ("HubSpot refused the owner list. Add the crm.objects.owners.read permission to the key "
                     "(HubSpot: Development → Keys → Service keys), then try again. Deals still list without owner names.")


def owners() -> list[dict]:
    """Every deal owner, including people who have left (HubSpot lists deactivated users separately, as archived):
    their deals still name them. `active` is False for those."""
    found: dict[str, dict] = {}
    for archived in (False, True):
        after = ""
        for _ in range(20):
            query = "/crm/v3/owners?limit=100" + ("&archived=true" if archived else "") + (f"&after={after}" if after else "")
            try:
                data = _call("GET", query)
            except HubSpotError as exc:
                if "HTTP 403" in str(exc) or "HTTP 401" in str(exc):
                    raise HubSpotError(OWNERS_SCOPE_HELP) from exc
                raise
            for row in data.get("results") or []:
                name = " ".join(x for x in (row.get("firstName"), row.get("lastName")) if x).strip() or row.get("email") or f"Owner {row.get('id')}"
                owner_id = str(row.get("id"))
                if owner_id not in found:  # an active owner wins over an archived row with the same id
                    found[owner_id] = {"id": owner_id, "name": name, "email": (row.get("email") or "").lower(),
                                       "active": not (archived or row.get("archived"))}
            after = ((data.get("paging") or {}).get("next") or {}).get("after") or ""
            if not after:
                break
        else:
            raise HubSpotError("The HubSpot owner list is longer than this page can read. Try again.")
    return sorted(found.values(), key=lambda o: o["name"].lower())


def _owner(owner_id: str) -> dict:
    """One owner by id, also when they have left (archived)."""
    for suffix in ("", "?archived=true"):
        try:
            row = _call("GET", f"/crm/v3/owners/{owner_id}{suffix}")
        except HubSpotError:
            continue
        name = " ".join(x for x in (row.get("firstName"), row.get("lastName")) if x).strip() or row.get("email") or ""
        if name:
            return {"name": name, "email": (row.get("email") or "").lower()}
    return {}


# The Pull dialog's sort choices: HubSpot sorts a search by one property.
SORTS = {
    "updated": ("hs_lastmodifieddate", "DESCENDING"),
    "close_date": ("closedate", "ASCENDING"),
    "amount": ("amount", "DESCENDING"),
    "name": ("dealname", "ASCENDING"),
}


def epoch_ms(value: datetime) -> str:
    """A naive-UTC datetime as HubSpot's date filter value (epoch milliseconds, as text)."""
    return str(int(value.replace(tzinfo=timezone.utc).timestamp() * 1000))


def search_deals(pipeline_id: str, stage_ids: list[str], owner_id: str = "", *, updated_since: datetime | None = None,
                 created_since: datetime | None = None, close_from: datetime | None = None, close_before: datetime | None = None,
                 sort: str = "updated") -> list[dict]:
    """Every deal in the pipeline and stages (and owner, dates), up to HubSpot's 10,000 per search. The date filters
    narrow the search in HubSpot, so the 10,000 cap applies to what is left. Datetimes are naive UTC; `close_from` is
    inclusive and `close_before` exclusive (one BETWEEN filter: a filter group takes at most six filters)."""
    if not pipeline_id or not stage_ids:
        raise HubSpotError("Choose a HubSpot pipeline and stages in Settings → Sales first.")
    if sort not in SORTS:
        raise HubSpotError("Choose how to sort the deals.")
    filters = [{"propertyName": "pipeline", "operator": "EQ", "value": pipeline_id},
               {"propertyName": "dealstage", "operator": "IN", "values": stage_ids}]
    if owner_id == "unassigned":
        filters.append({"propertyName": "hubspot_owner_id", "operator": "NOT_HAS_PROPERTY"})
    elif owner_id:
        filters.append({"propertyName": "hubspot_owner_id", "operator": "EQ", "value": owner_id})
    if updated_since:
        filters.append({"propertyName": "hs_lastmodifieddate", "operator": "GTE", "value": epoch_ms(updated_since)})
    if created_since:
        filters.append({"propertyName": "createdate", "operator": "GTE", "value": epoch_ms(created_since)})
    if close_from and close_before:
        filters.append({"propertyName": "closedate", "operator": "BETWEEN", "value": epoch_ms(close_from),
                        "highValue": str(int(epoch_ms(close_before)) - 1)})
    elif close_from:
        filters.append({"propertyName": "closedate", "operator": "GTE", "value": epoch_ms(close_from)})
    elif close_before:
        filters.append({"propertyName": "closedate", "operator": "LT", "value": epoch_ms(close_before)})
    prop, direction = SORTS[sort]
    rows: list[dict] = []
    after = ""
    while True:
        body = {"filterGroups": [{"filters": filters}], "properties": DEAL_FIELDS, "limit": SEARCH_PAGE,
                "sorts": [{"propertyName": prop, "direction": direction}]}
        if after:
            body["after"] = after
        data = _call("POST", "/crm/v3/objects/deals/search", json=body)
        rows.extend(data.get("results") or [])
        total = int(data.get("total") or 0)
        after = ((data.get("paging") or {}).get("next") or {}).get("after") or ""
        if total > MAX_SEARCH:
            raise HubSpotError(f"{total:,} HubSpot deals match, more than one HubSpot search can return ({MAX_SEARCH:,}). "
                               "Add them gradually: pick one stage or one owner at a time, or narrow the dates.")
        if not after or len(rows) >= total:
            return rows


def _associated(deal: dict, kind: str) -> list[str]:
    results = ((deal.get("associations") or {}).get(kind) or {}).get("results") or []
    return list(dict.fromkeys(str(r.get("id")) for r in results if r.get("id")))


def _batch(kind: str, ids: list[str], properties: list[str]) -> list[dict]:
    rows: list[dict] = []
    for start in range(0, len(ids), 100):
        data = _call("POST", f"/crm/v3/objects/{kind}/batch/read",
                     json={"inputs": [{"id": i} for i in ids[start:start + 100]], "properties": properties})
        rows.extend(data.get("results") or [])
    return rows


def batch_read_deals(ids: list[str]) -> list[dict]:
    """Deals by id with the same properties a search returns (100 per request)."""
    return _batch("deals", [i for i in ids if str(i).isdigit()], DEAL_FIELDS)


def deal_snapshot(deal_id: str, stage_labels: dict, pipeline_labels: dict, portal: str) -> dict:
    """A deal with its associated contacts, single company and owner, ready to save."""
    if not deal_id.isdigit():
        raise HubSpotError("Invalid HubSpot deal ID.")
    deal = _call("GET", f"/crm/v3/objects/deals/{deal_id}?properties={','.join(DEAL_FIELDS)}&associations=contacts,companies")
    props = deal.get("properties") or {}
    contacts = _batch("contacts", _associated(deal, "contacts"), CONTACT_FIELDS)
    companies = _batch("companies", _associated(deal, "companies"), ["name", "domain"])
    owner: dict = {}
    owner_id = str(props.get("hubspot_owner_id") or "")
    if owner_id:
        owner = _owner(owner_id)
    company_names = [str((c.get("properties") or {}).get("name") or "") for c in companies]
    return {
        "id": str(deal.get("id")),
        "name": str(props.get("dealname") or f"HubSpot deal {deal_id}"),
        "company": company_names[0] if len(company_names) == 1 and company_names[0] else str(props.get("dealname") or ""),
        "owner": owner,
        "contacts": [_contact(c) for c in contacts],
        "hubspot": {
            "portal_id": portal,
            "pipeline": str(props.get("pipeline") or ""),
            "pipeline_label": pipeline_labels.get(str(props.get("pipeline") or ""), str(props.get("pipeline") or "")),
            "stage": str(props.get("dealstage") or ""),
            "stage_label": stage_labels.get(str(props.get("dealstage") or ""), str(props.get("dealstage") or "")),
            "owner_id": owner_id,
            "amount": str(props.get("amount") or ""),
            "currency": str(props.get("deal_currency_code") or ""),
            "close_date": str(props.get("closedate") or "")[:10],
            "created": str(props.get("createdate") or "")[:40],
            "last_modified": str(props.get("hs_lastmodifieddate") or "")[:40],
            "description": str(props.get("description") or "")[:4000],
            "companies": [{"id": str(c.get("id")), "name": str((c.get("properties") or {}).get("name") or ""),
                           "domain": str((c.get("properties") or {}).get("domain") or "")} for c in companies],
            "url": f"https://app.hubspot.com/contacts/{portal}/record/0-3/{deal_id}" if portal else "",
            "synced_at": datetime.utcnow().isoformat(timespec="seconds"),
        },
    }


def _contact(row: dict) -> dict:
    p = row.get("properties") or {}
    name = " ".join(x for x in (p.get("firstname"), p.get("lastname")) if x).strip() or p.get("email") or "Unnamed contact"
    linkedin = str(p.get("hs_linkedin_url") or "")
    return {"hubspot_contact_id": str(row.get("id")), "name": name[:200], "email": str(p.get("email") or "").lower()[:320],
            # Both numbers as HubSpot has them (never merged, never reformatted: a number is used only when unambiguous).
            "phone": str(p.get("phone") or "")[:40], "mobile": str(p.get("mobilephone") or "")[:40],
            "role": str(p.get("jobtitle") or "")[:200], "department": str(p.get("department") or "")[:200],
            "linkedin": linkedin[:500] if linkedin.startswith(("https://www.linkedin.com/", "https://linkedin.com/")) else ""}


# Activities linked to a deal (Sales evidence, docs/sales-deal-desk-plan.md phase 2): only what HubSpot associates
# with the deal itself, never an account's other deals.
ACTIVITY_TYPES = {
    "notes": {"kind": "note", "title": "", "body": "hs_note_body", "when": "hs_timestamp", "extra": []},
    "calls": {"kind": "call", "title": "hs_call_title", "body": "hs_call_body", "when": "hs_timestamp", "extra": ["hs_call_direction"]},
    "meetings": {"kind": "meeting", "title": "hs_meeting_title", "body": "hs_meeting_body", "when": "hs_meeting_start_time",
                 "extra": ["hs_meeting_end_time", "hs_meeting_outcome"]},
    "emails": {"kind": "email", "title": "hs_email_subject", "body": "hs_email_text", "when": "hs_timestamp",
               "extra": ["hs_email_direction", "hs_email_from_email", "hs_email_to_email"]},
}
MAX_ACTIVITIES = 200       # per type and deal
ACTIVITY_TEXT = 80_000     # characters of one activity kept


def _association_ids(deal_id: str, kind: str, limit: int = MAX_ACTIVITIES) -> tuple[list[str], bool]:
    ids: list[str] = []
    after = ""
    while len(ids) < limit:
        data = _call("GET", f"/crm/v4/objects/deals/{deal_id}/associations/{kind}?limit=100" + (f"&after={after}" if after else ""))
        ids.extend(str(r.get("toObjectId")) for r in data.get("results") or [] if r.get("toObjectId"))
        after = str(((data.get("paging") or {}).get("next") or {}).get("after") or "")
        if not after:
            return ids[:limit], False
    return ids[:limit], True


def _activity_time(value) -> datetime | None:
    text = str(value or "")
    if not text:
        return None
    try:
        if text.isdigit():
            return datetime.utcfromtimestamp(int(text) / 1000)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
    except (ValueError, OverflowError):
        return None


def deal_activities(deal_id: str) -> tuple[list[dict], list[str]]:
    """The deal's notes, calls, meetings and emails: ([{type, id, kind, title, text, when, ends, direction, from, to}],
    warnings). A type the key may not read is a warning, not a failure (the others still count)."""
    from app.services.google_calendar import plain_text

    if not str(deal_id).isdigit():
        raise HubSpotError("Invalid HubSpot deal ID.")
    out: list[dict] = []
    warnings: list[str] = []
    for kind, spec in ACTIVITY_TYPES.items():
        try:
            ids, cut = _association_ids(deal_id, kind)
            if cut:
                warnings.append(f"Only the first {MAX_ACTIVITIES} {kind} were read.")
            props = [p for p in (spec["title"], spec["body"], spec["when"], *spec["extra"]) if p]
            rows = _batch(kind, ids, props) if ids else []
        except HubSpotError as exc:
            warnings.append(f"HubSpot {kind} could not be read: {exc}")
            continue
        for row in rows:
            p = row.get("properties") or {}
            text = plain_text(str(p.get(spec["body"]) or ""))[:ACTIVITY_TEXT]
            title = str(p.get(spec["title"]) or "").strip() if spec["title"] else ""
            if not (text or title):
                continue
            direction = str(p.get("hs_email_direction") or p.get("hs_call_direction") or "").upper()
            out.append({"type": kind, "id": str(row.get("id")), "kind": spec["kind"], "title": title[:300], "text": text,
                        "when": _activity_time(p.get(spec["when"])), "ends": _activity_time(p.get("hs_meeting_end_time")),
                        "direction": "outbound" if direction in {"EMAIL", "OUTBOUND", "FORWARDED_EMAIL"} else
                                     ("inbound" if direction in {"INCOMING_EMAIL", "INBOUND"} else "unknown"),
                        "from": str(p.get("hs_email_from_email") or "").lower(),
                        "to": [e.strip().lower() for e in str(p.get("hs_email_to_email") or "").replace(";", ",").split(",") if "@" in e]})
    return out, warnings
