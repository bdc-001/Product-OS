"""Server settings that internal staff change in the internal console (Console → Server settings), without a deploy.

Only the keys in REGISTRY can be set here; everything else stays in the server's environment (or AWS Secrets Manager):
the database and Redis URLs, APP_ENCRYPTION_KEY, AUTH_TOKEN_SECRETS, BARK_API_KEY, AUTH_MODE, the internal workspace,
the secrets source and TRUSTED_REPO_PREFIXES. The app needs those before it can read its database, or they guard
everything else.

Order: a console value wins; without one the environment value applies (so a server without console values works as
before). `settings.env_value(name)` and `settings.<name>` read through `override()` for registry keys, so callers need
no change.

Storage: one `platform_settings` row per key (`config:<name>`). Secret values are encrypted with a platform data key
(`config:_data_key`, wrapped by APP_ENCRYPTION_KEY, the same envelope as workspace connections) and never returned by
the API. Each process caches all values for CACHE_SECONDS; a change made here reaches other processes within that
time. If the database cannot be read, the last known values (or the environment) apply.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from sqlalchemy.exc import IntegrityError

log = logging.getLogger(__name__)

PREFIX = "config:"
DATA_KEY = "config:_data_key"
CACHE_SECONDS = 60
RETRY_SECONDS = 5  # after a failed read (no table yet, database down), try again soon, using the env meanwhile


class ConfigRejected(ValueError):
    """A value the registry refuses (the message is shown to the person)."""


def _text(limit: int = 2000) -> Callable[[Any], str]:
    def clean(value: Any) -> str:
        text = str(value if value is not None else "").strip()
        if len(text) > limit:
            raise ConfigRejected(f"At most {limit} characters.")
        return text
    return clean


def _int(low: int, high: int) -> Callable[[Any], int]:
    def clean(value: Any) -> int:
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ConfigRejected("Enter a whole number.") from exc
        if not low <= number <= high:
            raise ConfigRejected(f"Enter a number from {low} to {high}.")
        return number
    return clean


def _days(value: Any) -> int:
    """Retention days: 0 keeps everything (app/services/retention.py skips the step), else 7 to 3650."""
    number = _int(0, 3650)(value)
    if 0 < number < 7:
        raise ConfigRejected("Enter 0 (keep everything) or a number from 7 to 3650.")
    return number


def _https_url(value: Any) -> str:
    text = _text(2000)(value)
    if text and not re.match(r"^https://[^\s/]+\.[^\s]+$", text):
        raise ConfigRejected("Use an https:// address.")
    return text


def _email(value: Any) -> str:
    text = _text(320)(value).lower()
    if text and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", text):
        raise ConfigRejected("Enter a valid email address, or leave it empty.")
    return text


def _google_client_id(value: Any) -> str:
    text = _text(300)(value)
    if text and not text.endswith(".apps.googleusercontent.com"):
        raise ConfigRejected("A Google OAuth client ID ends with .apps.googleusercontent.com.")
    return text


def _tenants(value: Any) -> str:
    """"<tenant id>=<domain>|<domain>,<tenant id>=<domain>" (see app/sso.py trusted_microsoft_tenants)."""
    text = _text(4000)(value)
    for item in (part.strip() for part in text.split(",") if part.strip()):
        tenant, sep, domains = item.partition("=")
        if not sep or not re.match(r"^[0-9a-fA-F-]{36}$", tenant.strip()):
            raise ConfigRejected("Write each tenant as <tenant id>=<domain>|<domain>, separated by commas.")
        if not all(re.match(r"^@?[a-z0-9.-]+\.[a-z]{2,}$", d.strip().lower()) for d in domains.split("|") if d.strip()) \
                or not any(d.strip() for d in domains.split("|")):
            raise ConfigRejected(f"List the email domains of tenant {tenant.strip()} after '=' (separated by |).")
    return text


def _pipelines(value: Any) -> str:
    items = [p.strip() for p in str(value or "").split(",") if p.strip()]
    if any(not re.match(r"^[a-z0-9-]{1,60}$", p) for p in items):
        raise ConfigRejected("List pipeline ids separated by commas (letters, digits and dashes).")
    return ",".join(dict.fromkeys(items))


@dataclass(frozen=True)
class Spec:
    group: str
    label: str
    help: str
    clean: Callable[[Any], Any]
    kind: str = "text"     # text | number | secret
    secret: bool = False
    test: str = ""         # a test the console can run ("google" | "alert")


REGISTRY: dict[str, Spec] = {
    "google_oauth_client_id": Spec(
        "Google Calendar app", "Client ID", "The Google OAuth client that members use to connect Google Calendar. "
        "Its redirect address must be <app address>/api/connections/google_calendar/callback.", _google_client_id, test="google"),
    "google_oauth_client_secret": Spec(
        "Google Calendar app", "Client secret", "The secret of the same OAuth client.", _text(300), "secret", True, test="google"),
    "microsoft_trusted_tenants": Spec(
        "Sign-in", "Trusted Microsoft tenants", "Microsoft tenants whose emails are trusted at sign-in, each only for its own "
        "domains: <tenant id>=<domain>|<domain>, separated by commas.", _tenants),
    "alert_webhook_url": Spec(
        "Failure alerts", "Alert webhook", "A chat webhook (for example a Cliq channel) that gets pipeline failure alerts. "
        "Empty turns alerts off.", _https_url, "secret", True, test="alert"),
    "alert_pipelines": Spec(
        "Failure alerts", "Pipelines that alert", "Pipeline ids, separated by commas. Platform failures alert for every pipeline.", _pipelines),
    "alert_cooldown_minutes": Spec(
        "Failure alerts", "Quiet time (minutes)", "The same failure alerts again only after this many minutes.", _int(0, 1440), "number"),
    "retention_runs_days": Spec("Data retention", "Runs (days)", "Pipeline runs older than this are deleted. 0 keeps them forever (the same for every day count here).", _days, "number"),
    "retention_llm_usage_days": Spec("Data retention", "AI call log (days)", "Per-call AI usage; daily totals are kept.", _days, "number"),
    "retention_cliq_days": Spec("Data retention", "Cliq messages (days)", "", _days, "number"),
    "retention_jira_archived_days": Spec("Data retention", "Archived Jira issues (days)", "", _days, "number"),
    "retention_issue_changes_days": Spec("Data retention", "Jira change history (days)", "", _days, "number"),
    "retention_signals_days": Spec("Data retention", "Unstarred market signals (days)", "", _days, "number"),
    "retention_pricing_days": Spec("Data retention", "Unchanged pricing snapshots (days)", "Each competitor's latest is kept.", _days, "number"),
    "retention_snapshots_keep": Spec("Data retention", "Codebase snapshots to keep", "0 keeps all.", _int(0, 100), "number"),
    "bark_from_email": Spec("Email", "Sender address", "The From address of Loop's emails (empty: the mail service's default).", _email),
}


# Reading


_lock = threading.Lock()
_cache: tuple[float, dict[str, Any]] | None = None
_loading = threading.local()


def _fernet_key(db, create: bool = False) -> str:
    from app.connections import crypto
    from app.models import PlatformSetting

    row = db.get(PlatformSetting, DATA_KEY)
    if row is not None and isinstance(row.value, dict) and row.value.get("key"):
        return str(row.value["key"])
    if not create:
        return ""
    key = crypto.new_data_key()
    if row is not None:
        row.value = {"key": key}
        db.flush()
        return key
    try:
        with db.begin_nested():  # two first secrets at once: the other request's key wins, and is used
            db.add(PlatformSetting(key=DATA_KEY, value={"key": key}))
    except IntegrityError:
        return _fernet_key(db)
    return key


def _decode(db, name: str, stored: Any) -> Any:
    from app.connections import crypto

    if not isinstance(stored, dict):
        return None
    if "secret" in stored:
        key = _fernet_key(db)
        return crypto.decrypt_json(key, stored["secret"]).get("value") if key else None
    return stored.get("value")


def _load() -> dict[str, Any]:
    from app import context
    from app.database import SessionLocal
    from app.models import PlatformSetting

    db = SessionLocal()
    try:
        with context.system():
            rows = db.query(PlatformSetting).filter(PlatformSetting.key.in_([PREFIX + k for k in REGISTRY])).all()
            values = {}
            for row in rows:
                name = row.key[len(PREFIX):]
                try:
                    values[name] = _decode(db, name, row.value)
                except Exception:  # a value encrypted under a key no longer configured: the env applies
                    log.exception("server setting %s could not be decrypted; using the environment", name)
            return {k: v for k, v in values.items() if v is not None}
    finally:
        db.close()


def values() -> dict[str, Any]:
    """The console values (cached). Never raises: on a failed read the last known values, else none."""
    global _cache
    now = time.monotonic()
    with _lock:
        if _cache is not None and now < _cache[0]:
            return _cache[1]
    if getattr(_loading, "active", False):
        return _cache[1] if _cache is not None else {}
    _loading.active = True
    try:
        loaded, ttl = _load(), CACHE_SECONDS
    except Exception as exc:
        log.warning("server settings could not be read (%s); using the last known values or the environment", type(exc).__name__)
        loaded, ttl = (_cache[1] if _cache is not None else {}), RETRY_SECONDS
    finally:
        _loading.active = False
    with _lock:
        _cache = (time.monotonic() + ttl, loaded)
    return loaded


def override(name: str) -> tuple[bool, Any]:
    """(True, value) when the console sets this registry key; (False, None) otherwise (the env applies)."""
    if name not in REGISTRY:
        return False, None
    found = values()
    return (True, found[name]) if name in found else (False, None)


def forget() -> None:
    """Drop this process's cache (after a change, and in tests)."""
    global _cache
    with _lock:
        _cache = None


