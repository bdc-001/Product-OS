"""Session cache, run retention, daily evict and pagination (scale fixes)."""

import fnmatch
from dataclasses import replace
import uuid
from collections import Counter
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event

from app import auth_cache, context
from app.config import settings
from app.database import SessionLocal, engine
from app.models import Run, User
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


class FakeRedis:
    def __init__(self, broken: bool = False):
        self.data: dict[str, str] = {}
        self.broken = broken

    def _check(self):
        if self.broken:
            raise ConnectionError("redis down")

    def get(self, key):
        self._check()
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self._check()
        self.data[key] = value

    def scan_iter(self, match="*", count=None):
        self._check()
        return [k for k in list(self.data) if fnmatch.fnmatch(k, match)]

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)

    def mget(self, keys):
        self._check()
        return [self.data.get(k) for k in keys]

    def incr(self, key):
        self._check()
        self.data[key] = str(int(self.data.get(key) or 0) + 1)
        return int(self.data[key])

    def expire(self, key, seconds):
        self._check()

    def cached(self):
        return {k: v for k, v in self.data.items() if not k.startswith(auth_cache.GEN_PREFIX)}


@pytest.fixture
def fake_redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(auth_cache, "_client", lambda: fake)
    return fake


def _statements(fn) -> Counter:
    seen: Counter = Counter()

    def before(conn, cursor, statement, params, ctx, executemany):
        seen[statement.split()[0].upper()] += 1

    event.listen(engine, "before_cursor_execute", before)
    try:
        fn()
    finally:
        event.remove(engine, "before_cursor_execute", before)
    return seen


def test_cached_sessions_skip_the_database_lookups(native, client, fake_redis):
    who = signed_in(role="admin")
    first = client.get("/api/me", headers=_headers(who))
    assert first.status_code == 200 and len(fake_redis.cached()) == 1
    cold = _statements(lambda: client.get("/api/me", headers=_headers(signed_in(who.slug, "member"))))
    warm = _statements(lambda: client.get("/api/me", headers=_headers(who)))
    assert sum(warm.values()) < sum(cold.values())
    assert warm["UPDATE"] == 0 and warm["INSERT"] == 0
    assert client.get("/api/me", headers=_headers(who)).json()["workspace"]["slug"] == who.slug


def test_the_token_is_still_verified_on_a_cache_hit(native, client, fake_redis):
    import jwt

    who = signed_in(role="admin")
    assert client.get("/api/me", headers=_headers(who)).status_code == 200
    claims = jwt.decode(who.token, options={"verify_signature": False})
    forged = jwt.encode(claims, "another-secret-" + "x" * 40, algorithm="HS256", headers={"kid": "t1"})
    assert client.get("/api/me", headers=_headers(forged)).status_code == 401


def test_signing_out_everywhere_ends_a_cached_session_at_once(native, client, fake_redis):
    who = signed_in(role="member")
    assert client.get("/api/me", headers=_headers(who)).status_code == 200 and fake_redis.cached()
    assert client.post("/api/auth/logout-all", headers=_headers(who)).status_code == 200
    assert fake_redis.cached() == {}
    assert client.get("/api/me", headers=_headers(who)).status_code == 401


def test_a_role_change_clears_the_users_cached_sessions(fake_redis):
    fake_redis.set(auth_cache.key(1, "session-a"), "{}")
    fake_redis.set(auth_cache.key(1, "session-b"), "{}")
    fake_redis.set(auth_cache.key(12, "session-c"), "{}")
    auth_cache.forget_user(1)
    assert [k.split(":")[2] for k in fake_redis.cached()] == ["u12"]
    auth_cache.forget_all()
    assert fake_redis.cached() == {}


def test_a_lookup_that_raced_a_role_change_is_never_read(fake_redis):
    # A request reads the key, then the database (old role); the role changes; then the request caches.
    stale_key = auth_cache.key(1, "session-a")
    auth_cache.forget_user(1)
    auth_cache.put(stale_key, {"role": "owner"})
    assert auth_cache.get(auth_cache.key(1, "session-a")) is None
    other = auth_cache.key(12, "session-c")
    auth_cache.forget_all()
    assert auth_cache.key(12, "session-c") != other


def test_no_key_when_redis_is_down(monkeypatch):
    monkeypatch.setattr(auth_cache, "_client", lambda: FakeRedis(broken=True))
    assert auth_cache.key(1, "s") == ""
    auth_cache.put("", {"x": 1})  # no-op, no error


def test_without_redis_sessions_resolve_from_the_database(native, client, monkeypatch):
    broken = FakeRedis(broken=True)
    monkeypatch.setattr(auth_cache, "_client", lambda: broken)
    who = signed_in(role="admin")
    assert client.get("/api/me", headers=_headers(who)).status_code == 200
    monkeypatch.setattr(auth_cache, "_client", lambda: None)
    assert client.get("/api/me", headers=_headers(who)).status_code == 200


def test_unset_redis_url_means_no_cache(monkeypatch):
    monkeypatch.setattr(settings._base, "redis_url", "")
    assert auth_cache._client() is None
    assert auth_cache.get("anything") is None


