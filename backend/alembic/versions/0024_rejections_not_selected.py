"""marketing_features: every PMM rejection is "Not selected"

The "Needs evidence" stage is gone (a deferred feature is Not selected, with the PMM's reason), and a
content type waiting on evidence no longer counts as needing attention. Rows whose stored state may
change get stage = '' so `marketing_state.ensure_feature_state` recomputes them on the next list.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-18 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0024'
down_revision: Union[str, Sequence[str], None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE marketing_features SET stage = '' WHERE stage = 'needs_evidence' OR needs_attention")


def downgrade() -> None:
    op.execute("UPDATE marketing_features SET stage = '' WHERE stage = 'not_selected' OR needs_attention")
