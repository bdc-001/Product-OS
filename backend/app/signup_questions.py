"""The "About you" questions asked when a workspace is created by sign-up (AC-4622).

They are for qualifying only: the product works the same for every answer. The answers are stored on the
workspace (`workspaces.signup_profile`) and shown to internal staff in the console. One list here serves the
sign-up page (GET /api/auth/workspace-setup) and the server check (POST /api/auth/workspaces).
"""

from __future__ import annotations

from datetime import datetime

QUESTIONS: dict[str, dict] = {
    "role": {"label": "Your role", "multiple": False, "required": True, "options": [
        ("product_marketing", "Product marketing"), ("product_manager", "Product manager"), ("marketing", "Marketing"),
        ("founder", "Founder / leadership"), ("engineering", "Engineering"), ("sales", "Sales"), ("other", "Other")]},
    "company_size": {"label": "Company size", "multiple": False, "required": True, "options": [
        ("1-10", "1–10"), ("11-50", "11–50"), ("51-200", "51–200"), ("201-1000", "201–1,000"), ("1000+", "1,000+")]},
    "reasons": {"label": "Main reason for choosing Loop", "multiple": True, "required": True, "options": [
        ("release_notes", "Release notes without manual writing"), ("launch_content", "Launch content from shipped features"),
        ("product_videos", "Product videos"), ("keep_updated", "Keep sales and customers up to date"),
        ("market_watch", "Competitor and market watch"), ("exploring", "Just exploring"), ("other", "Other")]},
    "heard_from": {"label": "How did you hear about Loop?", "multiple": False, "required": False, "options": [
        ("search", "Search"), ("linkedin", "LinkedIn"), ("referral", "Friend or colleague"), ("event", "Event"), ("other", "Other")]},
}


class AnswerRejected(ValueError):
    """An answer is missing or not one of the choices; the message says which question."""


def questions_out() -> list[dict]:
    return [{"id": key, "label": q["label"], "multiple": q["multiple"], "required": q["required"],
             "options": [{"id": oid, "label": label} for oid, label in q["options"]]} for key, q in QUESTIONS.items()]


def clean_answers(raw: dict | None, user_id: int | None = None) -> dict:
    """Checked answers, ready to store. Unknown keys are dropped; a required question without an answer, or a
    value that is not one of its choices, raises AnswerRejected."""
    raw = raw or {}
    out: dict = {}
    for key, q in QUESTIONS.items():
        allowed = {oid for oid, _label in q["options"]}
        value = raw.get(key)
        if q["multiple"]:
            picked = [str(v) for v in (value or []) if str(v)] if isinstance(value, list) else []
            picked = list(dict.fromkeys(picked))  # no duplicates, order kept
            if any(v not in allowed for v in picked):
                raise AnswerRejected(f"Choose \"{q['label']}\" from the list.")
            if picked:
                out[key] = picked
        else:
            text = str(value or "").strip()
            if text and text not in allowed:
                raise AnswerRejected(f"Choose \"{q['label']}\" from the list.")
            if text:
                out[key] = text
        if q["required"] and key not in out:
            raise AnswerRejected(f"Answer \"{q['label']}\".")
    out["answered_at"] = datetime.utcnow().isoformat()
    if user_id:
        out["answered_by_user_id"] = user_id
    return out


def labels(answers: dict | None) -> dict:
    """The stored answers as people read them (the internal console)."""
    answers = answers or {}
    out = {}
    for key, q in QUESTIONS.items():
        names = dict(q["options"])
        value = answers.get(key)
        if isinstance(value, list):
            out[key] = [names.get(v, v) for v in value]
        elif value:
            out[key] = names.get(value, value)
    return out
