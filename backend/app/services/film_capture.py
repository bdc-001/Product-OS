"""Product screens captured for a launch film, when the film needs a screen nobody uploaded.

A transcript row may list `capture` requests ("the settings page with the assistant connected"), and the scene writer
may ask for one while animating a row. Each request is captured from the product's own frontend code, the same way
release-note screenshots are (services/release_shots.py): the component that renders that screen is found in the
indexed product branch, mounted alone in the product checkout's Vite, its API calls answered by fixture data, and
photographed by Playwright. A captured screen is then used like an uploaded one: rebuilt as live UI from its exact
text, never invented.

Captures live in the film's work folder (`film/captures/`) and are known to the pipeline by ids `capture:<name>`
(`register` / `path_of`, scoped to the film being produced). When the workspace cannot capture (no repository, no UI
path, an untrusted repository, screenshots switched off), nothing is captured and the reason is returned.
"""

from __future__ import annotations

import contextvars
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

MAX_REQUESTS = 6  # per film
_CAPTURED: contextvars.ContextVar[dict[str, Path] | None] = contextvars.ContextVar("film_captures", default=None)


def begin() -> None:
    """Start a film: captures from another film are not visible to this one."""
    _CAPTURED.set({})


def register(capture_id: str, path: Path) -> None:
    store = _CAPTURED.get()
    if store is None:
        store = {}
        _CAPTURED.set(store)
    store[capture_id] = path


def path_of(screen_id: str) -> Path | None:
    store = _CAPTURED.get() or {}
    path = store.get(screen_id)
    return path if path and path.is_file() else None


def _branch() -> str:
    from app.database import SessionLocal
    from app.services.codebase import latest_snapshot

    db = SessionLocal()
    try:
        snap = latest_snapshot(db)
        return snap.branch if snap else ""
    finally:
        db.close()


def _component_paths(request: str, context: str, ui_rel: str) -> list[str]:
    """Frontend component files in the indexed product branch that most likely render the requested screen."""
    from app.services import release_shots, source_index

    branch = _branch()
    if not branch:
        return []
    hits = source_index.search(branch, f"{request} {context}"[:600], scope=ui_rel.rstrip("/") + "/", limit=12).get("hits") or []
    paths = []
    for hit in hits:
        rel = hit["path"][len(ui_rel) + 1:] if hit["path"].startswith(ui_rel + "/") else hit["path"]
        if release_shots._is_component_file(rel) and hit["path"] not in paths:
            paths.append(hit["path"])
    return paths[:6]


def capture(requests: list[str], out_dir: Path, *, context: str = "") -> tuple[list[dict], list[str]]:
    """Capture each requested screen. Returns (screens [{"id", "caption", "section", "path"}], notes on what could not
    be captured). Captured screens are registered for this film (`path_of`)."""
    from app.services import release_shots
    from app.storage import from_stored

    requests = [" ".join(str(r).split())[:240] for r in requests if str(r).strip()][:MAX_REQUESTS]
    if not requests:
        return [], []
    ready = release_shots.readiness(install=True)
    if not ready.get("ok"):
        return [], [f"No product screens could be captured: {ready.get('reason') or 'screenshots are not set up'}"]
    root = release_shots.ui_root()
    ui_rel = release_shots._ui_rel(root) if root else ""
    out_dir.mkdir(parents=True, exist_ok=True)
    screens, notes = [], []
    for i, request in enumerate(requests):
        try:
            paths = _component_paths(request, context, ui_rel)
            evidence = release_shots.component_evidence(paths)
            if not evidence.get("files"):
                notes.append(f"No frontend component was found for: {request}")
                continue
            feature = {"name": request[:80], "what": request, "why": context[:400]}
            specs, skipped = release_shots.plan_shots([feature], evidence)
            if not specs:
                notes.append(f"No screenshot could be planned for: {request} ({str((skipped or [{}])[0].get('reason') or '')[:160]})")
                continue
            results = release_shots.render_batch(specs[:1], out_dir, evidence=evidence, features=[feature["name"]])
            ok = next((r for r in results if r.get("status") == "ok" and r.get("path")), None)
            if not ok:
                notes.append(f"The screen did not render for: {request} ({str((results or [{}])[0].get('error') or '')[:160]})")
                continue
            path = from_stored(ok["path"])
            capture_id = "capture:" + (re.sub(r"[^a-z0-9]+", "-", request.lower()).strip("-")[:40] or f"screen-{i + 1}")
            register(capture_id, Path(path))
            screens.append({"id": capture_id, "caption": ok.get("caption") or request, "section": "captured from the product", "path": str(path)})
        except Exception as exc:
            log.exception("film screen capture failed for %r", request[:120])
            notes.append(f"Capturing failed for: {request} ({str(exc)[:160]})")
    return screens, notes


CAPTURED_BY = "Captured from code"


def capture_feature(brief: dict, *, wanted: int = 4) -> list[str]:
    """Capture the feature's main screens from the product's code and keep them with the feature (Launches → Screens
    for films, marked "Captured from code"), so this and later films show the real product. Returns notes on what
    could not be captured."""
    from app.services import feature_screens, release_shots
    from app.storage import from_stored

    feature_id = feature_screens._feature_id((brief or {}).get("id"))
    have = len(feature_screens.list_for(feature_id)) if feature_id else 0
    room = (feature_screens.MAX_SCREENS - have) if feature_id else wanted
    if room <= 0:
        return []
    ready = release_shots.readiness(install=True)
    if not ready.get("ok"):
        return [f"No product screens could be captured: {ready.get('reason') or 'screenshots are not set up'}"]
    root = release_shots.ui_root()
    ui_rel = release_shots._ui_rel(root) if root else ""
    name = str((brief or {}).get("name") or "")[:120]
    about = " ".join(str((brief or {}).get(k) or "") for k in ("description", "summary", "what"))[:600]
    paths = [p for p in (brief or {}).get("evidence_paths") or [] if isinstance(p, str)]
    paths += [p for item in (brief or {}).get("evidence") or [] if isinstance(item, dict)
              for p in item.get("paths") or [] if isinstance(p, str) and p not in paths]  # the feature's own evidence
    paths += [p for p in _component_paths(name, about, ui_rel) if p not in paths]
    evidence = release_shots.component_evidence(paths)
    if not evidence.get("files"):
        return [f"No frontend component of {name or 'this feature'} was found in the product's code."]
    specs, skipped = release_shots.plan_shots([{"name": name, "what": about, "why": str((brief or {}).get("why") or "")[:300]}], evidence)
    if not specs:
        return [f"No screenshot of {name} could be planned ({str((skipped or [{}])[0].get('reason') or '')[:160]})."]
    from app.storage import workspace_path

    out = workspace_path("marketing", "film-captures", str(feature_id or "unsaved"))
    results = release_shots.render_batch(specs[:min(room, wanted)], out, evidence=evidence, features=[name])
    notes, kept = [], 0
    for r in results:
        if r.get("status") != "ok" or not r.get("path"):
            notes.append(f"A screen of {name} did not render ({str(r.get('error') or '')[:120]}).")
            continue
        path = Path(from_stored(r["path"]))
        if feature_id:
            try:
                feature_screens.add(feature_id, path.read_bytes(), caption=str(r.get("caption") or r.get("shows") or name)[:200], uploaded_by=CAPTURED_BY)
                kept += 1
            except feature_screens.ScreenError as exc:
                notes.append(str(exc))
        else:
            register(f"capture:{r['id']}", path)
            kept += 1
    if not kept and not notes:
        notes.append(f"No screen of {name} could be captured.")
    return notes
