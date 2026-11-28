"""One-line, secret-free descriptions of exceptions for messages people read.

Run steps, campaign and discovery errors are shown in the UI and stored in the database, so they must
say what went wrong without leaking credentials. The full traceback still goes to the log
(`log.exception`), which is where debugging detail belongs.
"""

from __future__ import annotations

import re

_URL_CREDENTIALS = re.compile(r"(https?://)[^/@\s]+@")
_SECRET_TOKENS = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}"          # OpenAI-style keys
    r"|ATATT[A-Za-z0-9_=-]{10,}"          # Atlassian / Bitbucket API tokens
    r"|AIza[0-9A-Za-z_-]{20,}"            # Google API keys
    r"|gh[pousr]_[A-Za-z0-9]{20,}"        # GitHub tokens
    r"|glpat-[A-Za-z0-9_-]{10,}"          # GitLab tokens
    r"|xox[abposr]-[A-Za-z0-9-]{10,}"     # Slack tokens
    r"|Bearer\s+[A-Za-z0-9._~+/=-]+)"
)
_SECRET_PARAMS = re.compile(r"(?i)\b((?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|password|token)=)[^&\s\"']+")


def error_detail(exc: BaseException | str, limit: int = 300) -> str:
    """The error's message on one line, credentials removed, at most `limit` characters."""
    text = " ".join(str(exc).split()) or (type(exc).__name__ if isinstance(exc, BaseException) else "")
    text = _URL_CREDENTIALS.sub(r"\1", text)
    text = _SECRET_TOKENS.sub("[redacted]", text)
    text = _SECRET_PARAMS.sub(r"\1[redacted]", text)
    return text[:limit]


def describe_error(exc: BaseException, limit: int = 300) -> str:
    """The polished message people see for an error (app/failures.py): what to fix for a setup problem, a short
    "tries again" for an outside service, an apology for our own errors. The raw error is logged and kept as an
    incident of the current run for the team (never shown)."""
    from app.failures import user_message

    return user_message(exc)[:max(limit, 120)]


def raw_error(exc: BaseException, limit: int = 300) -> str:
    """`TypeName: message`, redacted: for logs and the team's alerts only, never for people."""
    return f"{type(exc).__name__}: {error_detail(exc, limit)}"
