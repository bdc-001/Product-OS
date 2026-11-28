import { httpJson } from "./http";

export type ReleaseView = {
  id: string; branch: string; sha: string; merged_at: string; merge_verified: boolean;
  /** daily: a day's batch of main-branch changes · upcoming: merged since the last one · branch: a release/<date> merge */
  kind: "daily" | "upcoming" | "branch";
  /** The repository a daily or upcoming release belongs to ("" for older release-branch merges). */
  repository_id?: number | null; repository?: string;
  products: string[];
  commits: { sha: string; subject: string; merged_at: string; products: string[] }[];
  state: "needs_attention" | "awaiting_review" | "drafts" | "tracked" | "upcoming";
  counts: { buyer_facing: number; artifacts: number; drafts: number };
  changes: { name: string; what: string; confidence: string; evidence: string; internal?: boolean }[];
  features: { id: number; name: string; summary: string; module: string; status: string; buyer_facing: boolean; verdict: string; rationale: string; url: string }[];
  assessments: { name: string; summary: string; verdict: string; rationale: string }[];
  campaigns: { id: number; name: string; status: string; error: string; association: string; url: string }[];
  artifacts: { name: string; url: string; source: string; association: string; drive_url: string }[];
  comms: { id: number; title: string; kind: string; state: string; association: string; url: string; review_url: string }[];
  jobs: ReleaseJobRef[];
  /** AC-4590: the newest release-notes job (null before one exists), and the status shown on the table. */
  job: ReleaseJobRef | null;
  status: ReleaseStatus;
};
/** A release-notes job: `url` is its first note's Doc; `notes` lists every feature's Doc and published PDF. */
export type ReleaseJobRef = { id: number; status: string; error: string; url: string; pack_id: number; notes?: { feature: string; url: string; pdf_url: string }[] };
export type ReleaseStatus = "failed" | "generating" | "ready_for_review" | "approved" | "detected" | "upcoming";
export type ReleaseSort = "date" | "release" | "repository" | "status";
export type ReleaseWorkspace = {
  releases: ReleaseView[]; warnings: string[]; unlinked: { features: number; comms: number; artifacts: number }; history_limit: number;
  /** Server-side search and status filter: one page of matches, their total, and the requested release. */
  next_offset: number | null; total: number; selected: ReleaseView | null;
  repositories: { id: number; name: string }[];
};
export type ReleaseQuery = {
  q?: string; state?: string; status?: string; repository?: number; date_from?: string; date_to?: string;
  sort?: ReleaseSort; order?: "asc" | "desc"; release?: string; offset?: number;
};
export const loadReleases = (params: ReleaseQuery = {}) => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "" && value !== "all" && value !== 0) search.set(key, String(value));
  return httpJson<ReleaseWorkspace>(`/api/releases?${search}`, { cache: "no-store" });
};
/** The release table's status badge (AC-4590). Release notes publish without a review step: "Ready for review" is the
 * moment between drafting and publishing, and "Approved" means the notes are filed in Drive. */
export const releaseStatus: Record<ReleaseStatus, { label: string; tone: "danger" | "info" | "warning" | "success" | "default" | "brand" }> = {
  failed: { label: "Failed", tone: "danger" },
  generating: { label: "Generating", tone: "info" },
  ready_for_review: { label: "Ready for review", tone: "warning" },
  approved: { label: "Approved", tone: "success" },
  detected: { label: "Detected", tone: "default" },
  upcoming: { label: "Upcoming", tone: "brand" },
};
export const RELEASE_STATUSES = Object.keys(releaseStatus) as ReleaseStatus[];

/** The release's name without its repository (the table shows the repository in its own column). */
export function releaseName(release: Pick<ReleaseView, "kind" | "branch">): string {
  if (release.kind === "upcoming") return "Upcoming release";
  if (release.kind === "daily") return `Daily release ${release.branch.replace("release/", "")}`;
  return release.branch;
}

export const releaseState: Record<ReleaseView["state"], string> = {
  needs_attention: "Needs attention", awaiting_review: "Publishing to Drive", drafts: "Drafts in progress", tracked: "Tracked",
  upcoming: "Next daily sync",
};

/** "Daily release 2026-10-14", "Upcoming release" or the release branch name. */
export function releaseTitle(release: Pick<ReleaseView, "kind" | "branch" | "repository">): string {
  const of = release.repository ? ` · ${release.repository}` : "";
  if (release.kind === "upcoming") return `Upcoming release${of}`;
  if (release.kind === "daily") return `Daily release ${release.branch.replace("release/", "")}${of}`;
  return release.branch;
}

/** One line under the title: what the release covers and where it came from. */
export function releaseSummary(release: ReleaseView): string {
  const date = release.merged_at ? release.merged_at.slice(0, 10) : "";
  if (release.kind === "upcoming")
    return `${release.products.join(" + ") || "Product"} · ${release.commits.length} change${release.commits.length === 1 ? "" : "s"} merged into main since the last release · released by the next daily sync`;
  if (release.kind === "daily")
    return `${release.products.join(" + ") || "Product"} · ${release.commits.length} change${release.commits.length === 1 ? "" : "s"} merged into main${date ? ` · up to ${date}` : ""}`;
  return `${release.merge_verified ? "Merged into main" : "Saved release record · merge history not verified"} · ${release.sha.slice(0, 12)}${date ? ` · ${date}` : ""}`;
}
