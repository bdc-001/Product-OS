"""Detect release-branch merges into the repository's default branch after git fetch."""

from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ReleaseJob
from app.services import repos
from app.services.codebase import _git, codebase_root, detect_base_branch
from app.services.time_window import now_local
from app.storage import RepoDir

log = logging.getLogger(__name__)

STATE = RepoDir("release_detect.json")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
STALE_DAYS = 21
FUTURE_DAYS = 2


def _repo() -> Path:
    return codebase_root()


def release_re() -> re.Pattern[str]:
    """The workspace's release-branch pattern, e.g. `release/YYYY-MM-DD`."""
    return repos.release_regex()


def _pattern_has_date() -> bool:
    return "YYYY" in (settings.repo_release_pattern or "release/YYYY-MM-DD")


def _release_glob() -> str:
    raw = (settings.repo_release_pattern or "release/YYYY-MM-DD").strip() or "release/YYYY-MM-DD"
    for token in ("YYYY", "MM", "DD"):
        raw = raw.replace(token, "*")
    return re.sub(r"\*+", "*", raw)


def _subject_re() -> re.Pattern[str]:
    # Bitbucket "Merged in release/…", GitHub "Merge pull request #42 from [owner/]release/…",
    # GitLab "Merge branch 'release/…' into 'main'".
    fragment = repos.release_fragment()
    return re.compile(rf"(?:^|\s)(?:Merged in|from|Merge branch)\s+'?(?:[^\s/']+/)?({fragment})(?![-\w])", re.I)


def _into_release(text: str) -> bool:
    """Feature branches merged *into* a release branch are not releases."""
    fragment = repos.release_fragment()
    if not re.search(rf"\binto\s+'?{fragment}(?![-\w])", text, re.I):
        return False
    return not re.search(rf"^Merged in {fragment}", text, re.I)


def base_ref(root: Path) -> str:
    return detect_base_branch(root) or repos.default_base_ref() or "origin/main"


def branch_from_subject(subject: str) -> str:
    text = (subject or "").strip()
    if _into_release(text):
        return ""
    match = _subject_re().search(text)
    if not match:
        return ""
    branch = match.group(1)
    return branch if release_re().match(branch) else ""


