"""marketing_features.sheet_baseline: the Google Sheet sync snapshot moves into the database

The three-way Sheet sync compared each cell with what the app last wrote to the sheet. That snapshot
was a file per workspace (marketing/sheet-baseline.json); a corrupt or unreadable file made the sync
behave like a first sync. Each feature now keeps its own snapshot ({"sheet_id", "values"}), saved in
the same transaction as the merged feature. Existing rows start empty: the next sync is a first sync
(the old file is not imported; the product is not in production yet).

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-05 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sheet_baseline', json_type, nullable=False, server_default=sa.text("'{}'")))


def downgrade() -> None:
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        batch_op.drop_column('sheet_baseline')
