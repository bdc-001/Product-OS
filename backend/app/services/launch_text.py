"""The Launches table's own short text: one product area, a plain one-line description and a 2-3 word use case.

The Google Sheet keeps the descriptive summary, use case and module the discovery agent writes. The table
reads these separate columns instead (models.MarketingFeature.area_id, plain_summary, use_case_label,
use_case_detail), so nothing here ever changes the Sheet.

Product areas are the workspace's `workspace_launch_areas` rows (name, covers; in tie-break order), plus
"Miscellaneous" last. A seed may set them (`LAUNCH_AREAS`); otherwise the agent generates them once from the
codebase index, the product profile and the launches found so far, on MECE rules (`generate_areas`). Admins edit,
reorder and regenerate them in Settings → Product profile (`save_areas`); a later seed replaces generated ones. Areas are mutually exclusive in
code, not only in the prompt: the model lists every area a launch fits and `pick_area` takes the first in
order. Every launch gets exactly one.

The background run `launch-text` (scheduler maintenance, every 10 minutes while launches wait) writes the
text for launches whose brief or area list changed since it was last written. Text a person edited in the
app (table_text_source = "person") is never overwritten.
"""

from __future__ import annotations

import logging
import re

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import MarketingFeature

log = logging.getLogger(__name__)

from app.models import MISCELLANEOUS_AREA as FALLBACK_AREA  # noqa: E402  (one name for the catch-all area)
FALLBACK = {"name": FALLBACK_AREA, "covers": "Only when none of the areas above fits."}
MIN_AREAS, MAX_AREAS = 4, 10   # accepted; the prompt asks for 5 to 9
CATCH_ALL = re.compile(r"^(misc\w*|other\w*|general|everything else|uncategori[sz]ed|n/?a)$", re.I)
BATCH = 12          # launches per model call
RUN_LIMIT = 120     # launches per background run; the next run continues
LABEL_CHARS = 40
SUMMARY_CHARS = 200
DETAIL_CHARS = 600

PROMPT = """You write the short text of a product launches table for {product}'s marketing team.
Everyone reading it must understand each launch in a few seconds, without product or engineering knowledge.

For every launch in `launches` return one item in {{"launches": [...]}} with:
- id: the launch id, unchanged.
- fits: every name from `areas` whose "covers" includes this launch, judged only by what the launch lets a
  customer do. Copy names exactly. Use ["{fallback}"] only when no other area fits. Never invent an area,
  and ignore the launch's old "module" when it disagrees. (The app picks one area from this list by its
  fixed order, so list all that fit rather than choosing.)
- title: the feature's name as a marketer would announce it: 3 to 7 words naming the actual capability and
  what it works on, so the title alone tells this launch apart from every other one in the list. Name the
  concrete thing (the data, report, control or automation) and the object it acts on in {product}, in
  {product}'s own customer-facing words. Sentence case, plain words, no punctuation at the end.
  The examples below come from unrelated products: copy the pattern, never their words or subjects.
  Good: "Error log for each sync run", "Payment status on invoices", "Approval reasons on expense reports",
  "Bulk edit for order tags". Bad (vague, says what you get rather than what it is): "See every step",
  "Orders at a glance", "Clearer approvals", "Smarter workflows", "Better visibility". Never internal or code
  names, never a UI path ("... in the edit dialog"), no colon-lists.
- industries: the names from `industries` (verticals: the kinds of businesses that buy {product}) this launch
  matters most to, at most 3, copied exactly. Judge by the use case; the launch's "audience" text may name roles
  or teams instead of industries, so translate it only when it names or clearly implies an industry. Never a
  role, team, job title or department ("Operations managers", "Support teams", "Sales teams"). Return [] when
  the launch is equally useful to every industry.
- summary: one plain sentence, at most 18 words, on what a customer can now do and why it helps.
  Everyday words a new hire understands; no jargon, internal names, code terms or hype
  ("seamless", "leverage", "robust", "empower"). Common product and industry terms the customer already uses (e.g. CRM, CSV) are fine.
- use_case: 2 or 3 words naming the job it does, in sentence case, e.g. "Invoice reminders",
  "Bulk import", "Approval routing" (examples from other products). Not a sentence, no punctuation.
- use_case_detail: 2 or 3 short plain sentences: the problem the customer has today, who runs into it, and
  how this launch solves it. Only what the launch's text supports; never invent numbers or results.
"""


