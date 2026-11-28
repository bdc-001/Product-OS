"""workspaces.marketing_only: marketing-only mode, switched by internal staff

A workspace in marketing-only mode hides the product-management modules (briefing, Jira, Cliq,
Codebase page, Prototypes, PRDs, Roadmap, Copilot, Avatar videos, People) and their API answers 404.
Off for every existing workspace. Nothing is deleted, so turning it off brings the modules back.

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-08 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A plain ADD COLUMN (never a batch table rebuild): on SQLite a rebuild of `workspaces` would cascade
    # through every child table's ON DELETE CASCADE foreign key.
    op.add_column('workspaces', sa.Column('marketing_only', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.drop_column('marketing_only')
