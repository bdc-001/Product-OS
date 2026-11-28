"""The workspace's Brand voices library (AC-4640 K1). No voice is named in code.

Voices are picked from a provider's live list with the workspace's own key (Cartesia, ElevenLabs, HeyGen) and kept
in `brand_voices` with a friendly name and a short description (gender, age, accent, tone). A voice may be pinned to
a film role: the **narrator** (required for films) and the speakers a film may use (`example`, `agent`,
`customer`). Films speak with Cartesia or ElevenLabs (FILM_PROVIDERS): a film role takes a voice from one of them.

Preview audio comes from the provider's own sample, fetched once by the server (public URLs only, size-capped) and
kept in the workspace folder, so the browser never sees a provider key or link.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import BrandVoice

log = logging.getLogger(__name__)

PROVIDERS = {"cartesia": "Cartesia", "elevenlabs": "ElevenLabs", "heygen": "HeyGen"}
FILM_PROVIDERS = ("cartesia", "elevenlabs")  # providers films can speak with (marketing_video.speak)
FILM_PROVIDER = FILM_PROVIDERS[0]  # the first, for older clients
FILM_ROLES = {
    "narrator": "Brand narrator",
    "example": "Example speaker",
    "agent": "Call agent",
    "customer": "Call customer",
}
# Avatar videos speak with the presenter (any provider), else the narrator.
ROLES = {**FILM_ROLES, "presenter": "Avatar presenter"}
# How each film role is delivered (not tied to any company): the local preview's pace, and the customer's handset line.
ROLE_DELIVERY = {
    "narrator": {"preview_wpm": 170},
    "example": {"preview_wpm": 165},
    "agent": {"preview_wpm": 150},
    "customer": {"preview_wpm": 155, "line": "handset"},
}
PREVIEW_VOICE = "Samantha"   # the Mac system voice used only for explicit local previews
EMOTIONS = ("", "calm", "curious", "excited", "sympathetic", "content", "enthusiastic")
MAX_VOICES = 40
MAX_PREVIEW_BYTES = 3_000_000


class NoBrandVoice(RuntimeError):
    """A film needs a voice for a role the workspace has not chosen."""

    def __init__(self, role: str):
        self.role = role
        label = ROLES.get(role, role).lower()
        super().__init__(f"Choose a {label} in Settings → Brand voices (a Cartesia or ElevenLabs voice), then retry.")


class VoiceRejected(ValueError):
    """The voice cannot be saved; the message says why."""


def rows(db: Session) -> list[BrandVoice]:
    return db.query(BrandVoice).order_by(BrandVoice.position, BrandVoice.id).all()


def voice_out(row: BrandVoice) -> dict:
    return {"id": row.id, "provider": row.provider, "provider_label": PROVIDERS.get(row.provider, row.provider),
            "voice_id": row.voice_id, "name": row.name, "description": row.description, "language": row.language,
            "speed": row.speed, "emotion": row.emotion, "role": row.role, "role_label": ROLES.get(row.role, "")}


def library_out(db: Session) -> dict:
    voices = [voice_out(r) for r in rows(db)]
    return {"voices": voices, "roles": [{"id": k, "label": v} for k, v in ROLES.items()],
            "providers": [{"id": k, "label": v, "connected": _connected(k)} for k, v in PROVIDERS.items()],
            "emotions": list(EMOTIONS), "film_provider": FILM_PROVIDER, "film_providers": list(FILM_PROVIDERS), "max": MAX_VOICES,
            "has_narrator": any(v["role"] == "narrator" for v in voices)}


def _connected(provider: str) -> bool:
    from app.config import settings

    return bool((getattr(settings, f"{provider}_api_key", "") or "").strip())


def _clean(values: dict, *, provider: str) -> dict:
    name = " ".join(str(values.get("name") or "").split())[:60]
    if not name:
        raise VoiceRejected("Give the voice a name.")
    role = str(values.get("role") or "")
    if role and role not in ROLES:
        raise VoiceRejected("Unknown role.")
    if role in FILM_ROLES and provider not in FILM_PROVIDERS:
        names = " or ".join(PROVIDERS[p] for p in FILM_PROVIDERS)
        raise VoiceRejected(f"Films speak with {names}: only such a voice can be the {ROLES[role].lower()}.")
    try:
        speed = round(float(values.get("speed", 1.0)), 2)
    except (TypeError, ValueError):
        speed = 1.0
    if not 0.85 <= speed <= 1.15:
        raise VoiceRejected("Keep the pace between 0.85 and 1.15, so the voice still sounds natural.")
    emotion = str(values.get("emotion") or "")
    if emotion not in EMOTIONS:
        raise VoiceRejected("Unknown tone.")
    language = str(values.get("language") or "en").strip().lower()[:16] or "en"
    return {"name": name, "description": " ".join(str(values.get("description") or "").split())[:300], "language": language,
            "speed": speed, "emotion": emotion, "role": role}


def _pin(db: Session, row: BrandVoice) -> None:
    """One voice per role: pinning a role takes it from the voice that had it."""
    if row.role:
        db.query(BrandVoice).filter(BrandVoice.role == row.role, BrandVoice.id != row.id).update({BrandVoice.role: ""}, synchronize_session=False)


def add(db: Session, values: dict) -> BrandVoice:
    provider = str(values.get("provider") or "")
    voice_id = str(values.get("voice_id") or "").strip()[:120]
    if provider not in PROVIDERS:
        raise VoiceRejected("Unknown voice provider.")
    if not voice_id:
        raise VoiceRejected("Choose a voice from the list.")
    if db.query(BrandVoice).filter(BrandVoice.provider == provider, BrandVoice.voice_id == voice_id).first():
        raise VoiceRejected("This voice is already in your library.")
    if db.query(BrandVoice).count() >= MAX_VOICES:
        raise VoiceRejected(f"Keep at most {MAX_VOICES} voices. Remove one first.")
    position = (db.query(BrandVoice.position).order_by(BrandVoice.position.desc()).limit(1).scalar() or 0) + 1
    now = datetime.utcnow()
    row = BrandVoice(provider=provider, voice_id=voice_id, position=position, created_at=now, updated_at=now, **_clean(values, provider=provider))
    db.add(row)
    db.flush()
    _pin(db, row)
    return row


def update(db: Session, voice_pk: int, values: dict) -> BrandVoice | None:
    row = db.get(BrandVoice, voice_pk)
    if row is None:
        return None
    for key, value in _clean({**voice_out(row), **values}, provider=row.provider).items():
        setattr(row, key, value)
    row.updated_at = datetime.utcnow()
    db.flush()
    _pin(db, row)
    return row


def remove(db: Session, voice_pk: int) -> bool:
    row = db.get(BrandVoice, voice_pk)
    if row is None:
        return False
    db.delete(row)
    return True


# Films ---------------------------------------------------------------------------------------------------------

def _role_row(role: str) -> BrandVoice | None:
    """The voice pinned to `role` in the active workspace (films run outside a request session)."""
    from app import context
    from app.database import SessionLocal

    if context.current() is None:
        return None
    db = SessionLocal()
    try:
        row = db.query(BrandVoice).filter(BrandVoice.role == role).order_by(BrandVoice.id).first()
        if row is not None:
            db.expunge(row)
        return row
    finally:
        db.close()


def film_profile(role: str = "narrator") -> dict:
    """The delivery profile of a film role, from the workspace's library; NoBrandVoice when none is chosen."""
    role = role if role in FILM_ROLES else "narrator"
    row = _role_row(role)
    if row is None or row.provider not in FILM_PROVIDERS or not row.voice_id:
        raise NoBrandVoice(role)
    stamp = int((row.updated_at or row.created_at or datetime.utcnow()).timestamp())
    return {"version": f"brand-voice-{row.id}-{stamp}", "provider": row.provider, "voice_id": row.voice_id, "name": row.name,
            "language": row.language or "en", "speed": float(row.speed or 1.0),
            # No tone = no directed emotion ("confident" is the provider's neutral read; see tts_generation_config).
            "emotion": row.emotion or "confident", "preview_voice": PREVIEW_VOICE, **ROLE_DELIVERY.get(role, ROLE_DELIVERY["narrator"])}


