import { httpJson } from "@/lib/http";
import type { AccessMap, CatalogueSection, Level } from "@/app/access";

/** Role tiers for workspace administration: owner > admin > every other role (Sales, Marketing, Product, Member, custom). */
export type Role = "owner" | "admin" | "member";
/** A member's role key: `owner`, `admin`, `sales`, `marketing`, `product`, `member` or `custom:<id>` (backend/app/access.py). */
export type RoleKey = string;

/** A role with its level per module (GET /api/roles, GET /api/members). */
export type WorkspaceRole = {
  key: RoleKey;
  label: string;
  description: string;
  builtin: boolean;
  /** Owner or Admin: only owners give or take these. */
  admin: boolean;
  access: AccessMap;
  members: number;
};
export type RolesResponse = { roles: WorkspaceRole[]; catalogue: CatalogueSection[]; levels: Level[]; can_manage: boolean };
export type RoleInput = { name: string; description: string; access: Record<string, Level> };

export type WorkspaceSummary = {
  id: number;
  slug: string;
  name: string;
  kind: "personal" | "organization";
  role: RoleKey | "";
  timezone: string;
  /** The market's locale for dates and numbers ("en-IN", "de-DE"). */
  locale?: string;
  product_name: string;
  company_name: string;
  onboarded: boolean;
  /** Marketing-only mode (AC-4479): product-management modules hidden. Set by internal staff only. */
  marketing_only?: boolean;
  /** The Sales section (default on). Set by internal staff only; absent means on. */
  sales_enabled?: boolean;
  created_at: string | null;
};

/** Mirrors backend/app/permissions.py (class P). */
export type Permission =
  | "content.write" | "sync.personal" | "marketing.manage" | "publish.approve" | "media.create" | "comms.manage"
  | "marketwatch.manage" | "codebase.manage" | "pipelines.run" | "pipelines.configure" | "connections.manage"
  | "repos.manage" | "workspace.settings" | "people.manage" | "audit.read" | "members.invite" | "members.remove"
  | "members.roles" | "account.self" | "sales.manage" | "sales.admin" | "roles.manage" | "brand.manage";

export type Me = {
  user: { id: number; email: string; name: string; avatar_url: string };
  workspace: WorkspaceSummary;
  role: RoleKey;
  /** The role's name ("Sales", a custom role's name). */
  role_label?: string;
  /** What this member may do in this workspace (backend/app/permissions.py). */
  permissions: Permission[];
  /** Level per module (backend/app/access.py); owners and admins manage everything. */
  access?: AccessMap;
  workspaces: WorkspaceSummary[];
  auth_mode: "local" | "native";
  /** Internal staff in another workspace (support access); `role` is their internal role. */
  support?: boolean;
  /** Can AI work run here: the workspace's own AI models are set up (Default model and its key). */
  ai?: { ready: boolean; problem: string };
  /** Internal console permissions, inside the internal workspace only. */
  internal?: InternalPermission[];
};

export type ModelChoice = { id: string; label: string };
export type InternalPermission = "internal.view" | "internal.manage" | "internal.db" | "internal.secrets";
export type SignupRules = { personal: string[]; disposable: string[]; extra: string[]; updated_at: string | null };
/** A server setting the internal console manages (backend app/platform_config.py). Secrets: `value` is always null. */
export type ServerSetting = {
  key: string; group: string; label: string; help: string; kind: "text" | "number" | "secret"; secret: boolean;
  test: "" | "google" | "alert"; source: "console" | "env" | "default"; value: string | number | null; set: boolean;
  updated_at: string | null; updated_by: string;
  /** The server's environment also has a value (the console value overrides it while it exists). */
  env_set: boolean;
};

