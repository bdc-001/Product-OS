"""Daily data retention, across all workspaces (started by the scheduler leader).

Operational and copied data expires, business data stays. Never pruned here:
features, campaigns, PRDs, notes, prototypes, documents, release jobs and packs, and the audit log.

| Data | Kept | Setting |
| --- | --- | --- |
| Finished runs (queued/running never) | 90 days | RETENTION_RUNS_DAYS |
| Per-call LLM usage (`usage_daily` totals stay) | 90 days | RETENTION_LLM_USAGE_DAYS |
| Cliq messages (and their ticket links) | 90 days | RETENTION_CLIQ_DAYS |
| Jira tickets archived from the sync, unless a PRD cites them | 180 days after archiving | RETENTION_JIRA_ARCHIVED_DAYS |
| Jira change history | 180 days | RETENTION_ISSUE_CHANGES_DAYS |
| Competitor and market signals, unless starred | 365 days | RETENTION_SIGNALS_DAYS |
| Unchanged pricing snapshots (changes and each competitor's latest stay) | 90 days | RETENTION_PRICING_DAYS |
| Codebase snapshots and modules: latest N per repository, plus any a PRD/pack/job/ask cites | 5 | RETENTION_SNAPSHOTS_KEEP |

A setting of 0 keeps that data forever.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import func, true

from app import context
from app.config import settings
from app.database import SessionLocal

log = logging.getLogger(__name__)

BATCH = 5000


def _setting(name: str) -> int:
    try:
        return max(0, int(settings.env_value(name) or 0))
    except (TypeError, ValueError):
        return 0


def _cutoff(name: str, now: datetime) -> datetime | None:
    days = _setting(name)
    return now - timedelta(days=days) if days else None


def _delete_batches(db, model, *criteria, also=None) -> int:
    """Delete rows matching `criteria` in batches; `also(ids)` removes dependent rows first."""
    deleted = 0
    while True:
        ids = [row.id for row in db.query(model.id).filter(*criteria).order_by(model.id).limit(BATCH).all()]
        if not ids:
            return deleted
        if also:
            also(ids)
        db.query(model).filter(model.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
        deleted += len(ids)


def prune_runs(db, now: datetime) -> int:
    from app.models import Run

    cutoff = _cutoff("retention_runs_days", now)
    return _delete_batches(db, Run, Run.created_at < cutoff, ~Run.status.in_(("queued", "running"))) if cutoff else 0


def prune_llm_usage(db, now: datetime) -> int:
    from app.models import LlmUsage

    cutoff = _cutoff("retention_llm_usage_days", now)
    return _delete_batches(db, LlmUsage, LlmUsage.created_at < cutoff) if cutoff else 0


def prune_cliq(db, now: datetime) -> int:
    from app.models import CliqMessage, Correlation

    cutoff = _cutoff("retention_cliq_days", now)
    if not cutoff:
        return 0

    def links(ids):
        db.query(Correlation).filter(Correlation.message_id.in_(ids)).delete(synchronize_session=False)

    return _delete_batches(db, CliqMessage, CliqMessage.timestamp.isnot(None), CliqMessage.timestamp < cutoff, also=links)


def prune_jira(db, now: datetime) -> int:
    from app.models import IssueChange, JiraIssue, Prd

    deleted = 0
    cutoff = _cutoff("retention_jira_archived_days", now)
    if cutoff:
        # A PRD keeps the tickets it cites, from its owner's own board.
        cited: dict[tuple[int, int], set[str]] = {}
        for workspace_id, owner, key, keys in db.query(Prd.workspace_id, Prd.owner_user_id, Prd.issue_key, Prd.issue_keys).all():
            bucket = cited.setdefault((workspace_id, owner), set())
            bucket.update(k for k in [key, *(keys if isinstance(keys, list) else [])] if isinstance(k, str) and k)
        keep = [row.id for row in db.query(JiraIssue.id, JiraIssue.workspace_id, JiraIssue.owner_user_id, JiraIssue.issue_key)
                .filter(JiraIssue.archived_at < cutoff).all()
                if row.issue_key in cited.get((row.workspace_id, row.owner_user_id), ())]
        deleted += _delete_batches(db, JiraIssue, JiraIssue.archived_at.isnot(None), JiraIssue.archived_at < cutoff,
                                   ~JiraIssue.id.in_(keep) if keep else true())
    cutoff = _cutoff("retention_issue_changes_days", now)
    if cutoff:
        deleted += _delete_batches(db, IssueChange, IssueChange.changed_at.isnot(None), IssueChange.changed_at < cutoff)
    return deleted


def prune_signals(db, now: datetime) -> int:
    from app.models import CompetitorSignal, MarketSignal, PricingSnapshot

    deleted = 0
    cutoff = _cutoff("retention_signals_days", now)
    if cutoff:
        deleted += _delete_batches(db, CompetitorSignal, CompetitorSignal.seen_at < cutoff, CompetitorSignal.starred.is_(False))
        deleted += _delete_batches(db, MarketSignal, MarketSignal.seen_at < cutoff, MarketSignal.starred.is_(False))
    cutoff = _cutoff("retention_pricing_days", now)
    if cutoff:
        # Change detection compares with each competitor's latest snapshot: never delete that one.
        latest = db.query(func.max(PricingSnapshot.id)).group_by(PricingSnapshot.workspace_id, PricingSnapshot.competitor_id)
        deleted += _delete_batches(db, PricingSnapshot, PricingSnapshot.fetched_at < cutoff, PricingSnapshot.changed.is_(False),
                                   ~PricingSnapshot.id.in_(latest.scalar_subquery()))
    return deleted


def prune_snapshots(db, now: datetime) -> int:
    from app.models import CodebaseAsk, CodebaseModule, CodebaseSnapshot, Prd, ReleaseJob, ReleasePack

    keep_count = _setting("retention_snapshots_keep")
    if not keep_count:
        return 0
    S = CodebaseSnapshot
    rank = func.row_number().over(partition_by=(S.workspace_id, S.repository_id), order_by=S.id.desc()).label("rank")
    ranked = db.query(S.id.label("id"), rank).subquery()
    old = [row.id for row in db.query(ranked.c.id).filter(ranked.c.rank > keep_count).all()]
    if not old:
        return 0
    cited = set()
    for model in (Prd, ReleasePack, ReleaseJob, CodebaseAsk):
        cited.update(sid for (sid,) in db.query(model.snapshot_id).filter(model.snapshot_id.in_(old)).distinct().all())
    doomed = [sid for sid in old if sid not in cited]

    def modules(ids):
        db.query(CodebaseModule).filter(CodebaseModule.snapshot_id.in_(ids)).delete(synchronize_session=False)

    deleted = 0
    for start in range(0, len(doomed), BATCH):
        deleted += _delete_batches(db, S, S.id.in_(doomed[start:start + BATCH]), also=modules)
    return deleted


POLICIES = (prune_runs, prune_llm_usage, prune_cliq, prune_jira, prune_signals, prune_snapshots)


def run_retention(now: datetime | None = None) -> dict[str, int]:
    """Apply every policy; one failing policy is logged and the others still run."""
    now = now or datetime.utcnow()
    results: dict[str, int] = {}
    with context.system():
        for policy in POLICIES:
            db = SessionLocal()
            try:
                results[policy.__name__] = policy(db, now)
            except Exception:
                db.rollback()
                log.exception("retention %s failed", policy.__name__)
                results[policy.__name__] = -1
            finally:
                db.close()
    removed = {name: count for name, count in results.items() if count}
    if removed:
        log.info("retention: %s", ", ".join(f"{name.removeprefix('prune_')} {count}" for name, count in removed.items()))
    return results
