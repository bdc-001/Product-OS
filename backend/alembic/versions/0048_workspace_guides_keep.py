"""The built-in design and film guides name no brand's colours or fonts (AC-4640).

They point at design-system variables only; a workspace's own guides are its Custom guides.

Revision ID: 0048
Revises: 0047
Create Date: 2026-11-19 18:00:00.000000
"""
from typing import Sequence, Union

revision: str = '0048'
down_revision: Union[str, Sequence[str], None] = '0047'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No schema change: the rule is each workspace's own setting (new workspaces start neutral)."""


def downgrade() -> None:
    """Nothing to undo."""
