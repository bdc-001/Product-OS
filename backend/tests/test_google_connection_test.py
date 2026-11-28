"""AC-4627: Test connection for Google checks every configured place, not only the key: output folders exist, are
folders, are not in the trash and the bot can add files; the Sheet is editable; the template is a Doc. A pasted
link is saved as its id. A fake Drive stands in for Google (no network)."""

import json
import sys
import types

import pytest

from app.connections import registry

BOT = "loop-bot@example.iam.gserviceaccount.com"
FOLDER, SHEET, DOC = registry.FOLDER_MIME, registry.SHEET_MIME, registry.DOC_MIME


class _HttpError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.resp = types.SimpleNamespace(status=status)


class _Call:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class _Drive:
    def __init__(self, items):
        self.items = items

    def about(self):
        return types.SimpleNamespace(get=lambda fields: _Call(lambda: {"user": {"emailAddress": BOT}}))

    def files(self):
        def get(fileId, fields, supportsAllDrives):
            def run():
                if fileId not in self.items:
                    raise _HttpError(404)
                return self.items[fileId]
            return _Call(run)
        return types.SimpleNamespace(get=get)


@pytest.fixture
def fake_google(monkeypatch):
    items: dict = {}
    oauth = types.ModuleType("google.oauth2")
    oauth.service_account = types.SimpleNamespace(Credentials=types.SimpleNamespace(from_service_account_info=lambda info, scopes: object()))
    discovery = types.ModuleType("googleapiclient.discovery")
    discovery.build = lambda *a, **k: _Drive(items)
    errors = types.ModuleType("googleapiclient.errors")
    errors.HttpError = _HttpError
    monkeypatch.setitem(sys.modules, "google.oauth2", oauth)
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", discovery)
    monkeypatch.setitem(sys.modules, "googleapiclient.errors", errors)
    return items


def _values(**extra):
    return {"service_account_json": json.dumps({"client_email": BOT}), **extra}


def _item(name, mime, *, add=True, edit=True, trashed=False):
    return {"id": name, "name": name, "mimeType": mime, "trashed": trashed, "capabilities": {"canAddChildren": add, "canEdit": edit}}


def test_everything_usable_passes_and_lists_what_was_checked(fake_google):
    fake_google.update({"root1234567": _item("Outputs", FOLDER), "sheet123456": _item("Features", SHEET), "doc12345678": _item("Template", DOC)})
    result = registry._test_google(_values(drive_root="https://drive.google.com/drive/folders/root1234567?usp=sharing",
                                           sheet_id="sheet123456", release_note_template_doc_id="doc12345678"))
    assert result.ok and BOT in result.message and "Outputs" in result.message and "Features" in result.message


@pytest.mark.parametrize("item, words", [
    (None, "not shared with"),                                         # wrong id, or the bot was never added
    (_item("Outputs", FOLDER, add=False), "cannot add files"),          # a viewer
    (_item("Outputs", FOLDER, trashed=True), "in the trash"),
    (_item("Report", DOC), "not a folder"),
])
def test_an_unusable_output_folder_fails_with_a_clear_message(fake_google, item, words):
    if item:
        fake_google["root1234567"] = item
    result = registry._test_google(_values(drive_root="root1234567"))
    assert not result.ok and words in result.message and "Marketing Drive root" in result.message


def test_a_view_only_sheet_and_a_missing_output_folder_fail(fake_google):
    fake_google["sheet123456"] = _item("Features", SHEET, edit=False)
    result = registry._test_google(_values(sheet_id="sheet123456"))
    assert not result.ok and "can only view" in result.message and "No output folder" in result.message


def test_links_are_kept_as_ids():
    assert registry.google_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp?usp=sharing") == "1AbCdEfGhIjKlMnOp"
    assert registry.google_id("https://docs.google.com/spreadsheets/d/1XyZ_abcdefghijkl-123/edit#gid=0") == "1XyZ_abcdefghijkl-123"
    assert registry.google_id("https://drive.google.com/open?id=1QwErTyUiOpAsDfGh") == "1QwErTyUiOpAsDfGh"
    assert registry.google_id("0AFxyzSharedDriveId12") == "0AFxyzSharedDriveId12"
    assert registry.google_id("") == ""
