"""Screens for films (services/feature_screens.py): uploads, limits, what films see, the API gate, the video
format block, and the logo parts films build from (brand.logo_parts, marketing_video.stage_brand)."""

import json
import uuid
from pathlib import Path
from io import BytesIO
from queue import Queue

import pytest
from PIL import Image

from app import context
from app.services import feature_screens as screens
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def _image(fmt="PNG", size=(320, 200), colour=(30, 90, 200)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, colour).save(out, format=fmt)
    return out.getvalue()


@pytest.fixture
def feature_id():
    """A feature number of its own in the test workspace's folder (the service never reads the database)."""
    return 900_000 + uuid.uuid4().int % 99_999


def test_uploads_are_checked_by_their_bytes_and_normalised_to_png(feature_id):
    with pytest.raises(screens.ScreenError) as empty:
        screens.add(feature_id, b"")
    assert "empty" in str(empty.value)
    with pytest.raises(screens.ScreenError) as wrong:
        screens.add(feature_id, b"GIF89a" + b"\0" * 64)
    assert wrong.value.status == 415
    with pytest.raises(screens.ScreenError) as html:
        screens.add(feature_id, b"<svg onload=alert(1)>")
    assert html.value.status == 415
    with pytest.raises(screens.ScreenError) as broken:
        screens.add(feature_id, b"\x89PNG\r\n\x1a\n" + b"garbage" * 20)
    assert broken.value.status == 422 and "could not be read" in str(broken.value)
    with pytest.raises(screens.ScreenError) as big:
        screens.add(feature_id, b"\x89PNG\r\n\x1a\n" + b"\0" * screens.MAX_BYTES)
    assert big.value.status == 413

    jpeg = screens.add(feature_id, _image("JPEG"), caption="  The   queue\nview ", uploaded_by="Asha")
    webp = screens.add(feature_id, _image("WEBP", size=(4000, 1000)))
    assert jpeg["caption"] == "The queue view" and jpeg["uploaded_by"] == "Asha"
    assert jpeg["path"].suffix == ".png" and jpeg["path"].read_bytes().startswith(b"\x89PNG")
    assert (webp["width"], webp["height"]) == (screens.MAX_WIDTH, 640)  # wide captures shrink to 2560 px
    with Image.open(webp["path"]) as stored:
        assert stored.format == "PNG" and stored.size == (2560, 640)
    manifest = json.loads((screens.folder(feature_id) / "manifest.json").read_text())
    assert [s["id"] for s in manifest["screens"]] == [jpeg["id"], webp["id"]]
    assert set(manifest["screens"][0]) == {"id", "caption", "prompt", "filename", "width", "height", "uploaded_at", "uploaded_by"}


def test_at_most_five_and_ready_from_two(feature_id):
    assert not screens.ready(feature_id)
    first = screens.add(feature_id, _image())
    assert not screens.ready(feature_id)
    screens.add(feature_id, _image())
    assert screens.ready(feature_id)
    for _ in range(3):
        screens.add(feature_id, _image())
    with pytest.raises(screens.ScreenError) as full:
        screens.add(feature_id, _image())
    assert full.value.status == 409 and "at most 5" in str(full.value)
    screens.update_caption(feature_id, first["id"], "Inbox")
    assert screens.list_for(feature_id)[0]["caption"] == "Inbox"
    screens.remove(feature_id, first["id"])
    assert len(screens.list_for(feature_id)) == 4 and not first["path"].exists()
    with pytest.raises(screens.ScreenError):
        screens.remove(feature_id, first["id"])
    assert not screens.ready(None) and not screens.ready("abc")


def test_films_see_uploads_first_then_release_note_captures(feature_id, monkeypatch):
    a = screens.add(feature_id, _image(), caption="Before")
    b = screens.add(feature_id, _image(), caption="After")
    monkeypatch.setattr("app.services.marketing_onepager.verified_screenshots",
                        lambda *names: [{"id": "notes/funnel/s1", "caption": "Captured", "section": "Setup"}])
    shots = screens.for_brief({"id": feature_id, "name": "Funnel"})
    assert [s["id"] for s in shots] == [f"upload:{feature_id}:{a['id']}", f"upload:{feature_id}:{b['id']}", "notes/funnel/s1"]
    assert shots[0] == {"id": f"upload:{feature_id}:{a['id']}", "caption": "Before", "section": "", "outcome": False, "source": "upload", "width": 320, "height": 200}
    screens.update_caption(feature_id, b["id"], outcome=True)                     # marked: films prove the feature on it
    marked = screens.for_brief({"id": feature_id, "name": "Funnel"})
    assert [s["outcome"] for s in marked[:2]] == [False, True] and marked[1]["caption"] == "After"  # the caption is kept
    assert shots[2]["source"] == "release_note"
    # Upload ids resolve to files like any capture, so films stage them unchanged.
    from app.services.marketing_onepager import screenshot_path

    assert screenshot_path(shots[0]["id"]) == a["path"] == screens.screen_path(shots[0]["id"])
    assert screens.for_brief({"name": "No id"}) == [{"id": "notes/funnel/s1", "caption": "Captured", "section": "Setup", "source": "release_note"}]


