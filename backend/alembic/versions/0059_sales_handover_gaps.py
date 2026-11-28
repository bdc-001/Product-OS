"""Sales: the handover details found in the sentence-by-sentence check (AC-4676). Contact department, mobile, WhatsApp
consent, edited fields and "left the CRM"; WhatsApp consent on people; who last changed a deal or contact; who set a
belief and why; a HubSpot pull's ticket without a deal. New columns with defaults; no data moves (every existing number starts without consent).

Revision ID: 0059
Revises: 0058
Create Date: 2026-11-24 12:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0059'
down_revision: Union[str, Sequence[str], None] = '0058'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
FALSE = sa.false()


def upgrade() -> None:
    op.add_column('sales_contacts', sa.Column('department', sa.String(200), nullable=False, server_default=''))
    op.add_column('sales_contacts', sa.Column('mobile', sa.String(40), nullable=False, server_default=''))
    op.add_column('sales_contacts', sa.Column('whatsapp_consent', sa.Boolean(), nullable=False, server_default=FALSE))
    op.add_column('sales_contacts', sa.Column('edited_fields', JSON, nullable=False, server_default=sa.text("'[]'")))
    op.add_column('sales_contacts', sa.Column('removed_from_crm', sa.Boolean(), nullable=False, server_default=FALSE))
    op.add_column('sales_contacts', sa.Column('updated_by_user_id', sa.Integer(), nullable=True))
    op.add_column('sales_people', sa.Column('whatsapp_consent', sa.Boolean(), nullable=False, server_default=FALSE))
    op.add_column('sales_deals', sa.Column('updated_by_user_id', sa.Integer(), nullable=True))
    op.add_column('sales_beliefs', sa.Column('set_by', sa.String(320), nullable=False, server_default=''))
    op.add_column('sales_beliefs', sa.Column('reason', sa.Text(), nullable=False, server_default=''))
    op.create_index('ix_audit_events_ws_target', 'audit_events', ['workspace_id', 'target', 'created_at'])
    op.create_index('ix_sales_recovery_waiting', 'sales_recovery', ['status', 'next_check_at'])
    # A HubSpot pull's ticket belongs to the workspace, not a deal. sales_issues has no child rows, so the SQLite
    # table copy loses nothing.
    with op.batch_alter_table('sales_issues') as batch:
        batch.alter_column('deal_id', existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM sales_issues WHERE deal_id IS NULL")
    with op.batch_alter_table('sales_issues') as batch:
        batch.alter_column('deal_id', existing_type=sa.Integer(), nullable=False)
    op.drop_index('ix_sales_recovery_waiting', table_name='sales_recovery')
    op.drop_index('ix_audit_events_ws_target', table_name='audit_events')
    for table, column in (('sales_beliefs', 'reason'), ('sales_beliefs', 'set_by'), ('sales_deals', 'updated_by_user_id'),
                          ('sales_people', 'whatsapp_consent'), ('sales_contacts', 'updated_by_user_id'),
                          ('sales_contacts', 'removed_from_crm'), ('sales_contacts', 'edited_fields'),
                          ('sales_contacts', 'whatsapp_consent'), ('sales_contacts', 'mobile'), ('sales_contacts', 'department')):
        with op.batch_alter_table(table) as batch:
            batch.drop_column(column)
