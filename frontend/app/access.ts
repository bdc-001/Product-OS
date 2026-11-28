/**
 * Roles per section and module (backend/app/access.py). Every role gives each module one level: `none` (its pages
 * leave the sidebar and the command palette, and opening one shows "no access"), `view`, `edit` or `manage`.
 * Owners and admins have `manage` everywhere. The server enforces the same levels (403); this only shapes the UI.
 *
 * Pure functions (no React, no icons) so tests/access.test.cjs can run them directly.
 */

export const LEVELS = ["none", "view", "edit", "manage"] as const;
export type Level = (typeof LEVELS)[number];

export type ModuleId =
  | "sales.opportunities"
  | "marketing.launches"
  | "marketing.releases"
  | "marketing.avatar_videos"
  | "marketing.market_watch"
  | "product.briefing"
  | "product.jira"
  | "product.cliq"
  | "product.codebase"
  | "product.prototypes"
  | "product.prds"
  | "product.roadmap"
  | "knowledge.notes";

/** Level per module, as GET /api/me returns it. */
export type AccessMap = Partial<Record<string, Level>>;

/** Module names for messages (mirrors SECTIONS in backend/app/access.py; GET /api/roles has the full catalogue). */
export const MODULE_LABELS: Record<ModuleId, string> = {
  "sales.opportunities": "Opportunities & tasks",
  "marketing.launches": "Launches",
  "marketing.releases": "Releases",
  "marketing.avatar_videos": "Avatar videos",
  "marketing.market_watch": "Market watch",
  "product.briefing": "This week & briefing",
  "product.jira": "Jira",
  "product.cliq": "Cliq",
  "product.codebase": "Codebase",
  "product.prototypes": "Prototypes",
  "product.prds": "PRDs",
  "product.roadmap": "Roadmap",
  "knowledge.notes": "Notes & library",
};

export const LEVEL_LABELS: Record<Level, string> = { none: "No access", view: "View", edit: "Edit", manage: "Manage" };

const RANK: Record<Level, number> = { none: 0, view: 1, edit: 2, manage: 3 };
export const ADMIN_ROLES = ["owner", "admin"];

export function rank(level: string | undefined): number {
  return RANK[(level || "none") as Level] ?? 0;
}

/** The member's level on a module; owners and admins manage everything. */
export function levelOf(access: AccessMap | null | undefined, role: string | undefined, module: string): Level {
  if (ADMIN_ROLES.includes(role || "")) return "manage";
  const level = access?.[module];
  return level && level in RANK ? level : "none";
}

/** Whether the level reaches `wanted` (view by default). */
export function atLeast(level: string | undefined, wanted: Level = "view"): boolean {
  return rank(level) >= RANK[wanted];
}

/** The subset of a navigation link these rules read. */
export type AccessLink = {
  href: string;
  also?: string[];
  except?: string[];
  /** The module this page belongs to; pages without one (Settings, Internal console) are always open. */
  module?: ModuleId;
};

function matches(prefix: string, path: string): boolean {
  return prefix === "/" ? path === "/" : path === prefix || path.startsWith(`${prefix}/`);
}

/** Routes that are not navigation links themselves (detail pages). */
const EXTRA_ROUTES: [string, ModuleId][] = [
  ["/issues", "product.jira"],
  ["/sales", "sales.opportunities"],
];

/** The module a page (path inside the workspace, e.g. `/jira`) belongs to, or undefined for open pages. */
export function pageModule(path: string, links: AccessLink[]): ModuleId | undefined {
  const own = (link: AccessLink) =>
    !(link.except || []).some((prefix) => matches(prefix, path)) && [link.href, ...(link.also || [])].some((prefix) => matches(prefix, path));
  // The most specific link wins (`/sales/tasks` before `/sales`, `/settings/sales` before `/settings`).
  const hit = links
    .filter((link) => link.module && own(link))
    .sort((a, b) => b.href.length - a.href.length)[0];
  if (hit?.module) return hit.module;
  return EXTRA_ROUTES.find(([prefix]) => matches(prefix, path))?.[1];
}

/** Links the member may open: pages without a module, and those whose module they can at least view. */
export function viewableLinks<T extends AccessLink>(links: T[], levelFor: ((module: ModuleId) => Level) | null): T[] {
  if (!levelFor) return links; // access not known yet: keep the menu as it was
  return links.filter((link) => !link.module || atLeast(levelFor(link.module)));
}

/**
 * Where a member lands when Home is not theirs: the first page they can work in (edit or more), else the first
 * page they can view, else Settings.
 */
export function landingPath(links: AccessLink[], levelFor: (module: ModuleId) => Level): string {
  const pages = links.filter((link) => link.href !== "/" && link.module);
  const working = pages.find((link) => atLeast(levelFor(link.module as ModuleId), "edit"));
  const viewing = pages.find((link) => atLeast(levelFor(link.module as ModuleId)));
  return (working || viewing)?.href || "/settings";
}

/** Section and module structure (GET /api/roles `catalogue`). */
export type CatalogueSection = { id: string; label: string; modules: { id: string; label: string; description: string }[] };

/** "Sales: Edit · Marketing: View launches, market watch · Product: No access" for a role's access map. */
export function accessSummary(access: AccessMap, catalogue: CatalogueSection[]): string {
  return catalogue
    .map((section) => {
      const levels = section.modules.map((module) => ({ label: module.label, level: (access[module.id] || "none") as Level }));
      const distinct = Array.from(new Set(levels.map((entry) => entry.level)));
      if (distinct.length === 1) return `${section.label}: ${LEVEL_LABELS[distinct[0]]}`;
      const parts = (["manage", "edit", "view"] as Level[])
        .map((level) => {
          const names = levels.filter((entry) => entry.level === level).map((entry) => entry.label.toLowerCase());
          return names.length ? `${LEVEL_LABELS[level]} ${names.join(", ")}` : "";
        })
        .filter(Boolean);
      return `${section.label}: ${parts.join("; ")}`;
    })
    .join(" · ");
}

/** The level a whole section shows in the role editor: the shared level, or "" when its modules differ. */
export function sectionLevel(access: AccessMap, moduleIds: string[]): Level | "" {
  const levels = Array.from(new Set(moduleIds.map((id) => (access[id] || "none") as Level)));
  return levels.length === 1 ? levels[0] : "";
}
