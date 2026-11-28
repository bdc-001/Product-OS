"""The Sales section switch (docs/sales-plan.md).

`workspaces.sales_enabled` is on by default. Only internal staff turn it off, from the internal console.
While it is off the Sales API answers 404 (`require_sales`) and the UI hides Sales; nothing is deleted.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app import context
from app.auth import Principal, current_principal
from app.database import get_db

NOT_AVAILABLE = "Sales is turned off for this workspace."


def is_on(db: Session, workspace_id: int | None = None) -> bool:
    from app.models import Workspace

    wid = workspace_id if workspace_id is not None else context.current_workspace_id()
    if not wid:
        return False
    with context.system():
        value = db.query(Workspace.sales_enabled).filter(Workspace.id == wid).scalar()
    return value is None or bool(value)


def require_sales(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> None:
    """Router dependency: Sales routes answer 404 when the section is off."""
    if not is_on(db, principal.workspace_id):
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
