"""HubSpot → Sales: importing deals and keeping imported deals current (docs/sales-plan.md).

Read only: Loop never writes to HubSpot. A deal's stage always follows HubSpot; its name, company and owner follow
HubSpot unless someone edited them in Loop since the last sync (`synced_values`).

- `import_deals`: full import (deal, contacts, companies, owner) for chosen ids: "Pull from HubSpot" and new deals
  found by the daily sync.
- `sync_hubspot`: the daily sync's step. One paged search over the tracked pipeline and stages refreshes every
  imported deal in them (stage, owner, name, amount, close date, HubSpot's last-modified time: no call per deal); imported deals that left those stages are
  re-read in batches so a deal moved to e.g. Closed won shows it; new deals are imported when Settings → Sales says
  so (`SalesConfig.auto_import`), up to NEW_PER_RUN per run, the rest on the next run. A deal someone deleted in Loop
  (`sales_deleted_deals`) is not imported again by the sync; pulling it by hand brings it back.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from app.errors import error_detail
from app.models import SalesConfig, SalesContact, SalesDeal, SalesDeletedDeal
from app.services import hubspot

log = logging.getLogger(__name__)

NEW_PER_RUN = 200


def team_domains(db: Session) -> set[str]:
    """The workspace's own email domains: its members' work domains and the domains it accepts invitations from.
    A HubSpot contact on one of them is a colleague on the deal, not a buyer, so it is not imported as a contact."""
    from app import context
    from app.email_domains import PERSONAL, domain_of
    from app.models import Membership, User, Workspace

    ctx = context.current()
    if ctx is None:
        return set()
    with context.use(None), context.system():
        ws = db.get(Workspace, ctx.id)
        emails = [e for (e,) in db.query(User.email).join(Membership, Membership.user_id == User.id)
                  .filter(Membership.workspace_id == ctx.id).all()]
    domains = {domain_of(e) for e in emails if e} | {str(d).lower() for d in ((ws.allowed_email_domains if ws else None) or [])}
    return {d for d in domains if d and d not in PERSONAL}


def _labels(config: SalesConfig) -> tuple[dict, dict]:
    stages = {str(s.get("value")): str(s.get("label") or s.get("value")) for s in config.stage_options or []}
    pipelines = {str(p.get("value")): str(p.get("label") or p.get("value")) for p in config.pipeline_options or []}
    return stages, pipelines


def _owner_label(owner: dict, owner_id: str) -> str:
    """The owner's name; without the owners permission HubSpot gives only the id, which keeps deals apart."""
    return (owner.get("name") or (f"HubSpot owner {owner_id}" if owner_id else ""))[:200]


def _follow(deal: SalesDeal, values: dict) -> None:
    """Fields the team edited in Loop since the last sync are kept; untouched ones follow HubSpot."""
    previous = (deal.hubspot or {}).get("synced_values", {})
    for key, value in values.items():
        if not getattr(deal, key) or getattr(deal, key) == previous.get(key):
            setattr(deal, key, value)


class PortalMismatch(Exception):
    """A snapshot from another HubSpot account than the deal's own."""


