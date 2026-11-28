"""Pipeline failures: what people see, and what the team sees (docs/pipeline-failures.md).

Every error that ends a step or a run is classified once (`classify`) into a `Failure`:

- category "setup": something the workspace must set up or fix (a missing connection, a rejected key, a Sheet not
  shared). The message says what to do and links to the setting. These are the only failures a customer should
  ever cause.
- category "service": an outside service (an AI provider, Google, Cartesia, HeyGen…) was down, slow or rate
  limited. Retryable: the run is tried again automatically.
- category "platform": our side (a bug, the database, the disk). People see a short apology; the team gets the
  detail.

People only ever see `Failure.message` (short, polished, no exception text). The raw error (type, message,
redacted) is logged with its traceback and kept as an incident of the current run (`capture`), which the run stores
in `runs.diagnostics` and the failure alert posts to the team's chat (services/alerts.py). Neither is ever returned
by the API.

Adding a case: write a matcher (a function `exc -> Failure | None`) and register it with `@matcher`. The first
matcher that answers wins; anything unmatched is a platform failure.
"""

from __future__ import annotations

import contextvars
import errno
import logging
import re
import socket
import traceback
from dataclasses import asdict, dataclass, field
from typing import Callable

from app.errors import error_detail

log = logging.getLogger(__name__)

SETUP, SERVICE, PLATFORM = "setup", "service", "platform"

# Settings pages a message can point to (relative to the workspace).
CONNECTIONS = "/settings/connections"
GOOGLE = "/settings/connections?provider=google"
AI_MODELS = "/settings/connections?provider=llm"
REPOSITORIES = "/settings/repositories"
BRAND_VOICES = "/settings/voices"
DESIGN = "/settings/design"


def connection(provider: str) -> str:
    return f"/settings/connections?provider={provider}"

PLATFORM_MESSAGE = "Something went wrong on our side. Our team has been told and is looking into it; saved work is kept."
SERVICE_MESSAGE = "{who} is not answering right now. Loop tries again automatically; saved work is kept."


@dataclass
class Failure:
    category: str
    code: str
    message: str
    action_label: str = ""
    action_href: str = ""
    retryable: bool = False
    detail: str = ""  # the raw error, redacted: logs and the team's chat only

    def public(self) -> dict:
        """What the API may return: never the detail."""
        return {"category": self.category, "code": self.code, "message": self.message,
                "action_label": self.action_label, "action_href": self.action_href, "retryable": self.retryable}


class SetupRequired(RuntimeError):
    """Raise where the workspace must set something up; the message is shown as it is."""

    def __init__(self, message: str, *, code: str = "setup", action_label: str = "", action_href: str = ""):
        super().__init__(message)
        self.code, self.action_label, self.action_href = code, action_label, action_href


class ServiceUnavailable(RuntimeError):
    """Raise when an outside service failed in a way a later try can fix."""

    def __init__(self, who: str, detail: str = ""):
        super().__init__(f"{who}: {detail}" if detail else who)
        self.who = who


Matcher = Callable[[BaseException], "Failure | None"]
MATCHERS: list[Matcher] = []


def matcher(fn: Matcher) -> Matcher:
    MATCHERS.append(fn)
    return fn