export type Profile = {
  product_name: string;
  company_name: string;
  product_description: string;
  website: string;
  industries: string;
  tone: string;
  /** What every film must or must not do, in plain words. */
  film_rules: string;
  /** Other rules for the PMM: what is worth marketing, in plain words (the discovery judge reads it). */
  launch_rules: string;
  /** How strict the PMM is: strict | balanced | broad ("" = balanced). */
  marketing_bar: string;
  /** Kinds of changes always worth marketing, one per line. */
  marketing_always: string;
  /** Kinds of changes never worth marketing, one per line (short lines also filter feature names). */
  marketing_never: string;
  pm_personas: string;
  project_keywords: string;
  jira_allowed_projects: string;
  jira_scope_rules: string;
  support_email: string;
  newsletter_sender: string;
  competitor_focus: string;
  product_modules: string;
  brand_rules: string;
  banned_words: string;
  product_names: string;
  brand: Record<string, string>;
  data_branch: string;
  prototype_kit: string;
  standup_hour: number;
  standup_nudge_minute: number;
};

export type OnboardingStep = { id: "profile" | "connections" | "repository" | "people"; label: string; done: boolean };
export type WorkspaceDetail = WorkspaceSummary & {
  /** Only these email domains may be invited (empty: any). */
  allowed_email_domains?: string[];
  profile: Profile;
  onboarding: { steps: OnboardingStep[]; complete: boolean; dismissed: boolean };
  /** Competitor packs shipped with this install, for Settings → Profile → Market watch. */
};

export type ProviderField = {
  key: string;
  label: string;
  kind: "text" | "secret" | "url" | "email" | "number" | "bool" | "select" | "json" | "textarea" | "model";
  secret: boolean;
  required: boolean;
  placeholder: string;
  help: string;
  default: unknown;
  options: string[];
  advanced: boolean;
};

export type ConnectionStatus = "connected" | "error" | "untested" | "incomplete" | "disconnected";
export type ConnectionView = {
  provider: string;
  name: string;
  connected: boolean;
  status: ConnectionStatus;
  last_verified_at: string | null;
  last_error: string;
  updated_at?: string | null;
  updated_by?: string;
  config?: Record<string, unknown>;
  secrets?: Record<string, { set: boolean; hint: string }> | Record<string, Record<string, string>>;
  verified?: Record<string, unknown>;
  personal?: boolean;
};

export type Provider = {
  id: string;
  name: string;
  category: string;
  description: string;
  help_url: string;
  custom_ui: string;
  multiple: boolean;
  used_by: string[];
  fields: ProviderField[];
  connections: ConnectionView[];
  /** Jira, Cliq, SMTP, Fireflies and Google Calendar: each member connects their own account; nobody else sees or uses it. */
  personal?: boolean;
  /** Whether you may change it: your own personal connections always, shared ones with connections.manage. */
  can_edit?: boolean;
  /** Which part of the product uses it (Settings → Connections groups by it). */
  area?: ConnectionArea;
  /** Why this server cannot offer it yet ("" when it can): Google Calendar needs the platform's OAuth client. */
  unavailable?: string;
};

export type ConnectionArea = "shared" | "marketing" | "sales" | "product";

export type ConnectionsResponse = { providers: Provider[]; can_edit: boolean; cliq_redirect_uri: string; google_app_redirect_uri?: string };
export type TestOutcome = { ok: boolean; message: string; details?: Record<string, unknown> };

/** Why a run failed, for people (backend app/failures.py): never the raw error. */
export type RunFailure = {
  category: "setup" | "service" | "platform";
  code: string;
  message: string;
  action_label: string;
  action_href: string;
  retryable: boolean;
};

export type RunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type RunStep = { status?: string; ok?: boolean; error?: string; [key: string]: unknown };
export type Run = {
  id: number;
  kind: string;
  pipeline_id: string;
  pipeline_name?: string;
  task: string;
  status: RunStatus;
  trigger: "manual" | "schedule" | "chained" | string;
  started_by: string;
  params: Record<string, unknown>;
  steps: Record<string, RunStep>;
  result: Record<string, unknown> & { failure?: RunFailure };
  error: string;
  attempts: number;
  cancel_requested: boolean;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_s: number | null;
};
export type RunLog = { at: string; level: string; message: string };
export type RunDetail = Run & { logs: RunLog[]; cost: Record<string, unknown>; children: Run[] };

