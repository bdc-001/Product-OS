"""Runs keep the raw errors behind a failure (`runs.diagnostics`) for the team's alerts; people see only the polished
message in `runs.error` (app/failures.py).

Revision ID: 0051
Revises: 0050
Create Date: 2026-11-20 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0051'
down_revision: Union[str, Sequence[str], None] = '0050'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild on SQLite).
    op.add_column("runs", sa.Column("diagnostics", JSON, nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column("runs", "diagnostics")