def film_casting() -> dict:
    """Who each film role sounds like (name, description: gender, age, accent; language), for the film's director."""
    out = {}
    for role in FILM_ROLES:
        row = _role_row(role)
        if row is not None and row.provider in FILM_PROVIDERS and row.voice_id:
            out[role] = {"name": getattr(row, "name", "") or "", "description": getattr(row, "description", "") or "",
                         "language": getattr(row, "language", "") or "en", "provider": row.provider}
    return out


def film_profiles() -> dict:
    """Every film role's profile that is chosen (for cache keys)."""
    out = {}
    for role in FILM_ROLES:
        try:
            out[role] = film_profile(role)
        except NoBrandVoice:
            continue
    return out


# Avatar videos -------------------------------------------------------------------------------------------------

def avatar_ref(provider: str, voice_id: str) -> str:
    """How avatar videos name a voice: "cartesia:<id>" and "elevenlabs:<id>" are narrated here; HeyGen ids are plain."""
    return voice_id if provider == "heygen" else f"{provider}:{voice_id}"


def avatar_voices() -> list[dict]:
    """The library as avatar voice choices ({id, name}), the presenter first, then the narrator."""
    from app import context
    from app.database import SessionLocal

    if context.current() is None:
        return []
    db = SessionLocal()
    try:
        order = {"presenter": 0, "narrator": 1}
        found = sorted(rows(db), key=lambda r: (order.get(r.role, 2), r.position, r.id))
        return [{"id": avatar_ref(r.provider, r.voice_id), "name": r.name, "role": r.role} for r in found if r.voice_id]
    finally:
        db.close()


