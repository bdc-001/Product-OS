"""Read-only DB console for internal admins and owners (a guarded, read-only query tool).

Layers, each enough on its own to stop a write:
1. A separate Postgres login (READONLY_DATABASE_URL) that may only SELECT, with the secret columns
   (`workspaces.data_key`, `connections.secrets`) revoked. Without it the console is off.
2. Every query runs in a READ ONLY transaction that is always rolled back, with a statement timeout.
3. A validator: one SELECT/WITH statement, no comments, no write or session keywords, no file,
   network or sleep functions.
4. At most MAX_ROWS rows come back, long values are cut, 20 queries a minute per person.
Every attempt (ok, blocked, limited, error) is written to `db_query_log`.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import normalize_database_url, settings
from app.errors import error_detail
from app.models import DbQueryLog

log = logging.getLogger(__name__)

MAX_ROWS = 1000
MAX_SQL = 10_000
MAX_CELL = 2000
TIMEOUT_MS = 30_000
PER_MINUTE = 20

# The read-only login must not see these (revoked in the setup SQL; also refused here by name).
SECRET_COLUMNS = ("data_key", "secrets")
WRITE_WORDS = (
    "insert", "update", "delete", "merge", "upsert", "drop", "alter", "create", "truncate", "grant", "revoke", "copy",
    "into", "set", "reset", "lock", "vacuum", "analyze", "cluster", "reindex", "call", "do", "execute", "prepare",
    "deallocate", "listen", "notify", "unlisten", "refresh", "comment", "begin", "commit", "rollback", "savepoint",
    "discard", "load", "import", "security",
)
BLOCKED_FUNCTIONS = (
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file", "lo_import", "lo_export", "lo_get", "dblink",
    "pg_sleep", "pg_terminate_backend", "pg_cancel_backend", "set_config", "pg_reload_conf", "pg_rotate_logfile",
    "pg_advisory_lock", "pg_advisory_xact_lock", "query_to_xml", "query_to_json", "pg_logical", "pg_replication",
)

_engine: Engine | None = None
_engine_url = ""
_lock = threading.Lock()


class Refused(ValueError):
    """The query was not run (validation or rate limit)."""


def configured() -> bool:
    return bool((settings.env_value("readonly_database_url") or "").strip())


def _readonly_engine() -> Engine:
    global _engine, _engine_url
    url = normalize_database_url((settings.env_value("readonly_database_url") or "").strip())
    if not url.startswith("postgresql"):
        raise Refused("The DB console needs READONLY_DATABASE_URL: a Postgres login that can only SELECT.")
    with _lock:
        if _engine is None or _engine_url != url:
            _engine = create_engine(url, pool_size=2, max_overflow=2, pool_pre_ping=True, pool_recycle=600)
            _engine_url = url
        return _engine


def _without_literals(sql: str) -> str:
    """The query with quoted strings and identifiers blanked, so words inside them are not keywords."""
    text = re.sub(r"\$([A-Za-z_]*)\$.*?\$\1\$", "''", sql, flags=re.S)  # dollar quotes
    text = re.sub(r"'(?:[^']|'')*'", "''", text)
    return re.sub(r'"((?:[^"]|"")*)"', lambda m: m.group(1).replace('""', '"'), text)  # "Name" → Name


def validate(sql: str) -> str:
    """The statement to run, or Refused with the reason."""
    text = (sql or "").strip()
    if not text:
        raise Refused("Type a query.")
    if len(text) > MAX_SQL:
        raise Refused(f"Queries are limited to {MAX_SQL} characters.")
    text = text.rstrip().rstrip(";").rstrip()
    bare = _without_literals(text)
    lowered = bare.lower()
    if "--" in bare or "/*" in bare:
        raise Refused("Remove comments from the query.")
    if ";" in bare:
        raise Refused("Run one statement at a time.")
    if not re.match(r"^\s*(select|with)\b", lowered):
        raise Refused("Only SELECT (or WITH … SELECT) queries can run here.")
    for word in WRITE_WORDS:
        if re.search(rf"\b{word}\b", lowered):
            raise Refused(f"`{word.upper()}` is not allowed: this console is read-only.")
    for name in BLOCKED_FUNCTIONS:
        if re.search(rf"\b{name}\w*\s*\(", lowered):
            raise Refused(f"`{name}` is not allowed here.")
    for column in SECRET_COLUMNS:
        if re.search(rf"\b{column}\b", lowered):
            raise Refused(f"The `{column}` column holds secrets and cannot be read.")
    return text


def _cell(value):
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(bytes(value))} bytes>"
    text = value if isinstance(value, str) else str(value)
    return text if len(text) <= MAX_CELL else text[:MAX_CELL] + "…"


def _record(db: Session, user_id: int, email: str, sql: str, status: str, *, rows: int = 0, ms: int = 0, error: str = "") -> None:
    db.add(DbQueryLog(user_id=user_id, email=email, sql=(sql or "")[:MAX_SQL], status=status, row_count=rows, duration_ms=ms, error=error[:2000]))
    db.commit()


def run_query(db: Session, sql: str, *, user_id: int, email: str) -> dict:
    """Validate, rate-limit, run read-only and log. Refused when it did not run; RuntimeError when it failed."""
    recent = db.query(DbQueryLog.id).filter(DbQueryLog.user_id == user_id, DbQueryLog.created_at >= datetime.utcnow() - timedelta(minutes=1)).count()
    if recent >= PER_MINUTE:
        _record(db, user_id, email, sql, "limited", error="rate limit")
        raise Refused(f"At most {PER_MINUTE} queries a minute. Wait a moment.")
    try:
        statement = validate(sql)
    except Refused as exc:
        _record(db, user_id, email, sql, "blocked", error=str(exc))
        raise
    started = time.monotonic()
    try:
        engine = _readonly_engine()
        with engine.connect() as conn:
            trans = conn.begin()
            try:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                conn.exec_driver_sql(f"SET LOCAL statement_timeout = {TIMEOUT_MS}")
                result = conn.exec_driver_sql(statement)
                columns = list(result.keys()) if result.returns_rows else []
                fetched = result.fetchmany(MAX_ROWS + 1) if result.returns_rows else []
            finally:
                trans.rollback()  # never keep anything, even though nothing could be written
    except Refused as exc:
        _record(db, user_id, email, sql, "blocked", error=str(exc))
        raise
    except Exception as exc:
        ms = int((time.monotonic() - started) * 1000)
        detail = error_detail(exc, 600)
        _record(db, user_id, email, sql, "error", ms=ms, error=detail)
        raise RuntimeError(detail) from exc
    ms = int((time.monotonic() - started) * 1000)
    truncated = len(fetched) > MAX_ROWS
    rows = [[_cell(value) for value in row] for row in fetched[:MAX_ROWS]]
    _record(db, user_id, email, sql, "ok", rows=len(rows), ms=ms)
    return {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated, "duration_ms": ms}


def history(db: Session, limit: int = 50) -> list[dict]:
    rows = db.query(DbQueryLog).order_by(DbQueryLog.id.desc()).limit(limit).all()
    return [{"id": r.id, "email": r.email, "sql": r.sql, "status": r.status, "row_count": r.row_count, "duration_ms": r.duration_ms,
             "error": r.error, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


# Run once as a Postgres superuser (choose the password yourself), then put
# READONLY_DATABASE_URL=postgresql://productos_readonly:<password>@db:5432/<database> in .env.
SETUP_SQL = """
CREATE ROLE productos_readonly LOGIN PASSWORD '<choose-a-password>';
GRANT CONNECT ON DATABASE <database> TO productos_readonly;
GRANT USAGE ON SCHEMA public TO productos_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO productos_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO productos_readonly;
REVOKE SELECT ON workspaces, connections FROM productos_readonly;
-- every column except the secret ones (re-run this block after a migration adds columns to these tables)
DO $$ DECLARE cols text; BEGIN
  SELECT string_agg(quote_ident(column_name), ', ') INTO cols FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'workspaces' AND column_name <> 'data_key';
  EXECUTE format('GRANT SELECT (%s) ON workspaces TO productos_readonly', cols);
  SELECT string_agg(quote_ident(column_name), ', ') INTO cols FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'connections' AND column_name <> 'secrets';
  EXECUTE format('GRANT SELECT (%s) ON connections TO productos_readonly', cols);
END $$;
ALTER ROLE productos_readonly SET default_transaction_read_only = on;
ALTER ROLE productos_readonly SET statement_timeout = '30s';
"""
