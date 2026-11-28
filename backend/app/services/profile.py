"""The active workspace's product profile (product name, data branch) and the current member's briefing identity."""

from __future__ import annotations

from app import context
from app.config import settings


def load_profile() -> dict:
    ctx = context.current()
    stored = dict(ctx.profile) if ctx is not None else {}
    profile = {
        # The member the request or run acts for: detected name and Cliq ID, their own nicknames. Never the
        # workspace's (old workspaces may still store these keys; they are ignored).
        "pm_display_name": settings.pm_display_name or "",
        "pm_cliq_user_id": settings.pm_cliq_user_id or "",
        "pm_cliq_mentions": settings.pm_cliq_mentions or "",
        "pm_personas": stored.get("pm_personas") or "",
        "product_name": stored.get("product_name") or settings.product_name or "",
        "company_name": stored.get("company_name") or settings.company_name or "",
        "product_description": stored.get("product_description") or "",
        "industries": stored.get("industries") or "",
        "competitor_focus": stored.get("competitor_focus") or "",
        "support_email": stored.get("support_email") or settings.support_email or "",
        "newsletter_sender": stored.get("newsletter_sender") or "",
        "jira_scope_rules": stored.get("jira_scope_rules") or "",
        "product_modules": stored.get("product_modules") or "",
        "product_module_keywords": stored.get("product_module_keywords") if isinstance(stored.get("product_module_keywords"), dict) else {},
        "collateral_design": stored.get("collateral_design") if isinstance(stored.get("collateral_design"), dict) else {},
        # AC-4640: the workspace's own guides, example content and pronunciation list (empty = Loop's / none).
        **{key: stored.get(key) if isinstance(stored.get(key), dict) else {}
           for key in ("collateral_guides", "collateral_exemplars", "pronunciation")},
        "brand_rules": stored.get("brand_rules") or "",
        "banned_words": stored.get("banned_words") or "",
        "product_names": stored.get("product_names") or "",
        "brand": stored.get("brand") if isinstance(stored.get("brand"), dict) else {},
        "tone": stored.get("tone") or "",
        "film_rules": str(stored.get("film_rules") or "")[:1000],
        # What is worth marketing (services/marketing_policy.py): other rules, how strict, always and never lines.
        "launch_rules": str(stored.get("launch_rules") or "")[:3000],
        "marketing_bar": str(stored.get("marketing_bar") or ""),
        "marketing_always": str(stored.get("marketing_always") or ""),
        "marketing_never": str(stored.get("marketing_never") or ""),
        "timezone": (ctx.timezone if ctx is not None else "") or settings.timezone or "UTC",
        "data_branch": stored.get("data_branch") or "",
        "app_name": settings.app_name,
        "workspace": ctx.name if ctx is not None else "",
    }
    mention = str(profile.get("pm_cliq_mentions") or "")
    uid = str(profile.get("pm_cliq_user_id") or "").strip()
    if uid:
        tagged = "{@" + uid + "}"
        if tagged not in mention:
            profile["pm_cliq_mentions"] = ",".join([part for part in mention.split(",") if part.strip()] + [tagged])
    return profile


def product_modules() -> list[str]:
    """Customer-facing module names, main one first (e.g. "Core,Analytics"); defaults to the product name."""
    profile = load_profile()
    names = [part.strip() for part in str(profile.get("product_modules") or "").split(",") if part.strip()]
    return names or [profile.get("product_name") or profile.get("workspace") or "Product"]


def module_for(text: str) -> str:
    """The module a piece of copy is about: a secondary module named (or keyworded) in it, else the main one."""
    names = product_modules()
    lowered = (text or "").lower()
    keywords = load_profile().get("product_module_keywords") or {}
    for name in names[1:]:
        hints = [name, *(keywords.get(name) or [])] if isinstance(keywords, dict) else [name]
        if any(str(hint).lower() in lowered for hint in hints if hint):
            return name
    return names[0]


def save_profile(updates: dict) -> dict:
    from app.database import SessionLocal
    from app.workspaces import save_profile as save_workspace_profile

    db = SessionLocal()
    try:
        save_workspace_profile(db, updates or {})
    finally:
        db.close()
    return load_profile()