def _parse_iso(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def date_window_ok(branch: str, merged_at: str) -> tuple[bool, str]:
    found = DATE_RE.search(branch.split("/", 1)[-1])
    if not found:
        return (False, "branch date is not YYYY-MM-DD") if _pattern_has_date() else (True, "")
    try:
        cut = datetime.strptime(found.group(0), "%Y-%m-%d").date()
    except ValueError:
        return False, "branch date is not YYYY-MM-DD"
    when = _parse_iso(merged_at)
    if not when:
        return True, ""
    merged = when.date()
    delta = (merged - cut).days
    if delta > STALE_DAYS:
        return False, f"stale: branch {cut} merged {merged} (>{STALE_DAYS} days later)"
    if delta < -FUTURE_DAYS:
        return False, f"merged {merged} is before branch date {cut}"
    if abs(delta) > 2:
        log.info("release %s merged %s days from cut date %s — still accepted", branch, delta, cut)
    return True, ""


def parse_merge_log(text: str) -> list[dict]:
    merges = []
    for line in (text or "").splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        sha, parents, date, subject = parts
        branch = branch_from_subject(subject)
        if not branch:
            continue
        ok, reason = date_window_ok(branch, date)
        if not ok:
            log.info("skip release merge %s %s: %s", branch, sha[:12], reason)
            continue
        parent_list = [p for p in (parents or "").split() if p]
        merges.append(
            {
                "sha": sha.strip(),
                "branch": branch,
                "merged_at": date.strip(),
                "base_sha": parent_list[0] if parent_list else "",
                "parents": parent_list,
            }
        )
    return merges


def detect_release_merges(repo: Path | None = None, lookback: int = 30, *, read_only: bool = False) -> list[dict] | None:
    root = Path(repo) if repo else _repo()
    if not root.is_dir():
        log.warning("release detect: codebase path missing")
        return None
    # Immutable git reads for the release view must not wait behind an indexing/LLM lock.
    def git_read(*args, timeout=60):
        if not read_only:
            return _git(root, *args, timeout=timeout)
        # Do not use _git's timeout cleanup: viewing history must never delete git locks.
        try:
            return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=min(timeout, 15))
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(args, 124, "", "Release history read timed out")

    base = base_ref(root)
    # First parent only: a release is a merge made *on* the default branch. Without it, every merge
    # reachable from main counts (feature PRs into release branches, main merged into feature branches).
    log_proc = git_read("log", base, "--first-parent", "--merges", "--format=%H|%P|%cI|%s", f"-{lookback}")
    if log_proc.returncode != 0:
        log.warning("release detect: git log %s failed: %s", base, (log_proc.stderr or "")[:300])
        return None
    merges = parse_merge_log(log_proc.stdout)
    # Second-parent fallback when the subject does not name the release branch.
    seen = {m["sha"] for m in merges}
    extra = log_proc
    named_parents = {}
    refs = f"--refs=refs/remotes/origin/{_release_glob()}"
    release_pattern = release_re()
    # One name-rev call for every merge whose subject does not name a release (not one per merge).
    parents_to_name = []
    for line in extra.stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4 and parts[0] not in seen and len(parts[1].split()) >= 2:
            parents_to_name.append(parts[1].split()[1])
    parents_to_name = list(dict.fromkeys(parents_to_name))
    if parents_to_name:
        names = git_read("name-rev", "--name-only", refs, *parents_to_name)
        if names.returncode == 0:
            named_parents = dict(zip(parents_to_name, names.stdout.splitlines()))
    for line in extra.stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        sha, parents, date, subject = parts
        if sha in seen:
            continue
        parent_list = [p for p in (parents or "").split() if p]
        if len(parent_list) < 2:
            continue
        name = named_parents.get(parent_list[1], "").strip()
        if "^" in name:
            # `release/X~3^2` is a branch merged *into* release/X, or a commit a later release branch
            # merely contains (it was cut from main afterwards): never the release itself.
            continue
        name = name.replace("remotes/origin/", "").replace("origin/", "").split("~")[0].split("^")[0]
        if not release_pattern.match(name):
            continue
        ok, reason = date_window_ok(name, date)
        if not ok:
            log.info("skip named release %s %s: %s", name, sha[:12], reason)
            continue
        merges.append(
            {
                "sha": sha.strip(),
                "branch": name,
                "merged_at": date.strip(),
                "base_sha": parent_list[0],
                "parents": parent_list,
            }
        )
        seen.add(sha)
    return merges


def detect_mainline_commits(repo: Path | None = None, lookback: int = 300) -> list[dict] | None:
    """Default-branch commits (first parent only) that change the repository's mainline paths, newest first.

    Some products have no release branch: a merged PR is one merge commit on the default
    branch and a direct push is one or more plain commits. Following only the first parent yields
    exactly those, and the pathspec keeps only the ones that changed the mainline paths relative to
    their first parent. Each entry has the same shape as a release merge, plus `paths`, so discovery
    reads it the same way. Paths come from Settings -> Repositories; empty turns this scan off.
    """
    scopes = repos.mainline_scopes()
    if not scopes:
        return []
    root = Path(repo) if repo else _repo()
    if not root.is_dir():
        log.warning("mainline detect: codebase path missing")
        return None
    ref = base_ref(root)
    if _git(root, "rev-parse", "--verify", "--quiet", ref, timeout=10).returncode != 0:
        log.warning("mainline detect: %s not found", ref)
        return None
    proc = _git(root, "log", ref, "--first-parent", "--format=%H|%P|%cI|%s", f"-{lookback}", "--", *scopes)
    if proc.returncode != 0:
        log.warning("mainline detect: git log %s failed: %s", ref, (proc.stderr or "")[:300])
        return None
    branch = ref.removeprefix("origin/")
    commits = []
    for line in proc.stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        sha, parents, date, _subject = parts
        parent_list = [p for p in parents.split() if p]
        if not parent_list:
            continue  # the root commit has nothing to compare against
        commits.append({
            "sha": sha.strip(),
            "branch": branch,
            "merged_at": date.strip(),
            "base_sha": parent_list[0],
            "parents": parent_list,
            "paths": scopes,
        })
    return commits


def product_label(scope: str, company: str | None = None) -> str:
    """The product a path belongs to: `acme-billing/` -> "Billing" (the workspace's own company name is dropped from
    the front), `mobile/` -> "Mobile"."""
    name = (scope or "").strip("/").split("/")[-1]
    if company is None:
        try:
            from app.services.profile import load_profile

            company = str(load_profile().get("company_name") or "")
        except Exception:
            company = ""
    prefix = re.sub(r"[^a-z0-9]+", "", company.lower())
    if prefix:
        name = re.sub(rf"^{re.escape(prefix)}[-_]", "", name, flags=re.I)
    return name.replace("-", " ").replace("_", " ").title() or scope


