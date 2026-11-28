"""Repositories: mirrors, product branch, release pattern, scopes, branch list and fetch status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from app.permissions import P, allowed, require
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.errors import error_detail
from app.auth import Principal, current_principal
from app.config import settings
from app.database import get_db
from app.models import Connection, Repository
from app.services import repos
from app.services.jobs import active_run, enqueue, job_out

router = APIRouter()


class RepositoryBody(BaseModel):
    name: str | None = None
    provider: str | None = None
    remote_url: str | None = None
    connection_id: int | None = None
    mode: str | None = None
    local_path: str | None = None
    default_branch: str | None = None
    product_branch: str | None = None
    release_pattern: str | None = None
    merge_format: str | None = None
    path_scopes: list[str] | str | None = None
    mainline_path_scopes: list[str] | str | None = None
    ui_path: str | None = None
    tracked: bool | None = None


def local_repos_allowed() -> bool:
    return not settings.is_production


def _repo(db: Session, repo_id: int) -> Repository:
    row = db.get(Repository, repo_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    return row


def _sync_kind(repo_id: int) -> str:
    return f"repo-sync-{repo_id}"


def _out(db: Session, repo: Repository, *, branches: bool = False) -> dict:
    run = active_run(db, _sync_kind(repo.id))
    return {**repos.repository_out(repo, branches=branches), "sync_run": job_out(run)}


@router.get("/repositories")
def list_repositories(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    rows = db.query(Repository).order_by(Repository.id).all()
    credentials = [
        {"id": c.id, "provider": c.provider, "name": c.name, "status": c.status}
        for c in db.query(Connection).filter(Connection.provider.in_(("bitbucket", "github", "gitlab"))).order_by(Connection.id).all()
    ]
    return {
        "repositories": [_out(db, row) for row in rows],
        "credentials": credentials,
        "egress_ip": repos.egress_ip(),
        "providers": list(repos.GIT_PROVIDERS),
        "merge_formats": list(repos.MERGE_FORMATS),
        "local_allowed": local_repos_allowed(),
        "can_edit": allowed(principal.role, P.REPOS),
    }


def _save(db: Session, body: RepositoryBody, repo: Repository | None, principal: Principal) -> Repository:
    data = body.model_dump(exclude_none=True)
    if data.get("mode") == "local" and not local_repos_allowed():
        raise HTTPException(status_code=400, detail="Local folders are only available on a self-hosted install. Connect a remote instead.")
    if data.get("connection_id"):
        conn = db.get(Connection, int(data["connection_id"]))
        if conn is None:
            raise HTTPException(status_code=422, detail="Unknown credential")
        data.setdefault("provider", conn.provider)
    try:
        return repos.save_repository(db, data, repo)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_detail(exc, 500)) from exc


def _start_sync(db: Session, repo: Repository, principal: Principal):
    return enqueue(db, _sync_kind(repo.id), task="repo-sync", params={"repository_id": repo.id}, pipeline_id="codebase", started_by=principal.email)


@router.post("/repositories")
def add_repository(body: RepositoryBody, principal: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    repo = _save(db, body, None, principal)
    run = _start_sync(db, repo, principal)
    return JSONResponse(status_code=201, content={**_out(db, repo), "sync_run": job_out(run)})


@router.get("/repositories/{repo_id}")
def repository_detail(repo_id: int, _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _out(db, _repo(db, repo_id), branches=True)


@router.patch("/repositories/{repo_id}")
def edit_repository(repo_id: int, body: RepositoryBody, principal: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    repo = _repo(db, repo_id)
    before = (repo.remote_url, repo.product_branch, repo.connection_id)
    repo = _save(db, body, repo, principal)
    if (repo.remote_url, repo.product_branch, repo.connection_id) != before:
        _start_sync(db, repo, principal)
    return _out(db, repo, branches=True)


@router.delete("/repositories/{repo_id}")
def remove_repository(repo_id: int, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    repos.delete_repository(db, _repo(db, repo_id))
    return {"ok": True}


@router.post("/repositories/{repo_id}/sync", dependencies=[Depends(require(P.REPOS))])
def sync_repository(repo_id: int, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    run = _start_sync(db, _repo(db, repo_id), principal)
    return JSONResponse(status_code=202, content=job_out(run))


@router.get("/repositories/{repo_id}/branches")
def repository_branches(repo_id: int, refresh: bool = False, q: str = "", _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    repo = _repo(db, repo_id)
    rows = repos.refresh_branch_cache(db, repo) if refresh and repos.git_dir(repo) else list(repo.branches_cache or [])
    if q:
        needle = q.lower()
        rows = [row for row in rows if needle in str(row.get("name", "")).lower()]
    return {
        "branches": rows,
        "product_branch": repos.product_branch(repo) if repos.git_dir(repo) else (repo.product_branch or repo.default_branch or ""),
        "release_pattern": repo.release_pattern,
        "last_fetch_at": repo.last_fetch_at.isoformat() if repo.last_fetch_at else None,
        "last_fetch_status": repo.last_fetch_status or "never",
        "last_fetch_error": repo.last_fetch_error or "",
    }


@router.post("/repositories/{repo_id}/test")
def test_repository(repo_id: int, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    """`git ls-remote` with the repository's credential: proves access without fetching."""
    repo = _repo(db, repo_id)
    if repo.mode == "local":
        path = repos.product_checkout_path(repo)
        ok = bool(path and (path / ".git").exists())
        return {"ok": ok, "status": "ok" if ok else "error", "message": "Local clone found." if ok else f"No git clone at {path}", "egress_ip": ""}
    import tempfile
    from pathlib import Path

    try:
        with repos.git_auth(db, repo) as (env, url):
            proc = repos.run_git(Path(tempfile.gettempdir()), "ls-remote", "--heads", "--", url, env=env, timeout=60)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_detail(exc, 500)) from exc
    if proc.returncode == 0:
        heads = len([line for line in (proc.stdout or "").splitlines() if line.strip()])
        return {"ok": True, "status": "ok", "message": f"Access confirmed: {heads} branches visible.", "egress_ip": repos.egress_ip()}
    raw = (proc.stderr or proc.stdout or "")
    status = repos.classify_fetch_error(raw)
    return {"ok": False, "status": status, "message": repos.explain_fetch_error(status, raw), "egress_ip": repos.egress_ip()}


