"""Regression tests for the pre-deploy review: daily-sync branch and library tag filter."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CodebaseSnapshot, LibraryDocument, Repository


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_daily_sync_indexes_the_product_branch_not_the_last_release(monkeypatch):
    from app.services import refresh

    db = _db()
    db.add(Repository(name="web-app", provider="bitbucket", remote_url="https://bitbucket.org/acme/web-app.git",
                      default_branch="main", product_branch="main", tracked=True))
    db.add(CodebaseSnapshot(path="/x", branch="release/2026-10-09", commit_sha="abc"))   # a release job indexed this last
    db.commit()
    assert refresh._product_branch(db) == "main"


def test_bare_local_checkout_keeps_its_current_branch():
    from app.services import refresh

    db = _db()
    db.add(CodebaseSnapshot(path="/x", branch="feature/local", commit_sha="abc"))
    db.commit()
    assert refresh._product_branch(db) == "feature/local"


def test_library_tag_filter_matches_whole_tags_only():
    from app.services.knowledge import has_tag

    db = _db()
    db.add_all([
        LibraryDocument(title="PRD", filename="a.pdf", file_id="f1", tags=["prd", "prd:1:abc"]),
        LibraryDocument(title="Other", filename="b.pdf", file_id="f2", tags=["prd:12:def", "notes"]),
        LibraryDocument(title="Plain", filename="c.pdf", file_id="f3", tags=[]),
    ])
    db.commit()
    assert [d.title for d in db.query(LibraryDocument).filter(has_tag("prd"))] == ["PRD"]
    assert [d.title for d in db.query(LibraryDocument).filter(has_tag("prd:1:abc"))] == ["PRD"]
    assert db.query(LibraryDocument).filter(has_tag("prd:1")).count() == 0
