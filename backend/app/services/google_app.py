"""The workspace's own Google sign-in app (OAuth client), and the OAuth round trip of the personal integrations that
use it (Gmail; docs/sales-deal-desk-plan.md, decision D1).

Why the workspace's own: Gmail read access is a Google "restricted" scope. A client the workspace creates in its own
Google Cloud project as an *Internal* app serves only its own Google Workspace users and needs no Google review or
yearly security assessment. An admin pastes its client ID and secret once (Settings → Connections → Sales → Google
sign-in app, connection `google_app`, organization-wide); then each member connects their own mailbox (personal
connection `gmail`): every member gives their own consent, and Loop reads only their mailbox with their own token.

The round trip (`start` → Google → `claim_state` → `connect`) has the same guarantees as Google Calendar's: the state
is signed, expires in STATE_TTL, names the member and the workspace, and carries a one-time nonce stored hashed in
`auth_tokens`; the secret is sent only to Google's token endpoint; tokens are stored encrypted in the member's
connection and refreshed when they expire.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import error_detail

log = logging.getLogger(__name__)

PROVIDER = "google_app"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
STATE_TTL = timedelta(minutes=15)
EXPIRY_MARGIN = timedelta(seconds=60)
CLIENT_ID_SUFFIX = ".apps.googleusercontent.com"
UNAVAILABLE = ("An admin must first add the workspace's Google sign-in app in Settings → Connections → Sales → "
               "Google sign-in app.")


class GoogleAppError(RuntimeError):
    """A problem a person can act on. `reconnect`: the stored grant no longer works."""

    def __init__(self, message: str, *, reconnect: bool = False) -> None:
        super().__init__(message)
        self.reconnect = reconnect


@dataclass(frozen=True)
class OAuthIntegration:
    """A personal integration connected through the workspace's Google sign-in app."""
    provider: str            # the personal connection id ("gmail")
    name: str                # shown in messages ("Gmail")
    scope: str               # the one Google scope it needs
    state_kind: str          # auth_tokens.kind of its one-time nonce

    @property
    def scopes(self) -> str:
        return f"openid email {self.scope}"

    @property
    def reconnect(self) -> str:
        return f"Connect {self.name} again in Settings → Connections → Personal."


# The workspace's client


def client_credentials() -> tuple[str, str]:
    return (str(getattr(settings, "google_app_client_id", "") or "").strip(),
            str(getattr(settings, "google_app_client_secret", "") or "").strip())


def configured() -> bool:
    client_id, client_secret = client_credentials()
    return bool(client_id and client_secret)


def redirect_uri(provider: str) -> str:
    """Where Google sends the browser back; the admin registers it in the Google Cloud client (shown in Settings)."""
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    return f"{base}/api/connections/{provider}/callback"


def check_client(client_id: str, client_secret: str) -> tuple[bool, str]:
    """Whether Google knows this client and its secret: a code exchange with a made-up code is refused with
    `invalid_grant` for a real client, `invalid_client` / `unauthorized_client` for a wrong one."""
    from app.clients.http import post

    if not client_id.endswith(CLIENT_ID_SUFFIX):
        return False, f"The client ID should end with {CLIENT_ID_SUFFIX} (Google Cloud → APIs & Services → Credentials)."
    try:
        response = post(TOKEN_URL, data={"grant_type": "authorization_code", "code": "loop-client-check",
                                         "redirect_uri": redirect_uri("gmail"), "client_id": client_id,
                                         "client_secret": client_secret}, timeout=20)
    except Exception as exc:
        return False, "Google could not be reached: " + error_detail(exc)
    try:
        error = str((response.json() or {}).get("error") or "")
    except ValueError:
        error = ""
    if error in {"invalid_grant", "invalid_request"}:
        return True, "Google accepted the client ID and secret. Members can now connect their own Gmail."
    if error in {"invalid_client", "unauthorized_client"}:
        return False, "Google refused this client ID or secret. Copy both again from Google Cloud → Credentials."
    return False, f"Google answered unexpectedly (HTTP {response.status_code}{', ' + error if error else ''})."


# The round trip


def _nonce_hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode("utf-8")).hexdigest()


def start(db: Session, integration: OAuthIntegration, *, workspace_id: int, user_id: int, user_email: str) -> str:
    """Google's sign-in address for this member (a newer sign-in replaces any unfinished one)."""
    from app.connections import crypto
    from app.models import AuthToken

    if not configured():
        raise GoogleAppError(UNAVAILABLE)
    now = datetime.utcnow()
    db.query(AuthToken).filter(AuthToken.kind == integration.state_kind, AuthToken.user_id == user_id,
                               AuthToken.workspace_id == workspace_id, AuthToken.used_at.is_(None)
                               ).update({AuthToken.used_at: now}, synchronize_session=False)
    nonce = secrets.token_urlsafe(24)
    db.add(AuthToken(kind=integration.state_kind, token_hash=_nonce_hash(nonce), email=(user_email or "").lower(),
                     user_id=user_id, workspace_id=workspace_id, created_by_user_id=user_id, created_at=now,
                     expires_at=now + STATE_TTL))
    db.commit()
    state = crypto.sign({"ws": workspace_id, "u": user_id, "by": user_email, "p": integration.provider, "n": nonce},
                        ttl_seconds=int(STATE_TTL.total_seconds()))
    client_id, _ = client_credentials()
    query = {"client_id": client_id, "redirect_uri": redirect_uri(integration.provider), "response_type": "code",
             "scope": integration.scopes, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true",
             "state": state}
    if user_email and "@" in user_email:
        query["login_hint"] = user_email
    return f"{AUTH_URL}?{urlencode(query)}"


