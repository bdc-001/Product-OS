"""Sales section (docs/sales-plan.md): the workspace switch and the Phase 1 tables

`workspaces.sales_enabled` defaults to on; internal staff turn it off. The Sales tables are
workspace-scoped and shared by the team.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-18 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0025'
down_revision: Union[str, Sequence[str], None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _base():
    return [
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
    ]


def upgrade() -> None:
    # A plain ADD COLUMN: a batch rebuild of `workspaces` on SQLite would cascade-delete every child row.
    op.add_column('workspaces', sa.Column('sales_enabled', sa.Boolean(), nullable=False, server_default=sa.true()))

    op.create_table(
        'sales_deals', *_base(),
        sa.Column('name', sa.String(300), nullable=False),
        sa.Column('company', sa.String(300), nullable=False),
        sa.Column('account_key', sa.String(300), nullable=False, server_default=''),
        sa.Column('use_case', sa.String(300), nullable=False, server_default=''),
        sa.Column('stage', sa.String(40), nullable=False, server_default='Discovery'),
        sa.Column('owner_name', sa.String(200), nullable=False, server_default=''),
        sa.Column('owner_email', sa.String(320), nullable=False, server_default=''),
        sa.Column('milestone', sa.Text(), nullable=False, server_default=''),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
        sa.Column('paused', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('hubspot_deal_id', sa.String(40), nullable=True),
        sa.Column('hubspot', JSON, nullable=False, server_default=sa.text("'{}'")),
        sa.Column('created_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'hubspot_deal_id', name='uq_sales_deals_hubspot'),
    )
    op.create_index('ix_sales_deals_workspace_id', 'sales_deals', ['workspace_id'])
    op.create_index('ix_sales_deals_account_key', 'sales_deals', ['account_key'])
    op.create_index('ix_sales_deals_ws_state', 'sales_deals', ['workspace_id', 'archived', 'paused', 'updated_at'])

    op.create_table(
        'sales_contacts', *_base(),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('email', sa.String(320), nullable=False, server_default=''),
        sa.Column('phone', sa.String(40), nullable=False, server_default=''),
        sa.Column('role', sa.String(200), nullable=False, server_default=''),
        sa.Column('linkedin', sa.String(500), nullable=False, server_default=''),
        sa.Column('hubspot_contact_id', sa.String(40), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_contacts_workspace_id', 'sales_contacts', ['workspace_id'])
    op.create_index('ix_sales_contacts_deal_id', 'sales_contacts', ['deal_id'])
    op.create_index('ix_sales_contacts_ws_deal', 'sales_contacts', ['workspace_id', 'deal_id'])

    op.create_table(
        'sales_tasks', *_base(),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('channel', sa.String(20), nullable=False, server_default='internal'),
        sa.Column('due_date', sa.String(10), nullable=False, server_default=''),
        sa.Column('owner_name', sa.String(200), nullable=False, server_default=''),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('body', sa.Text(), nullable=False, server_default=''),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_tasks_workspace_id', 'sales_tasks', ['workspace_id'])
    op.create_index('ix_sales_tasks_deal_id', 'sales_tasks', ['deal_id'])
    op.create_index('ix_sales_tasks_ws_status_due', 'sales_tasks', ['workspace_id', 'status', 'due_date'])

    op.create_table(
        'sales_interactions', *_base(),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False, server_default='note'),
        sa.Column('occurred_at', sa.DateTime(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False, server_default=''),
        sa.Column('created_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_interactions_workspace_id', 'sales_interactions', ['workspace_id'])
    op.create_index('ix_sales_interactions_deal_id', 'sales_interactions', ['deal_id'])
    op.create_index('ix_sales_interactions_ws_deal', 'sales_interactions', ['workspace_id', 'deal_id', 'occurred_at'])

    op.create_table(
        'sales_config', *_base(),
        sa.Column('pipeline_id', sa.String(80), nullable=False, server_default=''),
        sa.Column('pipeline_label', sa.String(200), nullable=False, server_default=''),
        sa.Column('stage_ids', JSON, nullable=False, server_default=sa.text("'[]'")),
        sa.Column('stage_options', JSON, nullable=False, server_default=sa.text("'[]'")),
        sa.Column('pipeline_options', JSON, nullable=False, server_default=sa.text("'[]'")),
        sa.Column('portal_id', sa.String(40), nullable=False, server_default=''),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', name='uq_sales_config_workspace'),
    )
    op.create_index('ix_sales_config_workspace_id', 'sales_config', ['workspace_id'])


def downgrade() -> None:
    for table in ('sales_config', 'sales_interactions', 'sales_tasks', 'sales_contacts', 'sales_deals'):
        op.drop_table(table)
    op.drop_column('workspaces', 'sales_enabled')