def mainline_changes(*, base: str = "", since: datetime | None = None, read_only: bool = False,
                     lookback: int = 500) -> list[dict] | None:
    """Default-branch commits (first parent) that change the mainline paths, oldest first.

    `base` limits it to commits after that commit (the previous daily release); otherwise `since`
    gives a time window. Each commit lists the products whose paths it touched, so one daily
    release can say "Billing (5 changes) + Mobile (2 changes)". None when git history is unreadable.
    """
    scopes = repos.mainline_scopes()
    if not scopes:
        return []
    root = _repo()
    if not root.is_dir():
        return None
    ref = base_ref(root)
    args = ["log", f"{base}..{ref}" if base else ref, "--first-parent", "--name-only",
            "--format=@@%H|%P|%cI|%s", f"-{lookback}"]
    if since and not base:
        args.append(f"--since={since.isoformat()}")
    args += ["--", *scopes]
    if read_only:
        try:
            proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=15)
        except subprocess.TimeoutExpired:
            return None
    else:
        proc = _git(root, *args, timeout=60)
    if proc.returncode != 0:
        log.warning("daily release: git log %s failed: %s", ref, (proc.stderr or "")[:300])
        return None
    changes: list[dict] = []
    for line in proc.stdout.splitlines():
        if line.startswith("@@"):
            sha, parents, date, subject = (line[2:].split("|", 3) + ["", "", ""])[:4]
            changes.append({"sha": sha, "parents": parents.split(), "merged_at": date, "subject": subject.strip(),
                            "products": []})
        elif line.strip() and changes:
            for scope in scopes:
                label = product_label(scope)
                if line.startswith(scope) and label not in changes[-1]["products"]:
                    changes[-1]["products"].append(label)
    changes = [change for change in changes if change["parents"]]  # the root commit has no base
    changes.reverse()
    return changes


def _load_state() -> dict:
    if not STATE.is_file():
        return {}
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _save_state(seen: set[str], baseline_at: str) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"seen_shas": sorted(seen), "baseline_at": baseline_at}), encoding="utf-8")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def merged_after(merge: dict, baseline_at: str) -> bool:
    """True when the merge happened after the baseline; older history is never queued as new."""
    when, since = _parse_iso(merge.get("merged_at") or ""), _parse_iso(baseline_at)
    if not when or not since:
        return True
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    return when > since


def new_release_merges(db: Session, repo: Path | None = None) -> list[dict]:
    """Diff against last-seen shas. First run (no state and no jobs) = baseline, no jobs."""
    merges = detect_release_merges(repo)
    if merges is None:
        return []
    state = _load_state()
    db_shas = {row.sha for row in db.query(ReleaseJob.sha).all()}
    if not state.get("baseline_at"):
        # First run, or state from before baselines were timestamped: everything merged until now is
        # history. (A first run that found no merges no longer leaves an empty state that later
        # floods the queue with every past release.)
        _save_state(set(state.get("seen_shas") or []) | db_shas | {m["sha"] for m in merges}, _utc_now_iso())
        log.info("release detect: baseline at %s merges, no jobs", len(merges))
        return []
    seen = set(state.get("seen_shas") or []) | db_shas
    fresh = [m for m in merges if m["sha"] not in seen and merged_after(m, state["baseline_at"])]
    if fresh or seen - set(state.get("seen_shas") or []):
        _save_state(seen | {m["sha"] for m in fresh}, state["baseline_at"])
    return fresh


def enqueue_detected(db: Session, merges: list[dict], triggered_by: str = "auto") -> list[ReleaseJob]:
    created: list[ReleaseJob] = []
    for item in merges:
        row = ReleaseJob(
            branch=item["branch"],
            sha=item["sha"],
            base_sha=item.get("base_sha") or "",
            merged_at=item.get("merged_at") or "",
            status="detected",
            triggered_by=triggered_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(row)
        try:
            db.commit()
            db.refresh(row)
            created.append(row)
        except IntegrityError:
            db.rollback()
            log.info("release job already exists for %s %s", item.get("branch"), (item.get("sha") or "")[:12])
    return created
