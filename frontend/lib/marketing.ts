import type { BackgroundJob } from "./api";
import { httpJson, peekGet } from "./http";

export const formatLabels: Record<string, string> = {
  linkedin_post: "LinkedIn post", linkedin_carousel: "LinkedIn carousel", linkedin_portrait_video: "LinkedIn portrait video",
  youtube_short: "YouTube Short", youtube_landscape_video: "Launch video · landscape", article: "Artifact · two pager", feature_brief: "Feature brief · one pager",
  release_notes: "Release notes · product manual", case_study: "Case study", feature_image: "Supporting feature image",
};
export const contentFormats = Object.entries(formatLabels).filter(([key]) => key !== "feature_image");
export type ContentStatus = { status: string; campaign_id?: number; revision?: number; stale: boolean; reason?: string; error?: string; delivery?: string; assets: MarketingAsset[]; user_prompt?: string; regenerating?: boolean; /** Design system version it was made with (AC-4629). */ design_version?: number | null };
/** AC-4589: extra instructions for one generation (the content rules still win), and Regenerate (make a type again; the old version stays). */
export type GenerateOptions = { userPrompt?: string; regenerate?: boolean };
/** The read-only content rules shown on the Launches page. */
export type ContentRuleSection = { id: string; title: string; items: string[]; empty?: string; types?: { id: string; label: string; text: string }[] };
export type PmmDecision = {
  verdict: "approve" | "skip" | "defer"; rationale: string; audience: string; buyer_problem: string; positioning: string;
  evidence_quotes: string[]; missing_evidence: string[]; cta: string; model: string;
  mode?: "pmm" | "manual"; description?: string; sellability?: string[]; marketable?: string[];
  assignments: { format: string; reason: string; angle: string; objective: string; outline: string[] }[];
  omitted_formats: Record<string, string>;
};
export type FormatContent = { title: string; body: string; slides?: { headline: string; body: string }[];
  scenes?: { headline: string; body: string; narration: string }[];
  review?: { passed: boolean; scores: Record<string, number>; feature_specificity?: string };
  /** AC-4589: what the evidence did not cover (the writer flags it instead of filling the gap), and the user prompt it was made with. */
  missing_info?: string[]; user_prompt?: string };
export type FormatState = { status: string; error?: string; content?: FormatContent };
export type MarketingFeature = {
  id: number; name: string; description: string; summary?: string; audience: string; benefit: string; notes: string;
  status: "draft" | "candidate" | "ready" | "dismissed"; source: string; revision: number;
  module: string; priority: string; hook: string; start_date: string; end_date: string;
  sheet_status: "Not started" | "In Progress" | "Completed" | string;
  script: string; video: string; tag: "New" | "Queued" | "In pipeline" | "Done" | string;
  evidence: { module: string; paths: string[]; quote: string; branch: string; sha: string }[];
  decision?: PmmDecision; updated_at: string;
  /** When Loop found (discovery) or someone added the feature; when its change merged (discovered features only). */
  created_at?: string | null; released_at?: string | null;
  /** The repository the feature belongs to: its Google Sheet tab and Drive folder. */
  repository_id?: number; repository?: string;
  content_status?: Record<string, ContentStatus>;
  /** Stored on the server (services/marketing_state.py): what the Features table shows and filters on. */
  stage?: FeatureStage;
  /** Why the PMM rejected the feature (skip or defer): every rejection is "Not selected". */
  not_selected_reason?: string;
  /** Newest campaign for the current revision, and newest campaign of any revision (row buttons). */
  latest_campaign?: CampaignRef | null; last_campaign?: CampaignRef | null;
} & Partial<TableText>;
/** The Launches table's own short text (services/launch_text.py); never synced to the Google Sheet. */
export type TableText = {
  /** One product area from the fixed list (`MarketingWorkspace.areas`). */
  area: string; plain_summary: string;
  /** Buyer-facing launch title; the feature's own name (the Sheet's) stays in `name`. */
  display_title?: string;
  /** The use case in 2-3 words; use_case_detail is behind the info icon. */
  use_case_label: string; use_case_detail: string;
  /** Industries (verticals) from the workspace's list; [] once written means every industry. */
  industries?: string[];
  /** "agent", "person" (the agent leaves it alone) or "" (not written yet). */
  table_text_source: string;
  /** The brief changed since the agent wrote it; it is rewritten on the next background run. */
  table_text_stale: boolean;
};
export type TableTextInput = Pick<TableText, "area" | "plain_summary" | "use_case_label" | "use_case_detail"> & { display_title?: string; industries?: string[] };
export type FeatureStage = "needs_attention" | "in_production" | "review" | "not_selected" | "completed" | "in_progress" | "not_started";
export type CampaignRef = { id: number; status: string; feature_revision: number; error?: string; created_at?: string | null; updated_at?: string | null };
/** One line of a campaign's execution log (backend marketing_manager.note). */
export type RunLogEntry = { at: string; step: string; stage: string; error?: string };
export type FeatureInput = Pick<MarketingFeature,
  "name" | "description" | "summary" | "audience" | "benefit" | "notes" | "status" |
  "module" | "priority" | "hook" | "start_date" | "end_date" | "sheet_status" | "script" | "video" | "tag"
