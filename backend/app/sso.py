"""Google and Microsoft sign-in through authn, an OAuth gateway (AUTHN_BASE_URL) (AUTH_MODE=native, AC-4587).

authn talks to Google or Microsoft and proves who the person is. Everything after that (which user, which
workspace, the session) is ours. The flow:

1. `start`: a random `state` goes into a signed, short-lived httpOnly cookie (this browser only), and authn
   `/auth/initiate` gives the provider's sign-in URL. Our return URL must be on authn's allowlist.
2. authn sends the browser back to `/api/auth/sso/callback/<provider>` with `#token=..&state=..` in the URL
   fragment (never sent to a server); the web page `/sso-callback` reads it and calls `exchange`.
3. `exchange`: the state must match the cookie, then authn `/auth/introspect` confirms the token. The
   provider must say the email is verified. A Google or Microsoft account is matched by its own user id
   first, then (verified email) by email.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass

from app.config import settings

log = logging.getLogger(__name__)

PROVIDERS = ("google", "microsoft")
STATE_COOKIE = "pos_sso"
STATE_COOKIE_PATH = "/api/auth/sso"
STATE_TTL_SECONDS = 600
TIMEOUT_SECONDS = 15


class SsoError(RuntimeError):
    """The SSO sign-in cannot continue; the message is safe to show."""


def configured() -> bool:
    return bool((settings.env_value("authn_base_url") or "").strip())


def return_url(provider: str) -> str:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    return f"{base}/api/auth/sso/callback/{provider}"


# The state cookie: signed (HMAC with a key derived from the session secret), expires in 10 minutes.


def _state_key() -> bytes:
    from app.native_auth import _secrets

    return hashlib.sha256(b"productos-sso-state:" + _secrets()[0][1].encode()).digest()


def seal_state(data: dict) -> str:
    body = urlsafe_b64encode(json.dumps({**data, "exp": int(time.time()) + STATE_TTL_SECONDS}).encode()).decode()
    sig = hmac.new(_state_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def open_state(sealed: str) -> dict | None:
    body, _, sig = (sealed or "").rpartition(".")
    if not body or not hmac.compare_digest(sig, hmac.new(_state_key(), body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(urlsafe_b64decode(body.encode()))
    except ValueError:
        return None
    return data if int(data.get("exp") or 0) >= time.time() else None


def new_state() -> str:
    return secrets.token_urlsafe(32)


# authn calls


def initiate(provider: str, state: str) -> str:
    """The provider's sign-in URL for this browser's `state`."""
    if provider not in PROVIDERS:
        raise SsoError("Unknown sign-in provider.")
    if not configured():
        raise SsoError("Google and Microsoft sign-in are not set up yet.")
    from app.clients.http import post

    body = {"provider": provider, "auth_type": "public", "redirect_uri": return_url(provider), "state": state,
            "metadata": {"service": SERVICE}}
    try:
        response = post(f"{settings.env_value('authn_base_url').rstrip('/')}/auth/initiate", json=body,
                        timeout=TIMEOUT_SECONDS)
    except Exception as exc:
        log.warning("authn initiate failed: %s", type(exc).__name__)
        raise SsoError("Sign-in is not available right now. Try again, or use your password.") from exc
    if response.status_code != 200:
        log.warning("authn initiate answered HTTP %s", response.status_code)
        raise SsoError("Sign-in is not available right now. Try again, or use your password.")
    url = str((response.json() or {}).get("auth_url") or "")
    if not url.startswith("https://"):
        raise SsoError("Sign-in is not available right now. Try again, or use your password.")
    return url


@dataclass
class Identity:
    provider: str
    subject: str
    email: str
    name: str
    # True when the provider vouches for the email (Google: email_verified; Microsoft: a listed tenant, for its
    # own domains). An untrusted email may still join through an invitation link, which proves the address.
    email_trusted: bool = True


def trusted_microsoft_tenants() -> dict[str, set[str]]:
    """MICROSOFT_TRUSTED_TENANTS: "<tenant id>=<domain>|<domain>,<tenant id>=<domain>". A listed tenant vouches
    only for its own domains: its admin can give a user any email address, so another domain is not trusted."""
    out: dict[str, set[str]] = {}
    for item in (settings.env_value("microsoft_trusted_tenants") or "").split(","):
        tenant, _, domains = item.strip().partition("=")
        tenant = tenant.strip().lower()
        names = {d.strip().lower().lstrip("@") for d in domains.split("|") if d.strip()}
        if tenant and names:
            out.setdefault(tenant, set()).update(names)
    return out


SERVICE = "productos"


def introspect(token: str, provider: str, state: str) -> Identity:
    """Who authn says signed in. The token must be active, from `provider`, with a verified email, and issued
    for Product OS and for this sign-in: authn copies our `state` into the token (`metadata.client_state`), so
    a token from another service or another sign-in (a copied or logged one) is refused."""
    from app.clients.http import post

    try:
        response = post(f"{settings.env_value('authn_base_url').rstrip('/')}/auth/introspect", json={"token": token},
                        timeout=TIMEOUT_SECONDS)
    except Exception as exc:
        log.warning("authn introspect failed: %s", type(exc).__name__)
        raise SsoError("Sign-in could not be checked. Try again.") from exc
    if response.status_code != 200:
        log.warning("authn introspect answered HTTP %s", response.status_code)
        raise SsoError("Sign-in could not be checked. Try again.")
    data = response.json() or {}
    user = data.get("user") or {}
    if not data.get("active") or not isinstance(user, dict):
        raise SsoError("This sign-in has expired. Try again.")
    if str(user.get("provider") or provider) != provider:
        raise SsoError("Sign-in could not be checked. Try again.")
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    if str(metadata.get("service") or "") != SERVICE or not state or \
            not hmac.compare_digest(str(metadata.get("client_state") or ""), state):
        log.warning("authn token refused: issued for another service or another sign-in")
        raise SsoError("This sign-in was started in another window or took too long. Try again.")
    email = str(user.get("email") or "").strip().lower()
    name = str(user.get("name") or "").strip()
    if "@" not in email:
        raise SsoError("Your account did not share an email address.")
    if provider == "microsoft":
        # Microsoft never marks an email as verified, and authn's user id for some domains is made from the email
        # (anyone's tenant can claim it). The person is Microsoft's tenant id + object id from the signed token.
        claims = data.get("provider_claims") if isinstance(data.get("provider_claims"), dict) else {}
        tenant = str(claims.get("azure_tid") or "").strip().lower()
        oid = str(claims.get("azure_oid") or "").strip().lower()
        if not tenant or not oid:
            raise SsoError("Microsoft did not say which organization this account belongs to. Use your password or Google.")
        domains = trusted_microsoft_tenants().get(tenant, set())
        return Identity(provider=provider, subject=f"{tenant}:{oid}", email=email, name=name,
                        email_trusted=email.rpartition("@")[2] in domains)
    subject = str(user.get("id") or "").strip()
    if not subject:
        raise SsoError("Your account did not share an email address.")
    if user.get("email_verified") is not True:
        # An unverified provider email could belong to someone else: never sign in with it.
        raise SsoError(f"{provider.title()} has not verified this email address. Verify it there, or use your password.")
    return Identity(provider=provider, subject=subject, email=email, name=name)