def test_last_seen_is_written_at_most_every_few_minutes():
    from app.workspaces import ensure_user

    with context.system():
        db = SessionLocal()
        try:
            email = f"seen-{uuid.uuid4().hex[:8]}@example.com"
            user = ensure_user(db, email=email)
            db.commit()
            first = user.last_seen_at
            assert ensure_user(db, email=email.upper()).id == user.id  # found by email, any case
            assert user.last_seen_at == first
            user.last_seen_at = first - timedelta(minutes=10)
            db.commit()
            ensure_user(db, email=email)
            assert user.last_seen_at > first - timedelta(minutes=10)
        finally:
            db.close()


def test_old_finished_runs_are_pruned_and_active_ones_kept():
    from app.pipelines.scheduler import prune_old_runs

    now = datetime.utcnow()
    kind = f"prune-{uuid.uuid4().hex[:6]}"
    db = SessionLocal()
    try:
        old = now - timedelta(days=91)
        rows = [Run(kind=f"{kind}-a", status="completed", created_at=old), Run(kind=f"{kind}-b", status="failed", created_at=old),
                Run(kind=f"{kind}-c", status="running", created_at=old), Run(kind=f"{kind}-d", status="completed", created_at=now - timedelta(days=5))]
        db.add_all(rows)
        db.commit()
        ids = [row.id for row in rows]
    finally:
        db.close()
    prune_old_runs(now)
    db = SessionLocal()
    try:
        left = {row.kind.rsplit("-", 1)[1] for row in db.query(Run).filter(Run.id.in_(ids)).all()}
        assert left == {"c", "d"}
    finally:
        db.close()


def test_evict_runs_only_once_a_day_and_only_with_an_index(monkeypatch, tmp_path):
    from app.pipelines import scheduler

    started = []
    monkeypatch.setattr("app.services.jobs.enqueue", lambda db, kind, **kw: started.append(kind))
    db = SessionLocal()
    try:
        scheduler._daily_source_index_evict(db, datetime.utcnow())  # no repository/index in this workspace
        assert started == []
        index = tmp_path / "source.sqlite3"
        index.write_text("x")
        monkeypatch.setattr("app.services.source_index.index_path", lambda *a: index)
        from app.models import Repository
        repo = Repository(name="Evict test", remote_url="https://bitbucket.org/acme/evict.git")
        db.add(repo)
        db.commit()
        scheduler._daily_source_index_evict(db, datetime.utcnow())  # any repository with an index
        assert started == ["source-index-evict"]
        db.add(Run(kind="source-index-evict", status="completed", created_at=datetime.utcnow()))
        db.commit()
        scheduler._daily_source_index_evict(db, datetime.utcnow())
        assert started == ["source-index-evict"]
        db.delete(repo)
        db.commit()
    finally:
        db.close()


def test_lists_return_pages_with_a_next_offset(native, client):
    from app.models import AuditEvent

    t = signed_in(role="admin")
    slug, workspace_id = t.slug, t.workspace_id
    db = SessionLocal()
    try:
        with context.use(context.WorkspaceContext(id=workspace_id, slug=slug)):
            db.add_all([AuditEvent(actor="a@x", action="test.event", target=str(i)) for i in range(25)])
            db.commit()
    finally:
        db.close()
    first = client.get("/api/audit", headers=_headers(t)).json()
    assert len(first["events"]) == 20 and first["next_offset"] == 20
    rest = client.get("/api/audit?offset=20", headers=_headers(t)).json()
    assert len(rest["events"]) >= 5 and rest["next_offset"] is None
    assert client.get("/api/audit?limit=500", headers=_headers(t)).status_code == 422
    runs = client.get("/api/runs", headers=_headers(t)).json()
    assert "runs" in runs and len(runs["runs"]) <= 20


def test_release_view_is_built_once_while_nothing_changes(monkeypatch):
    from app.api.routers import releases as router
    from app.models import ReleasePack

    builds = []
    monkeypatch.setattr(router, "release_workspace", lambda db: builds.append(1) or {"releases": [], "warnings": [], "unlinked": {}, "history_limit": 300})
    router._cache.clear()
    db = SessionLocal()
    try:
        page = router.Page(offset=0, limit=20)
        router.releases(page=page, db=db)
        router.releases(q="x", page=page, db=db)
        assert len(builds) == 1
        db.add(ReleasePack(title="new draft"))
        db.commit()
        router.releases(page=page, db=db)
        assert len(builds) == 2
    finally:
        db.close()


def test_health_reports_the_latest_briefing_run():
    from datetime import datetime

    from app.api.routers import platform as router
    from app.services.pipeline import briefing_kind

    db = SessionLocal()
    try:
        row = Run(kind=briefing_kind(), status="completed", started_at=datetime.utcnow(), finished_at=datetime.utcnow(), result={})
        db.add(row)
        db.commit()
        router._HEALTH_CACHE.clear()
        payload = router.health(db)
        assert payload["last_run_id"] == row.id and payload["dead_letter"] is False
        assert payload["last_run_age_seconds"] is not None
    finally:
        db.close()
