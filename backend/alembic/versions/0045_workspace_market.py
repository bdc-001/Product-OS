"""The workspace's market (AC-4640 K2/K5): country, languages, currency, phone code and personal ID document

- New `workspaces.market_*` columns (empty = the country's default, services/market.py).
- Workspaces start neutral (their country comes from the browser at sign-up).

Revision ID: 0045
Revises: 0044
Create Date: 2026-11-21 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0045'
down_revision: Union[str, Sequence[str], None] = '0044'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild): on SQLite a rebuilt `workspaces` would cascade-delete its child rows.
    op.add_column("workspaces", sa.Column("market_country", sa.String(2), nullable=False, server_default=""))
    op.add_column("workspaces", sa.Column("market_languages", JSON, nullable=False, server_default=sa.text("'[]'")))
    op.add_column("workspaces", sa.Column("market_currency", sa.String(3), nullable=False, server_default=""))
    op.add_column("workspaces", sa.Column("market_phone_code", sa.String(6), nullable=False, server_default=""))
    op.add_column("workspaces", sa.Column("market_id_document", sa.String(60), nullable=False, server_default=""))


def downgrade() -> None:
    for column in ("market_id_document", "market_phone_code", "market_currency", "market_languages", "market_country"):
        op.drop_column("workspaces", column)
