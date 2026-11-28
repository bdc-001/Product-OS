"""AI, voice and avatar models are each workspace's choice: nothing is defaulted in code any more

Existing workspaces keep exactly what they used before, now written into their own connections:
- AI models: a saved AI connection without a Default model used the code default `gpt-4o-mini`; it is written in.
- Cartesia: `model` (films) was defaulted to `sonic-3` when empty; avatar videos always used `sonic-3.6`, now the
  connection's `avatar_model`.
- ElevenLabs: always `eleven_multilingual_v2`, now the connection's `model`.
- HeyGen: new avatar videos defaulted to the `avatar_iv` engine, now the connection's `default_engine`.
- Sales sync: HubSpot, Fireflies and Google Calendar left the Daily sync (which now needs AI models) for their own
  pipeline; it gets the Daily sync's schedule, so Sales keeps syncing exactly as before.

Revision ID: 0037
Revises: 0036
Create Date: 2026-11-19 12:00:00.000000
"""
import json
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0037'
down_revision: Union[str, Sequence[str], None] = '0036'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# What the code used before this revision (history: the values these workspaces already ran with).
WAS = {
    "llm_default_model": "gpt-4o-mini",
    "cartesia_model": "sonic-3",
    "cartesia_avatar_model": "sonic-3.6",
    "elevenlabs_model": "eleven_multilingual_v2",
    "heygen_default_engine": "avatar_iv",
}


def _load(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    try:
        return json.loads(value or "{}") or {}
    except (TypeError, ValueError):
        return {}


def upgrade() -> None:
    bind = op.get_bind()
    json_param = "CAST(:config AS jsonb)" if bind.dialect.name == "postgresql" else ":config"
    rows = bind.execute(sa.text(
        "SELECT id, provider, config FROM connections WHERE provider IN ('llm', 'cartesia', 'elevenlabs', 'heygen')")).fetchall()
    for row_id, provider, raw in rows:
        config = _load(raw)
        changed = False
        if provider == "llm" and config.get("providers"):
            routes = dict(config.get("routes") or {})
            default = dict(routes.get("default") or {})
            if not str(default.get("model") or "").strip():
                default["model"] = WAS["llm_default_model"]
                routes["default"] = default
                config["routes"] = routes
                changed = True
        elif provider == "cartesia":
            if not str(config.get("model") or "").strip():
                config["model"], changed = WAS["cartesia_model"], True
            if not str(config.get("avatar_model") or "").strip():
                config["avatar_model"], changed = WAS["cartesia_avatar_model"], True
        elif provider == "elevenlabs" and not str(config.get("model") or "").strip():
            config["model"], changed = WAS["elevenlabs_model"], True
        elif provider == "heygen" and not str(config.get("default_engine") or "").strip():
            config["default_engine"], changed = WAS["heygen_default_engine"], True
        if changed:
            bind.execute(sa.text(f"UPDATE connections SET config = {json_param} WHERE id = :id"),
                         {"config": json.dumps(config), "id": row_id})

    # The Sales sync takes the Daily sync's schedule in every workspace that does not have one yet.
    now = datetime.utcnow()
    daily = bind.execute(sa.text(
        "SELECT workspace_id, enabled, schedule, schedule_enabled, next_fire_at FROM pipeline_configs WHERE pipeline_id = 'daily-sync'")).fetchall()
    have = {wid for (wid,) in bind.execute(sa.text("SELECT workspace_id FROM pipeline_configs WHERE pipeline_id = 'sales-sync'")).fetchall()}
    settings_value = "CAST('{}' AS jsonb)" if bind.dialect.name == "postgresql" else "'{}'"
    for workspace_id, enabled, schedule, schedule_enabled, next_fire_at in daily:
        if workspace_id in have:
            continue
        bind.execute(sa.text(
            "INSERT INTO pipeline_configs (workspace_id, pipeline_id, enabled, schedule, schedule_enabled, settings, next_fire_at, updated_at) "
            f"VALUES (:ws, 'sales-sync', :enabled, :schedule, :schedule_enabled, {settings_value}, :next_fire_at, :now)"),
            {"ws": workspace_id, "enabled": enabled, "schedule": schedule or "0 8 * * *", "schedule_enabled": schedule_enabled,
             "next_fire_at": next_fire_at, "now": now})
    # Cached workspace settings are rebuilt from the database on the next request.
    bind.execute(sa.text("UPDATE workspaces SET config_version = COALESCE(config_version, 0) + 1"))


def downgrade() -> None:
    # The written values stay (they are the ones the code used); only the Sales sync rows go.
    op.execute("DELETE FROM pipeline_configs WHERE pipeline_id = 'sales-sync'")
