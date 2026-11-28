"""Who created what, and per-user Copilot conversations."""

import uuid

from app import context
from app.database import SessionLocal
from app.models import CopilotMessage, CopilotPlan, DailyNote, LlmUsage, UsageDaily


def _as(user_id):
    return context.use(context.current().child(user_id=user_id))


def test_new_rows_record_the_signed_in_user_and_explicit_values_win():
    db = SessionLocal()
    try:
        with _as(41):
            note = DailyNote(day="2026-10-15", title="mine")
            other = DailyNote(day="2026-10-15", title="set", created_by_user_id=7)
            db.add_all([note, other])
            db.commit()
            assert note.created_by_user_id == 41 and other.created_by_user_id == 7
        with _as(None):
            background = DailyNote(day="2026-10-15", title="job")
            db.add(background)
            db.commit()
        assert background.created_by_user_id is None
    finally:
        db.close()


def test_usage_is_counted_per_user():
    from app.clients.llm import _record_usage

    surface = f"per-user-{uuid.uuid4().hex[:6]}"
    with _as(41):
        _record_usage(surface, "m", {"prompt_tokens": 1, "completion_tokens": 1})
    with _as(42):
        _record_usage(surface, "m", {"prompt_tokens": 1, "completion_tokens": 1})
    with _as(None):
        _record_usage(surface, "m", {"prompt_tokens": 1, "completion_tokens": 1})
    db = SessionLocal()
    try:
        assert sorted(r.user_id for r in db.query(UsageDaily).filter(UsageDaily.surface == surface)) == [0, 41, 42]
        assert sorted((r.user_id or 0) for r in db.query(LlmUsage).filter(LlmUsage.surface == surface)) == [0, 41, 42]
    finally:
        db.close()


def test_each_user_sees_only_their_own_copilot_chats():
    from app.services import copilot

    db = SessionLocal()
    try:
        with _as(41):
            mine = CopilotPlan(prompt="mine")
            db.add(mine)
            copilot._append_turn(db, {"role": "user", "text": "hello from 41"})
        with _as(42):
            theirs = CopilotPlan(prompt="theirs")
            db.add(theirs)
            db.commit()
            copilot._append_turn(db, {"role": "user", "text": "hello from 42"})
        with _as(None):
            legacy = CopilotPlan(prompt="old shared")
            db.add(legacy)
            db.commit()
        with _as(41):
            out = copilot.thread_out(db)
            prompts = {p["prompt"] for p in out["plans"]}
            assert "mine" in prompts and "old shared" in prompts and "theirs" not in prompts
            assert [t["text"] for t in out["turns"]][-1] == "hello from 41"
            assert all(t["text"] != "hello from 42" for t in out["turns"])
            assert copilot.get_plan(db, theirs.id) is None
            assert copilot.get_plan(db, mine.id) is not None
        assert db.query(CopilotMessage).filter(CopilotMessage.user_id == 42).count() >= 1
    finally:
        db.close()
