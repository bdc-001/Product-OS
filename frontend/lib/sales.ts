import { workspaceLocale, workspaceZone } from "./workspace-time";
import { apiFetch, clearHttpCache, httpJson, peekGet } from "./http";

/** The Sales section's API (`/api/sales`, 404 when the workspace's Sales section is off). */

export type DealView = "active" | "paused" | "archived" | "all";
export type TaskView = "today" | "attention" | "upcoming" | "hold" | "done_today" | "done";
export type TaskChannel = "email" | "whatsapp" | "call" | "internal";
export type TaskStatus = "open" | "reviewed" | "held" | "superseded" | "done" | "sent" | "skipped";
export type InteractionKind = "note" | "call" | "meeting" | "email" | "reply";

export const TASK_CHANNELS: [TaskChannel, string][] = [["email", "Email"], ["whatsapp", "WhatsApp"], ["call", "Call"], ["internal", "Internal"]];
export const INTERACTION_KINDS: [InteractionKind, string][] = [["note", "Note"], ["call", "Call"], ["meeting", "Meeting"], ["email", "Email sent"], ["reply", "Reply received"]];
export const channelLabel = (value: string) => TASK_CHANNELS.find(([key]) => key === value)?.[1] || value;
export const interactionLabel = (value: string) => INTERACTION_KINDS.find(([key]) => key === value)?.[1] || value;
/** A plan step's topic (`topic_type`) in plain words. */
export const TOPIC_LABELS: Record<string, string> = {
  deal_progress: "Deal progress", product_education: "Product education", feature_update: "Feature update", event_insight: "Event insight",
  industry_insight: "Industry insight", customer_story: "Customer story", relationship: "Relationship",
};
export const topicLabel = (value?: string) => (value ? TOPIC_LABELS[value] || value.replace(/_/g, " ") : "");

export type ConnectionState = { connected: boolean; tested: boolean };
export type SalesOverview = {
  counts: Record<DealView, number>;
  task_counts: { today: number; overdue: number; upcoming: number; done: number; attention?: number; hold?: number; done_today?: number };
  stages: string[];
  owners: string[];
  hubspot: ConnectionState;
  fireflies: ConnectionState;
  google_calendar?: ConnectionState;
  gmail?: ConnectionState;
  google_app?: ConnectionState;
  /** Found items waiting for a person to say which deal they belong to. */
  to_review?: number;
  config: { configured: boolean; pipeline_label: string; stage_labels: string[]; stages?: { id: string; label: string }[] };
};

export type NextTask = { id: number; title: string; due_date: string | null; channel: TaskChannel };
export type DealRow = {
  id: number;
  name: string;
  company: string;
  use_case: string;
  stage: string;
  owner_name: string;
  owner_email: string;
  milestone: string;
  paused: boolean;
  archived: boolean;
  hubspot_deal_id: string | null;
  /** "hubspot": the stage is HubSpot's (changes there, arrives with the next pull); "loop": set in Loop. */
  stage_source?: "hubspot" | "loop";
  hubspot_url: string;
  contact_count: number;
  /** From the HubSpot snapshot (empty/null for deals added by hand). */
  amount: string;
  currency: string;
  /** `YYYY-MM-DD`. */
  close_date: string | null;
  /** HubSpot's own last change (ISO). */
  last_modified: string | null;
  open_tasks: number;
  next_task: NextTask | null;
  created_at: string;
  updated_at: string;
};

export type Contact = {
  id: number; name: string; email: string; phone: string; mobile?: string; role: string; department?: string; linkedin: string;
  hubspot_contact_id: string | null;
  /** The person agreed to WhatsApp messages (a phone number alone is not consent). */
  whatsapp_consent?: boolean;
  /** No longer on the HubSpot deal. */
  removed_from_crm?: boolean;
  edited_fields?: string[];
};
export type ContactInput = { name: string; email?: string; phone?: string; mobile?: string; role?: string; department?: string; linkedin?: string; whatsapp_consent?: boolean };

/** One entry of a deal's decision trail (GET /sales/deals/{id}/history), newest first. */
export type DealHistoryEvent = { id: number; action: string; by: string; detail: Record<string, unknown>; at: string | null };

