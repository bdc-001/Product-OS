"""release batches: release_jobs.source and release_jobs.commits

Some products' changes now merge straight into the default branch, so release notes are
written from a daily batch of those commits instead of from release/<date> branch merges.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-14 17:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('release_jobs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source', sa.String(length=16), nullable=False, server_default='branch'))
        batch_op.add_column(sa.Column('commits', sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    with op.batch_alter_table('release_jobs', schema=None) as batch_op:
        batch_op.drop_column('commits')
        batch_op.drop_column('source')
