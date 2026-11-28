"""Launches show when a discovered feature's change merged: `marketing_features.released_at`, filled from the release
history (the evidence commit's merge time). Features the history does not cover are filled from git by the next
discovery run (`marketing_manager.fill_release_dates`).

Revision ID: 0052
Revises: 0051
Create Date: 2026-11-20 18:00:00.000000
"""
import json
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0052'
down_revision: Union[str, Sequence[str], None] = '0051'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _when(value):
    try:
        moment = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone(timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment


def upgrade() -> None:
    op.add_column("marketing_features", sa.Column("released_at", sa.DateTime(), nullable=True))
    bind = op.get_bind()
    known: dict[tuple, str] = {}
    for ws, repo, sha, merged, commits in bind.execute(sa.text(
            "SELECT workspace_id, repository_id, sha, merged_at, commits FROM release_jobs")):
        # A commit id is unique: release jobs without a repository (older ones) count for every repository.
        if sha and merged:
            known.setdefault((ws, sha), merged)
        for commit in _json(commits) or []:
            if isinstance(commit, dict) and commit.get("sha") and commit.get("merged_at"):
                known.setdefault((ws, str(commit["sha"])), str(commit["merged_at"]))
    for fid, ws, repo, evidence in bind.execute(sa.text(
            "SELECT id, workspace_id, repository_id, evidence FROM marketing_features WHERE source = 'codebase'")).fetchall():
        sha = next((str(e.get("sha")) for e in _json(evidence) or [] if isinstance(e, dict) and e.get("sha")), "")
        when = _when(known.get((ws, sha))) if sha else None
        if when is not None:
            bind.execute(sa.text("UPDATE marketing_features SET released_at = :w WHERE id = :id"), {"w": when, "id": fid})


def downgrade() -> None:
    op.drop_column("marketing_features", "released_at")