export type SalesTask = {
  id: number;
  deal_id: number;
  deal_name: string;
  company: string;
  title: string;
  channel: TaskChannel;
  /** `YYYY-MM-DD` (a calendar day, no time zone). */
  due_date: string | null;
  owner_name: string;
  status: TaskStatus;
  body: string;
  note: string;
  completed_at: string | null;
  overdue: boolean;
  created_at: string;
  /* Outreach plan steps (phase 4); manual tasks have origin "person". */
  owner_email?: string;
  kind?: "external" | "internal";
  origin?: "person" | "plan";
  plan_id?: number | null;
  sender_role?: "" | "salesperson" | "founder" | "marketing";
  recipient_name?: string;
  recipient_email?: string;
  recipient_phone?: string;
  subject?: string;
  cta?: string;
  purpose?: string;
  topic_type?: string;
  content_approach?: string;
  day?: number;
  trigger?: string;
  reason?: string;
  conditions?: string;
  do_not_send?: string;
  dependencies?: string;
  branches?: string;
  recipient_confirmed?: boolean;
  conditions_confirmed?: boolean;
  dependencies_confirmed?: boolean;
  evidence?: { source_id: number; quote: string }[];
  attachments?: number[];
  coordination?: string[];
  reviewed?: boolean;
  hold_reason?: string;
  reported_text?: string;
  reported_at?: string | null;
  batch_review?: boolean;
  ends_sequence?: boolean;
  version?: number;
  history?: { at: string; event: string; by: string; note: string }[];
  /** Why it cannot be reviewed or copied now (null when not computed or not open). */
  readiness?: string[] | null;
  /** The deal's revision when this was read: sent back with every action (409 when someone changed the deal). */
  deal_revision?: number | null;
};
export type AttentionItem = { key: string; deal_id: number; deal_name: string; company: string; kind: string; title: string; detail: string; priority: number; owner_name: string; owner_email: string; reviewed_today: boolean };
export type OutcomeType = "reply" | "conversation" | "no_response" | "defer" | "opt_out" | "rejected";
export const OUTCOME_TYPES: [OutcomeType, string][] = [["reply", "The customer replied"], ["conversation", "We spoke"], ["no_response", "No response"], ["defer", "Defer to a later date"], ["opt_out", "Opted out"], ["rejected", "Said no"]];
export type RoleKey = "salesperson" | "founder" | "marketing";
export type OutreachSettings = {
  horizon_days: number; max_touches: number; batch_size: number; due_time: string; founder_enabled: boolean;
  /** Touches without a reply before the owner decides (1-5, default 2). */
  silence_limit?: number;
  marketing_permission: "unknown" | "allowed" | "not_allowed"; signature: string; global_pause: boolean; start_date?: string;
  roles: Record<RoleKey, { label: string; name?: string; email?: string; whatsapp?: string }>;
};
export type PlanView = {
  deal_id: number; revision: number; stopped: string; nurture_stopped: boolean; next_batch_requested: boolean;
  plan: null | { id: number; version: number; batch_number: number; start_date: string; end_date: string; batch_size: number; max_touches: number; reason: string; decision_brief: Record<string, string | string[]>; omitted: { title: string; reason: string }[]; created_at: string };
  batch: { plan_id: number | null; batch_number?: number; external: number; accounted: number; completed: boolean; outstanding: number[]; window_ended?: boolean };
  personal_touches_left: number;
  steps: SalesTask[]; history: SalesTask[];
  outcomes: { id: number; type: string; note: string; occurred_at: string; review_date: string; task_id: number | null }[];
  settings: OutreachSettings; deal_settings: Partial<OutreachSettings>; run: RunState;
  queued?: RunState; note?: string;
};
export const resumeOutreach = (dealId: number, revision: number) => httpJson<PlanView>(`/api/sales/deals/${dealId}/resume`, { method: "POST", body: JSON.stringify({ revision }) });
export type LibraryFolder = { id: number; name: string; kind: "deal" | "shared" | "custom"; parent_id: number | null; deal_id: number | null; files: number };
export type LibraryFile = {
  id: number; folder_id: number; deal_id: number | null; title: string; description: string; filename: string; file_type: string; size: number;
  source: "upload" | "generated"; status: "draft" | "approved"; sharing: "internal" | "external"; review_date: string; version: number;
  approved_at: string | null; created_at: string; updated_at: string; shareable_problem: string;
  deal_name: string; uploaded_by: string;
};
export type LibrarySort = "updated" | "created" | "name";
export type LibraryView = { folder: LibraryFolder | null; path: { id: number; name: string }[]; folders: LibraryFolder[]; files: LibraryFile[]; next_offset: number | null };
export type KnowledgeView = {
  counts: Record<string, number>; last_refresh: string | null; configured: boolean; stale: boolean; service_account: string; categories: string[];
  roots: { id: number; drive_id: string; name: string; category: string; status: string; error: string; last_crawl_at: string | null; files: Record<string, number> }[];
  problems: { id: number; name: string; folder_path: string; status: string; error: string; url: string }[];
  run: RunState;
};
export const KNOWLEDGE_CATEGORIES: Record<string, string> = {
  product_features: "Product features", feature_update: "Release notes and updates", event_insight: "Events", customer_story: "Customer stories",
  product_education: "Product education", industry_insight: "Industry insight", other: "Other",
};

export type DealCheck = { id: number; state: string; trigger: string; summary: string; changes: Record<string, number>; created_at: string };
export type ImproveItem = {
  id: number; deal_id: number; deal_name: string; company: string; kind: "objection" | "knowledge_gap"; topic: string;
  customer_concern: string; response_observed: string; better_approach: string; missing_material: string; suggested_owner: string;
  confidence: number; usefulness: number; need_proof: { source_id: number; quote: string }; answer_proof: { source_id: number; quote: string };
  learning_title: string; asset_id: number | null; created_at: string;
};
export type ReminderRecipient = { id?: string; name: string; email: string; whatsapp: string; preferred_channel: "email" | "whatsapp"; scope: "own" | "team"; owner_name?: string; whatsapp_escalation?: boolean; enabled: boolean; snoozed_until?: string };
export type ReminderSettings = { enabled: boolean; time: string; weekdays_only: boolean; recipients: ReminderRecipient[] };
export type ReminderPreview = {
  recipient: ReminderRecipient & { id: string }; decision: string; reason: string; channel: string; subject: string; summary: string;
  fingerprint: string; items: { title: string; detail: string; url: string }[];
  last: { id: number; day: string; channel: string; status: string; error: string; created_at: string }[];
};
export type RemindersView = {
  settings: ReminderSettings; preview: ReminderPreview[]; whatsapp_ready: boolean;
  deliveries: { id: number; recipient: string; day: string; channel: string; status: string; error: string; items: number; trigger: string; resolved_note: string; created_at: string }[];
};

