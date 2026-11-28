/**
 * Workspace URLs: pages live at `/workspace/<workspace>/<page>`. Plain functions (no React, no "use client"),
 * so server pages, client code, the middleware and tests/workspace-path.test.cjs share one definition.
 */

/** Workspace pages live under this prefix. */
export const WORKSPACE_PREFIX = "/workspace";

/** `/workspace/acme/launches` → { workspace: "acme", page: "/launches" }; other paths have no workspace. */
export function splitPath(pathname: string): { workspace: string; page: string } {
  const parts = (pathname || "/").split("/");
  if (parts[1] !== "workspace" || !parts[2]) return { workspace: "", page: pathname || "/" };
  return { workspace: parts[2], page: `/${parts.slice(3).join("/")}` };
}

/** The URL of a page in a workspace: `workspacePath("acme", "/launches")` → `/workspace/acme/launches`. */
export function workspacePath(workspace: string, path = "/"): string {
  const base = `${WORKSPACE_PREFIX}/${workspace}`;
  if (!path || path === "/") return base;
  return path.startsWith("/") || path.startsWith("?") ? `${base}${path}` : `${base}/${path}`;
}

/** `wsHref("acme", "/launches")` → `/workspace/acme/launches`. API, external and already-prefixed links are left alone. */
export function wsHref(workspace: string, path: string): string {
  if (!workspace || !path.startsWith("/") || path.startsWith("/api/")) return path;
  if (path === WORKSPACE_PREFIX || path.startsWith(`${WORKSPACE_PREFIX}/`)) return path;
  return workspacePath(workspace, path);
}
