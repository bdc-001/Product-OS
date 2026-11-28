"""Code indexes: the searchable copy of one repository branch that Codebase questions are answered from.

Flow (one `code_indexes` row per repository branch, see models.CodeIndex):
- A repository added or changed in Settings → Repositories is synced (`repo-sync`); when the sync succeeds,
  `refresh_repository` indexes its product branch and every branch an admin keeps fresh, whenever the branch
  has moved since its last index.
- An admin may also index any other branch on request (Settings, or the Codebase page). Those are not kept
  fresh and are evicted when unused (`repos.mark_indexed`).
- Once a day the scheduler syncs each repository that has indexes to keep fresh (`daily_refresh`), and
  restarts indexes left queued without a run.
- Each index runs as its own background run (`code-index`, kind per repository and branch): fetch the branch,
  index its files (services/source_index.py, incremental by file), then map its top folders
  (`codebase.build_query_index`). The row shows queued → indexing (with the current step) → ready | failed.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.errors import error_detail
from app.models import CodeIndex, Repository, Run

log = logging.getLogger(__name__)

STATUSES = ("queued", "indexing", "ready", "failed")
DAILY = timedelta(hours=23)


def run_kind(repository_id: int, branch: str) -> str:
    return f"code-index:r{int(repository_id)}:{hashlib.sha1(branch.encode()).hexdigest()[:10]}"


def find(db: Session, repository_id: int, branch: str) -> CodeIndex | None:
    return db.query(CodeIndex).filter(CodeIndex.repository_id == repository_id, CodeIndex.branch == branch).one_or_none()


def get_or_create(db: Session, repo: Repository, branch: str) -> CodeIndex:
    from app.services.repos import check_branch

    branch = check_branch(branch)
    if not branch:
        raise ValueError("Name a branch to index.")
    row = find(db, repo.id, branch)
    if row is None:
        row = CodeIndex(repository_id=repo.id, branch=branch, status="queued", created_at=datetime.utcnow(), updated_at=datetime.utcnow())
        db.add(row)
        db.flush()
    return row


def ensure_product_branch(db: Session, repo: Repository) -> CodeIndex:
    """The repository's product branch is always indexed and kept fresh."""
    from app.services.repos import product_branch

    row = get_or_create(db, repo, product_branch(repo))
    if not row.keep_fresh:
        row.keep_fresh = True
        row.updated_at = datetime.utcnow()
    return row


def request(db: Session, repo: Repository, branch: str, *, keep_fresh: bool | None = None, trigger: str = "manual",
            started_by: str = "", user_id: int | None = None) -> CodeIndex:
    """Queue an index of `branch` (one run per repository branch; a queued or running one is reused)."""
    from app.services.jobs import enqueue

    row = get_or_create(db, repo, branch)
    if keep_fresh is not None:
        row.keep_fresh = keep_fresh
    if user_id:
        row.requested_by_user_id = user_id
    run = enqueue(db, run_kind(repo.id, row.branch), task="code-index", params={"repository_id": repo.id, "branch": row.branch},
                  pipeline_id="codebase", trigger=trigger, started_by=started_by)
    if row.status != "indexing":
        row.status = "queued"
        row.step = "Waiting to start"
        row.error = ""
    row.run_id = run.id
    row.updated_at = datetime.utcnow()
    db.commit()
    return row