export type Suppression = { id: number; value: string; kind: string; reason: string; created_at: string };

export type TaskInput = {
  title?: string; channel?: TaskChannel; due_date?: string | null; owner_name?: string; body?: string; status?: "open" | "done" | "skipped"; note?: string;
  subject?: string; cta?: string; recipient_name?: string; recipient_email?: string; recipient_phone?: string; conditions?: string;
  do_not_send?: string; dependencies?: string; branches?: string; recipient_confirmed?: boolean; conditions_confirmed?: boolean;
  dependencies_confirmed?: boolean; version?: number; attachments?: number[]; owner_email?: string;
};

export type Interaction = { id: number; kind: InteractionKind; occurred_at: string; text: string; created_by: string; created_at: string };

export type HubspotSnapshot = {
  pipeline_label: string;
  stage_label: string;
  amount: string | number | null;
  currency: string;
  close_date: string | null;
  url: string;
  synced_at: string | null;
  description: string;
  deal_id?: string;
  last_modified?: string;
  owner_id?: string;
  companies?: { name: string; domain: string }[];
  /** Fields edited in Loop that HubSpot no longer overwrites. */
  kept_edits?: { field: string; loop: string; hubspot: string }[];
};

export type DealDetail = DealRow & {
  notes: string;
  hubspot: HubspotSnapshot | null;
  contacts: Contact[];
  tasks: SalesTask[];
  interactions: Interaction[];
};

export type DealInput = {
  name?: string;
  company?: string;
  use_case?: string;
  stage?: string;
  owner_name?: string;
  owner_email?: string;
  milestone?: string;
  notes?: string;
  paused?: boolean;
  archived?: boolean;
  /** Digits from the deal's HubSpot address; "" removes the link. */
  hubspot_deal_id?: string;
};
export type NewDeal = { name?: string; company: string; use_case: string; stage?: string; owner_name?: string; contact_name?: string; contact_email?: string; separate?: boolean };
export type DealMatch = { id: number; name: string; use_case: string; stage: string };

export type Option = { value: string; label: string };
export type SalesSettings = {
  /** The daily sync imports new deals found in the chosen stages (up to 200 a run). */
  auto_import?: boolean;
  pipeline_id: string;
  pipeline_label: string;
  stage_ids: string[];
  stage_options: Option[];
  pipeline_options: Option[];
  hubspot: ConnectionState & { account?: string };
  fireflies: ConnectionState & { account?: string };
  google_calendar?: ConnectionState & { account?: string };
  gmail?: ConnectionState & { account?: string };
  google_app?: ConnectionState;
};
export type FacetOption = { value: string; label: string; count: number };
/** owners: value "__unassigned__" is the deals without an owner. */
export type DealFacets = { total: number; stages: FacetOption[]; owners: FacetOption[] };
export type HubspotSchema = { portal_id: string | number | null; pipelines: (Option & { stages: Option[] })[] };
export type HubspotPreviewRow = {
  id: string;
  name: string;
  stage: string;
  owner_id: string;
  owner_name: string;
  amount: string | number | null;
  currency?: string;
  /** `YYYY-MM-DD`. */
  close_date?: string | null;
  /** ISO timestamps from HubSpot. */
  created_at?: string | null;
  last_modified?: string | null;
};
export type HubspotPreview = { total: number; tracked: number; rows: HubspotPreviewRow[]; owner_warning?: string; owners: { id: string; name: string }[] };
export type HubspotImport = { created: number; updated: number; deal_ids: number[]; skipped?: { id: string; reason: string }[]; prepared?: number[]; prepare_note?: string };

/* ── Filters ─────────────────────────────────────────────────────────────────────────────────── */

/** Opportunities: sort and filters beyond search, stage and owner. */
/* ── Evidence (docs/sales-deal-desk-plan.md, phase 2) ─────────────────────────────────────────── */

