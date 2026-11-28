"""HTTPS login for every git command, from a Bitbucket API token in the environment.

This is the fallback. A repository with a credential in Settings → Connections logs in with that
credential (`repos.git_auth`), and the token login is removed from those commands. Everything else,
such as a local-folder repository, the CLI or a repository without a credential, uses this token.
With `GIT_HTTPS_TOKEN` set, start-up adds git configuration through the environment
(`GIT_CONFIG_COUNT`/`KEY`/`VALUE`), which every git subprocess inherits, so nothing is written to disk:

* a credential helper that answers only for `https://<host>` with the username and token, and
* `url.insteadOf` rules that send `git@<host>:` and `ssh://git@<host>/` remotes over HTTPS, so an
  existing SSH checkout fetches with the token and the server needs no SSH client or key.

Bitbucket accepts the fixed username `x-bitbucket-api-token-auth` with API tokens, so only the
token is required. The token stays in the environment; it never appears in a remote URL or log.
"""

from __future__ import annotations

import logging
import os

from app.config import settings

log = logging.getLogger(__name__)

DEFAULT_USERNAME = "x-bitbucket-api-token-auth"
# The helper reads the credentials from the environment, so the token is not part of git config.
HELPER = "!f() { test \"$1\" = get && printf 'username=%s\\npassword=%s\\n' \"$GIT_HTTPS_USERNAME\" \"$GIT_HTTPS_TOKEN\"; }; f"


def git_https_env() -> dict[str, str]:
    """Environment variables that make git authenticate to the host with the token; {} when unset."""
    token = (settings.env_value("git_https_token") or "").strip()
    host = (settings.env_value("git_https_host") or "").strip().strip("/")
    if not token or not host:
        return {}
    username = (settings.env_value("git_https_username") or "").strip() or DEFAULT_USERNAME
    config = [
        (f"credential.https://{host}.helper", ""),  # drop any helper inherited for this host
        (f"credential.https://{host}.helper", HELPER),
        (f"url.https://{host}/.insteadOf", f"git@{host}:"),
        (f"url.https://{host}/.insteadOf", f"ssh://git@{host}/"),
    ]
    env = {
        "GIT_HTTPS_USERNAME": username,
        "GIT_HTTPS_TOKEN": token,
        "GIT_TERMINAL_PROMPT": "0",  # a bad token must fail, not wait for a password
        "GIT_CONFIG_COUNT": str(len(config)),
    }
    for index, (key, value) in enumerate(config):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def without_git_https(env: dict[str, str]) -> dict[str, str]:
    """`env` minus the token login, for a git command that logs in with the repository's own credential."""
    return {k: v for k, v in env.items()
            if not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_", "GIT_HTTPS_")) and k != "GIT_CONFIG_COUNT"}


def apply_git_https() -> bool:
    """Make every git subprocess of this process log in to the host with the token."""
    env = git_https_env()
    if not env:
        return False
    os.environ.update(env)
    log.info("git: HTTPS token login enabled for %s", settings.env_value("git_https_host"))
    return True
