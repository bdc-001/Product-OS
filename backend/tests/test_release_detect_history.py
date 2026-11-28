"""Release detection against a real git history shaped like go_services."""

import os
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from app.services import release_detect


def _git(root, *args, when=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def _commit(root, name, when):
    (root / name).write_text(name)
    _git(root, "add", name)
    _git(root, "commit", "-qm", name, when=when)


@pytest.fixture
def history(tmp_path):
    """main ── feature X merged into release/D ── release/D merged into main ── hotfix PR merged into main
    ── main merged into a feature branch (not on main) ── release/D2 cut later."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    day = datetime(2026, 10, 1, 10, tzinfo=timezone.utc)
    at = lambda n: (day + timedelta(days=n)).isoformat()  # noqa: E731
    _commit(root, "base", at(0))
    _git(root, "checkout", "-qb", "release/2026-10-04")
    _git(root, "checkout", "-qb", "feature-x")
    _commit(root, "x", at(1))
    _git(root, "checkout", "-q", "release/2026-10-04")
    _git(root, "merge", "--no-ff", "-qm", "Merged in feature-x (pull request #1)", "feature-x", when=at(2))
    _git(root, "checkout", "-q", "main")
    _git(root, "merge", "--no-ff", "-qm", "Merged in release/2026-10-04 (pull request #2)", "release/2026-10-04", when=at(4))
    _git(root, "checkout", "-qb", "hotfix")
    _commit(root, "hot", at(5))
    _git(root, "checkout", "-q", "main")
    _git(root, "merge", "--no-ff", "-qm", "Merged in hotfix (pull request #3)", "hotfix", when=at(6))
    _git(root, "checkout", "-qb", "feature-y")
    _commit(root, "y", at(7))
    _git(root, "merge", "--no-ff", "-qm", "Merge branch 'release/2026-10-04' into feature-y", "release/2026-10-04", when=at(7))
    _git(root, "checkout", "-q", "main")
    _git(root, "branch", "release/2026-10-07")          # cut later from main: contains the hotfix
    for ref in ("main", "release/2026-10-04", "release/2026-10-07", "feature-y"):
        _git(root, "update-ref", f"refs/remotes/origin/{ref}", ref)
    return root


def test_only_release_merges_on_main_count(history):
    merges = release_detect.detect_release_merges(history, lookback=50)
    assert [(m["branch"], m["merged_at"][:10]) for m in merges] == [("release/2026-10-04", "2026-10-05")]


def test_hotfix_merged_to_main_is_not_attributed_to_a_later_release(history):
    merges = release_detect.detect_release_merges(history, lookback=50, read_only=True)
    assert all(m["branch"] == "release/2026-10-04" for m in merges)


def test_old_history_is_baseline_not_a_flood_of_jobs(history, tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    monkeypatch.setattr(release_detect, "STATE", tmp_path / "state.json")
    # State left by the old, narrower detector: it never saw the 10-04 release merge.
    (tmp_path / "state.json").write_text('{"seen_shas": ["deadbeef"]}')
    assert release_detect.new_release_merges(db, history) == []        # taken as the baseline
    assert release_detect.new_release_merges(db, history) == []        # and stays quiet
    db.close()