export type SourceStatus = "accepted" | "pending" | "rejected" | "retired";
export type SourceProvider = "calendar" | "fireflies" | "gmail" | "hubspot" | "upload" | "note";
export type SourcePerson = { email: string; name: string; internal: boolean };
export type OtherDeal = { source_id: number; deal_id: number; name: string; company: string; reason_label?: string; reason_detail?: string };
export type Source = {
  id: number;
  deal_id: number;
  provider: SourceProvider;
  provider_label: string;
  kind: "meeting" | "transcript" | "email" | "crm_activity" | "document" | "note";
  title: string;
  occurred_at: string | null;
  ends_at: string | null;
  upcoming: boolean;
  status: SourceStatus;
  reason: string;
  reason_label: string;
  reason_detail: string;
  status_reason: string;
  participants: SourcePerson[];
  direction: "inbound" | "outbound" | "unknown";
  snippet: string;
  url: string;
  found_by: string;
  decided_by: string;
  decided_at: string | null;
  created_at: string;
  text_cut: boolean;
  other_deals: OtherDeal[];
  /** Only from GET /sales/sources/{id}. */
  text?: string;
};
export type SourceCounts = Record<SourceStatus, number>;
export type ReviewItem = Source & { deals: OtherDeal[] };
export type RecoveryProvider = {
  provider: "calendar" | "fireflies" | "gmail" | "hubspot";
  label: string;
  status: "never" | "done" | "partial" | "failed" | "skipped" | "waiting";
  searched: { accounts?: string[]; queries?: string[]; read?: number; accepted?: number; pending?: number; updated?: number; already?: number; retired?: number; meetings?: number; checked?: number; found?: number };
  coverage: { complete?: boolean; warnings?: string[] };
  error: string;
  finished_at: string | null;
  next_check_at: string | null;
};
export type RunState = { id: number; status: string; error?: string; cancel_requested?: boolean; steps?: Record<string, { status?: string }>; started_at?: string | null; finished_at?: string | null } | null;
export type Recovery = {
  providers: RecoveryProvider[];
  run: RunState;
  counts: SourceCounts;
  my_connections: { google_calendar: boolean; gmail: boolean; fireflies: boolean };
  fireflies_budget: { plan: string; used_today: number; daily_limit: number | null; waiting_until: string | null } | null;
};
export type EvidenceUpload = {
  id: number; deal_id: number; filename: string; file_type: string; size: number;
  status: "queued" | "extracting" | "done" | "failed"; method: string; error: string; note: string;
  occurred_at: string | null; source_id: number | null; attempts: number; created_at: string;
  /** Queued or being read, but no run is working on it any more: offer Retry. */
  stalled?: boolean;
};
/** What "Add evidence" accepts (checked again by the server, by the file's bytes). */
export const EVIDENCE_ACCEPT = ".txt,.md,.pdf,.docx,.png,.jpg,.jpeg,.webp,.mp3,.m4a,.wav,.mp4,.webm,.mpeg,.mpga";
export const SOURCE_FILTERS: [SourceStatus | "all", string][] = [["accepted", "Evidence"], ["pending", "To review"], ["rejected", "Not this deal"], ["retired", "Retired"]];

/* ── Deal understanding (phase 3) ─────────────────────────────────────────────────────────────── */

export type Citation = { source_id: number; quote: string };
export type BeliefState = "strong" | "partial" | "weak" | "unknown" | "not_applicable";
export type Belief = {
  /** id, set_by and reason: from the belief editing API (older answers may not have them). */
  id?: number; person_id: number | null; dimension: string; state: BeliefState; confidence: string; missing: string; contradiction: string;
  intervention: string; evidence: Citation[];
  /** "" = written by the understanding; else who set it. */
  set_by?: string; reason?: string;
};
export type BeliefInput = { state: BeliefState; reason: string; evidence: Citation[] };
export type AiTestResult = { ok: boolean; model: string; seconds: number; problems: string[]; repairs?: number };
export type PrepareMode = "all" | "understand" | "regenerate" | "plan";
export type Person = {
  id: number; name: string; email: string; phone: string; linkedin: string; whatsapp_consent?: boolean;
  affiliation: "customer" | "partner" | "own_team" | "unknown"; role: string;
  buying_role: string; identity: "unconfirmed" | "owner-confirmed" | "source-verified";
  priorities: string; concerns: string; restrictions: string; relationship_owner: string;
  evidence: Citation[]; origin: "ai" | "person"; edited_fields: string[]; current: boolean; contact_id: number | null;
};
export type PersonInput = Partial<Omit<Person, "id" | "evidence" | "origin" | "edited_fields" | "current" | "contact_id">>;
export type SalesIssueRow = { id: number; ticket: string; deal_id: number; deal_name: string; step: string; message: string; category: string; retryable: boolean; state: string; occurrences: number; first_seen: string | null; last_seen: string | null; resolved_at: string | null };
export type Assessment = {
  id: number; version: number; status: "draft" | "accepted" | "stale" | "superseded"; stale_reason: string;
  relationship_state: string; decision: string; milestone: string; thesis: string;
  commercials: { text?: string; evidence?: Citation[] }; risks: { text: string; severity: string; evidence: Citation[] }[];
  unknowns: string[]; coverage: { digest?: boolean; sources?: number; passages?: number; dropped?: number; repairs?: number };
  model: string; created_at: string; accepted_at: string | null;
  beliefs: Belief[]; facts: { text: string; category: string; source_id: number | null; quote: string }[];
  timeline: { text: string; day: string; source_id: number | null; quote: string }[];
  sources: Record<string, { title: string; provider: string; occurred_at: string | null; status: string }>;
};
export type Understanding = {
  deal_id: number; dimensions: { id: string; label: string }[]; has_conversation: boolean; run: RunState;
  versions: { id: number; version: number; status: string; created_at: string }[];
  people: Person[]; issues: SalesIssueRow[]; assessment: Assessment | null;
};
export const BUYING_ROLES: [string, string][] = [["unknown", "Unknown"], ["decision_maker", "Decision maker"], ["economic_buyer", "Economic buyer"], ["champion", "Champion"], ["influencer", "Influencer"], ["evaluator", "Evaluator"], ["user", "User"], ["blocker", "Blocker"]];
export const AFFILIATIONS: [string, string][] = [["customer", "Customer"], ["partner", "Partner"], ["own_team", "Our team"], ["unknown", "Unknown"]];
export const IDENTITIES: [string, string][] = [["unconfirmed", "Not confirmed"], ["owner-confirmed", "Confirmed by the owner"], ["source-verified", "Verified from a source"]];
export const BELIEF_STATES: Record<BeliefState, string> = { strong: "Strong", partial: "Partial", weak: "Weak", unknown: "Unknown", not_applicable: "Not applicable" };

