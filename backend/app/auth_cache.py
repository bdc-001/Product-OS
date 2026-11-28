"""Short-lived cache of resolved principals in Redis (REDIS_URL).

Resolving a native session reads the session, user, workspace and membership rows: several statements
per request, and the UI polls every few seconds, so the result is cached for TTL seconds. The access
token is still verified on every request; only the database lookups are skipped. Sign-out, entering a
workspace, role changes and removals clear the user's entries at once (`forget_user`).

Without REDIS_URL, or while Redis is unreachable, every request resolves from the database.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

TTL = 30
PREFIX = "auth:v3"
RETRY_AFTER = 30  # seconds to skip Redis after a failure

_lock = threading.Lock()
_state: dict[str, Any] = {"client": None, "url": "", "down_until": 0.0}


def _client():
    url = (settings.env_value("redis_url") or "").strip()
    if not url:
        return None
    with _lock:
        if time.monotonic() < _state["down_until"]:
            return None
        if _state["client"] is None or _state["url"] != url:
            import redis

            _state["client"] = redis.Redis.from_url(url, socket_timeout=0.25, socket_connect_timeout=0.25, decode_responses=True)
            _state["url"] = url
        return _state["client"]


def _failed(exc: Exception) -> None:
    with _lock:
        first = time.monotonic() >= _state["down_until"]
        _state["down_until"] = time.monotonic() + RETRY_AFTER
    if first:
        log.warning("auth cache: Redis unavailable (%s); resolving sessions from the database for %ss", exc.__class__.__name__, RETRY_AFTER)


GEN_PREFIX = "auth:gen"  # outside PREFIX: forget_all must not reset the counters
GEN_TTL = 7 * 24 * 3600


def _gen_keys(user_id: int) -> list[str]:
    return [f"{GEN_PREFIX}:all", f"{GEN_PREFIX}:u{int(user_id)}"]


def key(user_id: int, session_id: str) -> str:
    """The cache key, read BEFORE the database lookup. It carries the user's generation: forget_user bumps it,
    so a request that read the old role and caches it afterwards writes to a key nobody reads any more.
    "" (no caching) when Redis cannot be reached."""
    client = _client()
    if client is None:
        return ""
    try:
        everyone, user = client.mget(_gen_keys(user_id))
    except Exception as exc:
        _failed(exc)
        return ""
    # The session id comes from a signed token, but it is hashed anyway: keys stay short and opaque.
    scope = hashlib.sha256(json.dumps([user_id, session_id]).encode()).hexdigest()[:24]
    return f"{PREFIX}:u{int(user_id)}:g{int(everyone or 0)}.{int(user or 0)}:{scope}"


def _bump(gen_key: str) -> None:
    client = _client()
    if client is None:
        return
    try:
        client.incr(gen_key)
        client.expire(gen_key, GEN_TTL)  # longer than any cached entry, so an expired counter restarts safely
    except Exception as exc:
        _failed(exc)


def get(cache_key: str) -> dict | None:
    client = _client()
    if client is None or not cache_key:
        return None
    try:
        raw = client.get(cache_key)
    except Exception as exc:
        _failed(exc)
        return None
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def put(cache_key: str, value: dict) -> None:
    client = _client()
    if client is None or not cache_key:
        return
    try:
        client.set(cache_key, json.dumps(value), ex=TTL)
    except Exception as exc:
        _failed(exc)


def _forget(pattern: str) -> None:
    client = _client()
    if client is None:
        return
    try:
        keys = list(client.scan_iter(match=pattern, count=500))
        if keys:
            client.delete(*keys)
    except Exception as exc:
        _failed(exc)


def forget_user(user_id: int | None) -> None:
    """Drop a user's cached sessions (signed out, entered a workspace, role changed, removed)."""
    if user_id:
        _bump(_gen_keys(user_id)[1])
        _forget(f"{PREFIX}:u{int(user_id)}:*")


def forget_all() -> None:
    """Drop every cached session (a workspace was deleted or renamed)."""
    _bump(_gen_keys(0)[0])
    _forget(f"{PREFIX}:*")
