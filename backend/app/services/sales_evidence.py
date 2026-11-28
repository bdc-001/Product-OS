"""Sales evidence: one place where found meetings, transcripts, emails, CRM activities, uploads and notes become a
deal's sources (docs/sales-deal-desk-plan.md, phase 2).

Rules (the Deal Desk's "evidence is conservative"):
- A source is `accepted` only when it is tied to this deal by something exact: a participant's email is one of the
  deal's contacts, HubSpot associates it with the deal, or a person added or confirmed it. Anything weaker (only the
  company's domain or name, or several deals at once) is `pending` until a person decides; pending sources are never
  evidence.
- A source is recorded once per deal (`external_id`); finding it again refreshes its text, never a person's decision.
- Confirming a source on one deal rejects the same pending item on the other deals it was offered to.
- An accepted source is mirrored as one interaction on the deal's timeline (same `external_id`); rejecting or retiring
  it removes that interaction. Notes people log are sources too ("note:<interaction id>").
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import SalesDeal, SalesInteraction, SalesSource

log = logging.getLogger(__name__)

PROVIDERS = ("calendar", "fireflies", "gmail", "hubspot", "upload", "note")
KINDS = ("meeting", "transcript", "email", "crm_activity", "document", "note")
STATUSES = ("accepted", "pending", "rejected", "retired")
MAX_TEXT = 2_000_000          # characters kept per source (a long transcript fits; larger input is cut and noted)
TIMELINE_TEXT = 4000          # characters the mirrored interaction shows; the source keeps all of it
MAX_OFFERS = 5                # a meeting that fits more deals than this is not offered to any (too vague to review)
# Interaction kinds on the existing timeline for each source kind.
INTERACTION_KIND = {"meeting": "meeting", "transcript": "meeting", "email": "email", "crm_activity": "note",
                    "document": "note", "note": "note"}
# Reasons a match is exact enough to accept without a person.
EXACT = {"contact_email", "crm_association", "calendar_meeting", "added", "confirmed", "logged_before"}


class AlreadyDecided(RuntimeError):
    """Another person filed the item on a different deal at the same moment."""


@dataclass
class Found:
    """One item a provider returned, before it is tied to a deal."""
    provider: str
    external_id: str
    kind: str
    title: str = ""
    text: str = ""
    occurred_at: datetime | None = None
    ends_at: datetime | None = None
    participants: list[dict] = field(default_factory=list)
    direction: str = "unknown"
    url: str = ""
    meta: dict = field(default_factory=dict)
    found_by_user_id: int | None = None


def text_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _clip(text: str) -> tuple[str, bool]:
    text = (text or "").replace("\x00", "")
    if len(text) <= MAX_TEXT:
        return text, False
    return text[:MAX_TEXT], True


def _timeline_text(source: SalesSource) -> str:
    head = source.title.strip()
    body = (source.text or "").strip()
    text = body if not head or body.startswith(head) else f"{head}\n\n{body}"
    if len(text) > TIMELINE_TEXT:
        text = text[:TIMELINE_TEXT - 1].rstrip() + "…"
    return text or head or "(no text)"


def _mirror(db: Session, source: SalesSource) -> None:
    """The accepted source's line on the deal's timeline (created once, updated when the text changes). A meeting
    still in the future is not on the timeline yet: it is planned, not something that happened (the next read after
    its date adds it)."""
    row = (db.query(SalesInteraction)
           .filter(SalesInteraction.deal_id == source.deal_id, SalesInteraction.external_id == source.external_id).first())
    when = source.occurred_at or source.created_at or datetime.utcnow()
    if row is None:
        if when > datetime.utcnow() + timedelta(minutes=2):
            return
        db.add(SalesInteraction(deal_id=source.deal_id, kind=INTERACTION_KIND.get(source.kind, "note"), occurred_at=when,
                                text=_timeline_text(source), external_id=source.external_id,
                                created_by_user_id=source.created_by_user_id))
    elif source.provider != "note":  # a person's note is its own interaction; never rewrite it from the source
        row.text = _timeline_text(source)
        row.occurred_at = when


def is_activity(source: SalesSource) -> bool:
    """Our own activity or a calendar entry: context, never the customer's words."""
    return source.provider == "calendar" or source.direction == "outbound"


