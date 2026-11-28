"use client";
import { usePagePath, useWorkspaceSlug, useWsHref, wsHref } from "@/lib/paths";

import AdminPanelSettingsOutlinedIcon from "@mui/icons-material/AdminPanelSettingsOutlined";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import MenuRoundedIcon from "@mui/icons-material/MenuRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import SettingsOutlinedIcon from "@mui/icons-material/SettingsOutlined";
import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import ButtonBase from "@mui/material/ButtonBase";
import Box from "@mui/material/Box";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState, type ReactNode } from "react";
import { CommandPaletteProvider, useCommandPalette } from "@/app/command-palette";
import { MARKETING_HOME } from "@/app/marketing-mode";
import { landingPath, MODULE_LABELS } from "@/app/access";
import { hiddenPage, isActive, moduleOfPage, primaryLinks, salesPage, visibleOutputs, type NavLink } from "@/app/navigation";
import { PlatformProvider, usePlatform } from "@/app/platform-state";
import { PulseBar } from "@/app/pulse";
import { useRefresh } from "@/app/refresh";
import { Banner, EmptyState, Logo, PillButton, useToast } from "@/app/ui";
import { AI_NOT_CONFIGURED_EVENT } from "@/lib/http";
import { EdgeToggle, navItemSx } from "@/app/ui/section-nav";
import { chrome, color, font, motion, radii, transition, typography, zIndex } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { nativeAuth, setViewCookie } from "@/lib/session";
import { signOut } from "@/lib/auth";
import { AUTH_OR_ENTER } from "@/app/workspace";
import { UserMenu } from "@/app/workspace-switcher";
import { api } from "@/lib/api";
import { prefetchSection } from "@/lib/prefetch";

const COLLAPSE_KEY = "pm-shell-collapsed";