def _raw(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {error_detail(exc, 1500)}"


GENERIC_CODES = {"internal", "ai_output"}


def _match(exc: BaseException) -> Failure | None:
    for rule in MATCHERS:
        try:
            found = rule(exc)
        except Exception:  # a broken rule never hides the original error
            log.exception("failure matcher %s failed", getattr(rule, "__name__", rule))
            found = None
        if found is not None:
            return found
    return None


def classify(exc: BaseException) -> Failure:
    """The failure an exception stands for (first matching rule), with its raw detail. A wrapper (`raise X from
    cause`, e.g. the AI client's final error) is judged by its cause when the cause says more."""
    found = _match(exc)
    cause, seen = exc.__cause__, 0
    while (found is None or found.code in GENERIC_CODES) and cause is not None and seen < 4:
        deeper = _match(cause)
        if deeper is not None and deeper.code not in GENERIC_CODES:
            found = deeper
            break
        cause, seen = cause.__cause__, seen + 1
    found = found or Failure(PLATFORM, "internal", PLATFORM_MESSAGE)
    found.detail = found.detail or _raw(exc)
    return found


# --- incidents of the current run ----------------------------------------------------------------------------

_incidents: contextvars.ContextVar[list | None] = contextvars.ContextVar("pipeline_incidents", default=None)


def start_incidents() -> contextvars.Token:
    """Collect the incidents of the run starting in this context (threads started with `context.spawn` or the
    context-copying pool share the list)."""
    return _incidents.set([])


def stop_incidents(token: contextvars.Token) -> list[dict]:
    found = list(_incidents.get() or [])
    _incidents.reset(token)
    return found


def incidents() -> list[dict]:
    return list(_incidents.get() or [])


def capture(exc: BaseException, where: str = "") -> Failure:
    """Classify `exc`, log it with its traceback, and keep it as an incident of the current run. Returns the
    failure; show only `failure.message`."""
    failure = classify(exc)
    level = logging.WARNING if failure.category == SETUP else logging.ERROR
    log.log(level, "%s failure%s [%s]: %s", failure.category, f" in {where}" if where else "", failure.code, failure.detail,
            exc_info=(type(exc), exc, exc.__traceback__) if failure.category != SETUP and exc.__traceback__ else None)
    bucket = _incidents.get()
    if bucket is not None and len(bucket) < 25:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)[-6:]) if failure.category == PLATFORM else ""
        bucket.append({"where": where, **asdict(failure), "trace": error_detail(tb, 2500) if tb else ""})
    return failure


def user_message(exc: BaseException, where: str = "") -> str:
    """The polished text for people (and the incident for the team)."""
    return capture(exc, where).message


# --- rules -------------------------------------------------------------------------------------------------------

def _status(exc: BaseException) -> int:
    for attr in ("status", "status_code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None) or getattr(exc, "resp", None)
    for attr in ("status_code", "status"):
        value = getattr(response, attr, None)
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return 0


@matcher
def _ours(exc: BaseException) -> Failure | None:
    if isinstance(exc, SetupRequired):
        return Failure(SETUP, exc.code, str(exc), exc.action_label, exc.action_href)
    if isinstance(exc, ServiceUnavailable):
        return Failure(SERVICE, "service", SERVICE_MESSAGE.format(who=exc.who), retryable=True)
    return None


@matcher
def _known_setup(exc: BaseException) -> Failure | None:
    """Errors the code raises with a message written for people."""
    name = type(exc).__name__
    if name == "AiNotConfigured":
        return Failure(SETUP, "ai_not_configured", "AI models are not set up for this workspace. An admin adds them in Settings → Connections → AI models.",
                       "Set up AI models", AI_MODELS)
    if name == "PipelineNotReady":
        return Failure(SETUP, "not_ready", str(exc), "Open Connections", CONNECTIONS)
    if name == "NoBrandVoice":
        return Failure(SETUP, "no_brand_voice", str(exc) or "Choose the voices films use in Settings → Brand voices.", "Open Brand voices", BRAND_VOICES)
    if name in {"SheetSetupError", "SheetFormatError"}:
        return Failure(SETUP, "sheet_setup", error_detail(exc, 300), "Open Google", GOOGLE)
    if name == "EncryptionKeyMissing":
        return Failure(PLATFORM, "encryption_key", PLATFORM_MESSAGE)
    return None


PROVIDERS = {"api.anthropic.com": "The AI provider (Anthropic)", "api.openai.com": "The AI provider (OpenAI)",
             "generativelanguage.googleapis.com": "The AI provider (Google)", "api.cartesia.ai": "Cartesia",
             "api.heygen.com": "HeyGen", "api.elevenlabs.io": "ElevenLabs", "api.hubapi.com": "HubSpot",
             "api.fireflies.ai": "Fireflies", "googleapis.com": "Google", "bitbucket.org": "Bitbucket", "github.com": "GitHub"}


def _who(host: str) -> str:
    host = (host or "").lower()
    return next((name for key, name in PROVIDERS.items() if host == key or host.endswith("." + key)), "An outside service")


@matcher
def _http(exc: BaseException) -> Failure | None:
    """HTTP errors of the AI providers and other APIs (httpx)."""
    try:
        import httpx
    except ImportError:  # pragma: no cover
        return None
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)):
        request = getattr(exc, "request", None)
        host = request.url.host if request is not None else ""
        return Failure(SERVICE, "timeout", SERVICE_MESSAGE.format(who=_who(host)), retryable=True)
    if not isinstance(exc, httpx.HTTPStatusError):
        return None
    body = (exc.response.text or "")[:600].lower() if exc.response is not None else ""
    return _status_failure(exc.response.status_code, exc.request.url.host, body)


