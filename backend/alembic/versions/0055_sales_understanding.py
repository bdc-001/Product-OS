"""Sales deal understanding (AC-4676 phase 3): assessments (versioned per deal), people, beliefs, facts and timeline,
evidence digests and the preparation issue log. New tables only; no data moves.

Revision ID: 0055
Revises: 0054
Create Date: 2026-11-23 18:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0055'
down_revision: Union[str, Sequence[str], None] = '0054'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
LIST = sa.text("'[]'")
OBJ = sa.text("'{}'")


def _ws():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('workspace_id', sa.Integer(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False)]


def _fk(name: str, target: str, ondelete: str, nullable: bool = True):
    return sa.Column(name, sa.Integer(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def _text(name: str):
    return sa.Column(name, sa.Text(), nullable=False, server_default='')


def upgrade() -> None:
    op.create_table(
        'sales_assessments', *_ws(), _fk('deal_id', 'sales_deals.id', 'CASCADE', False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('status', sa.String(12), nullable=False, server_default='draft'),
        sa.Column('stale_reason', sa.String(300), nullable=False, server_default=''),
        sa.Column('evidence_hash', sa.String(64), nullable=False, server_default=''),
        sa.Column('source_ids', JSON, nullable=False, server_default=LIST),
        _text('relationship_state'), _text('decision'), _text('milestone'), _text('thesis'),
        sa.Column('commercials', JSON, nullable=False, server_default=OBJ),
        sa.Column('risks', JSON, nullable=False, server_default=LIST),
        sa.Column('unknowns', JSON, nullable=False, server_default=LIST),
        sa.Column('model', sa.String(120), nullable=False, server_default=''),
        sa.Column('run_id', sa.Integer(), nullable=True),
        sa.Column('coverage', JSON, nullable=False, server_default=OBJ),
        _fk('accepted_by_user_id', 'users.id', 'SET NULL'),
        sa.Column('accepted_at', sa.DateTime(), nullable=True),
        _fk('created_by_user_id', 'users.id', 'SET NULL'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'version', name='uq_sales_assessments_version'),
    )
    op.create_index('ix_sales_assessments_workspace_id', 'sales_assessments', ['workspace_id'])
    op.create_index('ix_sales_assessments_deal_id', 'sales_assessments', ['deal_id'])
    op.create_index('ix_sales_assessments_ws_deal', 'sales_assessments', ['workspace_id', 'deal_id', 'version'])

    op.create_table(
        'sales_people', *_ws(), _fk('deal_id', 'sales_deals.id', 'CASCADE', False),
        sa.Column('person_key', sa.String(320), nullable=False),
        sa.Column('name', sa.String(200), nullable=False, server_default=''),
        sa.Column('email', sa.String(320), nullable=False, server_default=''),
        sa.Column('phone', sa.String(40), nullable=False, server_default=''),
        sa.Column('linkedin', sa.String(500), nullable=False, server_default=''),
        sa.Column('affiliation', sa.String(12), nullable=False, server_default='unknown'),
        sa.Column('role', sa.String(200), nullable=False, server_default=''),
        sa.Column('buying_role', sa.String(20), nullable=False, server_default='unknown'),
        sa.Column('identity', sa.String(16), nullable=False, server_default='unconfirmed'),
        _text('priorities'), _text('concerns'), _text('restrictions'),
        sa.Column('relationship_owner', sa.String(200), nullable=False, server_default=''),
        sa.Column('evidence', JSON, nullable=False, server_default=LIST),
        _fk('contact_id', 'sales_contacts.id', 'SET NULL'),
        sa.Column('origin', sa.String(10), nullable=False, server_default='ai'),
        sa.Column('edited_fields', JSON, nullable=False, server_default=LIST),
        sa.Column('current', sa.Boolean(), nullable=False, server_default=sa.true()),
        _fk('assessment_id', 'sales_assessments.id', 'SET NULL'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'deal_id', 'person_key', name='uq_sales_people_key'),
    )
    op.create_index('ix_sales_people_workspace_id', 'sales_people', ['workspace_id'])
    op.create_index('ix_sales_people_deal_id', 'sales_people', ['deal_id'])
    op.create_index('ix_sales_people_ws_deal', 'sales_people', ['workspace_id', 'deal_id'])

    op.create_table(
        'sales_beliefs', *_ws(), _fk('assessment_id', 'sales_assessments.id', 'CASCADE', False),
        _fk('person_id', 'sales_people.id', 'SET NULL'),
        sa.Column('dimension', sa.String(20), nullable=False),
        sa.Column('state', sa.String(16), nullable=False, server_default='unknown'),
        sa.Column('confidence', sa.String(8), nullable=False, server_default='unknown'),
        _text('missing'), _text('contradiction'), _text('intervention'),
        sa.Column('evidence', JSON, nullable=False, server_default=LIST),
    )
    op.create_index('ix_sales_beliefs_workspace_id', 'sales_beliefs', ['workspace_id'])
    op.create_index('ix_sales_beliefs_assessment_id', 'sales_beliefs', ['assessment_id'])
    op.create_index('ix_sales_beliefs_ws_assessment', 'sales_beliefs', ['workspace_id', 'assessment_id'])

    op.create_table(
        'sales_facts', *_ws(), _fk('assessment_id', 'sales_assessments.id', 'CASCADE', False),
        sa.Column('kind', sa.String(10), nullable=False, server_default='fact'),
        sa.Column('category', sa.String(16), nullable=False, server_default='explicit'),
        _text('text'),
        sa.Column('day', sa.String(10), nullable=False, server_default=''),
        _fk('source_id', 'sales_sources.id', 'SET NULL'),
        _text('quote'),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_index('ix_sales_facts_workspace_id', 'sales_facts', ['workspace_id'])
    op.create_index('ix_sales_facts_assessment_id', 'sales_facts', ['assessment_id'])
    op.create_index('ix_sales_facts_ws_assessment', 'sales_facts', ['workspace_id', 'assessment_id', 'kind'])

    op.create_table(
        'sales_digests', *_ws(), _fk('source_id', 'sales_sources.id', 'CASCADE', False),
        sa.Column('text_hash', sa.String(64), nullable=False),
        sa.Column('passages', JSON, nullable=False, server_default=LIST),
        sa.Column('model', sa.String(120), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workspace_id', 'source_id', 'text_hash', name='uq_sales_digests_source'),
    )
    op.create_index('ix_sales_digests_workspace_id', 'sales_digests', ['workspace_id'])
    op.create_index('ix_sales_digests_source_id', 'sales_digests', ['source_id'])

    op.create_table(
        'sales_issues', *_ws(), _fk('deal_id', 'sales_deals.id', 'CASCADE', False),
        sa.Column('step', sa.String(20), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('ticket', sa.String(16), nullable=False),
        _text('message'),
        sa.Column('category', sa.String(10), nullable=False, server_default='platform'),
        sa.Column('retryable', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('state', sa.String(10), nullable=False, server_default='open'),
        sa.Column('occurrences', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('attempts', JSON, nullable=False, server_default=LIST),
        sa.Column('first_seen', sa.DateTime(), nullable=False),
        sa.Column('last_seen', sa.DateTime(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.UniqueConstraint('workspace_id', 'fingerprint', name='uq_sales_issues_fingerprint'),
    )
    op.create_index('ix_sales_issues_workspace_id', 'sales_issues', ['workspace_id'])
    op.create_index('ix_sales_issues_deal_id', 'sales_issues', ['deal_id'])
    op.create_index('ix_sales_issues_ws_state', 'sales_issues', ['workspace_id', 'state', 'last_seen'])


def downgrade() -> None:
    for table in ('sales_issues', 'sales_digests', 'sales_facts', 'sales_beliefs', 'sales_people', 'sales_assessments'):
        op.drop_table(table)