def save_snapshot(db: Session, snap: dict, internal: set[str] | None = None) -> tuple[str, SalesDeal]:
    """Create or refresh one deal from a full `hubspot.deal_snapshot`, with its contacts. Caller commits."""
    h = snap["hubspot"]
    hubspot_id = str(snap["id"])
    deal = db.query(SalesDeal).filter(SalesDeal.hubspot_deal_id == hubspot_id).one_or_none()
    known_portal = str(((deal.hubspot or {}).get("portal_id") if deal else "") or "")
    if deal is not None and known_portal and h.get("portal_id") and str(h["portal_id"]) != known_portal:
        # The same deal number in another HubSpot account is another deal: never merged into this one.
        raise PortalMismatch(f"HubSpot deal {hubspot_id} belongs to another HubSpot account than the deal already in Loop.")
    owner = snap["owner"] or {}
    values = {"name": snap["name"][:300], "company": (snap["company"] or snap["name"])[:300], "owner_name": _owner_label(owner, h.get("owner_id") or "")}
    if deal is None:
        deal = SalesDeal(hubspot_deal_id=hubspot_id, use_case=snap["name"][:300], owner_email=owner.get("email") or "", **values)
        deal.account_key = deal.company.lower()
        db.add(deal)
        db.flush()
        outcome = "created"
    else:
        _follow(deal, values)
        if deal.owner_name == values["owner_name"]:
            deal.owner_email = owner.get("email") or deal.owner_email
        deal.account_key = deal.company.lower()
        outcome = "updated"
    deal.stage = (h.get("stage_label") or h.get("stage") or deal.stage or "")[:40]
    deal.hubspot = {**h, "synced_values": values}
    deal.updated_at = datetime.utcnow()
    existing = {c.hubspot_contact_id: c for c in db.query(SalesContact).filter(SalesContact.deal_id == deal.id, SalesContact.hubspot_contact_id != "").all()}
    seen = set()
    for c in snap["contacts"]:
        if internal and c["email"] and c["email"].rsplit("@", 1)[-1] in internal:
            continue  # a colleague on the deal, not a buyer
        seen.add(c["hubspot_contact_id"])
        row = existing.get(c["hubspot_contact_id"])
        if row is None:
            db.add(SalesContact(deal_id=deal.id, **c))
        else:
            kept = set(row.edited_fields or [])  # what the team corrected in Loop stays
            for key, value in c.items():
                if key not in kept:
                    setattr(row, key, value)
            row.removed_from_crm = False
    for contact_id, row in existing.items():
        if contact_id not in seen:
            # No longer on the HubSpot deal: kept (history, evidence matching), marked so nobody contacts them by mistake.
            row.removed_from_crm = True
    return outcome, deal


def import_deals(db: Session, config: SalesConfig, ids: list[str]) -> dict:
    """Import or refresh these deals in full. A new deal outside the tracked pipeline and stages is skipped; an
    imported one is refreshed wherever it moved (its stage then shows where it is now). The first HubSpot error
    with nothing done yet is raised (bad key, rate limit); later ones skip that deal."""
    stage_labels, pipeline_labels = _labels(config)
    internal = team_domains(db)
    created = updated = 0
    deal_ids: list[int] = []
    created_ids: list[int] = []
    skipped: list[dict] = []
    duplicates: list[dict] = []
    for hubspot_id in ids:
        try:
            snap = hubspot.deal_snapshot(hubspot_id, stage_labels, pipeline_labels, config.portal_id)
        except hubspot.HubSpotError as exc:
            if not deal_ids and not skipped:
                raise
            skipped.append({"id": hubspot_id, "reason": error_detail(exc, 200)})
            continue
        h = snap["hubspot"]
        known = db.query(SalesDeal.id).filter(SalesDeal.hubspot_deal_id == str(snap["id"])).first()
        if not known and (h["pipeline"] != config.pipeline_id or h["stage"] not in config.stage_ids):
            skipped.append({"id": hubspot_id, "reason": "No longer in the chosen pipeline and stages."})
            continue
        try:
            outcome, deal = save_snapshot(db, snap, internal)
        except PortalMismatch as exc:
            db.rollback()
            skipped.append({"id": hubspot_id, "reason": str(exc)})
            continue
        # Pulled again on purpose: the daily sync may keep it current from now on.
        db.query(SalesDeletedDeal).filter(SalesDeletedDeal.hubspot_deal_id == str(snap["id"])).delete(synchronize_session=False)
        db.commit()
        created += outcome == "created"
        updated += outcome == "updated"
        deal_ids.append(deal.id)
        if outcome == "created":
            created_ids.append(deal.id)
            # The same company added by hand earlier: shown to the person, who links them (Edit → HubSpot deal ID) or
            # keeps both as separate use cases. Never merged by name.
            for manual_id, manual_name in db.query(SalesDeal.id, SalesDeal.name).filter(
                    SalesDeal.account_key == deal.account_key, SalesDeal.hubspot_deal_id.is_(None), SalesDeal.id != deal.id).limit(5).all():
                duplicates.append({"imported_id": deal.id, "imported": deal.name, "manual_id": manual_id, "manual": manual_name})
    return {"created": created, "updated": updated, "deal_ids": deal_ids, "created_ids": created_ids, "skipped": skipped,
            "possible_duplicates": duplicates}


