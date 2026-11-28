"""Screenshots of a feature's real screens, uploaded by people for its launch films (Launches → the feature →
Screens for films).

Films rebuild the feature's real screens, so a video format is produced only when the feature has at least
MIN_SCREENS uploads (`ready`). Files live in `workspace_path("marketing", "features", <id>, "screens")` with a
`manifest.json` (`{"version": 1, "screens": [{id, caption, outcome, filename, width, height, uploaded_at, uploaded_by}]}`; `outcome`
= the screen shows the result for the buyer, which a launch film proves the feature on).
Uploads are PNG, JPEG or WebP (checked by their bytes), at most MAX_BYTES each and MAX_SCREENS per feature, and are
stored as PNG at most MAX_WIDTH px wide. They are working files, never sent to Drive, so storage cleanup keeps them.

`for_brief(brief)` lists what a film may show: these uploads first (ids `upload:<feature id>:<screen id>`), then
the release-note captures (`marketing_onepager.verified_screenshots`); `screen_path(id)` resolves an upload id to
its file (`marketing_onepager.screenshot_path` hands such ids here, so films stage them like any capture).
"""

from __future__ import annotations

import fcntl
import json
import logging
import re
import uuid
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from pathlib import Path

log = logging.getLogger(__name__)

MIN_SCREENS = 2
MAX_SCREENS = 5
MAX_BYTES = 10 * 1024 * 1024
MAX_WIDTH = 2560
MAX_PIXELS = 50_000_000  # refuses decompression bombs before decoding
MAX_CAPTION = 200
ID_PREFIX = "upload:"
NEEDED_MESSAGE = ("No screens of this feature could be found or captured, and launch films rebuild the real product. "
                  "Set the repository's frontend folder (Settings → Repositories) so Loop can capture them from code, "
                  "or upload screenshots (Launches → the feature → Screens for films), then retry.")

_SCREEN_ID = re.compile(r"^[a-f0-9]{12}$")


class ScreenError(ValueError):
    """A refused upload or edit; the message is for the person."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _feature_id(value) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def folder(feature_id: int) -> Path:
    from app.storage import workspace_path

    number = _feature_id(feature_id)
    if number is None:
        raise ScreenError("Unknown feature.", 404)
    return workspace_path("marketing", "features", str(number), "screens")


def _read(root: Path) -> list[dict]:
    try:
        data = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        log.warning("Feature screens manifest in %s is unreadable", root)
        return []
    screens = data.get("screens") if isinstance(data, dict) else None
    return [s for s in screens or [] if isinstance(s, dict) and _SCREEN_ID.match(str(s.get("id") or ""))]


def _write(root: Path, screens: list[dict]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "manifest.tmp"
    tmp.write_text(json.dumps({"version": 1, "screens": screens}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(root / "manifest.json")


@contextmanager
def _locked(root: Path):
    """One change at a time per feature, across processes (API workers and the worker)."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _file(root: Path, screen: dict) -> Path | None:
    name = str(screen.get("filename") or "")
    path = (root / name).resolve()
    return path if name and path.parent == root.resolve() and path.is_file() else None


def _out(root: Path, screen: dict) -> dict:
    return {"id": screen["id"], "caption": str(screen.get("caption") or ""), "outcome": bool(screen.get("outcome")),
            "prompt": str(screen.get("prompt") or ""), "path": _file(root, screen),
            "width": screen.get("width"), "height": screen.get("height"),
            "uploaded_at": screen.get("uploaded_at"), "uploaded_by": screen.get("uploaded_by") or ""}


def list_for(feature_id: int) -> list[dict]:
    """The feature's uploaded screens in upload order (id, caption, path, width, height, uploaded_at, uploaded_by);
    screens whose file is missing are left out."""
    try:
        root = folder(feature_id)
    except ScreenError:
        return []
    return [item for item in (_out(root, s) for s in _read(root)) if item["path"] is not None]


def ready(feature_id) -> bool:
    """Enough screens for a launch film."""
    return len(list_for(feature_id)) >= MIN_SCREENS


