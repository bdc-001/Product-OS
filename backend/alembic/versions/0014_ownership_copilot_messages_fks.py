"""ownership columns, per-user Copilot log, child foreign keys, unique signals

- created_by_user_id on notes, PRDs, prototypes, campaigns, avatar videos, Copilot plans and runs;
  llm_usage.user_id; audit_events.actor_user_id; usage_daily.user_id (0 = background work), part of
  its unique key.
- copilot_messages replaces copilot_threads (one shared JSON row): existing turns are kept as rows
  with no user; the table is dropped.
- Child rows get real foreign keys with ON DELETE CASCADE (orphans are removed first): prototype files
  and messages, codebase modules, standup evaluations, Cliq message correlations.
- Competitor and market signals become unique by content hash (duplicates removed, starred kept).

Revision ID: 0014
Revises: 0013
Create Date: 2026-10-15 19:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OWNED = ("daily_notes", "prds", "prototypes", "marketing_campaigns", "avatar_videos", "copilot_plans", "runs")
# (child table, column, parent table)
CHILDREN = [
    ("prototype_files", "prototype_id", "prototypes"),
    ("prototype_messages", "prototype_id", "prototypes"),
    ("codebase_modules", "snapshot_id", "codebase_snapshots"),
    ("evaluations", "standup_id", "standups"),
    ("correlations", "message_id", "cliq_messages"),
]


def _fk(table: str, column: str) -> str:
    return f"fk_{table}_{column}"


def upgrade() -> None:
    bind = op.get_bind()

    for table in OWNED:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('created_by_user_id', sa.Integer(), nullable=True))
            batch_op.create_index(f'ix_{table}_created_by_user_id', ['created_by_user_id'], unique=False)
    with op.batch_alter_table('llm_usage', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch_op.create_index('ix_llm_usage_user_id', ['user_id'], unique=False)
    with op.batch_alter_table('audit_events', schema=None) as batch_op:
        batch_op.add_column(sa.Column('actor_user_id', sa.Integer(), nullable=True))
    with op.batch_alter_table('usage_daily', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=False, server_default='0'))
        batch_op.drop_constraint('uq_usage_daily', type_='unique')
        batch_op.create_unique_constraint('uq_usage_daily', ['workspace_id', 'day', 'surface', 'model', 'user_id'])

    # Copilot: one row per message instead of one shared JSON list.
    op.create_table(
        'copilot_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('plan_id', sa.Integer(), nullable=False),
        sa.Column('needs_confirm', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('copilot_messages', schema=None) as batch_op:
        batch_op.create_index('ix_copilot_messages_workspace_id', ['workspace_id'], unique=False)
        batch_op.create_index('ix_copilot_messages_ws_user', ['workspace_id', 'user_id', 'id'], unique=False)
    messages = sa.table("copilot_messages", sa.column("workspace_id", sa.Integer), sa.column("user_id", sa.Integer),
                        sa.column("role", sa.String), sa.column("text", sa.Text), sa.column("plan_id", sa.Integer),
                        sa.column("needs_confirm", sa.Boolean), sa.column("created_at", sa.DateTime))
    for workspace_id, turns, updated_at in bind.execute(sa.text("SELECT workspace_id, turns, updated_at FROM copilot_threads")):
        if isinstance(turns, str):
            turns = json.loads(turns or "[]")
        for turn in turns or []:
            if not isinstance(turn, dict):
                continue
            bind.execute(messages.insert().values(
                workspace_id=workspace_id, user_id=None, role=str(turn.get("role") or "user")[:16], text=str(turn.get("text") or ""),
                plan_id=int(turn.get("plan_id") or 0), needs_confirm=bool(turn.get("needs_confirm")), created_at=datetime.utcnow()))
    with op.batch_alter_table('copilot_threads', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_copilot_threads_workspace_id'))
    op.drop_table('copilot_threads')

    # Child foreign keys: remove orphans first, then add the constraint.
    for table, column, parent in CHILDREN:
        op.execute(f'DELETE FROM "{table}" WHERE "{column}" NOT IN (SELECT id FROM "{parent}")')
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.create_foreign_key(_fk(table, column), parent, [column], ['id'], ondelete='CASCADE')
    with op.batch_alter_table('correlations', schema=None) as batch_op:
        batch_op.create_index('ix_correlations_message_id', ['message_id'], unique=False)

    # Signals: one row per item (keep a starred copy, else the oldest).
    op.execute(
        "DELETE FROM competitor_signals WHERE content_hash <> '' AND id NOT IN ("
        "SELECT keep FROM (SELECT MIN(CASE WHEN starred THEN id END) AS starred_id, MIN(id) AS first_id, "
        "COALESCE(MIN(CASE WHEN starred THEN id END), MIN(id)) AS keep FROM competitor_signals WHERE content_hash <> '' "
        "GROUP BY workspace_id, competitor_id, content_hash) AS kept)")
    op.execute(
        "DELETE FROM market_signals WHERE content_hash <> '' AND id NOT IN ("
        "SELECT keep FROM (SELECT COALESCE(MIN(CASE WHEN starred THEN id END), MIN(id)) AS keep FROM market_signals "
        "WHERE content_hash <> '' GROUP BY workspace_id, content_hash) AS kept)")
    op.create_index('uq_competitor_signal_hash', 'competitor_signals', ['workspace_id', 'competitor_id', 'content_hash'], unique=True,
                    postgresql_where=sa.text("content_hash <> ''"), sqlite_where=sa.text("content_hash <> ''"))
    op.create_index('uq_market_signal_hash', 'market_signals', ['workspace_id', 'content_hash'], unique=True,
                    postgresql_where=sa.text("content_hash <> ''"), sqlite_where=sa.text("content_hash <> ''"))


def downgrade() -> None:
    op.drop_index('uq_market_signal_hash', table_name='market_signals')
    op.drop_index('uq_competitor_signal_hash', table_name='competitor_signals')
    with op.batch_alter_table('correlations', schema=None) as batch_op:
        batch_op.drop_index('ix_correlations_message_id')
    for table, column, _parent in reversed(CHILDREN):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(_fk(table, column), type_='foreignkey')
    op.create_table(
        'copilot_threads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('turns', sa.JSON(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('copilot_threads', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_copilot_threads_workspace_id'), ['workspace_id'], unique=False)
    op.drop_table('copilot_messages')
    with op.batch_alter_table('usage_daily', schema=None) as batch_op:
        batch_op.drop_constraint('uq_usage_daily', type_='unique')
        batch_op.create_unique_constraint('uq_usage_daily', ['workspace_id', 'day', 'surface', 'model'])
        batch_op.drop_column('user_id')
    with op.batch_alter_table('audit_events', schema=None) as batch_op:
        batch_op.drop_column('actor_user_id')
    with op.batch_alter_table('llm_usage', schema=None) as batch_op:
        batch_op.drop_index('ix_llm_usage_user_id')
        batch_op.drop_column('user_id')
    for table in reversed(OWNED):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(f'ix_{table}_created_by_user_id')
            batch_op.drop_column('created_by_user_id')