def _changed(db: Session, deal_id: int, reason: str, source: SalesSource | None = None) -> None:
    """The deal's accepted customer evidence changed: its current understanding no longer matches it. Our own activity
    (a calendar entry, an email we sent) does not block the plan; the next preparation still reads it."""
    from app.services.sales_understanding import mark_stale

    if source is not None and is_activity(source):
        return
    mark_stale(db, deal_id, reason)


def _unmirror(db: Session, source: SalesSource) -> None:
    if source.provider == "note":
        return  # a person's own note stays on the timeline; only its evidence status changes
    (db.query(SalesInteraction)
     .filter(SalesInteraction.deal_id == source.deal_id, SalesInteraction.external_id == source.external_id)
     .delete(synchronize_session=False))


def _settle_others(db: Session, source: SalesSource, reason: str, user_id: int | None = None) -> None:
    """The item now belongs to `source`'s deal: its pending copies on other deals leave Review."""
    now = datetime.utcnow()
    for other in (db.query(SalesSource)
                  .filter(SalesSource.external_id == source.external_id, SalesSource.deal_id != source.deal_id,
                          SalesSource.status == "pending").with_for_update().all()):
        other.status, other.status_reason = "rejected", reason
        other.decided_by_user_id, other.decided_at = user_id, now


def _insert(db: Session, source: SalesSource) -> SalesSource | None:
    """Insert in a savepoint: when another run inserted the same item on the same deal first, return None (the caller
    reads that row and refreshes it) instead of failing the whole run."""
    try:
        with db.begin_nested():
            db.add(source)
            db.flush()
        return source
    except IntegrityError:
        return None


def record(db: Session, deal_id: int, found: Found, *, status: str, reason: str, detail: str = "") -> tuple[SalesSource, str]:
    """Create or refresh this item on this deal. Returns (source, outcome): created | updated | unchanged | kept.

    A person's decision (accepted after review, rejected) is never undone by finding the item again; only its text and
    details are refreshed. A pending item becomes accepted when it is found again by an exact rule. A retired item that
    the provider shows again (a cancelled meeting restored) returns to the status it had before."""
    assert status in ("accepted", "pending"), status
    text, cut = _clip(found.text)
    digest = text_hash(text)
    meta = {**(found.meta or {}), **({"text_cut": True} if cut else {})}
    source = (db.query(SalesSource)
              .filter(SalesSource.deal_id == deal_id, SalesSource.external_id == found.external_id[:160]).one_or_none())
    if source is None:
        fresh = SalesSource(deal_id=deal_id, provider=found.provider, external_id=found.external_id[:160], kind=found.kind,
                            title=(found.title or "")[:300], occurred_at=found.occurred_at, ends_at=found.ends_at,
                            participants=list(found.participants or [])[:100], direction=found.direction, text=text,
                            text_hash=digest, status=status, match_reason=reason[:40], match_detail=detail[:300],
                            found_by_user_id=found.found_by_user_id, url=(found.url or "")[:500], meta=meta)
        if _insert(db, fresh) is not None:
            if status == "accepted":
                _mirror(db, fresh)
                _settle_others(db, fresh, "Matched exactly to another deal.")
                _changed(db, deal_id, "New evidence was added.", fresh)
            return fresh, "created"
        source = (db.query(SalesSource)
                  .filter(SalesSource.deal_id == deal_id, SalesSource.external_id == found.external_id[:160]).one())
    changed = source.text_hash != digest or (source.title or "") != (found.title or "")[:300]
    source.title = (found.title or source.title or "")[:300]
    source.occurred_at = found.occurred_at or source.occurred_at
    source.ends_at = found.ends_at or source.ends_at
    if found.participants:
        source.participants = list(found.participants)[:100]
    source.direction = found.direction or source.direction
    source.url = (found.url or source.url or "")[:500]
    previous_meta = dict(source.meta or {})
    source.meta = {**previous_meta, **meta}
    if changed:
        source.text, source.text_hash = text, digest
    outcome = "updated" if changed else "unchanged"
    if source.status == "retired" and previous_meta.get("before_retired") in ("accepted", "pending"):
        source.status, source.status_reason = previous_meta["before_retired"], ""
        source.meta = {k: v for k, v in source.meta.items() if k != "before_retired"}
        outcome = "updated"
        if source.status == "accepted":
            _changed(db, deal_id, "Evidence came back.", source)
    if source.status == "pending" and status == "accepted":
        source.status, source.match_reason, source.match_detail = "accepted", reason[:40], detail[:300]
        outcome = "updated"
        _settle_others(db, source, "Matched exactly to another deal.")
        _changed(db, deal_id, "New evidence was added.", source)
    elif source.status == "accepted" and changed:
        _changed(db, deal_id, "Evidence was updated.", source)
    if source.status == "accepted":
        _mirror(db, source)
    elif source.status in ("rejected", "retired"):
        outcome = "kept"
    if outcome == "updated":
        source.updated_at = datetime.utcnow()  # only a real change: the interaction check compares this time
    return source, outcome


