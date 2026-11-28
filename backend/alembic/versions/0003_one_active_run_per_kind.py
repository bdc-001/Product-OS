"""one active run per kind

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-14 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACTIVE = "status IN ('queued', 'running')"


def upgrade() -> None:
    # Duplicates that slipped in before this rule existed: keep the newest active run of each kind.
    op.execute(f"""
        UPDATE runs SET status = 'failed', error = 'Superseded by a duplicate run of the same kind.',
                        lease_owner = '', lease_expires_at = NULL, finished_at = CURRENT_TIMESTAMP
        WHERE {ACTIVE} AND id NOT IN (
            SELECT keep_id FROM (
                SELECT MAX(id) AS keep_id FROM runs WHERE {ACTIVE} GROUP BY workspace_id, kind
            ) AS newest
        )
    """)
    op.create_index('uq_runs_one_active_per_kind', 'runs', ['workspace_id', 'kind'], unique=True,
                    postgresql_where=sa.text(ACTIVE), sqlite_where=sa.text(ACTIVE))


def downgrade() -> None:
    op.drop_index('uq_runs_one_active_per_kind', table_name='runs')