export type PipelineStatus = "ready" | "needs_connection" | "connection_error" | "queued" | "running";
export type SettingField = { key: string; label: string; kind: "text" | "number" | "bool" | "select" | "textarea"; default: unknown; help: string; options: string[] };
export type Pipeline = {
  id: string;
  name: string;
  category: "system" | "product" | "marketing" | "sales" | "knowledge";
  category_label: string;
  description: string;
  output: string;
  icon: string;
  requires: string[];
  optional: string[];
  runnable: boolean;
  interactive: boolean;
  /** Runs per member with their own Jira/Cliq; a schedule starts one run for each connected member. */
  personal?: boolean;
  /** Loop starts it once a day by itself while it is on (Storage cleanup). It has no schedule of its own. */
  auto_daily?: boolean;
  status: PipelineStatus;
  readiness: { status: string; missing: string[]; failing: string[]; optional_missing: string[] };
  steps: string[];
  chain: string[];
  settings_schema: SettingField[];
  settings: Record<string, unknown>;
  enabled: boolean;
  schedule: string;
  default_schedule: string;
  schedule_enabled: boolean;
  last_fired_at: string | null;
  next_run_at: string | null;
  last_run: { id: number; status: RunStatus; trigger: string; created_at: string | null; finished_at: string | null; error: string } | null;
};
/** One job in "Sync everything" (pipeline `daily-sync`). `included` only decides if Sync everything runs it; the
 * job's own setting (Off, Manual only or a schedule) does not change. */
export type SyncJob = { id: string; included: boolean };
/** The Sync everything list: its jobs in Loop's fixed run order (included or not), and the jobs that can still join. */
/** `order`: every sync job shown here, in Loop's run order (the panel's daily schedules); older APIs omit it. */
export type SyncEverything = { jobs: SyncJob[]; addable: string[]; order?: string[] };
export type PipelinesResponse = {
  pipelines: Pipeline[];
  categories: Record<string, string>;
  can_edit: boolean;
  can_run?: boolean;
  timezone: string;
  /** The jobs of Sync everything (Settings → Pipelines → Sync). Read it through lib/sync-jobs.ts. */
  sync_everything?: SyncEverything;
  /** The ids of `sync_everything.jobs`, included or not, in run order. Kept for older clients; an older API sends
   * only this list (the five sync components, all included). */
  sync_components?: string[];
};

export type Branch = {
  name: string;
  sha: string;
  committed_at: string;
  message: string;
  merged: boolean;
  merged_at: string;
  is_default: boolean;
  is_product: boolean;
  is_release: boolean;
  indexed: boolean;
};
export type FetchStatus = "never" | "ok" | "auth_failed" | "remote_blocked" | "not_found" | "checkout_failed" | "error" | string;
export type Repository = {
  id: number;
  name: string;
  provider: string;
  remote_url: string;
  connection_id: number | null;
  mode: "managed" | "local";
  local_path: string;
  default_branch: string;
  product_branch: string;
  release_pattern: string;
  merge_format: string;
  path_scopes: string[];
  mainline_path_scopes: string[];
  ui_path: string;
  /** On: the sync (code, daily releases, feature discovery and its Sheet tab) runs on it. New repositories start off. */
  tracked: boolean;
  sheet_tab_id: number | null;
  checkout_path: string;
  checkout_ready: boolean;
  mirror_ready: boolean;
  last_fetch_at: string | null;
  last_fetch_status: FetchStatus;
  last_fetch_error: string;
  indexed_branches: string[];
  branch_count: number;
  created_at: string | null;
  branches?: Branch[];
  sync_run: Run | null;
};
export type RepositoriesResponse = {
  repositories: Repository[];
  credentials: { id: number; provider: string; name: string; status: string }[];
  egress_ip: string;
  providers: string[];
  merge_formats: string[];
  local_allowed: boolean;
  can_edit: boolean;
};
export type RepositoryInput = Partial<Pick<Repository, "name" | "provider" | "remote_url" | "connection_id" | "mode" | "local_path" | "default_branch" | "product_branch" | "release_pattern" | "merge_format" | "ui_path" | "tracked">> & { path_scopes?: string[] | string; mainline_path_scopes?: string[] | string };

