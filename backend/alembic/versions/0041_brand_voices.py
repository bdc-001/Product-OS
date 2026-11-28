"""Brand voices are workspace data (AC-4640 K1): no voice is named in code

- New table `brand_voices`: each workspace's voice library (provider, voice id, name, description, language, pace,
  tone, pinned film role).
- A workspace that chose its own narrator in its Cartesia connection (`marketing_voice_id`, else `voice_id`) keeps
  it as its brand narrator. Those two fields leave the connection (Settings → Brand voices replaces them).

Revision ID: 0041
Revises: 0040
Create Date: 2026-11-20 14:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0041'
down_revision: Union[str, Sequence[str], None] = '0040'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def _load(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    try:
        return json.loads(value or "{}") or {}
    except (TypeError, ValueError):
        return {}


def upgrade() -> None:
    op.create_table(
        'brand_voices',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(24), nullable=False, server_default='cartesia'),
        sa.Column('voice_id', sa.String(120), nullable=False, server_default=''),
        sa.Column('name', sa.String(60), nullable=False, server_default=''),
        sa.Column('description', sa.String(300), nullable=False, server_default=''),
        sa.Column('language', sa.String(16), nullable=False, server_default='en'),
        sa.Column('speed', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('emotion', sa.String(24), nullable=False, server_default=''),
        sa.Column('role', sa.String(24), nullable=False, server_default=''),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_brand_voices_ws_position', 'brand_voices', ['workspace_id', 'position'])

    bind = op.get_bind()
    json_param = "CAST(:value AS jsonb)" if bind.dialect.name == "postgresql" else ":value"
    now = datetime.utcnow()
    for row_id, workspace_id, raw in bind.execute(sa.text(
            "SELECT id, workspace_id, config FROM connections WHERE provider = 'cartesia' AND user_id = 0")).fetchall():
        config = _load(raw)
        narrator = str(config.get("marketing_voice_id") or config.get("voice_id") or "").strip()[:120]
        if narrator:
            bind.execute(sa.text(
                "INSERT INTO brand_voices (workspace_id, provider, voice_id, name, description, language, speed, emotion, role, position, created_at, updated_at) "
                "VALUES (:ws, 'cartesia', :voice_id, 'Narrator', 'The narrator this workspace chose.', 'en', 1.0, '', 'narrator', 1, :at, :at)"),
                {"ws": workspace_id, "voice_id": narrator, "at": now})
        if "voice_id" in config or "marketing_voice_id" in config:
            config.pop("voice_id", None)
            config.pop("marketing_voice_id", None)
            bind.execute(sa.text(f"UPDATE connections SET config = {json_param} WHERE id = :id"), {"value": json.dumps(config), "id": row_id})


def downgrade() -> None:
    op.drop_index('ix_brand_voices_ws_position', table_name='brand_voices')
    op.drop_table('brand_voices')
