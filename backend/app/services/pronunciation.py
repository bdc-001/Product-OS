"""The workspace's pronunciation list (AC-4640 K6): word → how to say it. Optional; new workspaces start empty.

Kept in the profile (`pronunciation`: {id, items, synced}). Loop builds the voice provider's dictionary itself with
the workspace's own key (nobody pastes a dictionary ID): saving the list creates or updates the Cartesia dictionary,
and films attach it only when a script contains one of the words (marketing_video.pronunciation_dict_id).
"""

from __future__ import annotations

import hashlib
import logging
import re

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

MAX_ITEMS = 200
MAX_TEXT = 60
MAX_SAY = 200


class PronunciationRejected(ValueError):
    """The list cannot be saved; the message says why."""


def current() -> dict:
    from app.services.profile import load_profile

    value = load_profile().get("pronunciation")
    return value if isinstance(value, dict) else {}


def _key(items: list[dict]) -> list[tuple]:
    return sorted((i["text"], i["pronunciation"], bool(i.get("case_sensitive"))) for i in items)


def clean(items) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for raw in items if isinstance(items, list) else []:
        text = " ".join(str((raw or {}).get("text") or "").split())[:MAX_TEXT + 1]
        say = " ".join(str((raw or {}).get("pronunciation") or "").split())[:MAX_SAY + 1]
        if not text and not say:
            continue
        if not text or not say:
            raise PronunciationRejected("Give each word how to say it.")
        if len(text) > MAX_TEXT or len(say) > MAX_SAY:
            raise PronunciationRejected(f"Keep each word under {MAX_TEXT} characters and how to say it under {MAX_SAY}.")
        if text.lower() in seen:
            raise PronunciationRejected(f'"{text}" is in the list twice.')
        seen.add(text.lower())
        out.append({"text": text, "pronunciation": say, "case_sensitive": bool((raw or {}).get("case_sensitive")),
                    **({"reason": str(raw["reason"])[:200]} if (raw or {}).get("reason") else {})})
    if len(out) > MAX_ITEMS:
        raise PronunciationRejected(f"Keep at most {MAX_ITEMS} words.")
    return out


def _connected() -> bool:
    from app.config import settings

    return bool((settings.cartesia_api_key or "").strip())


def view() -> dict:
    data = current()
    items = list(data.get("items") or [])
    return {"items": items, "synced": not items or (bool(data.get("id")) and bool(data.get("synced", True))),
            "provider_connected": _connected(), "max": MAX_ITEMS}


def _sync(items: list[dict], dict_id: str, name: str) -> str:
    """Create or update the Cartesia dictionary; returns its id. Verified by reading it back (a fresh dictionary is
    made when the provider kept other items)."""
    from app.clients.cartesia import CartesiaClient

    client = CartesiaClient()
    payload = [{"text": i["text"], "pronunciation": i["pronunciation"], "case_sensitive": i["case_sensitive"]} for i in items]
    if dict_id:
        try:
            client.update_pronunciation_dict(dict_id, payload)
            back = client.pronunciation_dict(dict_id).get("items") or []
            if _key([{**b, "case_sensitive": bool(b.get("case_sensitive"))} for b in back]) == _key(payload):
                return dict_id
        except Exception:
            log.exception("pronunciation dictionary update failed; making a new one")
    return str(client.create_pronunciation_dict(name, payload).get("id") or "")


def save(db: Session, items, *, actor: str = "") -> dict:
    """Save the list and build the provider dictionary. Without a Cartesia key the list is kept and synced later."""
    from app.workspaces import save_profile

    cleaned = clean(items)
    data = current()
    dict_id = str(data.get("id") or "")
    synced = False
    if not cleaned:
        dict_id = ""
    elif _connected():
        from app.services.profile import load_profile

        name = f"{(load_profile().get('company_name') or 'Workspace')[:40]} pronunciation"
        dict_id = _sync(cleaned, dict_id, name)
        synced = bool(dict_id)
    save_profile(db, {"pronunciation": {"id": dict_id if synced or not cleaned else "", "items": cleaned, "synced": synced or not cleaned}}, actor=actor)
    return view()


def preview_file(text: str) -> "Path":
    """The brand narrator saying `text` with the workspace's dictionary (spoken once, then kept)."""
    from pathlib import Path  # noqa: F401  (type only)

    from app.clients.cartesia import CartesiaClient
    from app.services.brand_voices import film_profile
    from app.services.marketing_video import pronunciation_dict_id, voice_settings
    from app.storage import workspace_path

    text = " ".join(str(text or "").split())[:MAX_TEXT]
    if not text:
        raise PronunciationRejected("Nothing to say.")
    narrator = film_profile("narrator")
    model = (voice_settings().cartesia_model or "").strip()
    if not model:
        raise PronunciationRejected("Choose a Cartesia model in Settings → Connections first.")
    dict_id = pronunciation_dict_id(text)
    sentence = f"Say it with me: {text}."
    digest = hashlib.sha256("|".join([narrator["voice_id"], model, dict_id, sentence]).encode()).hexdigest()[:32]
    path = workspace_path("voices", "pronunciation", f"{digest}.mp3")
    if path.is_file():
        return path
    audio = CartesiaClient().speech(narrator["voice_id"], sentence, model_id=model, locale=narrator.get("language") or "en",
                                    speed=narrator.get("speed") or 1.0, pronunciation_dict_id=dict_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(audio)
    return path


def uses(text: str) -> bool:
    return any(re.search(rf"\b{re.escape(i['text'])}\b", text, 0 if i.get("case_sensitive") else re.I) for i in current().get("items") or [])
