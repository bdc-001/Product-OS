"""Sales evidence (AC-4676 phase 2): sources per deal with review, recovery status, Fireflies meeting checks,
evidence uploads, deleted-deal markers and provider usage.

Existing interactions become accepted sources: meetings logged by the daily Fireflies and Google Calendar syncs keep
their external id; notes people logged become "note:<interaction id>" sources (the interaction takes that external id
too, so the timeline and the source stay linked).

Revision ID: 0054
Revises: 0053
Create Date: 2026-11-23 12:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0054'
down_revision: Union[str, Sequence[str], None] = '0053'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _base():
    return [
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
    ]


def _deal():
    return sa.Column('deal_id', sa.Integer(), sa.ForeignKey('sales_deals.id', ondelete='CASCADE'), nullable=False)


def _user(name: str):
    return sa.Column(name, sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)


def upgrade() -> None:
    op.create_table(
        'sales_sources', *_base(), _deal(),
        sa.Column('provider', sa.String(20), nullable=False),
        sa.Column('external_id', sa.String(160), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('title', sa.String(300), nullable=False, server_default=''),
        sa.Column('occurred_at', sa.DateTime(), nullable=True),
        sa.Column('ends_at', sa.DateTime(), nullable=True),
        sa.Column('participants', JSON, nullable=False, server_default=sa.text("'[]'")),
        sa.Column('direction', sa.String(10), nullable=False, server_default='unknown'),
        sa.Column('text', sa.Text(), nullable=False, server_default=''),
        sa.Column('text_hash', sa.String(64), nullable=False, server_default=''),
        sa.Column('status', sa.String(10), nullable=False, server_default='pending'),
        sa.Column('match_reason', sa.String(40), nullable=False, server_default=''),
        sa.Column('match_detail', sa.String(300), nullable=False, server_default=''),
        sa.Column('status_reason', sa.String(300), nullable=False, server_default=''),
        _user('decided_by_user_id'),
        sa.Column('decided_at', sa.DateTime(), nullable=True),
        _user('found_by_user_id'),
        sa.Column('url', sa.String(500), nullable=False, server_default=''),
        sa.Column('meta', JSON, nullable=False, server_default=sa.text("'{}'")),
        _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'external_id', name='uq_sales_sources_deal_external'),
    )
    op.create_index('ix_sales_sources_workspace_id', 'sales_sources', ['workspace_id'])
    op.create_index('ix_sales_sources_deal_id', 'sales_sources', ['deal_id'])
    op.create_index('ix_sales_sources_ws_deal_status', 'sales_sources', ['workspace_id', 'deal_id', 'status', 'occurred_at'])
    op.create_index('ix_sales_sources_ws_status', 'sales_sources', ['workspace_id', 'status', 'updated_at'])
    op.create_index('ix_sales_sources_ws_external', 'sales_sources', ['workspace_id', 'external_id'])

    op.create_table(
        'sales_recovery', *_base(), _deal(),
        sa.Column('provider', sa.String(20), nullable=False),
        sa.Column('status', sa.String(10), nullable=False, server_default='done'),
        sa.Column('searched', JSON, nullable=False, server_default=sa.text("'{}'")),
        sa.Column('coverage', JSON, nullable=False, server_default=sa.text("'{}'")),
        sa.Column('error', sa.Text(), nullable=False, server_default=''),
        sa.Column('run_id', sa.Integer(), nullable=True),
        sa.Column('next_check_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'provider', name='uq_sales_recovery_deal_provider'),
    )
    op.create_index('ix_sales_recovery_workspace_id', 'sales_recovery', ['workspace_id'])
    op.create_index('ix_sales_recovery_deal_id', 'sales_recovery', ['deal_id'])

    op.create_table(
        'sales_meeting_checks', *_base(), _deal(),
        sa.Column('meeting_key', sa.String(200), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False, server_default=''),
        sa.Column('status', sa.String(12), nullable=False, server_default='not_found'),
        sa.Column('transcript_id', sa.String(80), nullable=False, server_default=''),
        sa.Column('checked_at', sa.DateTime(), nullable=False),
        sa.Column('next_check_at', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'meeting_key', name='uq_sales_meeting_checks_key'),
    )
    op.create_index('ix_sales_meeting_checks_workspace_id', 'sales_meeting_checks', ['workspace_id'])
    op.create_index('ix_sales_meeting_checks_deal_id', 'sales_meeting_checks', ['deal_id'])

    op.create_table(
        'sales_uploads', *_base(), _deal(),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('file_type', sa.String(10), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('sha256', sa.String(64), nullable=False, server_default=''),
        sa.Column('path', sa.String(500), nullable=False, server_default=''),
        sa.Column('status', sa.String(12), nullable=False, server_default='queued'),
        sa.Column('method', sa.String(20), nullable=False, server_default=''),
        sa.Column('error', sa.Text(), nullable=False, server_default=''),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('occurred_at', sa.DateTime(), nullable=True),
        sa.Column('source_id', sa.Integer(), sa.ForeignKey('sales_sources.id', ondelete='SET NULL'), nullable=True),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        _user('created_by_user_id'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sales_uploads_workspace_id', 'sales_uploads', ['workspace_id'])
    op.create_index('ix_sales_uploads_deal_id', 'sales_uploads', ['deal_id'])
    op.create_index('ix_sales_uploads_ws_deal', 'sales_uploads', ['workspace_id', 'deal_id', 'created_at'])

    op.create_table(
        'sales_deleted_deals', *_base(),
        sa.Column('hubspot_deal_id', sa.String(40), nullable=False),
        sa.Column('name', sa.String(300), nullable=False, server_default=''),
        _user('deleted_by_user_id'),
        sa.Column('deleted_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'hubspot_deal_id', name='uq_sales_deleted_deals_hubspot'),
    )
    op.create_index('ix_sales_deleted_deals_workspace_id', 'sales_deleted_deals', ['workspace_id'])

    op.create_table(
        'sales_provider_usage', *_base(),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(20), nullable=False),
        sa.Column('day', sa.String(10), nullable=False),
        sa.Column('requests', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('blocked_until', sa.DateTime(), nullable=True),
        sa.Column('strikes', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'user_id', 'provider', 'day', name='uq_sales_provider_usage_day'),
    )
    op.create_index('ix_sales_provider_usage_workspace_id', 'sales_provider_usage', ['workspace_id'])

    _move_interactions()


def _move_interactions() -> None:
    """Every existing interaction becomes an accepted source of its deal (people logged notes; the daily syncs logged
    meetings they matched by a contact's email or the company's domain under the rules of the time)."""
    bind = op.get_bind()
    pg = bind.dialect.name == "postgresql"
    empty_list = "CAST('[]' AS jsonb)" if pg else "'[]'"
    empty_obj = "CAST('{}' AS jsonb)" if pg else "'{}'"
    op.execute("UPDATE sales_interactions SET external_id = 'note:' || CAST(id AS VARCHAR(20)) WHERE external_id = ''")
    provider = ("CASE WHEN external_id LIKE 'fireflies:%' THEN 'fireflies' WHEN external_id LIKE 'gcal:%' THEN 'calendar' "
                "ELSE 'note' END")
    kind = "CASE WHEN external_id LIKE 'note:%' THEN 'note' ELSE 'meeting' END"
    reason = "CASE WHEN external_id LIKE 'note:%' THEN 'added' ELSE 'logged_before' END"
    op.execute(
        "INSERT INTO sales_sources (workspace_id, deal_id, provider, external_id, kind, title, occurred_at, participants, "
        "direction, text, text_hash, status, match_reason, match_detail, status_reason, url, meta, created_by_user_id, "
        "found_by_user_id, created_at, updated_at) "
        f"SELECT workspace_id, deal_id, {provider}, external_id, {kind}, '', occurred_at, {empty_list}, 'unknown', text, '', "
        f"'accepted', {reason}, '', '', '', {empty_obj}, created_by_user_id, created_by_user_id, created_at, created_at "
        "FROM sales_interactions WHERE id IN (SELECT MIN(id) FROM sales_interactions "
        "GROUP BY workspace_id, deal_id, external_id)"  # the old syncs could log one meeting twice on a deal
    )


def downgrade() -> None:
    op.drop_table('sales_provider_usage')
    op.drop_table('sales_deleted_deals')
    op.drop_table('sales_uploads')
    op.drop_table('sales_meeting_checks')
    op.drop_table('sales_recovery')
    op.drop_table('sales_sources')
    op.execute("UPDATE sales_interactions SET external_id = '' WHERE external_id LIKE 'note:%'")
