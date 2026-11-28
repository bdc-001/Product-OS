"""usage_daily, pipeline_configs.next_fire_at, daily_notes.has_* flags

- usage_daily: LLM usage per workspace, day, surface and model, kept forever for billing and quotas
  (per-call llm_usage rows now expire). Backfilled from llm_usage.
- pipeline_configs.next_fire_at: the scheduler reads only due rows instead of every schedule each tick.
- daily_notes.has_actionable / has_decision / has_learning: the note filters page in SQL. NULL until
  computed (the notes list fills them in).

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-15 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'usage_daily',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('day', sa.String(length=10), nullable=False),
        sa.Column('surface', sa.String(length=64), nullable=False),
        sa.Column('model', sa.String(length=128), nullable=False),
        sa.Column('calls', sa.Integer(), nullable=False),
        sa.Column('prompt_tokens', sa.Integer(), nullable=False),
        sa.Column('completion_tokens', sa.Integer(), nullable=False),
        sa.Column('total_tokens', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'day', 'surface', 'model', name='uq_usage_daily'),
    )
    with op.batch_alter_table('usage_daily', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_usage_daily_workspace_id'), ['workspace_id'], unique=False)
    op.execute(
        "INSERT INTO usage_daily (workspace_id, day, surface, model, calls, prompt_tokens, completion_tokens, total_tokens, updated_at) "
        "SELECT workspace_id, substr(CAST(created_at AS TEXT), 1, 10), surface, model, COUNT(*), "
        "SUM(prompt_tokens), SUM(completion_tokens), SUM(total_tokens), CURRENT_TIMESTAMP "
        "FROM llm_usage GROUP BY workspace_id, substr(CAST(created_at AS TEXT), 1, 10), surface, model"
    )

    with op.batch_alter_table('pipeline_configs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('next_fire_at', sa.DateTime(), nullable=True))
        batch_op.create_index(batch_op.f('ix_pipeline_configs_next_fire_at'), ['next_fire_at'], unique=False)

    with op.batch_alter_table('daily_notes', schema=None) as batch_op:
        batch_op.add_column(sa.Column('has_actionable', sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column('has_decision', sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column('has_learning', sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('daily_notes', schema=None) as batch_op:
        batch_op.drop_column('has_learning')
        batch_op.drop_column('has_decision')
        batch_op.drop_column('has_actionable')
    with op.batch_alter_table('pipeline_configs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_pipeline_configs_next_fire_at'))
        batch_op.drop_column('next_fire_at')
    with op.batch_alter_table('usage_daily', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_usage_daily_workspace_id'))
    op.drop_table('usage_daily')