def remote_sha(repo: Repository, branch: str) -> str:
    """The fetched commit of origin/<branch> (or the local branch of a local clone), "" when unknown."""
    from app.services.repos import git_dir, run_git

    cwd = git_dir(repo)
    if cwd is None:
        return ""
    for ref in (f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"):
        probe = run_git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", timeout=15)
        if probe.returncode == 0 and (probe.stdout or "").strip():
            return probe.stdout.strip()
    return ""


def refresh_repository(db: Session, repo: Repository, *, trigger: str = "repo-sync", started_by: str = "system") -> list[str]:
    """After a successful sync: index the product branch and kept-fresh branches that moved (or never finished)."""
    ensure_product_branch(db, repo)
    db.commit()
    queued = []
    for row in db.query(CodeIndex).filter(CodeIndex.repository_id == repo.id, CodeIndex.keep_fresh.is_(True)).all():
        sha = remote_sha(repo, row.branch)
        if row.status == "ready" and sha and sha == row.sha:
            continue
        if row.status in ("queued", "indexing") and row.run_id and _run_active(db, row.run_id):
            continue
        request(db, repo, row.branch, trigger=trigger, started_by=started_by)
        queued.append(row.branch)
    return queued


def _run_active(db: Session, run_id: int) -> bool:
    run = db.get(Run, run_id)
    return run is not None and run.status in ("queued", "running")


def run_index(db: Session, set_step, params: dict) -> dict:
    """The `code-index` task (runs inside `repos.use_repository` for params["repository_id"])."""
    from app.services import repos
    from app.services.codebase import _fetch_origin, build_query_index, codebase_root, explain_remote_error, remote_blocked
    from app.services.source_index import build

    repo = repos.get_repository(db, params.get("repository_id"))
    if repo is None:
        return {"ok": False, "error": "This repository was removed."}
    row = get_or_create(db, repo, str(params.get("branch") or ""))
    branch = row.branch

    def step(name: str, text: str) -> None:
        row.status, row.step, row.updated_at = "indexing", text, datetime.utcnow()
        db.commit()
        set_step(name, {"status": "running", "branch": branch, "detail": text})

    try:
        root = codebase_root()
        if not root.is_dir():
            raise RuntimeError("The repository has not been synced yet. Sync it in Settings → Repositories.")
        step("fetch", "Getting the latest code")
        warning = ""
        if repo.mode != "local":
            fetched = _fetch_origin(root, branch, timeout=180)
            if fetched.returncode != 0:
                raw = (fetched.stderr or fetched.stdout or "")
                if not remote_blocked(raw) and "couldn't find remote ref" in raw.lower():
                    raise RuntimeError(f"The branch {branch} does not exist in this repository.")
                warning = explain_remote_error(raw)  # index what was fetched before
        set_step("fetch", {"status": "done", "warning": warning})
        step("files", "Reading every file")
        stats = build(branch, prefer_remote=repo.mode != "local")
        set_step("files", {"status": "done", "files": stats.get("file_count"), "updated": stats.get("updated_files")})
        step("map", "Mapping the parts of the product")
        mapped = build_query_index(branch, prefer_remote=repo.mode != "local")
        set_step("map", {"status": "done", "modules": mapped.get("module_count")})
    except Exception as exc:
        log.exception("code index failed for repository %s branch %s", repo.id, branch)
        row.status, row.step, row.error, row.updated_at = "failed", "", error_detail(exc, 400), datetime.utcnow()
        db.commit()
        raise
    row.status, row.step, row.error = "ready", "", warning
    row.sha = str(stats.get("sha") or "")
    row.file_count = int(stats.get("file_count") or 0)
    row.chunk_count = int(stats.get("chunk_count") or 0)
    row.module_count = int(mapped.get("module_count") or 0)
    row.indexed_at = row.updated_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "branch": branch, "sha": row.sha, "files": row.file_count, "warning": warning}


def remove(db: Session, row: CodeIndex) -> None:
    """Forget a branch's index (its rows in the search file too). The product branch cannot be removed."""
    from app.services import repos
    from app.services.source_index import drop

    repo = db.get(Repository, row.repository_id)
    if repo is not None and row.branch == repos.product_branch(repo):
        raise ValueError("The product branch is always indexed. Change the product branch first.")
    if repo is not None:
        with repos.use_repository(repo):
            drop([row.branch])
        repo.indexed_branches = [b for b in (repo.indexed_branches or []) if b != row.branch]
    db.delete(row)
    db.commit()


def kept_branches(db: Session, repository_id: int) -> set[str]:
    return {b for (b,) in db.query(CodeIndex.branch).filter(CodeIndex.repository_id == repository_id, CodeIndex.keep_fresh.is_(True)).all()}


def forget_evicted(db: Session, repository_id: int, branches: list[str]) -> None:
    """Branches pushed out of the index window lose their rows (kept-fresh ones are never evicted)."""
    if not branches:
        return
    db.query(CodeIndex).filter(CodeIndex.repository_id == repository_id, CodeIndex.branch.in_(branches),
                               CodeIndex.keep_fresh.is_(False)).delete(synchronize_session=False)
    db.commit()


def daily_refresh(db: Session, now: datetime) -> list[int]:
    """Scheduler maintenance: once a day sync each repository with kept-fresh indexes (the sync then refreshes
    them); restart indexes left queued without an active run (after a restart or the 0035 migration)."""
    from app.services.jobs import active_run, enqueue

    started: list[int] = []
    repo_ids = {rid for (rid,) in db.query(CodeIndex.repository_id).filter(CodeIndex.keep_fresh.is_(True)).distinct().all()}
    for repo in db.query(Repository).filter(Repository.id.in_(repo_ids)).all() if repo_ids else []:
        kind = f"repo-sync-{repo.id}"
        if active_run(db, kind) or db.query(Run.id).filter(Run.kind == kind, Run.created_at >= now - DAILY).first():
            continue
        enqueue(db, kind, task="repo-sync", params={"repository_id": repo.id}, pipeline_id="codebase", trigger="maintenance", started_by="system")
        started.append(repo.id)
    for row in db.query(CodeIndex).filter(CodeIndex.status == "queued").all():
        if row.run_id and _run_active(db, row.run_id):
            continue
        repo = db.get(Repository, row.repository_id)
        if repo is not None and repo.id not in started:
            request(db, repo, row.branch, trigger="maintenance", started_by="system")
    return started


def out(row: CodeIndex, *, product: str = "") -> dict:
    return {
        "id": row.id, "repository_id": row.repository_id, "branch": row.branch, "keep_fresh": bool(row.keep_fresh),
        "product": row.branch == product, "status": row.status, "step": row.step or "", "sha": (row.sha or "")[:12],
        "file_count": row.file_count or 0, "module_count": row.module_count or 0, "error": row.error or "",
        "indexed_at": row.indexed_at.isoformat() if row.indexed_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
