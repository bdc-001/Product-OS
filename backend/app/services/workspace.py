"""Workspace helpers for services: LLM routing, Cliq token storage and the people roster.

Credentials live in the workspace's encrypted connections and reach services through the
active `WorkspaceContext` (see `app.workspaces.build_context`). Nothing here reads or writes
files or `.env`.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app import context
from app.config import settings

log = logging.getLogger(__name__)

ROUTE_KEYS = ("default", "prototype", "copilot", "docs", "marketing", "sales")
ROUTE_LABELS = {
    "default": "Everything else",
    "prototype": "Prototypes",
    "copilot": "Copilot",
    "docs": "Docs and comms",
    "marketing": "Product marketing",
    "sales": "Sales",
}
DOCS_SURFACES = {
    "comms_doc",
    "release_notes",
    "release_shots",
    "release_evidence",
    "newsletter",
    "artifact",
    "artifact_content",
    "artifact_brief",
    "artifact_polish",
}


def _is_claude(model: str) -> bool:
    return "claude" in (model or "").lower()


# Where each protocol's API lives when a provider was saved without a URL (hosts, not model choices).
PROTOCOL_HOSTS = {"openai": "https://api.openai.com/v1", "anthropic": "https://api.anthropic.com/v1"}
AI_NOT_SET_UP = "AI models are not set up for this workspace. An admin adds them in Settings → Connections → AI models."


def effective_llm() -> dict[str, Any]:
    """The workspace's own AI connection: providers, their keys and the model per group. There is no fallback:
    no fixed model in code and no server-wide key (each workspace brings its own keys)."""
    ctx = context.current()
    bundle = ctx.llm if ctx is not None else None
    if bundle and bundle.get("providers"):
        return bundle
    return {"providers": {}, "provider_keys": {}, "routes": {}}


def ai_status() -> tuple[bool, str]:
    """(ready, why not). Ready means the Default group has a model and its provider has a key."""
    bundle = effective_llm()
    providers = bundle.get("providers") or {}
    if not providers:
        return False, AI_NOT_SET_UP
    route = (bundle.get("routes") or {}).get("default") or {}
    if not str(route.get("model") or "").strip():
        return False, "Choose a model for the Default group in Settings → Connections → AI models."
    pid = str(route.get("provider") or next(iter(providers)))
    if not str((bundle.get("provider_keys") or {}).get(pid) or "").strip():
        label = (providers.get(pid) or {}).get("label") or pid
        return False, f"Add the API key for {label} in Settings → Connections → AI models."
    return True, ""


def route_key_for(surface: str) -> str:
    name = surface or ""
    if name.startswith("marketing_"):
        return "marketing"
    if name.startswith("sales_"):
        return "sales"  # Sales section work (evidence reading, deal understanding, outreach plans)
    if name in DOCS_SURFACES:
        return "docs"
    if name == "copilot":
        return "copilot"
    if name == "prototype":
        return "prototype"
    return "default"


# Surfaces that always use one model, whatever the workspace's routes say: launch films are written and directed
# by Claude Opus 5.5 at high effort (services/film_studio.py). They need an Anthropic provider in AI models.
PINNED_MODELS = {"marketing_film": "claude-opus-5-5"}


def resolve_llm(surface: str = "unknown", model: str | None = None) -> dict[str, str]:
    """Provider, key, host and model for one task. A group without its own model uses the Default group's model;
    nothing comes from the server environment, and the only model named in code is a pinned surface (PINNED_MODELS:
    launch films). An empty model or key means "not set up"."""
    model = model or PINNED_MODELS.get(surface or "")
    bundle = effective_llm()
    providers = bundle.get("providers") or {}
    routes = bundle.get("routes") or {}
    default = routes.get("default") or {}
    route = routes.get(route_key_for(surface)) or default
    if not str(route.get("model") or "").strip():
        route = {**route, "model": default.get("model") or "", "provider": route.get("provider") or default.get("provider")}
    provider_id = str(route.get("provider") or next(iter(providers), ""))
    provider = providers.get(provider_id) or {}
    chosen = (model or route.get("model") or "").strip()
    protocol = str(provider.get("protocol") or "openai").strip().lower() or "openai"
    if _is_claude(chosen) and protocol != "anthropic":
        # A Claude model on a non-Anthropic route: use the workspace's Anthropic provider, never the OpenAI host
        # and key (that request 404s at /v1/anthropic/v1/messages).
        for pid, meta in providers.items():
            if str((meta or {}).get("protocol") or "").lower() == "anthropic":
                provider_id, provider, protocol = pid, meta, "anthropic"
                break
    api_key = str((bundle.get("provider_keys") or {}).get(provider_id) or "").strip()
    base_url = str(provider.get("base_url") or "").rstrip("/") or PROTOCOL_HOSTS.get(protocol, "")
    return {
        "surface": surface or "unknown",
        "route": route_key_for(surface),
        "provider": provider_id,
        "model": chosen,
        "api_key": api_key,
        "base_url": base_url,
        "protocol": protocol,
        "project": str(provider.get("project") or ""),
    }


def store_cliq_tokens(access: str, refresh: str) -> None:
    """Persist refreshed Cliq tokens to the active workspace's connection and update the live context."""
    ctx = context.current()
    if ctx is None:
        return
    tokens = {key: value for key, value in (("access_token", access), ("refresh_token", refresh)) if value}
    if not tokens:
        return
    if access:
        ctx.values["cliq_access_token"] = access
    if refresh:
        ctx.values["cliq_refresh_token"] = refresh
    from app.connections.store import store_tokens
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        store_tokens(db, "cliq", tokens)
    finally:
        db.close()


