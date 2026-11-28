"""Cliq user ID → display name, from the workspace's People list (plus a legacy people.json)."""

import json
import re
from pathlib import Path

from app.config import settings
from app.storage import workspace_path

MENTION_RE = re.compile(r"\{@(\d+)\}")
BARE_ID_RE = re.compile(r"(?<!\d)(600\d{8,})(?!\d)")


def people_path() -> Path:
    return workspace_path("people.json")


def load_directory() -> dict[str, str]:
    names: dict[str, str] = {}
    extra = (settings.cliq_people_json or "").strip()
    if extra:
        try:
            names.update({str(k): str(v) for k, v in json.loads(extra).items()})
        except json.JSONDecodeError:
            pass
    try:
        path = people_path()
        if path.exists():
            names.update({str(k): str(v) for k, v in json.loads(path.read_text()).items()})
    except (RuntimeError, OSError, ValueError):
        pass
    from app.services.workspace import people_map

    names.update(people_map())
    if settings.pm_cliq_user_id:
        names[str(settings.pm_cliq_user_id)] = settings.pm_display_name or "PM"
    return names


def name_for(user_id: str | None, fallback: str = "") -> str:
    if not user_id:
        return fallback
    from app.services.team import canonical_name

    raw = load_directory().get(str(user_id), fallback or str(user_id))
    return canonical_name(raw) or raw


def extract_mention_ids(text: str) -> list[str]:
    return list(dict.fromkeys(MENTION_RE.findall(text or "")))


def pm_user_ids() -> set[str]:
    """The current member's Cliq user ID (detected when they connected Cliq)."""
    uid = str(settings.pm_cliq_user_id or "").strip()
    return {uid} if uid else set()


def is_pm_tagged(text: str) -> bool:
    ids = set(extract_mention_ids(text))
    if ids & pm_user_ids():
        return True
    lower = (text or "").lower()
    mentions = settings.pm_cliq_mentions or ""  # their own nicknames (Settings → Your briefing)
    for token in mentions.split(","):
        token = token.strip().lower()
        if token and token in lower:
            return True
    return False


def is_pm_sender(sender_id: str | None, sender: str = "") -> bool:
    sid = str(sender_id or "").strip()
    if sid and sid in pm_user_ids():
        return True
    return matches_pm_name(sender)


def matches_pm_name(text: str | None) -> bool:
    haystack = (text or "").lower()
    name = (settings.pm_display_name or "").strip().lower()
    return bool(name) and name in haystack


def resolve_text(text: str) -> str:
    names = load_directory()

    def mention(match: re.Match[str]) -> str:
        uid = match.group(1)
        return f"@{names.get(uid, uid)}"

    resolved = MENTION_RE.sub(mention, text or "")

    def bare(match: re.Match[str]) -> str:
        uid = match.group(1)
        return names.get(uid, uid)

    return BARE_ID_RE.sub(bare, resolved)
