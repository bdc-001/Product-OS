"""Daily retention: operational and copied data expires; cited, starred and latest rows stay."""

import uuid
from datetime import datetime, timedelta

from app import context
from app.database import SessionLocal
from app.models import (
    CliqMessage, CodebaseModule, CodebaseSnapshot, CompetitorSignal, Correlation, IssueChange, JiraIssue, LlmUsage,
    MarketSignal, Prd, PricingSnapshot, UsageDaily,
)
from app.services import retention

NOW = datetime.utcnow()
OLD = NOW - timedelta(days=400)


def _ids(db, model, ids):
    return {row.id for row in db.query(model).filter(model.id.in_(ids)).all()}


def test_policies_remove_old_rows_and_keep_what_is_cited_starred_or_latest():
    tag = uuid.uuid4().hex[:6]
    db = SessionLocal()
    try:
        usage = [LlmUsage(surface=tag, model="m", created_at=OLD), LlmUsage(surface=tag, model="m", created_at=NOW)]
        msgs = [CliqMessage(chat_id=tag, message_id="1", timestamp=OLD), CliqMessage(chat_id=tag, message_id="2", timestamp=NOW),
                CliqMessage(chat_id=tag, message_id="3", timestamp=None)]
        issues = [JiraIssue(issue_key=f"OLD-{tag}", archived_at=OLD), JiraIssue(issue_key=f"CITE-{tag}", archived_at=OLD),
                  JiraIssue(issue_key=f"LIVE-{tag}", archived_at=None)]
        changes = [IssueChange(issue_key="X-1", change_type="status", changed_at=OLD), IssueChange(issue_key="X-1", change_type="status", changed_at=NOW)]
        signals = [CompetitorSignal(title=tag, seen_at=OLD), CompetitorSignal(title=tag, seen_at=OLD, starred=True),
                   MarketSignal(category="industry", title=tag, seen_at=OLD)]
        pricing = [PricingSnapshot(competitor_id=9001, fetched_at=OLD, changed=False), PricingSnapshot(competitor_id=9001, fetched_at=OLD, changed=True),
                   PricingSnapshot(competitor_id=9001, fetched_at=OLD + timedelta(days=1), changed=False)]
        db.add_all(usage + msgs + issues + changes + signals + pricing)
        db.add(Prd(title="cites a ticket", issue_keys=[f"CITE-{tag}"]))
        db.commit()
        db.add(Correlation(issue_key="X-1", message_id=msgs[0].id))
        db.commit()
        ids = {name: [row.id for row in rows] for name, rows in
               dict(usage=usage, msgs=msgs, issues=issues, changes=changes, pricing=pricing).items()}
        ids["comp"] = [signals[0].id, signals[1].id]
        ids["market"] = [signals[2].id]
    finally:
        db.close()

    results = retention.run_retention(NOW)
    assert all(count >= 0 for count in results.values()), results

    db = SessionLocal()
    try:
        assert _ids(db, LlmUsage, ids["usage"]) == {ids["usage"][1]}
        assert _ids(db, CliqMessage, ids["msgs"]) == {ids["msgs"][1], ids["msgs"][2]}
        assert db.query(Correlation).filter(Correlation.message_id == ids["msgs"][0]).count() == 0
        assert _ids(db, JiraIssue, ids["issues"]) == {ids["issues"][1], ids["issues"][2]}
        assert _ids(db, IssueChange, ids["changes"]) == {ids["changes"][1]}
        assert _ids(db, CompetitorSignal, ids["comp"]) == {ids["comp"][1]}
        assert _ids(db, MarketSignal, ids["market"]) == set()
        # The changed snapshot and the competitor's latest stay; the older unchanged one goes.
        assert _ids(db, PricingSnapshot, ids["pricing"]) == {ids["pricing"][1], ids["pricing"][2]}
    finally:
        db.close()


def test_only_the_latest_codebase_snapshots_stay_unless_cited():
    db = SessionLocal()
    try:
        repo = 70000 + int(uuid.uuid4().int % 1000)
        snaps = [CodebaseSnapshot(repository_id=repo, branch=f"b{i}") for i in range(8)]
        db.add_all(snaps)
        db.commit()
        db.add_all([CodebaseModule(snapshot_id=s.id, name="svc") for s in snaps])
        db.add(Prd(title="pinned", snapshot_id=snaps[0].id))
        db.commit()
        ids = [s.id for s in snaps]
    finally:
        db.close()
    retention.run_retention(NOW)
    db = SessionLocal()
    try:
        left = _ids(db, CodebaseSnapshot, ids)
        assert left == set(ids[-5:]) | {ids[0]}
        assert {m.snapshot_id for m in db.query(CodebaseModule).filter(CodebaseModule.snapshot_id.in_(ids)).all()} == left
    finally:
        db.close()


def test_zero_keeps_data_forever(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings._base, "retention_llm_usage_days", 0)
    db = SessionLocal()
    try:
        row = LlmUsage(surface="forever", model="m", created_at=OLD)
        db.add(row)
        db.commit()
        rid = row.id
    finally:
        db.close()
    retention.run_retention(NOW)
    db = SessionLocal()
    try:
        assert db.get(LlmUsage, rid) is not None
    finally:
        db.close()


def test_llm_calls_roll_up_into_daily_totals():
    from app.clients.llm import _record_usage

    surface = f"roll-{uuid.uuid4().hex[:6]}"
    _record_usage(surface, "gpt-x", {"prompt_tokens": 10, "completion_tokens": 5})
    _record_usage(surface, "gpt-x", {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})
    db = SessionLocal()
    try:
        row = db.query(UsageDaily).filter(UsageDaily.surface == surface).one()
        assert (row.calls, row.prompt_tokens, row.completion_tokens, row.total_tokens) == (2, 11, 6, 17)
        assert row.workspace_id == context.current_workspace_id()
    finally:
        db.close()


def test_scheduler_reads_only_due_schedules_and_reschedules_on_change():
    from app.models import PipelineConfig
    from app.pipelines import scheduler

    db = SessionLocal()
    try:
        config = db.query(PipelineConfig).filter(PipelineConfig.pipeline_id == "market-watch").one()
        config.schedule, config.schedule_enabled, config.enabled = "0 8 * * *", True, True
        config.last_fired_at = NOW
        db.commit()
        cid = config.id
    finally:
        db.close()
    scheduler.due_configs(NOW)
    db = SessionLocal()
    try:
        config = db.get(PipelineConfig, cid)
        assert config.next_fire_at is not None and config.next_fire_at > NOW
        config.schedule = "30 9 * * *"
        db.commit()
        assert db.get(PipelineConfig, cid).next_fire_at is None
    finally:
        db.close()
    assert cid not in [c for _, c, _ in scheduler.due_configs(NOW)]
    assert cid in [c for _, c, _ in scheduler.due_configs(NOW + timedelta(days=2))]
