"""Codebase questions for people who do not read code (the Codebase page).

A question is asked of one repository, one branch (its product branch unless someone picks another indexed
one) and optionally one project (a folder set in Settings → Repositories). The branch must have a ready code
index (services/code_index.py); answering never indexes or checks anything out.

Answering:
1. Search plan: the model turns the everyday question into the words a developer would have used in code
   (without a model: the question's own words).
2. Retrieval: matching code excerpts of the indexed branch, limited to the project's folder, plus the
   descriptions of the matching parts of the product (the index's folder map).
3. Answer: plain language for a non-technical reader (no file, function or code names), the steps of how it
   works, where a user finds it, and what the code did not show. The files it relied on are kept as sources
   for engineers, and only files that were actually retrieved can be cited.
A follow-up question carries the earlier questions and answers of its thread.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime

from sqlalchemy.orm import Session

from app.errors import error_detail
from app.models import CodebaseAsk, CodeIndex, Repository, RepositoryProject

log = logging.getLogger(__name__)

MAX_QUESTION = 1000
THREAD_DEPTH = 3

PLAN_PROMPT = """You help search the source code of {product} to answer a question from someone who does not
read code. Return JSON {{"terms": [...], "parts": [...]}}:
- terms: 8 to 16 words or identifiers a developer would have used in the code for the things the question is
  about: the everyday words, their technical synonyms, likely names of settings, screens, functions and
  fields (English, singular; camelCase or snake_case names welcome). Most specific first.
- parts: up to 4 names from `parts` (the parts of the product) most likely to hold the answer; [] if unsure.
"""

ANSWER_PROMPT = """You answer questions about how {product} works, for people who do not read code: marketing,
sales, support and product people. You get excerpts of {product}'s source code{scope}, a short description of
its parts, and sometimes the earlier questions of this conversation.

Write for them:
- Plain everyday language. Describe what a user or customer sees and can do, and what the product does for
  them. Translate code into behaviour ("an unanswered call is tried again up to 3 times", not
  "retry_count = 3"). Never name files, folders, functions, classes, variables, tables, endpoints, libraries
  or programming terms in answer, steps or where.
- Only what the excerpts show. Give numbers, limits, defaults and options only when the code shows them, and
  say "by default" for defaults. Never guess or fill gaps from general knowledge.
- If the excerpts do not answer the question, say so plainly in one or two sentences, and suggest a part of
  the product or a wording to try instead. Do not pad.

Be brief: people read this between other work.
Return JSON:
{{"answer": "the direct answer in 1 to 3 sentences, at most 70 words; no preamble, no repeating the question",
  "steps": ["only when the question asks how something works or happens: up to 4 steps, each at most 12 words; else []"],
  "where": ["where in the product a user finds or sets this, at most 2 items, each at most 10 words, using screen and menu names shown in the code's UI text; [] if the code does not show it"],
  "limits": "one short sentence on something important the code did not show; '' if nothing important",
  "sources": [{{"path": "an excerpt path from code", "note": "what it shows, in a few plain words"}}],
  "follow_ups": ["2 or 3 short natural next questions"]}}
Never repeat in steps or where what the answer already says.
"""


class NotReady(RuntimeError):
    """The branch has no ready code index yet."""


def _product(db: Session) -> str:
    from app.services.profile import load_profile

    profile = load_profile()
    return profile.get("product_name") or profile.get("company_name") or "the product"


def _words(question: str) -> list[str]:
    stop = {"how", "does", "what", "when", "where", "which", "who", "why", "the", "and", "for", "with", "can", "our", "are",
            "this", "that", "into", "from", "about", "there", "work", "works", "happen", "happens", "product", "customer", "user"}
    return [w for w in dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", question.lower())) if w not in stop][:16]


def _parts(index: dict, project: RepositoryProject | None) -> list[dict]:
    """The indexed branch's parts (top folders with their README description), within the project."""
    rows = index.get("modules") or []
    prefix = (project.path.strip("/") + "/") if project else ""
    out = []
    for row in rows:
        name = str(row.get("name") or "")
        if row.get("kind") == "monorepo":
            continue
        if prefix and not (name + "/").startswith(prefix.split("/")[0] + "/"):
            continue
        out.append({"name": name, "description": (row.get("summary") or "")[:300], "docs": (row.get("docs_excerpt") or "")[:1200]})
    return out[:60]