export type DealSort = "updated" | "close_date" | "amount" | "company";
export type DealCloseFilter = "" | "this_month" | "this_quarter" | "overdue" | "none";
export type DealFilters = { view?: DealView; q?: string; stage?: string; owner?: string; updated?: number; close?: DealCloseFilter };
export const DEAL_SORTS: [DealSort, string][] = [["updated", "Recently updated"], ["close_date", "Close date"], ["amount", "Amount, high to low"], ["company", "Company A–Z"]];
export const DEAL_UPDATED: [number, string][] = [[0, "Any time"], [7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"]];
export const DEAL_CLOSE: [DealCloseFilter, string][] = [["", "Any close date"], ["this_month", "This month"], ["this_quarter", "This quarter"], ["overdue", "Overdue"], ["none", "No close date"]];

/** Pull from HubSpot: filters applied in the HubSpot search itself. */
export type PullSort = "updated" | "close_date" | "amount" | "name";
export type PullClose = "" | "this_month" | "this_quarter" | "next_quarter" | "overdue";
export type PullFilters = { owner_id?: string; stage_id?: string; updated_days?: number; created_days?: number; close?: PullClose; sort?: PullSort };
export const PULL_DAYS: [number, string][] = [[0, "Any time"], [7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 365 days"]];
export const PULL_CLOSE: [PullClose, string][] = [["", "Any close date"], ["this_month", "This month"], ["this_quarter", "This quarter"], ["next_quarter", "Next quarter"], ["overdue", "Overdue"]];
export const PULL_SORTS: [PullSort, string][] = [["updated", "Last updated, newest first"], ["close_date", "Close date, soonest first"], ["amount", "Amount, high to low"], ["name", "Name A–Z"]];

/** The company may already have an opportunity: POST /sales/deals answered 409 with the possible matches. */
export class DuplicateDealError extends Error {
  matches: DealMatch[];
  constructor(message: string, matches: DealMatch[]) {
    super(message);
    this.name = "DuplicateDealError";
    this.matches = matches;
  }
}

function query(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "" && value !== false) search.set(key, value === true ? "1" : String(value));
  return search.toString();
}

function request<T>(path: string, init?: RequestInit): Promise<T> {
  return httpJson<T>(`/api${path}`, init);
}

const live = { cache: "no-store" as const };
const send = (method: string, body?: unknown): RequestInit => ({ method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });

/** POST /sales/deals reads the 409 body itself, so a possible duplicate comes back with its matches. */
async function createDeal(body: NewDeal): Promise<DealDetail> {
  const response = await apiFetch("/api/sales/deals", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    const detail = (parsed as { detail?: unknown } | null)?.detail;
    if (response.status === 409 && detail && typeof detail === "object" && Array.isArray((detail as { matches?: unknown }).matches)) {
      const { message, matches } = detail as { message?: string; matches: DealMatch[] };
      throw new DuplicateDealError(message || "This company may already have an opportunity.", matches);
    }
    if (typeof detail === "string") throw new Error(detail);
    if (detail && typeof detail === "object" && typeof (detail as { message?: unknown }).message === "string") throw new Error((detail as { message: string }).message);
    throw new Error(response.status >= 500 ? "This request could not be completed. Please retry." : text || response.statusText);
  }
  clearHttpCache();
  return parsed as DealDetail;
}

export const salesApi = {
  overview: () => request<SalesOverview>("/sales", live),
  peekOverview: () => peekGet<SalesOverview>("/api/sales"),
  deals: (params: DealFilters & { sort?: DealSort; offset?: number; limit?: number }) =>
    request<{ deals: DealRow[]; next_offset: number | null }>(`/sales/deals?${query(params)}`, live),
  /** What the stage and owner filters can pick, with counts (each counts what the other filters leave). */
  dealFacets: (params: DealFilters) =>
    request<DealFacets>(`/sales/deals/facets?${query(params)}`, live),
  createDeal,
  deal: (id: number) => request<DealDetail>(`/sales/deals/${id}`, live),
  updateDeal: (id: number, body: DealInput) => request<DealDetail>(`/sales/deals/${id}`, send("PATCH", body)),
  deleteDeal: (id: number, company: string, useCase: string) =>
    request<{ deleted: boolean; warning?: string }>(`/sales/deals/${id}`, send("DELETE", { confirmation: "DELETE", company, use_case: useCase })),
  dealHistory: (id: number, params: { offset?: number; limit?: number } = {}) =>
    request<{ events: DealHistoryEvent[]; next_offset: number | null }>(`/sales/deals/${id}/history?${query(params)}`, live),

  addContact: (dealId: number, body: ContactInput) => request<Contact>(`/sales/deals/${dealId}/contacts`, send("POST", body)),
  updateContact: (id: number, body: ContactInput) => request<Contact>(`/sales/contacts/${id}`, send("PATCH", body)),
  deleteContact: (id: number) => request<{ deleted: boolean }>(`/sales/contacts/${id}`, send("DELETE")),

  addTask: (dealId: number, body: TaskInput & { title: string; channel: TaskChannel }) => request<SalesTask>(`/sales/deals/${dealId}/tasks`, send("POST", body)),
  updateTask: (id: number, body: TaskInput) => request<SalesTask>(`/sales/tasks/${id}`, send("PATCH", body)),
  deleteTask: (id: number) => request<{ deleted: boolean }>(`/sales/tasks/${id}`, send("DELETE")),
  tasks: (params: { view?: TaskView; mine?: boolean; q?: string; role?: string; owner?: string; offset?: number; limit?: number }) =>
    request<{ tasks: SalesTask[]; attention?: AttentionItem[]; next_offset: number | null }>(`/sales/tasks?${query(params)}`, live),
  plan: (dealId: number) => request<PlanView>(`/sales/deals/${dealId}/plan`, live),
  replan: (dealId: number, revision: number) => request<{ run: RunState }>(`/sales/deals/${dealId}/plan`, send("POST", { revision })),
  planSettings: (dealId: number, body: Partial<OutreachSettings> & { revision: number }) => request<PlanView>(`/sales/deals/${dealId}/plan-settings`, send("PUT", body)),
  taskEvent: (taskId: number, body: { event: string; text?: string; note?: string; snooze_to?: string; occurred_at?: string; revision?: number }) =>
    request<{ task: SalesTask; revision: number }>(`/sales/tasks/${taskId}/events`, send("POST", body)),
  outcome: (dealId: number, body: { type: OutcomeType; note?: string; occurred_at?: string; review_date?: string; task_id?: number; revision?: number }) =>
    request<PlanView>(`/sales/deals/${dealId}/outcomes`, send("POST", body)),
  continueBatch: (dealId: number, body: { updates: { task_id: number; status: "sent" | "skipped"; note?: string; text?: string }[]; confirm_no_reply: boolean; revision: number }) =>
    request<PlanView>(`/sales/deals/${dealId}/continue`, send("POST", body)),
  suppressions: (params: { offset?: number } = {}) => request<{ suppressions: Suppression[]; next_offset: number | null }>(`/sales/suppressions?${query(params)}`, live),
  addSuppression: (value: string, reason: string) => request<{ ok: boolean }>("/sales/suppressions", send("POST", { value, reason })),
  removeSuppression: (id: number) => request<{ deleted: boolean }>(`/sales/suppressions/${id}`, send("DELETE")),
  markReviewed: (key: string) => request<{ key: string }>(`/sales/attention/${encodeURIComponent(key)}/reviewed`, send("POST")),
  undoReviewed: (key: string) => request<{ key: string }>(`/sales/attention/${encodeURIComponent(key)}/reviewed`, send("DELETE")),
  library: (params: { folder_id?: number; q?: string; sort?: LibrarySort; offset?: number }) => request<LibraryView>(`/sales/library?${query(params)}`, live),
  dealLibrary: (dealId: number) => request<{ folder: LibraryFolder; files: LibraryFile[] }>(`/sales/deals/${dealId}/library`, live),
  createFolder: (name: string, parentId: number | null) => request<LibraryFolder>("/sales/library/folders", send("POST", { name, parent_id: parentId })),
  deleteFolder: (id: number) => request<{ deleted: boolean }>(`/sales/library/folders/${id}`, send("DELETE")),
  uploadLibraryFile: (folderId: number, file: File, title: string, description: string) => {
    const body = new FormData();
    body.append("file", file);
    body.append("title", title);
    body.append("description", description);
    return request<LibraryFile>(`/sales/library/folders/${folderId}/files`, { method: "POST", body });
  },
  updateLibraryFile: (id: number, body: Partial<Pick<LibraryFile, "title" | "description" | "folder_id" | "status" | "sharing" | "review_date">> & { version: number }) =>
    request<LibraryFile>(`/sales/library/files/${id}`, send("PATCH", body)),
  replaceLibraryFile: (id: number, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<LibraryFile>(`/sales/library/files/${id}/replace`, { method: "POST", body });
  },
  deleteLibraryFile: (id: number, title: string, version: number) =>
    request<{ deleted: boolean }>(`/sales/library/files/${id}`, send("DELETE", { confirmation: "DELETE", title, version })),
  libraryDownloadUrl: (id: number) => `/api/sales/library/files/${id}/download`,
  knowledge: () => request<KnowledgeView>("/sales/knowledge", live),
  addKnowledgeRoot: (link: string, category: string) => request<unknown>("/sales/knowledge/roots", send("POST", { link, category })),
  removeKnowledgeRoot: (id: number) => request<{ deleted: boolean }>(`/sales/knowledge/roots/${id}`, send("DELETE")),
  refreshKnowledge: () => request<{ run: RunState }>("/sales/knowledge/refresh", send("POST")),
  stopDeal: (dealId: number) => request<{ run: RunState }>(`/sales/deals/${dealId}/stop`, send("POST")),
  checkDeal: (dealId: number) => request<{ run: RunState }>(`/sales/deals/${dealId}/check`, send("POST")),
  checks: (dealId: number) => request<{ checks: DealCheck[]; run: RunState }>(`/sales/deals/${dealId}/checks`, live),
  improve: (params: { kind?: string; q?: string; offset?: number }) => request<{ items: ImproveItem[]; next_offset: number | null }>(`/sales/improve?${query(params)}`, live),
  learningNote: (itemId: number) => request<{ asset_id: number | null; run: RunState }>(`/sales/improve/${itemId}/note`, send("POST")),
  reminders: () => request<RemindersView>("/sales/reminders", live),
  saveReminders: (body: ReminderSettings) => request<RemindersView>("/sales/reminders", send("PUT", body)),
  sendReminder: (recipientId: string, fingerprint: string) => request<{ status: string; error: string; channel: string }>(`/sales/reminders/${encodeURIComponent(recipientId)}/send`, send("POST", { fingerprint })),
  snoozeReminder: (recipientId: string, hours: number) => request<RemindersView>(`/sales/reminders/${encodeURIComponent(recipientId)}/snooze`, send("POST", { hours })),
  resolveReminder: (id: number, status: "accepted" | "failed", note: string) => request<{ status: string }>(`/sales/reminders/deliveries/${id}/resolve`, send("POST", { status, note })),
  exportUrl: () => "/api/sales/export",
  outreachSettings: () => request<OutreachSettings>("/sales/outreach-settings", live),
  saveOutreachSettings: (body: Partial<OutreachSettings>) => request<OutreachSettings>("/sales/outreach-settings", send("PUT", body)),

  logInteraction: (dealId: number, body: { kind: InteractionKind; occurred_at: string; text: string }) =>
    request<Interaction>(`/sales/deals/${dealId}/interactions`, send("POST", body)),

  sources: (dealId: number, params: { status?: SourceStatus | "all"; provider?: string; offset?: number; limit?: number }) =>
    request<{ sources: Source[]; counts: SourceCounts; next_offset: number | null }>(`/sales/deals/${dealId}/sources?${query(params)}`, live),
  source: (id: number) => request<Source>(`/sales/sources/${id}`, live),
  confirmSource: (id: number) => request<Source>(`/sales/sources/${id}/confirm`, send("POST")),
  rejectSource: (id: number, reason = "") => request<Source>(`/sales/sources/${id}/reject`, send("POST", { reason })),
  review: (params: { offset?: number; limit?: number }) =>
    request<{ items: ReviewItem[]; next_offset: number | null }>(`/sales/review?${query(params)}`, live),
  recovery: (dealId: number) => request<Recovery>(`/sales/deals/${dealId}/recovery`, live),
  recover: (dealId: number, providers: string[] = []) => request<{ run: RunState }>(`/sales/deals/${dealId}/recover`, send("POST", { providers })),
  stopRecover: (dealId: number) => request<{ run: RunState }>(`/sales/deals/${dealId}/recover/stop`, send("POST")),
  uploads: (dealId: number, params: { offset?: number; limit?: number } = {}) =>
    request<{ uploads: EvidenceUpload[]; next_offset: number | null }>(`/sales/deals/${dealId}/uploads?${query(params)}`, live),
  addUpload: (dealId: number, file: File, note: string, occurredAt: string) => {
    const body = new FormData();
    body.append("file", file);
    body.append("note", note);
    if (occurredAt) body.append("occurred_at", occurredAt);
    return request<EvidenceUpload>(`/sales/deals/${dealId}/uploads`, { method: "POST", body });
  },
  retryUpload: (id: number) => request<EvidenceUpload>(`/sales/uploads/${id}/retry`, send("POST")),
  uploadFileUrl: (id: number) => `/api/sales/uploads/${id}/file`,

  understanding: (dealId: number, version = 0) => request<Understanding>(`/sales/deals/${dealId}/understanding${version ? `?version=${version}` : ""}`, live),
  prepare: (dealId: number, mode: PrepareMode = "all") => request<{ run: RunState }>(`/sales/deals/${dealId}/prepare`, send("POST", { mode })),
  stopPrepare: (dealId: number) => request<{ run: RunState }>(`/sales/deals/${dealId}/prepare/stop`, send("POST")),
  acceptAssessment: (id: number) => request<{ id: number; status: string }>(`/sales/assessments/${id}/accept`, send("POST")),
  updatePerson: (id: number, body: PersonInput) => request<Person>(`/sales/people/${id}`, send("PATCH", body)),
  addPerson: (dealId: number, body: PersonInput & { name: string }) => request<Person>(`/sales/deals/${dealId}/people`, send("POST", body)),
  setBelief: (id: number, body: BeliefInput) => request<Belief>(`/sales/beliefs/${id}`, send("PUT", body)),
  aiTest: () => request<AiTestResult>("/sales/ai-test", send("POST")),
  issues: (params: { state?: "open" | "resolved" | "all"; deal_id?: number; offset?: number; limit?: number }) =>
    request<{ issues: SalesIssueRow[]; next_offset: number | null }>(`/sales/issues?${query(params)}`, live),

  settings: () => request<SalesSettings>("/sales/settings", live),
  saveSettings: (body: { pipeline_id: string; stage_ids: string[]; auto_import?: boolean }) => request<SalesSettings>("/sales/settings", send("PUT", body)),
  hubspotSchema: () => request<HubspotSchema>("/sales/hubspot/schema", live),
  hubspotOwners: () => request<{ owners: { id: string; name: string }[]; mine: string }>("/sales/hubspot/owners", live),
  /** Deals in the saved pipeline and stages, not yet imported, narrowed in HubSpot by `filters` (empty values are left out). */
  hubspotPreview: (filters: PullFilters = {}) =>
    request<HubspotPreview>("/sales/hubspot/preview", send("POST", Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== "" && value !== 0)))),
  hubspotImportRun: (ids: string[], prepare = false) => request<{ run: RunState }>("/sales/hubspot/import-run", send("POST", { ids, prepare })),
  hubspotImportStatus: () => request<{ run: RunState; result: Record<string, unknown> }>("/sales/hubspot/import-run", live),
  hubspotImport: (ids: string[], prepare = false) => request<HubspotImport>("/sales/hubspot/import", send("POST", { ids, prepare })),
};

/* ── Dates ──────────────────────────────────────────────────────────────────────────────────── */

/** Sales dates and times show in the workspace's time zone and its market's format (lib/workspace-time.ts). */

/** Today in the workspace's zone as `YYYY-MM-DD`. */
export function todayInWorkspace(now = new Date()): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: workspaceZone() }).format(now);
}