# Writing (internal console)


@dataclass
class Item:
    key: str
    spec: Spec
    source: str            # console | env | default
    value: Any = None      # never for secrets
    is_set: bool = False
    updated_at: datetime | None = None
    updated_by: str = ""
    env_set: bool = False  # the server's environment also has a value (overridden while the console has one)
    extra: dict = field(default_factory=dict)


def describe(db) -> list[Item]:
    """Every registry key with where its value comes from (secrets: only whether one is set)."""
    from app.config import field_default, settings
    from app.models import PlatformSetting, User

    rows = {r.key[len(PREFIX):]: r for r in db.query(PlatformSetting).filter(
        PlatformSetting.key.in_([PREFIX + k for k in REGISTRY])).all()}
    names = dict(db.query(User.id, User.email).filter(User.id.in_({r.updated_by_user_id for r in rows.values() if r.updated_by_user_id} or {0})).all())
    out = []
    for key, spec in REGISTRY.items():
        row = rows.get(key)
        env = getattr(settings.base, key, None)  # the server's own value (env or its default), not the console's
        default = field_default(key)
        if row is not None:
            source = "console"
            value = None if spec.secret else _decode(db, key, row.value)
        elif env not in (None, "") and env != default:
            source, value = "env", None if spec.secret else env
        else:
            source, value = "default", None if spec.secret else default
        is_set = (row is not None) or (env not in (None, "") if spec.secret else True)
        out.append(Item(key, spec, source, value, bool(is_set),
                        row.updated_at if row is not None else None, names.get(row.updated_by_user_id, "") if row is not None else "",
                        env_set=env not in (None, "") and env != default))
    return out


