"""Marketing-only mode (AC-4479): a workspace that uses Product OS only as a marketing tool.

Internal staff switch it per workspace from the internal console (`workspaces.marketing_only`); the
workspace's own admins cannot. While it is on:

- the product-management pipelines below are hidden: not in the catalog, never started, never
  scheduled, and their runs are not listed;
- the product-management API routers answer 404 (`require_pm_modules`), and so do the personal refresh
  sections (Jira, Cliq, roadmap, briefing);
- the UI hides the same modules (frontend/app/navigation.ts, `marketingOnly`).

Nothing is deleted: data, connections, saved pipeline settings and schedules stay, so turning the mode
off brings every module back as it was. Kept: Features, Releases, Market watch,
Notes, Library and Settings. The codebase pipeline keeps running (release detection and feature
discovery read its index); only its page is hidden.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app import context
from app.auth import Principal, current_principal
from app.database import get_db

# Pipelines whose only output is a product-management module.
HIDDEN_PIPELINES = frozenset({
    "jira-sync",
    "cliq-sync",
    "briefing",
    "roadmap",
    "prd",
    "prototypes",
    "copilot",
})

# Refresh sections (POST /api/refresh/{section}) that only feed hidden modules.
HIDDEN_SECTIONS = frozenset({"jira", "cliq", "roadmap", "overview"})

NOT_AVAILABLE = "Not available in marketing-only mode."


def is_on(db: Session, workspace_id: int | None = None) -> bool:
    """Whether the workspace (default: the active one) is in marketing-only mode."""
    from app.models import Workspace

    wid = workspace_id if workspace_id is not None else context.current_workspace_id()
    if not wid:
        return False
    with context.system():
        value = db.query(Workspace.marketing_only).filter(Workspace.id == wid).scalar()
    return bool(value)


def pipeline_hidden(db: Session, pipeline_id: str) -> bool:
    return pipeline_id in HIDDEN_PIPELINES and is_on(db)


def require_pm_modules(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> None:
    """Router dependency: product-management routes answer 404 in a marketing-only workspace."""
    if is_on(db, principal.workspace_id):
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
