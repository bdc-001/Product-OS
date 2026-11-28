"""One user per email address: unique index on lower(users.email) (AC-4587)

Sign-up, invitations and SSO find people by email; two parallel requests could otherwise create two users
for one address. Empty emails (none are expected) are left out. The upgrade stops with a clear message
when duplicates exist, so they are merged by hand first (never guessed here).

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-16 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    dupes = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM (SELECT lower(email) FROM users WHERE email <> '' GROUP BY lower(email) HAVING count(*) > 1) d"
    )).scalar()
    if dupes:
        raise RuntimeError(f"{dupes} email address(es) belong to more than one user; merge them before this migration")
    op.create_index('uq_users_email_lower', 'users', [sa.text('lower(email)')], unique=True,
                    sqlite_where=sa.text("email <> ''"), postgresql_where=sa.text("email <> ''"))


def downgrade() -> None:
    op.drop_index('uq_users_email_lower', table_name='users')