export type Person = {
  id: number;
  name: string;
  short: string;
  email: string;
  jira_account_id: string;
  cliq_user_id: string;
  cliq_chat_id: string;
  role: string;
  team: string;
  aliases: string[];
  active: boolean;
  notes: string;
};
export type Member = { id: number; user_id: number; email: string; name: string; avatar_url: string; role: RoleKey; role_label?: string; you: boolean; joined_at: string | null; last_seen_at: string | null };
export type PendingInvitation = { id: number; email: string; role: RoleKey; expires_at: string | null };
export type MembersResponse = { members: Member[]; invitations: PendingInvitation[]; roles: WorkspaceRole[]; can_invite: boolean; allowed_email_domains?: string[] };
export type AuditEvent = { id: number; action: string; target: string; actor: string; detail: Record<string, unknown>; at: string | null };
export type BrandStem = "logo-light" | "logo-dark" | "mark" | "wordmark" | "icon";
/** in_use: what artifacts use for the logo: an upload or a text wordmark. */
export type BrandAssets = { assets: Record<BrandStem, { uploaded: boolean; in_use?: "uploaded" | "text"; updated_at: string | null; accepts: string[] }> };

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });
const live: RequestInit = { cache: "no-store" };

/** Your own settings in this workspace (Settings → Your briefing). */
export type Preferences = {
  briefing_cliq: boolean;
  briefing_email: boolean;
  briefing_email_to: string;
  /** Other names people call you in chat without tagging you (comma separated). */
  pm_cliq_mentions: string;
};
/** What the briefing knows about you without you typing it. */
export type DetectedIdentity = { name: string; cliq_user_id: string; cliq_name: string };

export type InternalWorkspace = {
  /** AC-4622: the "About you" answers from self-serve sign-up, as labels (empty for other workspaces). */
  signup?: { role?: string; company_size?: string; reasons?: string[]; heard_from?: string };
  id: number;
  slug: string;
  name: string;
  internal: boolean;
  members: number;
  owners: string[];
  invited_owner: string;
  marketing_only: boolean;
  /** The Sales section; absent (older API) means on. */
  sales_enabled?: boolean;
  last_seen_at: string | null;
  tokens_30d: number;
  storage_bytes: number;
  created_at: string | null;
};
export type InternalUser = { id: number; email: string; name: string; workspaces: { workspace: string; role: RoleKey }[]; last_seen_at: string | null; created_at: string | null };
export type DbQueryResult = { columns: string[]; rows: unknown[][]; row_count: number; truncated: boolean; duration_ms: number };
export type DbQueryLogRow = { id: number; email: string; sql: string; status: string; row_count: number; duration_ms: number; error: string; created_at: string | null };

