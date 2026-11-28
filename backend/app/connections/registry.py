"""Every external service a workspace can connect, its fields, and how to verify it.

A field with `setting` maps onto the matching `settings.<name>` inside the workspace, which is how
existing clients (JiraClient, CliqClient, LLMClient, ...) pick up per-workspace credentials.
"""

from __future__ import annotations

import json
import logging
import re
import smtplib
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.clients.http import get
from app.errors import error_detail

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"  # text | secret | url | email | number | bool | select | json | textarea
    setting: str = ""
    required: bool = False
    placeholder: str = ""
    help: str = ""
    default: Any = ""
    options: tuple[str, ...] = ()
    advanced: bool = False

    @property
    def secret(self) -> bool:
        return self.kind in {"secret", "json"} or (self.kind == "textarea" and "key" in self.key)


@dataclass
class TestResult:
    ok: bool
    message: str
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    category: str
    description: str
    help_url: str
    fields: tuple[Field, ...]
    test: Callable[[dict], TestResult]
    multiple: bool = False
    custom_ui: str = ""

    @property
    def area(self) -> str:
        """Which part of Loop the integration serves; Settings → Connections groups by it."""
        return AREAS.get(self.id, "product" if self.category == "Code" else "shared")

    def field(self, key: str) -> Field | None:
        return next((f for f in self.fields if f.key == key), None)

    @property
    def secret_keys(self) -> set[str]:
        return {f.key for f in self.fields if f.secret}

    def missing(self, values: dict) -> list[str]:
        return [f.label for f in self.fields if f.required and not str(values.get(f.key) or "").strip()]


# Settings → Connections groups providers by area (docs/sales-plan.md).
AREAS = {
    "llm": "shared", "google": "shared", "smtp": "shared",
    "cartesia": "marketing", "heygen": "marketing", "elevenlabs": "marketing", "pexels": "marketing", "pixabay": "marketing",
    "hubspot": "sales", "fireflies": "sales", "google_calendar": "sales", "google_app": "sales", "gmail": "sales", "whatsapp": "sales",
    "jira": "product", "cliq": "product",
}


def _http_error(response) -> str:
    try:
        body = response.json()
    except Exception:
        body = {}
    if isinstance(body, dict):
        for key in ("message", "error_description", "error", "detail", "errorMessages"):
            value = body.get(key)
            if isinstance(value, list):
                value = "; ".join(str(v) for v in value)
            if isinstance(value, dict):
                value = value.get("message") or json.dumps(value)[:200]
            if value:
                return f"HTTP {response.status_code}: {value}"
    return f"HTTP {response.status_code}"


def _guard(fn: Callable[[dict], TestResult]) -> Callable[[dict], TestResult]:
    def wrapped(values: dict) -> TestResult:
        try:
            return fn(values)
        except Exception as exc:  # network errors, bad keys, malformed JSON
            log.warning("Connection test %s failed: %s", fn.__name__, error_detail(exc))
            return TestResult(False, error_detail(exc, 400))  # shown in Settings: never echo credentials

    return wrapped


@_guard
def _test_jira(values: dict) -> TestResult:
    base = str(values.get("base_url") or "").rstrip("/")
    response = get(f"{base}/rest/api/3/myself", auth=(values.get("email") or "", values.get("api_token") or ""), timeout=20)
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    me = response.json()
    return TestResult(True, f"Signed in as {me.get('displayName') or me.get('emailAddress') or 'Jira user'}", {"account_id": me.get("accountId")})


@_guard
def _test_cliq(values: dict) -> TestResult:
    from app.clients.http import post

    accounts = str(values.get("accounts_url") or "https://accounts.zoho.in").rstrip("/")
    api = str(values.get("api_domain") or "https://cliq.zoho.in").rstrip("/")
    token = str(values.get("access_token") or "")
    refreshed = {}
    if values.get("refresh_token") and values.get("client_id") and values.get("client_secret"):
        response = post(
            f"{accounts}/oauth/v2/token",
            data={
                "grant_type": "refresh_token",
                "client_id": values["client_id"],
                "client_secret": values["client_secret"],
                "refresh_token": values["refresh_token"],
            },
            timeout=20,
        )
        data = response.json() if response.content else {}
        if not data.get("access_token"):
            return TestResult(False, f"Token refresh failed: {data.get('error') or _http_error(response)}. Reconnect Cliq.")
        token = data["access_token"]
        refreshed = {"access_token": token}
    if not token:
        return TestResult(False, "Not connected yet. Use Connect with Zoho to sign in.")
    response = get(f"{api}/api/v2/chats", params={"limit": 1}, headers={"Authorization": f"Zoho-oauthtoken {token}"}, timeout=20)
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    profile = _zoho_profile(accounts, token)
    details = {"refreshed": refreshed, **profile}
    if not profile.get("cliq_user_id"):
        return TestResult(True, "Cliq chats are readable. Reconnect Cliq once so your Cliq ID and name are detected.", details)
    return TestResult(True, f"Cliq chats are readable. Signed in as {profile.get('cliq_name') or profile.get('cliq_email')}.", details)


