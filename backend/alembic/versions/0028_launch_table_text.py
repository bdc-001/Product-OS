"""marketing_features: the Launches table's own short text and fixed product area

The table shows a plain one-line description, a 2-3 word use case (details behind an info icon) and one
product area from a fixed list (services/launch_text.py). These columns are never synced to the Google
Sheet, which keeps the descriptive summary, description and module. Existing rows are filled in by the
launch-text background run after the deploy.

Revision ID: 0028
Revises: 0027
Create Date: 2026-11-18 18:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0028'
down_revision: Union[str, Sequence[str], None] = '0027'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ("area", sa.String(64), ""),
    ("plain_summary", sa.String(240), ""),
    ("use_case_label", sa.String(48), ""),
    ("use_case_detail", sa.Text(), ""),
    ("table_text_source", sa.String(16), ""),
    ("table_text_areas", sa.String(16), ""),
)


def upgrade() -> None:
    # add_column, not batch_alter_table: a batch rebuild of a parent table cascades deletes on SQLite.
    for name, kind, default in COLUMNS:
        op.add_column("marketing_features", sa.Column(name, kind, nullable=False, server_default=default))
    op.add_column("marketing_features", sa.Column("table_text_revision", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.create_index("ix_marketing_features_ws_area", "marketing_features", ["workspace_id", "area"])


def downgrade() -> None:
    op.drop_index("ix_marketing_features_ws_area", table_name="marketing_features")
    for name in ("table_text_revision", *(c[0] for c in COLUMNS)):
        op.drop_column("marketing_features", name)
