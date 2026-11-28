"""composite (workspace_id, ...) indexes for the hot list and polling queries

Every query on a workspace table filters by workspace_id and then by status, time or a parent id.
Separate single-column indexes don't serve that well once tables grow across many workspaces.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-15 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEXES = [
    ("ix_audit_events_ws_created", "audit_events", ["workspace_id", "created_at"]),
    ("ix_marketing_campaigns_ws_status", "marketing_campaigns", ["workspace_id", "status"]),
    ("ix_marketing_campaigns_ws_feature", "marketing_campaigns", ["workspace_id", "feature_id"]),
    ("ix_jira_issues_ws_archived_updated", "jira_issues", ["workspace_id", "archived_at", "updated_at"]),
    ("ix_cliq_messages_ws_timestamp", "cliq_messages", ["workspace_id", "timestamp"]),
    ("ix_runs_ws_status", "runs", ["workspace_id", "status"]),
    ("ix_runs_ws_created", "runs", ["workspace_id", "created_at"]),
    ("ix_runs_ws_pipeline", "runs", ["workspace_id", "pipeline_id", "id"]),
    ("ix_llm_usage_ws_created", "llm_usage", ["workspace_id", "created_at"]),
    ("ix_competitor_signals_ws_seen", "competitor_signals", ["workspace_id", "seen_at"]),
    ("ix_pricing_snapshots_ws_fetched", "pricing_snapshots", ["workspace_id", "fetched_at"]),
    ("ix_market_signals_ws_seen", "market_signals", ["workspace_id", "seen_at"]),
]


def upgrade() -> None:
    # Plain CREATE INDEX: the tables are small today. On a large production table, create the index
    # CONCURRENTLY by hand first (outside a transaction); `if_not_exists` then skips it here.
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, unique=False, if_not_exists=True)


def downgrade() -> None:
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
