"""Storage cleanup: server copies go only after their Drive copy is verified and old enough."""

import json
import shutil
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import MarketingCampaign, ReleaseJob
from app.services import storage_cleanup as sc
from app.services.feature_artifacts import ARTIFACT_DIR
from app.services.marketing import CAMPAIGN_DIR
from app.storage import to_stored, workspace_path

OLD = (datetime.utcnow() - timedelta(days=31)).isoformat()
RECENT = (datetime.utcnow() - timedelta(days=29)).isoformat()


def in_drive(_file_id):
    return True


@pytest.fixture
def db():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()
    for folder in (CAMPAIGN_DIR.path(), ARTIFACT_DIR.path(), workspace_path("release_notes")):
        shutil.rmtree(folder, ignore_errors=True)


def _campaign(db, assets, status="completed"):
    row = MarketingCampaign(feature_id=1, feature_revision=1, feature_snapshot={"name": "Rotation"}, status=status, assets=assets)
    db.add(row)
    db.commit()
    folder = CAMPAIGN_DIR / str(row.id)
    folder.mkdir(parents=True, exist_ok=True)
    for asset in assets:
        (folder / asset["filename"]).write_bytes(b"x" * 1000)
    return row, folder


def _asset(name, mime, channel="feature_brief", **drive):
    return {"filename": name, "mime": mime, "channel": channel, **drive}


def test_only_uploaded_files_older_than_the_retention_are_deleted(db):
    row, folder = _campaign(db, [
        _asset("brief.pdf", "application/pdf", file_id="d1", drive_url="https://drive/x", uploaded_at=OLD),
        _asset("slide.png", "image/png", file_id="d2", uploaded_at=RECENT),                    # too recent
        _asset("never.pdf", "application/pdf"),                                                 # upload failed
        _asset("brief.json", "application/json", file_id="d3", uploaded_at=OLD),                # working file
    ])
    result = sc.cleanup(db, retention_days=30, check=in_drive)
    assert result["deleted"] == 1 and result["bytes"] == 1000
    assert not (folder / "brief.pdf").exists()
    assert all((folder / name).exists() for name in ("slide.png", "never.pdf", "brief.json"))
    db.refresh(row)
    assert row.assets[0]["local_deleted_at"] and "local_deleted_at" not in row.assets[1]


@pytest.mark.parametrize("answer", [False, None])   # trashed / gone, or Drive unreachable
def test_files_stay_unless_the_drive_copy_is_confirmed(db, answer):
    _, folder = _campaign(db, [_asset("brief.pdf", "application/pdf", file_id="d1", uploaded_at=OLD)])
    result = sc.cleanup(db, retention_days=30, check=lambda _id: answer)
    assert result["deleted"] == 0 and result["kept_unverified"] == 1 and (folder / "brief.pdf").exists()


def test_uploads_without_a_date_are_stamped_not_deleted(db):
    row, folder = _campaign(db, [_asset("brief.pdf", "application/pdf", file_id="d1")])
    assert sc.cleanup(db, retention_days=30, check=in_drive)["stamped"] == 1
    db.refresh(row)
    assert row.assets[0]["uploaded_at"] and (folder / "brief.pdf").exists()


def test_running_campaigns_dry_runs_and_zero_retention_touch_nothing(db):
    _, running = _campaign(db, [_asset("a.pdf", "application/pdf", file_id="d1", uploaded_at=OLD)], status="rendering")
    row, folder = _campaign(db, [_asset("b.pdf", "application/pdf", file_id="d2", uploaded_at=OLD)])
    assert sc.cleanup(db, retention_days=0, check=in_drive)["skipped"]
    dry = sc.cleanup(db, retention_days=30, dry_run=True, check=in_drive)
    assert dry["deleted"] == 1 and dry["files"] and (folder / "b.pdf").exists() and (running / "a.pdf").exists()
    db.refresh(row)
    assert "local_deleted_at" not in row.assets[0]


def test_video_render_folder_goes_with_its_uploaded_film(db):
    row, folder = _campaign(db, [
        _asset("youtube_short-film.mp4", "video/mp4", channel="youtube_short", file_id="v1", uploaded_at=OLD),
        _asset("linkedin_portrait_video-film.mp4", "video/mp4", channel="linkedin_portrait_video"),   # awaiting review
    ])
    for key in ("youtube_short", "linkedin_portrait_video"):
        (folder / key / "digest").mkdir(parents=True)
        (folder / key / "digest" / "voice.wav").write_bytes(b"v" * 500)
    sc.cleanup(db, retention_days=30, check=in_drive)
    assert not (folder / "youtube_short").exists() and not (folder / "youtube_short-film.mp4").exists()
    assert (folder / "linkedin_portrait_video" / "digest" / "voice.wav").exists()
    assert (folder / "linkedin_portrait_video-film.mp4").exists()


