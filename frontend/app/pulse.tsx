"use client";
import { usePagePath } from "@/lib/paths";

import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import RefreshRoundedIcon from "@mui/icons-material/RefreshRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useCommandPalette } from "@/app/command-palette";
import { pageTitle } from "@/app/navigation";
import { canRefresh, personalSections, useRefresh } from "@/app/refresh";
import { useWorkspace } from "@/app/workspace";
import { Banner, PillButton } from "@/app/ui";
import { chrome, color, font, radii, typography, zIndex } from "@/app/ui/tokens";
import { api, peekGet } from "@/lib/api";
import { SLOW_REQUEST_EVENT } from "@/lib/http";
import { workspaceLocale, workspaceZone, zoneLabel } from "@/lib/workspace-time";

/** The workspace's own time (its time zone, never a fixed country), updated each minute. */
function WorkspaceClock() {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  if (!now) return null;
  let time = "";
  try {
    time = new Intl.DateTimeFormat(workspaceLocale(), { timeZone: workspaceZone(), hour: "2-digit", minute: "2-digit" }).format(now);
  } catch {
    return null;
  }
  return (
    <Typography component="time" dateTime={now.toISOString()} title={`Workspace time (${workspaceZone()})`}
      sx={{ display: { xs: "none", md: "block" }, fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
      {time} {zoneLabel(now)}
    </Typography>
  );
}

/** "Still working…" while any request takes longer than usual (lib/http.ts SLOW_MS). */
function SlowNotice() {
  const [count, setCount] = useState(0);
  useEffect(() => {
    const on = (event: Event) => setCount((n) => Math.max(0, n + Number((event as CustomEvent<number>).detail || 0)));
    window.addEventListener(SLOW_REQUEST_EVENT, on);
    return () => window.removeEventListener(SLOW_REQUEST_EVENT, on);
  }, []);
  return (
    <Typography role="status" aria-live="polite" sx={{ fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap" }}>
      {count > 0 ? "Still working… this takes longer than usual." : ""}
    </Typography>
  );
}

type Health = { last_run_age_seconds?: number | null; last_run_stale?: boolean; dead_letter?: boolean };

function formatAge(seconds: number | null | undefined) {
  if (seconds == null) return "";
  if (seconds < 60) return "just now";
  const hours = Math.floor(seconds / 3600);
  if (hours >= 24) return `${Math.floor(hours / 24)}d ago`;
  if (hours >= 1) return `${hours}h ago`;
  return `${Math.floor(seconds / 60)}m ago`;
}

/** Which refresh section a page reloads; pages without one manage their own runs. */
function refreshScope(path: string): string | null {
  if (path === "/") return "all";
  if (path.startsWith("/week")) return "overview";
  if (path.startsWith("/jira") || path.startsWith("/issues")) return "jira";
  if (path.startsWith("/cliq")) return "cliq";
  if (path.startsWith("/roadmap")) return "roadmap";
  if (path.startsWith("/codebase")) return "codebase";
  if (path.startsWith("/competitors")) return "competitors";
  if (path.startsWith("/launches")) return "all";
  if (path.startsWith("/notes") || path.startsWith("/lms") || path.startsWith("/prd") || path.startsWith("/prototype") || path.startsWith("/releases") || path.startsWith("/sales")) return "local";
  return null;
}

/** What the button does here, and how the workspace sync works (beside Refresh / Reload). */
function SyncInfo({ scope, marketingOnly }: { scope: string; marketingOnly: boolean }) {
  const lead = scope === "local" ? "Reload updates what this page shows."
    : scope === "all" ? "Update now brings in everything new, without waiting for the schedules."
      : `Refresh updates ${scope} now.`;
  return (
    <Box sx={{ p: 0.5, fontSize: font.size.caption, lineHeight: 1.45 }}>
      <Typography sx={{ ...typography.caption, color: "inherit", fontWeight: font.weight.semibold }}>{lead}</Typography>
      <Typography sx={{ ...typography.caption, color: "inherit", mt: 0.5 }}>Sync everything runs the jobs chosen in Settings → Pipelines → Sync, one after the other. Each job also runs on its own schedule.</Typography>
      {!marketingOnly ? <Typography sx={{ ...typography.caption, color: "inherit", opacity: 0.75, mt: 1.25 }}>Jira, Cliq and the roadmap sync per person, on their own schedule.</Typography> : null}
    </Box>
  );
}

export function PulseBar() {
  const cached = peekGet<Health>("/api/workspace/summary");
  const [health, setHealth] = useState<Health>(cached || {});
  const { tick, refreshing, message, refreshAll } = useRefresh();
  const { allows, can, marketingOnly } = useWorkspace();
  const { openPalette } = useCommandPalette();
  const path = usePagePath() || "/";
  const router = useRouter();

  useEffect(() => {
    api.workspaceSummary().then(setHealth).catch(() => null);
  }, [tick]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable)) return;
      if (event.key !== "g" || event.metaKey || event.ctrlKey || event.altKey) return;
      const next = (second: KeyboardEvent) => {
        window.removeEventListener("keydown", next, true);
        const routes: Record<string, string> = { h: "/", w: "/week", s: "/week", u: "/week?view=uat", p: "/settings/pipelines", c: "/settings/connections", r: "/settings/repositories", j: "/jira" };
        const to = routes[second.key.toLowerCase()];
        if (to) {
          second.preventDefault();
          router.push(to);
        }
      };
      window.addEventListener("keydown", next, true);
      window.setTimeout(() => window.removeEventListener("keydown", next, true), 800);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router]);

  // Marketing-only mode: a member's "Sync all" would refresh their Jira, Cliq and briefing, which are hidden.
  // The same for a role without any of them. Members reload the view instead; admins still run the daily sync.
  const scope = refreshScope(path) === "all" && !allows("pipelines.run") && (marketingOnly || !personalSections(can).length) ? "local" : refreshScope(path);
  const stale = Boolean(health.last_run_stale);
  const age = formatAge(health.last_run_age_seconds);
  const label = scope === "local" ? "Reload" : scope === "all" ? "Update now" : "Refresh";

  return (
    <>
      <Box
        component="header"
        className="pulse"
        sx={{
          px: { xs: 2, md: 4 },
          minHeight: chrome.header,
          display: "flex",
          alignItems: "center",
          gap: 1.5,
          borderBottom: `1px solid ${color.hairline}`,
          bgcolor: color.page,
          position: "sticky",
          top: 0,
          zIndex: zIndex.sticky,
        }}
      >
        <Typography component="h1" sx={{ ...typography.heading, m: 0, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {pageTitle(path)}
        </Typography>
        <SlowNotice />
        <WorkspaceClock />
        {scope ? (
          <Typography role="status" title={message || ""} sx={{ display: { xs: "none", sm: "flex" }, alignItems: "center", gap: 0.75, maxWidth: 280, fontSize: font.size.label, whiteSpace: "nowrap", textOverflow: "ellipsis", overflow: "hidden", color: stale && !message ? color.danger : color.muted }}>
            <Box component="span" aria-hidden sx={{ width: 6, height: 6, borderRadius: radii.round, flexShrink: 0, bgcolor: refreshing ? color.brand : stale ? color.danger : age ? color.success : color.hairlineHover }} className={refreshing ? "live-dot" : undefined} />
            {message || (age ? `Updated ${age}` : "Not updated yet")}
          </Typography>
        ) : null}
        <Tooltip title="Search (⌘K)">
          <IconButton onClick={() => openPalette()} aria-label="Search workspace" sx={{ display: { xs: "none", md: "inline-flex" } }}>
            <SearchRoundedIcon fontSize="small" />
          </IconButton>
        </Tooltip>
        {scope ? (
          <Tooltip title={<SyncInfo scope={scope} marketingOnly={marketingOnly} />} slotProps={{ tooltip: { sx: { maxWidth: 380 } } }}>
            <IconButton size="small" aria-label="How syncing works" sx={{ color: color.muted }}>
              <InfoOutlinedIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        ) : null}
        {scope && canRefresh(allows, scope, can) ? (
          <PillButton
            variant="gray"
            type="button"
            startIcon={<RefreshRoundedIcon className={refreshing ? "sync-spinning" : undefined} />}
            onClick={() => refreshAll(scope === "all" ? undefined : scope)}
            disabled={refreshing}
            title={scope === "all" ? "Bring in everything new from every connected source" : `Refresh ${scope}`}
          >
            {refreshing ? "Updating…" : label}
          </PillButton>
        ) : null}
        {refreshing ? <LinearProgress aria-label="Refreshing workspace" sx={{ position: "absolute", bottom: -1, left: 0, right: 0, height: 2, borderRadius: 0 }} /> : null}
      </Box>
      {health.dead_letter && scope ? (
        <Box sx={{ px: { xs: 2, md: 4 }, pt: 2 }}>
          <Banner severity="error">A scheduled briefing failed after retries. Open Pipelines to see the run, or use Refresh.</Banner>
        </Box>
      ) : null}
    </>
  );
}