> & { revision?: number; repository_id?: number | null };
// `local_deleted_at`: storage cleanup removed the server copy after its Drive retention period; open `drive_url`.
export type MarketingAsset = { filename: string; channel: string; mime: string; file_id?: string; drive_url?: string; drive_mime?: string; uploaded_at?: string; local_deleted_at?: string };
export type Campaign = {
  id: number; feature_id: number; feature_revision: number; feature_snapshot: MarketingFeature;
  status: string; error: string; created_at: string; updated_at?: string | null; drive_url: string; assets: MarketingAsset[];
  /** Finished films waiting for playback approval (also when another format of the campaign failed). */
  awaiting_review?: string[];
  awaiting_narration?: string[];
  content: Partial<Record<"linkedin" | "youtube" | "article" | "document", { title: string; body: string }>> & {
    version?: number; decision?: PmmDecision; formats?: Record<string, FormatState>; requested_formats?: string[]; user_prompt?: string; log?: RunLogEntry[];
    strategy?: { positioning: string; buyer_pain: string; differentiation: string; pillars: string[]; cta: string; content_ideas: { channel: string; idea: string; angle: string }[] };
    video?: { title: string; scenes: { headline: string; body: string; narration: string; evidence: string }[] };
  };
};
export type FeatureFilter = "active" | "attention" | "completed" | "not_selected" | "all";
export type CampaignState = "all" | "review" | "attention" | "active" | "completed";
// A discovery window that failed 3 runs in a row and waits for an admin's Retry.
export type ReviewWindow = { id: number; window: string; branch: string; track: "release" | "mainline"; commit: string; attempts: number; error: string; updated_at: string | null; held?: boolean; repository?: string };
export type RepositoryChoice = { id: number; name: string; tracked: boolean };

