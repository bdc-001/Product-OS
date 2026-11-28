"""Sales outreach (AC-4676 phase 4): plans, outcomes, suppressions and "reviewed today"; outreach columns on deals,
tasks and the Sales configuration. Existing manual tasks keep working: a task on another channel than "internal"
becomes an external touch (kind = external), every other one an internal task.

Revision ID: 0056
Revises: 0055
Create Date: 2026-11-24 10:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0056'
down_revision: Union[str, Sequence[str], None] = '0055'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
LIST = sa.text("'[]'")
OBJ = sa.text("'{}'")


def _ws():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False)]


def _user(name: str):
    return sa.Column(name, sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)


def _text(name: str):
    return sa.Column(name, sa.Text(), nullable=False, server_default='')


def _str(name: str, size: int, default: str = ''):
    return sa.Column(name, sa.String(size), nullable=False, server_default=default)


def _bool(name: str):
    return sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false())


def upgrade() -> None:
    op.create_table(
        'sales_plans', *_ws(),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('batch_number', sa.Integer(), nullable=False, server_default='1'),
        _str('status', 12, 'active'), _str('start_date', 10), _str('end_date', 10),
        sa.Column('horizon_days', sa.Integer(), nullable=False, server_default='120'),
        sa.Column('max_touches', sa.Integer(), nullable=False, server_default='24'),
        sa.Column('batch_size', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('assessment_id', sa.Integer(), sa.ForeignKey('sales_assessments.id', ondelete='SET NULL'), nullable=True),
        sa.Column('decision_brief', JSON, nullable=False, server_default=OBJ), _text('reason'),
        sa.Column('omitted', JSON, nullable=False, server_default=LIST),
        sa.Column('settings', JSON, nullable=False, server_default=OBJ),
        _str('model', 120), sa.Column('run_id', sa.Integer(), nullable=True), _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'version', name='uq_sales_plans_version'),
    )
    op.create_index('ix_sales_plans_workspace_id', 'sales_plans', ['workspace_id'])
    op.create_index('ix_sales_plans_deal_id', 'sales_plans', ['deal_id'])
    op.create_index('ix_sales_plans_ws_deal_status', 'sales_plans', ['workspace_id', 'deal_id', 'status'])

    op.create_table(
        'sales_outcomes', *_ws(),
        sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False),
        sa.Column('task_id', sa.Integer(), sa.ForeignKey('sales_tasks.id', ondelete='SET NULL'), nullable=True),
        sa.Column('type', sa.String(14), nullable=False), _text('note'),
        sa.Column('occurred_at', sa.DateTime(), nullable=False), _str('review_date', 10), _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_outcomes_workspace_id', 'sales_outcomes', ['workspace_id'])
    op.create_index('ix_sales_outcomes_deal_id', 'sales_outcomes', ['deal_id'])
    op.create_index('ix_sales_outcomes_ws_deal', 'sales_outcomes', ['workspace_id', 'deal_id', 'occurred_at'])

    op.create_table(
        'sales_suppressions', *_ws(),
        sa.Column('value', sa.String(320), nullable=False), sa.Column('kind', sa.String(8), nullable=False),
        _str('reason', 300), _user('created_by_user_id'), sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'value', name='uq_sales_suppressions_value'),
    )
    op.create_index('ix_sales_suppressions_workspace_id', 'sales_suppressions', ['workspace_id'])

    op.create_table(
        'sales_attention_reviews', *_ws(),
        sa.Column('key', sa.String(64), nullable=False), sa.Column('day', sa.String(10), nullable=False),
        _user('user_id'), sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'key', 'day', name='uq_sales_attention_reviews_key_day'),
    )
    op.create_index('ix_sales_attention_reviews_workspace_id', 'sales_attention_reviews', ['workspace_id'])

    # Plain ADD COLUMN everywhere (a batch rebuild on SQLite would cascade-delete child rows).
    op.add_column('sales_deals', sa.Column('revision', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('sales_deals', _bool('nurture_stopped'))
    op.add_column('sales_deals', _str('review_date', 10))
    op.add_column('sales_deals', _bool('next_batch_requested'))
    op.add_column('sales_deals', sa.Column('plan_settings', JSON, nullable=False, server_default=OBJ))
    op.add_column('sales_config', sa.Column('outreach', JSON, nullable=False, server_default=OBJ))
    op.add_column('sales_config', _bool('global_pause'))
    for column in (sa.Column('plan_id', sa.Integer(), nullable=True), _str('origin', 10, 'person'), _str('kind', 10, 'internal'),
                   _str('sender_role', 20), _str('owner_email', 320), _str('recipient_name', 200), _str('recipient_email', 320),
                   _str('recipient_phone', 40), _str('subject', 300), _text('cta'), _str('purpose', 30), _str('topic_type', 30),
                   _str('content_approach', 10), sa.Column('day', sa.Integer(), nullable=False, server_default='0'),
                   _str('trigger', 12, 'planned'), _text('reason'), _text('conditions'), _text('do_not_send'),
                   _text('dependencies'), _text('branches'), _bool('recipient_confirmed'), _bool('conditions_confirmed'),
                   _bool('dependencies_confirmed'), sa.Column('evidence', JSON, nullable=False, server_default=LIST),
                   sa.Column('attachments', JSON, nullable=False, server_default=LIST),
                   sa.Column('coordination', JSON, nullable=False, server_default=LIST),
                   sa.Column('approval', JSON, nullable=False, server_default=OBJ), _str('hold_reason', 300),
                   _text('reported_text'), sa.Column('reported_at', sa.DateTime(), nullable=True), _bool('batch_review'),
                   _bool('ends_sequence'), sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
                   sa.Column('history', JSON, nullable=False, server_default=LIST)):
        op.add_column('sales_tasks', column)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE sales_tasks ADD CONSTRAINT fk_sales_tasks_plan FOREIGN KEY (plan_id) "
                   "REFERENCES sales_plans (id) ON DELETE SET NULL")
    op.create_index('ix_sales_tasks_ws_plan', 'sales_tasks', ['workspace_id', 'plan_id'])
    op.create_index('ix_sales_tasks_ws_deal_status', 'sales_tasks', ['workspace_id', 'deal_id', 'status'])
    op.execute("UPDATE sales_tasks SET kind = 'external' WHERE channel <> 'internal'")


def downgrade() -> None:
    op.drop_index('ix_sales_tasks_ws_deal_status', table_name='sales_tasks')
    op.drop_index('ix_sales_tasks_ws_plan', table_name='sales_tasks')
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE sales_tasks DROP CONSTRAINT IF EXISTS fk_sales_tasks_plan")
    for name in ('plan_id', 'origin', 'kind', 'sender_role', 'owner_email', 'recipient_name', 'recipient_email', 'recipient_phone',
                 'subject', 'cta', 'purpose', 'topic_type', 'content_approach', 'day', 'trigger', 'reason', 'conditions',
                 'do_not_send', 'dependencies', 'branches', 'recipient_confirmed', 'conditions_confirmed',
                 'dependencies_confirmed', 'evidence', 'attachments', 'coordination', 'approval', 'hold_reason',
                 'reported_text', 'reported_at', 'batch_review', 'ends_sequence', 'version', 'history'):
        op.drop_column('sales_tasks', name)
    for name in ('global_pause', 'outreach'):
        op.drop_column('sales_config', name)
    for name in ('plan_settings', 'next_batch_requested', 'review_date', 'nurture_stopped', 'revision'):
        op.drop_column('sales_deals', name)
    for table in ('sales_attention_reviews', 'sales_suppressions', 'sales_outcomes', 'sales_plans'):
        op.drop_table(table)
