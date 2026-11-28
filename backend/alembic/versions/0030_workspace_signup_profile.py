"""The "About you" answers from self-serve sign-up (AC-4622): workspaces.signup_profile

Revision ID: 0030
Revises: 0029
Create Date: 2026-11-19 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0030'
down_revision: Union[str, Sequence[str], None] = '0029'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # A plain ADD COLUMN: a batch rebuild of `workspaces` on SQLite would cascade-delete every child row.
    op.add_column('workspaces', sa.Column('signup_profile', JSON, nullable=False, server_default=sa.text("'{}'")))


def downgrade() -> None:
    op.drop_column('workspaces', 'signup_profile')