IMPORT_BATCH = 25
MAX_IMPORT = 100  # the handover: select up to 100 per pull


def import_run(db: Session, ids: list[str], *, prepare: bool = False, set_step=None) -> dict:
    """The background Pull from HubSpot (task `sales-import`): the run survives a closed browser; its steps show the
    progress; a failed batch is noted and the rest go on."""
    from app.services import jobs, hubspot
    from app.services.workspace import ai_status

    config = db.query(SalesConfig).first()
    if config is None or not config.pipeline_id or not config.stage_ids:
        return {"ok": False, "status": "failed", "error": "Choose a HubSpot pipeline and stages in Settings → Sales first."}
    ids = [i for i in dict.fromkeys(str(x).strip() for x in ids) if i.isdigit()][:MAX_IMPORT]
    created_ids: list[int] = []
    created = updated = 0
    skipped: list[dict] = []
    errors: list[str] = []
    duplicates: list[dict] = []
    for start in range(0, len(ids), IMPORT_BATCH):
        batch = ids[start:start + IMPORT_BATCH]
        if set_step:
            set_step("import", {"status": "running", "done": start, "total": len(ids)})  # raises RunCancelled after Stop
        try:
            results = [import_deals(db, config, batch)]
        except hubspot.HubSpotError:
            # The batch's first deal failed: try its deals one by one, so one bad deal never drops the others.
            db.rollback()
            results = []
            for one in batch:
                try:
                    results.append(import_deals(db, config, [one]))
                except hubspot.HubSpotError as exc:
                    db.rollback()
                    reason = error_detail(exc, 200)
                    if reason not in errors:
                        errors.append(reason)
                    skipped.append({"id": one, "reason": reason})
        for result in results:
            duplicates += result.get("possible_duplicates") or []
            created, updated = created + result["created"], updated + result["updated"]
            created_ids += result.get("created_ids") or []
            skipped += result["skipped"]
    prepared, note = [], ""
    if prepare and created_ids:
        ready, why = ai_status()
        if not ready:
            note = why
        else:
            for deal_id in created_ids:
                try:
                    jobs.enqueue(db, f"sales-prepare:d{deal_id}", task="sales-prepare", params={"deal_id": deal_id, "mode": "all"}, trigger="import")
                    prepared.append(deal_id)
                except Exception:
                    db.rollback()
                    log.exception("could not queue preparation of imported deal %s", deal_id)
    if set_step:
        set_step("import", {"status": "done", "done": len(ids), "total": len(ids), "created": created, "updated": updated})
    ok = not errors or bool(created or updated)
    return {"ok": ok, "status": "done" if not errors else ("partial" if ok else "failed"), "created": created, "updated": updated,
            "skipped": skipped[:100], "prepared": prepared, "possible_duplicates": duplicates[:50], **({"prepare_note": note} if note else {}),
            **({"error": "; ".join(errors[:3])} if errors else {})}


def _apply_properties(deal: SalesDeal, row: dict, stage_labels: dict, pipeline_labels: dict, owners: dict) -> bool:
    """Refresh an imported deal from a search or batch-read row (no extra calls). True when something changed."""
    p = row.get("properties") or {}
    stage_id, pipeline_id, owner_id = str(p.get("dealstage") or ""), str(p.get("pipeline") or ""), str(p.get("hubspot_owner_id") or "")
    before = (deal.stage, deal.name, deal.owner_name, dict(deal.hubspot or {}))
    h = dict(deal.hubspot or {})
    values = {"name": str(p.get("dealname") or deal.name)[:300], "company": deal.company,
              "owner_name": _owner_label({"name": owners.get(owner_id, "")}, owner_id) or deal.owner_name}
    _follow(deal, {k: v for k, v in values.items() if k != "company"})
    stage_label = stage_labels.get(stage_id, h.get("stage_label") if stage_id == h.get("stage") else stage_id)
    deal.stage = (stage_label or deal.stage or "")[:40]
    h.update({"stage": stage_id or h.get("stage", ""), "stage_label": stage_label or h.get("stage_label", ""),
              "pipeline": pipeline_id or h.get("pipeline", ""), "pipeline_label": pipeline_labels.get(pipeline_id, h.get("pipeline_label", pipeline_id)),
              "owner_id": owner_id, "amount": str(p.get("amount") or ""), "currency": str(p.get("deal_currency_code") or h.get("currency") or ""),
              "close_date": str(p.get("closedate") or "")[:10], "last_modified": str(p.get("hs_lastmodifieddate") or h.get("last_modified") or "")[:40],
              "synced_at": datetime.utcnow().isoformat(timespec="seconds"),
              "synced_values": {**(h.get("synced_values") or {}), **{k: v for k, v in values.items() if k != "company"}}})
    deal.hubspot = h
    # "Last updated" on Opportunities is when something the team sees changed (not every HubSpot property edit).
    changed = before[:3] != (deal.stage, deal.name, deal.owner_name) or any(before[3].get(k) != h.get(k) for k in ("amount", "close_date"))
    if changed:
        deal.updated_at = datetime.utcnow()
    return changed


