"""Settings → Brand voices (AC-4640 K1): the workspace's voice library, picked from each provider's live list.

Reading is open to the workspace; changes need `brand.manage` (owners, admins and Launches managers). Provider lists
and samples use the workspace's own keys; the sample is fetched by the server and served from the workspace folder.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import Principal, current_principal
from app.connections import store
from app.database import get_db
from app.errors import error_detail
from app.permissions import P, allowed, require
from app.services import brand_voices as voices

router = APIRouter(prefix="/brand-voices", tags=["brand-voices"])


class VoiceBody(BaseModel):
    provider: str = Field("", max_length=24)
    voice_id: str = Field("", max_length=120)
    name: str = Field("", max_length=60)
    description: str = Field("", max_length=300)
    language: str = Field("en", max_length=16)
    speed: float = 1.0
    emotion: str = Field("", max_length=24)
    role: str = Field("", max_length=24)


class VoicePatch(BaseModel):
    name: str | None = Field(None, max_length=60)
    description: str | None = Field(None, max_length=300)
    language: str | None = Field(None, max_length=16)
    speed: float | None = None
    emotion: str | None = Field(None, max_length=24)
    role: str | None = Field(None, max_length=24)


def _out(db: Session, principal: Principal) -> dict:
    return {**voices.library_out(db), "can_edit": allowed(principal.role, P.BRAND)}


@router.get("")
def library(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _out(db, principal)


@router.post("", status_code=201)
def add_voice(body: VoiceBody, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    try:
        row = voices.add(db, body.model_dump())
    except voices.VoiceRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    store.audit(db, "brand_voice.added", principal.workspace_slug, {"name": row.name, "role": row.role}, principal.email)
    db.commit()
    return _out(db, principal)


@router.patch("/{voice_pk}")
def edit_voice(voice_pk: int, body: VoicePatch, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    try:
        row = voices.update(db, voice_pk, body.model_dump(exclude_none=True))
    except voices.VoiceRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    if row is None:
        raise HTTPException(404, "Voice not found.")
    store.audit(db, "brand_voice.saved", principal.workspace_slug, {"name": row.name, "role": row.role}, principal.email)
    db.commit()
    return _out(db, principal)


@router.delete("/{voice_pk}")
def delete_voice(voice_pk: int, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    if not voices.remove(db, voice_pk):
        raise HTTPException(404, "Voice not found.")
    store.audit(db, "brand_voice.removed", principal.workspace_slug, {"id": voice_pk}, principal.email)
    db.commit()
    return _out(db, principal)


def _provider_error(exc: Exception) -> HTTPException:
    status = getattr(exc, "status", 0)
    if status == 401 or getattr(exc, "code", "") == "not_configured":
        return HTTPException(409, error_detail(exc, 300))
    return HTTPException(502, "The voice list could not be loaded: " + error_detail(exc, 300))


@router.get("/providers/{provider}/voices")
async def provider_voices(provider: str, q: str = Query("", max_length=80), gender: str = Query("", max_length=16),
                          language: str = Query("", max_length=16), cursor: str = Query("", max_length=200),
                          _: Principal = Depends(require(P.BRAND))):
    """One page of the provider's live voice list (the workspace's key)."""
    if provider not in voices.PROVIDERS:
        raise HTTPException(404, "Unknown voice provider.")
    try:
        return await run_in_threadpool(voices.provider_voices, provider, q=q.strip(), gender=gender, language=language, cursor=cursor)
    except voices.VoiceRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc


@router.get("/providers/{provider}/voices/{voice_id}/sample")
async def voice_sample(provider: str, voice_id: str, _: Principal = Depends(current_principal)):
    """The provider's sample of a voice (fetched once by the server, kept in the workspace folder)."""
    try:
        path = await run_in_threadpool(voices.preview_file, provider, voice_id)
    except voices.VoiceRejected as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    return FileResponse(path, media_type=voices.AUDIO_MIME.get(path.suffix, "application/octet-stream"),
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'",
                                 "Cache-Control": "private, max-age=86400"})


# Pronunciation (AC-4640 K6): word → how to say it; Loop builds the provider's dictionary itself.

class PronunciationItem(BaseModel):
    text: str = Field("", max_length=120)
    pronunciation: str = Field("", max_length=400)
    case_sensitive: bool = False
    reason: str = Field("", max_length=200)


class PronunciationBody(BaseModel):
    items: list[PronunciationItem] = Field(default_factory=list, max_length=400)


@router.get("/pronunciation")
def pronunciation_view(_: Principal = Depends(current_principal)):
    from app.services import pronunciation

    return pronunciation.view()