def _zoho_profile(accounts: str, token: str) -> dict:
    """The signed-in member's Zoho profile (needs the AaaServer.profile.READ scope): their user ID, which
    is the ID Cliq puts in @mentions, plus name and email. Empty when the scope is missing."""
    try:
        response = get(f"{accounts}/oauth/user/info", headers={"Authorization": f"Zoho-oauthtoken {token}"}, timeout=20)
        data = response.json() if response.status_code == 200 and response.content else {}
    except Exception as exc:
        log.warning("Zoho profile lookup failed: %s", error_detail(exc))
        return {}
    uid = str(data.get("ZUID") or "").strip()
    if not uid:
        return {}
    name = str(data.get("Display_Name") or " ".join(p for p in (data.get("First_Name"), data.get("Last_Name")) if p) or "").strip()
    return {"cliq_user_id": uid, "cliq_name": name, "cliq_email": str(data.get("Email") or "").strip()}


@_guard
def _test_llm(values: dict) -> TestResult:
    providers = values.get("providers") or {}
    keys = values.get("provider_keys") or {}
    if not providers:
        return TestResult(False, "Add at least one model provider.")
    checked: list[str] = []
    for pid, meta in providers.items():
        key = str(keys.get(pid) or "")
        if not key:
            return TestResult(False, f"{meta.get('label') or pid}: API key missing")
        protocol = str(meta.get("protocol") or "openai")
        base = str(meta.get("base_url") or "").rstrip("/")
        if protocol == "anthropic":
            url = (base or "https://api.anthropic.com/v1").rstrip("/")
            if not url.endswith("/v1"):
                url = url + "/v1"
            response = get(f"{url}/models", headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=20)
        else:
            headers = {"Authorization": f"Bearer {key}"}
            if meta.get("project"):
                headers["OpenAI-Project"] = str(meta["project"])
            response = get(f"{base or 'https://api.openai.com/v1'}/models", headers=headers, timeout=20)
        if response.status_code != 200:
            return TestResult(False, f"{meta.get('label') or pid}: {_http_error(response)}")
        checked.append(str(meta.get("label") or pid))
    # Every chosen model must be on its provider's own list (no model is assumed in code). The Default group needs
    # one; the other groups may stay empty and use Default's.
    from app.connections.model_lists import check_chosen

    routes = values.get("routes") or {}
    default = routes.get("default") or {}
    if not str(default.get("model") or "").strip():
        return TestResult(False, "Keys accepted. Now choose a model for the Default group.")
    problems: list[str] = []
    by_provider: dict[str, dict[str, str]] = {}
    for key, label in ROUTE_LABELS.items():
        route = routes.get(key) or {}
        model = str(route.get("model") or "").strip()
        if model:
            pid = str(route.get("provider") or default.get("provider") or next(iter(providers)))
            by_provider.setdefault(pid, {})[label] = model
    for pid, chosen in by_provider.items():
        problems += check_chosen("llm", values, chosen, llm_provider=pid)
    if problems:
        return TestResult(False, " ".join(problems))
    return TestResult(True, "Keys and models accepted: " + ", ".join(checked))


# The groups shown in Settings → Connections → AI models (backend/app/services/workspace.py ROUTE_KEYS).
ROUTE_LABELS = {"default": "Default", "docs": "Docs", "marketing": "Marketing", "sales": "Sales", "copilot": "Copilot", "prototype": "Prototypes"}


# Google fields that hold a Drive, Sheet or Doc id: a pasted link is saved as its id (store.save_connection).
GOOGLE_ID_FIELDS = frozenset({"folder_id", "assets_folder_id", "drive_root", "sheet_id", "release_note_template_doc_id"})
_GOOGLE_ID = re.compile(r"^[A-Za-z0-9_-]{10,200}$")
_GOOGLE_LINK = re.compile(r"/(?:folders|d)/([A-Za-z0-9_-]{10,200})|[?&]id=([A-Za-z0-9_-]{10,200})")


def google_id(value) -> str:
    """The id in a Drive folder, Sheet or Doc link (`.../folders/<id>`, `.../d/<id>/edit`, `?id=<id>`), or the value
    itself when it already is an id."""
    text = str(value or "").strip()
    if not text or _GOOGLE_ID.match(text):
        return text
    found = _GOOGLE_LINK.search(text)
    return (found.group(1) or found.group(2)) if found else text


