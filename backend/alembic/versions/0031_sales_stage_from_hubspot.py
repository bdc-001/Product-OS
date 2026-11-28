"""sales_deals: a HubSpot deal's stage is HubSpot's; deals without an owner name keep their HubSpot owner id

Imported deals were given Loop's default stage ("Discovery") and kept HubSpot's stage only in the `hubspot` snapshot.
From now on the stage follows HubSpot on every pull; this sets it for deals already imported. Deals imported without
the owners permission had no owner name: they get "HubSpot owner <id>" so the owner filter can tell them apart, and
the next pull with the permission brings the real name.

Revision ID: 0031
Revises: 0030
Create Date: 2026-11-19 10:00:00.000000
"""
import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0031'
down_revision: Union[str, Sequence[str], None] = '0030'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, hubspot FROM sales_deals WHERE hubspot_deal_id <> ''")).fetchall()
    for deal_id, snapshot in rows:
        if isinstance(snapshot, str):
            try:
                snapshot = json.loads(snapshot)
            except ValueError:
                snapshot = {}
        snapshot = snapshot or {}
        label = str(snapshot.get("stage_label") or snapshot.get("stage") or "").strip()[:40]
        if label:
            bind.execute(sa.text("UPDATE sales_deals SET stage = :stage WHERE id = :id"), {"stage": label, "id": deal_id})
        owner_id = str(snapshot.get("owner_id") or "").strip()
        if owner_id:
            name = f"HubSpot owner {owner_id}"[:200]
            snapshot["synced_values"] = {**(snapshot.get("synced_values") or {}), "owner_name": name}
            value = "CAST(:snap AS JSONB)" if bind.dialect.name == "postgresql" else ":snap"
            bind.execute(sa.text(f"UPDATE sales_deals SET owner_name = :name, hubspot = {value} WHERE id = :id AND (owner_name = '' OR owner_name IS NULL)"),
                         {"name": name, "snap": json.dumps(snapshot), "id": deal_id})


def downgrade() -> None:
    pass  # the earlier "Discovery" was a placeholder, not data worth restoring
