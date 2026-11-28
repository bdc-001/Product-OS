"""Connections hub: every provider, its masked state, and save / test / disconnect."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from app.permissions import P, allowed, require
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.errors import error_detail
from app.api.routers.public import cliq_authorize_url, cliq_redirect_uri
from app.auth import Principal, current_principal
from app.connections import store
from app.connections.registry import PROVIDERS, get_provider
from app.database import get_db
from app.pipelines.registry import CATALOG, visible_pipelines

router = APIRouter()


class ConnectionBody(BaseModel):
    values: dict = {}
    clear: list[str] = []
    name: str = "default"
    test: bool = True


def unavailable(provider) -> str:
    """Why this workspace cannot connect the integration yet ("" when it can): Google Calendar needs the platform's
    OAuth client; Gmail needs the workspace's own Google sign-in app (services/google_app.py)."""
    if provider.id == "gmail":
        from app.services import google_app

        return "" if google_app.configured() else google_app.UNAVAILABLE
    if provider.custom_ui == "google_oauth":
        from app.services import google_calendar

        return "" if google_calendar.configured() else google_calendar.UNAVAILABLE
    return ""


def provider_out(provider, pipelines=CATALOG) -> dict:
    """`pipelines`: the workspace's visible catalog (marketing-only mode drops product-management ones)."""
    used_by = [p.name for p in pipelines if provider.id in p.requires or provider.id in p.optional]
    if provider.category == "Code":
        used_by = [p.name for p in pipelines if "repository" in p.requires or "repository" in p.optional]
    return {
        "id": provider.id,
        "name": provider.name,
        "category": provider.category,
        "area": provider.area,
        "description": provider.description,
        "help_url": provider.help_url,
        "custom_ui": provider.custom_ui,
        "multiple": provider.multiple,
        "unavailable": unavailable(provider),
        "used_by": used_by,
        "fields": [
            {
                "key": f.key,
                "label": f.label,
                "kind": f.kind,
                "secret": f.secret,
                "required": f.required,
                "placeholder": f.placeholder,
                "help": f.help,
                "default": f.default,
                "options": list(f.options),
                "advanced": f.advanced,
            }
            for f in provider.fields
        ],
    }


