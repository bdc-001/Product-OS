"""Product areas are rows (AC-4640): workspace_launch_areas

- New table `workspace_launch_areas` (name, covers, position, source: seed / generated / person).
- Each workspace's profile `launch_areas` list becomes rows, in order; `launch_areas_source` becomes each row's
  source. Both profile keys are removed.
- The area version stored on each launch (`marketing_features.table_text_areas`) is moved to the new version of
  the same list, so the move itself never makes the agent rewrite a launch's table text.

Revision ID: 0040
Revises: 0039
Create Date: 2026-11-20 10:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0040'
down_revision: Union[str, Sequence[str], None] = '0039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_param(bind) -> str:
    return "CAST(:value AS jsonb)" if bind.dialect.name == "postgresql" else ":value"


def _old_version(area_list: list[dict], industries: list[str], text_version: int) -> str:
    """launch_text.areas_version as it was before this revision (areas by name and covers)."""
    import hashlib

    return hashlib.sha256(json.dumps({"areas": area_list, "text": text_version, "industries": industries}, sort_keys=True).encode()).hexdigest()[:16]


def upgrade() -> None:
    op.create_table(
        'workspace_launch_areas',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(40), nullable=False, server_default=''),
        sa.Column('covers', sa.String(400), nullable=False, server_default=''),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('source', sa.String(16), nullable=False, server_default='person'),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_launch_areas_ws_position', 'workspace_launch_areas', ['workspace_id', 'position'])

    from app.services.launch_text import FALLBACK, TEXT_VERSION, _clean_areas, areas_version, industry_list

    bind = op.get_bind()
    now = datetime.utcnow()
    for workspace_id, raw in bind.execute(sa.text("SELECT id, profile FROM workspaces")).fetchall():
        profile = raw if isinstance(raw, dict) else json.loads(raw or "{}") if isinstance(raw, str) else {}
        if "launch_areas" not in profile and "launch_areas_source" not in profile:
            continue
        rows = _clean_areas(profile.get("launch_areas"))
        source = str(profile.get("launch_areas_source") or "")
        source = source if source in ("seed", "generated") else "person"
        new_list = []
        for position, row in enumerate(rows, start=1):
            area_id = bind.execute(sa.text(
                "INSERT INTO workspace_launch_areas (workspace_id, name, covers, position, source, updated_at) "
                "VALUES (:ws, :name, :covers, :position, :source, :at) RETURNING id"),
                {"ws": workspace_id, "name": row["name"], "covers": row["covers"], "position": position, "source": source, "at": now}).scalar()
            new_list.append({"id": area_id, "name": row["name"], "covers": row["covers"]})
        if rows:
            industries = industry_list(profile)
            old = _old_version(rows + [dict(FALLBACK)], industries, TEXT_VERSION)
            new = areas_version(new_list + [dict(FALLBACK)], industries)
            bind.execute(sa.text("UPDATE marketing_features SET table_text_areas = :new WHERE workspace_id = :ws AND table_text_areas = :old"),
                         {"new": new, "old": old, "ws": workspace_id})
        profile.pop("launch_areas", None)
        profile.pop("launch_areas_source", None)
        bind.execute(sa.text(f"UPDATE workspaces SET profile = {_json_param(bind)} WHERE id = :ws"),
                     {"value": json.dumps(profile), "ws": workspace_id})


def downgrade() -> None:
    op.drop_index('ix_launch_areas_ws_position', table_name='workspace_launch_areas')
    op.drop_table('workspace_launch_areas')
