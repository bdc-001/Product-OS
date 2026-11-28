"""Launches point at their product area by id (AC-4640)

- `marketing_features.area_id` references `workspace_launch_areas.id` (ON DELETE SET NULL), filled from the area
  name each launch stored; a launch whose name matches no area (Miscellaneous) keeps no id.
- The `area` text column and its index go; a new index covers (workspace_id, area_id).

Revision ID: 0044
Revises: 0043
Create Date: 2026-11-20 21:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0044'
down_revision: Union[str, Sequence[str], None] = '0043'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild): on SQLite a rebuilt table would lose rows that reference it. SQLite cannot
    # add a constraint to an existing table, so the foreign key is created on Postgres only (the app also clears
    # the link itself when an area is removed, launch_text.save_areas).
    bind = op.get_bind()
    have = {c["name"] for c in sa.inspect(bind).get_columns("marketing_features")}
    if "area_id" not in have:  # a downgrade keeps it (see below)
        op.add_column("marketing_features", sa.Column("area_id", sa.Integer(), nullable=True))
    fks = {fk.get("name") for fk in sa.inspect(bind).get_foreign_keys("marketing_features")}
    if bind.dialect.name == "postgresql" and "fk_marketing_features_area" not in fks:
        op.create_foreign_key("fk_marketing_features_area", "marketing_features", "workspace_launch_areas",
                              ["area_id"], ["id"], ondelete="SET NULL")
    for area_id, workspace_id, name in bind.execute(sa.text("SELECT id, workspace_id, name FROM workspace_launch_areas")).fetchall():
        bind.execute(sa.text("UPDATE marketing_features SET area_id = :id WHERE workspace_id = :ws AND area = :name"),
                     {"id": area_id, "ws": workspace_id, "name": name})
    op.drop_index("ix_marketing_features_ws_area", table_name="marketing_features")
    op.drop_column("marketing_features", "area")  # SQLite 3.35+ drops a column in place
    op.create_index("ix_marketing_features_ws_area", "marketing_features", ["workspace_id", "area_id"])


def downgrade() -> None:
    op.drop_index("ix_marketing_features_ws_area", table_name="marketing_features")
    op.add_column("marketing_features", sa.Column("area", sa.String(64), nullable=False, server_default=""))
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE marketing_features SET area = COALESCE((SELECT name FROM workspace_launch_areas a "
                         "WHERE a.id = marketing_features.area_id), CASE WHEN table_text_source <> '' THEN 'Miscellaneous' ELSE '' END)"))
    op.create_index("ix_marketing_features_ws_area", "marketing_features", ["workspace_id", "area"])
    # area_id stays: SQLite cannot drop a foreign-key column in place, and the older code ignores it.