def sync_hubspot(db: Session) -> dict:
    """The daily sync's HubSpot step (read only). Returns a step result: ok, status, counts, error."""
    from app import sales_mode

    config = db.query(SalesConfig).first()
    if not sales_mode.is_on(db):
        return {"ok": True, "status": "skipped", "reason": "The Sales section is off for this workspace."}
    if not hubspot.connected():
        return {"ok": True, "status": "skipped", "reason": "HubSpot is not connected."}
    if config is None or not config.pipeline_id or not config.stage_ids:
        return {"ok": True, "status": "skipped", "reason": "Choose a HubSpot pipeline and stages in Settings → Sales."}
    stage_labels, pipeline_labels = _labels(config)
    try:
        rows = hubspot.search_deals(config.pipeline_id, list(config.stage_ids))
    except hubspot.HubSpotError as exc:
        return {"ok": False, "status": "failed", "error": error_detail(exc, 300)}
    try:
        owners = {o["id"]: o["name"] for o in hubspot.owners()}
    except hubspot.HubSpotError:
        owners = {}  # no owners permission: deals keep "HubSpot owner <id>"
    portal = str(config.portal_id or "")
    # Only deals of this HubSpot account: after a key for another account, the same deal numbers are other deals.
    imported = {d.hubspot_deal_id: d for d in db.query(SalesDeal).filter(SalesDeal.hubspot_deal_id != "").all()
                if not portal or str((d.hubspot or {}).get("portal_id") or portal) == portal}
    found = {str(r.get("id")): r for r in rows}
    updated = 0
    for hubspot_id, row in found.items():
        deal = imported.get(hubspot_id)
        if deal is not None and _apply_properties(deal, row, stage_labels, pipeline_labels, owners):
            updated += 1
    # Imported deals that left the tracked stages (won, lost, moved): read them where they are now.
    gone = [hid for hid in imported if hid not in found and hid.isdigit()]
    moved = 0
    if gone:
        try:
            for row in hubspot.batch_read_deals(gone):
                deal = imported.get(str(row.get("id")))
                if deal is not None and _apply_properties(deal, row, stage_labels, pipeline_labels, owners):
                    moved += 1
        except hubspot.HubSpotError as exc:
            log.warning("could not re-read %s deals that left the tracked stages: %s", len(gone), exc)
    db.commit()
    deleted = {h for (h,) in db.query(SalesDeletedDeal.hubspot_deal_id).all()}
    new_ids = [hid for hid in found if hid not in imported and hid not in deleted]  # deleted in Loop: not brought back
    created, remaining, skipped = 0, len(new_ids), 0
    if getattr(config, "auto_import", True) and new_ids:
        try:
            result = import_deals(db, config, new_ids[:NEW_PER_RUN])
            created, skipped = result["created"], len(result["skipped"])
            remaining = max(0, len(new_ids) - NEW_PER_RUN)
        except hubspot.HubSpotError as exc:
            return {"ok": False, "status": "failed", "error": error_detail(exc, 300), "updated": updated + moved}
    return {"ok": True, "status": "done", "tracked": len(found), "updated": updated, "moved": moved, "created": created,
            "new_waiting": remaining if getattr(config, "auto_import", True) else len(new_ids), "skipped": skipped,
            "auto_import": bool(getattr(config, "auto_import", True))}
