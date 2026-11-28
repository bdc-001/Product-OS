"""Rate limits and failed-sign-in locks for the public sign-in routes (AC-4587).

With REDIS_URL the counters live in Redis, shared by every process. If Redis does not answer, the check
fails closed (RateLimitUnavailable): sign-in waits rather than allowing unlimited password guesses.
Without REDIS_URL (a laptop, tests) the counters live in this process.
"""

from __future__ import annotations

import hashlib
import threading
import time

from app.config import settings


class RateLimitUnavailable(RuntimeError):
    """Redis is configured but did not answer."""


_lock = threading.Lock()
_memory: dict[str, tuple[int, float]] = {}  # key -> (count, window end)
_redis = None
_redis_url = ""


def _client():
    global _redis, _redis_url
    url = (settings.env_value("redis_url") or "").strip()
    if not url:
        return None
    if _redis is None or url != _redis_url:
        import redis

        _redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        _redis_url = url
    return _redis


def _key(name: str, subject: str) -> str:
    return f"rl:v1:{name}:{hashlib.sha256(subject.strip().lower().encode()).hexdigest()[:32]}"


def _incr(key: str, window: int) -> int:
    client = _client()
    if client is None:
        stamp = time.monotonic()
        with _lock:
            count, ends = _memory.get(key, (0, 0.0))
            if ends <= stamp:
                count, ends = 0, stamp + window
            count += 1
            _memory[key] = (count, ends)
            return count
    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        return int(pipe.execute()[0])
    except Exception as exc:  # fail closed
        raise RateLimitUnavailable("rate limit store unavailable") from exc


def _get(key: str) -> int:
    client = _client()
    if client is None:
        with _lock:
            count, ends = _memory.get(key, (0, 0.0))
            return count if ends > time.monotonic() else 0
    try:
        return int(client.get(key) or 0)
    except Exception as exc:
        raise RateLimitUnavailable("rate limit store unavailable") from exc


def _delete(key: str) -> None:
    client = _client()
    if client is None:
        with _lock:
            _memory.pop(key, None)
        return
    try:
        client.delete(key)
    except Exception:
        pass  # a stale failure counter only makes the lock stricter


def allow(name: str, subject: str, limit: int, window_seconds: int) -> bool:
    """Count one attempt; False once `limit` attempts happened in the window."""
    return _incr(_key(name, subject), window_seconds) <= limit


# Failed sign-ins per account: the 10th failure within 15 minutes locks the email for a full 15 minutes from
# that moment (a separate lock key, so spreading guesses over the window does not shorten the lock). The lock
# applies whether or not the account exists, so it reveals nothing.
LOCK_AFTER = 10
LOCK_SECONDS = 15 * 60


def _set(key: str, seconds: int) -> None:
    client = _client()
    if client is None:
        with _lock:
            _memory[key] = (LOCK_AFTER, time.monotonic() + seconds)
        return
    try:
        client.set(key, LOCK_AFTER, ex=seconds)
    except Exception as exc:
        raise RateLimitUnavailable("rate limit store unavailable") from exc


def locked(email: str) -> bool:
    return _get(_key("login-lock", email)) >= LOCK_AFTER


def record_failure(email: str) -> None:
    if _incr(_key("login-fail", email), LOCK_SECONDS) >= LOCK_AFTER:
        _set(_key("login-lock", email), LOCK_SECONDS)
        _delete(_key("login-fail", email))


def clear_failures(email: str) -> None:
    _delete(_key("login-fail", email))
    _delete(_key("login-lock", email))


def reset_memory() -> None:
    """Tests: forget the in-process counters."""
    with _lock:
        _memory.clear()
