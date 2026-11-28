"""Routes that run without a signed-in user: liveness and the Zoho OAuth return (sign-in itself: native_auth.py)."""

from __future__ import annotations

import hmac
import json
import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import text

from app.errors import error_detail
from app.config import settings
from app.connections import crypto
from app.database import SessionLocal

log = logging.getLogger(__name__)
router = APIRouter()

CLIQ_SCOPES = ",".join(
    (
        "ZohoCliq.Chats.READ",
        "ZohoCliq.Messages.READ",
        "ZohoCliq.Messages.CREATE",
        "ZohoCliq.Webhooks.CREATE",
        "ZohoCliq.Users.READ",
        "ZohoCliq.Channels.READ",
        "AaaServer.profile.READ",  # the member's own Zoho profile: their Cliq user ID and name (briefing identity)
    )
)


@router.get("/healthz")
def healthz():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc.__class__.__name__}") from exc
    finally:
        db.close()
    return {"ok": True}


def cliq_redirect_uri() -> str:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    return f"{base}/api/connections/cliq/callback"


def zoho_accounts_server(values: dict) -> str:
    """The saved Zoho accounts server, checked again: the browser is sent there (never `javascript:`)."""
    from app.connections.store import check_url_field

    return check_url_field("cliq", "accounts_url", str(values.get("accounts_url") or "https://accounts.zoho.in")) or "https://accounts.zoho.in"


def cliq_authorize_url(values: dict, workspace_id: int, user_email: str, nonce: str, *, user_id: int | None = None) -> str:
    try:
        accounts = zoho_accounts_server(values)
    except ValueError:
        accounts = "https://accounts.zoho.in"
    # `u`: whose personal Cliq connection receives the tokens.
    state = crypto.sign({"ws": workspace_id, "u": user_id, "by": user_email, "p": "cliq", "n": nonce})
    query = urlencode(
        {
            "scope": CLIQ_SCOPES,
            "client_id": values.get("client_id") or "",
            "response_type": "code",
            "access_type": "offline",
            "prompt": "consent",
            "redirect_uri": cliq_redirect_uri(),
            "state": state,
        }
    )
    return f"{accounts}/oauth/v2/auth?{query}"


def _back(status: str, message: str = "") -> RedirectResponse:
    base = (settings.env_value("public_app_url") or "").rstrip("/")
    query = urlencode({"provider": "cliq", "status": status, **({"message": message[:200]} if message else {})})
    return RedirectResponse(f"{base}/settings/connections?{query}", status_code=302)


@router.get("/connections/cliq/callback")
def cliq_callback(request: Request):
    params = request.query_params
    state = crypto.unsign(params.get("state") or "")
    if not state or state.get("p") != "cliq":
        return _back("error", "The sign-in link expired. Start Connect with Zoho again.")
    if params.get("error"):
        return _back("error", params.get("error") or "Zoho sign-in was cancelled.")
    code = params.get("code") or ""
    from app.clients.http import post
    from app.connections import store
    from app.workspaces import in_workspace

    db = SessionLocal()
    try:
        user_id = int(state.get("u") or 0) or None
        with in_workspace(db, int(state["ws"]), user_id=user_id, user_email=str(state.get("by") or "")):
            row = store.get_connection(db, "cliq")
            if row is None:
                return _back("error", "Save the Cliq client ID and secret first.")
            values = store.connection_values(db, row)
            # Single use, and only for the sign-in this workspace started last.
            nonce = str((row.config or {}).get("oauth_nonce") or "")
            if not nonce or not hmac.compare_digest(nonce, str(state.get("n") or "")):
                return _back("error", "The sign-in link was already used or replaced. Start Connect with Zoho again.")
            row.config = {key: value for key, value in (row.config or {}).items() if key != "oauth_nonce"}
            db.commit()
            # Zoho names the data centre's accounts server in the redirect; the client secret is sent
            # there, so it must really be a Zoho accounts host.
            accounts = (values.get("accounts_url") or "https://accounts.zoho.in").rstrip("/")
            server = (params.get("accounts-server") or "").rstrip("/")
            if server:
                try:
                    accounts = store.check_url_field("cliq", "accounts_url", server)
                except ValueError:
                    log.warning("cliq oauth callback named a non-Zoho accounts server; ignored")
            response = post(
                f"{accounts}/oauth/v2/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": values.get("client_id") or "",
                    "client_secret": values.get("client_secret") or "",
                    "redirect_uri": cliq_redirect_uri(),
                    "code": code,
                },
                timeout=20,
            )
            data = response.json() if response.content else {}
            if not data.get("access_token"):
                return _back("error", f"Zoho did not return a token: {data.get('error') or response.status_code}")
            tokens = {"access_token": data["access_token"]}
            if data.get("refresh_token"):
                tokens["refresh_token"] = data["refresh_token"]
            store.store_tokens(db, "cliq", tokens)
            if accounts != (values.get("accounts_url") or "").rstrip("/"):
                store.save_connection(db, "cliq", {"accounts_url": accounts}, actor=str(state.get("by") or ""))
            store.audit(db, "connection.oauth", "cliq:default", {}, str(state.get("by") or ""))
            db.commit()
            result = store.test_connection(db, "cliq")
        return _back("connected" if result.ok else "error", "" if result.ok else result.message)
    except Exception as exc:
        log.exception("cliq oauth callback failed")
        return _back("error", error_detail(exc))
    finally:
        db.close()
