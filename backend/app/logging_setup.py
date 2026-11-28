"""Console logging for the API, the worker and the CLI.

`jobs.RunLogHandler` sits on the root logger to copy records into each run's log. Once the root
logger has any handler, Python stops using its last-resort stderr output, so app warnings and
tracebacks (for example a failed campaign) reached neither the console nor `docker logs`.
`configure_logging()` adds one stderr handler to the root logger. Uvicorn keeps its own handlers
and its loggers do not propagate, so nothing is printed twice. Level: `LOG_LEVEL` (default INFO).
"""

from __future__ import annotations

import logging
import os
import re
import sys

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
# One line per outbound HTTP request is useful in a run's log but drowns the console.
QUIET = {"httpx": logging.WARNING, "httpcore": logging.WARNING}


class _QuietNoisyLoggers(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        for name, minimum in QUIET.items():
            if record.name == name or record.name.startswith(name + "."):
                return record.levelno >= minimum
        return True


# One-time links (invitation, reset, sign-up) carry their secret in the URL. Uvicorn's access log prints the
# path of every request, so the secret part is replaced before the line is written.
_LINK_SECRETS = re.compile(r"(/api/auth/invitations/)[^/?#\s\"]+|([?&](?:token|code)=)[^&#\s\"]+")


def redact_url(text: str) -> str:
    return _LINK_SECRETS.sub(lambda m: (m.group(1) or m.group(2)) + "[redacted]", text)


class _RedactLinkSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args:
            record.args = tuple(redact_url(a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = redact_url(record.msg)
        return True


def _level(value: str | int | None) -> int:
    if isinstance(value, int):
        return value
    resolved = logging.getLevelName(str(value or os.getenv("LOG_LEVEL") or "INFO").strip().upper())
    return resolved if isinstance(resolved, int) else logging.INFO


def configure_logging(level: str | int | None = None) -> logging.Handler:
    """Send app log records (with tracebacks) to stderr. Safe to call more than once."""
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _RedactLinkSecrets) for f in access.filters):
        access.addFilter(_RedactLinkSecrets())
    root = logging.getLogger()
    for handler in root.handlers:
        if getattr(handler, "_console", False):
            return handler
    handler = logging.StreamHandler(sys.stderr)
    handler._console = True  # type: ignore[attr-defined]
    handler.setLevel(_level(level))
    handler.setFormatter(logging.Formatter(FORMAT))
    handler.addFilter(_QuietNoisyLoggers())
    root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > handler.level:
        root.setLevel(handler.level)
    return handler
