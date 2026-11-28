"""Prepare deal: one worker run per deal (`sales-prepare:d<id>`, task `sales-prepare`) that recovers the deal's
sources, reads its evidence and writes its understanding (docs/sales-deal-desk-plan.md, phase 3). The outreach plan
(phase 4) joins as the last step.

Steps and what each needs:
- `recover` (mode "all"): services/sales_recovery.recover, every provider; a provider failure never stops the run.
- `history`: at least one accepted conversation (a transcript, an email, an upload or a note a person logged);
  CRM fields, calendar invites and public facts are not enough (`NoConversation` → a setup message, no retries).
- `understand`: skipped when the newest understanding was written from exactly the same evidence and is still
  current ("unchanged"; mode "regenerate" writes a new one anyway).
- `plan` (phase 4, services/sales_planning.py): the next outreach batch when `should_plan` says so (no plan, a newer
  understanding, the next batch asked for, or mode "plan" = plan again now). Mode "plan" skips recover and understand.

Each step is retried up to STEP_ATTEMPTS times on a passing service problem (BACKOFF seconds apart); setup problems
(no AI models, no conversation) are not retried. Failures open or bump an issue ticket (services/sales_issues.py);
a later success of the step resolves it. Stop raises RunCancelled at the next step update, so nothing is saved after
it.
"""

from __future__ import annotations

import logging
import time
from typing import Callable

from sqlalchemy.orm import Session

from app.models import SalesAssessment, SalesDeal
from app.services import sales_issues, sales_understanding

log = logging.getLogger(__name__)

MODES = ("all", "understand", "regenerate", "plan")
STEP_ATTEMPTS = 3
BACKOFF = (0, 10, 30)
StepFn = Callable[[str, dict], None]


class StepGaveUp(RuntimeError):
    """A step failed after its own retries; the run ends failed (the job runner must not run it all again)."""

    def __init__(self, step: str, message: str) -> None:
        super().__init__(message)
        self.step = step


def _classify(exc: BaseException) -> tuple[str, str, bool]:
    """(category, message people see, retryable). A model answer that stayed invalid after its repair, or a plan
    the deal changed under, is not retried here: the first needs a person, the second a new plan."""
    from app.clients.llm import AiNotConfigured
    from app.failures import capture
    from app.services.sales_planning import PlanConflict, PlanInvalid

    if isinstance(exc, sales_understanding.NoConversation):
        return "setup", str(exc), False
    if isinstance(exc, AiNotConfigured):
        return "setup", str(exc), False
    if isinstance(exc, (sales_understanding.UnderstandingInvalid, PlanInvalid, PlanConflict)):
        return "service", str(exc), False
    failure = capture(exc, "sales-prepare")
    return failure.category, failure.message, failure.category == "service"


def _attempt(db: Session, deal: SalesDeal, step_name: str, work: Callable[[], dict], step: StepFn, run_id: int | None,
             sleep=time.sleep) -> dict:
    """Run one step with retries; record or resolve its issue ticket. Raises the last error."""
    last: BaseException | None = None
    for attempt in range(STEP_ATTEMPTS):
        if attempt:
            step(step_name, {"status": "retrying", "attempt": attempt + 1})
            sleep(BACKOFF[min(attempt, len(BACKOFF) - 1)])
        try:
            result = work()
            sales_issues.resolve(db, deal.id, step_name)
            db.commit()
            return result
        except Exception as exc:
            db.rollback()
            last = exc
            category, message, retryable = _classify(exc)
            if category != "setup":
                log.warning("sales prepare step %s failed for deal %s (attempt %s): %s", step_name, deal.id, attempt + 1, message)
            if not retryable:
                break
    category, message, retryable = _classify(last)
    sales_issues.record(db, deal.id, step_name, message, category=category, retryable=retryable, run_id=run_id)
    db.commit()
    if category == "setup":
        raise last
    raise StepGaveUp(step_name, message) from last


def prepare(db: Session, deal_id: int, *, mode: str = "all", starter_id: int | None = None, run_id: int | None = None,
            set_step: StepFn | None = None, call=None, sleep=time.sleep) -> dict:
    from app import sales_mode

    def step(name: str, payload: dict) -> None:
        if set_step:
            set_step(name, payload)  # raises RunCancelled after Stop

    if not sales_mode.is_on(db):
        return {"ok": True, "status": "skipped", "reason": "The Sales section is off for this workspace."}
    deal = db.get(SalesDeal, deal_id)
    if deal is None:
        return {"ok": False, "status": "failed", "error": "The opportunity no longer exists."}
    mode = mode if mode in MODES else "all"
    result: dict = {"ok": True, "mode": mode, "steps": {}}

    if mode == "all":
        step("recover", {"status": "running"})
        from app.services.sales_recovery import recover

        recovered = recover(db, deal.id, starter_id=starter_id, run_id=run_id,
                            set_step=lambda name, payload: step("recover", {"status": "running", "provider": name, **{
                                k: v for k, v in payload.items() if k in ("status", "account", "query", "meeting")}}))
        result["steps"]["recover"] = {"status": recovered.get("status"), "counts": recovered.get("counts")}
        step("recover", {"status": recovered.get("status") or "done", "counts": recovered.get("counts")})

    try:
        if mode != "plan":
            understood = _understand_steps(db, deal, mode, step, run_id, call, sleep)
            result["steps"].update(understood)
        plan_step(db, deal, mode, step, run_id, call, sleep, result)
    except StepGaveUp as exc:
        # Ends failed with the message people see; its issue ticket is open. Not requeued by the job runner.
        result.update(ok=False, status="failed", error=str(exc), failed_step=exc.step)
        return result
    result["status"] = "done"
    return result


