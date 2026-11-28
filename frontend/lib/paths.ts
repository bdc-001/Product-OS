"use client";

import { useCallback } from "react";
import { useParams, usePathname } from "next/navigation";

import { splitPath, wsHref } from "@/lib/workspace-path";

export { WORKSPACE_PREFIX, splitPath, workspacePath, wsHref } from "@/lib/workspace-path";

/** The page path without the workspace, for comparisons (`/launches`, `/settings/members`). */
export function usePagePath(): string {
  return splitPath(usePathname() || "/").page;
}

/** The workspace in the current URL ("" on routes outside a workspace, such as /enter). */
export function useWorkspaceSlug(): string {
  const params = useParams<{ workspace?: string }>();
  const pathname = usePathname() || "/";
  return (typeof params?.workspace === "string" && params.workspace) || splitPath(pathname).workspace;
}

/** Builds links inside the current workspace: `href("/launches")` → `/workspace/acme/launches`. */
export function useWsHref(): (path: string) => string {
  const workspace = useWorkspaceSlug();
  return useCallback((path: string) => wsHref(workspace, path), [workspace]);
}

/** The workspace in the browser's URL, for code outside React (the HTTP client). */
export function currentWorkspaceSlug(): string {
  if (typeof window === "undefined") return "";
  return splitPath(window.location.pathname).workspace;
}
