import os
import subprocess

import pytest

from app.services import git_https


def _git(env, *args, stdin=""):
    base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    base.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    return subprocess.run(["git", *args], input=stdin, capture_output=True, text=True, env={**base, **env})


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr("app.config.settings.git_https_token", "tok-123")
    monkeypatch.setattr("app.config.settings.git_https_host", "bitbucket.org")
    monkeypatch.setattr("app.config.settings.git_https_username", "")


def test_no_token_changes_nothing(monkeypatch):
    monkeypatch.setattr("app.config.settings.git_https_token", "")
    assert git_https.git_https_env() == {}
    assert git_https.apply_git_https() is False


def test_git_gets_the_token_only_for_the_bitbucket_host(token):
    env = git_https.git_https_env()
    filled = _git(env, "credential", "fill", stdin="protocol=https\nhost=bitbucket.org\npath=acme/web-app.git\n\n")
    assert filled.returncode == 0
    assert "username=x-bitbucket-api-token-auth" in filled.stdout and "password=tok-123" in filled.stdout

    other = _git(env, "credential", "fill", stdin="protocol=https\nhost=github.com\n\n")
    assert "tok-123" not in other.stdout  # another host never receives the token


def test_ssh_remotes_are_fetched_over_https(token):
    env = git_https.git_https_env()
    for remote in ("git@bitbucket.org:acme/web-app.git", "ssh://git@bitbucket.org/acme/web-app.git"):
        url = _git(env, "ls-remote", "--get-url", remote).stdout.strip()
        assert url == "https://bitbucket.org/acme/web-app.git"
    assert "tok-123" not in _git(env, "config", "--list").stdout  # the token is not stored in git config


def test_custom_username_is_used(token, monkeypatch):
    monkeypatch.setattr("app.config.settings.git_https_username", "dev_user")
    filled = _git(git_https.git_https_env(), "credential", "fill", stdin="protocol=https\nhost=bitbucket.org\n\n")
    assert "username=dev_user" in filled.stdout


def test_apply_exports_to_child_processes(token, monkeypatch):
    for key in list(os.environ):
        if key.startswith(("GIT_CONFIG_", "GIT_HTTPS_")):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_HTTPS_TOKEN", "")
    monkeypatch.setattr(os, "environ", os.environ.copy())  # restore the real environment after the test
    assert git_https.apply_git_https() is True
    assert os.environ["GIT_CONFIG_COUNT"] == "4" and os.environ["GIT_HTTPS_TOKEN"] == "tok-123"


def _plain_git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def test_fetch_uses_the_credential_url_and_falls_back_to_origin(tmp_path, monkeypatch):
    """With a repository login the fetch goes to its URL (into origin's refs); without one it fetches origin."""
    from contextlib import contextmanager
    from app.services import codebase

    remote, other, checkout = tmp_path / "remote.git", tmp_path / "other", tmp_path / "checkout"
    _plain_git(tmp_path, "init", "--bare", "-b", "main", str(remote))
    _plain_git(tmp_path, "clone", str(remote), str(other))
    _plain_git(other, "symbolic-ref", "HEAD", "refs/heads/main")
    (other / "a.txt").write_text("one\n"); _plain_git(other, "add", "."); _plain_git(other, "commit", "-m", "one")
    _plain_git(other, "push", "origin", "main")
    _plain_git(tmp_path, "clone", str(remote), str(checkout))
    _plain_git(checkout, "remote", "set-url", "origin", str(tmp_path / "unreachable.git"))  # stands in for a remote needing login
    (other / "a.txt").write_text("two\n"); _plain_git(other, "commit", "-am", "two"); _plain_git(other, "push", "origin", "main")
    newest = _plain_git(other, "rev-parse", "HEAD")

    @contextmanager
    def no_login(root):
        yield None
    monkeypatch.setattr(codebase, "_repository_login", no_login)
    assert codebase._fetch_origin(checkout, prune=True).returncode != 0  # plain `git fetch origin`

    @contextmanager
    def login(root):
        yield ({k: v for k, v in os.environ.items() if not k.startswith("GIT_CONFIG")}, str(remote))
    monkeypatch.setattr(codebase, "_repository_login", login)
    assert codebase._fetch_origin(checkout, "main").returncode == 0
    assert _plain_git(checkout, "rev-parse", "refs/remotes/origin/main") == newest
    assert codebase._fetch_origin(checkout, prune=True).returncode == 0


