"""Avatar voices join Brand voices (AC-4640 K1): no voice ID fields on connections

Each workspace keeps the avatar voices it set on its connections, now in its Brand voices library: Cartesia's
`avatar_voice_id`, ElevenLabs' `voice_id` and HeyGen's `voice_id` (with their names). The one avatar videos used by
default (Cartesia, else ElevenLabs, else HeyGen, as before) is pinned as the avatar presenter. The fields leave the
connections.

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-20 18:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# provider → (id field, name field) on that provider's connection, in the order avatar videos picked a default.
FIELDS = {"cartesia": ("avatar_voice_id", "avatar_voice_name"), "elevenlabs": ("voice_id", "voice_name"), "heygen": ("voice_id", "voice_name")}


def _load(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    try:
        return json.loads(value or "{}") or {}
    except (TypeError, ValueError):
        return {}


def upgrade() -> None:
    bind = op.get_bind()
    json_param = "CAST(:value AS jsonb)" if bind.dialect.name == "postgresql" else ":value"
    now = datetime.utcnow()
    found: dict[int, list[tuple[str, str, str]]] = {}
    for row_id, workspace_id, provider, raw in bind.execute(sa.text(
            "SELECT id, workspace_id, provider, config FROM connections WHERE user_id = 0 AND provider IN ('cartesia', 'elevenlabs', 'heygen')")).fetchall():
        config = _load(raw)
        id_field, name_field = FIELDS[provider]
        voice_id = str(config.get(id_field) or "").strip()[:120]
        if voice_id:
            found.setdefault(workspace_id, []).append((provider, voice_id, str(config.get(name_field) or "").strip()[:60]))
        if id_field in config or name_field in config:
            config.pop(id_field, None)
            config.pop(name_field, None)
            bind.execute(sa.text(f"UPDATE connections SET config = {json_param} WHERE id = :id"), {"value": json.dumps(config), "id": row_id})

    order = list(FIELDS)
    for workspace_id, voices in found.items():
        voices.sort(key=lambda v: order.index(v[0]))
        position = bind.execute(sa.text("SELECT COALESCE(MAX(position), 0) FROM brand_voices WHERE workspace_id = :ws"), {"ws": workspace_id}).scalar() or 0
        has_presenter = bool(bind.execute(sa.text("SELECT 1 FROM brand_voices WHERE workspace_id = :ws AND role = 'presenter'"), {"ws": workspace_id}).first())
        for index, (provider, voice_id, name) in enumerate(voices):
            role = "presenter" if index == 0 and not has_presenter else ""
            existing = bind.execute(sa.text("SELECT id FROM brand_voices WHERE workspace_id = :ws AND provider = :p AND voice_id = :v"),
                                    {"ws": workspace_id, "p": provider, "v": voice_id}).scalar()
            if existing:
                if role:
                    bind.execute(sa.text("UPDATE brand_voices SET role = 'presenter' WHERE id = :id"), {"id": existing})
                continue
            position += 1
            bind.execute(sa.text(
                "INSERT INTO brand_voices (workspace_id, provider, voice_id, name, description, language, speed, emotion, role, position, created_at, updated_at) "
                "VALUES (:ws, :p, :v, :name, 'Avatar voice this workspace chose.', 'en', 1.0, '', :role, :position, :at, :at)"),
                {"ws": workspace_id, "p": provider, "v": voice_id, "name": name or "Avatar voice", "role": role, "position": position, "at": now})


def downgrade() -> None:
    pass
