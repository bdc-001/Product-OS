from datetime import datetime

from sqlalchemy import JSON as _JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, false, text, true
from sqlalchemy import event, inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.tenancy import UserScoped, WorkspaceScoped

# JSONB on Postgres (indexable, compact; key order is not kept), plain JSON on SQLite.
JSON = _JSON().with_variant(JSONB(), "postgresql")


# Platform tables (not workspace-scoped)


class User(Base):
    __tablename__ = "users"
    # One user per address (case-insensitive; migration 0023). Empty emails are left out.
    __table_args__ = (Index("uq_users_email_lower", text("lower(email)"), unique=True,
                            sqlite_where=text("email <> ''"), postgresql_where=text("email <> ''")),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), default="", index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    avatar_url: Mapped[str] = mapped_column(String(1024), default="")
    # AUTH_MODE=native (AC-4587): argon2id hash ("" = no password; SSO only), when the email was confirmed,
    # and how the person signs in ("password", "sso" or "both").
    password_hash: Mapped[str] = mapped_column(Text, default="", server_default="")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auth_method: Mapped[str] = mapped_column(String(16), default="", server_default="")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    kind: Mapped[str] = mapped_column(String(32), default="organization")
    personal_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    data_key: Mapped[str] = mapped_column(Text, default="")
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Created from the internal console: this email becomes the owner when they first open it (and
    # nobody else becomes owner by being first).
    invited_owner_email: Mapped[str] = mapped_column(String(320), default="", server_default="")
    # Marketing-only mode (app/marketing_mode.py): the product-management modules are hidden and their
    # API answers 404. Only internal staff change it, from the internal console; nothing is deleted.
    marketing_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Sales section (app/sales_mode.py, docs/sales-plan.md): on by default; only internal staff turn it off.
    sales_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Email domains this workspace accepts (e.g. ["example.com"]); invitations to other domains are refused.
    # Empty: any domain. Set by the workspace owner (AC-4587), not in an outside sign-in service.
    allowed_email_domains: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    # The "About you" answers from self-serve sign-up (app/signup_questions.py, AC-4622): role, company size,
    # reasons, how they heard. For qualifying only; shown to internal staff. Empty for other workspaces.
    signup_profile: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))
    # Market watch news settings (AC-4640, Settings → Market watch): names that are also everyday words, extra news
    # words, and the Google News edition ("" = from the time zone). Topics are `market_topics` rows.
    market_ambiguous_names: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    market_news_terms: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    market_news_region: Mapped[str] = mapped_column(String(2), default="", server_default="")
    # The market it sells in (services/market.py, Settings → Product profile → Market): country (ISO 3166 alpha-2),
    # languages (main first), currency, phone code and personal ID document; empty = the country's default.
    market_country: Mapped[str] = mapped_column(String(2), default="", server_default="")
    market_languages: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    market_currency: Mapped[str] = mapped_column(String(3), default="", server_default="")
    market_phone_code: Mapped[str] = mapped_column(String(6), default="", server_default="")
    market_id_document: Mapped[str] = mapped_column(String(60), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DbQueryLog(Base):
    """Every internal DB console query (platform-wide, never pruned): who ran what and how it ended."""

    __tablename__ = "db_query_log"
    __table_args__ = (Index("ix_db_query_log_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    email: Mapped[str] = mapped_column(String(320), default="")
    sql: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="")  # ok | blocked | error | limited
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class WorkspaceRole(WorkspaceScoped, Base):
    """A workspace's own role (app/access.py): a name and a level per module. Members hold it as
    `memberships.role = "custom:<id>"`. Built-in roles (owner, admin, sales, marketing, product, member) live in code."""
    __tablename__ = "workspace_roles"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_workspace_role_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(300), default="")
    access: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="uq_membership"),
        # One owner per workspace: the creator, until they transfer ownership (Settings -> Members).
        Index("uq_memberships_one_owner", "workspace_id", unique=True,
              postgresql_where=text("role = 'owner'"), sqlite_where=text("role = 'owner'")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[int] = mapped_column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# Sign-in (AUTH_MODE=native, AC-4587). Platform tables: a person signs in before choosing a workspace.


class AuthSession(Base):
    """One signed-in browser. Only hashes of its refresh token are stored. The token is rotated on every
    refresh; showing the previous one again (a stolen, replayed token) ends the session."""

    __tablename__ = "auth_sessions"
    __table_args__ = (Index("ix_auth_sessions_user", "user_id", "revoked_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    # The workspace entered on /enter (none until then).
    workspace_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    previous_refresh_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)            # sliding: moved forward on each refresh
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime)   # never moved: sign in again after this
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_reason: Mapped[str] = mapped_column(String(32), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")


class AuthToken(Base):
    """A one-time link: verify an email, accept an invitation or reset a password. Only its hash is stored;
    `used_at` makes it single use."""

    __tablename__ = "auth_tokens"
    __table_args__ = (Index("ix_auth_tokens_kind_email", "kind", "email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))                     # verify | invite | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320), default="")
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    workspace_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="")
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PasswordHistory(Base):
    """Earlier password hashes: the last few cannot be chosen again."""

    __tablename__ = "password_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SsoIdentity(Base):
    """A Google or Microsoft account linked to a user, matched by the provider's own user id first."""

    __tablename__ = "sso_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_sso_identity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PlatformSetting(Base):
    """An install-wide setting that internal staff change at runtime, without a deploy (not per workspace).
    Keys: `blocked_email_domains` (app/email_domains.py, AC-4621)."""

    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[list | dict] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


# Workspace configuration


class AuditEvent(WorkspaceScoped, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_ws_created", "workspace_id", "created_at"),
        Index("ix_audit_events_ws_target", "workspace_id", "target", "created_at"),  # a deal's decision trail
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(320), default="")
    actor_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str] = mapped_column(String(256), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Connection(WorkspaceScoped, Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("workspace_id", "provider", "name", "user_id", name="uq_connection"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(48), index=True)
    name: Mapped[str] = mapped_column(String(80), default="default")
    # 0: shared by the workspace. Personal providers (Jira, Cliq, SMTP; `store.PERSONAL_PROVIDERS`) have
    # one row per member, keyed by users.id, and only that member's requests and runs use it.
    user_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    secrets: Mapped[str] = mapped_column(Text, default="")
    secret_hints: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="untested")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str] = mapped_column(String(320), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Repository(WorkspaceScoped, Base):
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_repository_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(24), default="bitbucket")
    remote_url: Mapped[str] = mapped_column(String(1024), default="")
    connection_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mode: Mapped[str] = mapped_column(String(16), default="managed")
    local_path: Mapped[str] = mapped_column(String(1024), default="")
    default_branch: Mapped[str] = mapped_column(String(200), default="main")
    product_branch: Mapped[str] = mapped_column(String(200), default="")
    release_pattern: Mapped[str] = mapped_column(String(200), default="release/YYYY-MM-DD")
    merge_format: Mapped[str] = mapped_column(String(24), default="any")
    path_scopes: Mapped[list] = mapped_column(JSON, default=list)
    # Paths shipped by merging straight into the default branch (e.g. mobile/); discovery reads
    # every default-branch commit that changes them. Empty = release branches only.
    mainline_path_scopes: Mapped[list] = mapped_column(JSON, default=list)
    ui_path: Mapped[str] = mapped_column(String(512), default="")
    # On: the Daily sync fetches and indexes it, makes its daily release and runs feature discovery on it,
    # and its Sheet tab syncs. Off (the default for a new repository): kept, but nothing runs on it.
    tracked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Google Sheet tab (sheetId / gid) that holds this repository's features. Matched by id, so a tab renamed
    # by hand still syncs; the app names it after the repository. None: created on the first sync.
    sheet_tab_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_fetch_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_fetch_status: Mapped[str] = mapped_column(String(24), default="never")
    last_fetch_error: Mapped[str] = mapped_column(Text, default="")
    branches_cache: Mapped[list] = mapped_column(JSON, default=list)
    indexed_branches: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RepositoryProject(WorkspaceScoped, Base):
    """A named part of a repository (a folder such as `mobile/`), set in Settings → Repositories. Codebase
    questions can be limited to one project; a repository without projects is asked as a whole."""
    __tablename__ = "repository_projects"
    __table_args__ = (UniqueConstraint("repository_id", "name", name="uq_repository_project_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    path: Mapped[str] = mapped_column(String(300))  # folder prefix inside the repository, e.g. "mobile/"
    description: Mapped[str] = mapped_column(String(400), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CodeIndex(WorkspaceScoped, Base):
    """The searchable index of one repository branch that Codebase questions are answered from
    (services/code_index.py). `keep_fresh` branches (set in Settings) are re-indexed when the branch moves and
    never evicted; others are indexed on request and evicted when unused."""
    __tablename__ = "code_indexes"
    __table_args__ = (
        UniqueConstraint("repository_id", "branch", name="uq_code_index_branch"),
        Index("ix_code_indexes_ws_repo", "workspace_id", "repository_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"))
    branch: Mapped[str] = mapped_column(String(200))
    keep_fresh: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued | indexing | ready | failed
    step: Mapped[str] = mapped_column(String(120), default="")
    sha: Mapped[str] = mapped_column(String(64), default="")
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    module_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requested_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Person(WorkspaceScoped, Base):
    __tablename__ = "people"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    short: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    jira_account_id: Mapped[str] = mapped_column(String(128), default="")
    cliq_user_id: Mapped[str] = mapped_column(String(128), default="")
    cliq_chat_id: Mapped[str] = mapped_column(String(128), default="")
    # dev | qa | pm | notes_pm | other
    role: Mapped[str] = mapped_column(String(24), default="dev")
    team: Mapped[str] = mapped_column(String(80), default="")
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PipelineConfig(WorkspaceScoped, Base):
    __tablename__ = "pipeline_configs"
    __table_args__ = (UniqueConstraint("workspace_id", "pipeline_id", name="uq_pipeline_config"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pipeline_id: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    schedule: Mapped[str] = mapped_column(String(120), default="")
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    last_fired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # When the schedule fires next (naive UTC), so the scheduler reads only due rows. Cleared whenever the
    # schedule, the switches or the last fire change (see below) and recomputed by the scheduler.
    next_fire_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


SCHEDULE_FIELDS = ("schedule", "schedule_enabled", "enabled", "last_fired_at", "updated_at")


@event.listens_for(PipelineConfig, "before_update")
def _reschedule(_mapper, _connection, target: PipelineConfig) -> None:
    state = inspect(target)
    if any(state.attrs[name].history.has_changes() for name in SCHEDULE_FIELDS) and not state.attrs.next_fire_at.history.has_changes():
        target.next_fire_at = None


# Domain tables


# The area a launch takes when no product area fits; added last in code, never a row (services/launch_text.py).
MISCELLANEOUS_AREA = "Miscellaneous"


class MarketingFeature(WorkspaceScoped, Base):
    __tablename__ = "marketing_features"
    # A name is unique per repository: two products may each have a feature called the same.
    __table_args__ = (
        UniqueConstraint("workspace_id", "repository_id", "identity", name="uq_marketing_feature_identity"),
        Index("ix_marketing_features_ws_repo", "workspace_id", "repository_id"),
        Index("ix_marketing_features_ws_area", "workspace_id", "area_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # The repository the feature was found in (or added for): its Sheet tab, Drive subfolder and the code a
    # campaign researches. 0 = none (a workspace without repositories).
    repository_id: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    name: Mapped[str] = mapped_column(String(180))
    identity: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(String(280), default="")
    audience: Mapped[str] = mapped_column(String(500), default="")
    benefit: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    source: Mapped[str] = mapped_column(String(32), default="manual")
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    decision: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    # Video roadmap / mastersheet columns (editable in UI)
    module: Mapped[str] = mapped_column(String(120), default="")
    priority: Mapped[str] = mapped_column(String(16), default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[str] = mapped_column(String(32), default="")
    end_date: Mapped[str] = mapped_column(String(32), default="")
    sheet_status: Mapped[str] = mapped_column(String(64), default="Not started")
    script: Mapped[str] = mapped_column(Text, default="")
    video: Mapped[str] = mapped_column(Text, default="")
    tag: Mapped[str] = mapped_column(String(64), default="New")
    # The Launches table's own short text (services/launch_text.py), never synced to the Sheet, which keeps
    # the descriptive summary/description/module. area_id is the launch's product area (workspace_launch_areas, one
    # per launch; renaming an area needs no change here); NULL once the text is written means Miscellaneous.
    # table_text_revision is the feature revision the text was written for; table_text_source is "agent",
    # or "person" once someone edits it (the agent then leaves it alone).
    area_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("workspace_launch_areas.id", ondelete="SET NULL"), nullable=True)
    launch_area: Mapped["LaunchArea | None"] = relationship("LaunchArea", lazy="joined", passive_deletes=True)
    plain_summary: Mapped[str] = mapped_column(String(240), default="", server_default="")
    # A buyer-facing launch title (the Sheet keeps the feature's own name).
    display_title: Mapped[str] = mapped_column(String(120), default="", server_default="")
    use_case_label: Mapped[str] = mapped_column(String(48), default="", server_default="")
    use_case_detail: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Industries (verticals such as BFSI, EdTech, Retail) the launch is most relevant to, from the workspace's
    # industry list (launch_text.industry_list()); [] once written means it fits every industry.
    industries: Mapped[list] = mapped_column(JSON, default=list)
    table_text_revision: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    table_text_source: Mapped[str] = mapped_column(String(16), default="", server_default="")

    @property
    def area(self) -> str:
        """The product area's name: its area, else Miscellaneous once the table text is written, else ""."""
        if self.launch_area is not None:
            return self.launch_area.name
        return MISCELLANEOUS_AREA if self.table_text_source else ""

    # The version of the workspace's area list the area was chosen from (launch_text.areas_version()): an added,
    # removed, reordered or redefined area makes every agent-written row choose again (a rename does not).
    table_text_areas: Mapped[str] = mapped_column(String(16), default="", server_default="")
    # Google Sheet sync snapshot (services/gsheets.py): {"sheet_id", "values"} = the cells the app last
    # wrote to that sheet for this row. The three-way merge compares the sheet and the app with it.
    sheet_baseline: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))
    # Derived from the feature and its campaigns (services/marketing_state.py), so the Features table can
    # be filtered and paginated in the database. Recomputed automatically on every relevant write.
    content_status: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))
    stage: Mapped[str] = mapped_column(String(32), default="", server_default="")
    is_actionable: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    can_start: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    needs_attention: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # When the change behind a discovered feature merged (its evidence commit); empty for features added by hand.
    released_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketingScan(WorkspaceScoped, Base):
    __tablename__ = "marketing_scans"
    # Each repository keeps its own discovery history and baseline.
    __table_args__ = (UniqueConstraint("workspace_id", "repository_id", "fingerprint", name="uq_marketing_scan_fingerprint"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    branch: Mapped[str] = mapped_column(String(128), default="")
    source_sha: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketingScanFailure(WorkspaceScoped, Base):
    """A discovery window that failed: how many runs in a row, and whether it now waits for an admin.

    Failed windows are retried after new windows; after MAX_WINDOW_FAILURES runs they get
    `needs_review` and are skipped until an admin clicks Retry. The row is deleted once the window
    passes. `marker` is the release's scan fingerprint (its MarketingScan row once complete)."""

    __tablename__ = "marketing_scan_failures"
    __table_args__ = (
        UniqueConstraint("workspace_id", "repository_id", "fingerprint", name="uq_marketing_scan_failure_fingerprint"),
        Index("ix_marketing_scan_failures_ws_review", "workspace_id", "needs_review", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    marker: Mapped[str] = mapped_column(String(64), default="")
    branch: Mapped[str] = mapped_column(String(128), default="")
    source_sha: Mapped[str] = mapped_column(String(64), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketingCampaign(WorkspaceScoped, Base):
    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_key", name="uq_marketing_campaign_run_key"),
        Index("ix_marketing_campaigns_ws_status", "workspace_id", "status"),
        Index("ix_marketing_campaigns_ws_feature", "workspace_id", "feature_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    run_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    feature_id: Mapped[int] = mapped_column(Integer, index=True)
    feature_revision: Mapped[int] = mapped_column(Integer)
    feature_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="generating")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    assets: Mapped[list] = mapped_column(JSON, default=list)
    drive_folder_id: Mapped[str] = mapped_column(String(160), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AvatarVideo(WorkspaceScoped, Base):
    """HeyGen presenter video. Independent of MarketingCampaign and the Remotion film pipeline."""

    __tablename__ = "avatar_videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(180), default="")
    feature_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    script: Mapped[str] = mapped_column(Text, default="")
    avatar_id: Mapped[str] = mapped_column(String(120), default="")
    avatar_name: Mapped[str] = mapped_column(String(180), default="")
    avatar_type: Mapped[str] = mapped_column(String(32), default="")
    avatar_preview_url: Mapped[str] = mapped_column(Text, default="")
    voice_id: Mapped[str] = mapped_column(String(120), default="")
    voice_name: Mapped[str] = mapped_column(String(180), default="")
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    heygen_video_id: Mapped[str] = mapped_column(String(120), default="", index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    assets: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class JiraIssue(UserScoped, Base):
    __tablename__ = "jira_issues"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_user_id", "issue_key", name="uq_jira_issue_key"),
        Index("ix_jira_issues_ws_archived_updated", "workspace_id", "owner_user_id", "archived_at", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    issue_key: Mapped[str] = mapped_column(String(32), index=True)
    jira_id: Mapped[str] = mapped_column(String(32), default="")
    summary: Mapped[str] = mapped_column(String(512), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(64), default="")
    status_category: Mapped[str] = mapped_column(String(32), default="")
    priority: Mapped[str] = mapped_column(String(32), default="")
    issue_type: Mapped[str] = mapped_column(String(64), default="")
    assignee: Mapped[str] = mapped_column(String(128), default="")
    assignee_id: Mapped[str] = mapped_column(String(64), default="")
    creator: Mapped[str] = mapped_column(String(128), default="")
    labels: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    comments_json: Mapped[list] = mapped_column(JSON, default=list)
    changelog_json: Mapped[list] = mapped_column(JSON, default=list)
    extra_json: Mapped[dict] = mapped_column(JSON, default=dict)
    url: Mapped[str] = mapped_column(String(512), default="")
    ingested_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class CliqChat(UserScoped, Base):
    __tablename__ = "cliq_chats"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_user_id", "chat_id", name="uq_cliq_chat"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(256), default="")
    chat_type: Mapped[str] = mapped_column(String(64), default="")
    last_modified: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)


class CliqMessage(UserScoped, Base):
    __tablename__ = "cliq_messages"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_user_id", "chat_id", "message_id", name="uq_cliq_msg"),
        Index("ix_cliq_messages_ws_timestamp", "workspace_id", "owner_user_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(128), index=True)
    chat_name: Mapped[str] = mapped_column(String(256), default="")
    message_id: Mapped[str] = mapped_column(String(128), default="")
    thread_id: Mapped[str] = mapped_column(String(128), default="")
    sender: Mapped[str] = mapped_column(String(128), default="")
    sender_id: Mapped[str] = mapped_column(String(128), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    relevant: Mapped[bool] = mapped_column(Boolean, default=False)
    relevance_reasons: Mapped[list] = mapped_column(JSON, default=list)
    ticket_keys: Mapped[list] = mapped_column(JSON, default=list)


class IssueChange(UserScoped, Base):
    __tablename__ = "issue_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    issue_key: Mapped[str] = mapped_column(String(32), index=True)
    change_type: Mapped[str] = mapped_column(String(64))
    field: Mapped[str] = mapped_column(String(64), default="")
    from_value: Mapped[str] = mapped_column(Text, default="")
    to_value: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(128), default="")
    changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    noisy: Mapped[bool] = mapped_column(Boolean, default=False)
    impact: Mapped[str] = mapped_column(String(16), default="medium")


class Correlation(UserScoped, Base):
    __tablename__ = "correlations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    issue_key: Mapped[str] = mapped_column(String(32), index=True)
    message_id: Mapped[int] = mapped_column(Integer, ForeignKey("cliq_messages.id", ondelete="CASCADE"), index=True)
    level: Mapped[int] = mapped_column(Integer, default=1)
    confidence: Mapped[str] = mapped_column(String(16), default="HIGH")
    match_reason: Mapped[str] = mapped_column(String(256), default="")


class Insight(UserScoped, Base):
    __tablename__ = "pm_insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, index=True)
    type: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(Text, default="")
    action_type: Mapped[str] = mapped_column(String(32), default="")
    confidence: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    issue_key: Mapped[str] = mapped_column(String(32), default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    why: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Standup(UserScoped, Base):
    __tablename__ = "standups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, index=True)
    window_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    window_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    needs_attention: Mapped[list] = mapped_column(JSON, default=list)
    at_risk: Mapped[list] = mapped_column(JSON, default=list)
    completed: Mapped[list] = mapped_column(JSON, default=list)
    team_signals: Mapped[list] = mapped_column(JSON, default=list)
    todays_actions: Mapped[list] = mapped_column(JSON, default=list)
    bugs: Mapped[list] = mapped_column(JSON, default=list)
    tasks: Mapped[list] = mapped_column(JSON, default=list)
    wallet_requests: Mapped[list] = mapped_column(JSON, default=list)
    long_pending: Mapped[list] = mapped_column(JSON, default=list)
    week_actions: Mapped[list] = mapped_column(JSON, default=list)
    this_week: Mapped[list] = mapped_column(JSON, default=list)
    other_actions: Mapped[list] = mapped_column(JSON, default=list)
    cliq_briefing: Mapped[dict] = mapped_column(JSON, default=dict)
    dev_load: Mapped[list] = mapped_column(JSON, default=list)
    monday_plan: Mapped[dict] = mapped_column(JSON, default=dict)
    raw_markdown: Mapped[str] = mapped_column(Text, default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(32), default="pending")


class Evaluation(UserScoped, Base):
    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    standup_id: Mapped[int] = mapped_column(Integer, ForeignKey("standups.id", ondelete="CASCADE"), index=True)
    overall: Mapped[float] = mapped_column(Float, default=0)
    signal_detection: Mapped[float] = mapped_column(Float, default=0)
    prioritization: Mapped[float] = mapped_column(Float, default=0)
    grounding: Mapped[float] = mapped_column(Float, default=0)
    actionability: Mapped[float] = mapped_column(Float, default=0)
    completeness: Mapped[float] = mapped_column(Float, default=0)
    noise: Mapped[float] = mapped_column(Float, default=0)
    hallucination: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class HiddenCard(UserScoped, Base):
    __tablename__ = "hidden_cards"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_user_id", "card_key", name="uq_hidden_card_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_key: Mapped[str] = mapped_column(String(256), index=True)
    title: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UserPreference(UserScoped, Base):
    """A member's own settings in a workspace: briefing delivery and how the briefing knows them."""

    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_user_id", name="uq_user_preferences"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    prefs: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CodebaseSnapshot(WorkspaceScoped, Base):
    __tablename__ = "codebase_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    path: Mapped[str] = mapped_column(String(512), default="")
    branch: Mapped[str] = mapped_column(String(128), default="")
    commit_sha: Mapped[str] = mapped_column(String(64), default="")
    commit_at: Mapped[str] = mapped_column(String(64), default="")
    commit_message: Mapped[str] = mapped_column(String(512), default="")
    ahead: Mapped[int] = mapped_column(Integer, default=0)
    behind: Mapped[int] = mapped_column(Integer, default=0)
    module_count: Mapped[int] = mapped_column(Integer, default=0)
    pulled: Mapped[bool] = mapped_column(Boolean, default=False)
    pull_error: Mapped[str] = mapped_column(Text, default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    recent_commits: Mapped[list] = mapped_column(JSON, default=list)
    live_base: Mapped[str] = mapped_column(String(128), default="")
    live_summary: Mapped[str] = mapped_column(Text, default="")
    live_commits: Mapped[list] = mapped_column(JSON, default=list)
    live_files: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CodebaseModule(WorkspaceScoped, Base):
    __tablename__ = "codebase_modules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(Integer, ForeignKey("codebase_snapshots.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="service")
    summary: Mapped[str] = mapped_column(Text, default="")
    docs_excerpt: Mapped[str] = mapped_column(Text, default="")
    tree: Mapped[str] = mapped_column(Text, default="")
    doc_paths: Mapped[list] = mapped_column(JSON, default=list)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)


class CodebaseAsk(WorkspaceScoped, Base):
    __tablename__ = "codebase_asks"
    __table_args__ = (Index("ix_codebase_asks_ws_repo", "workspace_id", "repository_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str] = mapped_column(Text, default="")
    citations: Mapped[list] = mapped_column(JSON, default=list)
    snapshot_id: Mapped[int] = mapped_column(Integer, default=0)
    branch: Mapped[str] = mapped_column(String(128), default="")
    commit_sha: Mapped[str] = mapped_column(String(64), default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Asked of one repository (and optionally one of its projects); old rows have none.
    repository_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A follow-up names the question it continues; the answer then reads that conversation.
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The plain-language answer's parts: steps, where, limits (services/code_ask.py).
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback: Mapped[str] = mapped_column(String(8), default="")  # "" | up | down


class ReleasePack(WorkspaceScoped, Base):
    __tablename__ = "release_packs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(256), default="")
    kind: Mapped[str] = mapped_column(String(32), default="pack")
    angle: Mapped[str] = mapped_column(Text, default="")
    internal_update: Mapped[str] = mapped_column(Text, default="")
    release_notes: Mapped[str] = mapped_column(Text, default="")
    newsletter: Mapped[list] = mapped_column(JSON, default=list)
    artifacts: Mapped[list] = mapped_column(JSON, default=list)
    snapshot_id: Mapped[int] = mapped_column(Integer, default=0)
    branch: Mapped[str] = mapped_column(String(128), default="")
    commit_sha: Mapped[str] = mapped_column(String(64), default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ReleaseJob(WorkspaceScoped, Base):
    __tablename__ = "release_jobs"
    __table_args__ = (UniqueConstraint("workspace_id", "branch", "sha", name="uq_release_branch_sha"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    branch: Mapped[str] = mapped_column(String(128), default="")
    sha: Mapped[str] = mapped_column(String(64), default="")
    base_sha: Mapped[str] = mapped_column(String(64), default="")
    merged_at: Mapped[str] = mapped_column(String(64), default="")
    snapshot_id: Mapped[int] = mapped_column(Integer, default=0)
    pack_id: Mapped[int] = mapped_column(Integer, default=0)
    pdf_path: Mapped[str] = mapped_column(String(512), default="")
    drive_file_id: Mapped[str] = mapped_column(String(128), default="")
    drive_link: Mapped[str] = mapped_column(String(512), default="")
    extraction: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(64), default="detected")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    triggered_by: Mapped[str] = mapped_column(String(32), default="auto")
    # "daily": a day's batch of default-branch changes (`branch` is its label, release/<date>);
    # "branch": a release/<date> branch merged into the default branch (the older model).
    source: Mapped[str] = mapped_column(String(16), default="branch", server_default="branch")
    # Daily batches: the commits included, oldest first: {sha, subject, merged_at, products}.
    commits: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Prd(UserScoped, Base):
    __tablename__ = "prds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(256), default="")
    problem: Mapped[str] = mapped_column(Text, default="")
    service: Mapped[str] = mapped_column(String(128), default="")
    issue_key: Mapped[str] = mapped_column(String(32), default="")
    issue_keys: Mapped[list] = mapped_column(JSON, default=list)
    markdown: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    snapshot_id: Mapped[int] = mapped_column(Integer, default=0)
    branch: Mapped[str] = mapped_column(String(128), default="")
    commit_sha: Mapped[str] = mapped_column(String(64), default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Roadmap(UserScoped, Base):
    __tablename__ = "roadmaps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, default=0)
    quarter: Mapped[int] = mapped_column(Integer, default=0)
    label: Mapped[str] = mapped_column(String(32), default="")
    months: Mapped[list] = mapped_column(JSON, default=list)
    month_labels: Mapped[list] = mapped_column(JSON, default=list)
    epics: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CopilotMessage(WorkspaceScoped, Base):
    """One line of a user's Copilot conversation log (each user sees only their own)."""

    __tablename__ = "copilot_messages"
    __table_args__ = (Index("ix_copilot_messages_ws_user", "workspace_id", "user_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="user")
    text: Mapped[str] = mapped_column(Text, default="")
    plan_id: Mapped[int] = mapped_column(Integer, default=0)
    needs_confirm: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CopilotPlan(WorkspaceScoped, Base):
    __tablename__ = "copilot_plans"

    parent_plan_id: Mapped[int] = mapped_column(Integer, default=0)
    context_json: Mapped[dict] = mapped_column(JSON, default=dict)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    thread_id: Mapped[int] = mapped_column(Integer, default=0)
    prompt: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    branch: Mapped[str] = mapped_column(String(128), default="")
    ticket_keys: Mapped[list] = mapped_column(JSON, default=list)
    people: Mapped[list] = mapped_column(JSON, default=list)
    image_ids: Mapped[list] = mapped_column(JSON, default=list)
    answer: Mapped[str] = mapped_column(Text, default="")
    actions: Mapped[list] = mapped_column(JSON, default=list)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    epics: Mapped[list] = mapped_column(JSON, default=list)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    needs_confirm: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="preview")
    results: Mapped[list] = mapped_column(JSON, default=list)
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    plan_hash: Mapped[str] = mapped_column(String(64), default="")
    fingerprint: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ran_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CopilotAudit(WorkspaceScoped, Base):
    __tablename__ = "copilot_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(Integer, index=True, default=0)
    actor: Mapped[str] = mapped_column(String(128), default="")
    plan_hash: Mapped[str] = mapped_column(String(64), default="")
    plan_json: Mapped[dict] = mapped_column(JSON, default=dict)
    results_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Run(WorkspaceScoped, Base):
    """One execution of a pipeline or background task. Replaces PID-owned background jobs."""

    __tablename__ = "runs"
    __table_args__ = (
        Index("ix_runs_ws_status", "workspace_id", "status"),
        Index("ix_runs_ws_created", "workspace_id", "created_at"),
        Index("ix_runs_ws_pipeline", "workspace_id", "pipeline_id", "id"),
        Index("ix_runs_claim", "status", "lease_expires_at"),
        # At most one queued or running run per kind in a workspace. `jobs.enqueue` checks this first;
        # the index keeps two simultaneous requests (double click, schedule + manual) from both inserting.
        Index("uq_runs_one_active_per_kind", "workspace_id", "kind", unique=True,
              postgresql_where=text("status IN ('queued', 'running')"),
              sqlite_where=text("status IN ('queued', 'running')")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(64), default="", index=True)
    pipeline_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    task: Mapped[str] = mapped_column(String(64), default="")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    trigger: Mapped[str] = mapped_column(String(32), default="manual")
    started_by: Mapped[str] = mapped_column(String(256), default="")
    parent_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    steps: Mapped[dict] = mapped_column(JSON, default=dict)
    logs: Mapped[list] = mapped_column(JSON, default=list)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    cost: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    # The raw errors behind a failure (app/failures.py incidents): for the team's alerts and logs, never returned by the API.
    diagnostics: Mapped[list] = mapped_column(JSON, default=list)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=1)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    lease_owner: Mapped[str] = mapped_column(String(128), default="")
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    worker_pid: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


BackgroundJob = Run


class GitStash(WorkspaceScoped, Base):
    __tablename__ = "git_stashes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch: Mapped[str] = mapped_column(String(128), default="")
    label: Mapped[str] = mapped_column(String(512), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    restored_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LlmUsage(WorkspaceScoped, Base):
    __tablename__ = "llm_usage"
    __table_args__ = (
        Index("ix_llm_usage_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # who the call was for
    surface: Mapped[str] = mapped_column(String(64), default="", index=True)
    model: Mapped[str] = mapped_column(String(128), default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class BrandFile(WorkspaceScoped, Base):
    """A file the workspace uploaded for its brand (AC-4640): logos, and the optional example pages and film
    references the AI follows for design. Tracked here (size, type, who, when) so caps and cleanup see them;
    the file itself sits in the workspace's `brand/` folder."""

    __tablename__ = "brand_files"
    __table_args__ = (Index("ix_brand_files_ws_kind", "workspace_id", "kind", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # logo-dark | logo-light | mark | wordmark | icon | reference-brief | template-cover | template-page | font
    kind: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200), default="")  # the uploaded file's own name (shown in Settings)
    path: Mapped[str] = mapped_column(String(500))  # relative to the workspace folder
    size: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str] = mapped_column(String(80), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class StoredFile(WorkspaceScoped, Base):
    """A generated file that reached Google Drive (campaign asset, artifact PDF, release-note file).

    Written alongside the owner's own JSON record (services/stored_files.py), so storage cleanup can
    find due files with one indexed query and each workspace's storage use can be summed.
    """

    __tablename__ = "stored_files"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_type", "owner_ref", "name", name="uq_stored_file"),
        Index("ix_stored_files_ws_due", "workspace_id", "local_deleted_at", "uploaded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(24))  # campaign | artifact | release_job
    owner_ref: Mapped[str] = mapped_column(String(200))  # campaign id, artifact file stem, release job id
    name: Mapped[str] = mapped_column(String(512))
    path: Mapped[str] = mapped_column(String(1024), default="")
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    drive_file_id: Mapped[str] = mapped_column(String(160), default="")
    drive_url: Mapped[str] = mapped_column(String(1024), default="")
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    local_deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UsageDaily(WorkspaceScoped, Base):
    """LLM usage per workspace, day (workspace-local), surface and model. Kept forever for billing and
    quotas; the per-call `llm_usage` rows are deleted after their retention period."""

    __tablename__ = "usage_daily"
    __table_args__ = (UniqueConstraint("workspace_id", "day", "surface", "model", "user_id", name="uq_usage_daily"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 0 = background work
    surface: Mapped[str] = mapped_column(String(64), default="")
    model: Mapped[str] = mapped_column(String(128), default="")
    calls: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DailyNote(WorkspaceScoped, Base):
    __tablename__ = "daily_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    title: Mapped[str] = mapped_column(String(256), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    learning: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(32), default="daily", index=True)
    blocks: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    # Whether the note has action items, decisions or learnings (services/knowledge.note_has_kind), stored
    # so those filters page in SQL. NULL = not computed yet (rows from before this column).
    has_actionable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_decision: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_learning: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LibraryDocument(WorkspaceScoped, Base):
    __tablename__ = "library_documents"
    __table_args__ = (UniqueConstraint("workspace_id", "file_id", name="uq_library_file"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(256), default="")
    filename: Mapped[str] = mapped_column(String(256), default="")
    file_id: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(128), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text, default="")
    pages: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="to_read")
    extraction_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Competitor(WorkspaceScoped, Base):
    __tablename__ = "competitors"
    __table_args__ = (UniqueConstraint("workspace_id", "slug", name="uq_competitor_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    website: Mapped[str] = mapped_column(String(512), default="")
    changelog_url: Mapped[str] = mapped_column(String(512), default="")
    blog_url: Mapped[str] = mapped_column(String(512), default="")
    pricing_url: Mapped[str] = mapped_column(String(512), default="")
    g2_url: Mapped[str] = mapped_column(String(512), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CompetitorSignal(WorkspaceScoped, Base):
    __tablename__ = "competitor_signals"
    __table_args__ = (
        Index("ix_competitor_signals_ws_seen", "workspace_id", "seen_at"),
        # One row per item per competitor; rows without a hash (manual) are not deduplicated.
        Index("uq_competitor_signal_hash", "workspace_id", "competitor_id", "content_hash", unique=True,
              postgresql_where=text("content_hash <> ''"), sqlite_where=text("content_hash <> ''")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competitor_id: Mapped[int] = mapped_column(Integer, index=True, default=0)
    competitor_name: Mapped[str] = mapped_column(String(128), default="")
    source: Mapped[str] = mapped_column(String(64), default="")  # changelog|blog|pricing|g2|news|manual
    title: Mapped[str] = mapped_column(String(512), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    tag: Mapped[str] = mapped_column(String(64), default="")  # feature_parity|pricing|positioning|shipping
    ask_eng: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    raw_excerpt: Mapped[str] = mapped_column(Text, default="")
    starred: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class PricingSnapshot(WorkspaceScoped, Base):
    __tablename__ = "pricing_snapshots"
    __table_args__ = (
        Index("ix_pricing_snapshots_ws_fetched", "workspace_id", "fetched_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competitor_id: Mapped[int] = mapped_column(Integer, index=True)
    competitor_name: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    excerpt: Mapped[str] = mapped_column(Text, default="")
    changed: Mapped[bool] = mapped_column(Boolean, default=False)
    change_note: Mapped[str] = mapped_column(Text, default="")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class MarketWatch(WorkspaceScoped, Base):
    """Industry / compliance / integration sensing sources."""

    __tablename__ = "market_watches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(32), index=True)  # industry|compliance|integration
    name: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketSignal(WorkspaceScoped, Base):
    __tablename__ = "market_signals"
    __table_args__ = (
        Index("ix_market_signals_ws_seen", "workspace_id", "seen_at"),
        Index("uq_market_signal_hash", "workspace_id", "content_hash", unique=True,
              postgresql_where=text("content_hash <> ''"), sqlite_where=text("content_hash <> ''")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    watch_id: Mapped[int] = mapped_column(Integer, index=True, default=0)
    category: Mapped[str] = mapped_column(String(32), index=True)
    source_name: Mapped[str] = mapped_column(String(128), default="")
    title: Mapped[str] = mapped_column(String(512), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    affects_roadmap: Mapped[str] = mapped_column(String(16), default="watch")  # yes|no|watch
    content_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    raw_excerpt: Mapped[str] = mapped_column(Text, default="")
    starred: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class BrandVoice(WorkspaceScoped, Base):
    """One voice of the workspace's Brand voices library (AC-4640 K1, Settings → Brand voices), picked from a
    provider's live list. `role` pins it to a film role (narrator, example, agent, customer; one voice per role);
    the narrator is required for films. `description` (gender, age, accent, tone) is what casting reads."""

    __tablename__ = "brand_voices"
    __table_args__ = (Index("ix_brand_voices_ws_position", "workspace_id", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(24), default="cartesia")
    voice_id: Mapped[str] = mapped_column(String(120), default="")
    name: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(String(300), default="")
    language: Mapped[str] = mapped_column(String(16), default="en")
    speed: Mapped[float] = mapped_column(Float, default=1.0)
    emotion: Mapped[str] = mapped_column(String(24), default="")
    role: Mapped[str] = mapped_column(String(24), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DesignSystemVersion(WorkspaceScoped, Base):
    """One saved version of the workspace's design system (AC-4629, Settings → Content design). Every save adds a row;
    outputs record the version they were made with, and an admin can restore an earlier one."""

    __tablename__ = "design_system_versions"
    __table_args__ = (UniqueConstraint("workspace_id", "version", name="uq_design_system_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    system: Mapped[dict] = mapped_column(JSON, default=dict)  # empty = Loop's default (a reset)
    source: Mapped[str] = mapped_column(String(32), default="custom")
    file_name: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[str] = mapped_column(String(320), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LaunchArea(WorkspaceScoped, Base):
    """One product area of the Launches table (AC-4640, Settings → Product profile), in tie-break order.
    `source`: seed, generated (from the code by the agent) or person. Miscellaneous is never a row: it is added
    last in code (services/launch_text.py)."""

    __tablename__ = "workspace_launch_areas"
    __table_args__ = (Index("ix_launch_areas_ws_position", "workspace_id", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), default="")
    covers: Mapped[str] = mapped_column(String(400), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(16), default="person")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketTopic(WorkspaceScoped, Base):
    """One topic of the workspace's market (AC-4640, Settings → Market watch): plain words that make a news item
    relevant. `core` topics alone can show an item; others only add to its score, or count as core next to one of
    their `core_with` words (a regulation next to the activity it rules)."""

    __tablename__ = "market_topics"
    __table_args__ = (Index("ix_market_topics_ws_position", "workspace_id", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(80), default="")
    core: Mapped[bool] = mapped_column(Boolean, default=False)
    weight: Mapped[int] = mapped_column(Integer, default=20)
    words: Mapped[list] = mapped_column(JSON, default=list)
    core_with: Mapped[list] = mapped_column(JSON, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ParityCapability(WorkspaceScoped, Base):
    __tablename__ = "parity_capabilities"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_parity_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256))
    source: Mapped[str] = mapped_column(String(64), default="seed")  # seed|roadmap|manual
    epic_key: Mapped[str] = mapped_column(String(32), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # {competitor_slug: "strong"|"partial"|"gap"|"unknown"}
    coverage: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Prototype(WorkspaceScoped, Base):
    __tablename__ = "prototypes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Who created it (users.id); NULL for rows made by background work or before this column.
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(180), default="Untitled prototype")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    error: Mapped[str] = mapped_column(Text, default="")
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PrototypeFile(WorkspaceScoped, Base):
    __tablename__ = "prototype_files"
    __table_args__ = (UniqueConstraint("prototype_id", "path", name="uq_prototype_path"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    prototype_id: Mapped[int] = mapped_column(Integer, ForeignKey("prototypes.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(256))
    content: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PrototypeMessage(WorkspaceScoped, Base):
    __tablename__ = "prototype_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    prototype_id: Mapped[int] = mapped_column(Integer, ForeignKey("prototypes.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="user")
    body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# Keeps marketing_features' derived columns current (session hook); imported here so it is always registered.
import app.services.marketing_state  # noqa: E402,F401


@event.listens_for(DailyNote, "before_insert")
@event.listens_for(DailyNote, "before_update")
def _note_flags(_mapper, _connection, target: DailyNote) -> None:
    from app.services.knowledge import note_flags

    for key, value in note_flags(target).items():
        if getattr(target, key) != value:
            setattr(target, key, value)


# Sales (docs/sales-plan.md): opportunities shared by the team. Loop prepares work; people send outreach.


class SalesDeal(WorkspaceScoped, Base):
    __tablename__ = "sales_deals"
    __table_args__ = (
        # NULL (a manual deal) may repeat; a HubSpot deal is imported once per workspace.
        UniqueConstraint("workspace_id", "hubspot_deal_id", name="uq_sales_deals_hubspot"),
        Index("ix_sales_deals_ws_state", "workspace_id", "archived", "paused", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(300))
    account_key: Mapped[str] = mapped_column(String(300), default="", index=True)
    use_case: Mapped[str] = mapped_column(String(300), default="")
    stage: Mapped[str] = mapped_column(String(40), default="Discovery")
    owner_name: Mapped[str] = mapped_column(String(200), default="")
    owner_email: Mapped[str] = mapped_column(String(320), default="")
    milestone: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    paused: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    hubspot_deal_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Last HubSpot snapshot: portal, pipeline/stage labels, amount, currency, close date, url, synced_at.
    hubspot: Mapped[dict] = mapped_column(JSON, default=dict)
    # Outreach (phase 4): bumped by every plan, outcome and continuation write; a write that read an older value is
    # refused (409), so two people (or a person and a run) never overwrite each other's plan.
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Opt-out, rejection or the end-of-window decision: no more outreach is planned (internal work only).
    nurture_stopped: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    review_date: Mapped[str] = mapped_column(String(10), default="", server_default="")  # a paused deal's review day
    next_batch_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # This deal's plan settings over the workspace defaults: start_date, horizon_days, max_touches, owners, permissions.
    plan_settings: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # who last changed it in Loop
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesContact(WorkspaceScoped, Base):
    __tablename__ = "sales_contacts"
    __table_args__ = (Index("ix_sales_contacts_ws_deal", "workspace_id", "deal_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    role: Mapped[str] = mapped_column(String(200), default="")
    linkedin: Mapped[str] = mapped_column(String(500), default="")
    hubspot_contact_id: Mapped[str] = mapped_column(String(40), default="")
    department: Mapped[str] = mapped_column(String(200), default="", server_default="")
    mobile: Mapped[str] = mapped_column(String(40), default="", server_default="")
    # A phone number is not consent: WhatsApp steps need a person to confirm this person agreed to WhatsApp.
    whatsapp_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Fields a person edited in Loop: a later HubSpot import never overwrites them.
    edited_fields: Mapped[list] = mapped_column(JSON, default=list)
    removed_from_crm: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # no longer on the HubSpot deal
    updated_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesTask(WorkspaceScoped, Base):
    __tablename__ = "sales_tasks"
    __table_args__ = (Index("ix_sales_tasks_ws_status_due", "workspace_id", "status", "due_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    channel: Mapped[str] = mapped_column(String(20), default="internal")
    # A calendar day in the workspace's time zone ("YYYY-MM-DD"); empty = not dated.
    due_date: Mapped[str] = mapped_column(String(10), default="")
    owner_name: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    body: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Outreach plan steps (phase 4). Status: open (to do) | reviewed (checked, ready) | held | superseded | done |
    # sent (a person reported sending it) | skipped. Loop never sends anything.
    plan_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_plans.id", ondelete="SET NULL"), nullable=True)
    origin: Mapped[str] = mapped_column(String(10), default="person", server_default="person")  # person | plan
    kind: Mapped[str] = mapped_column(String(10), default="internal", server_default="internal")  # external | internal
    sender_role: Mapped[str] = mapped_column(String(20), default="", server_default="")  # salesperson | founder | marketing
    owner_email: Mapped[str] = mapped_column(String(320), default="", server_default="")
    recipient_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    recipient_email: Mapped[str] = mapped_column(String(320), default="", server_default="")
    recipient_phone: Mapped[str] = mapped_column(String(40), default="", server_default="")
    subject: Mapped[str] = mapped_column(String(300), default="", server_default="")
    cta: Mapped[str] = mapped_column(Text, default="", server_default="")
    purpose: Mapped[str] = mapped_column(String(30), default="", server_default="")
    topic_type: Mapped[str] = mapped_column(String(30), default="", server_default="")
    content_approach: Mapped[str] = mapped_column(String(10), default="", server_default="")
    day: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # day of the plan window (1 = start)
    trigger: Mapped[str] = mapped_column(String(12), default="planned", server_default="planned")  # planned | no_response | after_reply | internal
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    conditions: Mapped[str] = mapped_column(Text, default="", server_default="")
    do_not_send: Mapped[str] = mapped_column(Text, default="", server_default="")
    dependencies: Mapped[str] = mapped_column(Text, default="", server_default="")
    branches: Mapped[str] = mapped_column(Text, default="", server_default="")
    recipient_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    conditions_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    dependencies_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    evidence: Mapped[list] = mapped_column(JSON, default=list)        # [{"source_id", "quote"}]
    attachments: Mapped[list] = mapped_column(JSON, default=list)     # library asset ids (phase 5)
    coordination: Mapped[list] = mapped_column(JSON, default=list)    # warnings about other deals' touches that day
    # The checked copy a person reviewed: {"version", "by", "at", "recipient", "subject", "body_hash"}; cleared by edits.
    approval: Mapped[dict] = mapped_column(JSON, default=dict)
    hold_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    reported_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    reported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    batch_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    ends_sequence: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    history: Mapped[list] = mapped_column(JSON, default=list)         # [{"at", "by", "event", "note"}], last 50
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesInteraction(WorkspaceScoped, Base):
    __tablename__ = "sales_interactions"
    __table_args__ = (Index("ix_sales_interactions_ws_deal", "workspace_id", "deal_id", "occurred_at"),
                      Index("ix_sales_interactions_ws_external", "workspace_id", "external_id"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="note")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    text: Mapped[str] = mapped_column(Text, default="")
    # Where an interaction was recovered from (e.g. "fireflies:<transcript id>"), so a sync logs it once.
    external_id: Mapped[str] = mapped_column(String(120), default="", server_default="")
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesConfig(WorkspaceScoped, Base):
    """Settings → Sales: which HubSpot pipeline and stages "Pull from HubSpot" reads (one row per workspace)."""
    __tablename__ = "sales_config"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_sales_config_workspace"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pipeline_id: Mapped[str] = mapped_column(String(80), default="")
    pipeline_label: Mapped[str] = mapped_column(String(200), default="")
    stage_ids: Mapped[list] = mapped_column(JSON, default=list)
    stage_options: Mapped[list] = mapped_column(JSON, default=list)
    pipeline_options: Mapped[list] = mapped_column(JSON, default=list)
    portal_id: Mapped[str] = mapped_column(String(40), default="")
    # The daily sync imports new deals found in the tracked pipeline and stages (up to 200 a run) when on.
    auto_import: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Outreach defaults (phase 4; a deal may override them in its plan settings): window, touch budget, batch, the
    # local time steps are due, the three sender roles' labels and people, Marketing's shared senders, the signature,
    # and the global pause that blocks every step's readiness.
    outreach: Mapped[dict] = mapped_column(JSON, default=dict)
    global_pause: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Team reminders (phase 6): {"enabled", "time", "weekdays_only", "recipients": [...]}; services/sales_reminders.py.
    reminders: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Sales evidence (docs/sales-deal-desk-plan.md, phase 2): what was found about a deal, where, and whether a person
# accepted it. Only `accepted` sources are evidence; `pending` ones wait for a person; nothing is guessed.


class SalesSource(WorkspaceScoped, Base):
    """One piece of customer evidence for one deal: a meeting, a transcript, an email, a CRM activity, an upload or
    a note. The same meeting or email may be offered to several deals (one row each); a person confirms it on one."""
    __tablename__ = "sales_sources"
    __table_args__ = (
        UniqueConstraint("workspace_id", "deal_id", "external_id", name="uq_sales_sources_deal_external"),
        Index("ix_sales_sources_ws_deal_status", "workspace_id", "deal_id", "status", "occurred_at"),
        Index("ix_sales_sources_ws_status", "workspace_id", "status", "updated_at"),
        Index("ix_sales_sources_ws_external", "workspace_id", "external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    # calendar | fireflies | gmail | hubspot | upload | note
    provider: Mapped[str] = mapped_column(String(20))
    # Stable identity across runs ("fireflies:<id>", "gcal:<event id>", "gmail:<message id>", "hubspot:<type>:<id>",
    # "upload:<id>", "note:<interaction id>"), so a source is recorded once however often it is found.
    external_id: Mapped[str] = mapped_column(String(160))
    # meeting | transcript | email | crm_activity | document | note
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300), default="")
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # [{"email", "name", "internal"}]: who took part (internal = the workspace's own team).
    participants: Mapped[list] = mapped_column(JSON, default=list)
    # inbound | outbound | unknown (emails: SENT = outbound)
    direction: Mapped[str] = mapped_column(String(10), default="unknown", server_default="unknown")
    # The original text (transcript, email body, note). Lists never load it.
    text: Mapped[str] = mapped_column(Text, default="")
    text_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
    # accepted | pending | rejected | retired
    status: Mapped[str] = mapped_column(String(10), default="pending")
    # Why it was matched: contact_email, company_domain, company_name, several_deals, crm_association, added …
    match_reason: Mapped[str] = mapped_column(String(40), default="", server_default="")
    match_detail: Mapped[str] = mapped_column(String(300), default="", server_default="")
    status_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    decided_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Whose account it was found in (a member's mailbox, calendar or Fireflies), for "found in"; None = shared.
    found_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    url: Mapped[str] = mapped_column(String(500), default="", server_default="")
    # Provider details kept for later steps (calendar meeting key, thread id, labels, file name …).
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesRecovery(WorkspaceScoped, Base):
    """The last search of one provider for one deal: what was searched, what was found, what failed."""
    __tablename__ = "sales_recovery"
    __table_args__ = (UniqueConstraint("workspace_id", "deal_id", "provider", name="uq_sales_recovery_deal_provider"),
                      Index("ix_sales_recovery_waiting", "status", "next_check_at"))  # the sweep that picks waiting work up again

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    # done | partial | failed | skipped | waiting (a provider limit: next_check_at says when)
    status: Mapped[str] = mapped_column(String(10), default="done")
    # {"queries": [...], "window": {...}, "accounts": [...], "read": n, "accepted": n, "pending": n, "retired": n}
    searched: Mapped[dict] = mapped_column(JSON, default=dict)
    # {"complete": bool, "warnings": [...]}: an empty search is not proof of silence.
    coverage: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SalesMeetingCheck(WorkspaceScoped, Base):
    """Calendar → Fireflies: whether a past meeting has a recording, so it is not asked again too soon."""
    __tablename__ = "sales_meeting_checks"
    __table_args__ = (UniqueConstraint("workspace_id", "deal_id", "meeting_key", name="uq_sales_meeting_checks_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    meeting_key: Mapped[str] = mapped_column(String(200))
    # The meeting's title and attendees: a change asks again before the cooldown ends.
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(12), default="not_found")  # found | not_found | unavailable
    transcript_id: Mapped[str] = mapped_column(String(80), default="", server_default="")
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SalesUpload(WorkspaceScoped, Base):
    """A file a person added as evidence. The original stays in the workspace's files, so extraction can be retried."""
    __tablename__ = "sales_uploads"
    __table_args__ = (Index("ix_sales_uploads_ws_deal", "workspace_id", "deal_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(10))   # txt, md, pdf, docx, png, jpg, webp, mp3, m4a, wav, mp4, webm …
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    path: Mapped[str] = mapped_column(String(500), default="")  # relative to the workspace folder
    # queued | extracting | done | failed
    status: Mapped[str] = mapped_column(String(12), default="queued")
    method: Mapped[str] = mapped_column(String(20), default="", server_default="")  # text, docx, pdf, vision, speech
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_sources.id", ondelete="SET NULL"), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesDeletedDeal(WorkspaceScoped, Base):
    """A HubSpot deal someone deleted in Loop: the daily sync does not import it again (Pull from HubSpot still can)."""
    __tablename__ = "sales_deleted_deals"
    __table_args__ = (UniqueConstraint("workspace_id", "hubspot_deal_id", name="uq_sales_deleted_deals_hubspot"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hubspot_deal_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(300), default="")
    deleted_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesKnowledgeRoot(WorkspaceScoped, Base):
    """A Google Drive folder or file the workspace's product knowledge is read from (Settings → Sales → Product
    knowledge). Shared with the workspace's Google service account; read only."""
    __tablename__ = "sales_knowledge_roots"
    __table_args__ = (UniqueConstraint("workspace_id", "drive_id", name="uq_sales_knowledge_roots_drive"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    drive_id: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(300), default="")
    # product_features | feature_update | event_insight | customer_story | product_education | industry_insight | other
    category: Mapped[str] = mapped_column(String(20), default="other")
    status: Mapped[str] = mapped_column(String(12), default="new")  # new | ok | failed
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    last_crawl_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesKnowledgeFile(WorkspaceScoped, Base):
    """One Drive file found under a knowledge root, its version and whether its text is indexed."""
    __tablename__ = "sales_knowledge_files"
    __table_args__ = (
        UniqueConstraint("workspace_id", "drive_id", name="uq_sales_knowledge_files_drive"),
        Index("ix_sales_knowledge_files_ws_status", "workspace_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    root_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_knowledge_roots.id", ondelete="CASCADE"), index=True)
    drive_id: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(500), default="")
    folder_path: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    mime_type: Mapped[str] = mapped_column(String(120), default="")
    url: Mapped[str] = mapped_column(String(500), default="", server_default="")
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    modified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[str] = mapped_column(String(120), default="")          # Drive's version / checksum / modified time
    indexed_version: Mapped[str] = mapped_column(String(120), default="", server_default="")
    category: Mapped[str] = mapped_column(String(20), default="other")
    # pending | indexed | unsupported | too_large | failed | removed
    status: Mapped[str] = mapped_column(String(12), default="pending")
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    chunks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    seen_crawl: Mapped[str] = mapped_column(String(40), default="", server_default="")  # the last crawl that found it
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesKnowledgeChunk(WorkspaceScoped, Base):
    """A passage of an indexed file (at most 4,000 characters, overlapping), with where it is (page, tab and rows).
    Postgres searches it with a full-text index (migration 0057); tests fall back to LIKE."""
    __tablename__ = "sales_knowledge_chunks"
    __table_args__ = (Index("ix_sales_knowledge_chunks_ws_file", "workspace_id", "file_id", "ordinal"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_knowledge_files.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, default=0)
    locator: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")


class SalesFolder(WorkspaceScoped, Base):
    """A content library folder: one per deal (made on first use), "Shared sales content", or a custom one."""
    __tablename__ = "sales_folders"
    __table_args__ = (
        Index("ix_sales_folders_ws_parent", "workspace_id", "parent_id"),
        # One "Shared sales content" per workspace and one folder per deal, however many pages create them at once.
        Index("uq_sales_folders_shared", "workspace_id", unique=True, postgresql_where=text("kind = 'shared'"),
              sqlite_where=text("kind = 'shared'")),
        Index("uq_sales_folders_deal", "workspace_id", "deal_id", unique=True,
              postgresql_where=text("kind = 'deal' AND deal_id IS NOT NULL"), sqlite_where=text("kind = 'deal' AND deal_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_folders.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10), default="custom")  # deal | shared | custom
    deal_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesAsset(WorkspaceScoped, Base):
    """A file in the content library. Only an `approved`, `external`, in-date asset may be attached to a customer step."""
    __tablename__ = "sales_assets"
    __table_args__ = (
        UniqueConstraint("workspace_id", "origin_ref", name="uq_sales_assets_origin"),
        Index("ix_sales_assets_ws_folder", "workspace_id", "folder_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    folder_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_folders.id", ondelete="RESTRICT"), index=True)
    deal_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(10))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    path: Mapped[str] = mapped_column(String(500), default="")
    source: Mapped[str] = mapped_column(String(10), default="upload")  # upload | generated
    # Idempotency of generated files ("plan:<plan id>:<n>", "improve:<…>"); NULL for uploads.
    origin_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")      # draft | approved
    sharing: Mapped[str] = mapped_column(String(10), default="internal")  # internal | external
    review_date: Mapped[str] = mapped_column(String(10), default="", server_default="")  # shareable until (inclusive)
    version: Mapped[int] = mapped_column(Integer, default=1)
    approved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesCheck(WorkspaceScoped, Base):
    """One interaction check of a deal: what changed in its sources since the last one, and what Loop did about it."""
    __tablename__ = "sales_checks"
    __table_args__ = (Index("ix_sales_checks_ws_deal", "workspace_id", "deal_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trigger: Mapped[str] = mapped_column(String(10), default="manual")  # manual | schedule
    # unchanged | activity_only | incomplete | updated | kept | failed | skipped
    state: Mapped[str] = mapped_column(String(14), default="unchanged")
    changes: Mapped[dict] = mapped_column(JSON, default=dict)  # {"customer": [...], "activity": [...], "uncertain": [...]}
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesImproveItem(WorkspaceScoped, Base):
    """A sales learning need found in one assessment: an objection or a knowledge gap with verbatim proof of the need
    and of the answer that fell short. Shown on Improve only while it qualifies (both scores at least 80)."""
    __tablename__ = "sales_improve_items"
    __table_args__ = (Index("ix_sales_improve_items_ws_assessment", "workspace_id", "assessment_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_assessments.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(14), default="knowledge_gap")  # objection | knowledge_gap
    topic: Mapped[str] = mapped_column(String(200), default="")
    customer_concern: Mapped[str] = mapped_column(Text, default="", server_default="")
    response_observed: Mapped[str] = mapped_column(Text, default="", server_default="")
    better_approach: Mapped[str] = mapped_column(Text, default="", server_default="")
    missing_material: Mapped[str] = mapped_column(Text, default="", server_default="")
    suggested_owner: Mapped[str] = mapped_column(String(200), default="", server_default="")
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    usefulness: Mapped[int] = mapped_column(Integer, default=0)
    need_proof: Mapped[dict] = mapped_column(JSON, default=dict)    # {"source_id", "quote"}
    answer_proof: Mapped[dict] = mapped_column(JSON, default=dict)  # {"source_id", "quote"}
    learning_title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    asset_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_assets.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesReminder(WorkspaceScoped, Base):
    """One team reminder for one person on one day (both channels together: at most one a day). Reserved before the
    provider is called; `accepted` means the provider took it, never that it was read."""
    __tablename__ = "sales_reminders"
    __table_args__ = (
        UniqueConstraint("workspace_id", "recipient_key", "day", name="uq_sales_reminders_day"),
        Index("ix_sales_reminders_ws_recipient", "workspace_id", "recipient_key", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_key: Mapped[str] = mapped_column(String(64))
    recipient_name: Mapped[str] = mapped_column(String(200), default="")
    day: Mapped[str] = mapped_column(String(10))
    channel: Mapped[str] = mapped_column(String(10))  # email | whatsapp
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | accepted | failed | unknown
    provider_ref: Mapped[str] = mapped_column(String(200), default="", server_default="")
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    work_signature: Mapped[str] = mapped_column(String(64), default="")
    items: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    trigger: Mapped[str] = mapped_column(String(10), default="manual")
    resolved_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    resolved_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesProviderUsage(WorkspaceScoped, Base):
    """Requests one member's account made to a provider with a daily budget (Fireflies), per UTC day, and when it may
    be asked again after the provider said "too many". Never reset to make a waiting search look healthy."""
    __tablename__ = "sales_provider_usage"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", "provider", "day", name="uq_sales_provider_usage_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(20))
    day: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD (UTC)
    requests: Mapped[int] = mapped_column(Integer, default=0)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    strikes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Deal understanding (docs/sales-deal-desk-plan.md, phase 3): what the evidence says about a deal, checked in code
# (every claim cites an accepted source and quotes it word for word) and versioned per deal.


class SalesPlan(WorkspaceScoped, Base):
    """One outreach plan batch of a deal: at most `batch_size` external steps inside its window. `active` until the
    next batch or a re-plan supersedes it."""
    __tablename__ = "sales_plans"
    __table_args__ = (
        UniqueConstraint("workspace_id", "deal_id", "version", name="uq_sales_plans_version"),
        Index("ix_sales_plans_ws_deal_status", "workspace_id", "deal_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    batch_number: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | superseded
    start_date: Mapped[str] = mapped_column(String(10), default="")
    end_date: Mapped[str] = mapped_column(String(10), default="")
    horizon_days: Mapped[int] = mapped_column(Integer, default=120)
    max_touches: Mapped[int] = mapped_column(Integer, default=24)
    batch_size: Mapped[int] = mapped_column(Integer, default=5)
    assessment_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_assessments.id", ondelete="SET NULL"), nullable=True)
    # {"relationship_state", "objective", "cadence", "channel_choice", "sender_choice", "content_choice",
    #  "review_triggers", "uncertainties"}
    decision_brief: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    omitted: Mapped[list] = mapped_column(JSON, default=list)  # steps left out by the rules, with why
    settings: Mapped[dict] = mapped_column(JSON, default=dict)  # the settings it was made with
    model: Mapped[str] = mapped_column(String(120), default="", server_default="")
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesOutcome(WorkspaceScoped, Base):
    """What really happened, reported by a person: a reply, a conversation, no response, sent, done, skipped, a
    deferral, an opt-out or a rejection. Time passing never proves any of these."""
    __tablename__ = "sales_outcomes"
    __table_args__ = (Index("ix_sales_outcomes_ws_deal", "workspace_id", "deal_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_tasks.id", ondelete="SET NULL"), nullable=True)
    type: Mapped[str] = mapped_column(String(14))
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    review_date: Mapped[str] = mapped_column(String(10), default="", server_default="")
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesSuppression(WorkspaceScoped, Base):
    """An account (company key), email or phone that must not be contacted (an opt-out, a legal hold)."""
    __tablename__ = "sales_suppressions"
    __table_args__ = (UniqueConstraint("workspace_id", "value", name="uq_sales_suppressions_value"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[str] = mapped_column(String(320))   # lower-case account key, email, or phone digits with +
    kind: Mapped[str] = mapped_column(String(8))       # account | email | phone
    reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesAttentionReview(WorkspaceScoped, Base):
    """"Reviewed today" on a Needs attention item: hidden for that day while the item is unchanged (same key)."""
    __tablename__ = "sales_attention_reviews"
    __table_args__ = (UniqueConstraint("workspace_id", "key", "day", name="uq_sales_attention_reviews_key_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64))
    day: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesAssessment(WorkspaceScoped, Base):
    """One version of a deal's understanding. `draft` until a person accepts it; `stale` when the evidence changed
    after it was written; `superseded` when a newer version exists."""
    __tablename__ = "sales_assessments"
    __table_args__ = (
        UniqueConstraint("workspace_id", "deal_id", "version", name="uq_sales_assessments_version"),
        Index("ix_sales_assessments_ws_deal", "workspace_id", "deal_id", "version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft | accepted | stale | superseded
    stale_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    # What the understanding was written from: hash of the accepted sources (ids + text hashes) and their ids.
    evidence_hash: Mapped[str] = mapped_column(String(64), default="")
    source_ids: Mapped[list] = mapped_column(JSON, default=list)
    relationship_state: Mapped[str] = mapped_column(Text, default="", server_default="")
    decision: Mapped[str] = mapped_column(Text, default="", server_default="")
    milestone: Mapped[str] = mapped_column(Text, default="", server_default="")
    thesis: Mapped[str] = mapped_column(Text, default="", server_default="")
    # {"text", "evidence": [{"source_id", "quote"}]}
    commercials: Mapped[dict] = mapped_column(JSON, default=dict)
    # [{"text", "severity", "evidence": [{"source_id", "quote"}]}]
    risks: Mapped[list] = mapped_column(JSON, default=list)
    # Questions the evidence does not answer (never guessed).
    unknowns: Mapped[list] = mapped_column(JSON, default=list)
    model: Mapped[str] = mapped_column(String(120), default="", server_default="")
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # {"digest": bool, "sources": n, "passages": n, "characters": n, "repairs": n}
    coverage: Mapped[dict] = mapped_column(JSON, default=dict)
    accepted_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesPerson(WorkspaceScoped, Base):
    """Someone on a deal, from the evidence or added by a person: customer side, partner, own team or unknown.
    Fields a person edited (`edited_fields`) are never overwritten by a later understanding."""
    __tablename__ = "sales_people"
    __table_args__ = (
        UniqueConstraint("workspace_id", "deal_id", "person_key", name="uq_sales_people_key"),
        Index("ix_sales_people_ws_deal", "workspace_id", "deal_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deal_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True)
    person_key: Mapped[str] = mapped_column(String(320))  # lower email, else "name:<lower name>"
    name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(320), default="", server_default="")
    phone: Mapped[str] = mapped_column(String(40), default="", server_default="")
    linkedin: Mapped[str] = mapped_column(String(500), default="", server_default="")
    affiliation: Mapped[str] = mapped_column(String(12), default="unknown")  # customer | partner | own_team | unknown
    role: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # decision_maker | economic_buyer | champion | influencer | user | blocker | evaluator | unknown
    buying_role: Mapped[str] = mapped_column(String(20), default="unknown")
    identity: Mapped[str] = mapped_column(String(16), default="unconfirmed")  # unconfirmed | owner-confirmed | source-verified
    priorities: Mapped[str] = mapped_column(Text, default="", server_default="")
    concerns: Mapped[str] = mapped_column(Text, default="", server_default="")
    restrictions: Mapped[str] = mapped_column(Text, default="", server_default="")
    relationship_owner: Mapped[str] = mapped_column(String(200), default="", server_default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # [{"source_id", "quote"}]
    contact_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_contacts.id", ondelete="SET NULL"), nullable=True)
    origin: Mapped[str] = mapped_column(String(10), default="ai")  # ai | person
    whatsapp_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    edited_fields: Mapped[list] = mapped_column(JSON, default=list)
    # False when the latest understanding no longer finds this person (kept, hidden by default).
    current: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    assessment_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_assessments.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SalesBelief(WorkspaceScoped, Base):
    """Where one person (or the account, person_id NULL) stands on one belief dimension, in one assessment."""
    __tablename__ = "sales_beliefs"
    __table_args__ = (Index("ix_sales_beliefs_ws_assessment", "workspace_id", "assessment_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_assessments.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_people.id", ondelete="SET NULL"), nullable=True)
    dimension: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(16), default="unknown")  # strong | partial | weak | unknown | not_applicable
    confidence: Mapped[str] = mapped_column(String(8), default="unknown")  # high | medium | low | unknown
    missing: Mapped[str] = mapped_column(Text, default="", server_default="")
    contradiction: Mapped[str] = mapped_column(Text, default="", server_default="")
    intervention: Mapped[str] = mapped_column(Text, default="", server_default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # [{"source_id", "quote"}]
    # "" = written by the understanding; else the person who set it (kept on the next understanding of that person).
    set_by: Mapped[str] = mapped_column(String(320), default="", server_default="")
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")  # why "not applicable", or the person's note


class SalesFact(WorkspaceScoped, Base):
    """A fact or timeline event of one assessment, with the source and the exact words it rests on."""
    __tablename__ = "sales_facts"
    __table_args__ = (Index("ix_sales_facts_ws_assessment", "workspace_id", "assessment_id", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assessment_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_assessments.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="fact")  # fact | timeline
    # explicit | user_context | inference | conflicting
    category: Mapped[str] = mapped_column(String(16), default="explicit")
    text: Mapped[str] = mapped_column(Text, default="")
    day: Mapped[str] = mapped_column(String(10), default="", server_default="")  # YYYY-MM-DD for timeline events
    source_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_sources.id", ondelete="SET NULL"), nullable=True)
    quote: Mapped[str] = mapped_column(Text, default="", server_default="")
    position: Mapped[int] = mapped_column(Integer, default=0)


class SalesDigest(WorkspaceScoped, Base):
    """The passages of one long source chosen as evidence, cached by the source's text hash (a changed text is read
    again). Passages are copied verbatim, so quotes from them are still found in the original."""
    __tablename__ = "sales_digests"
    __table_args__ = (UniqueConstraint("workspace_id", "source_id", "text_hash", name="uq_sales_digests_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_sources.id", ondelete="CASCADE"), index=True)
    text_hash: Mapped[str] = mapped_column(String(64))
    passages: Mapped[list] = mapped_column(JSON, default=list)  # [{"start", "text"}]
    model: Mapped[str] = mapped_column(String(120), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SalesIssue(WorkspaceScoped, Base):
    """A repeated preparation problem of one deal and step, grouped by its message with times, ids and long numbers
    masked (`EX-…` ticket). A later success of the same step resolves it."""
    __tablename__ = "sales_issues"
    __table_args__ = (
        UniqueConstraint("workspace_id", "fingerprint", name="uq_sales_issues_fingerprint"),
        Index("ix_sales_issues_ws_state", "workspace_id", "state", "last_seen"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # NULL = the workspace's own (a HubSpot pull has no single deal).
    deal_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sales_deals.id", ondelete="CASCADE"), index=True, nullable=True)
    step: Mapped[str] = mapped_column(String(20))
    fingerprint: Mapped[str] = mapped_column(String(64))
    ticket: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(10), default="platform")  # setup | service | platform
    retryable: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(10), default="open")  # open | resolved
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    attempts: Mapped[list] = mapped_column(JSON, default=list)  # last 20 [{"run_id", "at", "message"}]
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

# Which column records the signed-in user on each model.
OWNER_COLUMNS = {
    DailyNote: "created_by_user_id", Prd: "created_by_user_id", Prototype: "created_by_user_id",
    MarketingCampaign: "created_by_user_id", AvatarVideo: "created_by_user_id", CopilotPlan: "created_by_user_id",
    Run: "created_by_user_id", LlmUsage: "user_id", CopilotMessage: "user_id", AuditEvent: "actor_user_id",
    WorkspaceRole: "created_by_user_id", CodebaseAsk: "created_by_user_id",
    SalesDeal: "created_by_user_id", SalesTask: "created_by_user_id", SalesInteraction: "created_by_user_id",
    SalesSource: "created_by_user_id", SalesUpload: "created_by_user_id", SalesAssessment: "created_by_user_id", SalesPlan: "created_by_user_id", SalesOutcome: "created_by_user_id",
    SalesSuppression: "created_by_user_id", SalesKnowledgeRoot: "created_by_user_id", SalesFolder: "created_by_user_id",
    SalesAsset: "created_by_user_id",
    BrandVoice: "created_by_user_id",
}


def _stamp_owner(_mapper, _connection, target) -> None:
    """New rows take the signed-in user (from the request, or the run that started the work)."""
    from app import context

    user_id = getattr(context.current(), "user_id", None)
    column = OWNER_COLUMNS.get(type(target))
    if user_id and column and getattr(target, column, None) is None:
        setattr(target, column, user_id)


for _model in OWNER_COLUMNS:
    event.listen(_model, "before_insert", _stamp_owner)


# Error text people read is always polished (app/failures.py): raw errors become incidents for the team.
from app.failures import install_guard  # noqa: E402

install_guard()