def _thread(db: Session, parent_id: int | None) -> list[dict]:
    chain: list[dict] = []
    current = db.get(CodebaseAsk, parent_id) if parent_id else None
    while current is not None and len(chain) < THREAD_DEPTH:
        chain.append({"question": current.question, "answer": current.answer[:1500]})
        current = db.get(CodebaseAsk, current.parent_id) if current.parent_id else None
    return list(reversed(chain))


def _clean_list(value, limit: int, length: int = 300) -> list[str]:
    if not isinstance(value, list):
        return []
    return [re.sub(r"\s+", " ", str(v)).strip()[:length] for v in value if str(v).strip()][:limit]


def ask(db: Session, *, question: str, repository_id: int, branch: str = "", project_id: int | None = None,
        parent_id: int | None = None) -> CodebaseAsk:
    from app.clients.llm import LLMClient, chat_json, model_for
    from app.services import repos
    from app.services.codebase import load_query_index
    from app.services.source_index import search_terms

    text = re.sub(r"\s+", " ", (question or "")).strip()[:MAX_QUESTION]
    if len(text) < 3:
        raise ValueError("Type a question about the product.")
    repo = db.get(Repository, int(repository_id or 0))
    if repo is None:
        raise LookupError("Choose a repository.")
    project = db.get(RepositoryProject, int(project_id)) if project_id else None
    if project is not None and project.repository_id != repo.id:
        raise LookupError("That project belongs to another repository.")
    parent = db.get(CodebaseAsk, int(parent_id)) if parent_id else None
    if parent_id and parent is None:
        raise LookupError("The earlier question was not found.")
    wanted = (branch or "").strip() or repos.product_branch(repo)
    index_row = db.query(CodeIndex).filter(CodeIndex.repository_id == repo.id, CodeIndex.branch == wanted).one_or_none()
    if index_row is None or index_row.status != "ready" or not index_row.sha:
        raise NotReady(f"{wanted} is not ready to answer questions yet." + (
            f" It is {index_row.status} ({index_row.step or 'waiting'})." if index_row and index_row.status in ("queued", "indexing")
            else " An admin can index it in Settings → Repositories."))

    product = _product(db)
    with repos.use_repository(repo):
        index = load_query_index(wanted) or {}
        parts = _parts(index, project)
        thread = _thread(db, parent.id if parent else None)
        llm = LLMClient(model=model_for("codebase_ask"), surface="codebase_ask")
        terms = _words(text)
        chosen_parts: list[str] = []
        if llm.configured:
            try:
                plan = chat_json("codebase_ask", PLAN_PROMPT.format(product=product),
                                 {"question": text, "earlier": thread, "parts": [{"name": p["name"], "description": p["description"]} for p in parts]},
                                 max_chars=12000, timeout=60)
                terms = _clean_list(plan.get("terms"), 16, 60) + [t for t in terms if t not in plan.get("terms", [])]
                names = {p["name"] for p in parts}
                chosen_parts = [p for p in _clean_list(plan.get("parts"), 4, 120) if p in names]
            except Exception as exc:
                log.warning("codebase search plan failed: %s", error_detail(exc))
        scope = project.path if project else ""
        hits = search_terms(wanted, terms, scope=scope, limit=14)
        if chosen_parts and len(hits) < 14:
            seen = {(h["path"], h["line"]) for h in hits}
            for part in chosen_parts:
                for hit in search_terms(wanted, terms, scope=part, limit=4):
                    if (hit["path"], hit["line"]) not in seen and len(hits) < 18:
                        hits.append(hit)
                        seen.add((hit["path"], hit["line"]))
    relevant_parts = [p for p in parts if p["name"] in chosen_parts] or parts[:8]
    known_paths = {h["path"] for h in hits} | {p["name"] for p in relevant_parts}

    details: dict = {"terms": terms[:16]}
    sources: list[dict] = []
    llm_used = False
    if llm.configured and (hits or relevant_parts):
        scope_text = f" (the {project.name} part of the {repo.name} repository)" if project else f" (the {repo.name} repository)"
        try:
            raw = chat_json("codebase_ask", ANSWER_PROMPT.format(product=product, scope=scope_text),
                            {"question": text, "earlier": thread, "parts": relevant_parts,
                             "code": [{"path": h["path"], "lines": f"{h['line']}-{h['end_line']}", "text": h["text"][:3500]} for h in hits]},
                            max_chars=60000, timeout=150)
            answer = str(raw.get("answer") or "").strip()[:1200]
            if answer:
                llm_used = True
                details.update(steps=_clean_list(raw.get("steps"), 4, 160), where=_clean_list(raw.get("where"), 2, 120),
                               limits=str(raw.get("limits") or "").strip()[:240], follow_ups=_clean_list(raw.get("follow_ups"), 3, 160))
                for item in raw.get("sources") or []:
                    path = str((item or {}).get("path") or "").split(":")[0].strip() if isinstance(item, dict) else ""
                    if path in known_paths and path not in {s["path"] for s in sources}:
                        sources.append({"path": path, "note": str(item.get("note") or "")[:240]})
        except Exception as exc:
            log.warning("codebase answer failed: %s", error_detail(exc))
    if not llm_used:
        answer = _fallback(text, hits, relevant_parts, llm.configured)
        sources = [{"path": h["path"], "note": f"Lines {h['line']}-{h['end_line']}"} for h in hits[:8]]
    if not sources:
        sources = [{"path": h["path"], "note": f"Lines {h['line']}-{h['end_line']}"} for h in hits[:6]]

    row = CodebaseAsk(question=text, answer=answer, citations=sources[:12], branch=wanted[:128], commit_sha=(index_row.sha or "")[:64],
                      llm_used=llm_used, repository_id=repo.id, project_id=project.id if project else None,
                      parent_id=parent.id if parent else None, details=details, feedback="", created_at=datetime.utcnow(), snapshot_id=0)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _fallback(question: str, hits: list[dict], parts: list[dict], configured: bool) -> str:
    if not configured:
        lead = "No AI model is set up for this workspace (Settings → Connections → AI models), so Loop cannot write an answer."
    else:
        lead = "Loop could not write an answer this time. Try again in a moment."
    if not hits:
        return lead + " Nothing in this part of the code matched the question either; try other words or another project."
    names = ", ".join(dict.fromkeys(h["path"].split("/")[0] for h in hits[:8]))
    return lead + f" The question matched code in: {names}. An engineer can open the sources below."


