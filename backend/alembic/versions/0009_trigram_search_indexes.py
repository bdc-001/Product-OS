"""trigram (pg_trgm) indexes for substring search

Search uses ILIKE/LIKE '%text%', which a btree index cannot serve. A GIN trigram index can, so search
keeps its behaviour (any part of a word matches) without scanning the table. Every column in one
search's OR gets an index so Postgres can combine them. Postgres only; SQLite is unchanged.

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-15 15:30:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, column): the columns each search ORs over (issues, Cliq, notes, library, competitor feed).
COLUMNS = [
    ("jira_issues", "issue_key"),
    ("jira_issues", "summary"),
    ("jira_issues", "assignee"),
    ("jira_issues", "status"),
    ("cliq_messages", "message"),
    ("daily_notes", "title"),
    ("daily_notes", "body"),
    ("daily_notes", "learning"),
    ("library_documents", "title"),
    ("library_documents", "text"),
    ("competitor_signals", "title"),
    ("competitor_signals", "summary"),
    ("competitor_signals", "competitor_name"),
]


def _name(table: str, column: str) -> str:
    return f"ix_{table}_{column}_trgm"


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # pg_trgm is a trusted extension (Postgres 13+): the database owner can create it.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table, column in COLUMNS:
        op.execute(f'CREATE INDEX IF NOT EXISTS "{_name(table, column)}" ON "{table}" USING gin ("{column}" gin_trgm_ops)')


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, column in COLUMNS:
        op.execute(f'DROP INDEX IF EXISTS "{_name(table, column)}"')