def _clean_areas(raw) -> list[dict]:
    """Valid named areas in order, without duplicates or a catch-all (Miscellaneous is added by `areas`)."""
    rows: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        name = re.sub(r"\s+", " ", str((item.get("name") if isinstance(item, dict) else item) or "")).strip()[:40]
        covers = re.sub(r"\s+", " ", str(item.get("covers") or "") if isinstance(item, dict) else "").strip()[:400]
        if name and not CATCH_ALL.match(name) and name.casefold() not in {r["name"].casefold() for r in rows}:
            area_id = item.get("id") if isinstance(item, dict) else None
            rows.append({"name": name, "covers": covers, **({"id": area_id} if isinstance(area_id, int) and not isinstance(area_id, bool) else {})})
    return rows


MIN_EDIT_AREAS, MAX_EDIT_AREAS = 1, 15  # what a person may save (the generator keeps to MIN_AREAS..MAX_AREAS)


def area_rows(db: Session) -> list:
    from app.models import LaunchArea

    return db.query(LaunchArea).order_by(LaunchArea.position, LaunchArea.id).all()


def areas(db: Session) -> list[dict]:
    """The workspace's product areas in tie-break order, ending with Miscellaneous; [] until they are set."""
    rows = [{"id": row.id, "name": row.name, "covers": row.covers} for row in area_rows(db) if row.name]
    return rows + [dict(FALLBACK)] if rows else []


def areas_source(db: Session) -> str:
    """seed, generated or person (the latest edit wins); "" without areas."""
    rows = area_rows(db)
    if not rows:
        return ""
    sources = {row.source for row in rows}
    return "person" if "person" in sources else "seed" if "seed" in sources else "generated"


def save_areas(db: Session, items: list[dict], source: str) -> list[dict]:
    """Replace the workspace's areas with `items` (in order). An item with the id of an existing area keeps it, so
    its launches keep it too: a rename needs no new text. A removed area leaves its launches without one until the
    agent sorts them again (the area list changed). Commits."""
    from datetime import datetime

    from app.models import LaunchArea

    rows = _clean_areas(items)
    existing = {row.id: row for row in area_rows(db)}
    keep: set[int] = set()
    now = datetime.utcnow()
    for position, row in enumerate(rows, start=1):
        current = existing.get(row.get("id"))
        if current is not None and current.id not in keep:
            changed = (current.name, current.covers, current.position) != (row["name"], row["covers"], position)
            current.name, current.covers, current.position = row["name"], row["covers"], position
            if changed:
                current.source, current.updated_at = source, now
            keep.add(current.id)
        else:
            db.add(LaunchArea(name=row["name"], covers=row["covers"], position=position, source=source, updated_at=now))
    removed = [area_id for area_id in existing if area_id not in keep]
    if removed:
        from app.services import marketing_state

        F = MarketingFeature
        touched = [fid for (fid,) in db.query(F.id).filter(F.area_id.in_(removed)).all()]
        # Clear the link first (the database would too, ON DELETE SET NULL); a bulk update skips the session hook.
        db.query(F).filter(F.area_id.in_(removed)).update({F.area_id: None}, synchronize_session=False)
        marketing_state.refresh(db, touched)
        for area_id in removed:
            db.delete(existing[area_id])
    db.flush()
    db.commit()
    return areas(db)


TEXT_VERSION = 4  # bump when the table text changes (2: launch titles; 3: titles name the feature; 4: industries); every agent-written row is rewritten


def areas_version(area_list: list[dict], industries: list[str] | None = None) -> str:
    """Changes whenever an area is added, removed, reordered or redefined, the industry list changes, or
    TEXT_VERSION moves. A rename keeps it (launches point at their area by id)."""
    import hashlib
    import json

    if not area_list:
        return ""
    keys = [{"id": row.get("id", row["name"]), "covers": row.get("covers", "")} for row in area_list]
    industries = industry_list() if industries is None else industries
    return hashlib.sha256(json.dumps({"areas": keys, "text": TEXT_VERSION, "industries": industries}, sort_keys=True).encode()).hexdigest()[:16]


