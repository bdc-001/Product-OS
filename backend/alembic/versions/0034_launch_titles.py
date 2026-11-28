"""marketing_features.display_title: a buyer-facing launch title for the Launches table

The table showed the feature's name as discovery wrote it ("Connectivity % and last upload time on campaign cards").
The launch-text run now writes a short marketing title next to the plain summary; the Sheet keeps the feature name.
Existing launches get one on the next run (launch_text.TEXT_VERSION changes the version every row is checked against).

Revision ID: 0034
Revises: 0033
Create Date: 2026-11-19 13:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0034'
down_revision: Union[str, Sequence[str], None] = '0033'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("marketing_features", sa.Column("display_title", sa.String(120), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("marketing_features", "display_title")
