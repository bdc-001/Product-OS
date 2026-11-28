"""JSON columns become JSONB on Postgres

JSONB is stored parsed: smaller, faster to read and indexable (GIN). It does not keep key order (run
steps carry their own `seq`), and it rejects NUL characters, which are stripped while converting and,
from now on, on every write (tenancy._clean_strings). SQLite keeps plain JSON.

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-15 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    ('audit_events', 'detail'),
    ('avatar_videos', 'options'),
    ('avatar_videos', 'result'),
    ('avatar_videos', 'assets'),
    ('cliq_chats', 'raw'),
    ('cliq_messages', 'relevance_reasons'),
    ('cliq_messages', 'ticket_keys'),
    ('codebase_asks', 'citations'),
    ('codebase_modules', 'doc_paths'),
    ('codebase_modules', 'capabilities'),
    ('codebase_snapshots', 'recent_commits'),
    ('codebase_snapshots', 'live_commits'),
    ('codebase_snapshots', 'live_files'),
    ('competitors', 'aliases'),
    ('connections', 'config'),
    ('connections', 'secret_hints'),
    ('copilot_audit', 'plan_json'),
    ('copilot_audit', 'results_json'),
    ('copilot_plans', 'context_json'),
    ('copilot_plans', 'ticket_keys'),
    ('copilot_plans', 'people'),
    ('copilot_plans', 'image_ids'),
    ('copilot_plans', 'actions'),
    ('copilot_plans', 'questions'),
    ('copilot_plans', 'epics'),
    ('copilot_plans', 'citations'),
    ('copilot_plans', 'results'),
    ('copilot_plans', 'fingerprint'),
    ('copilot_threads', 'turns'),
    ('daily_notes', 'blocks'),
    ('daily_notes', 'tags'),
    ('evaluations', 'notes'),
    ('jira_issues', 'comments_json'),
    ('jira_issues', 'changelog_json'),
    ('jira_issues', 'extra_json'),
    ('library_documents', 'pages'),
    ('library_documents', 'tags'),
    ('marketing_campaigns', 'feature_snapshot'),
    ('marketing_campaigns', 'content'),
    ('marketing_campaigns', 'assets'),
    ('marketing_features', 'evidence'),
    ('marketing_features', 'decision'),
    ('marketing_features', 'content_status'),
    ('parity_capabilities', 'coverage'),
    ('people', 'aliases'),
    ('pipeline_configs', 'settings'),
    ('pm_insights', 'sources'),
    ('prds', 'issue_keys'),
    ('prds', 'sources'),
    ('release_jobs', 'extraction'),
    ('release_jobs', 'commits'),
    ('release_packs', 'newsletter'),
    ('release_packs', 'artifacts'),
    ('repositories', 'path_scopes'),
    ('repositories', 'mainline_path_scopes'),
    ('repositories', 'branches_cache'),
    ('repositories', 'indexed_branches'),
    ('roadmaps', 'months'),
    ('roadmaps', 'month_labels'),
    ('roadmaps', 'epics'),
    ('runs', 'params'),
    ('runs', 'steps'),
    ('runs', 'logs'),
    ('runs', 'result'),
    ('runs', 'cost'),
    ('standups', 'needs_attention'),
    ('standups', 'at_risk'),
    ('standups', 'completed'),
    ('standups', 'team_signals'),
    ('standups', 'todays_actions'),
    ('standups', 'bugs'),
    ('standups', 'tasks'),
    ('standups', 'wallet_requests'),
    ('standups', 'long_pending'),
    ('standups', 'week_actions'),
    ('standups', 'this_week'),
    ('standups', 'other_actions'),
    ('standups', 'cliq_briefing'),
    ('standups', 'dev_load'),
    ('standups', 'monday_plan'),
    ('workspaces', 'profile'),
]


def _convert(table: str, column: str, to: str, using: str) -> None:
    bind = op.get_bind()
    default = bind.exec_driver_sql(
        "SELECT column_default FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND table_name = %(t)s AND column_name = %(c)s", {"t": table, "c": column}).scalar()
    if default:
        # A json default (e.g. '[]'::json) is not cast automatically: drop it, convert, put it back.
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" DROP DEFAULT')
    op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE {to} USING {using}')
    if default:
        literal = default.split("::", 1)[0]
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" SET DEFAULT {literal}::{to}')


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, column in COLUMNS:
        # '\\u0000' here is the six characters of a JSON escape (standard_conforming_strings is on).
        _convert(table, column, "jsonb", f'replace("{column}"::text, \'\\u0000\', \'\')::jsonb')


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, column in COLUMNS:
        _convert(table, column, "json", f'"{column}"::json')