# Used when a workspace has not listed its own industries (Settings → Product profile → Industries).
DEFAULT_INDUSTRIES = ("BFSI", "EdTech", "Healthcare", "Retail & E-commerce", "Real Estate", "Travel & Hospitality",
                      "Automotive", "Telecom", "Logistics", "Manufacturing", "Media & Entertainment",
                      "Government & Public Sector", "Technology & SaaS", "Professional Services")
ALL_INDUSTRIES = "All industries"


def industry_list(profile: dict | None = None) -> list[str]:
    """The industries launches are tagged with: the workspace's own list, else DEFAULT_INDUSTRIES."""
    if profile is None:
        from app.services.profile import load_profile

        profile = load_profile()
    names: list[str] = []
    for part in re.split(r"[,;\n]", str(profile.get("industries") or "")):
        name = re.sub(r"\s+", " ", part).strip()[:40]
        if name and name.casefold() != ALL_INDUSTRIES.casefold() and name.casefold() not in {n.casefold() for n in names}:
            names.append(name)
    return names[:30] or list(DEFAULT_INDUSTRIES)


def pick_industries(value, names: list[str], limit: int = 3) -> list[str]:
    """The model's (or a person's) industries, mapped onto the list's exact names; unknown ones dropped."""
    by_key = {n.casefold(): n for n in names}
    out: list[str] = []
    for item in value if isinstance(value, list) else [value] if isinstance(value, str) else []:
        name = by_key.get(str(item or "").strip().casefold())
        if name and name not in out:
            out.append(name)
    return out[:limit]


def area_names(db: Session) -> list[str]:
    return [row["name"] for row in areas(db)]


def canonical_area(value: str, names: list[str]) -> str:
    """The configured area matching `value` (case-insensitive), else ""."""
    wanted = re.sub(r"\s+", " ", str(value or "")).strip().casefold()
    return next((name for name in names if name.casefold() == wanted), "")


def pick_area(fits, names: list[str]) -> str:
    """Exactly one area: of every area the launch fits, the first in the workspace's order (the tie-break is
    applied here, not left to the model). Nothing valid → Miscellaneous."""
    candidates = fits if isinstance(fits, list) else [fits]
    matched = {canonical_area(str(item), names) for item in candidates} - {""}
    specific = [name for name in names if name in matched and name != FALLBACK_AREA]
    return specific[0] if specific else FALLBACK_AREA


def configured() -> bool:
    from app.clients.llm import LLMClient, model_for

    return LLMClient(model=model_for("marketing_manager"), surface="marketing_manager").configured


def pending_query(db: Session, version: str | None = None):
    """Launches whose table text is missing, older than their brief or chosen from another area list
    (and not written by a person)."""
    F = MarketingFeature
    version = areas_version(areas(db)) if version is None else version
    return (db.query(F)
            .filter(F.table_text_source != "person")
            .filter(or_(F.table_text_revision != F.revision, F.table_text_areas != version))
            .order_by(F.id))


def has_pending(db: Session) -> bool:
    return db.query(pending_query(db).with_entities(MarketingFeature.id).exists()).scalar()