def _kind(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return ""


def _normalise(data: bytes) -> tuple[bytes, int, int]:
    """Decode the upload and re-encode it as PNG at most MAX_WIDTH wide (drops metadata and anything else
    hidden in the file)."""
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(data)) as probe:
            if probe.format not in {"PNG", "JPEG", "WEBP"}:
                raise ScreenError("Upload a PNG, JPEG or WebP screenshot.", 415)
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise ScreenError("This screenshot is too large; capture a smaller area of the screen.", 413)
            probe.verify()
        with Image.open(BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGBA" if image.mode in {"RGBA", "LA", "P", "PA"} else "RGB")
            if image.width > MAX_WIDTH:
                image = image.resize((MAX_WIDTH, max(1, round(image.height * MAX_WIDTH / image.width))), Image.LANCZOS)
            out = BytesIO()
            image.save(out, format="PNG", optimize=True)
            return out.getvalue(), image.width, image.height
    except ScreenError:
        raise
    except Exception as exc:  # Pillow raises many types for broken or hostile files
        log.info("Feature screen upload refused: %s", type(exc).__name__)
        raise ScreenError("This file could not be read as an image. Upload a PNG, JPEG or WebP screenshot.", 422) from None


def _clean_caption(value: str) -> str:
    return " ".join(str(value or "").split())[:MAX_CAPTION]


def add(feature_id: int, data: bytes, *, caption: str = "", uploaded_by: str = "", prompt: str = "") -> dict:
    """Store one screenshot. Raises ScreenError (with a message for the person) when it is refused."""
    if not data:
        raise ScreenError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ScreenError("Keep each screenshot under 10 MB.", 413)
    if not _kind(data):
        raise ScreenError("Upload a PNG, JPEG or WebP screenshot.", 415)
    root = folder(feature_id)
    if len(list_for(feature_id)) >= MAX_SCREENS:  # cheap check before decoding; repeated under the lock
        raise ScreenError(f"A feature has at most {MAX_SCREENS} screens for films. Remove one first.", 409)
    png, width, height = _normalise(data)
    with _locked(root):
        screens = [s for s in _read(root) if _file(root, s) is not None]
        if len(screens) >= MAX_SCREENS:
            raise ScreenError(f"A feature has at most {MAX_SCREENS} screens for films. Remove one first.", 409)
        screen_id = uuid.uuid4().hex[:12]
        filename = f"{screen_id}.png"
        (root / filename).write_bytes(png)
        screen = {"id": screen_id, "caption": _clean_caption(caption), "prompt": _clean_caption(prompt), "filename": filename, "width": width, "height": height,
                  "uploaded_at": datetime.utcnow().isoformat(timespec="seconds"), "uploaded_by": str(uploaded_by or "")[:200]}
        _write(root, [*screens, screen])
    return _out(root, screen)


def update_caption(feature_id: int, screen_id: str, caption: str | None = None, *, outcome: bool | None = None) -> dict:
    """Change a screen's caption and/or whether it shows the outcome for the buyer (films prove the feature on those)."""
    root = folder(feature_id)
    with _locked(root):
        screens = _read(root)
        screen = next((s for s in screens if s["id"] == screen_id), None)
        if screen is None or _file(root, screen) is None:
            raise ScreenError("Screen not found.", 404)
        if caption is not None:
            screen["caption"] = _clean_caption(caption)
        if outcome is not None:
            screen["outcome"] = bool(outcome)
        _write(root, screens)
    return _out(root, screen)


def remove(feature_id: int, screen_id: str) -> None:
    root = folder(feature_id)
    with _locked(root):
        screens = _read(root)
        screen = next((s for s in screens if s["id"] == screen_id), None)
        if screen is None:
            raise ScreenError("Screen not found.", 404)
        path = _file(root, screen)
        if path is not None:
            path.unlink(missing_ok=True)
        _write(root, [s for s in screens if s["id"] != screen_id])


def file_path(feature_id: int, screen_id: str) -> Path | None:
    if not _SCREEN_ID.match(str(screen_id or "")):
        return None
    try:
        root = folder(feature_id)
    except ScreenError:
        return None
    screen = next((s for s in _read(root) if s["id"] == screen_id), None)
    return _file(root, screen) if screen else None


def screen_id(feature_id: int, sid: str) -> str:
    """The id films use for an uploaded screen."""
    return f"{ID_PREFIX}{int(feature_id)}:{sid}"


def screen_path(shot_id: str) -> Path | None:
    """The file of an `upload:<feature id>:<screen id>` id, or None (any other id, or no such file)."""
    text = str(shot_id or "")
    if not text.startswith(ID_PREFIX):
        return None
    feature, _, sid = text[len(ID_PREFIX):].partition(":")
    number = _feature_id(feature) if feature.isdigit() else None
    return file_path(number, sid) if number else None


def for_brief(brief: dict) -> list[dict]:
    """What a launch film may show, in this order: the feature's uploaded screens, then the release-note captures.
    Each: {"id", "caption", "section", "source": "upload" | "release_note", "width", "height"}."""
    feature_id = _feature_id((brief or {}).get("id"))
    shots = []
    if feature_id:
        for item in list_for(feature_id):
            captured = item.get("uploaded_by") == "Captured from code"
            shots.append({"id": screen_id(feature_id, item["id"]), "caption": item["caption"], "section": "", "outcome": bool(item.get("outcome")),
                          **({"prompt": item["prompt"]} if item.get("prompt") else {}),
                          "source": "captured" if captured else "upload", "width": item["width"], "height": item["height"]})
    try:
        from app.services.marketing_onepager import verified_screenshots

        captured = verified_screenshots((brief or {}).get("market_name") or "", (brief or {}).get("name") or "")
    except Exception:
        log.exception("Release-note screenshots for %r could not be listed", (brief or {}).get("name"))
        captured = []
    shots += [{**shot, "source": "release_note"} for shot in captured]
    return shots