AI_STATUS_TEXT = re.compile(r"error '(\d{3})[^']*' for url '(https?://[^'/]+)")


@matcher
def _ai_client_text(exc: BaseException) -> Failure | None:
    """The AI client's final error when only its text is left: "Client error '401 …' for url 'https://host/…'"."""
    if type(exc).__name__ != "LLMJsonError":
        return None
    found = AI_STATUS_TEXT.search(str(exc))
    if not found:
        return None
    from urllib.parse import urlparse

    return _status_failure(int(found.group(1)), urlparse(found.group(2)).hostname or "", str(exc).lower(), ai=True)


def _status_failure(status: int, host: str, body: str, *, ai: bool = False) -> Failure | None:
    """What an HTTP status from an outside API means for the workspace."""
    who = _who(host)
    is_ai = ai or who.startswith("The AI provider")
    if is_ai and not who.startswith("The AI provider"):
        who = "The AI provider"
    if status in (401, 403):
        return Failure(SETUP, "key_rejected", f"{who} rejected the key. Check it in Settings → Connections.",
                       "Open Connections", AI_MODELS if is_ai else CONNECTIONS)
    if status == 402 or "insufficient_quota" in body or "credit balance" in body or "billing" in body:
        return Failure(SETUP, "no_credit", f"{who} says the account is out of credit. Add credit with the provider, then try again.",
                       "Open Connections", AI_MODELS if is_ai else CONNECTIONS)
    if status == 404 and is_ai and "model" in body:
        return Failure(SETUP, "model_unavailable", "The chosen AI model is not available to this key. Choose another model in Settings → Connections → AI models.",
                       "Choose a model", AI_MODELS)
    if status == 429 or status >= 500:
        return Failure(SERVICE, "provider_busy", SERVICE_MESSAGE.format(who=who), retryable=True)
    if status == 400 and is_ai and ("context" in body or "too long" in body or "max_tokens" in body):
        return Failure(PLATFORM, "ai_request_too_large", PLATFORM_MESSAGE)
    if status in (400, 404, 422) and is_ai:
        # The workspace's own model refused the request (often a model that does not take this kind of task).
        return Failure(SETUP, "model_refused", "The chosen AI model refused the request. Choose another model in "
                       "Settings → Connections → AI models, or test the connection there.", "Choose a model", AI_MODELS)
    return None


