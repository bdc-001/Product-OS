"""Sales in the daily sync: auto-import switch, and the source of recovered interactions

- sales_config.auto_import: the daily sync imports new deals found in the tracked HubSpot pipeline and stages.
- sales_interactions.external_id: where an interaction came from (e.g. "fireflies:<transcript id>"), so a meeting
  recovered from Fireflies is logged once however often it is read.

Revision ID: 0033
Revises: 0032
Create Date: 2026-11-19 12:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0033'
down_revision: Union[str, Sequence[str], None] = '0032'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sales_config", sa.Column("auto_import", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("sales_interactions", sa.Column("external_id", sa.String(120), nullable=False, server_default=""))
    op.create_index("ix_sales_interactions_ws_external", "sales_interactions", ["workspace_id", "external_id"])


def downgrade() -> None:
    op.drop_index("ix_sales_interactions_ws_external", table_name="sales_interactions")
    op.drop_column("sales_interactions", "external_id")
    op.drop_column("sales_config", "auto_import")
