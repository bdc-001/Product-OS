"""Platform settings plus a per-workspace view.

`Settings` reads the environment once per process. Platform fields (database, auth, storage,
worker) always come from there. Workspace fields (every integration credential and the product
profile) resolve from the active `WorkspaceContext`, which is built from that workspace's
connections. Outside a workspace (CLI, tests without a context) the environment value is used.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from pydantic import model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from app import context

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"


def _production_environment() -> bool:
    """`ENVIRONMENT=production` set in the process environment (Kubernetes ConfigMap, docker compose)."""
    return (os.environ.get("ENVIRONMENT") or "").strip().lower() in {"production", "prod"}  # same as is_production


def ignored_env_file() -> Path | None:
    """The repo-root `.env` that production ignores, when one exists (bootstrap logs a warning)."""
    return ENV_FILE if _production_environment() and ENV_FILE.is_file() else None


class AwsSecretSource(PydanticBaseSettingsSource):
    """SECRETS_SOURCE=aws: fills the settings named in AWS_SECRET_KEYS from one AWS Secrets Manager secret, like
    the operator's secret store. Priority: a non-empty real environment variable wins (an emergency override), then
    the AWS secret, then `.env` (development only). Values are read once per process and never logged."""

    def __init__(self, settings_cls, env_settings, other_sources):
        super().__init__(settings_cls)
        self._env = env_settings
        self._others = other_sources

    def get_field_value(self, field, field_name):  # required by the base class; __call__ does the work
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        env = self._env()
        seen: dict[str, Any] = {}
        for source in self._others:  # lowest priority first, so the environment wins
            seen.update(source())
        seen.update(env)
        for name in ("secrets_source", "aws_secret_id", "aws_secret_region", "aws_secret_keys", "aws_key", "aws_secret"):
            if seen.get(name) in (None, ""):
                seen[name] = self.settings_cls.model_fields[name].default  # the setting's own default
        if str(seen.get("secrets_source") or "").strip().lower() != "aws":
            return {}
        from app.aws_secrets import SecretUnavailable, parse_mapping, read_keys

        mapping = {name: key for name, key in parse_mapping(str(seen.get("aws_secret_keys") or "")).items()
                   if name in self.settings_cls.model_fields and not str(env.get(name) or "").strip()}
        if not mapping:
            return {}
        secret_id = str(seen.get("aws_secret_id") or "").strip()
        region = str(seen.get("aws_secret_region") or "us-east-1").strip()
        try:
            if not secret_id:
                raise SecretUnavailable("AWS_SECRET_ID is not set")
            values = read_keys(secret_id, region, set(mapping.values()),
                               access_key=str(seen.get("aws_key") or ""), secret_key=str(seen.get("aws_secret") or ""))
        except SecretUnavailable as exc:
            if _production_environment():
                raise RuntimeError(f"SECRETS_SOURCE=aws: {exc}") from None
            logging.getLogger(__name__).warning("SECRETS_SOURCE=aws: %s; those settings stay empty", exc)
            return {}
        missing = sorted(key for key in mapping.values() if not values.get(key))
        if missing:
            logging.getLogger(__name__).warning("SECRETS_SOURCE=aws: secret %r has no value for %s", secret_id, ", ".join(missing))
        return {name: values[key] for name, key in mapping.items() if values.get(key)}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # Production reads real environment variables only (ConfigMap and Secret, or docker compose). A `.env`
        # file left in or mounted into a container must never fill in settings such as tokens or DATABASE_URL.
        if _production_environment():
            return init_settings, AwsSecretSource(settings_cls, env_settings, (file_secret_settings,)), env_settings, file_secret_settings
        return (init_settings, AwsSecretSource(settings_cls, env_settings, (file_secret_settings, dotenv_settings)),
                env_settings, dotenv_settings, file_secret_settings)

    # Platform (environment only)
    app_name: str = "Loop"
    environment: str = "development"
    data_dir: str = str(ROOT / "data")
    database_url: str = ""
    app_encryption_key: str = ""
    auth_mode: str = "local"
    # AUTH_MODE=native (AC-4587): our own sign-in. Session tokens are signed with the first of these
    # comma-separated secrets ("<key id>:<secret>"); the others are still accepted, so a secret can be rotated.
    auth_token_secrets: str = ""
    # Cookies need https; set false only for a laptop served over http://localhost.
    auth_cookie_secure: bool = True
    # Bark (an email-sending HTTP service) sends the sign-up, invitation and password emails; empty = dev outbox file.
    bark_url: str = ""
    # Not set by hand on the servers: SECRETS_SOURCE=aws loads it from the shared secret (AWS_SECRET_KEYS).
    bark_api_key: str = ""
    bark_tenant: str = "productos"
    bark_service_name: str = "productos"
    bark_from_email: str = ""
    # authn (an OAuth gateway) proves Google and Microsoft sign-ins; empty = no SSO buttons.
    authn_base_url: str = ""
    # Email domains that sign in with Google or Microsoft only, never a password (comma-separated; empty = none).
    sso_only_domains: str = ""
    # Microsoft tenants whose emails we trust, each for its own domains: "<tenant id>=example.com|example.org,...".
    # Other Microsoft accounts join only through an invitation link (app/sso.py).
    microsoft_trusted_tenants: str = ""
    # Google Calendar (a personal Sales integration): the platform's OAuth client ("Web application" in Google Cloud),
    # with the redirect URI <PUBLIC_APP_URL>/api/connections/google_calendar/callback. Empty = not offered.
    # The secret is only sent to oauth2.googleapis.com; never logged, never returned by the API.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    # SECRETS_SOURCE=aws (AwsSecretSource): settings named in AWS_SECRET_KEYS ("<setting>=<secret key>,...") come
    # from the AWS Secrets Manager secret AWS_SECRET_ID, read with AWS_KEY / AWS_SECRET (or the host's IAM role).
    secrets_source: str = ""
    aws_secret_id: str = ""
    aws_secret_region: str = "us-east-1"
    aws_secret_keys: str = "bark_api_key=POST_CALL_INTERNAL_SECRET_KEY"
    aws_key: str = ""
    aws_secret: str = ""
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    public_app_url: str = "http://localhost:3000"
    local_workspace_slug: str = ""
    local_workspace_name: str = "My workspace"
    local_user_email: str = ""
    run_worker: str = "inline"
    worker_concurrency: int = 4
    run_scheduler: bool = True
    egress_ip_url: str = "https://api.ipify.org"
    remotion_dir: str = ""
    prototype_kit_dir: str = ""
    # The launch-film music library (services/film_music.py); empty = /srv/film-music when present, else backend/assets/film-music (in the repository).
    film_music_dir: str = ""
    # The films' b-roll library (services/broll_library.py); empty = /srv/film-broll when present, else backend/assets/film-broll (in the repository).
    film_broll_dir: str = ""
    # Launch films: the model audit of each scene's frames (on top of the code checks). Off: code checks only (default);
    # a deployment may switch it on as an extra step.
    film_model_audit: bool = True
    # Launch films are made by the /brag agent (services/brag_runner.py, Claude Agent SDK) with each workspace's own
    # Anthropic key. Isolation: "sandbox" (the agent's commands run in the OS sandbox: writes only in the run folder,
    # network only to the workspace's Anthropic host), "open" (no OS sandbox: only allowed with AUTH_MODE=local, a
    # laptop), or "" = sandbox, except open on a local laptop. Production runs each film in its own container too.
    brag_isolation: str = ""
    brag_max_budget_usd: float = 40.0   # per agent turn (a film is 2-4 turns), charged to the workspace's key
    brag_max_turns: int = 400           # tool calls per agent turn
    source_index_keep: int = 3
    # Failure alerts (services/alerts.py, docs/runbook.md section 12): a chat webhook, e.g. a Zoho Cliq channel
    # webhook-token URL. It contains the token, so it is a secret; empty turns alerts off.
    alert_webhook_url: str = ""
    alert_pipelines: str = "daily-sync,codebase,release-notes,feature-discovery,sheet-sync,market-watch,campaigns"
    alert_cooldown_minutes: int = 30
    max_cliq_chats: int = 40
    max_messages_per_chat: int = 80
    codebase_pull: bool = True
    marketing_parallel_formats: int = 6
    release_shots_enabled: bool = True
    release_shots_node: str = ""
    # Fallback git login over HTTPS (a Bitbucket API token with repository read). A repository with a
    # credential in Settings → Connections uses that instead. See app/services/git_https.py.
    git_https_host: str = "bitbucket.org"
    git_https_username: str = ""
    git_https_token: str = ""
    # Repositories the operator vouches for (URL prefixes, e.g. https://bitbucket.org/your-team/). With sign-in on, only
    # these may use GIT_HTTPS_TOKEN and have their frontend code run for release screenshots.
    trusted_repo_prefixes: str = ""
    # Short-lived session cache (auth_cache). Empty = no cache; every request reads the database.
    redis_url: str = ""
    # The internal (operator) workspace: the workspace with this address. Its members get the
    # internal console and support access to every workspace (app/internal.py).
    internal_workspace_slug: str = "internal"
    # A Postgres login that may only SELECT (secret columns revoked) for the internal DB console. Empty
    # turns the console off; it never falls back to DATABASE_URL.
    readonly_database_url: str = ""
    # Data retention (services/retention.py, daily). Days; 0 keeps the data forever. Business data
    # (features, campaigns, PRDs, notes, prototypes, documents, releases) and the audit log are never pruned.
    retention_runs_days: int = 90
    retention_llm_usage_days: int = 90
    retention_cliq_days: int = 90
    retention_jira_archived_days: int = 180
    retention_issue_changes_days: int = 180
    retention_signals_days: int = 365
    retention_pricing_days: int = 90
    retention_snapshots_keep: int = 5

    # Workspace (resolved from connections and the product profile)
    timezone: str = "UTC"
    standup_hour: int = 9
    standup_nudge_minute: int = 55

    jira_base_url: str = ""
    jira_projects: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    jira_allowed_projects: str = ""

    cliq_client_id: str = ""
    cliq_client_secret: str = ""
    cliq_refresh_token: str = ""
    cliq_access_token: str = ""
    cliq_api_domain: str = "https://cliq.zoho.in"
    cliq_accounts_url: str = "https://accounts.zoho.in"
    cliq_redirect_uri: str = ""
    cliq_pm_chat_id: str = ""
    cliq_pm_email: str = ""
    cliq_people_json: str = ""
    cliq_product_internal_chat_id: str = ""
    cliq_wallet_chat_id: str = ""

    # No AI keys or models here: each workspace brings its own (Settings → Connections → AI models).

    pm_display_name: str = ""
    pm_cliq_user_id: str = ""
    pm_cliq_mentions: str = ""
    cliq_profile_name: str = ""  # the member's Zoho profile name, detected when they connected Cliq
    project_keywords: str = "checkout,campaign,analytics,audit,agent"
    product_name: str = ""
    company_name: str = ""
    support_email: str = ""

    codebase_path: str = ""
    repository_id: int = 0
    repo_mode: str = "local"
    repo_default_branch: str = ""
    repo_release_pattern: str = "release/YYYY-MM-DD"
    repo_merge_format: str = "any"
    repo_path_scopes: str = ""
    repo_mainline_scopes: str = ""
    repo_ui_path: str = ""
    repo_remote_url: str = ""

    release_notes_email: str = ""
    briefing_email_to: str = ""  # a member's own briefing address (Settings → Your briefing)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    release_shots_ui_path: str = ""
    release_note_template_doc_id: str = ""

    gdrive_key_file: str = ""
    gdrive_key_json: str = ""
    gdrive_folder_id: str = ""
    gdrive_assets_folder_id: str = ""
    gdrive_domain: str = ""
    marketing_drive_root: str = ""
    marketing_sheet_id: str = ""
    marketing_sheet_tab: str = ""
    cartesia_api_key: str = ""
    # Voice and avatar models are each workspace's choice too (their connections); never a default in code.
    cartesia_model: str = ""
    cartesia_avatar_model: str = ""
    heygen_api_key: str = ""
    # Sales connections (docs/sales-plan.md): HubSpot private-app token and Fireflies API key.
    hubspot_access_token: str = ""
    fireflies_api_key: str = ""
    # The workspace's own Google sign-in app (Gmail; services/google_app.py): its OAuth client, set by an admin.
    google_app_client_id: str = ""
    google_app_client_secret: str = ""
    fireflies_plan: str = ""
    # WhatsApp team reminders (Meta Cloud API, services/sales_reminders.py): the workspace's own sender.
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_template: str = ""
    whatsapp_template_language: str = ""
    whatsapp_api_version: str = "v21.0"       # the member's Fireflies plan: sets their daily request budget (services/sales_limits.py)
    heygen_base_url: str = "https://api.heygen.com"
    heygen_default_engine: str = ""
    elevenlabs_api_key: str = ""
    elevenlabs_model: str = ""
    # Stock video for launch-film b-roll (each workspace's own keys; services/film_broll.py).
    pexels_api_key: str = ""
    pixabay_api_key: str = ""
    avatar_cartesia_locale: str = ""
    avatar_cartesia_accent: str = ""
    prototype_kit: str = "starter"

    @model_validator(mode="after")
    def _derive(self) -> "Settings":
        if not self.database_url:
            self.database_url = f"sqlite:///{Path(self.data_dir) / 'platform.db'}"
        self.database_url = normalize_database_url(self.database_url)
        return self


def normalize_database_url(url: str) -> str:
    text = (url or "").strip()
    if text.startswith("postgres://"):
        text = "postgresql://" + text[len("postgres://"):]
    if text.startswith("postgresql://"):
        text = "postgresql+psycopg://" + text[len("postgresql://"):]
    return text


PLATFORM_FIELDS = frozenset(
    {
        "app_name",
        "environment",
        "data_dir",
        "database_url",
        "app_encryption_key",
        "auth_mode",
        "auth_token_secrets",
        "auth_cookie_secure",
        "bark_url",
        "bark_api_key",
        "bark_tenant",
        "bark_service_name",
        "bark_from_email",
        "authn_base_url",
        "sso_only_domains",
        "microsoft_trusted_tenants",
        "google_oauth_client_id",
        "google_oauth_client_secret",
        "secrets_source",
        "aws_secret_id",
        "aws_secret_region",
        "aws_secret_keys",
        "aws_key",
        "aws_secret",
        "allowed_origins",
        "public_app_url",
        "local_workspace_slug",
        "local_workspace_name",
        "local_user_email",
        "run_worker",
        "worker_concurrency",
        "run_scheduler",
        "egress_ip_url",
        "remotion_dir",
        "prototype_kit_dir",
        "film_music_dir",
        "film_broll_dir",
        "film_model_audit",
        "brag_isolation",
        "brag_max_budget_usd",
        "brag_max_turns",
        "source_index_keep",
        "max_cliq_chats",
        "max_messages_per_chat",
        "codebase_pull",
        "marketing_parallel_formats",
        "release_shots_enabled",
        "release_shots_node",
        "git_https_host",
        "git_https_username",
        "git_https_token",
        "trusted_repo_prefixes",
        "redis_url",
        "internal_workspace_slug",
        "readonly_database_url",
        "retention_runs_days",
        "retention_llm_usage_days",
        "retention_cliq_days",
        "retention_jira_archived_days",
        "retention_issue_changes_days",
        "retention_signals_days",
        "retention_pricing_days",
        "retention_snapshots_keep",
        "alert_webhook_url",
        "alert_pipelines",
        "alert_cooldown_minutes",
    }
)
WORKSPACE_FIELDS = frozenset(name for name in Settings.model_fields if name not in PLATFORM_FIELDS)
_DEFAULTS: dict[str, Any] = {name: field.default for name, field in Settings.model_fields.items()}


def field_default(name: str) -> Any:
    return _DEFAULTS.get(name)


class SettingsProxy:
    """`settings.x` reads the workspace value inside a workspace and the env value outside."""

    __slots__ = ("_base",)

    def __init__(self, base: Settings) -> None:
        object.__setattr__(self, "_base", base)

    def __getattr__(self, name: str) -> Any:
        if name in WORKSPACE_FIELDS:
            ctx = context.current()
            if ctx is not None:
                if name in ctx.values:
                    return ctx.values[name]
                return _DEFAULTS.get(name)
        found, value = _console_value(name)
        if found:
            return value
        return getattr(object.__getattribute__(self, "_base"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in WORKSPACE_FIELDS:
            ctx = context.current()
            if ctx is not None:
                ctx.values[name] = value
                return
        setattr(object.__getattribute__(self, "_base"), name, value)

    def __delattr__(self, name: str) -> None:
        ctx = context.current()
        if name in WORKSPACE_FIELDS and ctx is not None:
            ctx.values.pop(name, None)
            return
        delattr(object.__getattribute__(self, "_base"), name)

    @property
    def base(self) -> Settings:
        return object.__getattribute__(self, "_base")

    def env_value(self, name: str) -> Any:
        """The server-level value: the internal console's (app/platform_config.py) for the keys it manages, else the
        environment's."""
        found, value = _console_value(name)
        if found:
            return value
        return getattr(object.__getattribute__(self, "_base"), name)

    @property
    def is_production(self) -> bool:
        return (self.env_value("environment") or "").strip().lower() in {"production", "prod"}

    @property
    def origins(self) -> list[str]:
        return [item.strip().rstrip("/") for item in (self.env_value("allowed_origins") or "").split(",") if item.strip()]


