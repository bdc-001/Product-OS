"""Marketed product names are the workspace's own (AC-4640).

Renames come from Settings → Product profile → Correct product names (`Right name = wrong name, ...`).

Revision ID: 0047
Revises: 0046
Create Date: 2026-11-19 17:00:00.000000
"""
from typing import Sequence, Union

revision: str = '0047'
down_revision: Union[str, Sequence[str], None] = '0046'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No schema change: the rule is each workspace's own setting (new workspaces start neutral)."""


def downgrade() -> None:
    """Nothing to undo."""