export const platform = {
  me: () => httpJson<Me>("/api/me", live),
  createWorkspace: (name: string, timezone?: string) => httpJson<WorkspaceSummary>("/api/workspaces", { method: "POST", ...json({ name, timezone }) }),
  workspace: () => httpJson<WorkspaceDetail>("/api/workspace", live),
  saveWorkspace: (patch: { name?: string; timezone?: string; profile?: Partial<Profile>; allowed_email_domains?: string[] }) => httpJson<WorkspaceDetail>("/api/workspace", { method: "PATCH", ...json(patch) }),
  dismissOnboarding: () => httpJson<{ ok: boolean }>("/api/workspace/onboarding/dismiss", { method: "POST" }),
  brand: () => httpJson<BrandAssets>("/api/workspace/brand", live),
  uploadBrand: (stem: BrandStem, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return httpJson<BrandAssets>(`/api/workspace/brand/${stem}`, { method: "PUT", body });
  },
  removeBrand: (stem: BrandStem) => httpJson<BrandAssets>(`/api/workspace/brand/${stem}`, { method: "DELETE" }),

  connections: () => httpJson<ConnectionsResponse>("/api/connections", live),
  saveConnection: (provider: string, values: Record<string, unknown>, options: { clear?: string[]; name?: string; test?: boolean } = {}) =>
    httpJson<{ connection: ConnectionView; test: TestOutcome | null }>(`/api/connections/${provider}`, { method: "PUT", ...json({ values, clear: options.clear || [], name: options.name || "default", test: options.test ?? true }) }),
  /** The models (or HeyGen avatar engines) this connection can use, loaded live from the provider with the workspace's
   * own key. AI models: `llm_provider` names a saved provider. Voice/avatar: `values` may hold a key typed but not saved. */
  listModels: (provider: string, body: { values?: Record<string, unknown>; llm_provider?: string; name?: string } = {}) =>
    httpJson<{ models: ModelChoice[] }>(`/api/connections/${provider}/models`, { method: "POST", ...json(body) }),
  testConnection: (provider: string, name = "default") => httpJson<TestOutcome & { connection: ConnectionView }>(`/api/connections/${provider}/test?name=${encodeURIComponent(name)}`, { method: "POST" }),
  disconnect: (provider: string, name = "default") => httpJson<{ ok: boolean }>(`/api/connections/${provider}?name=${encodeURIComponent(name)}`, { method: "DELETE" }),
  cliqAuthorize: () => httpJson<{ url: string; redirect_uri: string }>("/api/connections/cliq/authorize", live),
  /** Connect with Google (Google Calendar, personal): Google's sign-in address with a one-time signed state. */
  /** Connect with Google for a personal Google integration (google_calendar, gmail). */
  googleAuthorize: (provider: string) => httpJson<{ url: string }>(`/api/connections/${encodeURIComponent(provider)}/authorize`, { method: "POST" }),

  pipelines: () => httpJson<PipelinesResponse>("/api/pipelines", live),
  pipeline: (id: string) => httpJson<Pipeline & { runs: Run[] }>(`/api/pipelines/${id}`, live),
  updatePipeline: (id: string, patch: { enabled?: boolean; schedule?: string; schedule_enabled?: boolean; settings?: Record<string, unknown> }) =>
    httpJson<Pipeline>(`/api/pipelines/${id}`, { method: "PATCH", ...json(patch) }),
  runPipeline: (id: string, params: Record<string, unknown> = {}) => httpJson<Run>(`/api/pipelines/${id}/run`, { method: "POST", ...json({ params }) }),
  /** Puts a job in Sync everything (added when it is not in the list yet) and turns its Included switch on or off. */
  setSyncJob: (id: string, included: boolean) =>
    httpJson<{ sync_everything: SyncEverything }>(`/api/pipelines/daily-sync/jobs/${encodeURIComponent(id)}`, { method: "PUT", ...json({ included }) }),
  /** Takes a job out of Sync everything. Its own schedule keeps running. */
  removeSyncJob: (id: string) =>
    httpJson<{ sync_everything: SyncEverything }>(`/api/pipelines/daily-sync/jobs/${encodeURIComponent(id)}`, { method: "DELETE" }),

  runs: (filter: { pipeline?: string; status?: string; limit?: number; before?: number } = {}) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(filter)) if (value) query.set(key, String(value));
    const suffix = query.toString() ? `?${query}` : "";
    return httpJson<{ runs: Run[]; next_before: number | null }>(`/api/runs${suffix}`, live);
  },
  run: (id: number) => httpJson<RunDetail>(`/api/runs/${id}`, live),
  cancelRun: (id: number) => httpJson<Run>(`/api/runs/${id}/cancel`, { method: "POST" }),
  retryRun: (id: number) => httpJson<Run>(`/api/runs/${id}/retry`, { method: "POST" }),

  repositories: () => httpJson<RepositoriesResponse>("/api/repositories", live),
  repository: (id: number) => httpJson<Repository>(`/api/repositories/${id}`, live),
  addRepository: (body: RepositoryInput) => httpJson<Repository>("/api/repositories", { method: "POST", ...json(body) }),
  editRepository: (id: number, body: RepositoryInput) => httpJson<Repository>(`/api/repositories/${id}`, { method: "PATCH", ...json(body) }),
  removeRepository: (id: number) => httpJson<{ ok: boolean }>(`/api/repositories/${id}`, { method: "DELETE" }),
  syncRepository: (id: number) => httpJson<Run>(`/api/repositories/${id}/sync`, { method: "POST" }),
  testRepository: (id: number) => httpJson<{ ok: boolean; status: string; message: string; egress_ip: string }>(`/api/repositories/${id}/test`, { method: "POST" }),
  branches: (id: number, options: { refresh?: boolean; q?: string } = {}) =>
    httpJson<{ branches: Branch[]; product_branch: string; release_pattern: string; last_fetch_at: string | null; last_fetch_status: FetchStatus; last_fetch_error: string }>(
      `/api/repositories/${id}/branches?refresh=${options.refresh ? "true" : "false"}&q=${encodeURIComponent(options.q || "")}`,
      live,
    ),

  people: () => httpJson<{ people: Person[]; roles: string[] }>("/api/people", live),
  addPerson: (body: Partial<Person>) => httpJson<Person>("/api/people", { method: "POST", ...json(body) }),
  editPerson: (id: number, body: Partial<Person>) => httpJson<Person>(`/api/people/${id}`, { method: "PATCH", ...json(body) }),
  removePerson: (id: number) => httpJson<{ ok: boolean }>(`/api/people/${id}`, { method: "DELETE" }),

  members: () => httpJson<MembersResponse>("/api/members", live),
  changeRole: (id: number, role: RoleKey) => httpJson<{ ok: boolean }>(`/api/members/${id}`, { method: "PATCH", ...json({ role }) }),
  removeMember: (id: number) => httpJson<{ ok: boolean }>(`/api/members/${id}`, { method: "DELETE" }),
  /** One owner per workspace: the member becomes the owner and the owner becomes an admin. */
  transferOwnership: (id: number) => httpJson<{ ok: boolean }>(`/api/members/${id}/transfer-ownership`, { method: "POST" }),
  leaveWorkspace: () => httpJson<{ ok: boolean }>("/api/members/leave", { method: "POST" }),
  preferences: () => httpJson<{ preferences: Preferences; detected: DetectedIdentity }>("/api/me/preferences", live),
  savePreferences: (values: Partial<Preferences>) => httpJson<{ preferences: Preferences }>("/api/me/preferences", { method: "PUT", ...json({ values }) }),
  /** Signed in, before a workspace. */
  session: () => httpJson<{ user: { id: number; email: string; name: string }; auth_mode: "local" | "native"; workspaces: number; can_create_workspace: boolean }>("/api/session", live),
  /** Open a workspace by its address or name; 404 when it does not exist or is not yours. */
  enterWorkspace: (workspace: string) =>
    httpJson<{ slug: string; organization_id: string | null; name: string }>("/api/workspaces/enter", { method: "POST", ...json({ workspace }) }),
  invite: (email: string, role: RoleKey) => httpJson<{ ok: boolean; id?: number; email_sent?: boolean }>("/api/members/invite", { method: "POST", ...json({ email, role }) }),
  cancelInvite: (id: number) => httpJson<{ ok: boolean }>(`/api/members/invitations/${id}`, { method: "DELETE" }),
  resendInvite: (id: number) => httpJson<{ ok: boolean; email_sent?: boolean }>(`/api/members/invitations/${id}/resend`, { method: "POST" }),
  storage: () => httpJson<StorageUsage>("/api/workspace/storage", live),
  /** Roles per section and module (Settings → Members & roles). */
  roles: () => httpJson<RolesResponse>("/api/roles", live),
  createRole: (body: RoleInput) => httpJson<WorkspaceRole>("/api/roles", { method: "POST", ...json(body) }),
  /** `key` is the role's key (`custom:<id>`). */
  updateRole: (key: RoleKey, body: RoleInput) => httpJson<WorkspaceRole>(`/api/roles/${customId(key)}`, { method: "PUT", ...json(body) }),
  deleteRole: (key: RoleKey) => httpJson<{ deleted: boolean }>(`/api/roles/${customId(key)}`, { method: "DELETE" }),
  /** Internal console (internal workspace only). */
  internal: {
    overview: () => httpJson<{ workspaces: InternalWorkspace[]; permissions: InternalPermission[]; db_console: boolean }>("/api/internal/overview", live),
    users: () => httpJson<{ users: InternalUser[] }>("/api/internal/users", live),
    createWorkspace: (body: { name: string; slug: string; owner_email: string; marketing_only: boolean; sales_enabled: boolean }) =>
      httpJson<{ ok: boolean; id: number; slug: string }>("/api/internal/workspaces", { method: "POST", ...json(body) }),
    setMarketingOnly: (id: number, marketingOnly: boolean) =>
      httpJson<{ ok: boolean; id: number; slug: string; marketing_only: boolean; sales_enabled?: boolean }>(`/api/internal/workspaces/${id}`, { method: "PATCH", ...json({ marketing_only: marketingOnly }) }),
    setSalesEnabled: (id: number, salesEnabled: boolean) =>
      httpJson<{ ok: boolean; id: number; slug: string; marketing_only: boolean; sales_enabled: boolean }>(`/api/internal/workspaces/${id}`, { method: "PATCH", ...json({ sales_enabled: salesEnabled }) }),
    /** AC-4621: email domains that cannot sign up or create a workspace (built-in lists + the extra ones staff add). */
    signupRules: () => httpJson<SignupRules>("/api/internal/signup-rules", live),
    saveSignupRules: (domains: string[]) => httpJson<SignupRules>("/api/internal/signup-rules", { method: "PUT", ...json({ domains }) }),
    /** Server settings changed without a deploy (console value first, else the server's env). */
    serverSettings: () => httpJson<{ settings: ServerSetting[] }>("/api/internal/platform-config", live),
    saveServerSetting: (key: string, value: string) =>
      httpJson<{ settings: ServerSetting[] }>(`/api/internal/platform-config/${encodeURIComponent(key)}`, { method: "PUT", ...json({ value }) }),
    clearServerSetting: (key: string) =>
      httpJson<{ settings: ServerSetting[] }>(`/api/internal/platform-config/${encodeURIComponent(key)}`, { method: "DELETE" }),
    testServerSetting: (key: string) =>
      httpJson<{ ok: boolean; message: string }>(`/api/internal/platform-config/${encodeURIComponent(key)}/test`, { method: "POST" }),
    db: () => httpJson<{ configured: boolean; max_rows: number; timeout_ms: number; history: DbQueryLogRow[] }>("/api/internal/db", live),
    query: (sql: string) => httpJson<DbQueryResult>("/api/internal/db/query", { method: "POST", ...json({ sql }) }),
  },
  audit: (offset = 0) => httpJson<{ events: AuditEvent[]; next_offset?: number | null }>(`/api/audit?offset=${offset}`, live),
};