def offer(db: Session, deal_ids: set[int], how: str, found: Found, *, detail: str = "") -> dict[int, tuple[SalesSource, str]]:
    """Tie a found item to the deals a matcher pointed at. One deal by an exact rule: accepted. One deal by a weak
    rule: pending. Several deals: pending on each (reason several_deals), never more than MAX_OFFERS."""
    if not deal_ids or len(deal_ids) > MAX_OFFERS:
        return {}
    if len(deal_ids) == 1:
        status = "accepted" if how in EXACT else "pending"
        deal_id = next(iter(deal_ids))
        return {deal_id: record(db, deal_id, found, status=status, reason=how, detail=detail)}
    return {d: record(db, d, found, status="pending", reason="several_deals", detail=detail or how) for d in sorted(deal_ids)}


def needs_offer(known: dict[int, str], deal_ids: set[int]) -> bool:
    """Whether a found item must be offered again: some matched deal does not have it yet, or still has it pending
    (an exact match now may accept it). `known`: {deal id: status} of this item."""
    return any(known.get(deal_id) in (None, "pending") for deal_id in deal_ids)


def confirm(db: Session, source: SalesSource, user_id: int | None) -> SalesSource:
    """A person says this item belongs to this deal. The same item waiting on other deals is rejected there. The item's
    rows are locked first, so two people choosing different deals at once cannot both win."""
    rows = (db.query(SalesSource).filter(SalesSource.external_id == source.external_id).with_for_update().all())
    db.refresh(source)
    if any(r.status == "accepted" and r.deal_id != source.deal_id and r.match_reason == "confirmed" for r in rows):
        raise AlreadyDecided("Someone just filed this item on another deal. Reload to see where it went.")
    now = datetime.utcnow()
    was_accepted = source.status == "accepted"
    source.status, source.status_reason = "accepted", ""
    source.decided_by_user_id, source.decided_at = user_id, now
    source.match_reason = "confirmed"
    source.meta = {k: v for k, v in (source.meta or {}).items() if k != "before_retired"}
    _mirror(db, source)
    if not was_accepted:
        _changed(db, source.deal_id, "A person added evidence.", source)
    _settle_others(db, source, "Confirmed on another deal.", user_id)
    return source


def reject(db: Session, source: SalesSource, user_id: int | None, reason: str = "") -> SalesSource:
    """A person says this item is not about this deal (also undoes an earlier acceptance)."""
    if source.status == "accepted":
        _changed(db, source.deal_id, "Evidence was removed.", source)
    source.status, source.status_reason = "rejected", (reason or "Not about this deal.")[:300]
    source.decided_by_user_id, source.decided_at = user_id, datetime.utcnow()
    _unmirror(db, source)
    return source


def retire(db: Session, source: SalesSource, reason: str) -> bool:
    """The item no longer exists at its source (a cancelled meeting, an activity removed in the CRM). Only accepted
    and pending items are retired: a person's rejection stays as it is. Returns True when it changed."""
    if source.status not in ("accepted", "pending"):
        return False
    if source.status == "accepted":
        _changed(db, source.deal_id, reason, source)
    source.meta = {**(source.meta or {}), "before_retired": source.status}
    source.status, source.status_reason = "retired", reason[:300]
    _unmirror(db, source)
    return True


def note_source(db: Session, interaction: SalesInteraction, user_id: int | None) -> SalesSource:
    """A note, call, meeting or reply a person logged is accepted evidence of its deal."""
    if not interaction.external_id:
        db.flush()
        interaction.external_id = f"note:{interaction.id}"
    found = Found(provider="note", external_id=interaction.external_id, kind="note", title="",
                  text=interaction.text or "", occurred_at=interaction.occurred_at, found_by_user_id=user_id,
                  meta={"interaction_kind": interaction.kind})
    source, _ = record(db, interaction.deal_id, found, status="accepted", reason="added")
    source.created_by_user_id = user_id
    return source