def _understand_steps(db: Session, deal: SalesDeal, mode: str, step: StepFn, run_id: int | None, call, sleep) -> dict:
    """history → understand. Returns their step results."""
    from app.clients.llm import model_for
    from app.failures import SetupRequired

    out: dict = {}
    step("history", {"status": "running"})
    if not sales_understanding.has_conversation(db, deal.id):
        exc = sales_understanding.NoConversation(
            "Add a conversation first: a meeting recording, an email, an uploaded transcript or a note of what the "
            "customer said. Meeting invites and CRM fields alone cannot show what the customer thinks.")
        sales_issues.record(db, deal.id, "history", str(exc), category="setup", run_id=run_id)
        db.commit()
        step("history", {"status": "blocked", "reason": str(exc)})
        raise SetupRequired(str(exc), code="sales_no_conversation")
    current_hash = sales_understanding.evidence_hash(db, deal.id)
    db.commit()
    latest = (db.query(SalesAssessment).filter(SalesAssessment.deal_id == deal.id)
              .order_by(SalesAssessment.version.desc()).first())
    if (mode != "regenerate" and latest is not None and latest.evidence_hash == current_hash
            and latest.status in ("draft", "accepted")):
        sales_issues.resolve(db, deal.id, "history")
        sales_issues.resolve(db, deal.id, "understand")
        db.commit()
        step("history", {"status": "done", "unchanged": True})
        step("understand", {"status": "done", "unchanged": True, "version": latest.version})
        out["understand"] = {"status": "unchanged", "version": latest.version}
        return out

    context = sales_understanding.deal_context(db, deal)
    holder: dict = {}

    def history() -> dict:
        passages, coverage = sales_understanding.evidence(db, deal, context, call=call, step=step)
        db.commit()  # digests are kept even when a later step fails
        holder["passages"], holder["coverage"] = passages, coverage
        return coverage

    coverage = _attempt(db, deal, "history", history, step, run_id, sleep=sleep)
    step("history", {"status": "done", **coverage})
    out["history"] = coverage

    step("understand", {"status": "running", "passages": coverage["passages"]})

    def understand() -> dict:
        clean, stats = sales_understanding.understand(db, deal, holder["passages"], context, call=call)
        step("understand", {"status": "saving"})  # the last point Stop can prevent the save
        assessment = sales_understanding.save(db, deal, clean, evidence_hash_at_start=current_hash, passages=holder["passages"],
                                              coverage={**holder["coverage"], **stats}, run_id=run_id, model=model_for(sales_understanding.SURFACE))
        db.commit()
        return {"version": assessment.version, "status": assessment.status, **stats}

    understood = _attempt(db, deal, "understand", understand, step, run_id, sleep=sleep)
    step("understand", {"status": "done", **understood})
    out["understand"] = understood
    return out


def plan_step(db: Session, deal: SalesDeal, mode: str, step: StepFn, run_id: int | None, call, sleep, result: dict) -> None:
    """The next outreach batch, when it is due (services/sales_planning.should_plan)."""
    from app.services import sales_planning

    db.refresh(deal)
    due, why = sales_planning.should_plan(db, deal, forced=mode == "plan")
    if not due:
        step("plan", {"status": "skipped", "reason": why})
        result["steps"]["plan"] = {"status": "skipped", "reason": why}
        return
    step("plan", {"status": "running"})
    by = ""
    def work() -> dict:
        try:
            return _commit(db, sales_planning.plan_deal(db, deal, forced=mode == "plan", run_id=run_id, call=call, step=step, by=by))
        except sales_planning.PlanConflict as exc:
            db.rollback()
            return {"decision": "conflict", "reason": str(exc)}  # not a failure: someone was working on the deal

    planned = _attempt(db, deal, "plan", work, step, run_id, sleep=sleep)
    step("plan", {"status": "done", **{k: v for k, v in planned.items() if k != "at"}})
    result["steps"]["plan"] = planned


def _commit(db: Session, value: dict) -> dict:
    db.commit()
    return value
