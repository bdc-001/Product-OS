"""store every timestamp as naive UTC: convert values that were written in workspace-local time

Some code wrote `now_local()` (the workspace timezone) into naive columns that are otherwise UTC. The
code now writes UTC; this converts the columns that were only ever written in local time, using each
row's workspace timezone. Columns that mixed both (prds.created_at, release_packs.created_at,
parity_capabilities.updated_at) cannot be told apart and keep their old values.

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-15 18:00:00.000000
"""
from datetime import datetime, timezone
from typing import Sequence, Union
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa


revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, column, extra WHERE): only rows that were written in local time.
COLUMNS = [
    ("llm_usage", "created_at", ""),
    ("copilot_threads", "updated_at", ""),
    ("copilot_plans", "created_at", ""),
    ("copilot_plans", "ran_at", ""),
    ("copilot_audit", "created_at", ""),
    ("roadmaps", "created_at", ""),
    ("roadmaps", "updated_at", ""),
    ("competitors", "created_at", ""),
    ("competitors", "last_fetched_at", ""),
    ("competitor_signals", "seen_at", ""),
    ("pricing_snapshots", "fetched_at", ""),
    ("market_watches", "created_at", ""),
    ("market_watches", "last_fetched_at", ""),
    ("market_signals", "seen_at", ""),
    ("codebase_snapshots", "created_at", ""),
    ("codebase_asks", "created_at", ""),
    ("git_stashes", "created_at", ""),
    # Release-branch jobs were created in local time; daily jobs used UTC. Every touch wrote local time.
    ("release_jobs", "created_at", "source = 'branch'"),
    ("release_jobs", "updated_at", "status <> 'detected' OR source = 'branch'"),
]


def _shift(to_utc: bool) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, column, where in COLUMNS:
            expr = (f't."{column}" AT TIME ZONE w.timezone AT TIME ZONE \'UTC\'' if to_utc
                    else f't."{column}" AT TIME ZONE \'UTC\' AT TIME ZONE w.timezone')
            extra = f" AND ({where})" if where else ""
            op.execute(f'UPDATE "{table}" AS t SET "{column}" = {expr} FROM workspaces AS w '
                       f'WHERE t.workspace_id = w.id AND t."{column}" IS NOT NULL{extra}')
        return
    # SQLite (laptop installs): convert in Python.
    zones = {wid: ZoneInfo(tz or "Asia/Kolkata") for wid, tz in bind.execute(sa.text("SELECT id, timezone FROM workspaces"))}
    for table, column, where in COLUMNS:
        extra = f" AND ({where})" if where else ""
        rows = bind.execute(sa.text(f'SELECT id, workspace_id, "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL{extra}')).fetchall()
        for rid, wid, value in rows:
            if isinstance(value, str):
                value = datetime.fromisoformat(value)
            zone = zones.get(wid, ZoneInfo("Asia/Kolkata"))
            if to_utc:
                moved = value.replace(tzinfo=zone).astimezone(timezone.utc).replace(tzinfo=None)
            else:
                moved = value.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)
            bind.execute(sa.text(f'UPDATE "{table}" SET "{column}" = :v WHERE id = :id'), {"v": moved, "id": rid})


def upgrade() -> None:
    _shift(to_utc=True)


def downgrade() -> None:
    _shift(to_utc=False)
