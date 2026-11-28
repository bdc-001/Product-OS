import json
import uuid

import pytest

from app import context
from app.clients.jira import JiraClient
from app.clients.llm import LLMClient, model_for
from app.config import ROOT, settings
from app.connections import crypto, store
from app.connections.registry import get_provider
from app.database import SessionLocal
from app.workspaces import create_workspace, in_workspace


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _workspace(db, **profile):
    ws = create_workspace(db, f"Settings {uuid.uuid4().hex[:6]}", profile=profile or None)
    # Acting for user 1: Jira, Cliq and SMTP are personal connections.
    return ws, context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, role="owner", user_id=1)


def _mtime(path):
    return path.stat().st_mtime_ns if path.exists() else None


def test_jira_connection_masks_token_and_reaches_settings(db):
    ws, ctx = _workspace(db)
    with context.use(ctx):
        row = store.save_connection(db, "jira", {
            "base_url": "https://acme.atlassian.net/",
            "email": "pm@acme.com",
            "projects": "AC",
            "api_token": "super-secret-token-12345",
        })
        public = store.public_view(db, row, get_provider("jira"))
    dumped = json.dumps(public)
    assert "super-secret-token-12345" not in dumped
    assert public["secrets"]["api_token"]["set"] is True
    assert public["config"] == {"base_url": "https://acme.atlassian.net", "email": "pm@acme.com", "projects": "AC"}
    assert "super-secret-token-12345" not in row.secrets
    with in_workspace(db, ws.id, user_id=1):
        assert settings.jira_api_token == "super-secret-token-12345"
        assert settings.jira_base_url == "https://acme.atlassian.net"
        assert JiraClient().configured


def test_blank_or_masked_secret_keeps_token_and_clear_removes_it(db):
    ws, ctx = _workspace(db)
    with context.use(ctx):
        store.save_connection(db, "jira", {"api_token": "keep-me-token-9999", "email": "a@b.com", "base_url": "https://x.atlassian.net"})
        for blank in ("", "********", None):
            store.save_connection(db, "jira", {"api_token": blank, "email": "a@b.com"})
            assert store.connection_values(db, store.get_connection(db, "jira"))["api_token"] == "keep-me-token-9999"
        row = store.save_connection(db, "jira", {}, clear=["api_token"])
        assert "api_token" not in store.connection_values(db, row)
        assert row.status == "incomplete"
    with in_workspace(db, ws.id, user_id=1):
        assert settings.jira_api_token == ""
        assert not JiraClient().configured