def _clip(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def clean_label(value: str) -> str:
    """2-3 words, no trailing punctuation; longer answers keep their first three words."""
    words = re.sub(r"\s+", " ", str(value or "")).strip().split(" ")
    label = " ".join(w for w in words[:3] if w)
    return label[:LABEL_CHARS].strip().strip(".,;:!-–—\"'").strip()


def _brief(row: MarketingFeature) -> dict:
    return {"id": row.id, "name": row.name, "module": row.module or "", "summary": _clip(row.summary, 400),
            "use_case": _clip(row.description, 1200), "benefit": _clip(row.benefit, 600),
            "audience": _clip(row.audience, 200), "hook": _clip(row.hook, 400)}


def _ask(rows: list[MarketingFeature], area_list: list[dict]) -> list[dict]:
    from app.clients.llm import chat_json
    from app.services.profile import load_profile

    profile = load_profile()
    product = profile.get("product_name") or profile.get("workspace") or "the product"
    system = PROMPT.format(product=product, fallback=FALLBACK_AREA)
    payload = {"areas": area_list, "industries": industry_list(profile), "launches": [_brief(row) for row in rows]}
    raw = chat_json("marketing_manager", system, payload, max_chars=60000, timeout=180)
    items = raw.get("launches") if isinstance(raw, dict) else None
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def area_ids(area_list: list[dict]) -> dict[str, int]:
    """Area name → id (Miscellaneous has none: it is not a row)."""
    return {row["name"]: row["id"] for row in area_list if isinstance(row.get("id"), int)}


def apply(row: MarketingFeature, item: dict, names: list[str], version: str = "", ids: dict[str, int] | None = None) -> bool:
    """Store one answer on its launch; False when it is unusable (left pending for the next run)."""
    summary = _clip(item.get("summary") or "", SUMMARY_CHARS)
    label = clean_label(item.get("use_case") or "")
    title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip().rstrip(".:;,")[:120]
    if not summary or not label or not title:
        return False
    row.display_title = title
    row.area_id = (ids or {}).get(pick_area(item.get("fits") if item.get("fits") is not None else item.get("area"), names))
    row.plain_summary = summary
    row.use_case_label = label
    row.use_case_detail = _clip(item.get("use_case_detail") or "", DETAIL_CHARS)
    row.industries = pick_industries(item.get("industries"), industry_list())
    row.table_text_revision = row.revision
    row.table_text_source = "agent"
    row.table_text_areas = version
    return True


def write_pending(db: Session, limit: int = RUN_LIMIT, set_step=None) -> dict:
    """Write the table text for up to `limit` waiting launches, BATCH per model call. A failed batch is
    logged and left pending; the others are kept."""
    step = set_step or (lambda *_a, **_k: None)
    area_list = areas(db)
    generated = False
    if not area_list:
        step("areas", {"ok": True, "status": "running"})
        made = generate_areas(db)
        step("areas", {"ok": bool(made.get("ok")), "status": "done" if made.get("ok") else "failed",
                       **({"error": made["error"]} if made.get("error") else {"areas": [a["name"] for a in made.get("areas", [])]})})
        if not made.get("ok"):
            return {"ok": False, "written": 0, "failed": 0, "skipped": 0, "remaining": pending_query(db, "").count(),
                    "error": made.get("error") or "Product areas could not be generated."}
        area_list, generated = areas(db), True
    names = [row["name"] for row in area_list]
    version = areas_version(area_list)
    rows = pending_query(db, version).limit(limit).all()
    written, failed, skipped = 0, 0, 0
    step("launch_text", {"ok": True, "status": "running", "pending": len(rows)})
    for start in range(0, len(rows), BATCH):
        batch = rows[start:start + BATCH]
        revisions = {row.id: row.revision for row in batch}
        try:
            answers = {int(item.get("id")): item for item in _ask(batch, area_list) if str(item.get("id", "")).isdigit()}
        except Exception:
            log.exception("launch table text failed for launches %s", [row.id for row in batch])
            failed += len(batch)
            continue
        for row in batch:
            db.refresh(row)
            # Edited while the model was writing: the next run writes it from the new brief.
            if row.revision != revisions[row.id] or row.table_text_source == "person":
                skipped += 1
                continue
            if row.id in answers and apply(row, answers[row.id], names, version, area_ids(area_list)):
                written += 1
            else:
                failed += 1
        db.commit()
    result = {"ok": failed == 0, "written": written, "failed": failed, "skipped": skipped,
              "remaining": pending_query(db, version).count(), **({"areas_generated": names} if generated else {})}
    step("launch_text", {**result, "status": "done" if failed == 0 else "failed"})
    return result


AREAS_PROMPT = """You define the product areas of {product}'s launches table: the fixed buckets every customer-facing
launch is filed under. Read `product`, `code_modules` (what the codebase contains, per repository) and
`launches` (capabilities already found), then return {{"areas": [{{"name", "covers"}}, ...]}}.

The areas must be MECE:
- Mutually exclusive: no capability belongs to two areas. Where two areas could both claim something, say in
  the "covers" of one which side it belongs to, or merge them.
- Collectively exhaustive: every customer-facing capability in the code and in `launches` fits an area.
  Before answering, check each launch; if one fits no area, revise the areas.

Rules:
- {min_areas} to {max_areas} areas: broad, stable buckets a customer would recognise, split by the job the customer
  does with the product (e.g. set up, run, measure, pay), never by code layout, repository, service or
  framework names. Group related small things together rather than making many small areas.
- name: 1-3 words in plain customer language; no internal code names, acronyms only if customers use them.
  Never "Miscellaneous", "Other" or "General" (the app adds "{fallback}" itself).
- covers: one sentence listing the concrete things in the area, specific enough that anyone could file a
  new launch without asking. Mention the boundary with a neighbouring area where it could be unclear.
- Order the list for ties: the most specific area first, the broadest last.
- Leave out engineering-only work (tests, CI, internal tooling) unless customers see it.
"""


def _area_inputs(db: Session) -> dict:
    """What the area generator reads: the product profile, the latest codebase index of each repository
    (module names, summaries, capabilities) and the launches found so far."""
    from app.models import CodebaseModule, CodebaseSnapshot, Repository
    from app.services.profile import load_profile

    profile = load_profile()
    product = {key: profile.get(key) or "" for key in ("product_name", "company_name", "product_description", "pm_personas")}
    repo_names = dict(db.query(Repository.id, Repository.name).all())
    latest: dict = {}
    for snap_id, repo_id in db.query(CodebaseSnapshot.id, CodebaseSnapshot.repository_id).order_by(CodebaseSnapshot.id.desc()).all():
        latest.setdefault(repo_id, snap_id)
    modules = []
    for repo_id, snap_id in latest.items():
        for name, kind, summary, capabilities in (db.query(CodebaseModule.name, CodebaseModule.kind, CodebaseModule.summary, CodebaseModule.capabilities)
                                                  .filter(CodebaseModule.snapshot_id == snap_id).order_by(CodebaseModule.name).limit(150)):
            modules.append({"repository": repo_names.get(repo_id, ""), "module": name, "kind": kind or "",
                            "summary": _clip(summary, 280), "capabilities": [_clip(c, 120) for c in (capabilities or [])[:8]]})
    launches = [{"name": name, "summary": _clip(summary or description, 200)}
                for name, summary, description in db.query(MarketingFeature.name, MarketingFeature.summary, MarketingFeature.description)
                .order_by(MarketingFeature.id.desc()).limit(200)]
    return {"product": product, "code_modules": modules[:300], "launches": launches}


def validate_areas(raw) -> tuple[list[dict], str]:
    """The generated list, or why it is not usable."""
    items = raw.get("areas") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], "Return an areas array."
    rows = [{"name": r["name"], "covers": r["covers"]} for r in _clean_areas(items)]
    if not MIN_AREAS <= len(rows) <= MAX_AREAS:
        return [], f"Return {MIN_AREAS} to {MAX_AREAS} distinct areas (not counting a catch-all); you returned {len(rows)}."
    long_names = [r["name"] for r in rows if len(r["name"].split()) > 3]
    if long_names:
        return [], "Area names must be 1-3 words: " + ", ".join(long_names)
    vague = [r["name"] for r in rows if len(r["covers"]) < 20]
    if vague:
        return [], "Each area needs a covers sentence listing what is in it: " + ", ".join(vague)
    return rows, ""


