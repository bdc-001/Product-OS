"""marketing_scan_failures: discovery windows that failed, and the ones waiting for review

A discovery window that failed was retried on every run, before newer windows, at full AI cost. Now
each failure is counted here: failed windows are retried after new windows, and after 3 failed runs
the window gets needs_review and waits for an admin (Marketing → Discovery windows to review → Retry).

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-05 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'marketing_scan_failures',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('marker', sa.String(length=64), nullable=False),
        sa.Column('branch', sa.String(length=128), nullable=False),
        sa.Column('source_sha', sa.String(length=64), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('last_error', sa.Text(), nullable=False),
        sa.Column('needs_review', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'fingerprint', name='uq_marketing_scan_failure_fingerprint'),
    )
    with op.batch_alter_table('marketing_scan_failures', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_marketing_scan_failures_workspace_id'), ['workspace_id'], unique=False)
        batch_op.create_index('ix_marketing_scan_failures_ws_review', ['workspace_id', 'needs_review', 'updated_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('marketing_scan_failures', schema=None) as batch_op:
        batch_op.drop_index('ix_marketing_scan_failures_ws_review')
        batch_op.drop_index(batch_op.f('ix_marketing_scan_failures_workspace_id'))
    op.drop_table('marketing_scan_failures')
