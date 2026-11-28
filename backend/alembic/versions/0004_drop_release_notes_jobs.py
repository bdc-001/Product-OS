"""drop release_notes_jobs (the retired daily release-notes email)

Release notes are produced only by release jobs (Comms: Google Doc, screenshots, approval).
The daily PDF-and-email flow and its table are gone; the table held no rows when retired.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-14 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('release_notes_jobs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_release_notes_jobs_workspace_id'))
        batch_op.drop_index(batch_op.f('ix_release_notes_jobs_commit_sha'))
    op.drop_table('release_notes_jobs')


def downgrade() -> None:
    op.create_table('release_notes_jobs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('branch', sa.String(length=128), nullable=False),
    sa.Column('commit_sha', sa.String(length=64), nullable=False),
    sa.Column('pack_id', sa.Integer(), nullable=False),
    sa.Column('pdf_path', sa.String(length=512), nullable=False),
    sa.Column('emailed_to', sa.String(length=256), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('error', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('workspace_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('release_notes_jobs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_release_notes_jobs_commit_sha'), ['commit_sha'], unique=False)
        batch_op.create_index(batch_op.f('ix_release_notes_jobs_workspace_id'), ['workspace_id'], unique=False)
