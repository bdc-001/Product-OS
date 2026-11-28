"""Emails through Bark, an email-sending HTTP service (BARK_URL).

POST {BARK_URL}/api/v1/notify with X-API-Key, X-Tenant-Name and X-Service-Name; the body names a Bark
template and its data. The templates live in the Bark repository (Product OS templates: TEMPLATES below), in
Bark's shared set and restricted to the service `productos`, so they work for any tenant.

Tenants are dynamic in Bark (the customer an email is for): an email that belongs to a workspace (an
invitation) names that workspace's address; emails that belong to a person (sign-up, verify, reset, password
changed) name the default tenant BARK_TENANT.

Without BARK_URL (a laptop, tests) nothing is sent: the message is kept in OUTBOX and written to
`<data>/dev-outbox.jsonl` (owner-only) so a developer can open the link. Production needs Bark.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid

from app.config import data_root, settings

log = logging.getLogger(__name__)

TEMPLATES = {
    "verify": "productos-verify-email",
    "invite": "productos-invite",
    "reset": "productos-password-reset",
    "password_changed": "productos-password-changed-notice",  # not 26 characters: Bark reads 26 as a template ID (ULID)
    "sales_reminder": "productos-sales-team-reminder",  # data: name, workspace, subject, summary, items_text (lines), url
}
TIMEOUT_SECONDS = 10

OUTBOX: list[dict] = []
_outbox_lock = threading.Lock()


class BarkUnavailable(RuntimeError):
    """Bark is not configured (production) or refused the message."""


def configured() -> bool:
    return bool((settings.env_value("bark_url") or "").strip())


def tenant_for(workspace_slug: str = "") -> str:
    return (workspace_slug or "").strip().lower() or (settings.env_value("bark_tenant") or "productos")


def send_template(to: str, template: str, data: dict, *, idempotency_key: str = "", tenant: str = "") -> None:
    """Send one templated email. Raises BarkUnavailable when it could not be sent. Never logs `data`:
    it can hold one-time links."""
    slug = TEMPLATES.get(template, template)
    if not configured():
        if settings.is_production:
            raise BarkUnavailable("BARK_URL is not set")
        _dev_outbox(to, slug, data, tenant_for(tenant))
        return
    from app.clients.http import post

    body = {
        "channel": "EMAIL",
        "recipients": {"email": [to]},
        "template_id": slug,
        "template_data": data,
        "from_email": (settings.env_value("bark_from_email") or "").strip() or None,
        "priority": "HIGH",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
        # "" turns off Bark's default SES configuration set (click tracking), like other products' auth and
        # invitation emails: click tracking would wrap our one-time links in tracking redirects.
        "configuration_set_name": "",
    }
    headers = {
        "X-API-Key": settings.env_value("bark_api_key") or "",
        "X-Tenant-Name": tenant_for(tenant),
        "X-Service-Name": settings.env_value("bark_service_name") or "productos",
    }
    url = f"{settings.env_value('bark_url').rstrip('/')}/api/v1/notify"
    try:
        response = post(url, json={k: v for k, v in body.items() if v is not None}, headers=headers, timeout=TIMEOUT_SECONDS)
    except Exception as exc:
        log.warning("Bark email %s not sent: %s", slug, type(exc).__name__)
        raise BarkUnavailable("Bark could not be reached") from exc
    if not 200 <= response.status_code < 300:
        log.warning("Bark email %s not sent: HTTP %s", slug, response.status_code)
        raise BarkUnavailable(f"Bark answered HTTP {response.status_code}")


def _dev_outbox(to: str, slug: str, data: dict, tenant: str) -> None:
    item = {"to": to, "template": slug, "tenant": tenant, "data": data}
    with _outbox_lock:
        OUTBOX.append(item)
        del OUTBOX[:-50]
        try:
            path = data_root() / "dev-outbox.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(item) + "\n")
            os.chmod(path, 0o600)
        except OSError:
            log.exception("could not write the dev outbox")
    log.info("Bark is not configured: email %s to %s kept in the dev outbox", slug, to)