# --- Codebase questions: projects and the branches kept indexed (Settings → Repositories) -----------------

class ProjectBody(BaseModel):
    name: str | None = None
    path: str | None = None
    description: str | None = None
    position: int | None = None


class KeptBranchBody(BaseModel):
    branch: str | None = None
    keep_fresh: bool | None = None


def _project_path(value: str) -> str:
    """A folder inside the repository: relative, no `..`, ends with "/"."""
    from pathlib import PurePosixPath

    text = (value or "").strip().strip("/")
    path = PurePosixPath(text)
    if not text or path.is_absolute() or ".." in path.parts or any(p.startswith(".") for p in path.parts) or len(text) > 290:
        raise HTTPException(status_code=422, detail="Use a folder inside the repository, such as services/billing.")
    return text + "/"


def _ask_setup(db: Session, repo: Repository) -> dict:
    from app.api.routers.code_ask import project_out
    from app.models import CodeIndex, RepositoryProject
    from app.services import code_index

    product = repos.product_branch(repo) if repos.git_dir(repo) else (repo.product_branch or repo.default_branch or "")
    indexes = db.query(CodeIndex).filter(CodeIndex.repository_id == repo.id).order_by(CodeIndex.branch).all()
    projects = db.query(RepositoryProject).filter(RepositoryProject.repository_id == repo.id).order_by(RepositoryProject.position, RepositoryProject.name).all()
    return {"repository_id": repo.id, "product_branch": product, "projects": [project_out(p) for p in projects],
            "indexes": sorted((code_index.out(i, product=product) for i in indexes), key=lambda i: (not i["product"], not i["keep_fresh"], i["branch"]))}


