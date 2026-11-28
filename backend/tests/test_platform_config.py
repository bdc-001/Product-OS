"""Server settings in the internal console (app/platform_config.py): precedence over the environment, encryption,
permissions, audit, checks and the per-process cache."""

import httpx
import pytest

from app import context, platform_config as pc
from app.config import settings
from app.database import SessionLocal
from app.models import PlatformSetting
from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)
from tests.test_internal import _audit, _expect, setup  # noqa: F401  (fixtures)

URL = "/api/internal/platform-config"


@pytest.fixture(autouse=True)
def clean():
    """Platform rows outlive a test (they are install-wide): start and end without console values."""
    def wipe():
        with context.use(None), context.system():
            db = SessionLocal()
            try:
                db.query(PlatformSetting).filter(PlatformSetting.key.like("config:%")).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()
        pc.forget()
    wipe()
    yield
    wipe()


def _item(response, key):
    return next(s for s in response.json()["settings"] if s["key"] == key)


def test_a_console_value_wins_over_the_env_and_clearing_it_brings_the_env_back(setup, client, monkeypatch):
    owner = setup["staff"]["owner"]
    monkeypatch.setattr(settings._base, "retention_runs_days", 120)
    listed = client.get(URL, headers=_headers(owner))
    assert (_item(listed, "retention_runs_days")["source"], _item(listed, "retention_runs_days")["value"]) == ("env", 120)
    assert settings.env_value("retention_runs_days") == 120

    saved = client.put(f"{URL}/retention_runs_days", headers=_headers(owner), json={"value": "30"})
    assert saved.status_code == 200 and _item(saved, "retention_runs_days")["source"] == "console"
    assert settings.env_value("retention_runs_days") == 30 and settings.retention_runs_days == 30  # every reader sees it
    assert client.put(f"{URL}/retention_runs_days", headers=_headers(owner), json={"value": "2"}).status_code == 422  # 7 to 3650
    assert client.put(f"{URL}/database_url", headers=_headers(owner), json={"value": "x"}).status_code == 404  # never from the console

    cleared = client.delete(f"{URL}/retention_runs_days", headers=_headers(owner))
    assert _item(cleared, "retention_runs_days")["source"] == "env" and settings.env_value("retention_runs_days") == 120
    actions = [e.action for e in _audit(setup["internal"], "platform.config_set")] + \
              [e.action for e in _audit(setup["internal"], "platform.config_cleared")]
    assert actions == ["platform.config_set", "platform.config_cleared"]


def test_secrets_are_encrypted_never_returned_and_only_owners_and_admins_change_them(setup, client, native):
    owner, member = setup["staff"]["owner"], setup["staff"]["member"]
    admin = signed_in(setup["internal"], "admin")
    secret = "GOCSPX-very-secret-value"
    assert client.put(f"{URL}/google_oauth_client_secret", headers=_headers(member), json={"value": secret}).status_code == 403
    admin_saved = client.put(f"{URL}/google_oauth_client_secret", headers=_headers(admin), json={"value": "GOCSPX-set-by-an-admin"})
    assert admin_saved.status_code == 200 and "GOCSPX-set-by-an-admin" not in admin_saved.text
    assert client.put(f"{URL}/alert_pipelines", headers=_headers(admin), json={"value": "daily-sync, sales-sync"}).status_code == 200

    saved = client.put(f"{URL}/google_oauth_client_secret", headers=_headers(owner), json={"value": secret})
    assert saved.status_code == 200 and secret not in saved.text
    item = _item(client.get(URL, headers=_headers(member)), "google_oauth_client_secret")
    assert item["set"] is True and item["value"] is None and item["source"] == "console"
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            stored = db.get(PlatformSetting, "config:google_oauth_client_secret").value
        finally:
            db.close()
    assert "secret" in stored and secret not in str(stored)                           # encrypted at rest
    assert settings.env_value("google_oauth_client_secret") == secret                # the app reads it
    events = [e for e in _audit(setup["internal"], "platform.config_set") if e.target == "google_oauth_client_secret"]
    assert len(events) == 2                                                          # the admin's change, then the owner's
    assert all(e.detail == {"secret": True} and "GOCSPX" not in str(e.detail) for e in events)  # audited without the value
    assert client.get(URL, headers=_expect(owner, setup["customer"])).status_code == 404  # never during support access


def test_values_are_checked_before_they_are_stored(setup, client):
    owner = setup["staff"]["owner"]
    refused = {
        "google_oauth_client_id": "my-client",
        "alert_webhook_url": "http://chat.example/hook",
        "bark_from_email": "not-an-email",
        "microsoft_trusted_tenants": "example.com",
        "alert_pipelines": "daily sync!",
        "alert_cooldown_minutes": "soon",
    }
    for key, value in refused.items():
        response = client.put(f"{URL}/{key}", headers=_headers(owner), json={"value": value})
        assert response.status_code == 422, (key, response.text)
    tenants = "759b93a2-df4f-43f1-8f86-8fcafda974c1=example.com|example.in"
    assert client.put(f"{URL}/microsoft_trusted_tenants", headers=_headers(owner), json={"value": tenants}).status_code == 200
    from app.sso import trusted_microsoft_tenants

    assert trusted_microsoft_tenants() == {"759b93a2-df4f-43f1-8f86-8fcafda974c1": {"example.com", "example.in"}}


