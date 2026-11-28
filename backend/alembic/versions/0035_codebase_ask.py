"""Codebase: projects per repository, a code index per branch, and questions tied to repository and person

- repository_projects: named folders inside a repository (Settings → Repositories), to ask one part of it.
- code_indexes: one row per indexed repository branch (status, commit, counts, keep_fresh), replacing the
  index state that lived only in files and `repositories.indexed_branches`. Existing indexed branches are
  copied in as queued rows (the scheduler re-runs them; unchanged files are not read again); the product
  branch of each repository is kept fresh.
- codebase_asks: repository_id, project_id, created_by_user_id, parent_id (follow-ups), details (the
  answer's parts) and feedback. Old questions are tied to the workspace's only repository when it has one.

Revision ID: 0035
Revises: 0034
Create Date: 2026-11-19 16:00:00.000000
"""
from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0035'
down_revision: Union[str, Sequence[str], None] = '0034'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "repository_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("description", sa.String(400), nullable=False, server_default=""),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("repository_id", "name", name="uq_repository_project_name"),
    )
    op.create_index("ix_repository_projects_workspace_id", "repository_projects", ["workspace_id"])
    op.create_index("ix_repository_projects_repository_id", "repository_projects", ["repository_id"])

    op.create_table(
        "code_indexes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch", sa.String(200), nullable=False),
        sa.Column("keep_fresh", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("step", sa.String(120), nullable=False, server_default=""),
        sa.Column("sha", sa.String(64), nullable=False, server_default=""),
        sa.Column("file_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("module_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=True),
        sa.Column("indexed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("repository_id", "branch", name="uq_code_index_branch"),
    )
    op.create_index("ix_code_indexes_workspace_id", "code_indexes", ["workspace_id"])
    op.create_index("ix_code_indexes_ws_repo", "code_indexes", ["workspace_id", "repository_id"])

    op.add_column("codebase_asks", sa.Column("repository_id", sa.Integer(), nullable=True))
    op.add_column("codebase_asks", sa.Column("project_id", sa.Integer(), nullable=True))
    op.add_column("codebase_asks", sa.Column("created_by_user_id", sa.Integer(), nullable=True))
    op.add_column("codebase_asks", sa.Column("parent_id", sa.Integer(), nullable=True))
    op.add_column("codebase_asks", sa.Column("details", JSON, nullable=True))
    op.add_column("codebase_asks", sa.Column("feedback", sa.String(8), nullable=False, server_default=""))
    op.create_index("ix_codebase_asks_ws_repo", "codebase_asks", ["workspace_id", "repository_id", "id"])

    # Existing state: every branch a repository has indexed becomes a ready row; its product branch is kept fresh.
    bind = op.get_bind()
    now = datetime.utcnow()
    repos = bind.execute(sa.text(
        "SELECT id, workspace_id, indexed_branches, product_branch, default_branch FROM repositories")).fetchall()
    for repo_id, workspace_id, indexed, product, default in repos:
        if isinstance(indexed, str):
            import json
            try:
                indexed = json.loads(indexed)
            except ValueError:
                indexed = []
        names = [str(b) for b in (indexed or []) if str(b).strip()]
        keep = (product or default or "").strip()
        if keep and keep not in names:
            names.append(keep)
        for name in dict.fromkeys(names):
            bind.execute(sa.text(
                "INSERT INTO code_indexes (workspace_id, repository_id, branch, keep_fresh, status, step, sha, file_count, "
                "chunk_count, module_count, error, created_at, updated_at) VALUES (:w, :r, :b, :k, :s, '', '', 0, 0, 0, '', :n, :n)"),
                {"w": workspace_id, "r": repo_id, "b": name[:200], "k": name == keep, "s": "queued", "n": now})
    # Old questions belong to the workspace's repository when it has exactly one.
    single = bind.execute(sa.text(
        "SELECT workspace_id, min(id) FROM repositories GROUP BY workspace_id HAVING count(*) = 1")).fetchall()
    for workspace_id, repo_id in single:
        bind.execute(sa.text("UPDATE codebase_asks SET repository_id = :r WHERE workspace_id = :w AND repository_id IS NULL"),
                     {"r": repo_id, "w": workspace_id})


def downgrade() -> None:
    op.drop_index("ix_codebase_asks_ws_repo", table_name="codebase_asks")
    for column in ("feedback", "details", "parent_id", "created_by_user_id", "project_id", "repository_id"):
        op.drop_column("codebase_asks", column)
    op.drop_index("ix_code_indexes_ws_repo", table_name="code_indexes")
    op.drop_index("ix_code_indexes_workspace_id", table_name="code_indexes")
    op.drop_table("code_indexes")
    op.drop_index("ix_repository_projects_repository_id", table_name="repository_projects")
    op.drop_index("ix_repository_projects_workspace_id", table_name="repository_projects")
    op.drop_table("repository_projects")