@router.get("/repositories/{repo_id}/ask-setup")
def ask_setup(repo_id: int, _: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return _ask_setup(db, _repo(db, repo_id))


@router.get("/repositories/{repo_id}/folders")
def repository_folders(repo_id: int, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    """Top folders of the indexed product branch, as project suggestions (needs a ready index)."""
    from app.services.source_index import top_folders

    repo = _repo(db, repo_id)
    branch = repos.product_branch(repo) if repos.git_dir(repo) else ""
    if not branch:
        return {"folders": []}
    with repos.use_repository(repo):
        try:
            return {"folders": top_folders(branch)}
        except Exception:
            return {"folders": []}


@router.post("/repositories/{repo_id}/projects", status_code=201)
def add_project(repo_id: int, body: ProjectBody, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from datetime import datetime

    from app.models import RepositoryProject

    repo = _repo(db, repo_id)
    name = " ".join((body.name or "").split())[:80]
    if not name:
        raise HTTPException(status_code=422, detail="Name the project.")
    if db.query(RepositoryProject).filter(RepositoryProject.repository_id == repo.id, RepositoryProject.name == name).first():
        raise HTTPException(status_code=409, detail=f"{name} already exists in this repository.")
    last = db.query(RepositoryProject).filter(RepositoryProject.repository_id == repo.id).count()
    db.add(RepositoryProject(repository_id=repo.id, name=name, path=_project_path(body.path or ""), description=(body.description or "").strip()[:400],
                             position=last, created_at=datetime.utcnow(), updated_at=datetime.utcnow()))
    db.commit()
    return _ask_setup(db, repo)


@router.patch("/repositories/{repo_id}/projects/{project_id}")
def edit_project(repo_id: int, project_id: int, body: ProjectBody, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from datetime import datetime

    from app.models import RepositoryProject

    repo = _repo(db, repo_id)
    row = db.get(RepositoryProject, project_id)
    if row is None or row.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="Project not found")
    if body.name is not None:
        name = " ".join(body.name.split())[:80]
        if not name:
            raise HTTPException(status_code=422, detail="Name the project.")
        clash = db.query(RepositoryProject).filter(RepositoryProject.repository_id == repo.id, RepositoryProject.name == name,
                                                   RepositoryProject.id != row.id).first()
        if clash:
            raise HTTPException(status_code=409, detail=f"{name} already exists in this repository.")
        row.name = name
    if body.path is not None:
        row.path = _project_path(body.path)
    if body.description is not None:
        row.description = body.description.strip()[:400]
    if body.position is not None:
        row.position = max(0, int(body.position))
    row.updated_at = datetime.utcnow()
    db.commit()
    return _ask_setup(db, repo)


@router.delete("/repositories/{repo_id}/projects/{project_id}")
def delete_project(repo_id: int, project_id: int, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from app.models import RepositoryProject

    repo = _repo(db, repo_id)
    row = db.get(RepositoryProject, project_id)
    if row is None or row.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="Project not found")
    db.delete(row)
    db.commit()
    return _ask_setup(db, repo)


@router.post("/repositories/{repo_id}/indexes", status_code=202)
def keep_branch(repo_id: int, body: KeptBranchBody, principal: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    """Index a branch for questions; `keep_fresh` (default on) re-indexes it whenever it moves."""
    from app.services import code_index

    repo = _repo(db, repo_id)
    try:
        code_index.request(db, repo, body.branch or "", keep_fresh=True if body.keep_fresh is None else body.keep_fresh,
                           started_by=principal.email, user_id=principal.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _ask_setup(db, repo)


@router.patch("/repositories/{repo_id}/indexes/{index_id}")
def edit_kept_branch(repo_id: int, index_id: int, body: KeptBranchBody, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from app.models import CodeIndex

    repo = _repo(db, repo_id)
    row = db.get(CodeIndex, index_id)
    if row is None or row.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="Index not found")
    if body.keep_fresh is not None:
        if not body.keep_fresh and row.branch == repos.product_branch(repo):
            raise HTTPException(status_code=422, detail="The product branch is always kept fresh.")
        row.keep_fresh = body.keep_fresh
        db.commit()
    return _ask_setup(db, repo)


@router.post("/repositories/{repo_id}/indexes/{index_id}/reindex", status_code=202)
def reindex_branch(repo_id: int, index_id: int, principal: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from app.models import CodeIndex
    from app.services import code_index

    repo = _repo(db, repo_id)
    row = db.get(CodeIndex, index_id)
    if row is None or row.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="Index not found")
    code_index.request(db, repo, row.branch, started_by=principal.email, user_id=principal.user_id)
    return _ask_setup(db, repo)


@router.delete("/repositories/{repo_id}/indexes/{index_id}")
def remove_index(repo_id: int, index_id: int, _: Principal = Depends(require(P.REPOS)), db: Session = Depends(get_db)):
    from app.models import CodeIndex
    from app.services import code_index

    repo = _repo(db, repo_id)
    row = db.get(CodeIndex, index_id)
    if row is None or row.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="Index not found")
    try:
        code_index.remove(db, row)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _ask_setup(db, repo)
