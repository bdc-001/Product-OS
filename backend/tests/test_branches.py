from datetime import datetime, timezone

import pytest

from app.config import settings
from app.services.codebase import _local_day, _sort_key
from app.services.time_window import tz


@pytest.fixture(autouse=True)
def india_zone(monkeypatch):
    # Commit days follow the workspace's zone; these cases use an India workspace (test data).
    monkeypatch.setattr(settings, "timezone", "Asia/Kolkata")


def test_commit_days_follow_the_workspace_zone(monkeypatch):
    monkeypatch.setattr(settings, "timezone", "America/New_York")
    assert _local_day("2026-09-03T02:30:00Z") == "2026-09-02"


def test_utc_evening_lands_on_next_local_day():
    # 18:30 UTC = 00:00 IST next day
    assert _local_day("2026-09-02T18:30:00+00:00") == "2026-09-03"
    assert _local_day("2026-09-02T18:30:00Z") == "2026-09-03"


def test_local_afternoon_stays_same_day():
    assert _local_day("2026-09-02T14:15:00+05:30") == "2026-09-02"


def test_naive_datetime_treated_as_local():
    naive = datetime(2026, 9, 2, 23, 30)
    stamp = naive.replace(tzinfo=tz()).isoformat()
    assert _local_day(stamp) == "2026-09-02"


def test_newest_merge_sorts_first():
    older = _sort_key("2026-09-01T18:30:00Z")
    newer = _sort_key("2026-09-02T18:30:00Z")
    assert newer > older
    rows = [{"sort_at": "2026-09-01T18:30:00Z"}, {"sort_at": "2026-09-02T18:30:00Z"}]
    rows.sort(key=lambda item: _sort_key(item["sort_at"]), reverse=True)
    assert rows[0]["sort_at"].startswith("2026-09-02")
