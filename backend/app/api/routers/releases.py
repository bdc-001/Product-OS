import subprocess
import threading
import time

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import context
from app.api.pagination import Page, slice_rows
from app.database import get_db
from app.models import MarketingCampaign, MarketingFeature, ReleaseJob, ReleasePack
from app.services.release_view import STATUSES, release_workspace

router = APIRouter()

# The release view links every release to its features, campaigns and drafts, so building it reads all
# of them. It is cached per workspace while the data and the git history are unchanged (and at most
# CACHE_TTL seconds, for inputs outside the database such as artifact files), so paging, searching and
# filtering reuse one build.
CACHE_TTL = 120
CACHE_WORKSPACES = 50
_cache: dict[int, tuple[float, str, dict]] = {}
_lock = threading.Lock()


def _git_head() -> str:
    from app.services.release_detect import _repo

    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=_repo(), capture_output=True, text=True, timeout=5)
        return proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _version(db: Session) -> str:
    J, P, F, C = ReleaseJob, ReleasePack, MarketingFeature, MarketingCampaign
    parts = [
        db.query(func.count(J.id), func.max(J.updated_at)).one(),
        db.query(func.count(P.id), func.max(P.id)).one(),
        db.query(func.count(F.id), func.max(F.updated_at)).one(),
        db.query(func.count(C.id), func.max(C.updated_at)).one(),
    ]
    return repr([tuple(p) for p in parts]) + _git_head()


def _view(db: Session) -> dict:
    workspace_id = context.current_workspace_id() or 0
    version = _version(db)
    with _lock:
        hit = _cache.get(workspace_id)
    if hit and hit[1] == version and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[2]
    view = release_workspace(db)
    with _lock:
        _cache[workspace_id] = (time.monotonic(), version, view)
        while len(_cache) > CACHE_WORKSPACES:  # drop the oldest build
            _cache.pop(min(_cache, key=lambda wid: _cache[wid][0]))
    return view


def _matches(row: dict, needle: str) -> bool:
    text = " ".join([row["branch"], row["sha"], *(f["name"] for f in row["features"]), *(c["name"] for c in row["changes"])])
    return needle in text.lower()


SORTS = {"date", "release", "repository", "status"}
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _sort_key(sort: str):
    if sort == "release":
        return lambda r: (r["branch"].lower(), r["merged_at"] or "")
    if sort == "repository":
        return lambda r: ((r.get("repository") or "").lower(), r["merged_at"] or "")
    if sort == "status":
        return lambda r: (STATUSES.index(r["status"]) if r["status"] in STATUSES else len(STATUSES), r["merged_at"] or "")
    return lambda r: (r["merged_at"] or r["branch"], r["sha"])


@router.get("/releases")
def releases(q: str = "", state: str = "all", status: str = "all", repository: int = 0, date_from: str = "", date_to: str = "",
             sort: str = "date", order: str = "desc", release: str = "", page: Page = Depends(), db: Session = Depends(get_db)):
    """One page of releases and, with `release`, that release. Search, the status, repository and date filters and
    the sorting run on the server (AC-4590); `state` is the older status filter, kept for links."""
    if status != "all" and status not in STATUSES:
        raise HTTPException(422, "Unknown status.")
    if sort not in SORTS or order not in {"asc", "desc"}:
        raise HTTPException(422, "Sort by date, release, repository or status, asc or desc.")
    if any(d and not DAY.match(d) for d in (date_from, date_to)):
        raise HTTPException(422, "Dates use the form YYYY-MM-DD.")
    view = _view(db)
    needle = q.strip().lower()
    rows = [r for r in view["releases"]
            if (state == "all" or r["state"] == state) and (status == "all" or r["status"] == status)
            and (not repository or r.get("repository_id") == repository)
            and (not date_from or (r["merged_at"] or "")[:10] >= date_from)
            and (not date_to or ((r["merged_at"] or "")[:10] and (r["merged_at"] or "")[:10] <= date_to))
            and (not needle or _matches(r, needle))]
    rows = sorted(rows, key=_sort_key(sort), reverse=order == "desc")
    shown, next_offset = slice_rows(rows, page)
    selected = next((r for r in view["releases"] if r["id"] == release), None) if release else None
    return {**view, "releases": shown, "next_offset": next_offset, "total": len(rows), "selected": selected}