def test_prototype_route_uses_mapped_provider(db):
    ws, ctx = _workspace(db)
    with context.use(ctx):
        row = store.save_connection(db, "llm", {
            "providers": [
                {"id": "openai", "label": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1", "api_key": "sk-live-openai"},
                {"id": "studio", "label": "Studio", "protocol": "openai", "base_url": "https://studio.example/v1", "api_key": "sk-proto-key"},
            ],
            "routes": {
                "default": {"provider": "openai", "model": "gpt-4o"},
                "prototype": {"provider": "studio", "model": "gpt-4o-mini"},
                "copilot": {"provider": "openai", "model": "gpt-5.6-luna"},
            },
        })
        public = store.public_view(db, row, get_provider("llm"))
    assert "sk-proto-key" not in json.dumps(public) and "sk-live-openai" not in json.dumps(public)
    assert public["config"]["routes"]["prototype"]["provider"] == "studio"
    with in_workspace(db, ws.id, user_id=1):
        assert model_for("prototype") == "gpt-4o-mini"
        client = LLMClient(surface="prototype")
        assert (client.model, client.api_key, client.base_url) == ("gpt-4o-mini", "sk-proto-key", "https://studio.example/v1")
        assert LLMClient(surface="copilot").api_key == "sk-live-openai"


def test_briefing_identity_is_the_members_never_the_env_or_workspace(db, monkeypatch):
    from app.models import User
    from app.services.profile import load_profile
    from app.workspaces import save_profile

    monkeypatch.setattr(settings._base, "pm_display_name", "Arsalaan")
    monkeypatch.setattr(settings._base, "pm_cliq_user_id", "10000000001")
    ws, ctx = _workspace(db)
    with context.use(ctx):
        save_profile(db, {"pm_display_name": "Workspace Admin", "pm_cliq_user_id": "999"})  # old fields: ignored
    with context.system():
        user = db.get(User, 1)
    with in_workspace(db, ws.id, user_id=1):
        loaded = load_profile()
    assert loaded["pm_display_name"] == (user.name or user.email.split("@")[0])  # the member's sign-in name
    assert loaded["pm_cliq_user_id"] == ""  # until they connect their own Cliq
    assert "10000000001" not in loaded["pm_cliq_mentions"] and "999" not in loaded["pm_cliq_mentions"]


def test_the_name_comes_from_cliq_then_sign_in_then_email():
    from app.models import User
    from app.workspaces import display_name

    assert display_name("Alex Morgan", User(name="Alex M", email="a@x.com")) == "Alex Morgan"
    assert display_name("", User(name="Alex M", email="a@x.com")) == "Alex M"
    assert display_name(None, User(name="", email="alexmorgan581@gmail.com")) == "alexmorgan581"


def test_connecting_cliq_detects_the_members_cliq_id_and_name(db):
    ws, ctx = _workspace(db)
    with context.use(ctx):
        row = store.save_connection(db, "cliq", {"client_id": "c", "client_secret": "s", "access_token": "a"})
        row.config = {**(row.config or {}), "_verified": {"cliq_user_id": "60012345", "cliq_name": "Alex Morgan", "cliq_email": "alex@x.com"}}
        db.commit()
        store.bump_version(db)
        db.commit()
    with in_workspace(db, ws.id, user_id=1):
        assert (settings.pm_cliq_user_id, settings.pm_display_name, settings.cliq_pm_email) == ("60012345", "Alex Morgan", "alex@x.com")
    with in_workspace(db, ws.id, user_id=2):
        assert settings.pm_cliq_user_id == ""  # another member: not theirs


def test_refreshed_cliq_tokens_go_to_the_connection_not_files(db):
    from app.services.workspace import store_cliq_tokens

    env_file = ROOT / ".env"
    token_file = ROOT / "data" / "cliq_token.json"
    before = (_mtime(env_file), _mtime(token_file))
    ws, ctx = _workspace(db)
    with context.use(ctx):
        store.save_connection(db, "cliq", {"client_id": "client-1", "client_secret": "secret-1", "refresh_token": "refresh-1"})
    with in_workspace(db, ws.id, user_id=1):
        store_cliq_tokens("access-2", "refresh-2")
        assert settings.cliq_access_token == "access-2"
    with context.use(ctx):
        values = store.connection_values(db, store.get_connection(db, "cliq"))
    assert (values["access_token"], values["refresh_token"], values["client_secret"]) == ("access-2", "refresh-2", "secret-1")
    with in_workspace(db, ws.id, user_id=1):
        assert settings.cliq_refresh_token == "refresh-2"
    assert (_mtime(env_file), _mtime(token_file)) == before


def test_secrets_are_encrypted_per_workspace(db):
    first, first_ctx = _workspace(db)
    second, second_ctx = _workspace(db)
    with context.use(first_ctx):
        row_a = store.save_connection(db, "smtp", {"host": "smtp.a.test", "password": "smtp-secret-aaaa"})
        cartesia = store.save_connection(db, "cartesia", {"api_key": "cartesia-secret-cccc"})
    with context.use(second_ctx):
        row_b = store.save_connection(db, "smtp", {"host": "smtp.b.test", "password": "smtp-secret-bbbb"})
    for row, plain in ((row_a, "smtp-secret-aaaa"), (row_b, "smtp-secret-bbbb"), (cartesia, "cartesia-secret-cccc")):
        assert row.secrets and plain not in row.secrets
    assert first.data_key != second.data_key
    assert crypto.decrypt_json(first.data_key, row_a.secrets)["password"] == "smtp-secret-aaaa"
    assert crypto.decrypt_json(second.data_key, row_a.secrets) == {}
    with in_workspace(db, first.id, user_id=1):
        assert (settings.smtp_host, settings.smtp_password, settings.cartesia_api_key) == ("smtp.a.test", "smtp-secret-aaaa", "cartesia-secret-cccc")
    with in_workspace(db, second.id, user_id=1):
        assert (settings.smtp_host, settings.smtp_password, settings.cartesia_api_key) == ("smtp.b.test", "smtp-secret-bbbb", "")


def test_a_key_typed_after_remove_is_kept(db):
    """Settings: the remove icon, then a new key pasted and saved. The new key wins; remove alone still clears."""
    _ws, ctx = _workspace(db)
    with context.use(ctx):
        store.save_connection(db, "elevenlabs", {"api_key": "old-key-1111", "model": "m"})
        row = store.save_connection(db, "elevenlabs", {"api_key": "new-key-2222"}, clear=["api_key"])
        assert store.connection_values(db, row)["api_key"] == "new-key-2222"
        row = store.save_connection(db, "elevenlabs", {}, clear=["api_key"])
        assert "api_key" not in store.connection_values(db, row)


def test_repository_mainline_paths_reach_discovery_settings(db):
    """Assistant's paths are set next to Outreach's on the repository, not in .env."""
    from app.services import repos

    ws, ctx = _workspace(db)
    with context.use(ctx):
        repo = repos.save_repository(db, {"name": "web-app", "remote_url": "https://bitbucket.org/acme/web-app.git",
                                          "path_scopes": "outreach", "mainline_path_scopes": "assistant, /other/ ,"})
        assert repo.mainline_path_scopes == ["assistant/", "other/"]
        assert repos.repository_out(repo)["mainline_path_scopes"] == ["assistant/", "other/"]
    with in_workspace(db, ws.id, user_id=1):
        assert repos.path_scopes() == ["outreach/"]
        assert repos.mainline_scopes() == ["assistant/", "other/"]
    with context.use(ctx):
        repos.save_repository(db, {"mainline_path_scopes": ""}, repo)
    with in_workspace(db, ws.id, user_id=1):
        assert repos.mainline_scopes() == []  # empty turns the default-branch scan off


def _bitbucket_repository(db, ctx, *, token="ui-token-777", mode="managed"):
    from app.services import repos

    with context.use(ctx):
        conn = store.save_connection(db, "bitbucket", {"auth_type": "token", "access_token": token}) if token else None
        data = {"name": "web-app", "remote_url": "https://bitbucket.org/acme/web-app.git", "mode": mode,
                "connection_id": conn.id if conn else None}
        if mode == "local":
            data["local_path"] = "/srv/web-app"
        return repos.save_repository(db, data)


def test_repository_credential_wins_over_env_token(db, monkeypatch):
    """A token in Settings → Connections is used, and GIT_HTTPS_TOKEN is switched off for that command."""
    from app.services import repos
    from app.services.git_https import git_https_env

    monkeypatch.setattr("app.config.settings.git_https_token", "env-token-111")
    for key, value in git_https_env().items():
        monkeypatch.setenv(key, value)
    ws, ctx = _workspace(db)
    repo = _bitbucket_repository(db, ctx)
    with in_workspace(db, ws.id, user_id=1):
        with repos.git_auth(db, repo) as (env, url):
            assert env["GIT_AUTH_TOKEN"] == "ui-token-777" and env["GIT_ASKPASS"]
            assert "GIT_CONFIG_COUNT" not in env and "env-token-111" not in env.values()
            assert url.startswith("https://x-token-auth@bitbucket.org/")

    ws2, ctx2 = _workspace(db)
    bare = _bitbucket_repository(db, ctx2, token="")
    with in_workspace(db, ws2.id):
        with repos.git_auth(db, bare) as (env, url):
            assert env["GIT_HTTPS_TOKEN"] == "env-token-111" and env["GIT_CONFIG_COUNT"]  # fallback stays on


def test_fetch_login_applies_only_to_the_repository_checkout_with_a_credential(db):
    from app.services import codebase, repos

    ws, ctx = _workspace(db)
    repo = _bitbucket_repository(db, ctx)
    with in_workspace(db, ws.id, user_id=1):
        checkout = repos.product_checkout_path(repo)  # lives under the active workspace's data folder
        with codebase._repository_login(checkout) as login:
            env, url = login
            assert env["GIT_AUTH_TOKEN"] == "ui-token-777" and "bitbucket.org" in url
        with codebase._repository_login(checkout.parent / "elsewhere") as login:
            assert login is None  # another folder never gets this repository's credential

    ws2, ctx2 = _workspace(db)
    plain = _bitbucket_repository(db, ctx2, token="")
    with in_workspace(db, ws2.id):
        with codebase._repository_login(repos.product_checkout_path(plain)) as login:
            # No credential: still through git_auth, which decides whether the GIT_HTTPS_TOKEN fallback applies.
            env, url = login
            assert "GIT_AUTH_TOKEN" not in env and "bitbucket.org" in url

    ws3, ctx3 = _workspace(db)
    local = _bitbucket_repository(db, ctx3, mode="local")
    with in_workspace(db, ws3.id):
        with codebase._repository_login(repos.product_checkout_path(local)) as login:
            assert login is None  # a local folder keeps the machine's own git setup


def test_the_profile_api_offers_no_competitor_packs(db):
    """AC-4640: packs are gone. The old key is ignored, and the market is saved only by Settings → Market watch."""
    from app.api.routers.workspace_admin import ProfilePatch, get_workspace, patch_workspace
    from app.auth import Principal

    ws, ctx = _workspace(db)
    owner = Principal(user_id=0, email="owner@x", name="Owner", workspace_id=ws.id, workspace_slug=ws.slug, role="owner")
    with context.use(ctx):
        assert "competitor_packs" not in get_workspace(owner, db)
        saved = patch_workspace(ProfilePatch(profile={"competitor_pack": "sense", "market_watch": {"news_region": "../x"}}), owner, db)
        assert "competitor_pack" not in saved["profile"] and "market_watch" not in saved["profile"]  # its settings are columns


def test_google_links_are_saved_as_ids(db):
    """AC-4627: a pasted Drive folder or Sheet link is kept as its id, so the uploads and the Sheet sync can use it."""
    ws, ctx = _workspace(db)
    with context.use(ctx):
        row = store.save_connection(db, "google", {
            "drive_root": "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp?usp=sharing",
            "sheet_id": " https://docs.google.com/spreadsheets/d/1XyZ_abcdefghijkl-123/edit#gid=0 ",
            "folder_id": "0AFxyzSharedDriveId12",
        })
        assert row.config["drive_root"] == "1AbCdEfGhIjKlMnOp"
        assert row.config["sheet_id"] == "1XyZ_abcdefghijkl-123"
        assert row.config["folder_id"] == "0AFxyzSharedDriveId12"
