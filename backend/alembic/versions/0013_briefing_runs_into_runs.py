"""briefing runs move from pipeline_runs into runs (kind briefing-run)

Each pipeline_runs row becomes a runs row; its window and counts go into `result`. Standups and
insights are re-pointed at the new run ids, then pipeline_runs is dropped. A run left "running" is
recorded as failed (only one briefing run may be active).

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-15 18:30:00.000000
"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COUNTS = ("jira_count", "cliq_count", "relevant_cliq_count", "change_count", "insight_count")

runs = sa.table(
    "runs",
    sa.column("id", sa.Integer), sa.column("workspace_id", sa.Integer), sa.column("kind", sa.String), sa.column("pipeline_id", sa.String),
    sa.column("task", sa.String), sa.column("params", sa.JSON), sa.column("trigger", sa.String), sa.column("started_by", sa.String),
    sa.column("status", sa.String), sa.column("steps", sa.JSON), sa.column("logs", sa.JSON), sa.column("result", sa.JSON),
    sa.column("cost", sa.JSON), sa.column("error", sa.Text), sa.column("attempts", sa.Integer), sa.column("max_attempts", sa.Integer),
    sa.column("cancel_requested", sa.Boolean), sa.column("lease_owner", sa.String), sa.column("worker_pid", sa.Integer),
    sa.column("created_at", sa.DateTime), sa.column("started_at", sa.DateTime), sa.column("finished_at", sa.DateTime),
)


def upgrade() -> None:
    bind = op.get_bind()
    old = bind.execute(sa.text(
        "SELECT id, workspace_id, status, trigger, window_start, window_end, jira_count, cliq_count, relevant_cliq_count, "
        "change_count, insight_count, error, started_at, finished_at, attempt FROM pipeline_runs ORDER BY id")).mappings().all()
    moved: dict[int, int] = {}

    def as_dt(value):
        # SQLite returns text for raw selects; Postgres returns datetimes.
        return datetime.fromisoformat(value) if isinstance(value, str) and value else value or None

    def iso(value):
        value = as_dt(value)
        return value.isoformat() if value else None

    for row in old:
        row = {**row, "started_at": as_dt(row["started_at"]), "finished_at": as_dt(row["finished_at"])}
        status = row["status"] if row["status"] in ("completed", "failed") else "failed"
        result = {"window_start": iso(row["window_start"]), "window_end": iso(row["window_end"]),
                  **{key: int(row[key] or 0) for key in COUNTS}}
        new_id = bind.execute(runs.insert().values(
            workspace_id=row["workspace_id"], kind="briefing-run", pipeline_id="", task="", params={}, trigger=row["trigger"] or "manual",
            started_by=row["trigger"] or "manual", status=status, steps={}, logs=[], result=result, cost={},
            error=row["error"] or ("stale run" if row["status"] == "running" else ""), attempts=int(row["attempt"] or 1), max_attempts=1,
            cancel_requested=False, lease_owner="", worker_pid=0, created_at=row["started_at"] or datetime.utcnow(),
            started_at=row["started_at"], finished_at=row["finished_at"] or (row["started_at"] if status == "failed" else None),
        ).returning(runs.c.id)).scalar()
        moved[row["id"]] = new_id
    for table in ("standups", "pm_insights"):
        for old_id, new_id in moved.items():
            bind.execute(sa.text(f"UPDATE {table} SET run_id = :new WHERE run_id = :old"), {"new": new_id, "old": old_id})
    with op.batch_alter_table('pipeline_runs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_pipeline_runs_workspace_id'))
    op.drop_table('pipeline_runs')


def downgrade() -> None:
    # The table comes back empty: briefing history stays in runs (kind briefing-run).
    op.create_table(
        'pipeline_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('trigger', sa.String(length=32), nullable=False),
        sa.Column('window_start', sa.DateTime(), nullable=True),
        sa.Column('window_end', sa.DateTime(), nullable=True),
        sa.Column('jira_count', sa.Integer(), nullable=False),
        sa.Column('cliq_count', sa.Integer(), nullable=False),
        sa.Column('relevant_cliq_count', sa.Integer(), nullable=False),
        sa.Column('change_count', sa.Integer(), nullable=False),
        sa.Column('insight_count', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('dead_letter', sa.Boolean(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('pipeline_runs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_pipeline_runs_workspace_id'), ['workspace_id'], unique=False)