def test_screen_ids_and_manifest_entries_cannot_reach_other_files(feature_id, tmp_path):
    good = screens.add(feature_id, _image())
    for bad in (f"upload:{feature_id}:../../manifest", f"upload:{feature_id}:{good['id']}/..", "upload:../1:abc",
                f"upload:-{feature_id}:{good['id']}", f"upload:{feature_id}", "notes/x", f"upload:0:{good['id']}"):
        assert screens.screen_path(bad) is None, bad
    assert screens.file_path(feature_id, "../manifest.json") is None
    secret = tmp_path / "secret.png"
    secret.write_bytes(_image())
    root = screens.folder(feature_id)
    data = json.loads((root / "manifest.json").read_text())
    data["screens"].append({"id": "a" * 12, "caption": "", "filename": str(secret)})
    data["screens"].append({"id": "b" * 12, "caption": "", "filename": "../../secret.png"})
    (root / "manifest.json").write_text(json.dumps(data))
    assert [s["id"] for s in screens.list_for(feature_id)] == [good["id"]]
    assert screens.file_path(feature_id, "a" * 12) is None and screens.file_path(feature_id, "b" * 12) is None
    with pytest.raises(screens.ScreenError):
        screens.folder("../1")


def test_films_are_not_blocked_by_uploads_and_capture_screens_from_code(tmp_path, monkeypatch, feature_id):
    """No upload gate: a film starts, and the feature's screens are captured from the product's code and kept."""
    from app.services import film_capture, film_studio, marketing_content, marketing_manager as manager, release_shots

    written = []
    monkeypatch.setattr(marketing_content, "write_format", lambda brief, decision, assignment, previous=None, repair="": written.append(assignment["format"]) or {"title": "T", "body": "B"})
    monkeypatch.setattr(marketing_content, "render_format", lambda key, content, folder, progress: [{"filename": f"{key}.txt", "mime": "text/plain", "channel": key}])
    events = Queue()
    manager._format_lane({"id": feature_id, "name": "Funnel"}, {}, {"format": "youtube_short"}, {}, tmp_path, events)
    assert written == ["youtube_short"]

    def render_batch(specs, out, **kw):
        out.mkdir(parents=True, exist_ok=True)
        results = []
        for spec in specs:
            path = out / f"{spec['id']}.png"
            path.write_bytes(_image())
            results.append({"id": spec["id"], "status": "ok", "path": str(path), "caption": spec["caption"]})
        return results

    monkeypatch.setattr(release_shots, "readiness", lambda install=False: {"ok": True})
    monkeypatch.setattr(release_shots, "ui_root", lambda: tmp_path)
    monkeypatch.setattr(release_shots, "_ui_rel", lambda root: "web")
    monkeypatch.setattr(film_capture, "_component_paths", lambda request, context, ui_rel: ["web/src/Funnel.tsx"])
    monkeypatch.setattr(release_shots, "component_evidence", lambda paths, spec="": {"files": [{"path": p} for p in paths]})
    monkeypatch.setattr(release_shots, "plan_shots", lambda features, evidence: ([{"id": "funnel-1", "caption": "The funnel page"}, {"id": "funnel-2", "caption": "A filter applied"}], []))
    monkeypatch.setattr(release_shots, "render_batch", render_batch)
    monkeypatch.setattr("app.storage.from_stored", lambda value: Path(value))
    assert film_capture.capture_feature({"id": feature_id, "name": "Funnel", "description": "See where calls drop"}) == []
    kept = screens.for_brief({"id": feature_id, "name": "Funnel"})
    assert [s["source"] for s in kept[:2]] == ["captured", "captured"] and kept[0]["caption"] == "The funnel page"

    monkeypatch.setattr(release_shots, "readiness", lambda install=False: {"ok": False, "reason": "No frontend folder is set on the repository."})
    assert "No frontend folder" in film_capture.capture_feature({"id": feature_id, "name": "Funnel"})[0] or len(screens.list_for(feature_id)) >= 4

    # with no screens at all (nothing captured, nothing uploaded), a film stops with a message saying what to set up
    monkeypatch.setattr(film_studio, "screenshots", lambda brief: [])
    monkeypatch.setattr(film_capture, "capture_feature", lambda brief, wanted=4: ["No frontend folder is set on the repository."])
    with pytest.raises(ValueError, match="capture them from code"):
        film_studio.write_transcript({"id": feature_id, "name": "Funnel"}, {}, "youtube_short")


