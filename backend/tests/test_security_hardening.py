"""Regression tests for the security review: injection, SSRF, credential redirection, rendering."""

import subprocess
import uuid

import pytest

from app import context
from app.clients import http
from app.connections import store
from app.database import SessionLocal
from app.services import codebase, repos
from app.workspaces import create_workspace


# Repository URLs, branches and folders


@pytest.mark.parametrize("url", [
    "https://bitbucket.org/acme/web-app.git",
    "ssh://git@bitbucket.org/acme/web-app.git",
    "git@bitbucket.org:acme/web-app.git",
])
def test_remote_urls_that_git_may_use(url):
    assert repos.check_remote_url(url) == url


@pytest.mark.parametrize("url", [
    "--upload-pack=touch /tmp/pwned;",          # read as a git option
    "file:///srv/data/workspaces/other/repos/1/mirror.git",
    "/srv/any/repo",
    "ext::sh -c touch% /tmp/pwned",
    "http://bitbucket.org/acme/x.git",         # credentials would travel in clear text
    "https://bitbucket.org/acme/x.git\n--upload-pack=x",
    "git@-oProxyCommand=x:repo",
])
def test_remote_urls_that_are_refused(url):
    with pytest.raises(ValueError):
        repos.check_remote_url(url)


@pytest.mark.parametrize("name", ["main", "release/2026-10-14", "feature/AC-123_retry"])
def test_branch_names_accepted(name):
    assert repos.check_branch(name) == name


@pytest.mark.parametrize("name", ["-x", "HEAD:secrets/prod.env", "main^", "a..b", "a b", "x.lock", "@{-1}"])
def test_branch_names_refused(name):
    with pytest.raises(ValueError):
        repos.check_branch(name)


@pytest.mark.parametrize("path", ["../..", "/etc", "static/../../x", "~/x"])
def test_ui_folder_must_stay_inside_the_repository(path):
    with pytest.raises(ValueError):
        repos.check_ui_path(path)
    assert repos.check_ui_path("outreach/static/") == "outreach/static"


def test_credentials_only_go_to_their_own_host():
    assert repos.remote_host("git@bitbucket.org:acme/x.git") == "bitbucket.org"
    assert repos.remote_host("https://x-token-auth@bitbucket.org/acme/x.git") == "bitbucket.org"
    assert repos.credential_host("bitbucket", {}) == "bitbucket.org"
    assert repos.credential_host("gitlab", {"base_url": "https://git.acme.dev"}) == "git.acme.dev"


def test_branch_refs_must_be_commits_not_files(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "secret.txt").write_text("x")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "x"], check=True)
    for bad in ("HEAD:secret.txt", "--all", "HEAD^{tree}"):
        with pytest.raises(RuntimeError):
            codebase.resolve_branch_ref(tmp_path, bad)
    assert codebase.resolve_branch_ref(tmp_path, "HEAD")[1] == "HEAD"


# Connection URLs


def test_connection_urls_must_be_http_and_provider_hosts():
    assert store.check_url_field("jira", "base_url", "https://acme.atlassian.net/") == "https://acme.atlassian.net"
    assert store.check_url_field("cliq", "accounts_url", "https://accounts.zoho.com") == "https://accounts.zoho.com"
    for provider, key, value in [
        ("cliq", "accounts_url", "javascript:fetch('//evil')//"),
        ("cliq", "accounts_url", "https://evil.example"),
        ("cliq", "accounts_url", "https://accounts.zoho.in.evil.example"),
        ("heygen", "base_url", "http://169.254.169.254"),
        ("jira", "base_url", "file:///etc/passwd"),
        ("jira", "base_url", "https://user:pw@acme.atlassian.net"),
    ]:
        with pytest.raises(ValueError):
            store.check_url_field(provider, key, value)


def test_changing_a_site_url_drops_the_stored_token():
    db = SessionLocal()
    try:
        ws = create_workspace(db, f"Sec {uuid.uuid4().hex[:6]}")
        with context.use(context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, role="owner", user_id=1)):
            store.save_connection(db, "jira", {"base_url": "https://acme.atlassian.net", "email": "a@b.com", "api_token": "token-1234567"})
            store.save_connection(db, "jira", {"email": "c@d.com"})          # same site: token kept
            assert store.connection_values(db, store.get_connection(db, "jira"))["api_token"] == "token-1234567"
            row = store.save_connection(db, "jira", {"base_url": "https://evil.example"})
            assert "api_token" not in store.connection_values(db, row)
            row = store.save_connection(db, "jira", {"base_url": "https://new.atlassian.net", "api_token": "token-new-99"})
            assert store.connection_values(db, row)["api_token"] == "token-new-99"  # entered with the new site
    finally:
        db.close()


# Server-side fetches


@pytest.mark.parametrize("url", [
    "http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:8000/api", "http://localhost/",
    "http://10.1.2.3/", "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://2130706433/",
    "file:///etc/passwd", "gopher://example.com/", "http://user:pw@example.com/",
])
def test_internal_and_non_http_urls_are_never_fetched(url):
    with pytest.raises(http.UnsafeURL):
        http.check_public_url(url)


def test_redirects_to_internal_hosts_are_refused(monkeypatch):
    calls = []

    class FakeResponse:
        is_redirect = True
        headers = {"location": "http://169.254.169.254/latest/meta-data/"}
        status_code = 302

        def close(self):
            pass

    monkeypatch.setattr(http, "_public_address", lambda host, port: calls.append(host) or ("93.184.215.14" if host == "example.com" else (_ for _ in ()).throw(http.UnsafeURL("private"))))
    monkeypatch.setattr(http.httpx.Client, "send", lambda self, request, stream=False: FakeResponse())
    with pytest.raises(http.UnsafeURL):
        with http.open_public("https://example.com/feed"):
            pass
    assert calls == ["example.com", "169.254.169.254"]


# Model-written HTML rendered to PDF


def test_artifact_pdf_render_cannot_reach_the_network_or_run_scripts(tmp_path):
    pytest.importorskip("playwright")
    import fitz
    from app.services.artifact_pdf import html_to_pdf

    html = (
        "<html><body><div class='page' style='width:794px;height:1123px'>"
        "<p id=t>static text</p>"
        "<script>document.getElementById('t').textContent='SCRIPT RAN'</script>"
        "<img src='http://127.0.0.1:9/x' onerror=\"document.body.append('ONERROR RAN')\">"
        "<iframe src='file:///etc/hostname' style='width:600px;height:200px'></iframe>"
        "</div></body></html>"
    )
    try:
        pdf = html_to_pdf(html, tmp_path / "x.pdf")
    except Exception as exc:  # no Chromium on this machine
        pytest.skip(f"Chromium unavailable: {exc}")
    with fitz.open(pdf) as doc:
        text = "".join(page.get_text() for page in doc)
    hostname = open("/etc/hostname").read().strip()
    assert "static text" in text
    assert "SCRIPT RAN" not in text and "ONERROR RAN" not in text
    assert not hostname or hostname not in text
