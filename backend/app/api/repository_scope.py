"""`?repository=<id>` on a page's API calls: the request works on that repository (its index, checkout,
scopes), as `repos.use_repository` does for pipelines. Used by the pages with a repository selector
(Codebase, PRDs, Prototypes)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import HTTPException, Query
from starlette.concurrency import run_in_threadpool

from app import context


def _values(ctx, repository_id: int) -> dict | None:
    from app.database import SessionLocal
    from app.models import Repository
    from app.services.repos import repository_values

    with context.use(ctx), SessionLocal() as db:
        repo = db.get(Repository, repository_id)
        return repository_values(repo) if repo is not None else None


async def repository_scope(repository: int = Query(default=0, ge=0)) -> AsyncIterator[None]:
    """Async on purpose (like `auth.current_principal`): a context set in a sync dependency stays in its thread."""
    ctx = context.current()
    if not repository or ctx is None:
        yield
        return
    values = await run_in_threadpool(_values, ctx, repository)
    if values is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    from app.services.repos import repository_context

    token = context.activate(repository_context(ctx, values))
    try:
        yield
    finally:
        try:
            context.deactivate(token)
        except ValueError:
            pass