/** The number in a custom role's key (`custom:12` → 12). */
export function customId(key: RoleKey): number {
  const match = /^custom:(\d+)$/.exec(key);
  if (!match) throw new Error("Built-in roles cannot be changed.");
  return Number(match[1]);
}

export const ACTIVE_RUN: RunStatus[] = ["queued", "running"];
export const isActive = (run?: { status: string } | null) => Boolean(run && (run.status === "queued" || run.status === "running"));

/** Generated files that reached Google Drive (storage cleanup's index). */
export type StorageUsage = { server_files: number; server_bytes: number; drive_only_files: number; drive_only_bytes: number };

/** The workspace's market (Settings → Product profile → Market). Empty values follow the country. */
export type MarketCountry = { code: string; name: string; phone_code: string; currency: string; id_document: string; languages: string[] };
export type WorkspaceMarket = {
  country: string; languages: string[]; currency: string; phone_code: string; id_document: string;
  in_use: { country: string; country_name: string; languages: string[]; currency: string; phone_code: string; id_document: string; locale: string };
  countries: MarketCountry[]; max_languages: number; can_edit: boolean;
};
export const marketApi = {
  get: () => httpJson<WorkspaceMarket>("/api/workspace/market", { cache: "no-store" }),
  save: (body: Pick<WorkspaceMarket, "country" | "languages" | "currency" | "phone_code" | "id_document">) =>
    httpJson<WorkspaceMarket>("/api/workspace/market", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
};