def rematch_contact(db: Session, deal_id: int, email: str) -> int:
    """A contact with this email was added to (or corrected on) the deal: its pending items where this person took
    part are now exact matches and become evidence (offered to other deals, they leave Review there). Caller commits."""
    email = (email or "").strip().lower()
    if "@" not in email:
        return 0
    count = 0
    for source in db.query(SalesSource).filter(SalesSource.deal_id == deal_id, SalesSource.status == "pending").all():
        if any(str((p or {}).get("email") or "").lower() == email for p in source.participants or []):
            source.status, source.match_reason, source.match_detail = "accepted", "contact_email", f"{email} is a contact"[:300]
            _mirror(db, source)
            _settle_others(db, source, "Matched exactly to another deal.")
            count += 1
    if count:
        _changed(db, deal_id, "New evidence was added.")
    return count


def known_statuses(db: Session, external_ids: list[str]) -> dict[str, dict[int, str]]:
    """{external id: {deal id: status}} for these items only (never the whole table)."""
    out: dict[str, dict[int, str]] = {}
    wanted = list(dict.fromkeys(e[:160] for e in external_ids if e))
    for start in range(0, len(wanted), 500):
        for external_id, deal_id, status in (db.query(SalesSource.external_id, SalesSource.deal_id, SalesSource.status)
                                             .filter(SalesSource.external_id.in_(wanted[start:start + 500])).all()):
            out.setdefault(external_id, {})[deal_id] = status
    return out


def counts(db: Session, deal_id: int) -> dict[str, int]:
    from sqlalchemy import func

    rows = (db.query(SalesSource.status, func.count(SalesSource.id))
            .filter(SalesSource.deal_id == deal_id).group_by(SalesSource.status).all())
    out = {s: 0 for s in STATUSES}
    out.update({status: int(n) for status, n in rows})
    return out


def deal_clues(db: Session, deal: SalesDeal) -> dict:
    """What providers search for: the deal's contacts' emails and names, its company and deal names, the company
    domains of its contacts (never personal domains or the team's own), and the titles of accepted meetings.
    Emails seen in accepted evidence become clues too (a calendar attendee helps the next search) but never contacts."""
    from app.email_domains import PERSONAL
    from app.models import SalesContact
    from app.services.sales_sync import team_domains

    internal = team_domains(db)
    contacts = db.query(SalesContact).filter(SalesContact.deal_id == deal.id).all()
    emails = [c.email.lower() for c in contacts if c.email and c.email.rsplit("@", 1)[-1] not in internal]
    names = [c.name.strip() for c in contacts if c.name and len(c.name.strip().split()) >= 2]
    domains = sorted({e.rsplit("@", 1)[-1] for e in emails} - set(PERSONAL) - internal)
    companies = [deal.company.strip()] if deal.company.strip() else []
    for company in (deal.hubspot or {}).get("companies") or []:
        if company.get("name") and company["name"] not in companies:
            companies.append(str(company["name"]))
        if company.get("domain") and company["domain"].lower() not in domains and company["domain"].lower() not in internal:
            domains.append(str(company["domain"]).lower())
    seen: list[str] = []
    titles: list[str] = []
    for participants, title, kind in (db.query(SalesSource.participants, SalesSource.title, SalesSource.kind)
                                      .filter(SalesSource.deal_id == deal.id, SalesSource.status == "accepted").all()):
        for p in participants or []:
            email = str((p or {}).get("email") or "").lower()
            if email and not (p or {}).get("internal") and email.rsplit("@", 1)[-1] not in internal and email not in emails:
                seen.append(email)
        if kind == "meeting" and title and title not in titles:
            titles.append(title)
    return {"emails": list(dict.fromkeys(emails))[:30], "seen_emails": list(dict.fromkeys(seen))[:20],
            "names": list(dict.fromkeys(names))[:12], "companies": companies[:6], "domains": domains[:6],
            "deal_names": [n for n in dict.fromkeys([deal.name, deal.use_case]) if n and n != deal.company][:3],
            "titles": titles[:8], "internal": sorted(internal)}
