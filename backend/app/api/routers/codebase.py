from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from app.clients.llm import require_ai_models
from app.api.repository_scope import repository_scope
from app.auth import Principal
from app.permissions import P, allowed, require
from app.api.pagination import Page, slice_rows
from sqlalchemy.orm import Session

from app.errors import error_detail
from app.api.common import CodebaseAskBody, CodebaseIndexBody
from app.auth import Principal
from app.database import get_db
from app.services.codebase import (
    ask_codebase,
    build_query_index,
    get_query_index,
    list_asks,
    list_recent_branches,
    refresh_live_summary,
    snapshot_out,
)
from app.services.jobs import enqueue, job_out
from app.services.profile import save_profile

# ?repository=<id>: the repository this page works on (its selector).
router = APIRouter(dependencies=[Depends(repository_scope)])



def _repository_param() -> dict:
    """The repository this request works on, passed to its background run (the worker runs it there)."""
    from app.config import settings

    rid = int(settings.repository_id or 0)
    return {"repository_id": rid} if rid else {}

@router.get("/codebase/status")
def codebase_status(db: Session = Depends(get_db)):
    return snapshot_out(db)


@router.get("/codebase/asks")
def codebase_asks(page: Page = Depends(), db: Session = Depends(get_db)):
    asks = list_asks(db, limit=page.limit + 1, offset=page.offset)
    rows, next_offset = slice_rows(asks, page, fetched_from_offset=True)
    return {"asks": rows, "next_offset": next_offset}


@router.post("/codebase/branches")
def codebase_branches(fetch: bool = True, principal: Principal = Depends(require(P.CONTENT))):
    # Listing known branches is read-only (the Codebase page loads it); fetching from the remote is not.
    if fetch and not allowed(principal.role, P.CODEBASE):
        raise HTTPException(status_code=403, detail="Only workspace admins fetch from the repository.")
    try:
        return list_recent_branches(fetch=fetch)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/codebase/index", dependencies=[Depends(require(P.CODEBASE))])
def codebase_index(body: CodebaseIndexBody, db: Session = Depends(get_db)):
    job = enqueue(db, "index", params={"branch": (body.branch or "").strip(), "pull": body.pull, **_repository_param()})
    return JSONResponse(status_code=202, content=job_out(job))


@router.get("/codebase/query-index")
def codebase_query_get(branch: str = ""):
    return get_query_index(branch)


@router.post("/codebase/query-index", dependencies=[Depends(require(P.CODEBASE))])
def codebase_query_build(body: CodebaseIndexBody):
    try:
        return build_query_index((body.branch or "").strip())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/codebase/ask", dependencies=[Depends(require(P.CONTENT)), Depends(require_ai_models)])
def codebase_ask(body: CodebaseAskBody, db: Session = Depends(get_db)):
    try:
        return ask_codebase(db, body.question, branch=(body.branch or "").strip())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/codebase/data-branch")
def codebase_data_branch(body: CodebaseIndexBody, _: Principal = Depends(require(P.CODEBASE)), db: Session = Depends(get_db)):
    branch = (body.branch or "").strip()
    save_profile({"data_branch": branch})
    out = snapshot_out(db)
    out["data_branch"] = branch
    return out


@router.post("/codebase/live", dependencies=[Depends(require(P.CONTENT)), Depends(require_ai_models)])
def codebase_live(db: Session = Depends(get_db)):
    try:
        return refresh_live_summary(db)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/codebase/update", dependencies=[Depends(require(P.CODEBASE))])
def codebase_update(pull: bool = True, db: Session = Depends(get_db)):
    """Queue an index run of the current branch. The run waits for the product-checkout lock (a
    release job can hold it for minutes), so the work never blocks a web request."""
    job = enqueue(db, "index", task="index", params={"branch": "", "pull": pull, **_repository_param()})
    return JSONResponse(status_code=202, content=job_out(job))

@router.get("/codebase/source-index")
def source_status(branch: str):
    from app.services.source_index import status
    return status(branch)

@router.post("/codebase/source-index", dependencies=[Depends(require(P.CODEBASE))])
def source_build(body: CodebaseIndexBody, db: Session = Depends(get_db)):
    return JSONResponse(status_code=202, content=job_out(enqueue(db, "source-index", params={"branch": body.branch, **_repository_param()})))

@router.get("/codebase/source-search")
def source_search(branch: str, q: str, scope: str = ""):
    from app.services.source_index import search
    try: return search(branch, q, scope)
    except (RuntimeError, FileNotFoundError) as exc: raise HTTPException(400, str(exc)) from exc

@router.get("/codebase/source-file")
def source_file(branch: str, path: str, line: int = 1):
    from fastapi.responses import PlainTextResponse
    from app.services.source_index import allowed
    from app.services.codebase import codebase_root, resolve_branch_ref, _git
    if not allowed(path): raise HTTPException(400, "This path is not available for source reading")
    try:
        root = codebase_root()
        _, _, sha = resolve_branch_ref(root, branch)
        data = _git(root, "show", f"{sha}:{path}")
        if data.returncode: raise HTTPException(404, "Source file not found")
        lines = data.stdout.splitlines()
        start = max(0,line - 20)
        return PlainTextResponse(f"{path} @ {sha}\n\n" + "\n".join(f"{i+1}: {text}" for i,text in enumerate(lines) if start<=i<start+240))
    except RuntimeError as exc: raise HTTPException(400, str(exc)) from exc
