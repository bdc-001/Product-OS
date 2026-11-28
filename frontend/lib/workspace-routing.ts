/**
 * Where a page request goes (used by middleware.ts). Pure, so tests/workspace-routing.test.cjs runs it as is.
 *
 * Pages live at `/workspace/<workspace>/<page>`. The workspace in the URL must be the one the session entered
 * (native mode: the `pos_ws` cookie the API sets; the API itself checks the session on every request). A
 * workspace is chosen once per sign-in, on the Enter page (a new sign-in clears `pos_ws`). There is no
 * switching while signed in: a link to another workspace lands on the current one, which tells the user to
 * sign out and enter the other workspace. Internal staff may open any workspace (support access).
 */

import { WORKSPACE_PREFIX } from "./workspace-path";

/** Page routes from before workspaces were in the URL (`/launches`; `/marketing` is Launches' old name): sent into the active workspace. */
export const APP_ROUTES = new Set([
  "artifacts", "console", "avatar", "cliq", "codebase", "comms", "competitors", "copilot", "design", "issues", "jira", "lms",
  "launches", "marketing", "notes", "onboarding", "prd", "prototype", "releases", "roadmap", "sales", "sense", "settings", "signals",
  "support", "week",
]);

/** First segments that are never a workspace address. Anything else at the top is an old `/<workspace>/...` link. */
export const NOT_WORKSPACE = new Set([
  "workspace", "enter", "sign-in", "sign-up", "sign-out", "api", "_next", "create-workspace",
  "verify-email", "forgot-password", "reset-password", "accept-invite", "sso-callback",
]);

/** Sign-in pages: open without a session (a signed-in person may use them too, e.g. to accept an invitation). */
export const AUTH_PAGES = new Set(["sign-in", "sign-up", "verify-email", "forgot-password", "reset-password", "accept-invite", "sso-callback"]);

/** Query parameter set when a link named another workspace: the shell explains how to open it. */
export const OTHER_PARAM = "other_workspace";

export type RouteDecision =
  | { kind: "next" }
  | { kind: "redirect"; to: string }
  | { kind: "enter"; next?: string; workspace?: string; fresh?: boolean };

export type RouteInput = {
  pathname: string;
  search?: string;
  /** Address of the workspace the session entered ("" when none). */
  active?: string | null;
  /** The session has not entered a workspace since it signed in. */
  fresh?: boolean;
  internalSlug?: string;
};

function workspaceUrl(slug: string, page = "", search = ""): string {
  return `${WORKSPACE_PREFIX}/${slug}${page && page !== "/" ? page : ""}${search}`;
}

/** Signed-in routing. */
export function routeSignedIn({ pathname, search = "", active, fresh = false, internalSlug = "internal" }: RouteInput): RouteDecision {
  const [, first = "", second = "", ...restParts] = pathname.split("/");
  const current = (active || "").toLowerCase();
  if (first === "enter") {
    // Entering happens right after sign-in. Once a workspace is open, /enter cannot switch to another one.
    return !fresh && current ? { kind: "redirect", to: workspaceUrl(current) } : { kind: "next" };
  }
  if (fresh) return { kind: "enter", fresh: true }; // typed, never filled in from the old URL
  if (!first) return current ? { kind: "redirect", to: workspaceUrl(current) } : { kind: "enter" };
  if (APP_ROUTES.has(first)) {
    return current ? { kind: "redirect", to: workspaceUrl(current, pathname, search) } : { kind: "enter", next: `${pathname}${search}` };
  }
  if (!NOT_WORKSPACE.has(first)) return { kind: "redirect", to: `${WORKSPACE_PREFIX}${pathname}${search}` }; // old `/<workspace>/...` link
  if (first !== "workspace") return { kind: "next" };
  if (!second) return current ? { kind: "redirect", to: workspaceUrl(current) } : { kind: "enter" };
  const wanted = second.toLowerCase();
  if (wanted === current || current === internalSlug.toLowerCase()) return { kind: "next" };
  const rest = `/${restParts.join("/")}${search}`;
  if (!current) return { kind: "enter", next: rest, workspace: wanted }; // signed in, no workspace open yet
  return { kind: "redirect", to: `${workspaceUrl(current)}?${OTHER_PARAM}=${encodeURIComponent(wanted)}` };
}

/** Native sign-in (AUTH_MODE=native): `signedIn` = a session cookie is present; `active` = `pos_ws`. */
export function routeNative({ pathname, search = "", signedIn, active, internalSlug = "internal" }: RouteInput & { signedIn: boolean }): RouteDecision {
  const first = pathname.split("/")[1] || "";
  if (first === "api" || first === "_next" || AUTH_PAGES.has(first)) return { kind: "next" };
  if (!signedIn) {
    const back = `${pathname}${search}`;
    return { kind: "redirect", to: back === "/" || first === "enter" ? "/sign-in" : `/sign-in?redirect_url=${encodeURIComponent(back)}` };
  }
  return routeSignedIn({ pathname, search, active, fresh: false, internalSlug });
}

/** Local (laptop) mode: no sign-in; the Enter page opens the local workspace. */
export function routeLocal({ pathname, search = "" }: RouteInput): RouteDecision {
  if (/^\/sign-(in|up)(\/|$)/.test(pathname)) return { kind: "redirect", to: "/enter" };
  const [, first = "", second = ""] = pathname.split("/");
  if (!first || (first === "workspace" && !second)) return { kind: "enter" };
  if (APP_ROUTES.has(first)) return { kind: "enter", next: `${pathname}${search}` };
  if (!NOT_WORKSPACE.has(first)) return { kind: "redirect", to: `${WORKSPACE_PREFIX}${pathname}${search}` };
  return { kind: "next" };
}

/** `/enter?…` for an "enter" decision. */
export function enterUrl(decision: Extract<RouteDecision, { kind: "enter" }>): string {
  const params = new URLSearchParams();
  if (decision.fresh) params.set("fresh", "1");
  if (decision.workspace) params.set("workspace", decision.workspace);
  if (decision.next && decision.next !== "/") params.set("next", decision.next);
  const query = params.toString();
  return `/enter${query ? `?${query}` : ""}`;
}
