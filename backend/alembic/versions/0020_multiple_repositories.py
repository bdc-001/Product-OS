"""Several repositories per workspace: a Tracked switch per repository, and features, discovery history and
failed windows that belong to one repository

- repositories.tracked: the Daily sync, daily releases, discovery and the Sheet tab run only for tracked
  repositories. The repository that was primary is tracked; the others start off.
- repositories.sheet_tab_id: the Google Sheet tab (gid) of the repository's features. The repository that was
  primary gets -1: "take the tab the sync used so far" (it is renamed after the repository on its next sync).
- repositories.is_primary is dropped: nothing chooses one repository for the whole workspace any more.
- marketing_features / marketing_scans / marketing_scan_failures.repository_id, filled with the repository
  that was primary. Scan fingerprints are unchanged, so no history is read again. A feature name is now
  unique per repository.
- release_jobs / codebase_snapshots.repository_id (existing columns) are filled where empty.

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-12 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The repository each workspace used until now: the primary one, else the oldest (repos.primary()).
FORMER_PRIMARY = """(SELECT r.id FROM repositories r WHERE r.workspace_id = {table}.workspace_id
                     ORDER BY r.is_primary DESC, r.id LIMIT 1)"""
TRACKED = """(SELECT r.id FROM repositories r WHERE r.workspace_id = {table}.workspace_id AND r.tracked
              ORDER BY r.id LIMIT 1)"""


def upgrade() -> None:
    with op.batch_alter_table('repositories', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tracked', sa.Boolean(), server_default=sa.text('false'), nullable=False))
        batch_op.add_column(sa.Column('sheet_tab_id', sa.Integer(), nullable=True))
    op.execute(f"UPDATE repositories SET tracked = true, sheet_tab_id = -1 WHERE id = {FORMER_PRIMARY.format(table='repositories')}")
    with op.batch_alter_table('repositories', schema=None) as batch_op:
        batch_op.drop_column('is_primary')

    for table, unique, columns in (
        ('marketing_features', 'uq_marketing_feature_identity', 'identity'),
        ('marketing_scans', 'uq_marketing_scan_fingerprint', 'fingerprint'),
        ('marketing_scan_failures', 'uq_marketing_scan_failure_fingerprint', 'fingerprint'),
    ):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('repository_id', sa.Integer(), server_default=sa.text('0'), nullable=False))
        op.execute(f"UPDATE {table} SET repository_id = COALESCE({TRACKED.format(table=table)}, 0)")
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(unique, type_='unique')
            batch_op.create_unique_constraint(unique, ['workspace_id', 'repository_id', columns])
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        batch_op.create_index('ix_marketing_features_ws_repo', ['workspace_id', 'repository_id'], unique=False)

    for table in ('release_jobs', 'codebase_snapshots'):
        op.execute(f"UPDATE {table} SET repository_id = {TRACKED.format(table=table)} WHERE repository_id IS NULL")


def downgrade() -> None:
    with op.batch_alter_table('marketing_features', schema=None) as batch_op:
        batch_op.drop_index('ix_marketing_features_ws_repo')
    for table, unique, columns in (
        ('marketing_features', 'uq_marketing_feature_identity', 'identity'),
        ('marketing_scans', 'uq_marketing_scan_fingerprint', 'fingerprint'),
        ('marketing_scan_failures', 'uq_marketing_scan_failure_fingerprint', 'fingerprint'),
    ):
        # Fails if two repositories now hold the same name or fingerprint: resolve those rows first.
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(unique, type_='unique')
            batch_op.create_unique_constraint(unique, ['workspace_id', columns])
            batch_op.drop_column('repository_id')
    with op.batch_alter_table('repositories', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_primary', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.execute("UPDATE repositories SET is_primary = true WHERE id = (SELECT r.id FROM repositories r "
               "WHERE r.workspace_id = repositories.workspace_id ORDER BY r.tracked DESC, r.id LIMIT 1)")
    with op.batch_alter_table('repositories', schema=None) as batch_op:
        batch_op.drop_column('sheet_tab_id')
        batch_op.drop_column('tracked')