def save_connection_settings(provider: str, values: dict) -> None:
    """Save non-secret connection fields (a default voice, a folder) without resetting its status."""
    from app.connections.registry import get_provider
    from app.connections.store import get_connection, save_connection
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        row = get_connection(db, provider)
        save_connection(db, provider, values, status=row.status if row is not None else None)
    finally:
        db.close()
    ctx = context.current()
    if ctx is not None:
        for spec in get_provider(provider).fields:
            if spec.key in values and spec.setting:
                ctx.values[spec.setting] = values[spec.key]


def people() -> list[dict]:
    ctx = context.current()
    rows = (ctx.profile.get("people") if ctx is not None else None) or []
    return [row for row in rows if isinstance(row, dict)]


def people_map() -> dict[str, str]:
    """Cliq user ID → display name, from the workspace's people."""
    out: dict[str, str] = {}
    for person in people():
        uid = str(person.get("cliq_user_id") or "").strip()
        if uid:
            out[uid] = person.get("short") or person.get("name") or uid
    extra = (settings.cliq_people_json or "").strip()
    if extra:
        try:
            parsed = json.loads(extra)
            if isinstance(parsed, dict):
                for key, value in parsed.items():
                    out.setdefault(str(key), str(value))
        except json.JSONDecodeError:
            pass
    return out


def team_overlay() -> dict:
    rows = people()
    developers = [_person(row) for row in rows if row.get("role") == "dev"]
    qa = next((_person(row) for row in rows if row.get("role") == "qa"), {})
    return {"developers": developers, "qa": qa}


def _person(row: dict) -> dict:
    return {
        "short": row.get("short") or (row.get("name") or "").split(" ")[0],
        "name": row.get("name") or "",
        "account_id": row.get("account_id") or "",
        "email": row.get("email") or "",
        "cliq_user_id": row.get("cliq_user_id") or "",
        "cliq_chat_id": row.get("cliq_chat_id") or "",
        "aliases": list(row.get("aliases") or []),
        "role": row.get("role") or "",
    }


def people_with_role(role: str) -> list[dict]:
    return [_person(row) for row in people() if row.get("role") == role]


OVERLAY_SETTINGS = {
    "product_internal_chat_id": "cliq_product_internal_chat_id",
    "wallet_chat_id": "cliq_wallet_chat_id",
}


def overlay_value(key: str) -> str:
    setting = OVERLAY_SETTINGS.get(key)
    if setting:
        return str(getattr(settings, setting, "") or "").strip()
    ctx = context.current()
    if ctx is not None and key in ctx.profile:
        return str(ctx.profile.get(key) or "").strip()
    return ""
