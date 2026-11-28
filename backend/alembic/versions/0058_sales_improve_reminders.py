"""Sales interaction checks, Improve items and team reminders (AC-4676 phase 6). New tables and the reminder settings
column; no data moves.

Revision ID: 0058
Revises: 0057
Create Date: 2026-11-25 10:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0058'
down_revision: Union[str, Sequence[str], None] = '0057'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
OBJ = sa.text("'{}'")


def _ws():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False)]


def _deal():
    return sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False)


def _str(name: str, size: int, default: str = ''):
    return sa.Column(name, sa.String(size), nullable=False, server_default=default)


def _text(name: str):
    return sa.Column(name, sa.Text(), nullable=False, server_default='')


def upgrade() -> None:
    op.add_column('sales_config', sa.Column('reminders', JSON, nullable=False, server_default=OBJ))

    op.create_table(
        'sales_checks', *_ws(), _deal(), sa.Column('run_id', sa.Integer(), nullable=True), _str('trigger', 10, 'manual'),
        _str('state', 14, 'unchanged'), sa.Column('changes', JSON, nullable=False, server_default=OBJ), _text('summary'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_checks_workspace_id', 'sales_checks', ['workspace_id'])
    op.create_index('ix_sales_checks_deal_id', 'sales_checks', ['deal_id'])
    op.create_index('ix_sales_checks_ws_deal', 'sales_checks', ['workspace_id', 'deal_id', 'created_at'])

    op.create_table(
        'sales_improve_items', *_ws(), _deal(),
        sa.Column('assessment_id', sa.Integer(), sa.ForeignKey('sales_assessments.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'), _str('kind', 14, 'knowledge_gap'), _str('topic', 200),
        _text('customer_concern'), _text('response_observed'), _text('better_approach'), _text('missing_material'),
        _str('suggested_owner', 200), sa.Column('confidence', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('usefulness', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('need_proof', JSON, nullable=False, server_default=OBJ), sa.Column('answer_proof', JSON, nullable=False, server_default=OBJ),
        _str('learning_title', 200), sa.Column('asset_id', sa.Integer(), sa.ForeignKey('sales_assets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_improve_items_workspace_id', 'sales_improve_items', ['workspace_id'])
    op.create_index('ix_sales_improve_items_deal_id', 'sales_improve_items', ['deal_id'])
    op.create_index('ix_sales_improve_items_assessment_id', 'sales_improve_items', ['assessment_id'])
    op.create_index('ix_sales_improve_items_ws_assessment', 'sales_improve_items', ['workspace_id', 'assessment_id'])

    op.create_table(
        'sales_reminders', *_ws(), sa.Column('recipient_key', sa.String(64), nullable=False), _str('recipient_name', 200),
        sa.Column('day', sa.String(10), nullable=False), sa.Column('channel', sa.String(10), nullable=False), _str('status', 10, 'pending'),
        _str('provider_ref', 200), _str('fingerprint', 64), _str('work_signature', 64),
        sa.Column('items', sa.Integer(), nullable=False, server_default='0'), _text('summary'), _text('error'), _str('trigger', 10, 'manual'),
        _text('resolved_note'), sa.Column('resolved_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False), sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'recipient_key', 'day', name='uq_sales_reminders_day'),
    )
    op.create_index('ix_sales_reminders_workspace_id', 'sales_reminders', ['workspace_id'])
    op.create_index('ix_sales_reminders_ws_recipient', 'sales_reminders', ['workspace_id', 'recipient_key', 'created_at'])


def downgrade() -> None:
    for table in ('sales_reminders', 'sales_improve_items', 'sales_checks'):
        op.drop_table(table)
    op.drop_column('sales_config', 'reminders')
