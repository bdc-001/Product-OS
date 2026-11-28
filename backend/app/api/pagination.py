"""Offset pagination for list endpoints: `?offset=&limit=` with a fixed default page size.

Responses carry `next_offset` (null on the last page). One extra row is fetched to know whether
another page exists, so no COUNT query is needed for "Load more".
"""

from __future__ import annotations

from typing import Any, Sequence

from fastapi import Query

PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class Page:
    def __init__(self, offset: int = Query(0, ge=0), limit: int = Query(PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)) -> None:
        self.offset = offset
        self.limit = limit


def fetch(query, page: Page) -> tuple[list[Any], int | None]:
    """(rows, next_offset) for an ordered SQLAlchemy query."""
    rows = query.offset(page.offset).limit(page.limit + 1).all()
    return slice_rows(rows, page, fetched_from_offset=True)


def slice_rows(rows: Sequence[Any], page: Page, *, fetched_from_offset: bool = False) -> tuple[list[Any], int | None]:
    """(rows, next_offset) for an in-memory list (or rows already fetched from `page.offset`)."""
    window = list(rows) if fetched_from_offset else list(rows[page.offset: page.offset + page.limit + 1])
    more = len(window) > page.limit
    return window[: page.limit], (page.offset + page.limit if more else None)
