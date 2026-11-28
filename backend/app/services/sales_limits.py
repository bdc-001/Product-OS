"""Request budgets of providers that limit each account (Fireflies), shared by every run and process that uses it.

Each member's Fireflies key has its own limit, set by their plan (Settings → Connections → Personal → Fireflies →
plan): Free 50 and Pro 500 requests in any 24 hours; Business and Enterprise are paced per minute. Every request is
counted before it is sent (`take`), in its own transaction, so a failed run still counts what it used.

Counts are kept in hourly buckets (`sales_provider_usage.day` = "YYYYMMDDHH", UTC) and the budget is the sum of the
last WINDOW_HOURS buckets: a rolling 24 hours, never a reset at midnight. The bucket row also keeps when the account's
next request may be sent (`updated_at`, the pacing slot), so the per-minute spacing holds across worker processes.
When the budget is spent, or the provider answers "too many requests" (`blocked`), the account waits until
`blocked_until`: callers record a `waiting` status with that time. The counter is never reset to make a waiting search
look healthy. Requests the provider sees from other apps are invisible here, so the provider's own answer always wins.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from sqlalchemy.orm.attributes import flag_modified

from app.database import SessionLocal

DAILY = {"free": 50, "pro": 500, "business": None, "enterprise": None}
PER_MINUTE = 48                     # paced plans: at most this many a minute
SPACING = 60.0 / PER_MINUTE         # 1.25 s between two requests of one account
MAX_WAIT = 10.0                     # a free slot further away than this is a "waiting" answer, not a sleep
BACKOFF_BASE = {"daily": timedelta(minutes=5), "paced": timedelta(minutes=1)}
BACKOFF_CAP = timedelta(hours=1)
WINDOW_HOURS = 24


class ProviderWaiting(RuntimeError):
    """The account's budget is used up, or the provider asked to wait: try again at `until` (naive UTC)."""

    def __init__(self, provider: str, until: datetime, message: str) -> None:
        super().__init__(message)
        self.provider = provider
        self.until = until


def plan_limit(plan: str) -> int | None:
    return DAILY.get((plan or "free").strip().lower(), DAILY["free"])


def _hour(now: datetime) -> datetime:
    return now.replace(minute=0, second=0, microsecond=0)


def bucket(now: datetime) -> str:
    """The hourly bucket key (10 characters, fits the `day` column)."""
    return now.strftime("%Y%m%d%H")


def _window(now: datetime) -> list[str]:
    """The keys of the last WINDOW_HOURS buckets, the current one included."""
    start = _hour(now)
    return [bucket(start - timedelta(hours=h)) for h in range(WINDOW_HOURS)]


def _row(db, user_id: int, provider: str, key: str):
    """This hour's counter row, locked (the lock serialises every process taking a request for this account). Two
    runs taking the hour's first request at once: the second insert loses the race and reads the winner's row."""
    from sqlalchemy.exc import IntegrityError

    from app.models import SalesProviderUsage

    def find():
        return (db.query(SalesProviderUsage)
                .filter(SalesProviderUsage.user_id == user_id, SalesProviderUsage.provider == provider,
                        SalesProviderUsage.day == key).with_for_update().one_or_none())

    row = find()
    if row is None:
        try:
            with db.begin_nested():
                row = SalesProviderUsage(user_id=user_id, provider=provider, day=key, requests=0, strikes=0,
                                         updated_at=datetime(2000, 1, 1))
                db.add(row)
                db.flush()
        except IntegrityError:
            row = find()
    return row


def _buckets(db, user_id: int, provider: str, now: datetime) -> list:
    from app.models import SalesProviderUsage

    return (db.query(SalesProviderUsage)
            .filter(SalesProviderUsage.user_id == user_id, SalesProviderUsage.provider == provider,
                    SalesProviderUsage.day.in_(_window(now))).all())


def used(db, user_id: int, provider: str, *, now: datetime | None = None) -> int:
    """Requests counted in the last WINDOW_HOURS hours."""
    return sum(int(r.requests or 0) for r in _buckets(db, user_id, provider, now or datetime.utcnow()))


def _latest_block(db, user_id: int, provider: str) -> datetime | None:
    from app.models import SalesProviderUsage

    return (db.query(SalesProviderUsage.blocked_until)
            .filter(SalesProviderUsage.user_id == user_id, SalesProviderUsage.provider == provider,
                    SalesProviderUsage.blocked_until.isnot(None))
            .order_by(SalesProviderUsage.blocked_until.desc()).limit(1).scalar())