export type MarketingWorkspace = {
  discovery_review?: number;
  /** Counts for the Features tabs and the Campaigns filter; the lists themselves are paginated. */
  feature_counts: Record<FeatureFilter, number>; campaign_counts: Record<CampaignState, number>;
  modules: string[]; production_active: boolean;
  /** Product areas in tie-break order, ending with Miscellaneous (the table's area filter). */
  areas?: string[];
  /** The industries launches are tagged with (Settings → Product profile → Industries, else a general list). */
  industries?: string[];
  drive: { configured: boolean; url: string }; sheet?: { configured: boolean; url: string }; video: { ready: boolean; voice: string; label: string };
  manager_model: string; formats: Record<string, string>; model_configured: boolean; active_job: BackgroundJob | null;
  sheet_statuses?: string[]; tags?: string[];
  last_sync?: BackgroundJob | null;
  repositories?: RepositoryChoice[];
};
/** A screenshot of the feature's real screens that launch films rebuild (Launches → the feature → Screens for films). */
export type FeatureScreen = { id: string; caption: string; outcome?: boolean; width: number | null; height: number | null; uploaded_at: string | null; uploaded_by: string; url: string };
/** `ready`: at least `min` screens, so the feature's launch films can be made. */
export type FeatureScreens = { screens: FeatureScreen[]; min: number; max: number; ready: boolean; has_outcome?: boolean };
function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "") search.set(key, String(value));
  return search.toString();
}
function request<T>(path: string, init?: RequestInit): Promise<T> {
  return httpJson<T>(`/api${path}`, init);
}
export const marketingApi = {
  workspace: () => request<MarketingWorkspace>("/marketing", { cache: "no-store" }),
  peekWorkspace: () => peekGet<MarketingWorkspace>("/api/marketing"),
  features: (params: { q?: string; filter?: FeatureFilter; module?: string; area?: string; repository?: number; sort?: string; ids?: number[]; offset?: number; limit?: number }) =>
    request<{ features: MarketingFeature[]; next_offset: number | null }>(`/marketing/features?${query({ ...params, ids: params.ids?.join(",") })}`, { cache: "no-store" }),
  campaigns: (params: { q?: string; state?: CampaignState; offset?: number; limit?: number }) =>
    request<{ campaigns: Campaign[]; next_offset: number | null }>(`/marketing/campaigns?${query(params)}`, { cache: "no-store" }),
  saveTableText: (id: number, body: TableTextInput) => request<TableText>(`/marketing/features/${id}/table-text`, { method: "PUT", body: JSON.stringify(body) }),
  resetTableText: (id: number) => request<TableText>(`/marketing/features/${id}/table-text/reset`, { method: "POST" }),
  screens: (id: number) => request<FeatureScreens>(`/marketing/features/${id}/screens`, { cache: "no-store" }),
  addScreen: (id: number, file: File, caption = "") => {
    const body = new FormData();
    body.append("file", file);
    if (caption.trim()) body.append("caption", caption.trim());
    return request<FeatureScreens>(`/marketing/features/${id}/screens`, { method: "POST", body });
  },
  captionScreen: (id: number, screenId: string, caption: string) =>
    request<FeatureScreens>(`/marketing/features/${id}/screens/${encodeURIComponent(screenId)}`, { method: "PATCH", body: JSON.stringify({ caption }) }),
  markOutcome: (id: number, screenId: string, outcome: boolean) =>
    request<FeatureScreens>(`/marketing/features/${id}/screens/${encodeURIComponent(screenId)}`, { method: "PATCH", body: JSON.stringify({ outcome }) }),
  removeScreen: (id: number, screenId: string) =>
    request<FeatureScreens>(`/marketing/features/${id}/screens/${encodeURIComponent(screenId)}`, { method: "DELETE" }),
  save: (body: FeatureInput, id?: number) => request<MarketingFeature>(id ? `/marketing/features/${id}` : `/marketing/features`, { method: id ? "PUT" : "POST", body: JSON.stringify(body) }),
  generate: (ids: number[], formats?: string[], options: GenerateOptions = {}) => request<BackgroundJob>("/marketing/generate", { method: "POST", body: JSON.stringify({
    feature_ids: ids, ...(formats ? { formats } : {}),
    ...(options.userPrompt?.trim() ? { user_prompt: options.userPrompt.trim() } : {}), ...(options.regenerate ? { regenerate: true } : {}),
  }) }),
  contentRules: () => request<{ sections: ContentRuleSection[] }>("/marketing/content-rules", { cache: "no-store" }),
  campaign: (id: number) => request<Campaign>(`/marketing/campaigns/${id}`, { cache: "no-store" }),
  discover: () => request<BackgroundJob>("/marketing/discover", { method: "POST" }),
  reviewWindows: (offset = 0, limit = 20) =>
    request<{ windows: ReviewWindow[]; next_offset: number | null }>(`/marketing/discovery/review?offset=${offset}&limit=${limit}`, { cache: "no-store" }),
  retryReviewWindow: (id: number) => request<BackgroundJob>(`/marketing/discovery/review/${id}/retry`, { method: "POST" }),
  // Admin recovery: forget the sync snapshots and sync now; `winner` decides every cell that differs.
  resetSheetSync: (winner: "app" | "sheet") =>
    request<{ ok: boolean; count: number; added?: number; updated?: number }>("/marketing/sheet/reset", { method: "POST", body: JSON.stringify({ winner }) }),
  retry: (id: number) => request<BackgroundJob>(`/marketing/campaigns/${id}/retry`, { method: "POST" }),
  approve: (id: number) => request<Campaign>(`/marketing/campaigns/${id}/approve`, { method: "POST" }),
  narration: (id: number, notes = "") => request<BackgroundJob>(`/marketing/campaigns/${id}/narration`, { method: "POST", body: JSON.stringify({ notes }) }),
  job: (id: number) => request<BackgroundJob>(`/jobs/${id}`),
  /** `inline`: shown in the page (one-pager, images, films) rather than downloaded. */
  file: (id: number, name: string, inline = false) => `/api/marketing/campaigns/${id}/files/${encodeURIComponent(name)}${inline ? "?inline=1" : ""}`,
};