def claim_state(db: Session, integration: OAuthIntegration, raw_state: str) -> dict | None:
    """The state's payload when genuine, unexpired, unused, for this integration and a current member; marks it used."""
    from app import context
    from app.connections import crypto
    from app.models import AuthToken, Membership

    state = crypto.unsign(raw_state or "")
    if not state or state.get("p") != integration.provider:
        return None
    nonce = str(state.get("n") or "")
    try:
        workspace_id, user_id = int(state.get("ws") or 0), int(state.get("u") or 0)
    except (TypeError, ValueError):
        return None
    if not (nonce and workspace_id and user_id):
        return None
    now = datetime.utcnow()
    claimed = db.execute(
        update(AuthToken)
        .where(AuthToken.kind == integration.state_kind, AuthToken.token_hash == _nonce_hash(nonce),
               AuthToken.used_at.is_(None), AuthToken.expires_at > now, AuthToken.user_id == user_id,
               AuthToken.workspace_id == workspace_id)
        .values(used_at=now)
    ).rowcount
    db.commit()
    if not claimed:
        return None
    with context.system():
        member = db.query(Membership.id).filter(Membership.user_id == user_id, Membership.workspace_id == workspace_id).first()
    return state if member else None


def _token_request(form: dict, integration: OAuthIntegration) -> dict:
    from app.clients.http import post

    client_id, client_secret = client_credentials()
    if not (client_id and client_secret):
        raise GoogleAppError(UNAVAILABLE)
    try:
        response = post(TOKEN_URL, data={**form, "client_id": client_id, "client_secret": client_secret}, timeout=20)
    except Exception as exc:
        raise GoogleAppError("Google could not be reached: " + error_detail(exc)) from exc
    try:
        data = response.json() if response.content else {}
    except ValueError:
        data = {}
    if response.status_code >= 400 or not data.get("access_token"):
        error = str(data.get("error") or f"HTTP {response.status_code}")
        if error == "invalid_client":
            raise GoogleAppError("Google refused the workspace's Google sign-in app. An admin must check its client ID "
                                 "and secret in Settings → Connections → Sales.")
        if error in {"invalid_grant", "unauthorized_client"}:
            raise GoogleAppError(f"Google no longer accepts this connection (access was removed or expired). {integration.reconnect}",
                                 reconnect=True)
        raise GoogleAppError("Google did not return a token: " + error_detail(error, 120))
    return data


def _expiry(data: dict) -> str:
    try:
        seconds = int(data.get("expires_in") or 3600)
    except (TypeError, ValueError):
        seconds = 3600
    return (datetime.utcnow() + timedelta(seconds=seconds)).replace(microsecond=0).isoformat()


def access_token(values: dict, integration: OAuthIntegration) -> tuple[str, dict]:
    """A usable access token from a connection's values, and the refreshed tokens to store ({} when unchanged)."""
    token = str(values.get("access_token") or "")
    try:
        expires = datetime.fromisoformat(str(values.get("expires_at") or ""))
    except ValueError:
        expires = None
    if token and expires and expires > datetime.utcnow() + EXPIRY_MARGIN:
        return token, {}
    refresh = str(values.get("refresh_token") or "")
    if not refresh:
        raise GoogleAppError(f"Not connected yet. Use Connect with Google for {integration.name}.", reconnect=True)
    data = _token_request({"grant_type": "refresh_token", "refresh_token": refresh}, integration)
    refreshed = {"access_token": data["access_token"], "expires_at": _expiry(data)}
    if data.get("refresh_token"):
        refreshed["refresh_token"] = data["refresh_token"]
    return data["access_token"], refreshed


def _id_token_email(id_token: str) -> str:
    """The verified email in the id_token Google's token endpoint returned over TLS; checks audience and issuer."""
    try:
        payload = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, AttributeError):
        return ""
    if not isinstance(claims, dict) or claims.get("iss") not in GOOGLE_ISSUERS or claims.get("aud") != client_credentials()[0]:
        return ""
    if claims.get("email_verified") not in (True, "true"):
        return ""
    return str(claims.get("email") or "").strip().lower()


def connect(db: Session, integration: OAuthIntegration, code: str, *, actor: str = ""):
    """Finish the round trip for the member in the current context: exchange the code, store the tokens in their
    personal connection, then test it. Returns the TestResult."""
    from app.connections import store

    if not code:
        raise GoogleAppError("Google did not send a sign-in code. Start Connect with Google again.")
    data = _token_request({"grant_type": "authorization_code", "code": code,
                           "redirect_uri": redirect_uri(integration.provider)}, integration)
    granted = set(str(data.get("scope") or "").split())
    if granted and integration.scope not in granted:
        raise GoogleAppError(f"Google did not grant {integration.name} access. Connect again and allow it.")
    email = _id_token_email(str(data.get("id_token") or ""))
    row = store.get_connection(db, integration.provider)
    before = str((row.config or {}).get("email") or "") if row else ""
    values = {"access_token": data["access_token"], "expires_at": _expiry(data), "email": email}
    clear: list[str] = []
    if data.get("refresh_token"):
        values["refresh_token"] = data["refresh_token"]
    elif before and email and before != email:
        clear.append("refresh_token")  # a kept refresh token belongs to the other Google account
    store.save_connection(db, integration.provider, values, clear=clear, actor=actor)
    store.audit(db, "connection.oauth", f"{integration.provider}:default", {}, actor)
    db.commit()
    return store.test_connection(db, integration.provider)


def revoke(token: str) -> bool:
    """Best effort: tell Google to forget the grant (Disconnect)."""
    from app.clients.http import post

    if not token:
        return False
    try:
        return post(REVOKE_URL, data={"token": token}, timeout=10).status_code == 200
    except Exception as exc:
        log.warning("Google token revoke failed: %s", error_detail(exc))
        return False