def _free_again(rows: list, limit: int, now: datetime) -> datetime:
    """When the oldest counted requests leave the window so one more fits (an hour bucket leaves as a whole)."""
    total = sum(int(r.requests or 0) for r in rows)
    for row in sorted(rows, key=lambda r: r.day):
        total -= int(row.requests or 0)
        if total < limit:
            return datetime.strptime(row.day, "%Y%m%d%H") + timedelta(hours=WINDOW_HOURS)
    return _hour(now) + timedelta(hours=1)


def take(user_id: int, provider: str, plan: str, *, now: datetime | None = None, sleep=time.sleep) -> None:
    """Count one request for this member's account, waiting the pacing gap when needed. Raises ProviderWaiting
    when the account must wait longer than MAX_WAIT."""
    now = now or datetime.utcnow()
    limit = plan_limit(plan)
    db = SessionLocal()
    try:
        blocked = _latest_block(db, user_id, provider)
        if blocked and blocked > now:
            raise ProviderWaiting(provider, blocked, f"{provider.title()} asked Loop to wait until {blocked:%H:%M} UTC.")
        row = _row(db, user_id, provider, bucket(now))
        rows = _buckets(db, user_id, provider, now)
        # The pacing slot: the latest "next request may go" time of any bucket (the previous hour's included).
        slot = max([r.updated_at for r in rows if r.updated_at and int(r.requests or 0) > 0] or [datetime(2000, 1, 1)])
        gap = (slot + timedelta(seconds=SPACING) - now).total_seconds()
        if gap > MAX_WAIT:  # checked before counting: a request that is not sent never uses the budget
            db.rollback()
            raise ProviderWaiting(provider, now + timedelta(seconds=gap), f"{provider.title()} requests are paced; try again shortly.")
        total = sum(int(r.requests or 0) for r in rows)
        if limit is not None and total >= limit:
            until = _free_again(rows, limit, now)
            db.rollback()
            raise ProviderWaiting(provider, until, f"The {provider.title()} budget ({limit} requests in 24 hours) is used up; "
                                                   f"searches continue after {until:%Y-%m-%d %H:%M} UTC.")
        row.requests = int(row.requests or 0) + 1
        row.updated_at = now + timedelta(seconds=max(0.0, gap))  # when this request is sent
        db.commit()
    finally:
        db.close()
    if gap > 0:
        sleep(gap)


def blocked(user_id: int, provider: str, plan: str, retry_after: float | None = None, *, now: datetime | None = None) -> datetime:
    """The provider said "too many requests": wait its Retry-After, else an escalating backoff. Returns the time."""
    now = now or datetime.utcnow()
    db = SessionLocal()
    try:
        row = _row(db, user_id, provider, bucket(now))
        row.strikes = (row.strikes or 0) + 1
        if retry_after and retry_after > 0:
            wait = timedelta(seconds=min(retry_after, 86400))
        else:
            recent = sum(int(r.strikes or 0) for r in _buckets(db, user_id, provider, now))
            base = BACKOFF_BASE["daily" if plan_limit(plan) is not None else "paced"]
            wait = min(base * (2 ** (max(recent, 1) - 1)), BACKOFF_CAP)
        row.blocked_until = now + wait
        if row.updated_at is not None:
            flag_modified(row, "updated_at")  # keep the pacing slot (the column's own onupdate would move it)
        db.commit()
        return row.blocked_until
    finally:
        db.close()


def status(db, user_id: int, provider: str, plan: str, *, now: datetime | None = None) -> dict:
    """For Settings and the deal page: requests in the last 24 hours, the budget and any wait."""
    now = now or datetime.utcnow()
    count = used(db, user_id, provider, now=now)
    until = _latest_block(db, user_id, provider)
    limit = plan_limit(plan)
    if limit is not None and count >= limit:
        free = _free_again(_buckets(db, user_id, provider, now), limit, now)
        until = max(until, free) if until else free
    return {"plan": (plan or "free"), "used_today": count, "used_last_24h": count, "daily_limit": limit,
            "waiting_until": until.isoformat() + "Z" if until and until > now else None}