FOLDER_MIME = "application/vnd.google-apps.folder"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"
DOC_MIME = "application/vnd.google-apps.document"
# Where outputs are written: each must be a folder the bot can add files to (AC-4627).
GOOGLE_FOLDERS = (("drive_root", "Marketing Drive root"), ("assets_folder_id", "Assets folder"), ("folder_id", "Artifacts folder"))


def _google_item(drive, item_id: str, label: str, email: str) -> tuple[dict | None, str]:
    """(metadata, "") or (None, a problem a person can act on)."""
    from googleapiclient.errors import HttpError

    try:
        meta = drive.files().get(fileId=item_id, supportsAllDrives=True,
                                 fields="id,name,mimeType,trashed,capabilities(canAddChildren,canEdit)").execute()
    except HttpError as exc:
        status = getattr(getattr(exc, "resp", None), "status", 0)
        if status in (403, 404):
            return None, (f"{label}: not found, or not shared with {email}. Check the id, then add {email} to the "
                          "folder (Editor) or to its shared drive (Content manager).")
        raise
    if meta.get("trashed"):
        return None, f"{label} \u201c{meta.get('name', '')}\u201d is in the trash."
    return meta, ""


@_guard
def _test_google(values: dict) -> TestResult:
    """The key works, and every configured place is usable: output folders exist and the bot can add files to
    them, the marketing Sheet is editable, the release note template Doc is readable. Nothing is written."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    info = json.loads(str(values.get("service_account_json") or "{}"))
    creds = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/drive"])
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    about = drive.about().get(fields="user(emailAddress)").execute()
    email = (about.get("user") or {}).get("emailAddress") or info.get("client_email") or "the service account"
    details = {"client_email": info.get("client_email") or email}
    problems: list[str] = []
    checked: list[str] = []

    for key, label in GOOGLE_FOLDERS:
        item_id = google_id(values.get(key))
        if not item_id:
            continue
        meta, problem = _google_item(drive, item_id, label, email)
        if problem:
            problems.append(problem)
        elif meta.get("mimeType") != FOLDER_MIME:
            problems.append(f"{label} \u201c{meta.get('name', '')}\u201d is not a folder. Use a folder link or id.")
        elif not (meta.get("capabilities") or {}).get("canAddChildren"):
            problems.append(f"{label} \u201c{meta.get('name', '')}\u201d: {email} can see it but cannot add files. "
                            "Make it Editor of the folder, or Content manager of its shared drive.")
        else:
            checked.append(f"{label} \u201c{meta.get('name', '')}\u201d")
    if not any(google_id(values.get(key)) for key, _label in GOOGLE_FOLDERS):
        problems.append("No output folder is set. Fill Marketing Drive root with the folder where outputs go.")

    sheet_id = google_id(values.get("sheet_id"))
    if sheet_id:
        meta, problem = _google_item(drive, sheet_id, "Marketing sheet", email)
        if problem:
            problems.append(problem)
        elif meta.get("mimeType") != SHEET_MIME:
            problems.append(f"Marketing sheet \u201c{meta.get('name', '')}\u201d is not a Google Sheet.")
        elif not (meta.get("capabilities") or {}).get("canEdit"):
            problems.append(f"Marketing sheet \u201c{meta.get('name', '')}\u201d: {email} can only view it. Share it as Editor.")
        else:
            checked.append(f"Marketing sheet \u201c{meta.get('name', '')}\u201d")

    template_id = google_id(values.get("release_note_template_doc_id"))
    if template_id:
        meta, problem = _google_item(drive, template_id, "Release note template", email)
        if problem:
            problems.append(problem)
        elif meta.get("mimeType") != DOC_MIME:
            problems.append(f"Release note template \u201c{meta.get('name', '')}\u201d is not a Google Doc.")
        else:
            checked.append(f"Release note template \u201c{meta.get('name', '')}\u201d")

    if problems:
        return TestResult(False, " ".join(problems), details)
    return TestResult(True, f"Drive reachable as {email}." + (f" Ready: {', '.join(checked)}." if checked else ""), details)


@_guard
def _test_smtp(values: dict) -> TestResult:
    host = str(values.get("host") or "")
    port = int(values.get("port") or 587)
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        if str(values.get("use_tls", True)).lower() not in {"false", "0", "no"}:
            server.starttls()
            server.ehlo()
        if values.get("user"):
            server.login(str(values["user"]), str(values.get("password") or ""))
    return TestResult(True, f"Signed in to {host}:{port}")


@_guard
def _test_cartesia(values: dict) -> TestResult:
    response = get(
        "https://api.cartesia.ai/voices",
        params={"limit": 1},
        headers={"X-API-Key": str(values.get("api_key") or ""), "Cartesia-Version": "2025-04-16"},
        timeout=20,
    )
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    from app.connections.model_lists import check_chosen

    if not str(values.get("model") or "").strip():
        return TestResult(False, "Cartesia key accepted. Now choose a Model.")
    problems = check_chosen("cartesia", values, {"Model": str(values.get("model") or ""), "Avatar model": str(values.get("avatar_model") or "")})
    return TestResult(False, " ".join(problems)) if problems else TestResult(True, "Cartesia key and models accepted")


@_guard
def _test_heygen(values: dict) -> TestResult:
    base = str(values.get("base_url") or "https://api.heygen.com").rstrip("/")
    response = get(f"{base}/v2/user/remaining_quota", headers={"X-Api-Key": str(values.get("api_key") or "")}, timeout=20)
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    data = (response.json() or {}).get("data") or {}
    from app.connections.model_lists import check_chosen

    if not str(values.get("default_engine") or "").strip():
        return TestResult(False, "HeyGen key accepted. Now choose a Default avatar engine.")
    problems = check_chosen("heygen", {**values, "base_url": base}, {"Default avatar engine": str(values.get("default_engine") or "")})
    if problems:
        return TestResult(False, " ".join(problems))
    return TestResult(True, "HeyGen key and engine accepted", {"remaining_quota": data.get("remaining_quota")})


def _test_stock(provider: str):
    def test(values: dict) -> TestResult:
        from app.clients.stock_video import StockVideoError, search

        try:
            found = search(provider, str(values.get("api_key") or "").strip(), "people working in an office", per_page=3)
        except StockVideoError as exc:
            return TestResult(False, error_detail(exc))
        return TestResult(True, f"Key accepted: {len(found)} clips found for a test search.")
    return _guard(test)


def elevenlabs_problem(response) -> str:
    """ElevenLabs' answer to a refused request, written for people (no "HTTP 401": Connection.last_error keeps it).
    Keys can be limited to some permissions: ElevenLabs then names the one that is missing."""
    try:
        detail = (response.json() or {}).get("detail")
    except Exception:
        detail = None
    status = str(detail.get("status") or "") if isinstance(detail, dict) else ""
    message = str(detail.get("message") or "").strip()[:300] if isinstance(detail, dict) else ""
    if status == "missing_permissions" or "missing the permission" in message:
        return (f"ElevenLabs accepted the key, but the key is limited: {message} "
                "Edit the key in ElevenLabs (API keys) and allow Text to Speech, Voices (read and write) and Models (read), or use a key without limits.")
    if response.status_code in (401, 403):
        return f"ElevenLabs refused the API key{f' ({message})' if message else ''}. Copy the full key again from ElevenLabs."
    if response.status_code == 429:
        return "ElevenLabs is busy or the plan's limit is reached. Try again in a minute."
    return f"ElevenLabs answered with status {response.status_code}{f': {message}' if message else ''}. Try again later."


@_guard
def _test_elevenlabs(values: dict) -> TestResult:
    # Checks what Loop really uses: the voice list (Brand voices) and the model list. Not /v1/user/subscription:
    # it needs the extra "user_read" permission, which keys limited to speech and voices do not have.
    response = get("https://api.elevenlabs.io/v2/voices", params={"page_size": 1},
                   headers={"xi-api-key": str(values.get("api_key") or "")}, timeout=20)
    if response.status_code != 200:
        return TestResult(False, elevenlabs_problem(response))
    from app.connections.model_lists import check_chosen

    if not str(values.get("model") or "").strip():
        return TestResult(False, "ElevenLabs key accepted. Now choose a Model.")
    problems = check_chosen("elevenlabs", values, {"Model": str(values.get("model") or "")})
    return TestResult(False, " ".join(problems)) if problems else TestResult(True, "ElevenLabs key and model accepted")


def _git_api_user(provider: str, values: dict):
    token = str(values.get("access_token") or "")
    username = str(values.get("username") or "")
    if provider == "github":
        return get("https://api.github.com/user", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}, timeout=20)
    if provider == "gitlab":
        base = str(values.get("base_url") or "https://gitlab.com").rstrip("/")
        return get(f"{base}/api/v4/user", headers={"PRIVATE-TOKEN": token}, timeout=20)
    return get("https://api.bitbucket.org/2.0/user", **_bitbucket_auth(username, token), timeout=20)


def _bitbucket_auth(username: str, token: str) -> dict:
    if username and username not in {"x-token-auth", "x-bitbucket-api-token-auth"}:
        return {"auth": (username, token)}  # app passwords / API tokens with the account email
    return {"headers": {"Authorization": f"Bearer {token}"}}  # access tokens and API tokens



def _check_ssh_key(private_key: str) -> TestResult:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "key"
        path.write_text(private_key.strip() + "\n", encoding="utf-8")
        path.chmod(0o600)
        out = subprocess.run(["ssh-keygen", "-y", "-f", str(path)], capture_output=True, text=True, timeout=10)
    if out.returncode != 0:
        return TestResult(False, "The SSH private key could not be read (passphrase-protected keys are not supported).")
    public = out.stdout.strip()
    return TestResult(True, "SSH key is valid. Add the public key below as an access key on the repository.", {"public_key": public})


def _git_tester(provider: str) -> Callable[[dict], TestResult]:
    @_guard
    def tester(values: dict) -> TestResult:
        if str(values.get("auth_type") or "token") == "ssh_key":
            return _check_ssh_key(str(values.get("ssh_private_key") or ""))
        response = _git_api_user(provider, values)
        if response.status_code == 403 and provider == "bitbucket" and "scope" in _http_error(response).lower():
            # Bitbucket answers 401 for a bad token. A 403 for missing scopes means the token was accepted
            # but cannot read the account, which mirrors and fetches never need (they use repository read).
            return TestResult(True, "Token accepted. It has no account-read scope, which isn't needed; "
                                    "use Test on a repository to confirm access to it.")
        if response.status_code != 200:
            return TestResult(False, _http_error(response))
        data = response.json() or {}
        name = data.get("login") or data.get("username") or data.get("display_name") or "token owner"
        return TestResult(True, f"Token accepted for {name}")

    return tester


def _git_fields(provider: str) -> tuple[Field, ...]:
    token_help = {
        "bitbucket": "An API token with read repository, or a repository/workspace access token with Repositories: Read. Leave username empty.",
        "github": "A fine-grained token with Contents: Read on the repositories you add.",
        "gitlab": "A project or personal access token with read_repository.",
    }[provider]
    fields = [
        Field("auth_type", "Authentication", "select", default="token", options=("token", "ssh_key")),
        Field("username", "Username", placeholder="x-token-auth" if provider == "bitbucket" else "", help="Only for app passwords.", advanced=True),
        Field("access_token", "Access token", "secret", help=token_help),
        Field("ssh_private_key", "SSH private key", "textarea", help="A deploy key without a passphrase. Read access is enough."),
    ]
    if provider == "gitlab":
        fields.append(Field("base_url", "GitLab URL", "url", default="https://gitlab.com", advanced=True))
    return tuple(fields)


PROVIDERS: dict[str, Provider] = {}


def _register(provider: Provider) -> None:
    PROVIDERS[provider.id] = provider


_register(
    Provider(
        id="jira",
        name="Jira",
        category="Work tracking",
        description="Your own Jira account: your board, briefing and roadmap read with it. Each member connects their own.",
        help_url="https://id.atlassian.com/manage-profile/security/api-tokens",
        fields=(
            Field("base_url", "Site URL", "url", "jira_base_url", True, "https://your-team.atlassian.net"),
            Field("email", "Account email", "email", "jira_email", True),
            Field("api_token", "API token", "secret", "jira_api_token", True, help="Create one at id.atlassian.com → Security → API tokens."),
            Field("projects", "Projects", "text", "jira_projects", placeholder="PROD,SUP", help="Project keys to sync, comma separated."),
            Field("allowed_projects", "Writable projects", "text", "jira_allowed_projects", placeholder="PROD,SUP", help="Projects Loop may write to.", advanced=True),
        ),
        test=_test_jira,
    )
)
_register(
    Provider(
        id="cliq",
        name="Zoho Cliq",
        category="Chat",
        description="Your own Cliq account: the chats you are in feed your briefing and release follow-ups, private to you. Each member connects their own.",
        help_url="https://api-console.zoho.in/",
        custom_ui="oauth",
        fields=(
            Field("client_id", "Client ID", "text", "cliq_client_id", True, help="Server-based app in the Zoho API console."),
            Field("client_secret", "Client secret", "secret", "cliq_client_secret", True),
            Field("api_domain", "Cliq API domain", "url", "cliq_api_domain", default="https://cliq.zoho.in", advanced=True),
            Field("accounts_url", "Accounts URL", "url", "cliq_accounts_url", default="https://accounts.zoho.in", advanced=True),
            Field("pm_email", "Your Cliq email", "email", "cliq_pm_email"),
            Field("pm_chat_id", "Briefing chat ID", "text", "cliq_pm_chat_id", help="Where the weekly briefing is posted.", advanced=True),
            Field("product_internal_chat_id", "Product channel ID", "text", "cliq_product_internal_chat_id", advanced=True),
            Field("wallet_chat_id", "Wallet requests channel ID", "text", "cliq_wallet_chat_id", advanced=True),
            Field("refresh_token", "Refresh token", "secret", "cliq_refresh_token", help="Set by Connect with Zoho.", advanced=True),
            Field("access_token", "Access token", "secret", "cliq_access_token", advanced=True),
        ),
        test=_test_cliq,
    )
)
_register(
    Provider(
        id="llm",
        name="AI models",
        category="AI",
        description="OpenAI-compatible and Anthropic providers, routed per task (briefing, prototypes, docs, marketing).",
        help_url="https://platform.openai.com/api-keys",
        custom_ui="llm",
        fields=(),
        test=_test_llm,
    )
)
_register(
    Provider(
        id="google",
        name="Google Drive, Docs and Sheets",
        category="Documents",
        description="File release notes and campaign files in Drive and sync the marketing sheet.",
        help_url="https://console.cloud.google.com/iam-admin/serviceaccounts",
        fields=(
            Field("service_account_json", "Service account key (JSON)", "json", "gdrive_key_json", True, help="Share your Drive folders with the service account email as Editor."),
            Field("folder_id", "Artifacts folder ID", "text", "gdrive_folder_id", help="Folder link or ID."),
            Field("assets_folder_id", "Assets folder ID", "text", "gdrive_assets_folder_id", advanced=True, help="Folder link or ID."),
            Field("drive_root", "Marketing Drive root", "text", "marketing_drive_root", help="Folder link or ID where outputs go. Add the service account to it as Editor (or Content manager of its shared drive). Test connection checks it."),
            Field("domain", "Share with domain", "text", "gdrive_domain", placeholder="your-company.com", advanced=True),
            Field("sheet_id", "Marketing sheet ID", "text", "marketing_sheet_id", help="Sheet link or ID. The service account needs Editor access."),
            Field("sheet_tab", "Marketing sheet tab", "text", "marketing_sheet_tab", advanced=True),
            Field("release_note_template_doc_id", "Release note template Doc ID", "text", "release_note_template_doc_id", advanced=True),
        ),
        test=_test_google,
    )
)
_register(
    Provider(
        id="smtp",
        name="Email (SMTP)",
        category="Delivery",
        description="Your own mailbox: your briefing is emailed from it. Each member connects their own.",
        help_url="https://support.google.com/a/answer/176600",
        fields=(
            Field("host", "SMTP host", "text", "smtp_host", True),
            Field("port", "Port", "number", "smtp_port", default=587),
            Field("user", "Username", "text", "smtp_user"),
            Field("password", "Password", "secret", "smtp_password"),
            Field("from_address", "From address", "email", "smtp_from"),
            Field("use_tls", "Use STARTTLS", "bool", "smtp_use_tls", default=True),
        ),
        test=_test_smtp,
    )
)
_register(
    Provider(
        id="cartesia",
        name="Cartesia",
        category="Voice",
        description="Narration for launch films and cloned voices for avatar videos. Choose the voices in Settings → Brand voices.",
        help_url="https://play.cartesia.ai/keys",
        fields=(
            Field("api_key", "API key", "secret", "cartesia_api_key", True),
            Field("model", "Model", "model", "cartesia_model", True, help="The Sonic model for narration. The list comes from Cartesia with your key."),
            Field("avatar_model", "Avatar model", "model", "cartesia_avatar_model", advanced=True, help="For avatar videos. Empty: the Model above."),
            Field("avatar_locale", "Avatar locale", "text", "avatar_cartesia_locale", advanced=True, help="Empty = the workspace market's locale (Settings → Product profile → Market)."),
            Field("avatar_accent", "Avatar accent", "text", "avatar_cartesia_accent", advanced=True),
        ),
        test=_test_cartesia,
    )
)
_register(
    Provider(
        id="heygen",
        name="HeyGen",
        category="Video",
        description="Presenter videos from your own photo avatar.",
        help_url="https://app.heygen.com/settings?nav=API",
        fields=(
            Field("api_key", "API key", "secret", "heygen_api_key", True),
            Field("base_url", "API URL", "url", "heygen_base_url", default="https://api.heygen.com", advanced=True),
            Field("default_engine", "Default avatar engine", "model", "heygen_default_engine", True, help="Used for new avatar videos. The list comes from HeyGen (the engines your avatars support)."),
        ),
        test=_test_heygen,
    )
)
for _sid, _sname, _surl in (("pexels", "Pexels", "https://www.pexels.com/api/"), ("pixabay", "Pixabay", "https://pixabay.com/api/docs/")):
    _register(
        Provider(
            id=_sid,
            name=_sname,
            category="Video",
            description="Stock footage of real people for launch-film b-roll (free commercial licence).",
            help_url=_surl,
            fields=(Field("api_key", "API key", "secret", f"{_sid}_api_key", True),),
            test=_test_stock(_sid),
        )
    )
_register(
    Provider(
        id="elevenlabs",
        name="ElevenLabs",
        category="Voice",
        description="Optional voice cloning for avatar videos.",
        help_url="https://elevenlabs.io/app/settings/api-keys",
        fields=(
            Field("api_key", "API key", "secret", "elevenlabs_api_key", True),
            Field("model", "Model", "model", "elevenlabs_model", True, help="The text-to-speech model for narration. The list comes from ElevenLabs with your key."),
        ),
        test=_test_elevenlabs,
    )
)
for _git in ("bitbucket", "github", "gitlab"):
    _register(
        Provider(
            id=_git,
            name={"bitbucket": "Bitbucket", "github": "GitHub", "gitlab": "GitLab"}[_git],
            category="Code",
            description="Read access for repository mirrors, branches and release detection.",
            help_url={
                "bitbucket": "https://support.atlassian.com/bitbucket-cloud/docs/access-tokens/",
                "github": "https://github.com/settings/personal-access-tokens",
                "gitlab": "https://gitlab.com/-/user_settings/personal_access_tokens",
            }[_git],
            fields=_git_fields(_git),
            test=_git_tester(_git),
            multiple=True,
        )
    )


@_guard
def _test_hubspot(values: dict) -> TestResult:
    token = str(values.get("access_token") or "").strip()
    response = get("https://api.hubapi.com/account-info/v3/details", headers={"Authorization": f"Bearer {token}"}, timeout=20)
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    portal = str(response.json().get("portalId") or "")
    deals = get("https://api.hubapi.com/crm/v3/objects/deals?limit=1", headers={"Authorization": f"Bearer {token}"}, timeout=20)
    if deals.status_code != 200:
        return TestResult(False, "Connected to HubSpot account " + portal + ", but deals cannot be read: " + _http_error(deals)
                          + ". Give the private app the crm.objects.deals.read and crm.objects.contacts.read scopes.")
    return TestResult(True, f"Read access verified for HubSpot account {portal}", {"account": portal})


@_guard
def _test_fireflies(values: dict) -> TestResult:
    from app.clients.http import post

    from app import context
    from app.services import sales_limits

    key = str(values.get("api_key") or "").strip()
    user_id = getattr(context.current(), "user_id", None)
    if user_id:  # the test is a request too: it counts against the member's Fireflies budget
        try:
            sales_limits.take(int(user_id), "fireflies", str(values.get("plan") or "free"))
        except sales_limits.ProviderWaiting as exc:
            return TestResult(False, str(exc))
    response = post("https://api.fireflies.ai/graphql", json={"query": "{ user { email name } }"},
                    headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if response.status_code != 200:
        return TestResult(False, _http_error(response))
    body = response.json()
    if body.get("errors"):
        return TestResult(False, str(body["errors"][0].get("message") or "Fireflies rejected the key")[:300])
    user = (body.get("data") or {}).get("user") or {}
    return TestResult(True, f"Signed in as {user.get('email') or user.get('name') or 'Fireflies user'}", {"account": user.get("email") or ""})


_register(
    Provider(
        id="hubspot",
        name="HubSpot",
        category="CRM",
        description="Pull opportunities, their contacts and owners into Sales. Read only: Loop never changes your CRM.",
        help_url="https://developers.hubspot.com/docs/api/private-apps",
        fields=(
            Field("access_token", "Access token (service key)", "secret", "hubspot_access_token", True,
                  help="One key for the whole workspace. In HubSpot: Development → Keys → Service keys (or a legacy private "
                       "app). Read-only scopes: crm.objects.deals.read, crm.objects.contacts.read, crm.objects.companies.read "
                       "and crm.objects.owners.read (owner names and the Owner filter)."),
        ),
        test=_test_hubspot,
    )
)
_register(
    Provider(
        id="fireflies",
        name="Fireflies",
        category="Meetings",
        description="Your own call recordings and transcripts: recovered on the Sales opportunity they were about. Read only; Loop reads only your meetings.",
        help_url="https://app.fireflies.ai/integrations/custom/fireflies",
        fields=(Field("api_key", "API key", "secret", "fireflies_api_key", True,
                      help="Your personal key. In Fireflies: Integrations → Fireflies API → API key. Loop reads only your meetings."),
                Field("plan", "Fireflies plan", "select", "fireflies_plan", default="free", options=("free", "pro", "business", "enterprise"),
                      help="Sets how many requests Loop makes with your key: Free 50 a day, Pro 500 a day, Business and Enterprise "
                           "paced per minute. Choose your real plan; a lower one only makes searches slower.")),
        test=_test_fireflies,
    )
)


@_guard
def _test_google_calendar(values: dict) -> TestResult:
    """Read one event from the member's primary calendar (refreshing the access token when it expired)."""
    from app.services import google_calendar as gcal

    if not gcal.configured():
        return TestResult(False, gcal.UNAVAILABLE)
    try:
        token, refreshed = gcal.access_token(values)
        gcal.peek(token)
    except gcal.GoogleCalendarError as exc:
        return TestResult(False, str(exc))
    email = str(values.get("email") or "")
    return TestResult(True, f"Calendar readable for {email or 'your Google account'}.", {"refreshed": refreshed, "account": email})