def _provider(provider_id: str):
    try:
        return get_provider(provider_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown provider") from exc


def _can_edit(provider, principal: Principal) -> bool:
    """Personal integrations: always your own. Organization-wide: owners and admins, and a section's managers for
    that section's (Manage on Sales sets HubSpot; Manage on a Marketing module sets voice and video)."""
    from app import access

    if store.is_personal(provider.id):
        return True
    return allowed(principal.role, P.CONNECTIONS) or access.can_manage_integration(principal.role, provider.area, access.current_access(principal.role))


def _editable(provider_id: str, principal: Principal):
    provider = _provider(provider_id)
    if not _can_edit(provider, principal):
        raise HTTPException(status_code=403, detail="Only workspace admins, or the managers of its section, can change this organization-wide integration.")
    return provider


@router.get("/connections")
def list_all(db: Session = Depends(get_db), principal: Principal = Depends(current_principal)):
    rows: dict[str, list] = {}
    for row in store.list_connections(db):
        rows.setdefault(row.provider, []).append(row)
    out = []
    pipelines = visible_pipelines(db)
    from app import sales_mode
    sales_on = sales_mode.is_on(db, principal.workspace_id)
    for provider in PROVIDERS.values():
        if provider.area == "sales" and not sales_on:
            continue
        mine = rows.get(provider.id) or []
        views = [store.public_view(db, row, provider) for row in mine] or [store.public_view(db, None, provider)]
        # Everyone sees the same view: configuration plus redacted key hints (never a secret); only
        # connections.manage may change it.
        personal = store.is_personal(provider.id)
        out.append({**provider_out(provider, pipelines), "personal": personal, "scope": "personal" if personal else "workspace", "connections": views,
                    "can_edit": _can_edit(provider, principal)})
    from app.services import google_app

    return {"providers": out, "can_edit": allowed(principal.role, P.CONNECTIONS), "cliq_redirect_uri": cliq_redirect_uri(),
            "google_app_redirect_uri": google_app.redirect_uri("gmail")}


@router.put("/connections/{provider_id}")
def save(provider_id: str, body: ConnectionBody, principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    provider = _editable(provider_id, principal)
    if provider.custom_ui == "google_oauth":
        # Its tokens come only from Google's sign-in (api/routers/google_calendar.py), never typed or pasted.
        raise HTTPException(status_code=400, detail=f"Use Connect with Google to connect {provider.name}.")
    unknown = [key for key in body.values if provider.fields and not provider.field(key)]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown fields: {', '.join(unknown)}")
    try:
        row = store.save_connection(db, provider_id, body.values, name=body.name or "default", clear=body.clear, actor=principal.email)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=error_detail(exc, 500)) from exc
    result = None
    if body.test and not provider.missing(store.connection_values(db, row)):
        tested = store.test_connection(db, provider_id, row.name)
        result = {"ok": tested.ok, "message": tested.message, "details": tested.details}
        row = store.get_connection(db, provider_id, row.name)
    return {"connection": store.public_view(db, row, provider), "test": result}


@router.post("/connections/{provider_id}/test")
def test(provider_id: str, name: str = "default", principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    provider = _editable(provider_id, principal)
    result = store.test_connection(db, provider_id, name)
    return {"ok": result.ok, "message": result.message, "details": result.details, "connection": store.public_view(db, store.get_connection(db, provider_id, name), provider)}


@router.delete("/connections/{provider_id}")
def remove(provider_id: str, name: str = "default", principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    provider = _editable(provider_id, principal)
    from app.models import Repository

    if provider.custom_ui == "google_oauth":
        row = store.get_connection(db, provider_id, name)
        if row is not None:
            from app.services import google_app, google_calendar

            values = store.connection_values(db, row)
            token = str(values.get("refresh_token") or values.get("access_token") or "")
            (google_app.revoke if provider_id == "gmail" else google_calendar.revoke)(token)  # best effort

    if get_provider(provider_id).category == "Code":
        row = store.get_connection(db, provider_id, name)
        if row is not None and db.query(Repository.id).filter(Repository.connection_id == row.id).first():
            raise HTTPException(status_code=409, detail="A repository still uses this credential. Change or remove the repository first.")
    return {"ok": store.disconnect(db, provider_id, name, actor=principal.email)}


@router.get("/connections/cliq/authorize")
def cliq_authorize(principal: Principal = Depends(require(P.PERSONAL_SYNC)), db: Session = Depends(get_db)):
    row = store.get_connection(db, "cliq")  # your own Cliq connection
    values = store.connection_values(db, row) if row else {}
    if not (values.get("client_id") and values.get("client_secret")):
        raise HTTPException(status_code=400, detail="Save the Zoho client ID and secret first.")
    # The callback accepts only this nonce, once: a leaked or replayed sign-in link is useless.
    nonce = secrets.token_urlsafe(24)
    row.config = {**(row.config or {}), "oauth_nonce": nonce}
    db.commit()
    url = cliq_authorize_url(values, principal.workspace_id, principal.email, nonce, user_id=principal.user_id)
    return {"url": url, "redirect_uri": cliq_redirect_uri()}


class ModelsBody(BaseModel):
    # Unsaved edits on the form (a key just typed). For AI models only saved providers and keys are used.
    values: dict = {}
    llm_provider: str = ""
    name: str = "default"


@router.post("/connections/{provider_id}/models", dependencies=[Depends(require(P.PERSONAL_SYNC))])  # who may edit: _editable
def list_models(provider_id: str, body: ModelsBody, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """The models (or avatar engines) this connection can use, loaded live from the provider with the workspace's own
    key. Nothing is chosen for the workspace: Settings shows the list and the admin picks."""
    from app.connections.model_lists import ModelListError, models_for

    if provider_id not in {"llm", "cartesia", "elevenlabs", "heygen"}:
        raise HTTPException(status_code=404, detail="This connection has no model list.")
    provider = _editable(provider_id, principal)
    row = store.get_connection(db, provider_id, body.name or "default")
    values = store.connection_values(db, row) if row is not None else {}
    if provider_id != "llm":
        # Fixed provider hosts: a key typed but not saved yet may be used; HeyGen's URL is checked like on save.
        for spec in provider.fields:
            raw = body.values.get(spec.key)
            if isinstance(raw, str) and raw.strip() and not store.is_placeholder(raw):
                values[spec.key] = store.check_url_field(provider_id, spec.key, raw) if spec.kind == "url" else raw.strip()
        if provider_id == "heygen":
            values.setdefault("base_url", values.get("base_url") or "https://api.heygen.com")
    try:
        models = models_for(provider_id, values, llm_provider=body.llm_provider)
    except ModelListError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_detail(exc, 422)) from exc
    except Exception as exc:  # network errors: the provider could not be reached
        raise HTTPException(status_code=502, detail=f"Could not load the list: {error_detail(exc, 502)}") from exc
    return {"models": models}
