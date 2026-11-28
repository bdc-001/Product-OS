"""Our own sign-in (AUTH_MODE=native, AC-4587): passwords, sessions, one-time links and SSO identities

- users: password_hash (argon2id), email_verified_at, auth_method, last_login_at
- workspaces: allowed_email_domains (invitations to other domains are refused; empty = any)
- auth_sessions: one signed-in browser; only refresh-token hashes are stored
- auth_tokens: one-time links (verify email, invitation, password reset); hashes only, single use
- password_history: earlier password hashes (the last few cannot be reused)
- sso_identities: Google / Microsoft accounts linked to a user

The Clerk columns are dropped in 0022.

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-13 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0021'
down_revision: Union[str, Sequence[str], None] = '0020'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plain ADD COLUMN (no batch rebuild): on SQLite a batch rebuild drops and re-creates the table, and
    # dropping `workspaces` would cascade-delete every child row.
    op.add_column('users', sa.Column('password_hash', sa.Text(), server_default='', nullable=False))
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(), nullable=True))
    op.add_column('users', sa.Column('auth_method', sa.String(length=16), server_default='', nullable=False))
    op.add_column('users', sa.Column('last_login_at', sa.DateTime(), nullable=True))
    op.add_column('workspaces', sa.Column('allowed_email_domains', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'),
                                          server_default=sa.text("'[]'"), nullable=False))

    op.create_table(
        'auth_sessions',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=True),
        sa.Column('refresh_hash', sa.String(length=64), nullable=False),
        sa.Column('previous_refresh_hash', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('absolute_expires_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.Column('revoked_reason', sa.String(length=32), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=False),
        sa.Column('user_agent', sa.String(length=300), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('refresh_hash'),
    )
    op.create_index('ix_auth_sessions_user', 'auth_sessions', ['user_id', 'revoked_at'])
    op.create_index('ix_auth_sessions_previous_refresh_hash', 'auth_sessions', ['previous_refresh_hash'])

    op.create_table(
        'auth_tokens',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('workspace_id', sa.Integer(), nullable=True),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index('ix_auth_tokens_kind_email', 'auth_tokens', ['kind', 'email'])

    op.create_table(
        'password_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_password_history_user_id', 'password_history', ['user_id'])

    op.create_table(
        'sso_identities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('provider', 'subject', name='uq_sso_identity'),
    )
    op.create_index('ix_sso_identities_user_id', 'sso_identities', ['user_id'])


def downgrade() -> None:
    op.drop_table('sso_identities')
    op.drop_table('password_history')
    op.drop_table('auth_tokens')
    op.drop_table('auth_sessions')
    op.drop_column('workspaces', 'allowed_email_domains')
    for column in ('last_login_at', 'auth_method', 'email_verified_at', 'password_hash'):
        op.drop_column('users', column)