def avatar_default() -> dict:
    voices_ = avatar_voices()
    pick = next((v for v in voices_ if v["role"] in ("presenter", "narrator")), None)
    return {"id": pick["id"], "name": pick["name"]} if pick else {"id": "", "name": ""}


def keep_cloned(provider: str, voice_id: str, name: str, *, role: str = "", description: str = "", language: str = "en") -> None:
    """A voice cloned in Settings → Brand voices joins the library, pinned to `role` when one is chosen. Runs after
    the provider made the clone, so the voice is kept even when the role cannot be pinned (it is then left empty)."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        row = db.query(BrandVoice).filter(BrandVoice.provider == provider, BrandVoice.voice_id == voice_id).first()
        try:
            if row is None:
                add(db, {"provider": provider, "voice_id": voice_id, "name": name, "description": description or "Cloned voice",
                         "language": language, "role": role})
            elif role:
                update(db, row.id, {"role": role})
        except VoiceRejected:
            log.warning("cloned voice kept without its role")
            db.rollback()
            if db.query(BrandVoice).filter(BrandVoice.provider == provider, BrandVoice.voice_id == voice_id).first() is None:
                add(db, {"provider": provider, "voice_id": voice_id, "name": name, "description": description or "Cloned voice", "language": language})
        db.commit()
    finally:
        db.close()


# Provider lists and previews -----------------------------------------------------------------------------------

def provider_voices(provider: str, *, q: str = "", gender: str = "", language: str = "", cursor: str = "") -> dict:
    """One page of a provider's live voice list, with the workspace's key: {items, next_cursor}."""
    if provider == "cartesia":
        from app.clients.cartesia import CartesiaClient

        gender_map = {"female": "feminine", "male": "masculine", "neutral": "gender_neutral"}
        body = CartesiaClient().voices(q=q, gender=gender_map.get(gender, ""), language=language, starting_after=cursor)
        items = [{"voice_id": v["id"], "name": v.get("name") or "Untitled voice",
                  "description": v.get("description") or v.get("tagline") or "", "language": v.get("language") or "",
                  "gender": {"feminine": "female", "masculine": "male", "gender_neutral": "neutral"}.get(v.get("gender") or "", ""),
                  "own": bool(v.get("is_owner")), "has_preview": True} for v in body.get("data") or [] if v.get("id")]
        return {"items": items, "next_cursor": (body.get("next_page") or "") if body.get("has_more") else ""}
    if provider == "elevenlabs":
        from app.clients.elevenlabs import ElevenLabsClient

        body = ElevenLabsClient().voices(search=q, page_token=cursor)
        items = []
        for v in body.get("voices") or []:
            labels = v.get("labels") or {}
            if gender and (labels.get("gender") or "") != gender:
                continue
            items.append({"voice_id": v.get("voice_id") or "", "name": v.get("name") or "Untitled voice",
                          "description": v.get("description") or ", ".join(str(x) for x in (labels.get("age"), labels.get("accent"), labels.get("description")) if x),
                          "language": labels.get("language") or "", "gender": labels.get("gender") or "",
                          "own": (v.get("category") or "") in {"cloned", "generated", "professional"}, "has_preview": bool(v.get("preview_url"))})
        return {"items": [i for i in items if i["voice_id"]], "next_cursor": (body.get("next_page_token") or "") if body.get("has_more") else ""}
    if provider == "heygen":
        from app.services.marketing_avatar import list_voices

        body = list_voices(voice_type="public", language=language or None, gender=gender or None, token=cursor or None)
        needle = q.strip().lower()
        items = [{"voice_id": v["id"], "name": v["name"], "description": "", "language": v.get("language") or "",
                  "gender": (v.get("gender") or "").lower(), "own": False, "has_preview": bool(v.get("preview_audio_url"))}
                 for v in body.get("items") or [] if not needle or needle in v["name"].lower()]
        return {"items": items, "next_cursor": body.get("next_token") or ""}
    raise VoiceRejected("Unknown voice provider.")


SAMPLE_SENTENCE = "Hello. This is how I sound when I tell your customers about something new."


def _heygen_preview_url(voice_id: str) -> str:
    from app.services.marketing_avatar import list_voices

    token = None
    for _ in range(20):  # the public list is paged; previews are looked up in it
        body = list_voices(voice_type="public", token=token)
        for item in body.get("items") or []:
            if item["id"] == voice_id:
                return item.get("preview_audio_url") or ""
        token = body.get("next_token")
        if not token:
            break
    return ""


def _sample(provider: str, voice_id: str) -> tuple[bytes, str]:
    """(audio, content type) of a voice's sample. Cartesia's own sample files need the key (sent only to Cartesia);
    a Cartesia voice without one (most clones) is spoken once by Loop with the workspace's model."""
    from app.clients.http import fetch_public

    if provider == "cartesia":
        from app.clients.cartesia import CartesiaClient
        from app.services.marketing_video import voice_settings

        client = CartesiaClient()
        voice = client.voice(voice_id, preview=True)
        if voice.get("preview_file_url"):
            return client.file(voice["preview_file_url"], max_bytes=MAX_PREVIEW_BYTES)
        model = (voice_settings().cartesia_model or "").strip()
        if not model:
            raise VoiceRejected("This voice has no sample. Choose a Cartesia model in Settings → Connections, and Loop speaks one.")
        language = str(voice.get("language") or "en").split("-")[0] or "en"
        return client.speech(voice_id, SAMPLE_SENTENCE, model_id=model, locale=language), "audio/mpeg"
    if provider == "elevenlabs":
        from app.clients.elevenlabs import ElevenLabsClient

        url = ElevenLabsClient().voice(voice_id).get("preview_url") or ""
    elif provider == "heygen":
        url = _heygen_preview_url(voice_id)
    else:
        raise VoiceRejected("Unknown voice provider.")
    if not url:
        raise VoiceRejected("This voice has no sample to play.")
    response = fetch_public(url, timeout=20, max_bytes=MAX_PREVIEW_BYTES)
    if response.status_code != 200 or response.truncated or not response.content:
        raise VoiceRejected("The voice sample could not be loaded.")
    return response.content, (response.headers.get("content-type") or "")


def preview_file(provider: str, voice_id: str) -> Path:
    """A voice's sample, fetched (or spoken) once and kept in the workspace folder."""
    from app.storage import workspace_path

    if provider not in PROVIDERS or not voice_id or len(voice_id) > 120:
        raise VoiceRejected("Unknown voice.")
    digest = hashlib.sha256(f"{provider}:{voice_id}".encode()).hexdigest()[:32]
    folder = workspace_path("voices", "previews")
    for path in folder.glob(f"{digest}.*") if folder.is_dir() else []:
        return path
    content, content_type = _sample(provider, voice_id)
    kind = content_type.split(";")[0].strip().lower()
    ext = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/wave": ".wav",
           "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/aac": ".aac"}.get(kind)
    if ext is None:
        head = content[:12]
        ext = ".mp3" if head[:3] == b"ID3" or head[:1] == b"\xff" else ".wav" if head[:4] == b"RIFF" else ".ogg" if head[:4] == b"OggS" else ""
    if not ext:
        raise VoiceRejected("The voice sample is not an audio file.")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}{ext}"
    path.write_bytes(content)
    return path


AUDIO_MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".aac": "audio/aac"}
