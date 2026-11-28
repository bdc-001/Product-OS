"""Sales product knowledge and content library (AC-4676 phase 5): Drive roots, indexed files and passages (with a
Postgres full-text index, 'simple' configuration so no language is assumed), library folders and assets.

Revision ID: 0057
Revises: 0056
Create Date: 2026-11-24 15:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0057'
down_revision: Union[str, Sequence[str], None] = '0056'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _ws():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False)]


def _user(name: str):
    return sa.Column(name, sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)


def _str(name: str, size: int, default: str = ''):
    return sa.Column(name, sa.String(size), nullable=False, server_default=default)


def _text(name: str):
    return sa.Column(name, sa.Text(), nullable=False, server_default='')


def upgrade() -> None:
    op.create_table(
        'sales_knowledge_roots', *_ws(), sa.Column('drive_id', sa.String(200), nullable=False), _str('name', 300),
        _str('category', 20, 'other'), _str('status', 12, 'new'), _text('error'),
        sa.Column('last_crawl_at', sa.DateTime(), nullable=True), _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'drive_id', name='uq_sales_knowledge_roots_drive'),
    )
    op.create_index('ix_sales_knowledge_roots_workspace_id', 'sales_knowledge_roots', ['workspace_id'])

    op.create_table(
        'sales_knowledge_files', *_ws(),
        sa.Column('root_id', sa.Integer(), sa.ForeignKey('sales_knowledge_roots.id', ondelete='CASCADE'), nullable=False),
        sa.Column('drive_id', sa.String(200), nullable=False), _str('name', 500), _str('folder_path', 1000), _str('mime_type', 120),
        _str('url', 500), sa.Column('size', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('modified_at', sa.DateTime(), nullable=True), _str('version', 120), _str('indexed_version', 120),
        _str('category', 20, 'other'), _str('status', 12, 'pending'), _text('error'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('chunks', sa.Integer(), nullable=False, server_default='0'), _str('seen_crawl', 40),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'drive_id', name='uq_sales_knowledge_files_drive'),
    )
    op.create_index('ix_sales_knowledge_files_workspace_id', 'sales_knowledge_files', ['workspace_id'])
    op.create_index('ix_sales_knowledge_files_root_id', 'sales_knowledge_files', ['root_id'])
    op.create_index('ix_sales_knowledge_files_ws_status', 'sales_knowledge_files', ['workspace_id', 'status'])

    op.create_table(
        'sales_knowledge_chunks', *_ws(),
        sa.Column('file_id', sa.Integer(), sa.ForeignKey('sales_knowledge_files.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False, server_default='0'), _str('locator', 200), _text('body'),
    )
    op.create_index('ix_sales_knowledge_chunks_workspace_id', 'sales_knowledge_chunks', ['workspace_id'])
    op.create_index('ix_sales_knowledge_chunks_file_id', 'sales_knowledge_chunks', ['file_id'])
    op.create_index('ix_sales_knowledge_chunks_ws_file', 'sales_knowledge_chunks', ['workspace_id', 'file_id', 'ordinal'])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE sales_knowledge_chunks ADD COLUMN body_tsv tsvector "
                   "GENERATED ALWAYS AS (to_tsvector('simple', body)) STORED")
        op.execute("CREATE INDEX ix_sales_knowledge_chunks_tsv ON sales_knowledge_chunks USING GIN (body_tsv)")

    op.create_table(
        'sales_folders', *_ws(),
        sa.Column('parent_id', sa.Integer(), sa.ForeignKey('sales_folders.id', ondelete='CASCADE'), nullable=True),
        sa.Column('name', sa.String(200), nullable=False), _str('kind', 10, 'custom'),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='SET NULL'), nullable=True),
        _user('created_by_user_id'), sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_folders_workspace_id', 'sales_folders', ['workspace_id'])
    op.create_index('ix_sales_folders_deal_id', 'sales_folders', ['deal_id'])
    op.create_index('ix_sales_folders_ws_parent', 'sales_folders', ['workspace_id', 'parent_id'])
    op.create_index('uq_sales_folders_shared', 'sales_folders', ['workspace_id'], unique=True,
                    postgresql_where=sa.text("kind = 'shared'"), sqlite_where=sa.text("kind = 'shared'"))
    op.create_index('uq_sales_folders_deal', 'sales_folders', ['workspace_id', 'deal_id'], unique=True,
                    postgresql_where=sa.text("kind = 'deal' AND deal_id IS NOT NULL"),
                    sqlite_where=sa.text("kind = 'deal' AND deal_id IS NOT NULL"))

    op.create_table(
        'sales_assets', *_ws(),
        sa.Column('folder_id', sa.Integer(), sa.ForeignKey('sales_folders.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='SET NULL'), nullable=True),
        sa.Column('title', sa.String(300), nullable=False), _text('description'), sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('file_type', sa.String(10), nullable=False), sa.Column('size', sa.BigInteger(), nullable=False, server_default='0'),
        _str('sha256', 64), _str('path', 500), _str('source', 10, 'upload'), sa.Column('origin_ref', sa.String(120), nullable=True),
        _str('status', 10, 'draft'), _str('sharing', 10, 'internal'), _str('review_date', 10),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'), _user('approved_by_user_id'),
        sa.Column('approved_at', sa.DateTime(), nullable=True), _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False), sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'origin_ref', name='uq_sales_assets_origin'),
    )
    op.create_index('ix_sales_assets_workspace_id', 'sales_assets', ['workspace_id'])
    op.create_index('ix_sales_assets_folder_id', 'sales_assets', ['folder_id'])
    op.create_index('ix_sales_assets_ws_folder', 'sales_assets', ['workspace_id', 'folder_id', 'updated_at'])


def downgrade() -> None:
    for table in ('sales_assets', 'sales_folders', 'sales_knowledge_chunks', 'sales_knowledge_files', 'sales_knowledge_roots'):
        op.drop_table(table)
