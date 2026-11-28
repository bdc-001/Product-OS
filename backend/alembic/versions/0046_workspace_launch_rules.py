"""Launch rules are the workspace's own (AC-4640): which released changes are worth marketing.

The discovery judge reads the workspace's buyers (profile `pm_personas`, `industries`) and its `launch_rules`.

Revision ID: 0046
Revises: 0045
Create Date: 2026-11-19 16:00:00.000000
"""
from typing import Sequence, Union

revision: str = '0046'
down_revision: Union[str, Sequence[str], None] = '0045'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No schema change: the rule is each workspace's own setting (new workspaces start neutral)."""


def downgrade() -> None:
    """Nothing to undo."""
