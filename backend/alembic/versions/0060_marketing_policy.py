"""What is worth marketing is each workspace's own marketing policy.

The PMM prompt is Loop's general rules plus the workspace's policy (profile `marketing_bar`, `marketing_always`,
`marketing_never`, `launch_rules`; services/marketing_policy.py). New workspaces start neutral.

Revision ID: 0060
Revises: 0059
Create Date: 2026-11-26 12:00:00.000000
"""
from typing import Sequence, Union

revision: str = '0060'
down_revision: Union[str, Sequence[str], None] = '0059'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No schema change: the rule is each workspace's own setting (new workspaces start neutral)."""


def downgrade() -> None:
    """Nothing to undo."""