def ask_out(row: CodebaseAsk, *, names: dict | None = None) -> dict:
    names = names or {}
    details = row.details or {}
    return {
        "id": row.id, "question": row.question, "answer": row.answer, "branch": row.branch, "commit_sha": (row.commit_sha or "")[:12],
        "repository_id": row.repository_id, "repository": names.get(("repo", row.repository_id), ""),
        "project_id": row.project_id, "project": names.get(("project", row.project_id), ""),
        "parent_id": row.parent_id, "llm_used": bool(row.llm_used), "feedback": row.feedback or "",
        "steps": details.get("steps") or [], "where": details.get("where") or [], "limits": details.get("limits") or "",
        "follow_ups": details.get("follow_ups") or [], "sources": row.citations or [],
        "created_by_user_id": row.created_by_user_id, "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def names_for(db: Session, rows: list[CodebaseAsk]) -> dict:
    repo_ids = {r.repository_id for r in rows if r.repository_id}
    project_ids = {r.project_id for r in rows if r.project_id}
    out: dict = {}
    if repo_ids:
        out.update({("repo", i): n for i, n in db.query(Repository.id, Repository.name).filter(Repository.id.in_(repo_ids)).all()})
    if project_ids:
        out.update({("project", i): n for i, n in db.query(RepositoryProject.id, RepositoryProject.name).filter(RepositoryProject.id.in_(project_ids)).all()})
    return out
