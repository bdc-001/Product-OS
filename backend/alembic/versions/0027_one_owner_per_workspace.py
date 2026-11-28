"""One owner per workspace: the earliest owner stays owner, other owners become admins, pending owner invitations
for a workspace that has an owner become admin invitations; then a partial unique index keeps it so.

Each change is written in the workspace's own audit log (`member.role`, actor "system").

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-18 20:00:00.000000
"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0027'
down_revision: Union[str, Sequence[str], None] = '0026'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.utcnow()
    owners = bind.execute(sa.text(
        "SELECT m.id, m.workspace_id, u.email FROM memberships m JOIN users u ON u.id = m.user_id "
        "WHERE m.role = 'owner' ORDER BY m.workspace_id, m.created_at, m.id")).fetchall()
    detail_value = "CAST(:detail AS jsonb)" if bind.dialect.name == "postgresql" else ":detail"
    kept: set[int] = set()
    for member_id, workspace_id, email in owners:
        if workspace_id not in kept:
            kept.add(workspace_id)  # the earliest owner: the creator
            continue
        bind.execute(sa.text("UPDATE memberships SET role = 'admin' WHERE id = :id"), {"id": member_id})
        bind.execute(sa.text(
            "INSERT INTO audit_events (workspace_id, actor, action, target, detail, created_at) "
            f"VALUES (:ws, 'system', 'member.role', :email, {detail_value}, :at)"),
            {"ws": workspace_id, "email": email, "at": now,
             "detail": '{"role": "admin", "reason": "One owner per workspace: the earliest owner stays owner."}'})
    bind.execute(sa.text(
        "UPDATE auth_tokens SET role = 'admin' WHERE kind = 'invite' AND role = 'owner' AND used_at IS NULL "
        "AND workspace_id IN (SELECT workspace_id FROM memberships WHERE role = 'owner')"))
    op.create_index('uq_memberships_one_owner', 'memberships', ['workspace_id'], unique=True,
                    postgresql_where=sa.text("role = 'owner'"), sqlite_where=sa.text("role = 'owner'"))


def downgrade() -> None:
    op.drop_index('uq_memberships_one_owner', table_name='memberships')
