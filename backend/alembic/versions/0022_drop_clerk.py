"""Clerk is gone (AC-4587): drop users.clerk_user_id and workspaces.clerk_org_id

Fresh start: sign-in is our own (AUTH_MODE=native), so nothing reads these columns any more.

On SQLite (laptops, tests) the columns stay, unmapped and nullable: SQLite cannot drop a UNIQUE column
without rebuilding the table, and rebuilding `workspaces` would cascade-delete every child row.

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-15 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0022'
down_revision: Union[str, Sequence[str], None] = '0021'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == 'sqlite':
        return
    op.drop_column('users', 'clerk_user_id')  # drops its unique constraint too
    op.drop_column('workspaces', 'clerk_org_id')


def downgrade() -> None:
    if op.get_bind().dialect.name == 'sqlite':
        return
    op.add_column('workspaces', sa.Column('clerk_org_id', sa.String(length=128), nullable=True))
    op.create_unique_constraint('workspaces_clerk_org_id_key', 'workspaces', ['clerk_org_id'])
    op.add_column('users', sa.Column('clerk_user_id', sa.String(length=128), nullable=True))
    op.create_unique_constraint('users_clerk_user_id_key', 'users', ['clerk_user_id'])
