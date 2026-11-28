"""internal console: invited owner on workspaces, DB console query log

- workspaces.invited_owner_email: a workspace created from the internal console belongs to this email
  on first visit (nobody else becomes owner by being first).
- db_query_log: every internal DB console query (platform-wide, never pruned).

Revision ID: 0016
Revises: 0015
Create Date: 2026-10-16 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.add_column(sa.Column('invited_owner_email', sa.String(length=320), nullable=False, server_default=''))
    op.create_table(
        'db_query_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('sql', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('row_count', sa.Integer(), nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('db_query_log', schema=None) as batch_op:
        batch_op.create_index('ix_db_query_log_user_id', ['user_id'], unique=False)
        batch_op.create_index('ix_db_query_log_created_at', ['created_at'], unique=False)
        batch_op.create_index('ix_db_query_log_user_created', ['user_id', 'created_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('db_query_log', schema=None) as batch_op:
        batch_op.drop_index('ix_db_query_log_user_created')
        batch_op.drop_index('ix_db_query_log_created_at')
        batch_op.drop_index('ix_db_query_log_user_id')
    op.drop_table('db_query_log')
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.drop_column('invited_owner_email')
