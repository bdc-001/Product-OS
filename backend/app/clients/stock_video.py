"""Stock video search (Pexels, Pixabay) for launch-film b-roll: real people at work.

Each workspace brings its own keys (Settings → Connections, Marketing). The API hosts are fixed here; file and preview
links the providers return are fetched only through `clients.http.open_public` / `fetch_public` (public addresses,
redirects re-checked, size caps). Both licences allow free commercial use without attribution; they forbid selling
unaltered copies and implying that the people shown endorse anything, so a film uses footage as atmosphere only.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.clients.http import get, open_public

log = logging.getLogger(__name__)

PEXELS_SEARCH = "https://api.pexels.com/videos/search"
PIXABAY_SEARCH = "https://pixabay.com/api/videos/"
LICENCES = {"pexels": "Pexels License (free commercial use, no attribution required)",
            "pixabay": "Pixabay Content License (free commercial use, no attribution required)"}
MAX_DOWNLOAD = 120 * 1024 * 1024
MAX_EDGE = 3840


class StockVideoError(RuntimeError):
    pass


@dataclass
class ClipFile:
    url: str
    width: int
    height: int


@dataclass
class Clip:
    provider: str
    id: str
    page_url: str
    author: str
    duration: float
    width: int
    height: int
    preview: str
    tags: str = ""
    files: list[ClipFile] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.id}"

    def out(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k != "files"} | {"key": self.key, "licence": LICENCES.get(self.provider, "")}

    def best_file(self, max_edge: int = MAX_EDGE) -> ClipFile | None:
        """The largest landscape file no wider than `max_edge` (4K when there is one), else the smallest above it."""
        files = sorted((f for f in self.files if f.url and f.width >= f.height), key=lambda f: f.width)
        fitting = [f for f in files if f.width <= max_edge]
        return fitting[-1] if fitting else (files[0] if files else None)


def _pexels(data: dict) -> list[Clip]:
    out = []
    for v in data.get("videos") or []:
        files = [ClipFile(str(f.get("link") or ""), int(f.get("width") or 0), int(f.get("height") or 0))
                 for f in v.get("video_files") or [] if str(f.get("file_type") or "").endswith("mp4")]
        out.append(Clip("pexels", str(v.get("id")), str(v.get("url") or ""), str((v.get("user") or {}).get("name") or ""),
                        float(v.get("duration") or 0), int(v.get("width") or 0), int(v.get("height") or 0), str(v.get("image") or ""),
                        files=files))
    return out


def _pixabay(data: dict) -> list[Clip]:
    out = []
    for v in data.get("hits") or []:
        sizes = v.get("videos") or {}
        files = [ClipFile(str(s.get("url") or ""), int(s.get("width") or 0), int(s.get("height") or 0)) for s in sizes.values() if isinstance(s, dict)]
        big = max(files, key=lambda f: f.width, default=ClipFile("", 0, 0))
        preview = next((str(s.get("thumbnail")) for s in (sizes.get("large"), sizes.get("medium")) if isinstance(s, dict) and s.get("thumbnail")), "")
        out.append(Clip("pixabay", str(v.get("id")), str(v.get("pageURL") or ""), str(v.get("user") or ""), float(v.get("duration") or 0),
                        big.width, big.height, preview, str(v.get("tags") or ""), files))
    return out


def search(provider: str, key: str, query: str, *, per_page: int = 8, page: int = 1, orientation: str = "landscape") -> list[Clip]:
    """Clips for `query` from one provider (`page`: which page of results, from 1). `orientation`: "landscape" keeps
    landscape clips only (landscape films); "any" keeps both (portrait films crop landscape clips around the subject)."""
    if not key:
        return []
    try:
        return _search(provider, key, query, per_page, max(1, int(page)), orientation)
    except StockVideoError:
        raise
    except Exception as exc:  # network errors carry the URL, and Pixabay's key is in its query: never pass them on
        log.warning("Stock search on %s failed: %s", provider, type(exc).__name__)
        raise StockVideoError(f"{provider} search failed ({type(exc).__name__}).") from None


def _search(provider: str, key: str, query: str, per_page: int, page: int = 1, orientation: str = "landscape") -> list[Clip]:
    if provider == "pexels":
        response = get(PEXELS_SEARCH, headers={"Authorization": key}, params={"query": query, **({"orientation": "landscape"} if orientation == "landscape" else {}), "size": "medium",
                                                                            "per_page": per_page, "page": page}, timeout=20)
        parse = _pexels
    elif provider == "pixabay":
        response = get(PIXABAY_SEARCH, params={"key": key, "q": query[:100], "video_type": "film", "safesearch": "true", "per_page": max(3, per_page), "page": page}, timeout=20)
        parse = _pixabay
    else:
        raise StockVideoError(f"Unknown stock provider {provider}.")
    if response.status_code != 200:
        raise StockVideoError(f"{provider} search failed (HTTP {response.status_code}).")
    return [c for c in parse(response.json() or {}) if (orientation != "landscape" or c.width >= c.height) and c.best_file()]


def download(clip: Clip, path: Path, *, max_bytes: int = MAX_DOWNLOAD) -> Path:
    """The clip's best file, streamed to `path` (public addresses only, capped)."""
    chosen = clip.best_file()
    if not chosen:
        raise StockVideoError(f"{clip.key} has no downloadable file.")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    size = 0
    with open_public(chosen.url, timeout=60) as response:
        if response.status_code != 200:
            raise StockVideoError(f"{clip.key} download failed (HTTP {response.status_code}).")
        with part.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                size += len(chunk)
                if size > max_bytes:
                    out.close()
                    part.unlink(missing_ok=True)
                    raise StockVideoError(f"{clip.key} is larger than {max_bytes // (1024 * 1024)} MB.")
                out.write(chunk)
    part.replace(path)
    return path
