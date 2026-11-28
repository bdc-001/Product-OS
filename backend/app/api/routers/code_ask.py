"""Codebase questions (the Codebase page): ask a repository, branch and project in plain language.

Mounted with the Codebase module gate at view level for every method: asking reads the product, it does not
change it. Indexing a branch needs codebase.manage. Projects and the branches kept indexed are set in
Settings → Repositories (api/routers/repositories.py), never here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.clients.llm import require_ai_models
from app.api.pagination import Page, fetch
from app.auth import Principal, current_principal
from app.database import get_db
from app.errors import error_detail
from app.models import CodebaseAsk, CodeIndex, Repository, RepositoryProject
from app.permissions import P, allowed, require
from app.services import code_ask, code_index, repos

router = APIRouter()


class QuestionBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    repository_id: int
    branch: str = ""
    project_id: int | None = None
    parent_id: int | None = None


class FeedbackBody(BaseModel):
    value: str = ""  # up | down | "" (clear)


class IndexBody(BaseModel):
    repository_id: int
    branch: str = Field(min_length=1, max_length=200)


def project_out(row: RepositoryProject) -> dict:
    return {"id": row.id, "repository_id": row.repository_id, "name": row.name, "path": row.path, "description": row.description or "",
            "position": row.position or 0}


@router.get("/codebase/home")
def home(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """What the page can ask: each repository with its projects and indexed branches (set in Settings)."""
    from app.clients.llm import LLMClient, model_for

    repositories = db.query(Repository).order_by(Repository.tracked.desc(), Repository.id).all()
    projects = db.query(RepositoryProject).order_by(RepositoryProject.position, RepositoryProject.name).all()
    indexes = db.query(CodeIndex).order_by(CodeIndex.branch).all()
    out = []
    for repo in repositories:
        product = repos.product_branch(repo) if repos.git_dir(repo) else (repo.product_branch or repo.default_branch or "")
        out.append({
            "id": repo.id, "name": repo.name, "product_branch": product,
            "last_fetch_status": repo.last_fetch_status or "never",
            "projects": [project_out(p) for p in projects if p.repository_id == repo.id],
            "indexes": sorted((code_index.out(i, product=product) for i in indexes if i.repository_id == repo.id),
                              key=lambda i: (not i["product"], not i["keep_fresh"], i["branch"])),
        })
    return {"repositories": out, "can_index": allowed(principal.role, P.CODEBASE), "can_setup": allowed(principal.role, P.REPOS),
            "answers_ready": LLMClient(model=model_for("codebase_ask"), surface="codebase_ask").configured}


@router.post("/codebase/questions", dependencies=[Depends(require(P.CODEBASE_ASK)), Depends(require_ai_models)])
def ask_question(body: QuestionBody, db: Session = Depends(get_db)):
    try:
        row = code_ask.ask(db, question=body.question, repository_id=body.repository_id, branch=body.branch,
                           project_id=body.project_id, parent_id=body.parent_id)
    except code_ask.NotReady as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc
    return code_ask.ask_out(row, names=code_ask.names_for(db, [row]))


@router.get("/codebase/questions")
def list_questions(repository_id: int | None = None, mine: bool = True, page: Page = Depends(),
                   principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    """Questions newest first: the person's own (default) or everyone's; only the first question of a thread."""
    query = db.query(CodebaseAsk).filter(CodebaseAsk.parent_id.is_(None))
    if repository_id:
        query = query.filter(CodebaseAsk.repository_id == repository_id)
    if mine:
        query = query.filter(CodebaseAsk.created_by_user_id == principal.user_id)
    rows, next_offset = fetch(query.order_by(CodebaseAsk.id.desc()), page)
    names = code_ask.names_for(db, rows)
    return {"questions": [code_ask.ask_out(r, names=names) for r in rows], "next_offset": next_offset}


@router.get("/codebase/questions/{question_id}")
def question_thread(question_id: int, db: Session = Depends(get_db)):
    """A question with its follow-ups (the whole conversation, oldest first)."""
    row = db.get(CodebaseAsk, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found")
    root = row
    while root.parent_id:
        parent = db.get(CodebaseAsk, root.parent_id)
        if parent is None:
            break
        root = parent
    thread, frontier = [root], [root.id]
    while frontier and len(thread) < 30:
        children = db.query(CodebaseAsk).filter(CodebaseAsk.parent_id.in_(frontier)).order_by(CodebaseAsk.id).all()
        thread.extend(children)
        frontier = [c.id for c in children]
    names = code_ask.names_for(db, thread)
    return {"thread": [code_ask.ask_out(r, names=names) for r in thread]}


@router.post("/codebase/questions/{question_id}/feedback", dependencies=[Depends(require(P.CODEBASE_ASK))])
def question_feedback(question_id: int, body: FeedbackBody, db: Session = Depends(get_db)):
    row = db.get(CodebaseAsk, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found")
    if body.value not in ("", "up", "down"):
        raise HTTPException(status_code=422, detail="Feedback is up, down or empty.")
    row.feedback = body.value
    db.commit()
    return {"id": row.id, "feedback": row.feedback}


@router.post("/codebase/indexes", status_code=202)
def index_branch(body: IndexBody, principal: Principal = Depends(require(P.CODEBASE)), db: Session = Depends(get_db)):
    """Index another branch to ask it (not kept fresh; Settings decides which branches stay indexed)."""
    repo = db.get(Repository, body.repository_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")
    try:
        row = code_index.request(db, repo, body.branch, started_by=principal.email, user_id=principal.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return code_index.out(row, product=repos.product_branch(repo) if repos.git_dir(repo) else "")


@router.get("/codebase/indexes/{index_id}")
def index_status(index_id: int, db: Session = Depends(get_db)):
    row = db.get(CodeIndex, index_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Index not found")
    repo = db.get(Repository, row.repository_id)
    return code_index.out(row, product=repos.product_branch(repo) if repo is not None and repos.git_dir(repo) else "")
