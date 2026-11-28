"""Release-note images: public only while Google Docs inserts them (it fetches inline images anonymously)."""

from types import SimpleNamespace

import pytest

from app.services import gdocs


class FakeDrive:
    def __init__(self):
        self.calls = []

    def permissions(self):
        drive = self

        class Permissions:
            def create(self, fileId, body, supportsAllDrives=True, fields=None):
                drive.calls.append(("create", fileId, body.get("type"), body.get("domain")))
                return SimpleNamespace(execute=lambda: {"id": f"perm-{fileId}-{body['type']}"})

            def delete(self, fileId, permissionId, supportsAllDrives=True):
                drive.calls.append(("delete", fileId, permissionId))
                return SimpleNamespace(execute=lambda: {})
        return Permissions()

    def files(self):
        drive = self

        class Files:
            def create(self, body, media_body, fields, supportsAllDrives=True):
                drive.calls.append(("upload", body["name"]))
                return SimpleNamespace(execute=lambda: {"id": "img1"})
        return Files()


@pytest.fixture
def drive(monkeypatch):
    fake = FakeDrive()
    monkeypatch.setattr(gdocs, "_drive", lambda: fake)
    return fake


def test_images_are_public_only_while_the_doc_is_written(drive, monkeypatch):
    monkeypatch.setattr(gdocs.settings, "gdrive_domain", "example.com", raising=False)
    with gdocs.images_public(["a", "b", "a", ""]):
        assert drive.calls == [("create", "a", "anyone", None), ("create", "b", "anyone", None)]  # open for Docs
        drive.calls.clear()
    assert drive.calls == [  # afterwards: the domain keeps access, the public link is gone
        ("create", "a", "domain", "example.com"), ("delete", "a", "perm-a-anyone"),
        ("create", "b", "domain", "example.com"), ("delete", "b", "perm-b-anyone"),
    ]


def test_a_failed_doc_write_still_removes_the_public_links(drive, monkeypatch):
    monkeypatch.setattr(gdocs.settings, "gdrive_domain", "", raising=False)
    with pytest.raises(RuntimeError, match="Docs said no"):
        with gdocs.images_public(["a"]):
            raise RuntimeError("Docs said no")
    assert drive.calls[-1] == ("delete", "a", "perm-a-anyone")
    assert not any(call[0] == "create" and call[2] == "domain" for call in drive.calls)  # no domain set: link only removed


def test_upload_gives_no_public_access_by_itself(drive, tmp_path, monkeypatch):
    png = tmp_path / "shot.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    monkeypatch.setattr(gdocs, "_assets_parent", lambda: "")
    monkeypatch.setattr("googleapiclient.http.MediaFileUpload", lambda *a, **k: object())
    file_id, uri = gdocs.upload_screenshot(png, "release/2026-11-10")
    assert (file_id, uri) == ("img1", gdocs.inline_image_uri("img1"))
    assert [call[0] for call in drive.calls] == ["upload"]


def test_image_file_id_reads_the_inline_uri():
    assert gdocs.image_file_id(gdocs.inline_image_uri("1W06dRi0ZTU4k3LJUt_-6")) == "1W06dRi0ZTU4k3LJUt_-6"
    assert gdocs.image_file_id("https://example.com/no-id") == ""
