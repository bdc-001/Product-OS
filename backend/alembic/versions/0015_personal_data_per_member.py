"""personal data per member: own Jira, Cliq and SMTP; private boards, briefings, roadmaps and PRDs

- connections.user_id (0 = shared by the workspace). Jira, Cliq and SMTP become personal: existing
  shared rows go to the workspace's first owner, who keeps using them.
- owner_user_id on every personal table (Jira issues and changes, Cliq chats and messages,
  correlations, insights, standups, evaluations, hidden cards, PRDs, roadmaps). Existing rows go to
  the workspace's first owner (PRDs to their creator); rows of a workspace with no members get 0 and
  are visible to nobody.
- Unique keys and hot indexes include the owner, so two members can hold the same ticket or chat.
- user_preferences: a member's own briefing delivery and identity.
- Briefing runs become per member (`briefing-run:u<id>`).

Revision ID: 0015
Revises: 0014
Create Date: 2026-10-16 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PERSONAL = ("jira_issues", "cliq_chats", "cliq_messages", "issue_changes", "correlations", "pm_insights", "standups",
            "evaluations", "hidden_cards", "prds", "roadmaps")
PERSONAL_PROVIDERS = ("jira", "cliq", "smtp")
# (name, table, old columns, new columns)
UNIQUES = [
    ("uq_jira_issue_key", "jira_issues", ["workspace_id", "issue_key"], ["workspace_id", "owner_user_id", "issue_key"]),
    ("uq_cliq_chat", "cliq_chats", ["workspace_id", "chat_id"], ["workspace_id", "owner_user_id", "chat_id"]),
    ("uq_cliq_msg", "cliq_messages", ["workspace_id", "chat_id", "message_id"], ["workspace_id", "owner_user_id", "chat_id", "message_id"]),
    ("uq_hidden_card_key", "hidden_cards", ["workspace_id", "card_key"], ["workspace_id", "owner_user_id", "card_key"]),
]
INDEXES = [
    ("ix_jira_issues_ws_archived_updated", "jira_issues", ["workspace_id", "archived_at", "updated_at"],
     ["workspace_id", "owner_user_id", "archived_at", "updated_at"]),
    ("ix_cliq_messages_ws_timestamp", "cliq_messages", ["workspace_id", "timestamp"], ["workspace_id", "owner_user_id", "timestamp"]),
]


def _first_owner(alias: str) -> str:
    """The workspace's first owner (else its first member), as a correlated subquery."""
    return ("(SELECT m.user_id FROM memberships m WHERE m.workspace_id = " + alias + ".workspace_id "
            "ORDER BY CASE WHEN m.role = 'owner' THEN 0 ELSE 1 END, m.id LIMIT 1)")


def upgrade() -> None:
    bind = op.get_bind()

    for table in PERSONAL:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('owner_user_id', sa.Integer(), nullable=True))
    bind.execute(sa.text("UPDATE prds SET owner_user_id = created_by_user_id WHERE created_by_user_id IS NOT NULL"))
    for table in PERSONAL:
        bind.execute(sa.text(f"UPDATE {table} SET owner_user_id = COALESCE({_first_owner(table)}, 0) WHERE owner_user_id IS NULL"))
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.alter_column('owner_user_id', existing_type=sa.Integer(), nullable=False)
            batch_op.create_index(f'ix_{table}_owner_user_id', ['owner_user_id'], unique=False)
    for name, table, _old, new in UNIQUES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(name, type_='unique')
            batch_op.create_unique_constraint(name, new)
    for name, table, _old, new in INDEXES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(name)
            batch_op.create_index(name, new, unique=False)

    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=False, server_default='0'))
        batch_op.drop_constraint('uq_connection', type_='unique')
        batch_op.create_unique_constraint('uq_connection', ['workspace_id', 'provider', 'name', 'user_id'])
    providers = ", ".join(f"'{p}'" for p in PERSONAL_PROVIDERS)
    bind.execute(sa.text(f"UPDATE connections SET user_id = COALESCE({_first_owner('connections')}, 0) "
                         f"WHERE user_id = 0 AND provider IN ({providers})"))

    op.create_table(
        'user_preferences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('prefs', sa.JSON().with_variant(JSONB(), 'postgresql'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('owner_user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'owner_user_id', name='uq_user_preferences'),
    )
    with op.batch_alter_table('user_preferences', schema=None) as batch_op:
        batch_op.create_index('ix_user_preferences_workspace_id', ['workspace_id'], unique=False)
        batch_op.create_index('ix_user_preferences_owner_user_id', ['owner_user_id'], unique=False)

    # Each member's briefing is their own run kind; past briefings go to whoever started them, else the owner.
    bind.execute(sa.text(
        "UPDATE runs SET kind = 'briefing-run:u' || CAST(COALESCE(created_by_user_id, " + _first_owner("runs") + ") AS VARCHAR) "
        "WHERE kind = 'briefing-run' AND COALESCE(created_by_user_id, " + _first_owner("runs") + ") IS NOT NULL"))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE runs SET kind = 'briefing-run' WHERE kind LIKE 'briefing-run:u%'"))
    with op.batch_alter_table('user_preferences', schema=None) as batch_op:
        batch_op.drop_index('ix_user_preferences_owner_user_id')
        batch_op.drop_index('ix_user_preferences_workspace_id')
    op.drop_table('user_preferences')

    # One connection per (workspace, provider, name) again: keep the oldest.
    bind.execute(sa.text("DELETE FROM connections WHERE id NOT IN "
                         "(SELECT keep FROM (SELECT MIN(id) AS keep FROM connections GROUP BY workspace_id, provider, name) k)"))
    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.drop_constraint('uq_connection', type_='unique')
        batch_op.create_unique_constraint('uq_connection', ['workspace_id', 'provider', 'name'])
        batch_op.drop_column('user_id')

    for name, table, old, _new in INDEXES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(name)
            batch_op.create_index(name, old, unique=False)
    for name, table, old, _new in UNIQUES:
        # Several members may hold the same key: keep the oldest row.
        cols = ", ".join(old)
        bind.execute(sa.text(f"DELETE FROM {table} WHERE id NOT IN (SELECT keep FROM (SELECT MIN(id) AS keep FROM {table} GROUP BY {cols}) k)"))
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(name, type_='unique')
            batch_op.create_unique_constraint(name, old)
    for table in PERSONAL:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(f'ix_{table}_owner_user_id')
            batch_op.drop_column('owner_user_id')