/** `2026-11-18` → "18 Nov" (or "18 Nov 2027" in another year). A due date is a calendar day: no time zone shift. */
export function formatDay(day: string | null | undefined, now = new Date()): string {
  if (!day) return "";
  const [y, m, d] = day.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return day;
  const date = new Date(Date.UTC(y, m - 1, d));
  const sameYear = String(y) === todayInWorkspace(now).slice(0, 4);
  return date.toLocaleDateString(workspaceLocale(), { timeZone: "UTC", day: "numeric", month: "short", ...(sameYear ? {} : { year: "numeric" }) });
}

/** "Overdue", "Today", "Tomorrow" or the date of a task's due day. */
export function dueLabel(day: string | null | undefined, now = new Date()): { label: string; tone: "danger" | "brand" | "default" } {
  if (!day) return { label: "No date", tone: "default" };
  const today = todayInWorkspace(now);
  if (day < today) return { label: `Overdue · ${formatDay(day, now)}`, tone: "danger" };
  if (day === today) return { label: "Today", tone: "brand" };
  const tomorrow = todayInWorkspace(new Date(now.getTime() + 86_400_000));
  if (day === tomorrow) return { label: "Tomorrow", tone: "default" };
  return { label: formatDay(day, now), tone: "default" };
}

/** A timestamp's calendar day in the workspace's zone ("18 Nov"), for HubSpot's ISO dates. */
export function workspaceDay(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "";
  const date = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) || iso.length <= 10 ? iso : `${iso}Z`);
  return Number.isNaN(date.getTime()) ? "" : formatDay(todayInWorkspace(date), now);
}

