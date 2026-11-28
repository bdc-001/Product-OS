/**
 * The Sales section switch (`workspaces.sales_enabled`, default on; backend/app/sales_mode.py). Internal staff
 * turn it off per workspace from the internal console. While it is off, the Sales links leave the sidebar,
 * the command palette and Settings, and opening a Sales page sends you to the workspace's home. Nothing is deleted.
 *
 * Pure functions (no React, no icons) so tests/sales-mode.test.cjs can run them directly.
 */

/** The subset of a navigation link these rules read. */
export type SalesLink = {
  href: string;
  also?: string[];
  /** A Sales page: hidden when the Sales section is off. */
  sales?: boolean;
};

/** Sales routes, also when they are not navigation links themselves. */
const SALES_PREFIXES = ["/sales", "/settings/sales"];

function matches(prefix: string, path: string): boolean {
  return prefix === "/" ? path === "/" : path === prefix || path.startsWith(`${prefix}/`);
}

/** Whether a page (path inside the workspace, e.g. `/sales/12`) belongs to the Sales section. */
export function isSalesPage(path: string, links: SalesLink[] = []): boolean {
  if (SALES_PREFIXES.some((prefix) => matches(prefix, path))) return true;
  return links.some((link) => link.sales && [link.href, ...(link.also || [])].some((prefix) => matches(prefix, path)));
}

/** Links of a workspace: without the Sales links when the section is off. */
export function withoutSales<T extends SalesLink>(links: T[], salesEnabled: boolean): T[] {
  return salesEnabled ? links : links.filter((link) => !link.sales);
}