def _feature_in(who, name="Queue insights") -> int:
    from app.database import SessionLocal
    from app.models import MarketingFeature

    ctx = context.WorkspaceContext(id=who.workspace_id, slug=who.slug, name=who.slug, role="owner", user_id=who.user_id)
    with context.use(ctx):
        db = SessionLocal()
        try:
            row = MarketingFeature(name=name, identity=name.lower())
            db.add(row)
            db.commit()
            return row.id
        finally:
            db.close()


def test_viewers_see_screens_and_only_launch_editors_change_them(native, client):
    slug = f"screens-{uuid.uuid4().hex[:6]}"
    marketing, product = signed_in(slug, "marketing"), signed_in(slug, "product")
    fid = _feature_in(marketing)
    base = f"/api/marketing/features/{fid}/screens"
    upload = lambda who, data=None: client.post(base, headers=_headers(who), files={"file": ("s.png", data or _image(), "image/png")}, data={"caption": "Inbox"})

    assert upload(product).status_code == 403  # view level: no changes
    made = upload(marketing)
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["ready"] is False and body["min"] == 2 and body["max"] == 5 and "path" not in body["screens"][0]
    sid = body["screens"][0]["id"]
    assert body["screens"][0]["url"] == f"{base}/{sid}/file"
    assert upload(marketing, b"not an image").status_code == 415
    assert client.get(base, headers=_headers(product)).json()["screens"][0]["caption"] == "Inbox"
    shown = client.get(f"{base}/{sid}/file", headers=_headers(product))
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/png"
    assert shown.headers["content-security-policy"] == "sandbox" and shown.headers["x-content-type-options"] == "nosniff"
    assert client.patch(f"{base}/{sid}", headers=_headers(product), json={"caption": "x"}).status_code == 403
    assert client.delete(f"{base}/{sid}", headers=_headers(product)).status_code == 403
    assert client.patch(f"{base}/{sid}", headers=_headers(marketing), json={"caption": "Queue"}).json()["screens"][0]["caption"] == "Queue"
    assert client.delete(f"{base}/{sid}", headers=_headers(marketing)).json()["screens"] == []
    assert client.get("/api/marketing/features/987654321/screens", headers=_headers(marketing)).status_code == 404
    # Another workspace cannot read this feature's screens.
    outsider = signed_in(None, "owner")
    assert client.get(base, headers=_headers(outsider)).status_code == 404


# --- logo parts --------------------------------------------------------------------------------------------

def test_wordmark_upload_and_logo_parts(native, client, monkeypatch, tmp_path):
    from app.services import brand

    owner = signed_in(f"brand-{uuid.uuid4().hex[:6]}", "owner")
    h = _headers(owner)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="4"><text>Acme</text></svg>'
    listed = client.get("/api/workspace/brand", headers=h).json()["assets"]
    assert listed["wordmark"]["accepts"][0] == ".svg" and listed["mark"]["accepts"] == [".svg", ".png"]
    assert client.put("/api/workspace/brand/wordmark", headers=h, files={"file": ("w.png", svg, "image/png")}).status_code == 422  # bytes say SVG
    assert client.put("/api/workspace/brand/wordmark", headers=h, files={"file": ("w.svg", svg, "image/svg+xml")}).status_code == 200
    assert client.put("/api/workspace/brand/mark", headers=h, files={"file": ("m.png", _image(), "image/png")}).status_code == 200

    ctx = context.WorkspaceContext(id=owner.workspace_id, slug=owner.slug, name=owner.slug, role="owner", user_id=owner.user_id)
    with context.use(ctx):
        assert brand.logo_parts() == {"mark": True, "wordmark": True, "logo_dark": False, "logo_light": False}
        assert brand.pdf_wordmark().suffix == ".svg"
        from app.services.marketing_video import stage_brand

        stage_brand(tmp_path)
        assert (tmp_path / "brand-wordmark.svg").read_bytes() == svg
        assert b"data:image/png;base64," in (tmp_path / "brand-mark.svg").read_bytes()  # raster wrapped in SVG
        assert (tmp_path / "brand-logo-dark.svg").is_file()

    assert client.delete("/api/workspace/brand/wordmark", headers=h).status_code == 200
    with context.use(ctx):
        assert brand.logo_parts()["wordmark"] is False
        stage_brand(tmp_path)
        assert not (tmp_path / "brand-wordmark.svg").exists()  # never a generated stand-in for the wordmark
