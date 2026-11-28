"""Each sync component has its own schedule (AC-4626).

The Daily sync used to be one scheduled job. Its parts are now components with their own schedules: code and
branches, releases, feature discovery, the Google Sheet and market watch ("Sync everything" runs them by hand and
has no schedule). A workspace whose Daily sync was scheduled keeps the same start: each component gets that
schedule, spaced the way the Daily sync ran them (code and market watch at the start, releases +15 min, discovery
+30 min, the Sheet +45 min). A component that already has its own schedule keeps it.

Revision ID: 0049
Revises: 0048
Create Date: 2026-11-20 10:00:00.000000
"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0049'
down_revision: Union[str, Sequence[str], None] = '0048'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Component → minutes after the old Daily sync start.
OFFSETS = {"codebase": 0, "release-notes": 15, "feature-discovery": 30, "sheet-sync": 45, "market-watch": 0}


def shifted(schedule: str, minutes: int) -> str:
    """`schedule` started `minutes` later, when its minute and hour are plain numbers; else unchanged."""
    fields = (schedule or "").split()
    if len(fields) != 5 or not minutes or not (fields[0].isdigit() and fields[1].isdigit()):
        return schedule
    total = int(fields[1]) * 60 + int(fields[0]) + minutes
    if total >= 24 * 60:  # never move a run onto the next day's weekday rules
        return schedule
    return " ".join([str(total % 60), str(total // 60), *fields[2:]])


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.utcnow()
    settings_value = "CAST('{}' AS jsonb)" if bind.dialect.name == "postgresql" else "'{}'"
    rows = bind.execute(sa.text("SELECT workspace_id, schedule FROM pipeline_configs WHERE pipeline_id = 'daily-sync' "
                                "AND schedule_enabled = :on AND enabled = :on AND schedule <> ''"), {"on": True}).fetchall()
    for workspace_id, schedule in rows:
        for pipeline_id, offset in OFFSETS.items():
            when = shifted(schedule, offset)
            row = bind.execute(sa.text("SELECT id, schedule_enabled FROM pipeline_configs WHERE workspace_id = :ws AND pipeline_id = :p"),
                               {"ws": workspace_id, "p": pipeline_id}).fetchone()
            if row is None:
                bind.execute(sa.text("INSERT INTO pipeline_configs (workspace_id, pipeline_id, enabled, schedule, schedule_enabled, settings, updated_at) "
                                     f"VALUES (:ws, :p, :on, :s, :on, {settings_value}, :now)"),
                             {"ws": workspace_id, "p": pipeline_id, "on": True, "s": when, "now": now})
            elif not row[1]:
                bind.execute(sa.text("UPDATE pipeline_configs SET schedule = :s, schedule_enabled = :on, next_fire_at = NULL, updated_at = :now WHERE id = :id"),
                             {"s": when, "on": True, "now": now, "id": row[0]})
        bind.execute(sa.text("UPDATE pipeline_configs SET schedule_enabled = :off, next_fire_at = NULL, updated_at = :now "
                             "WHERE workspace_id = :ws AND pipeline_id = 'daily-sync'"), {"off": False, "now": now, "ws": workspace_id})


def downgrade() -> None:
    """Component schedules stay; turn the Daily sync schedule back on by hand if wanted."""