@matcher
def _providers(exc: BaseException) -> Failure | None:
    """Cartesia, HeyGen and ElevenLabs errors carry an HTTP status."""
    names = {"CartesiaError": ("Cartesia", "cartesia"), "HeyGenError": ("HeyGen", "heygen"), "ElevenLabsError": ("ElevenLabs", "elevenlabs"),
             "HubSpotError": ("HubSpot", "hubspot"), "FirefliesError": ("Fireflies", "fireflies"), "GoogleCalendarError": ("Google Calendar", "google_calendar")}
    if type(exc).__name__ not in names:
        return None
    who, provider = names[type(exc).__name__]
    href = connection(provider)
    status, code = _status(exc), str(getattr(exc, "code", "") or "")
    if code == "not_configured" or status in (401, 403):
        return Failure(SETUP, "key_rejected", f"{who} is not connected or rejected the key. Check it in Settings → Connections.", f"Open {who}", href)
    if status == 402 or "credit" in str(exc).lower() or "quota" in str(exc).lower():
        return Failure(SETUP, "no_credit", f"{who} says the account is out of credit or quota. Top it up, then try again.", f"Open {who}", href)
    if status == 429 or status >= 500 or status == 0:
        return Failure(SERVICE, "provider_busy", SERVICE_MESSAGE.format(who=who), retryable=True)
    # A 4xx the provider explains (e.g. a voice that no longer exists): its own words are for people.
    return Failure(SETUP, "provider_refused", f"{who}: {error_detail(exc, 200)}", f"Open {who}", href)


@matcher
def _google(exc: BaseException) -> Failure | None:
    """Google Drive, Sheets and Docs (googleapiclient), and the service account's sign-in (google.auth)."""
    if type(exc).__name__ == "RefreshError" or "invalid_grant" in str(exc):
        return Failure(SETUP, "google_credentials", "Google rejected the service account. Upload its key again in Settings → Connections → Google.",
                       "Open Google", GOOGLE)
    if type(exc).__name__ != "HttpError" or "googleapiclient" not in type(exc).__module__:
        return None
    status = _status(exc)
    if status in (403, 404):
        return Failure(SETUP, "google_access", "Google could not open the Drive folder, Sheet or Doc. Share it with the Loop service account (Settings → Connections → Google) as Editor.",
                       "Open Google", GOOGLE)
    if status == 401:
        return Failure(SETUP, "google_credentials", "Google rejected the service account. Upload its key again in Settings → Connections → Google.",
                       "Open Google", GOOGLE)
    if status == 429 or status >= 500:
        return Failure(SERVICE, "google_busy", SERVICE_MESSAGE.format(who="Google"), retryable=True)
    return None


@matcher
def _git(exc: BaseException) -> Failure | None:
    text = str(exc).lower()
    if "not on the remote" in text or "product branch" in text and "not" in text:
        return Failure(SETUP, "branch_missing", error_detail(exc, 300), "Open Repositories", REPOSITORIES)
    if any(s in text for s in ("authentication failed", "could not read username", "permission denied (publickey)",
                               "repository not found", "access denied")):
        return Failure(SETUP, "repo_access", "Loop could not read the repository. Check its credential in Settings → Repositories.",
                       "Open Repositories", REPOSITORIES)
    if "checkout does not exist" in text or "sync the repository" in text or "folder not found" in text or "not a git clone" in text:
        return Failure(SETUP, "repo_not_synced", "The repository has not been synced yet. Sync it in Settings → Repositories.",
                       "Open Repositories", REPOSITORIES)
    if "could not resolve host" in text or "connection timed out" in text and "git" in text:
        return Failure(SERVICE, "repo_unreachable", SERVICE_MESSAGE.format(who="The git host"), retryable=True)
    return None


@matcher
def _system(exc: BaseException) -> Failure | None:
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == errno.ENOSPC or "no space left on device" in str(exc).lower():
        return Failure(PLATFORM, "disk_full", PLATFORM_MESSAGE)
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in str(exc).lower():
        return Failure(SERVICE, "timeout", SERVICE_MESSAGE.format(who="A service Loop uses"), retryable=True)
    module = type(exc).__module__
    if module.startswith(("sqlalchemy", "psycopg")):
        return Failure(PLATFORM, "database", PLATFORM_MESSAGE)
    if type(exc).__name__ in {"LLMJsonError", "ValidationError"} or "llm returned json" in str(exc).lower():
        return Failure(SERVICE, "ai_output", "The AI's answer could not be used. Loop tries again automatically; saved work is kept.", retryable=True)
    return None


