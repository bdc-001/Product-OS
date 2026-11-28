"""Read-only release projection. No detection state, workers, or publishing writes."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, urlsplit

from sqlalchemy.orm import Session, load_only

from app.models import MarketingCampaign, MarketingFeature, ReleaseJob, ReleasePack
from app.services.feature_artifacts import ARTIFACT_DIR
from app.services.marketing import CAMPAIGN_DIR
from app.services.release_detect import detect_release_merges, mainline_changes, release_re
from app.services.release_worker import release_products
from app.storage import from_stored


def safe_url(value) -> str:
    text = str(value or "").strip()
    try:
        parsed = urlsplit(text)
    except ValueError:
        return ""
    return text if parsed.scheme in {"https", "http"} and parsed.netloc else ""


def _records(folder: Path):
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                yield path, data
        except (OSError, ValueError):
            continue


def _mainline_branch() -> str:
    """The branch name discovery records on evidence merged straight into the default branch."""
    from app.config import settings

    return (settings.repo_default_branch or "main").strip() or "main"


def _upcoming_changes(last_release) -> list[dict]:
    """Changes merged since the last daily release: what the next daily sync will release."""
    from datetime import datetime, timedelta, timezone

    try:
        if last_release is not None and last_release.sha:
            changes = mainline_changes(base=last_release.sha, read_only=True)
        else:
            changes = mainline_changes(since=datetime.now(timezone.utc) - timedelta(days=1), read_only=True)
    except (OSError, RuntimeError):
        return []
    return [{k: c[k] for k in ("sha", "subject", "merged_at", "products")} for c in changes or []]


def release_workspace(db: Session) -> dict:
    warnings = []
    try:
        merges = detect_release_merges(lookback=300, read_only=True)
    except (OSError, RuntimeError):
        merges = None
    if merges is None:
        warnings.append("Local merge history is unavailable. Showing saved release records; refresh the codebase to recover history.")
    # Only the columns the view links on: campaign content, pack text and feature state stay in the database.
    J, P, F, C = ReleaseJob, ReleasePack, MarketingFeature, MarketingCampaign
    from app.models import Repository
    from app.services import repos

    names = dict(db.query(Repository.id, Repository.name).all())
    jobs = db.query(J).options(load_only(J.id, J.repository_id, J.branch, J.sha, J.merged_at, J.source, J.commits, J.status, J.error_detail,
                                         J.pack_id, J.extraction, J.pdf_path, J.drive_file_id)).order_by(J.id.desc()).all()
    packs = db.query(P).options(load_only(P.id, P.title, P.kind, P.branch, P.commit_sha, P.artifacts)).order_by(P.id.desc()).all()
    features = db.query(F).options(load_only(F.id, F.name, F.summary, F.description, F.module, F.status, F.decision,
                                             F.evidence)).order_by(F.id.desc()).all()
    campaigns = db.query(C).options(load_only(C.id, C.feature_id, C.feature_snapshot, C.status, C.error,
                                              C.assets)).order_by(C.id.desc()).all()
    releases = {}
    release_pattern = release_re()
    for merge in merges or []:
        if not release_pattern.fullmatch(merge.get("branch", "")):
            continue
        sha = merge["sha"]
        releases[sha] = dict(id=sha, branch=merge["branch"], sha=sha,
                             merged_at=merge.get("merged_at", ""), merge_verified=True,
                             source_shas=list(dict.fromkeys([sha] + (merge.get("parents") or [])[1:])) )
    daily_jobs = [job for job in jobs if (job.source or "branch") == "daily"]
    for job in jobs:
        if job in daily_jobs:
            continue
        matches = [r for r in releases.values() if r["branch"] == job.branch and len(job.sha) >= 7 and r["sha"].startswith(job.sha)]
        if release_pattern.fullmatch(job.branch) and job.sha not in releases and len(matches) != 1:
            releases[job.sha] = dict(id=job.sha, branch=job.branch, sha=job.sha,
                                     merged_at=job.merged_at, merge_verified=False, source_shas=[job.sha])
    # Daily releases: a batch of the day's default-branch changes. Their features and discovery
    # assessments are recorded against the default branch and the individual commit.
    mainline_rows = []
    for job in daily_jobs:
        commits = [c for c in job.commits or [] if isinstance(c, dict) and c.get("sha")]
        row = dict(id=job.sha, branch=job.branch, sha=job.sha, merged_at=job.merged_at, merge_verified=True,
                   kind="daily", products=release_products(commits), commits=commits,
                   repository_id=job.repository_id, repository=names.get(job.repository_id, ""),
                   source_shas=list(dict.fromkeys([job.sha] + [c["sha"] for c in commits])))
        releases[job.sha] = row
        mainline_rows.append(row)
    # One "Upcoming release" per tracked repository: what its next daily release will hold.
    targets = repos.work_targets(db)
    for repo in targets:
        rid = getattr(repo, "id", None)
        last = next((job for job in daily_jobs if rid is None or job.repository_id == rid), None)
        with repos.use_repository(repo):
            upcoming = _upcoming_changes(last)
        if not upcoming:
            continue
        key = "upcoming" if len(targets) == 1 else f"upcoming-{rid}"
        row = dict(id=key, branch="Upcoming release", sha=upcoming[-1]["sha"], merged_at=upcoming[-1]["merged_at"],
                   merge_verified=True, kind="upcoming", products=release_products(upcoming), commits=upcoming,
                   repository_id=rid, repository=names.get(rid, ""), source_shas=[c["sha"] for c in upcoming])
        releases[key] = row
        mainline_rows.append(row)
    by_branch = defaultdict(list)
    for row in releases.values():
        by_branch[row["branch"]].append(row)
        row.setdefault("kind", "branch")
        row.setdefault("repository_id", None)
        row.setdefault("repository", "")
        row.setdefault("products", [])
        row.setdefault("commits", [])
        row.update(changes=[], features=[], assessments=[], campaigns=[], artifacts=[], comms=[], jobs=[])
    for row in mainline_rows:
        by_branch[_mainline_branch()].append(row)

    def match(branch, sha="", *, branch_fallback=False):
        candidates = by_branch.get(branch, [])
        if sha:
            matched = [r for r in candidates if any(
                len(sha) >= 7 and (s.startswith(sha) or sha.startswith(s)) for s in r["source_shas"] if len(s) >= 7)]
            return matched[0] if len(matched) == 1 else None
        return candidates[0] if branch_fallback and len(candidates) == 1 else None

    def evidence_release(evidence):
        found = {}
        for item in evidence if isinstance(evidence, list) else []:
            if not isinstance(item, dict):
                continue
            row = match(item.get("branch"), item.get("sha", ""))
            if row:
                found[row["id"]] = row
        return list(found.values())

    def add_artifact(row, *, name, url, source, association="commit", drive_url=""):
        if url and not any(a["url"] == url for a in row["artifacts"]):
            row["artifacts"].append(dict(name=name, url=url, source=source,
                                         association=association, drive_url=safe_url(drive_url)))

    pack_links = {}
    for job in jobs:
        row = match(job.branch, job.sha)
        if not row:
            continue
        extraction = job.extraction if isinstance(job.extraction, dict) else {}
        # Every feature's own note (Google Doc and, once published, its PDF in Drive); the job's drive_link is only
        # the first one (AC-4590: the View panel lists them all).
        notes = [dict(feature=str(n.get("feature") or "Release note"), url=safe_url(n.get("url")), pdf_url=safe_url(n.get("pdf_drive_url")))
                 for n in extraction.get("notes") or [] if isinstance(n, dict)]
        row["jobs"].append(dict(id=job.id, status=job.status, error=job.error_detail or "",
                                url=safe_url(job.drive_link), pack_id=job.pack_id, notes=notes))
        if job.pack_id:
            pack_links.setdefault(job.pack_id, (row, job))
        for feature in extraction.get("features") or []:
            if isinstance(feature, dict):
                row["changes"].append({k: str(feature.get(k) or "") for k in ("name", "what", "confidence", "evidence")})
        for internal in extraction.get("internal") or []:
            row["changes"].append(dict(name=str(internal), what="", confidence="", evidence="", internal=True))
        stored_pdf = from_stored(job.pdf_path)
        if stored_pdf and stored_pdf.is_file():
            add_artifact(row, name="Release notes PDF", url=f"/api/comms/release-jobs/{job.id}/pdf", source="Comms")
        for item in extraction.get("artifacts") or []:
            if isinstance(item, dict):
                add_artifact(row, name=item.get("feature") or "Feature artifact", url=safe_url(item.get("url")), source="Release")

    unlinked = dict(features=0, comms=0, artifacts=0)
    feature_links = defaultdict(list)
    for feature in features:
        rows = evidence_release(feature.evidence)
        if not rows:
            unlinked["features"] += 1
        decision = feature.decision if isinstance(feature.decision, dict) else {}
        buyer = feature.status != "dismissed" and decision.get("verdict") == "approve" and decision.get("sellable") is not False
        for row in rows:
            feature_links[feature.id].append(row)
            row["features"].append(dict(id=feature.id, name=feature.name, summary=feature.summary or feature.description,
                                        module=feature.module, status=feature.status, buyer_facing=buyer,
                                        verdict=decision.get("verdict") or "unassessed", rationale=decision.get("rationale") or "",
                                        url=f"/launches?feature={feature.id}"))

    # Discovery keeps rejected/internal assessments outside the working mastersheet.
    for _, audit in _records(CAMPAIGN_DIR / "discovery"):
        row = match(audit.get("release"), audit.get("sha", ""))
        if not row:
            continue
        for item in audit.get("assessments") or []:
            if not isinstance(item, dict):
                continue
            decision = item.get("decision") or {}
            assessment = dict(name=item.get("name") or "Unnamed change", summary=item.get("summary") or item.get("description") or "",
                              verdict=decision.get("verdict") or "unassessed", rationale=decision.get("rationale") or "")
            if assessment not in row["assessments"]:
                row["assessments"].append(assessment)

    for campaign in campaigns:
        snapshot = campaign.feature_snapshot if isinstance(campaign.feature_snapshot, dict) else {}
        direct = evidence_release(snapshot.get("evidence"))
        # A feature's older campaign is useful context, but isn't a release-specific artifact.
        for row in direct or feature_links.get(campaign.feature_id, []):
            association = "commit" if direct else "feature"
            row["campaigns"].append(dict(id=campaign.id, name=snapshot.get("name") or "Campaign",
                                         status=campaign.status, error=campaign.error or "", association=association,
                                         url=f"/launches?campaign={campaign.id}"))
            for asset in campaign.assets or []:
                if isinstance(asset, dict) and asset.get("filename"):
                    name = asset["filename"]
                    local = CAMPAIGN_DIR / str(campaign.id) / name
                    if Path(name).name != name:
                        continue
                    url = f"/api/marketing/campaigns/{campaign.id}/files/{quote(name, safe='')}" if local.is_file() else safe_url(asset.get("drive_url"))
                    add_artifact(row, name=name, url=url, source="Marketing", association=association, drive_url=asset.get("drive_url"))

    for pack in packs:
        linked = pack_links.get(pack.id)
        row = linked[0] if linked else match(pack.branch, pack.commit_sha)
        association = "commit"
        if row is None and not pack.commit_sha:
            row = match(pack.branch, branch_fallback=True)
            association = "branch"
        if row is None:
            unlinked["comms"] += 1
            continue
        job = linked[1] if linked else None
        # ReleasePack has no publication state of its own. Only an explicit job can prove approval.
        state = "published" if job and job.status == "uploaded" and job.drive_file_id != "dryrun" else "approved_locally" if job and job.status == "uploaded" else "draft"
        row["comms"].append(dict(id=pack.id, title=pack.title or "Untitled draft", kind=pack.kind,
                                 state=state, association=association, url="/releases",
                                 review_url="/releases" if job else ""))
        for artifact in pack.artifacts or []:
            if isinstance(artifact, dict):
                add_artifact(row, name=artifact.get("feature") or "Feature artifact", url=safe_url(artifact.get("url")), source="Comms")

    for path, meta in _records(ARTIFACT_DIR):
        pdf = path.with_suffix(".pdf")
        drive_url = safe_url(meta.get("url") or meta.get("drive_url"))
        local = pdf.is_file()
        if not local and not drive_url:
            continue
        sha = meta.get("sha") or meta.get("commit_sha") or ""
        row = match(meta.get("branch"), sha, branch_fallback=not sha)
        if row is None:
            unlinked["artifacts"] += 1
            continue
        add_artifact(row, name=meta.get("title") or path.stem,
                     url=f"/api/artifacts/files/{quote(pdf.name, safe='')}" if local else drive_url, source="Artifacts",
                     association="commit" if sha else "branch", drive_url=drive_url)

    for row in releases.values():
        row.pop("source_shas")
        failed = any(j["status"].startswith("error:") for j in row["jobs"]) or any(c["status"] in {"failed", "partial"} for c in row["campaigns"])
        awaiting = any(j["status"] == "pending_review" for j in row["jobs"])
        row["state"] = ("needs_attention" if failed else "awaiting_review" if awaiting
                        else "upcoming" if row["kind"] == "upcoming"
                        else "drafts" if any(c["state"] == "draft" for c in row["comms"]) else "tracked")
        row["counts"] = dict(buyer_facing=sum(f["buyer_facing"] for f in row["features"]),
                              artifacts=len(row["artifacts"]), drafts=sum(c["state"] == "draft" for c in row["comms"]))
        row["job"] = max(row["jobs"], key=lambda j: j["id"]) if row["jobs"] else None
        row["status"] = release_status(row)
    return dict(releases=sorted(releases.values(), key=lambda r: (r["merged_at"] or r["branch"], r["sha"]), reverse=True),
                warnings=warnings, unlinked=unlinked, history_limit=300,
                repositories=[{"id": rid, "name": name} for rid, name in sorted(names.items(), key=lambda item: item[1].lower())])


# AC-4590: the status shown on the release table, in the ticket's words. Release notes publish without a review step,
# so "ready_for_review" is only the moment between drafting and publishing, and "approved" means filed in Drive.
STATUSES = ("failed", "generating", "ready_for_review", "approved", "detected", "upcoming")
GENERATING = {"indexing", "extracting", "capturing", "writing", "generated", "pdf_done", "doc_draft", "publishing"}


def release_status(row: dict) -> str:
    job = row.get("job")
    if (job and str(job["status"]).startswith("error:")) or any(c["status"] in {"failed", "partial"} for c in row["campaigns"]):
        return "failed"
    if row.get("kind") == "upcoming":
        return "upcoming"
    if not job or job["status"] == "detected":
        return "detected"
    if job["status"] == "pending_review":
        return "ready_for_review"
    if job["status"] == "uploaded":
        return "approved"
    return "generating" if job["status"] in GENERATING else "detected"
