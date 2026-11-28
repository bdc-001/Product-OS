"""marketing_features: stored content status and stage

The Features table is searched, filtered, counted and paginated in the database, so each feature
stores its derived state (services/marketing_state.py). Existing rows have stage = '' and are filled in
on the next list.

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-15 13:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        batch_op.add_column(sa.Column('content_status', sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        batch_op.add_column(sa.Column('stage', sa.String(length=32), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('is_actionable', sa.Boolean(), nullable=False, server_default=sa.text('true')))
        batch_op.add_column(sa.Column('can_start', sa.Boolean(), nullable=False, server_default=sa.text('false')))
        batch_op.add_column(sa.Column('needs_attention', sa.Boolean(), nullable=False, server_default=sa.text('false')))


def downgrade() -> None:
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        for column in ('needs_attention', 'can_start', 'is_actionable', 'stage', 'content_status'):
            batch_op.drop_column(column)