/** A HubSpot amount with its currency code, grouped the market's way: "INR 5,00,000", "EUR 500.000". */
export function formatAmount(amount: string | number | null | undefined, currency?: string | null): string {
  if (amount === null || amount === undefined || amount === "") return "";
  const number = typeof amount === "number" ? amount : Number(amount);
  const value = Number.isFinite(number) ? number.toLocaleString(workspaceLocale(), { maximumFractionDigits: 2 }) : String(amount);
  return currency ? `${currency} ${value}` : value;
}

/** A naive-UTC (or offset) timestamp in the workspace's zone: "18 Nov, 3:40 pm". */
export function workspaceTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const text = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(workspaceLocale(), { timeZone: workspaceZone(), day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

/** The value of a `datetime-local` input for now, in the workspace's zone (`2026-11-18T15:40`). */
export function nowInWorkspaceLocal(now = new Date()): string {
  const parts = new Intl.DateTimeFormat("sv-SE", { timeZone: workspaceZone(), year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(now);
  return parts.replace(" ", "T").slice(0, 16);
}

/** The zone's offset from UTC at an instant, as "+05:30" / "-04:00". */
function zoneOffset(at: Date): string {
  const part = new Intl.DateTimeFormat("en-US", { timeZone: workspaceZone(), timeZoneName: "longOffset" }).formatToParts(at).find((p) => p.type === "timeZoneName")?.value || "GMT";
  const match = part.match(/GMT([+-]\d{1,2})(?::?(\d{2}))?/);
  if (!match) return "+00:00";
  const hours = match[1].startsWith("-") ? "-" + match[1].slice(1).padStart(2, "0") : "+" + match[1].replace("+", "").padStart(2, "0");
  return `${hours}:${match[2] || "00"}`;
}

/** A `datetime-local` value read in the workspace's zone → ISO with that zone's offset (summer time included). */
export function workspaceLocalToIso(value: string): string {
  if (!value) return "";
  const local = value.length === 16 ? `${value}:00` : value;
  // The offset at about that moment: read the wall time as UTC, then correct once for the zone's offset there.
  const guess = new Date(`${local}Z`);
  return `${local}${zoneOffset(new Date(guess.getTime() - offsetMinutes(zoneOffset(guess)) * 60_000))}`;
}

function offsetMinutes(offset: string): number {
  const sign = offset.startsWith("-") ? -1 : 1;
  const [h, m] = offset.slice(1).split(":").map(Number);
  return sign * (h * 60 + (m || 0));
}
