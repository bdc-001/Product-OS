"""Market watch news settings move from the profile into workspace columns (AC-4640)

- `workspaces.market_ambiguous_names` (JSON list), `market_news_terms` (JSON list), `market_news_region` (2 letters).
- Each workspace's profile key `market_watch` is moved into them, then removed.

Revision ID: 0043
Revises: 0042
Create Date: 2026-11-20 20:00:00.000000
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _load(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    try:
        return json.loads(value or "{}") or {}
    except (TypeError, ValueError):
        return {}


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild): on SQLite a rebuilt `workspaces` would cascade-delete its child rows.
    op.add_column("workspaces", sa.Column("market_ambiguous_names", JSON, nullable=False, server_default=sa.text("'[]'")))
    op.add_column("workspaces", sa.Column("market_news_terms", JSON, nullable=False, server_default=sa.text("'[]'")))
    op.add_column("workspaces", sa.Column("market_news_region", sa.String(2), nullable=False, server_default=""))

    from app.services.news_relevance import clean_settings

    bind = op.get_bind()
    js = "CAST(:{} AS jsonb)" if bind.dialect.name == "postgresql" else ":{}"
    for workspace_id, raw in bind.execute(sa.text("SELECT id, profile FROM workspaces")).fetchall():
        profile = _load(raw)
        if "market_watch" not in profile:
            continue
        settings = clean_settings(profile.pop("market_watch") if isinstance(profile.get("market_watch"), dict) else {})
        bind.execute(sa.text(f"UPDATE workspaces SET market_ambiguous_names = {js.format('names')}, market_news_terms = {js.format('terms')}, "
                             f"market_news_region = :region, profile = {js.format('profile')} WHERE id = :ws"),
                     {"names": json.dumps(settings["ambiguous_names"]), "terms": json.dumps(settings["news_terms"]),
                      "region": settings["news_region"], "profile": json.dumps(profile), "ws": workspace_id})


def downgrade() -> None:
    for column in ("market_news_region", "market_news_terms", "market_ambiguous_names"):
        op.drop_column("workspaces", column)  # SQLite 3.35+ drops a column in place
