"""Brand files are workspace data (AC-4640): track logos and example pages; move pack content into its workspace

- New table `brand_files`: each workspace's logos, example pages and film references (kind, name, path, size,
  mime, position, uploader, time).
- Logos already uploaded into a workspace's `brand/` folder are tracked.

Revision ID: 0038
Revises: 0037
Create Date: 2026-11-19 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0038'
down_revision: Union[str, Sequence[str], None] = '0037'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'brand_files',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(32), nullable=False),
        sa.Column('name', sa.String(200), nullable=False, server_default=''),
        sa.Column('path', sa.String(500), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('mime', sa.String(80), nullable=False, server_default=''),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('uploaded_by_user_id', sa.Integer(), nullable=True),
        sa.Column('uploaded_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_brand_files_ws_kind', 'brand_files', ['workspace_id', 'kind', 'position'])

    from app.services.workspace_assets import register_uploaded_logos
    from app.storage import workspaces_root

    bind = op.get_bind()
    for (workspace_id,) in bind.execute(sa.text("SELECT id FROM workspaces")).fetchall():
        register_uploaded_logos(bind, workspace_id, workspaces_root() / f"ws-{workspace_id}")


def downgrade() -> None:
    op.drop_index('ix_brand_files_ws_kind', table_name='brand_files')
    op.drop_table('brand_files')
