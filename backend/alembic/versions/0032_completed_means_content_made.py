"""marketing_features: "Completed" means Loop made content, not that the Sheet says Completed

A feature was shown as completed when its Google Sheet status said "Completed", even when no run had made anything.
Completed now comes only from a finished run. Rows stored as completed get stage = '' so
`marketing_state.ensure_feature_state` recomputes them on the next list.

Revision ID: 0032
Revises: 0031
Create Date: 2026-11-19 11:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0032'
down_revision: Union[str, Sequence[str], None] = '0031'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE marketing_features SET stage = '' WHERE stage = 'completed'")


def downgrade() -> None:
    op.execute("UPDATE marketing_features SET stage = '' WHERE stage = 'completed'")