CONSOLE_KEYS: frozenset[str] = frozenset()  # filled on first use from app.platform_config.REGISTRY


def _console_value(name: str) -> tuple[bool, Any]:
    """Internal-console values for the registry's keys (server settings changed without a deploy)."""
    global CONSOLE_KEYS
    if not CONSOLE_KEYS:
        from app.platform_config import REGISTRY

        CONSOLE_KEYS = frozenset(REGISTRY)
    if name not in CONSOLE_KEYS:
        return False, None
    from app.platform_config import override

    return override(name)


settings = SettingsProxy(Settings())


def data_root() -> Path:
    return Path(settings.env_value("data_dir")).expanduser()


PLACEHOLDERS = {
    "",
    "changeme",
    "change-me",
    "your-key",
    "your_key",
    "xxx",
    "todo",
    "replace-me",
    "placeholder",
    "sk-xxx",
    "x" * 8,
}


def _is_placeholder(value: str) -> bool:
    text = (value or "").strip()
    if not text:
        return True
    lowered = text.lower()
    if lowered in PLACEHOLDERS:
        return True
    if lowered.startswith("your-") or lowered.startswith("<") or lowered.endswith(">"):
        return True
    if "example" in lowered or "placeholder" in lowered:
        return True
    return False


def platform_problems() -> list[str]:
    """Hosting configuration that must be fixed before a production boot. Integrations are optional."""
    problems: list[str] = []
    if settings.is_production:
        if _is_placeholder(settings.env_value("app_encryption_key")):
            problems.append("APP_ENCRYPTION_KEY")
        mode = (settings.env_value("auth_mode") or "").strip().lower()
        if mode == "native":
            if _is_placeholder(settings.env_value("auth_token_secrets")):
                problems.append("AUTH_TOKEN_SECRETS")  # signs every session token
            if not settings.env_value("auth_cookie_secure"):
                problems.append("AUTH_COOKIE_SECURE=true")
            if not (settings.env_value("redis_url") or "").strip():
                problems.append("REDIS_URL")  # sign-in limits and the account lock fail closed without it
        else:
            problems.append("AUTH_MODE=native")
        if settings.env_value("database_url").startswith("sqlite"):
            problems.append("DATABASE_URL (Postgres)")
    return problems


def validate_startup() -> None:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    problems = platform_problems()
    if problems:
        raise RuntimeError("Product OS cannot start in production until these are set: " + ", ".join(problems))
