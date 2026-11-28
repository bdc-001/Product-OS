/**
 * Marketing-only mode (AC-4479; backend/app/marketing_mode.py). Internal staff switch it per workspace
 * from the internal console; the workspace's own admins cannot. While it is on, the product-management
 * pages are hidden, opening one sends you to Launches, and Releases moves into the Marketing group after Launches.
 * Kept: Features, Releases, Market watch, Codebase (questions), Notes, Library and Settings.
 *
 * Pure functions (no React, no icons) so tests/marketing-mode.test.cjs can run them directly.
 */

/** The subset of a navigation link these rules read. */
export type ModeLink = {
  href: string;
  group: string;
  category?: string;
  also?: string[];
  /** A product-management page: hidden in marketing-only mode. */
  pm?: boolean;
};

/** Where marketing-only workspaces land, and where hidden pages send you. */
export const MARKETING_HOME = "/launches";

/** Pipelines hidden in marketing-only mode (mirrors HIDDEN_PIPELINES in backend/app/marketing_mode.py). */
export const HIDDEN_PIPELINES = ["jira-sync", "cliq-sync", "briefing", "roadmap", "prd", "prototypes", "copilot"];

/** Product-management routes that are not navigation links themselves. */
const EXTRA_HIDDEN = ["/issues", ...HIDDEN_PIPELINES.map((id) => `/settings/pipelines/${id}`)];

function matches(prefix: string, path: string): boolean {
  return prefix === "/" ? path === "/" : path === prefix || path.startsWith(`${prefix}/`);
}

/** Whether a page (path inside the workspace, e.g. `/jira`) is hidden in marketing-only mode. */
export function hiddenInMarketingOnly(path: string, links: ModeLink[]): boolean {
  if (path === "/" || path === "") return true; // Home: the landing page is Features
  if (EXTRA_HIDDEN.some((prefix) => matches(prefix, path))) return true;
  return links.some((link) => link.pm && [link.href, ...(link.also || [])].some((prefix) => matches(prefix, path)));
}

/** The output links of a marketing-only workspace: no product-management pages, Releases right after Features. */
export function marketingOnlyOutputs<T extends ModeLink>(links: T[]): T[] {
  const kept = links.filter((link) => !link.pm);
  const releases = kept.find((link) => link.href === "/releases");
  if (!releases) return kept;
  const rest = kept.filter((link) => link !== releases);
  const moved = { ...releases, group: "Marketing", category: "marketing" } as T;
  const features = rest.findIndex((link) => link.href === MARKETING_HOME);
  const firstMarketing = rest.findIndex((link) => link.group === "Marketing");
  const at = features >= 0 ? features + 1 : firstMarketing >= 0 ? firstMarketing : rest.length;
  return [...rest.slice(0, at), moved, ...rest.slice(at)];
}

/** Settings links of a marketing-only workspace. */
export function marketingOnlySettings<T extends ModeLink>(links: T[]): T[] {
  return links.filter((link) => !link.pm);
}

/** Personal providers that only feed product-management modules: shown as optional, never as errors. */
export const OPTIONAL_PROVIDERS = new Set(["jira", "cliq", "smtp"]);

/** AI model routes used only by product-management modules. */
export const HIDDEN_LLM_ROUTES = new Set(["copilot", "prototype"]);
