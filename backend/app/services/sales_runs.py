"""Which deal work may run together. Refresh sources, Prepare deal and the interaction check all read and write one
deal's evidence, understanding and plan: only one of them runs for a deal at a time (each also has one active run
per kind, `uq_runs_one_active_per_kind`)."""

from __future__ import annotations

from sqlalchemy.orm import Session

DEAL_KINDS = {"sales-recover": "its sources are being refreshed", "sales-prepare": "it is being prepared",
              "sales-check": "it is being checked for news"}


def busy(db: Session, deal_id: int, *, allow: tuple[str, ...] = ()) -> str:
    """Why new work on this deal must wait ("" when it may start)."""
    from app.services import jobs

    for kind, what in DEAL_KINDS.items():
        if kind not in allow and jobs.active_run(db, f"{kind}:d{deal_id}") is not None:
            return f"This deal is busy: {what}. Wait for it to finish, or stop it."
    return ""


def active(db: Session, deal_id: int):
    """The deal's running work, if any (for Stop)."""
    from app.services import jobs

    for kind in DEAL_KINDS:
        run = jobs.active_run(db, f"{kind}:d{deal_id}")
        if run is not None:
            return run
    return None