def _remote_and_checkout(tmp_path):
    remote, other, checkout = tmp_path / "remote.git", tmp_path / "other", tmp_path / "checkout"
    _plain_git(tmp_path, "init", "--bare", "-b", "main", str(remote))
    _plain_git(tmp_path, "clone", str(remote), str(other))
    _plain_git(other, "symbolic-ref", "HEAD", "refs/heads/main")
    (other / "a.txt").write_text("one\n"); _plain_git(other, "add", "."); _plain_git(other, "commit", "-m", "one")
    _plain_git(other, "push", "origin", "main")
    _plain_git(tmp_path, "clone", str(remote), str(checkout))
    return other, checkout


def _record_git(monkeypatch, codebase):
    seen, real = [], codebase._git
    def git(root, *args, **kwargs):
        seen.append(args[0] if args else "")
        return real(root, *args, **kwargs)
    monkeypatch.setattr(codebase, "_git", git)
    return seen


def test_pull_of_a_branch_missing_on_the_remote_fails_without_plain_git_pull(tmp_path, monkeypatch):
    from app.services import codebase
    _, checkout = _remote_and_checkout(tmp_path)
    _plain_git(checkout, "switch", "-c", "local-only")
    seen = _record_git(monkeypatch, codebase)
    result = codebase.pull_current_branch(checkout)
    assert result["ok"] is False and result["pulled"] is False and "local-only" in result["error"]
    assert "pull" not in seen  # every remote call goes through _fetch_origin


def test_pull_fetches_a_missing_remote_ref_then_fast_forwards(tmp_path, monkeypatch):
    from app.services import codebase
    other, checkout = _remote_and_checkout(tmp_path)
    (other / "a.txt").write_text("two\n"); _plain_git(other, "commit", "-am", "two"); _plain_git(other, "push", "origin", "main")
    newest = _plain_git(other, "rev-parse", "HEAD")
    _plain_git(checkout, "update-ref", "-d", "refs/remotes/origin/main")  # remote ref missing locally
    real, calls = codebase._fetch_origin, []
    def fetch(root, branch="", **kwargs):
        calls.append(branch)
        if len(calls) <= 2:  # the first two fetches return without updating refs
            return subprocess.CompletedProcess(args=["git", "fetch"], returncode=1 if len(calls) == 1 else 0, stdout="", stderr="")
        return real(root, branch, **kwargs)
    monkeypatch.setattr(codebase, "_fetch_origin", fetch)
    seen = _record_git(monkeypatch, codebase)
    result = codebase.pull_current_branch(checkout)
    assert calls == ["main", "", "main"]
    assert result["ok"] and result["pulled"] and "pull" not in seen
    assert _plain_git(checkout, "rev-parse", "HEAD") == newest


class _Response:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}
    def json(self):
        return self._body


@pytest.mark.parametrize("status, message, ok", [
    (403, "Your credentials lack one or more required privilege scopes.", True),  # accepted, no account scope
    (401, "Invalid credentials", False),
    (403, "Forbidden", False),
])
def test_bitbucket_token_without_account_scope_passes_the_connection_test(monkeypatch, status, message, ok):
    from app.connections import registry
    calls = []
    def get(url, **kwargs):
        calls.append((url, kwargs.get("headers"), kwargs.get("auth")))
        return _Response(status, {"error": {"message": message}})
    monkeypatch.setattr(registry, "get", get)
    result = registry.get_provider("bitbucket").test({"auth_type": "token", "access_token": "tok", "username": ""})
    assert result.ok is ok
    assert calls == [("https://api.bitbucket.org/2.0/user", {"Authorization": "Bearer tok"}, None)]