_register(
    Provider(
        id="google_calendar",
        name="Google Calendar",
        category="Calendar",
        description="Your own calendar: meetings with prospects are logged on the Sales opportunity they were about. Read only; each member connects their own Google account.",
        help_url="",  # nothing to look up: Connect with Google does it all
        custom_ui="google_oauth",
        fields=(
            # Set by Connect with Google (api/routers/google_calendar.py), never typed: Settings refuses to save them.
            Field("email", "Google account", "email", help="Set by Connect with Google."),
            Field("refresh_token", "Refresh token", "secret", required=True, help="Set by Connect with Google.", advanced=True),
            Field("access_token", "Access token", "secret", advanced=True),
            Field("expires_at", "Access token expiry", "secret", advanced=True),
        ),
        test=_test_google_calendar,
    )
)


@_guard
def _test_google_app(values: dict) -> TestResult:
    """Ask Google whether it knows the client ID and secret (a made-up code is refused differently for a real client)."""
    from app.services import google_app

    ok, message = google_app.check_client(str(values.get("client_id") or "").strip(), str(values.get("client_secret") or "").strip())
    return TestResult(ok, message, {"redirect_uri": google_app.redirect_uri("gmail")})


_register(
    Provider(
        id="google_app",
        name="Google sign-in app",
        category="Sales",
        description="Your company's own Google OAuth client. Members connect their own Gmail through it. Create it once "
                    "in your Google Cloud project as an Internal app (no Google review needed), enable the Gmail API, "
                    "and add Loop's redirect address shown after saving.",
        help_url="https://console.cloud.google.com/apis/credentials",
        fields=(
            Field("client_id", "Client ID", "text", "google_app_client_id", True, placeholder="…apps.googleusercontent.com",
                  help="Google Cloud → APIs & Services → Credentials → Create credentials → OAuth client ID → Web application."),
            Field("client_secret", "Client secret", "secret", "google_app_client_secret", True),
        ),
        test=_test_google_app,
    )
)


