"""A failed release job marks both the release job and the run that executed it as failed."""

from contextlib import contextmanager

import pytest

from app.database import SessionLocal
from app.models import ReleaseJob
from app.services import release_worker


@pytest.fixture
def job_id(monkeypatch):
    @contextmanager
    def no_lock():
        yield

    monkeypatch.setattr(release_worker, "checkout_lock", no_lock)
    db = SessionLocal()
    job = ReleaseJob(branch="release/2026-11-02", sha="f00d", status="writing", extraction={})
    db.add(job)
    db.commit()
    yield job.id
    db.query(ReleaseJob).filter(ReleaseJob.id == job.id).delete()
    db.commit()
    db.close()


def _status(job_id):
    db = SessionLocal()
    try:
        job = db.get(ReleaseJob, job_id)
        return job.status, job.error_detail
    finally:
        db.close()


def test_a_failing_stage_fails_the_job_and_raises_to_the_run(job_id, monkeypatch):
    from app.pipelines.tasks import TASKS

    def broken(db, job):
        raise RuntimeError("LLM quota exceeded")

    monkeypatch.setattr(release_worker, "_stage_write", broken)
    with pytest.raises(RuntimeError, match="LLM quota"):
        TASKS["release-job"](None, lambda *a: None, {"job_id": job_id, "from_stage": "writing"})
    status, error = _status(job_id)
    assert status == "error:writing" and "LLM quota" in error


def test_a_database_error_is_rolled_back_before_the_job_is_marked(job_id, monkeypatch):
    def duplicate_row(db, job):
        db.add(ReleaseJob(id=job.id, branch="dup", sha="dup"))   # primary-key clash: the session needs a rollback
        db.flush()

    monkeypatch.setattr(release_worker, "_stage_write", duplicate_row)
    with pytest.raises(Exception):
        release_worker.run_job(job_id, from_stage="writing")
    status, _ = _status(job_id)
    assert status == "error:writing"   # without the rollback the job stayed "writing" forever


def test_a_failed_recapture_fails_the_run(job_id, monkeypatch):
    from app.pipelines.tasks import TASKS

    def no_browser(job, selected):
        raise RuntimeError("Chromium is not installed")

    monkeypatch.setattr(release_worker, "_capture", no_browser)
    with pytest.raises(RuntimeError, match="Chromium"):
        TASKS["release-shots"](None, lambda *a: None, {"job_id": job_id, "checked": []})
    assert _status(job_id)[0] == "error:capturing"


def test_a_recapture_without_notes_writes_them_and_keeps_the_write_failure_stage(job_id, monkeypatch):
    monkeypatch.setattr(release_worker, "_capture", lambda job, selected: [])

    def broken(db, job):
        raise RuntimeError("writer failed")

    monkeypatch.setattr(release_worker, "_stage_write", broken)
    with pytest.raises(RuntimeError, match="writer failed"):
        release_worker.recapture_shots(job_id, [])
    assert _status(job_id)[0] == "error:writing"   # not overwritten with "capturing"


def test_a_failed_feature_read_stops_at_extracting_and_retry_reads_again(job_id, monkeypatch):
    db = SessionLocal()
    db.get(ReleaseJob, job_id).status = "extracting"
    db.commit(); db.close()
    monkeypatch.setattr(release_worker, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(release_worker, "extract_features", lambda *a, **k: {
        "features": [], "internal": ["Feature extract LLM failed; list features in Comms."],
        "error": "The AI could not read the release changes: 400 Bad Request"})
    with pytest.raises(RuntimeError, match="Retry to read the release again"):
        release_worker.run_job(job_id)
    status, error = _status(job_id)
    assert status == "error:extracting" and "400 Bad Request" in error      # not an empty note "ready for review"

    # Retry (no stage given) restarts at the failed stage and reads the release again.
    monkeypatch.setattr(release_worker, "extract_features", lambda *a, **k: {"features": [{"name": "Phone number rotation", "confidence": "HIGH"}]})
    monkeypatch.setattr(release_worker, "_capture", lambda job, selected: {"status": "skipped", "shots": []})
    reached = []
    monkeypatch.setattr(release_worker, "_stage_write", lambda db, job: reached.append("writing"))
    monkeypatch.setattr(release_worker, "_stage_pdf", lambda db, job: None)
    monkeypatch.setattr(release_worker, "_stage_doc", lambda db, job: None)
    release_worker.run_job(job_id)
    db = SessionLocal()
    extraction = db.get(ReleaseJob, job_id).extraction
    db.close()
    assert reached == ["writing"] and extraction["checked"] == ["Phone number rotation"]


def test_a_release_with_no_customer_feature_is_not_an_error(job_id, monkeypatch):
    db = SessionLocal()
    db.get(ReleaseJob, job_id).status = "extracting"
    db.commit(); db.close()
    monkeypatch.setattr(release_worker, "latest_snapshot", lambda db: None)
    monkeypatch.setattr(release_worker, "extract_features", lambda *a, **k: {"features": [], "internal": ["Only migrations."]})
    monkeypatch.setattr(release_worker, "_capture", lambda job, selected: {"status": "skipped", "shots": []})
    monkeypatch.setattr(release_worker, "_stage_write", lambda db, job: None)
    monkeypatch.setattr(release_worker, "_stage_pdf", lambda db, job: None)
    monkeypatch.setattr(release_worker, "_stage_doc", lambda db, job: None)
    release_worker.run_job(job_id)
    assert not _status(job_id)[0].startswith("error:")


def test_extract_features_marks_a_failed_ai_read(monkeypatch):
    from app.clients.llm import LLMJsonError
    from app.services import feature_extract

    monkeypatch.setattr(feature_extract, "codebase_root", lambda: "/nowhere")
    monkeypatch.setattr(feature_extract, "gather_evidence", lambda *a, **k: {"commits": []})

    def broken(**kwargs):
        raise LLMJsonError("Client error '400 Bad Request'")
    monkeypatch.setattr(feature_extract, "chat_json", broken)
    result = feature_extract.extract_features("a", "b")
    assert result["features"] == [] and "400 Bad Request" in result["error"]
