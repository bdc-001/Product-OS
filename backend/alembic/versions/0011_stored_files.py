"""stored_files: one row per generated file that reached Google Drive

Written next to the owners' JSON records (services/stored_files.py) so storage cleanup reads only due
files and each workspace's storage use can be summed. Filled on the first cleanup run (reconcile).

Revision ID: 0011
Revises: 0010
Create Date: 2026-10-15 16:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'stored_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('owner_type', sa.String(length=24), nullable=False),
        sa.Column('owner_ref', sa.String(length=200), nullable=False),
        sa.Column('name', sa.String(length=512), nullable=False),
        sa.Column('path', sa.String(length=1024), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('drive_file_id', sa.String(length=160), nullable=False),
        sa.Column('drive_url', sa.String(length=1024), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(), nullable=True),
        sa.Column('local_deleted_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'owner_type', 'owner_ref', 'name', name='uq_stored_file'),
    )
    with op.batch_alter_table('stored_files', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_stored_files_workspace_id'), ['workspace_id'], unique=False)
        batch_op.create_index('ix_stored_files_ws_due', ['workspace_id', 'local_deleted_at', 'uploaded_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('stored_files', schema=None) as batch_op:
        batch_op.drop_index('ix_stored_files_ws_due')
        batch_op.drop_index(batch_op.f('ix_stored_files_workspace_id'))
    op.drop_table('stored_files')
