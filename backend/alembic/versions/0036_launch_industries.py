"""marketing_features.industries: the Launches table's industries (verticals), never the audience's roles

The table showed the Sheet's audience text, which often names roles or teams ("Operations managers"). The
launch-text run now picks industries from the workspace's list (Settings → Product profile → Industries, else a
general list); [] once written means every industry. The Sheet keeps its own column.

Revision ID: 0036
Revises: 0035
Create Date: 2026-11-19 19:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0036'
down_revision: Union[str, Sequence[str], None] = '0035'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("marketing_features", sa.Column("industries", JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("marketing_features", "industries")
