"""Daily releases: product changes merged straight into main, released once a day."""

import os
import subprocess
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import MarketingFeature, ReleaseJob
from app.services import release_detect, release_view, release_worker, repos

SCOPES = ["acme-billing/", "mobile/"]


def _git(root, *args, when=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def _merge_pr(root, name, files, days_ago):
    """A PR merged straight into main, like `Merged in feat/x (pull request #n)`."""
    when = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
    _git(root, "checkout", "-qb", name)
    for path in files:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(f"{name}\n")
        _git(root, "add", path)
    _git(root, "commit", "-qm", f"work on {name}", when=when)
    _git(root, "checkout", "-q", "main")
    _git(root, "merge", "--no-ff", "-qm", f"Merged in {name} (pull request #{abs(hash(name)) % 1000})", name, when=when)
    _git(root, "update-ref", "refs/remotes/origin/main", "main")
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "product"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("x")
    _git(root, "add", "README.md")
    _git(root, "commit", "-qm", "base", when=(datetime.now(timezone.utc) - timedelta(days=30)).isoformat())
    _git(root, "update-ref", "refs/remotes/origin/main", "main")
    monkeypatch.setattr(release_detect, "_repo", lambda: root)
    monkeypatch.setattr(repos, "mainline_scopes", lambda: list(SCOPES))
    # The workspace's company name is dropped from the front of a product folder (`acme-billing/` → "Billing").
    product_label = release_detect.product_label
    monkeypatch.setattr(release_detect, "product_label", lambda scope, company=None: product_label(scope, "Acme"))
    monkeypatch.setattr(release_worker, "schedule_worker", lambda job_id: None)
    return root


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _on(monkeypatch, day: date):
    monkeypatch.setattr(release_worker, "now_local", lambda: datetime(day.year, day.month, day.day, 11, tzinfo=timezone.utc))


def test_mainline_changes_are_the_products_commits_oldest_first(repo):
    _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 3)
    _merge_pr(repo, "call_logger_fix", ["call_logger/x.go"], 2)          # another service: not a product change
    _merge_pr(repo, "AC-1-both", ["acme-billing/a.go", "mobile/b.py"], 1)
    changes = release_detect.mainline_changes(since=datetime.now(timezone.utc) - timedelta(days=7))
    assert [(c["subject"].split(" (")[0], c["products"]) for c in changes] == [
        ("Merged in feat/mcp", ["Billing"]), ("Merged in AC-1-both", ["Billing", "Mobile"])]


def test_daily_release_batches_the_changes_once_a_day(repo, db, monkeypatch):
    _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 0.6)
    head = _merge_pr(repo, "vad_turn_taking", ["mobile/vad.py"], 0.2)
    _on(monkeypatch, date(2026, 10, 14))                                   # any weekday
    job = release_worker.create_daily_release(db, triggered_by="refresh")
    assert job.branch == "release/2026-10-14" and job.source == "daily" and job.sha == head
    assert [c["products"] for c in job.commits] == [["Billing"], ["Mobile"]]
    out = release_worker.job_out(job)
    assert out["products"] == ["Billing", "Mobile"] and len(out["commits"]) == 2
    _merge_pr(repo, "feat/later-today", ["acme-billing/x.go"], 0)
    assert release_worker.create_daily_release(db) is None                 # automatic runs: once a day


def test_the_next_day_starts_after_the_previous_release(repo, db, monkeypatch):
    _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 0.5)
    _on(monkeypatch, date(2026, 10, 14))
    first = release_worker.create_daily_release(db)
    new = _merge_pr(repo, "feat/ip-whitelisting", ["acme-billing/ip.go"], 0)
    _on(monkeypatch, date(2026, 10, 15))
    second = release_worker.create_daily_release(db)
    assert second.branch == "release/2026-10-15" and second.base_sha == first.sha
    assert [c["sha"] for c in second.commits] == [new]


def test_first_release_covers_only_the_last_day(repo, db, monkeypatch):
    _merge_pr(repo, "old_feature", ["acme-billing/old.go"], 3)
    recent = _merge_pr(repo, "feat/new", ["acme-billing/new.go"], 0.3)
    _on(monkeypatch, date(2026, 10, 14))
    assert [c["sha"] for c in release_worker.create_daily_release(db).commits] == [recent]


def test_no_product_changes_means_no_release(repo, db, monkeypatch):
    _merge_pr(repo, "call_logger_fix", ["call_logger/x.go"], 0.2)
    _on(monkeypatch, date(2026, 10, 14))
    assert release_worker.create_daily_release(db) is None


def test_manual_run_releases_what_merged_since_the_last_release(repo, db, monkeypatch):
    _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 0.5)
    _on(monkeypatch, date(2026, 10, 14))
    release_worker.create_daily_release(db)
    assert release_worker.create_daily_release(db, triggered_by="manual", force=True) is None   # nothing new
    new = _merge_pr(repo, "feat/hotfix", ["mobile/fix.py"], 0)
    manual = release_worker.create_daily_release(db, triggered_by="manual", force=True)      # same day, on demand
    assert [c["sha"] for c in manual.commits] == [new]


def test_releases_page_links_features_to_their_daily_release(repo, db, monkeypatch):
    sha = _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 0.5)
    _on(monkeypatch, date(2026, 10, 14))
    job = release_worker.create_daily_release(db)
    db.add(MarketingFeature(name="MCP tools", identity="mcp tools", evidence=[{"branch": "main", "sha": sha, "quote": "x"}],
                            decision={"verdict": "approve"}, status="draft"))
    db.commit()
    monkeypatch.setattr(release_view, "detect_release_merges", lambda **kw: [])
    rows = release_view.release_workspace(db)["releases"]
    daily = next(r for r in rows if r["id"] == job.sha)
    assert daily["kind"] == "daily" and daily["products"] == ["Billing"]
    assert [f["name"] for f in daily["features"]] == ["MCP tools"]


def test_releases_page_shows_this_weeks_changes_as_upcoming(repo, db, monkeypatch):
    _merge_pr(repo, "feat/mcp", ["acme-billing/mcp.go"], 0.5)
    _on(monkeypatch, date(2026, 10, 14))
    release_worker.create_daily_release(db)
    _merge_pr(repo, "vad_turn_taking", ["mobile/vad.py"], 0)
    monkeypatch.setattr(release_view, "detect_release_merges", lambda **kw: [])
    upcoming = next(r for r in release_view.release_workspace(db)["releases"] if r["id"] == "upcoming")
    assert upcoming["state"] == "upcoming" and upcoming["products"] == ["Mobile"]