function NavItem({ link, on, collapsed, live, badge, onNavigate }: { link: NavLink; on: boolean; collapsed: boolean; live?: boolean; badge?: ReactNode; onNavigate?: () => void }) {
  const toHref = useWsHref();
  const Icon = link.Icon;
  const body = (
    <Link
      component={NextLink}
      href={toHref(link.href)}
      prefetch
      underline="none"
      onClick={onNavigate}
      onPointerDown={() => prefetchSection(link.href)}
      onMouseEnter={() => prefetchSection(link.href)}
      onFocus={() => prefetchSection(link.href)}
      aria-label={collapsed ? link.label : undefined}
      aria-current={on ? "page" : undefined}
      sx={{ ...navItemSx({ on, collapsed }), width: collapsed ? 44 : "auto", mx: collapsed ? "auto" : 0 }}
    >
      <Icon />
      {collapsed ? null : <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis" }}>{link.label}</Box>}
      {live ? (
        <Box
          component="span"
          aria-label="Running"
          className="live-dot"
          sx={{ position: collapsed ? "absolute" : "static", top: 8, right: 8, ml: collapsed ? 0 : "auto", width: 6, height: 6, borderRadius: radii.round, bgcolor: color.brand, flexShrink: 0 }}
        />
      ) : badge && !collapsed ? (
        <Box component="span" sx={{ ml: "auto" }}>{badge}</Box>
      ) : null}
    </Link>
  );
  return collapsed ? (
    <Tooltip title={link.label} placement="right">
      <Box>{body}</Box>
    </Tooltip>
  ) : (
    body
  );
}

function GroupLabel({ label, collapsed, folded, onToggle }: { label: string; category?: NavLink["category"]; collapsed: boolean; folded?: boolean; onToggle?: () => void }) {
  if (collapsed) return <Box sx={{ height: "1px", bgcolor: color.hairline, mx: 1.5, my: 1.25 }} />;
  if (!onToggle) return <Typography component="h2" sx={{ ...typography.overline, px: 1.5, pt: 2.5, pb: 1, color: color.subtle }}>{label}</Typography>;
  // A foldable group (the Product team's tools): the label is the toggle.
  return (
    <Typography component="h2" sx={{ m: 0 }}>
      <ButtonBase
        onClick={onToggle}
        aria-expanded={!folded}
        sx={{ ...typography.overline, width: "100%", justifyContent: "space-between", px: 1.5, pt: 2.5, pb: 1, color: color.subtle, borderRadius: radii.md, "&:hover": { color: color.text } }}
      >
        {label}
        <ExpandMoreRoundedIcon sx={{ fontSize: 16, transform: folded ? "rotate(-90deg)" : "none", transition: `transform ${motion.duration.fast}ms ${motion.ease}` }} />
      </ButtonBase>
    </Typography>
  );
}

/** Groups that start folded; a group opens by itself while you are on one of its pages, and stays as you leave it. */
const FOLDABLE_GROUPS = new Set(["Marketing", "Sales", "Product", "Knowledge"]);
const FOLD_KEY = "pm-shell-open-groups";

function Navigation({ collapsed, path, onNavigate }: { collapsed: boolean; path: string; onNavigate?: () => void }) {
  const { enabled, running, pipelines } = usePlatform();
  const { me, marketingOnly, salesEnabled, levelOf } = useWorkspace();
  const levelFor = me ? levelOf : null;
  const outputs = useMemo(() => visibleOutputs(enabled, marketingOnly, salesEnabled, levelFor), [enabled, marketingOnly, salesEnabled, levelFor]);
  const runningIds = useMemo(() => new Set(running.map((p) => p.id)), [running]);
  const failing = useMemo(() => (pipelines?.pipelines || []).filter((p) => p.status === "connection_error").flatMap((p) => p.readiness.failing), [pipelines]);
  const groups = useMemo(() => {
    const out: { label: string; category: NavLink["category"]; links: NavLink[] }[] = [];
    for (const link of outputs) {
      const last = out[out.length - 1];
      if (last && last.label === link.group) last.links.push(link);
      else out.push({ label: link.group, category: link.category, links: [link] });
    }
    return out;
  }, [outputs]);
  const [openGroups, setOpenGroups] = useState<string[]>([]);
  useEffect(() => {
    try {
      setOpenGroups(JSON.parse(window.localStorage.getItem(FOLD_KEY) || "[]"));
    } catch {
      setOpenGroups([]);
    }
  }, []);
  const toggleGroup = (label: string) =>
    setOpenGroups((current) => {
      const next = current.includes(label) ? current.filter((g) => g !== label) : [...current, label];
      window.localStorage.setItem(FOLD_KEY, JSON.stringify(next));
      return next;
    });
  const settingsLink: NavLink = { href: "/settings", label: "Settings", Icon: SettingsOutlinedIcon, group: "Workspace" };
  const consoleLink: NavLink = { href: "/console", label: "Internal console", Icon: AdminPanelSettingsOutlinedIcon, group: "Workspace" };

  return (
    <>
      <Box component="nav" aria-label="Main navigation" sx={{ flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden", px: collapsed ? 1 : 1.5, pt: 1, pb: 1, display: "grid", alignContent: "start", gap: 0.5 }}>
        {primaryLinks(marketingOnly, levelFor).map((link) => (
          <NavItem key={link.href} link={link} collapsed={collapsed} on={isActive(link, path)} onNavigate={onNavigate} />
        ))}
        {me?.internal?.length ? <NavItem link={consoleLink} collapsed={collapsed} on={isActive(consoleLink, path)} onNavigate={onNavigate} /> : null}
        {groups.map((group) => {
          const foldable = FOLDABLE_GROUPS.has(group.label);
          const here = group.links.some((link) => isActive(link, path));
          const folded = foldable && !collapsed && !here && !openGroups.includes(group.label);
          return (
            <Box key={group.label} sx={{ display: "grid", gap: 0.25 }}>
              <GroupLabel label={group.label} category={group.category} collapsed={collapsed} folded={folded}
                onToggle={foldable && !here ? () => toggleGroup(group.label) : undefined} />
              {folded ? null : group.links.map((link) => (
                <NavItem key={link.href} link={link} collapsed={collapsed} on={isActive(link, path)} onNavigate={onNavigate} live={(link.pipelines || []).some((id) => runningIds.has(id))} />
              ))}
            </Box>
          );
        })}
      </Box>
      <Box sx={{ borderTop: `1px solid ${color.hairline}`, px: collapsed ? 1 : 1.5, py: 1.25, display: "grid", gap: 0.5 }}>
        <NavItem
          link={settingsLink}
          collapsed={collapsed}
          on={path.startsWith("/settings")}
          onNavigate={onNavigate}
          live={running.length > 0}
          badge={
            failing.length ? (
              <Box component="span" title={`${new Set(failing).size} connection needs attention`} sx={{ display: "block", width: 6, height: 6, borderRadius: radii.round, bgcolor: color.danger }} />
            ) : undefined
          }
        />
        <Box sx={{ mt: 0.5 }}>
          <UserMenu collapsed={collapsed} />
        </Box>
      </Box>
    </>
  );
}

/**
 * A link named another workspace (the middleware sends it here with `?other_workspace=<address>`). A workspace
 * is chosen once per sign-in, so this explains how to open the other one instead of switching silently.
 */
function OtherWorkspaceNotice({ current }: { current: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const other = (params.get("other_workspace") || "").replace(/[^a-z0-9-]/g, "").slice(0, 80);
  if (!other) return null;
  const dismiss = () => {
    const next = new URLSearchParams(params.toString());
    next.delete("other_workspace");
    const query = next.toString();
    router.replace(`${pathname}${query ? `?${query}` : ""}`);
  };
  return (
    <Box sx={{ px: { xs: 2, md: 4 }, pt: 2, flexShrink: 0 }}>
      <Banner severity="info">
        That link is for the <strong>{other}</strong> workspace, but you are signed in to <strong>{current}</strong>. To open{" "}
        <strong>{other}</strong>, sign out, sign in again and enter <strong>{other}</strong> as the workspace address.
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 1.25 }}>
          {nativeAuth ? <OtherWorkspaceSignOut /> : null}
          <PillButton size="small" variant="text" onClick={dismiss}>
            Stay in {current}
          </PillButton>
        </Box>
      </Banner>
    </Box>
  );
}

function OtherWorkspaceSignOut() {
  return (
    <PillButton size="small" onClick={() => void signOut()}>
      Sign out
    </PillButton>
  );
}

/** Pages whose main work needs AI models: they show the setup notice while the workspace has none. */
const AI_PAGES = ["/launches", "/releases", "/codebase", "/competitors", "/prd", "/prototype", "/avatar", "/settings/pipelines", "/settings/design"];

/** One prompt, whatever page asked: an action refused because AI models are not set up (409 ai_not_configured). */
function useAiSetupPrompt(canSetUp: boolean, workspaceSlug: string) {
  const toast = useToast();
  const router = useRouter();
  useEffect(() => {
    let last = 0;
    const onRefused = (event: Event) => {
      if (Date.now() - last < 4000) return; // a page that retries quietly must not stack prompts
      last = Date.now();
      const text = String((event as CustomEvent).detail || "AI models are not set up for this workspace.");
      toast(canSetUp ? text : `${text.split(" An admin")[0]} Ask a workspace admin to set them up.`, {
        tone: "warning",
        action: canSetUp ? { label: "Set up", onClick: () => router.push(wsHref(workspaceSlug, "/settings/connections?provider=llm")) } : undefined,
      });
    };
    window.addEventListener(AI_NOT_CONFIGURED_EVENT, onRefused);
    return () => window.removeEventListener(AI_NOT_CONFIGURED_EVENT, onRefused);
  }, [canSetUp, workspaceSlug, toast, router]);
}

function Frame({ children }: { children: ReactNode }) {
  const path = usePagePath() || "/";
  const workspaceSlug = useWorkspaceSlug();
  // AC-4628: output files load outside the API client; the proxy reads this to know which workspace they are for.
  useEffect(() => { if (workspaceSlug) setViewCookie(workspaceSlug); }, [workspaceSlug]);
  const { me, error, loading, marketingOnly, salesEnabled, can, levelOf } = useWorkspace();
  useAiSetupPrompt(Boolean(me?.permissions?.includes("connections.manage")), workspaceSlug);
  const { openPalette } = useCommandPalette();
  const router = useRouter();
  // The workspace's home for this member: Home (the briefing), Launches in marketing-only mode, or else the first
  // page their role can work in (app/access.ts).
  const home = useMemo(() => {
    if (!me) return marketingOnly ? MARKETING_HOME : "/";
    if (marketingOnly ? can("marketing.launches") : can("product.briefing")) return marketingOnly ? MARKETING_HOME : "/";
    return landingPath(visibleOutputs(null, marketingOnly, salesEnabled), levelOf);
  }, [me, marketingOnly, salesEnabled, can, levelOf]);
  // Marketing-only mode: Home and product-management pages send you to Launches (also typed or old links).
  // Sales off: Sales pages send you to the workspace's home (Launches in marketing-only mode).
  // Roles per module: Home sends a role without the briefing to its first page; another page whose module the
  // role cannot view shows "no access" instead of calling an API that answers 403.
  // Until GET /api/me answers, the mode and the role are unknown: hold such pages so they never call a blocked API first.
  const unknown = !me && loading;
  const pageMod = moduleOfPage(path);
  const marketingHidden = hiddenPage(path) && marketingOnly;
  const salesHidden = salesPage(path) && !salesEnabled && Boolean(me);
  const homeHidden = Boolean(me) && path === "/" && home !== "/" && !marketingHidden;
  const noAccess = Boolean(me && pageMod && !homeHidden && !marketingHidden && !salesHidden && !can(pageMod));
  const redirecting = ((hiddenPage(path) || salesPage(path) || Boolean(pageMod)) && unknown) || marketingHidden || salesHidden || homeHidden;
  useEffect(() => {
    if (marketingHidden || salesHidden || homeHidden) router.replace(wsHref(workspaceSlug, home));
  }, [marketingHidden, salesHidden, homeHidden, home, router, workspaceSlug]);
  const { tick } = useRefresh();
  const [stash, setStash] = useState<{ branch?: string } | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  useEffect(() => setMobileOpen(false), [path]);

  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem(COLLAPSE_KEY) === "1");
    } catch {
      /* private mode */
    }
  }, []);

  useEffect(() => {
    if (!path.startsWith("/codebase") || !can("product.codebase")) {
      setStash(null);
      return;
    }
    api
      .codebaseStatus()
      .then((data) => setStash(data.stashed || data.stashed_note ? { branch: data.stashes?.[0]?.branch || "" } : null))
      .catch(() => null);
  }, [path, tick, can]);

  function toggleCollapsed() {
    setCollapsed((value) => {
      const next = !value;
      try {
        window.localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
      } catch {
        /* private mode */
      }
      return next;
    });
  }

  const studioCanvas = /^\/prototype\/\d+/.test(path) && !path.includes("/embed");
  const notesCanvas = path.startsWith("/notes");
  const bare = path.startsWith("/onboarding");
  const rail = collapsed ? chrome.railCollapsed : chrome.rail;

  return (
    <Box
      className="platform"
      sx={{
        display: "grid",
        gridTemplateColumns: { xs: "1fr", md: bare ? "1fr" : `${rail}px minmax(0,1fr)` },
        minHeight: "100vh",
        bgcolor: color.page,
        transition: transition("grid-template-columns"),
      }}
    >
      <Link href="#main-content" className="skip-link">
        Skip to content
      </Link>
      {bare ? null : (
        <>
          <Box sx={{ display: { xs: "flex", md: "none" }, alignItems: "center", gap: 1, px: 1.5, py: 1, bgcolor: color.nav, borderBottom: `1px solid ${color.hairline}`, position: "sticky", top: 0, zIndex: 10 }}>
            <IconButton aria-label="Open navigation" onClick={() => setMobileOpen(true)}>
              <MenuRoundedIcon />
            </IconButton>
            <Box sx={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", gap: 1, color: color.text }}>
              <Logo variant="mark" height={22} />
              <Typography sx={{ ...typography.subheading, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{me?.workspace.name || "Loop"}</Typography>
            </Box>
            <IconButton aria-label="Search" onClick={() => openPalette()}>
              <SearchRoundedIcon />
            </IconButton>
          </Box>
          <Drawer anchor="left" open={mobileOpen} onClose={() => setMobileOpen(false)} sx={{ display: { md: "none" } }} slotProps={{ paper: { sx: { width: 284, p: 0, bgcolor: color.nav, borderLeft: 0, borderRight: `1px solid ${color.hairline}`, display: "flex", flexDirection: "column" } } }}>
            <Box sx={{ display: "flex", alignItems: "center", minHeight: chrome.header, px: 2.5, borderBottom: `1px solid ${color.hairline}`, color: color.text, flexShrink: 0 }}>
              <Logo height={24} />
            </Box>
            <Navigation collapsed={false} path={path} onNavigate={() => setMobileOpen(false)} />
          </Drawer>
          <Box
            component="aside"
            sx={{
              display: { xs: "none", md: "flex" },
              position: "sticky",
              top: 0,
              zIndex: zIndex.header + 1,
              height: "100vh",
              flexDirection: "column",
              bgcolor: color.nav,
              borderRight: `1px solid ${color.hairline}`,
            }}
          >
            <Box sx={{ display: "flex", alignItems: "center", justifyContent: collapsed ? "center" : "flex-start", minHeight: chrome.header, px: collapsed ? 0 : 2.5, borderBottom: `1px solid ${color.hairline}`, color: color.text, flexShrink: 0 }}>
              <Logo variant={collapsed ? "mark" : "lockup"} height={collapsed ? 26 : 24} />
            </Box>
            <EdgeToggle collapsed={collapsed} onClick={toggleCollapsed} label="sidebar" sx={{ right: -14, top: chrome.header + 20 }} />
            <Navigation collapsed={collapsed} path={path} />
          </Box>
        </>
      )}
      <Box
        id="main-content"
        tabIndex={-1}
        component="main"
        className="workspace"
        sx={{
          minWidth: 0,
          bgcolor: color.page,
          height: studioCanvas ? "100vh" : { xs: "auto", md: "100vh" },
          maxHeight: studioCanvas ? "100vh" : { md: "100vh" },
          overflow: studioCanvas ? "hidden" : notesCanvas ? { xs: "auto", md: "hidden" } : "auto",
          overflowX: "hidden",
          display: { md: notesCanvas ? "flex" : undefined },
          flexDirection: notesCanvas ? "column" : undefined,
          WebkitOverflowScrolling: "touch",
        }}
      >
        {studioCanvas || bare ? null : (
          <Box sx={notesCanvas ? { flexShrink: 0 } : undefined}>
            <Suspense fallback={null}>
              <PulseBar />
            </Suspense>
          </Box>
        )}
        {error && !loading ? (
          <Box sx={{ px: { xs: 2, md: 4 }, pt: 2 }}>
            <Banner severity="error">{error}</Banner>
          </Box>
        ) : null}
        <Suspense fallback={null}>
          <OtherWorkspaceNotice current={me?.workspace.name || workspaceSlug} />
        </Suspense>
        {/* Support access has no banner (it took space); visits are still audited in both workspaces' logs. */}
        {me?.ai && !me.ai.ready && AI_PAGES.some((prefix) => path === prefix || path.startsWith(`${prefix}/`)) ? (
          <Box sx={{ px: { xs: 2, md: 4 }, pt: 2, flexShrink: 0 }}>
            <Banner severity="info">
              {me.ai.problem} Pipelines and actions that use AI are paused until then.{" "}
              {me.permissions?.includes("connections.manage") ? (
                <Link component={NextLink} href={wsHref(workspaceSlug, "/settings/connections?provider=llm")} sx={{ fontWeight: font.weight.semibold }}>
                  Set up AI models
                </Link>
              ) : (
                "Ask a workspace admin to set them up."
              )}
            </Banner>
          </Box>
        ) : null}
        {stash ? (
          <Box sx={{ px: { xs: 2, md: 4 }, pt: 2, flexShrink: 0 }}>
            <Banner severity="warning">
              Local code changes are saved in a stash{stash.branch ? ` on ${stash.branch}` : ""}.{" "}
              <Link component={NextLink} href={wsHref(workspaceSlug, "/settings/repositories")} sx={{ fontWeight: font.weight.semibold }}>
                Review in Repositories
              </Link>
            </Banner>
          </Box>
        ) : null}
        {redirecting ? null : noAccess && pageMod ? (
          <Box sx={{ px: { xs: 2, md: 4 }, py: { xs: 3, md: 5 }, maxWidth: 720 }}>
            <EmptyState
              icon={LockOutlinedIcon}
              title={`You don't have access to ${MODULE_LABELS[pageMod]}`}
              action={home !== path ? <PillButton variant="gray" href={home}>Go to your home page</PillButton> : undefined}
            >
              Your role ({me?.role_label || me?.role}) does not include it. Ask a workspace admin.
            </EmptyState>
          </Box>
        ) : notesCanvas ? <Box sx={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" }}>{children}</Box> : children}
      </Box>
    </Box>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePagePath() || "/";
  if (/\/prototype\/\d+\/embed\/?$/.test(path) || AUTH_OR_ENTER.test(path)) {
    return <>{children}</>;
  }
  return (
    <PlatformProvider>
      <CommandPaletteProvider>
        <Frame>{children}</Frame>
      </CommandPaletteProvider>
    </PlatformProvider>
  );
}