def test_symlinks_and_paths_outside_the_workspace_are_refused(db, tmp_path):
    outside = tmp_path / "secret.pdf"
    outside.write_bytes(b"s")
    row, folder = _campaign(db, [_asset("../../../../escape.pdf", "application/pdf", file_id="d1", uploaded_at=OLD),
                                 _asset("link.pdf", "application/pdf", file_id="d2", uploaded_at=OLD)])
    (folder / "link.pdf").unlink()
    (folder / "link.pdf").symlink_to(outside)
    assert sc.cleanup(db, retention_days=30, check=in_drive)["deleted"] == 0
    assert outside.exists() and (folder / "link.pdf").is_symlink()


def test_artifact_pdfs_keep_their_sidecar_with_the_drive_link(db):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    pdf = ARTIFACT_DIR / "Rotation_Brief.pdf"
    pdf.write_bytes(b"p" * 100)
    pdf.with_suffix(".json").write_text(json.dumps({"file_id": "a1", "url": "https://drive/a", "uploaded_at": OLD}))
    sc.cleanup(db, retention_days=30, check=in_drive)
    meta = json.loads(pdf.with_suffix(".json").read_text())
    assert not pdf.exists() and meta["local_deleted_at"] and meta["url"] == "https://drive/a"


def _release_job(db, notes, **fields):
    job = ReleaseJob(repository_id=1, branch="release/2026-10-09", sha=fields.pop("sha", "abc"), status="uploaded",
                     drive_file_id="doc1", pdf_path=notes[0]["pdf_path"] if notes else fields.pop("pdf_path", ""),
                     extraction={"storage": {"uploaded_at": OLD}, "notes": notes, **fields})
    db.add(job)
    db.commit()
    return job


def _files(*names):
    folder = workspace_path("release_notes")
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / name for name in names]
    for path in paths:
        path.write_bytes(b"x")
    return paths


def test_published_release_notes_and_their_shots_are_cleaned(db):
    pdf, shot = _files("notes.pdf", "shot.png")
    job = _release_job(db, [{"pdf_path": to_stored(pdf), "pdf_file_id": "pdf1",
                             "images": [{"path": to_stored(shot), "drive_file_id": "img1"}]}])
    sc.cleanup(db, retention_days=30, check=in_drive)
    db.refresh(job)
    assert not pdf.exists() and not shot.exists() and job.extraction["storage"]["local_deleted_at"]


def test_each_release_file_is_checked_against_its_own_drive_copy(db):
    first, second, shot = _files("first.pdf", "second.pdf", "shot.png")
    job = _release_job(db, [
        {"pdf_path": to_stored(first), "pdf_file_id": "pdf1"},
        {"pdf_path": to_stored(second), "pdf_file_id": "pdf2-trashed",
         "images": [{"path": to_stored(shot), "drive_file_id": "img-gone"}]},
    ])
    checked = []

    def drive(file_id):
        checked.append(file_id)
        return file_id == "pdf1"

    sc.cleanup(db, retention_days=30, check=drive)
    db.refresh(job)
    assert set(checked) == {"pdf1", "pdf2-trashed", "img-gone"}   # the job's Doc id vouches for nothing
    assert not first.exists() and second.exists() and shot.exists()
    storage = job.extraction["storage"]
    assert to_stored(first) in storage["deleted"] and not storage.get("local_deleted_at")


def test_a_release_pdf_without_its_own_drive_id_is_kept(db):
    pdf, = _files("draft.pdf")
    job = _release_job(db, [{"pdf_path": to_stored(pdf), "doc_id": "doc-only", "url": "https://docs/x"}])
    sc.cleanup(db, retention_days=30, check=in_drive)
    db.refresh(job)
    assert pdf.exists() and not job.extraction["storage"].get("local_deleted_at")


def test_release_jobs_write_their_pdfs_in_their_own_folder(db):
    from app.services.release_worker import _job_pdf_path, _note_pdf_path

    one = ReleaseJob(id=1, branch="release/2026-11-01")
    two = ReleaseJob(id=2, branch="release/2026-11-20")
    assert _note_pdf_path(one, "Call Scoring") != _note_pdf_path(two, "Call Scoring")
    assert _job_pdf_path(one, "Release notes").parent.name == "job-1"


def test_cleanup_of_an_old_job_keeps_a_newer_job_pdf(db):
    from app.services.release_worker import _note_pdf_path

    old = _release_job(db, [], sha="a")
    new = _release_job(db, [], sha="b")
    old_pdf, new_pdf = _note_pdf_path(old, "Call Scoring"), _note_pdf_path(new, "Call Scoring")
    for job, pdf in ((old, old_pdf), (new, new_pdf)):
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b"x")
        job.extraction = {"storage": {"uploaded_at": OLD if job is old else RECENT},
                          "notes": [{"pdf_path": to_stored(pdf), "pdf_file_id": f"pdf-{job.id}"}]}
        job.pdf_path = to_stored(pdf)
    db.commit()
    sc.cleanup(db, retention_days=30, check=in_drive)
    assert not old_pdf.exists() and new_pdf.exists()


