"""workspace_roles: a workspace's own roles, with a level per section module

Built-in roles (owner, admin, sales, marketing, product, member) live in code (app/access.py). Members hold a
custom role as memberships.role = "custom:<id>", which fits the existing String(16) column. Existing members
keep "member", which grants exactly what members had before.

Revision ID: 0029
Revises: 0028
Create Date: 2026-11-18 20:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0029'
down_revision: Union[str, Sequence[str], None] = '0028'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "workspace_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("description", sa.String(300), nullable=False, server_default=""),
        sa.Column("access", JSON, nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name", name="uq_workspace_role_name"),
    )
    op.create_index("ix_workspace_roles_workspace_id", "workspace_roles", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_workspace_roles_workspace_id", table_name="workspace_roles")
    op.drop_table("workspace_roles")