# --- a net for error text built by hand ------------------------------------------------------------------------


# Text that is an error dump, not a message for people: file paths, tracebacks, exception names, errno, DB internals.
RAW_TEXT = re.compile(r"(/srv/|/home/|/tmp/|/var/|Traceback|\b[A-Z][A-Za-z]*(?:Error|Exception)\b|\[Errno|psycopg|sqlalchemy|"
                      r"\bHTTP \d{3}\b|<HttpError|\bstatus code \d{3}\b)")


def is_raw(text: str) -> bool:
    return bool(text) and bool(RAW_TEXT.search(text))


def sanitize(text: str, where: str = "") -> str:
    """`text` when it is already written for people; else the polished message of the failure it describes (the raw
    text becomes an incident for the team)."""
    if not text or not is_raw(text):
        return text
    return capture(RuntimeError(text), where).message


STATUS_KEYS = ("error", "reason", "message", "note")


def sanitize_payload(payload, where: str = "", keys: tuple[str, ...] = STATUS_KEYS):
    """A step payload with every `error` (and nested repository steps' errors) made safe to show."""
    if isinstance(payload, dict):
        out = {}
        for key, value in payload.items():
            if key in keys and isinstance(value, str):
                out[key] = sanitize(value, where)
            elif isinstance(value, (dict, list)):
                out[key] = sanitize_payload(value, where, keys)
            else:
                out[key] = value
        return out
    if isinstance(payload, list):
        return [sanitize_payload(item, where, keys) for item in payload]
    return payload


# --- the guard: error columns people read are always safe -------------------------------------------------------

# Model → its columns shown in the app (plain text), and JSON columns whose nested `error` texts are shown.
SAFE_TEXT = {"MarketingCampaign": ("error",), "AvatarVideo": ("error",), "CodeIndex": ("error",), "ReleaseJob": ("error_detail",),
             "Repository": ("last_fetch_error",), "MarketingScanFailure": ("last_error",), "Prototype": ("error",),
             "Connection": ("last_error",), "Run": ("error",)}
# (column, keys): marketing content holds copy, so only its `error` texts are touched.
SAFE_JSON = {"MarketingCampaign": (("content", ("error",)),), "Run": (("steps", STATUS_KEYS), ("result", STATUS_KEYS))}


def install_guard() -> None:
    """Before every flush, rewrite raw error text in the columns above into the polished message (the raw text is
    logged and kept as an incident). Runs once at import of the models (app/models.py)."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from sqlalchemy.orm.attributes import flag_modified

    @event.listens_for(Session, "before_flush")
    def _safe_errors(session, _context, _instances):  # noqa: ANN001
        for obj in list(session.new) + list(session.dirty):
            name = type(obj).__name__
            for column in SAFE_TEXT.get(name, ()):
                value = getattr(obj, column, None)
                if isinstance(value, str) and is_raw(value):
                    if name == "Run":  # outside a run's own context too, the raw text stays with the run for the alert
                        found = classify(RuntimeError(value))
                        obj.diagnostics = [*(obj.diagnostics or []), {"where": f"run {column}", **asdict(found), "trace": ""}][-25:]
                    setattr(obj, column, sanitize(value, where=f"{name}.{column}"))
            for column, keys in SAFE_JSON.get(name, ()):
                value = getattr(obj, column, None)
                if isinstance(value, (dict, list)):
                    clean = sanitize_payload(value, where=f"{name}.{column}", keys=keys)
                    if clean != value:
                        setattr(obj, column, clean)
                        flag_modified(obj, column)