@router.put("/pronunciation")
async def pronunciation_save(body: PronunciationBody, principal: Principal = Depends(require(P.BRAND)), db: Session = Depends(get_db)):
    from app.services import pronunciation

    try:
        out = await run_in_threadpool(pronunciation.save, db, [i.model_dump() for i in body.items], actor=principal.email)
    except pronunciation.PronunciationRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    return out


@router.get("/pronunciation/sample")
async def pronunciation_sample(text: str = Query(..., min_length=1, max_length=60), _: Principal = Depends(require(P.BRAND))):
    """The brand narrator saying the word with the workspace's dictionary."""
    from app.services import pronunciation

    try:
        path = await run_in_threadpool(pronunciation.preview_file, text)
    except (pronunciation.PronunciationRejected, voices.NoBrandVoice) as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise _provider_error(exc) from exc
    return FileResponse(path, media_type="audio/mpeg", headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'"})


# Cloning (AC-4640 K1): a voice cloned from a recording joins the library here (never on another page).

CLONE_LANGUAGES = ("en", "es", "fr", "de", "it", "pt", "nl", "pl", "sv", "tr", "ru", "ar", "hi", "bn", "ta", "te", "mr", "gu", "kn", "ml",
                   "ja", "ko", "zh", "id", "ms", "th", "vi", "tl")


def _clone_role(role: str) -> str:
    if role and role not in voices.ROLES:
        raise HTTPException(422, "Unknown role.")
    return role


@router.post("/clone/cartesia", status_code=201)
async def clone_cartesia(
    name: str = Form(..., max_length=60),
    description: str = Form(default="", max_length=300),
    language: str = Form(default="en", max_length=8),
    role: str = Form(default="", max_length=24),
    sample: UploadFile = File(...),
    principal: Principal = Depends(require(P.BRAND)),
    db: Session = Depends(get_db),
):
    """Clone a Cartesia voice from one recording (at least 8 seconds of clean speech)."""
    from app.clients.cartesia import CartesiaError
    from app.services import marketing_avatar as avatar

    if language not in CLONE_LANGUAGES:
        raise HTTPException(422, "Choose the language of the recording from the list.")
    data = await sample.read(avatar.MAX_SAMPLE_BYTES + 1)
    if len(data) > avatar.MAX_SAMPLE_BYTES:
        raise HTTPException(413, "The recording must be under 25 MB.")
    try:
        made = await run_in_threadpool(avatar.clone_cartesia_voice, name, sample.filename or "sample.wav", data,
                                       language=language, role=_clone_role(role), description=description.strip())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except CartesiaError as exc:
        raise _provider_error(exc) from exc
    store.audit(db, "brand_voice.cloned", principal.workspace_slug, {"provider": "cartesia", "name": made["name"], "role": role}, principal.email)
    db.commit()
    return {**_out(db, principal), "cloned": {"name": made["name"], "accent_error": made.get("accent_error", "")}}


@router.post("/clone/elevenlabs", status_code=201)
async def clone_elevenlabs(
    name: str = Form(..., max_length=60),
    description: str = Form(default="", max_length=300),
    role: str = Form(default="", max_length=24),
    remove_background_noise: bool = Form(default=False),
    samples: list[UploadFile] = File(...),
    principal: Principal = Depends(require(P.BRAND)),
    db: Session = Depends(get_db),
):
    """Clone an ElevenLabs voice from up to 5 recordings of one speaker."""
    from app.clients.elevenlabs import ElevenLabsError
    from app.services import marketing_avatar as avatar

    if role in voices.FILM_ROLES:
        raise HTTPException(422, "Films speak with Cartesia: an ElevenLabs voice can be the avatar presenter or have no role.")
    items = []
    for upload in samples[:5]:
        data = await upload.read(avatar.MAX_SAMPLE_BYTES + 1)
        if len(data) > avatar.MAX_SAMPLE_BYTES:
            raise HTTPException(413, "Each recording must be under 25 MB.")
        items.append((upload.filename or "sample.mp3", data))
    try:
        made = await run_in_threadpool(avatar.clone_elevenlabs_voice, name, items, remove_background_noise=remove_background_noise,
                                       role=_clone_role(role), description=description.strip())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ElevenLabsError as exc:
        raise _provider_error(exc) from exc
    store.audit(db, "brand_voice.cloned", principal.workspace_slug, {"provider": "elevenlabs", "name": made["name"], "role": role}, principal.email)
    db.commit()
    return {**_out(db, principal), "cloned": {"name": made["name"], "requires_verification": made.get("requires_verification", False)}}