@_guard
def _test_gmail(values: dict) -> TestResult:
    """Read the mailbox address (refreshing the access token when it expired)."""
    from app.services import gmail, google_app

    if not google_app.configured():
        return TestResult(False, google_app.UNAVAILABLE)
    try:
        token, refreshed = google_app.access_token(values, gmail.INTEGRATION)
        mailbox = gmail.profile(token)
    except google_app.GoogleAppError as exc:
        return TestResult(False, str(exc))
    return TestResult(True, f"Gmail readable for {mailbox or 'your Google account'}.", {"refreshed": refreshed, "account": mailbox})


_register(
    Provider(
        id="gmail",
        name="Gmail",
        category="Sales",
        description="Your own mailbox: emails with a deal's people are recovered on that Sales opportunity when someone "
                    "refreshes its sources. Read only; each member connects their own Google account.",
        help_url="",
        custom_ui="google_oauth",
        fields=(
            Field("email", "Google account", "email", help="Set by Connect with Google."),
            Field("refresh_token", "Refresh token", "secret", required=True, help="Set by Connect with Google.", advanced=True),
            Field("access_token", "Access token", "secret", advanced=True),
            Field("expires_at", "Access token expiry", "secret", advanced=True),
        ),
        test=_test_gmail,
    )
)


@_guard
def _test_whatsapp(values: dict) -> TestResult:
    """Read the sender phone number from Meta (proves the token and the number id; sends nothing)."""
    from app.services import sales_reminders

    number = sales_reminders.whatsapp_number(values)
    return TestResult(True, f"WhatsApp sender ready: {number or 'number found'}.", {"account": number})


_register(
    Provider(
        id="whatsapp",
        name="WhatsApp (Meta Cloud API)",
        category="Sales",
        description="Sends the team's own Sales reminders on WhatsApp with an approved template. Never used for customers.",
        help_url="https://developers.facebook.com/docs/whatsapp/cloud-api/get-started",
        fields=(
            Field("phone_number_id", "Phone number ID", "text", "whatsapp_phone_number_id", True),
            Field("access_token", "System user access token", "secret", "whatsapp_access_token", True),
            Field("template", "Approved template name", "text", "whatsapp_template", True,
                  help="A utility template with three body parameters: the person's name, the summary and the link."),
            Field("template_language", "Template language code", "text", "whatsapp_template_language", True, placeholder="en"),
            Field("api_version", "Graph API version", "text", "whatsapp_api_version", default="v21.0", advanced=True),
        ),
        test=_test_whatsapp,
    )
)


def get_provider(provider_id: str) -> Provider:
    provider = PROVIDERS.get(provider_id)
    if not provider:
        raise KeyError(f"Unknown provider: {provider_id}")
    return provider