def save(db, key: str, raw: Any, user_id: int | None) -> Any:
    """Check and store one value (encrypted when secret). Caller commits, then calls forget()."""
    from app.connections import crypto
    from app.models import PlatformSetting

    spec = REGISTRY.get(key)
    if spec is None:
        raise ConfigRejected("This setting cannot be changed here.")
    value = spec.clean(raw)
    stored = {"secret": crypto.encrypt_json(_fernet_key(db, create=True), {"value": value})} if spec.secret else {"value": value}
    row = db.get(PlatformSetting, PREFIX + key)
    if row is None:
        try:
            with db.begin_nested():  # two saves at once: the second updates the row the first made
                db.add(PlatformSetting(key=PREFIX + key, value=stored, updated_at=datetime.utcnow(), updated_by_user_id=user_id))
            return value
        except IntegrityError:
            row = db.get(PlatformSetting, PREFIX + key)
    row.value, row.updated_at, row.updated_by_user_id = stored, datetime.utcnow(), user_id
    db.flush()
    return value


def clear(db, key: str) -> bool:
    """Remove the console value: the environment applies again. Caller commits, then calls forget()."""
    from app.models import PlatformSetting

    if key not in REGISTRY:
        raise ConfigRejected("This setting cannot be changed here.")
    row = db.get(PlatformSetting, PREFIX + key)
    if row is None:
        return False
    db.delete(row)
    db.flush()
    return True


# Tests the console can run


def test_google() -> tuple[bool, str]:
    """Ask Google's token endpoint to exchange a made-up code: "invalid_grant" means Google knows this client and its
    secret; "invalid_client" means the ID or the secret is wrong. Nothing is created."""
    from app.clients.http import post
    from app.config import settings

    client_id = str(settings.env_value("google_oauth_client_id") or "").strip()
    secret = str(settings.env_value("google_oauth_client_secret") or "").strip()
    if not (client_id and secret):
        return False, "Set both the client ID and the client secret first."
    try:
        response = post("https://oauth2.googleapis.com/token", data={
            "grant_type": "authorization_code", "code": "loop-console-check", "client_id": client_id, "client_secret": secret,
            "redirect_uri": str(settings.env_value("public_app_url") or "").rstrip("/") + "/api/connections/google_calendar/callback"},
            timeout=15)
    except Exception as exc:
        from app.errors import error_detail

        return False, f"Google could not be reached: {error_detail(exc, 200)}"
    try:
        error = str((response.json() or {}).get("error") or "")
    except ValueError:
        error = ""
    if error == "invalid_client" or response.status_code == 401:
        return False, "Google does not accept this client ID and secret."
    if error in ("invalid_grant", "redirect_uri_mismatch"):
        hint = "" if error == "invalid_grant" else " Add this server's redirect address to the client in Google Cloud."
        return error == "invalid_grant", "Google accepts this client." if error == "invalid_grant" else "Google knows the client." + hint
    return False, f"Unexpected answer from Google (HTTP {response.status_code})."


def test_alert() -> tuple[bool, str]:
    """Post the alert test message (like `python -m app alert-test`); never shows the URL."""
    from app.services import alerts

    if not alerts.webhook_url():
        return False, "Set the alert webhook first."
    if not alerts.enabled():
        return False, "The alert webhook must start with https://."
    if alerts.send(alerts.test_message()):
        return True, "A test message was posted to the webhook."
    return False, "The webhook did not accept the test message. Check the address in the chat app."