def test_the_cache_keeps_the_last_values_when_the_database_cannot_be_read(monkeypatch):
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            pc.save(db, "alert_cooldown_minutes", "45", None)
            db.commit()
        finally:
            db.close()
    pc.forget()
    assert settings.env_value("alert_cooldown_minutes") == 45

    def broken():
        raise RuntimeError("database down")
    monkeypatch.setattr(pc, "_load", broken)
    monkeypatch.setattr(pc, "_cache", (0.0, pc._cache[1]))       # expired: the next read tries the database
    assert settings.env_value("alert_cooldown_minutes") == 45    # the last known value stays
    pc.forget()
    assert settings.env_value("alert_cooldown_minutes") == settings.base.alert_cooldown_minutes  # nothing known: the env


def test_the_google_client_and_the_alert_webhook_can_be_tested(setup, client, monkeypatch):
    owner = setup["staff"]["owner"]
    client.put(f"{URL}/google_oauth_client_id", headers=_headers(owner), json={"value": "123-abc.apps.googleusercontent.com"})
    client.put(f"{URL}/google_oauth_client_secret", headers=_headers(owner), json={"value": "GOCSPX-x"})
    answers = iter([httpx.Response(400, json={"error": "invalid_grant"}), httpx.Response(401, json={"error": "invalid_client"})])
    monkeypatch.setattr("app.clients.http.post", lambda *a, **k: next(answers))
    good = client.post(f"{URL}/google_oauth_client_id/test", headers=_headers(owner)).json()
    bad = client.post(f"{URL}/google_oauth_client_id/test", headers=_headers(owner)).json()
    assert good == {"ok": True, "message": "Google accepts this client."} and bad["ok"] is False

    sent = []
    monkeypatch.setattr("app.services.alerts.send", lambda text: sent.append(text) or True)
    assert client.post(f"{URL}/alert_webhook_url/test", headers=_headers(owner)).json()["ok"] is False  # not set yet
    client.put(f"{URL}/alert_webhook_url", headers=_headers(owner), json={"value": "https://chat.example/hook?token=x"})
    assert client.post(f"{URL}/alert_webhook_url/test", headers=_headers(owner)).json()["ok"] is True and sent
    assert client.post(f"{URL}/retention_runs_days/test", headers=_headers(owner)).status_code == 404


def test_when_the_env_and_the_console_both_have_a_value_the_console_wins(setup, client, monkeypatch):
    owner = setup["staff"]["owner"]
    monkeypatch.setattr(settings._base, "google_oauth_client_id", "env-client.apps.googleusercontent.com")
    monkeypatch.setattr(settings._base, "google_oauth_client_secret", "env-secret")
    monkeypatch.setattr(settings._base, "alert_pipelines", "daily-sync")
    from app.services import google_calendar

    assert google_calendar.client_credentials() == ("env-client.apps.googleusercontent.com", "env-secret")
    client.put(f"{URL}/google_oauth_client_id", headers=_headers(owner), json={"value": "console-client.apps.googleusercontent.com"})
    client.put(f"{URL}/google_oauth_client_secret", headers=_headers(owner), json={"value": "console-secret"})
    # The console's pair is used by the code that connects Calendar (no restart, no env change).
    assert google_calendar.client_credentials() == ("console-client.apps.googleusercontent.com", "console-secret")
    item = _item(client.get(URL, headers=_headers(owner)), "google_oauth_client_id")
    assert item["source"] == "console" and item["env_set"] is True                 # shown as overriding the env

    # An empty value saved in the console wins too: it turns the setting off.
    client.put(f"{URL}/alert_pipelines", headers=_headers(owner), json={"value": ""})
    assert settings.env_value("alert_pipelines") == ""
    # "Use server value" brings every env value back.
    for key in ("google_oauth_client_id", "google_oauth_client_secret", "alert_pipelines"):
        client.delete(f"{URL}/{key}", headers=_headers(owner))
    assert google_calendar.client_credentials() == ("env-client.apps.googleusercontent.com", "env-secret")
    assert settings.env_value("alert_pipelines") == "daily-sync"


def test_retention_zero_keeps_everything_as_in_the_env(setup, client):
    owner = setup["staff"]["owner"]
    assert client.put(f"{URL}/retention_runs_days", headers=_headers(owner), json={"value": "0"}).status_code == 200
    from app.services import retention

    assert retention._cutoff("retention_runs_days", __import__("datetime").datetime.utcnow()) is None  # pruning skipped
    assert client.put(f"{URL}/retention_runs_days", headers=_headers(owner), json={"value": "3"}).status_code == 422
    assert client.put(f"{URL}/retention_snapshots_keep", headers=_headers(owner), json={"value": "0"}).status_code == 200


def test_saving_twice_updates_one_row():
    with context.use(None), context.system():
        db = SessionLocal()
        try:
            pc.save(db, "alert_cooldown_minutes", "10", None)
            pc.save(db, "alert_cooldown_minutes", "20", None)
            pc.save(db, "alert_webhook_url", "https://chat.example/a", None)   # creates the data key once
            pc.save(db, "google_oauth_client_secret", "s", None)
            db.commit()
            rows = db.query(PlatformSetting).filter(PlatformSetting.key.like("config:%")).all()
        finally:
            db.close()
    keys = sorted(r.key for r in rows)
    assert keys == ["config:_data_key", "config:alert_cooldown_minutes", "config:alert_webhook_url", "config:google_oauth_client_secret"]
    pc.forget()
    assert settings.env_value("alert_cooldown_minutes") == 20
