"""Design system versions (AC-4629): every save of a workspace's design system is a numbered row, so outputs can
record the version they were made with and an admin can restore an earlier one. A workspace that already saved a
design system gets it as version 1.

Revision ID: 0050
Revises: 0049
Create Date: 2026-11-20 14:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0050'
down_revision: Union[str, Sequence[str], None] = '0049'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _load(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    try:
        return json.loads(value or "{}") or {}
    except (TypeError, ValueError):
        return {}


def upgrade() -> None:
    op.create_table(
        "design_system_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("system", JSON, nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="custom"),
        sa.Column("file_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(320), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("workspace_id", "version", name="uq_design_system_version"),
    )
    op.create_index("ix_design_system_versions_workspace_id", "design_system_versions", ["workspace_id"])
    bind = op.get_bind()
    js = "CAST(:profile AS jsonb)" if bind.dialect.name == "postgresql" else ":profile"
    sys_js = "CAST(:system AS jsonb)" if bind.dialect.name == "postgresql" else ":system"
    now = datetime.utcnow()
    for workspace_id, raw in bind.execute(sa.text("SELECT id, profile FROM workspaces")).fetchall():
        profile = _load(raw)
        design = profile.get("collateral_design") if isinstance(profile.get("collateral_design"), dict) else {}
        if not design.get("system"):
            continue
        bind.execute(sa.text("INSERT INTO design_system_versions (workspace_id, version, system, source, file_name, created_by, created_at) "
                             f"VALUES (:ws, 1, {sys_js}, :source, :file, :by, :at)"),
                     {"ws": workspace_id, "system": json.dumps(design["system"]), "source": str(design.get("source") or "custom")[:32],
                      "file": str(design.get("file_name") or "")[:200], "by": str(design.get("updated_by") or "")[:320], "at": now})
        profile["collateral_design"] = {**design, "version": 1}
        bind.execute(sa.text(f"UPDATE workspaces SET profile = {js} WHERE id = :ws"), {"profile": json.dumps(profile), "ws": workspace_id})


def downgrade() -> None:
    op.drop_index("ix_design_system_versions_workspace_id", table_name="design_system_versions")
    op.drop_table("design_system_versions")