def test_release_pdf_route_redirects_to_the_pdf_drive_copy(db):
    from app.api.routers.comms import comms_release_pdf

    job = _release_job(db, [{"pdf_path": to_stored(workspace_path("release_notes") / "gone.pdf"), "pdf_file_id": "pdf1",
                             "pdf_drive_url": "https://drive.google.com/file/d/pdf1", "url": "https://docs.google.com/document/d/doc"}])
    response = comms_release_pdf(job.id, note=0, db=db)
    assert response.status_code == 307 and response.headers["location"] == "https://drive.google.com/file/d/pdf1"


def test_campaign_file_route_falls_back_to_drive(db):
    from app.api.routers.marketing import file as campaign_file

    row, folder = _campaign(db, [_asset("brief.pdf", "application/pdf", file_id="d1", drive_url="https://drive.google.com/file/d/d1", uploaded_at=OLD)])
    sc.cleanup(db, retention_days=30, check=in_drive)
    response = campaign_file(row.id, "brief.pdf", db=db)
    assert response.status_code == 307 and response.headers["location"] == "https://drive.google.com/file/d/d1"


def test_daily_trigger_starts_once_and_respects_the_off_switch(db, monkeypatch):
    from app.pipelines import registry, scheduler

    started = []
    monkeypatch.setattr(registry, "start_pipeline", lambda *a, **k: started.append(k) or None)
    scheduler._daily_storage_cleanup(db, datetime.utcnow())
    assert len(started) == 1 and started[0]["trigger"] == "maintenance"

    def off(*a, **k):
        raise registry.PipelineNotReady("turned off")

    monkeypatch.setattr(registry, "start_pipeline", off)
    scheduler._daily_storage_cleanup(db, datetime.utcnow())   # no error when turned off


def test_cleanup_reads_candidates_from_the_stored_files_index(db):
    from app.models import StoredFile
    from app.services import stored_files

    due, folder = _campaign(db, [_asset("brief.pdf", "application/pdf", file_id="d1", uploaded_at=OLD)])
    recent, _ = _campaign(db, [_asset("new.pdf", "application/pdf", file_id="d2", uploaded_at=RECENT)])
    local_only, _ = _campaign(db, [_asset("draft.pdf", "application/pdf")])
    stored_files.reconcile(db)
    assert {r.owner_ref for r in db.query(StoredFile).all()} == {str(due.id), str(recent.id)}
    assert stored_files.due_owners(db, datetime.utcnow() - timedelta(days=30))["campaign"] == {str(due.id)}
    before = stored_files.usage(db)
    assert before["server_files"] == 2 and before["server_bytes"] == 2000

    sc.cleanup(db, retention_days=30, check=in_drive)
    row = db.query(StoredFile).filter(StoredFile.owner_ref == str(due.id)).one()
    assert row.local_deleted_at is not None and not (folder / "brief.pdf").exists()
    after = stored_files.usage(db)
    assert after["server_files"] == 1 and after["drive_only_files"] == 1
    assert stored_files.due_owners(db, datetime.utcnow() - timedelta(days=30))["campaign"] == set()


def test_a_file_missing_from_the_index_is_never_deleted(db):
    from app.models import StoredFile
    from app.services import stored_files

    first, _ = _campaign(db, [_asset("a.pdf", "application/pdf", file_id="d1", uploaded_at=RECENT)])
    stored_files.reconcile(db)
    late, folder = _campaign(db, [_asset("b.pdf", "application/pdf", file_id="d2", uploaded_at=OLD)])  # not recorded
    sc.cleanup(db, retention_days=30, check=in_drive)
    assert (folder / "b.pdf").exists()
    assert db.query(StoredFile).filter(StoredFile.owner_ref == str(late.id)).count() == 0


def test_two_notes_with_the_same_image_name_get_two_rows(db):
    """Two notes of one release each had a figure-4.png: the stored_files rows (unique per job and name) collided
    and the published job ended as error:uploaded."""
    from app.models import StoredFile
    from app.services import stored_files

    folder = workspace_path("release_notes")
    (folder / "note-1").mkdir(parents=True, exist_ok=True)
    (folder / "note-2").mkdir(parents=True, exist_ok=True)
    one, two = folder / "note-1" / "figure-4.png", folder / "note-2" / "figure-4.png"
    for path in (one, two):
        path.write_bytes(b"x")
    pdf1, pdf2 = _files("n1.pdf", "n2.pdf")
    job = _release_job(db, [
        {"pdf_path": to_stored(pdf1), "pdf_file_id": "p1", "images": [{"path": to_stored(one), "drive_file_id": "i1"}]},
        {"pdf_path": to_stored(pdf2), "pdf_file_id": "p2", "images": [{"path": to_stored(two), "drive_file_id": "i2"}]},
    ])
    stored_files.sync_release_job(db, job)
    rows = {r.name: r.drive_file_id for r in db.query(StoredFile).filter(StoredFile.owner_ref == str(job.id))}
    assert rows == {"n1.pdf": "p1", "n2.pdf": "p2", "figure-4.png": "i1", "note-2/figure-4.png": "i2"}
    stored_files.sync_release_job(db, job)   # a second sync updates the same rows, adds none
    assert db.query(StoredFile).filter(StoredFile.owner_ref == str(job.id)).count() == 4
