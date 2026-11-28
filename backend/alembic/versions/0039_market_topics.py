"""Market watch topics are workspace data (AC-4640): no competitor packs

- New table `market_topics`: each workspace's market topics as plain words (label, core, weight, words,
  core_with, position).

Revision ID: 0039
Revises: 0038
Create Date: 2026-11-19 20:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0039'
down_revision: Union[str, Sequence[str], None] = '0038'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

def upgrade() -> None:
    op.create_table(
        'market_topics',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('label', sa.String(80), nullable=False, server_default=''),
        sa.Column('core', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('weight', sa.Integer(), nullable=False, server_default='20'),
        sa.Column('words', JSON, nullable=False),
        sa.Column('core_with', JSON, nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_market_topics_ws_position', 'market_topics', ['workspace_id', 'position'])


def downgrade() -> None:
    op.drop_index('ix_market_topics_ws_position', table_name='market_topics')
    op.drop_table('market_topics')
