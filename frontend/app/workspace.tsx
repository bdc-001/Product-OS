"use client";
import { setWorkspaceTime } from "@/lib/workspace-time";
import { usePagePath } from "@/lib/paths";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { clearHttpCache, setHttpScope } from "@/lib/http";
import { atLeast, levelOf as accessLevel, type Level, type ModuleId } from "@/app/access";
import { platform, type Me, type Permission, type Role } from "@/lib/platform";
import { WORKSPACE_HINT_COOKIE, nativeAuth } from "@/lib/session";

/** Pages shown before a workspace is open (sign-in steps, Enter, Create workspace). */
export const AUTH_OR_ENTER = /^\/(sign-in|sign-up|verify-email|forgot-password|reset-password|accept-invite|sso-callback|enter|create-workspace)(\/|$)/;

/** Owner 3, admin 2, every other role (Sales, Marketing, Product, Member, custom) 1. */
const RANK: Record<string, number> = { member: 1, admin: 2, owner: 3 };
const tier = (role: string | undefined) => (role ? RANK[role] || 1 : 0);

type WorkspaceState = {
  me: Me | null;
  loading: boolean;
  error: string;
  reload: () => Promise<void>;
  /** Whether the member's role is at least this tier (owner > admin > any other role). */
  hasRole: (role: Role) => boolean;
  /** Whether the signed-in member's role grants a permission (from GET /api/me). */
  allows: (permission: Permission) => boolean;
  /** Whether the member's role reaches `level` on a module (app/access.ts); owners and admins manage everything.
   * False until GET /api/me answers. */
  can: (module: ModuleId, level?: Level) => boolean;
  /** The member's level on a module ("none" until GET /api/me answers). */
  levelOf: (module: ModuleId) => Level;
  /** The role's name ("Owner", "Sales", a custom role's name). */
  roleLabel: string;
  /** Marketing-only mode (app/marketing-mode.ts): product-management modules are hidden. */
  marketingOnly: boolean;
  /** The Sales section (app/sales-mode.ts); on while GET /api/me loads or when the API does not say. */
  salesEnabled: boolean;
};

const WorkspaceContext = createContext<WorkspaceState>({
  me: null,
  loading: true,
  error: "",
  reload: async () => undefined,
  hasRole: () => false,
  allows: () => false,
  can: () => false,
  levelOf: () => "none",
  roleLabel: "",
  marketingOnly: false,
  salesEnabled: true,
});

export function useWorkspace() {
  return useContext(WorkspaceContext);
}

function hardReload(to = "/") {
  clearHttpCache();
  window.location.assign(to);
}

function enteredWorkspace(): string {
  const match = document.cookie.match(new RegExp(`(?:^|; )${WORKSPACE_HINT_COOKIE}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

/**
 * The session holds one entered workspace, shared by every tab (the `pos_ws` cookie shows which). When
 * another tab enters a different workspace or signs out, this tab follows (`/` opens the entered workspace)
 * instead of showing stale data. The Enter page changes it on purpose, so it is left alone.
 */
function SessionWatcher() {
  useEffect(() => {
    const seen = enteredWorkspace();
    const check = () => {
      if (document.visibilityState !== "visible" || /^\/enter(\/|$)/.test(window.location.pathname)) return;
      if (enteredWorkspace() !== seen) hardReload("/");
    };
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, []);
  return null;
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const path = usePagePath() || "/";
  const authPage = AUTH_OR_ENTER.test(path); // no workspace yet
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!authPage);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      const next = await platform.me();
      setHttpScope(next.workspace.slug);
      setWorkspaceTime(next.workspace.timezone, next.workspace.locale);
      setMe(next);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your workspace.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authPage) void reload();
  }, [authPage, reload]);

  const value = useMemo<WorkspaceState>(
    () => ({
      me,
      loading,
      error,
      reload,
      hasRole: (role: Role) => tier(me?.role) >= (RANK[role] || 99),
      allows: (permission: Permission) => Boolean(me?.permissions?.includes(permission)),
      can: (module: ModuleId, level: Level = "view") => Boolean(me) && atLeast(accessLevel(me?.access, me?.role, module), level),
      levelOf: (module: ModuleId) => (me ? accessLevel(me.access, me.role, module) : "none"),
      roleLabel: me?.role_label || (me?.role ? `${me.role[0].toUpperCase()}${me.role.slice(1)}` : ""),
      marketingOnly: Boolean(me?.workspace.marketing_only),
      salesEnabled: me?.workspace.sales_enabled !== false,
    }),
    [me, loading, error, reload],
  );

  return (
    <WorkspaceContext.Provider value={value}>
      {nativeAuth && !authPage ? <SessionWatcher /> : null}
      {children}
    </WorkspaceContext.Provider>
  );
}