def generate_areas(db: Session) -> dict:
    """Generate and save the workspace's product areas from its code (once; a seed or an admin may replace them)."""
    from app.clients.llm import chat_json
    from app.services.profile import load_profile

    inputs = _area_inputs(db)
    if not inputs["code_modules"] and not inputs["launches"]:
        return {"ok": False, "error": "Product areas are generated from the codebase index and the launches found. Index a repository first."}
    profile = load_profile()
    system = AREAS_PROMPT.format(product=profile.get("product_name") or "the product", fallback=FALLBACK_AREA,
                                 min_areas=5, max_areas=9)
    repair = ""
    for _ in range(2):
        try:
            raw = chat_json("marketing_manager", system, {**inputs, "repair": repair}, max_chars=120000, timeout=240, reasoning_effort="high")
        except Exception as exc:
            log.exception("product area generation failed")
            from app.errors import error_detail
            return {"ok": False, "error": "Product areas could not be generated: " + error_detail(exc)}
        rows, repair = validate_areas(raw)
        if rows:
            save_areas(db, rows, "generated")
            return {"ok": True, "areas": rows}
    return {"ok": False, "error": "Product areas could not be generated: " + repair}


def table_text_out(row: MarketingFeature) -> dict:
    return {"area": row.area or "", "display_title": row.display_title or "", "plain_summary": row.plain_summary or "", "use_case_label": row.use_case_label or "",
            "use_case_detail": row.use_case_detail or "", "industries": list(row.industries or []), "table_text_source": row.table_text_source or "",
            "table_text_stale": bool(row.table_text_source == "agent" and row.table_text_revision != row.revision)}
