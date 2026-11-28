from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from app.clients.llm import require_ai_models
from app.permissions import P, require
from app.api.pagination import Page, fetch
from sqlalchemy.orm import Session

from app.errors import error_detail
from app.api.common import CopilotPlanBody, CopilotRunBody, CopilotUndoBody
from app.database import get_db
from app.services.copilot import (
    MAX_IMAGE_BYTES,
    get_plan,
    list_mentions,
    plan_copilot,
    resolve_copilot_image,
    run_copilot,
    store_copilot_image,
    thread_out,
    undo_copilot,
)

router = APIRouter()


@router.get("/copilot/mentions")
def copilot_mentions(q: str = "", db: Session = Depends(get_db)):
    return list_mentions(db, q)


@router.get("/copilot/thread")
def copilot_thread(db: Session = Depends(get_db)):
    return thread_out(db)


@router.get("/copilot/plans/{plan_id}")
def copilot_plan_get(plan_id: int, db: Session = Depends(get_db)):
    row = get_plan(db, plan_id)
    if not row:
        raise HTTPException(status_code=404, detail="Plan not found")
    return row


@router.post("/copilot/plan", dependencies=[Depends(require(P.CONTENT)), Depends(require_ai_models)])
def copilot_plan(body: CopilotPlanBody, db: Session = Depends(get_db)):
    try:
        return plan_copilot(
            db,
            prompt=body.prompt or "",
            document_ids=body.document_ids,
            note_ids=body.note_ids,
            prototype_ids=body.prototype_ids,
            parent_plan_id=body.parent_plan_id,
            code_scope=body.code_scope,
            notes=body.notes or "",
            branch=body.branch or "",
            ticket_keys=body.ticket_keys or [],
            people=body.people or [],
            image_ids=body.image_ids or [],
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/copilot/run", dependencies=[Depends(require(P.CONTENT))])
def copilot_run(body: CopilotRunBody, db: Session = Depends(get_db)):
    if not body.approved:
        raise HTTPException(status_code=403, detail="Approve the plan before any Jira change.")
    try:
        return run_copilot(
            db,
            plan_id=body.plan_id,
            approved=True,
            action_ids=body.action_ids or [],
            overrides=body.overrides or {},
        )
    except RuntimeError as exc:
        message = str(exc)
        code = 403 if "Approve" in message else 400
        raise HTTPException(status_code=code, detail=message) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=error_detail(exc, 500)) from exc


@router.post("/copilot/undo", dependencies=[Depends(require(P.CONTENT))])
def copilot_undo(body: CopilotUndoBody, db: Session = Depends(get_db)):
    try:
        return undo_copilot(db, body.plan_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc


@router.post("/copilot/files", dependencies=[Depends(require(P.CONTENT))])
async def copilot_upload(file: UploadFile = File(...)):
    data = await file.read(MAX_IMAGE_BYTES + 1)  # never buffer more than the limit plus one byte
    try:
        return store_copilot_image(original_name=file.filename or "attachment.png", data=data)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=error_detail(exc, 500)) from exc


@router.get("/copilot/files/{file_id}")
def copilot_file(file_id: str):
    try:
        path, meta = resolve_copilot_image(file_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc, 500)) from exc
    return FileResponse(path, media_type=meta.get("mime") or "application/octet-stream", filename=meta.get("name") or file_id)

@router.get("/copilot/conversations")
def conversations(page: Page = Depends(), db: Session = Depends(get_db)):
    from app.models import CopilotPlan
    from app.services.copilot import visible_plans
    query = db.query(CopilotPlan.id, CopilotPlan.parent_plan_id, CopilotPlan.prompt, CopilotPlan.notes, CopilotPlan.needs_confirm, CopilotPlan.status)
    rows, next_offset = fetch(visible_plans(query).order_by(CopilotPlan.id.desc()), page)  # only the user's own chats
    return {"id": 0, "turns": [], "next_offset": next_offset, "plans": [{"id": r.id, "parent_plan_id": r.parent_plan_id, "prompt": r.prompt[:240], "notes": r.notes[:240], "needs_confirm": r.needs_confirm, "status": r.status} for r in rows]}
