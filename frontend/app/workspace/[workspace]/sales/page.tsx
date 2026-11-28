"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArchiveOutlinedIcon from "@mui/icons-material/ArchiveOutlined";
import BusinessCenterOutlinedIcon from "@mui/icons-material/BusinessCenterOutlined";
import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import CloudDownloadOutlinedIcon from "@mui/icons-material/CloudDownloadOutlined";
import ListAltRoundedIcon from "@mui/icons-material/ListAltRounded";
import PauseCircleOutlineRoundedIcon from "@mui/icons-material/PauseCircleOutlineRounded";
import PlayCircleOutlineRoundedIcon from "@mui/icons-material/PlayCircleOutlineRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import GridViewRoundedIcon from "@mui/icons-material/GridViewRounded";
import ViewListRoundedIcon from "@mui/icons-material/ViewListRounded";
import Box from "@mui/material/Box";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import type { Theme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { visuallyHidden } from "@mui/utils";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { useRefresh } from "@/app/refresh";
import { Banner, EmptyState, LoadMore, PageBody, PillButton, SectionLayout, StatusChip, useSectionView, useToast, viewHref, type SectionNavGroup } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { usePaged } from "@/lib/paged";
import { useWsHref } from "@/lib/paths";
import {
  DEAL_CLOSE, DEAL_SORTS, DEAL_UPDATED, formatAmount, formatDay, salesApi, todayInWorkspace,
  type DealCloseFilter, type DealFacets, type DealRow, type DealSort, type DealView, type SalesOverview,
} from "@/lib/sales";
import { AddDealDialog, PullDialog } from "./deal-dialogs";
import { StageChip, message, useDebounced } from "./shared";

const VIEWS = ["active", "paused", "archived", "all"] as const;
const VIEW_TITLES: Record<DealView, { title: string; subtitle: string }> = {
  active: { title: "Active opportunities", subtitle: "Deals the team is working on. Open one to see its next steps, people and history." },
  paused: { title: "Paused", subtitle: "Deals on hold. Resume one to bring it back to Active." },
  archived: { title: "Archived", subtitle: "Closed or dropped deals. Nothing is deleted: restore one to work on it again." },
  all: { title: "All opportunities", subtitle: "Every deal in this workspace: active, paused and archived." },
};

/** A row click opens the deal, except when it lands on a link or button inside the row. */
function fromControl(event: MouseEvent) {
  return Boolean((event.target as HTMLElement).closest("a, button, input, [role='button']"));
}

function DealName({ deal, href }: { deal: DealRow; href: string }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
        <Link component={NextLink} href={href} underline="hover" sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, color: color.text, lineHeight: 1.35, overflowWrap: "anywhere" }}>{deal.name || deal.company}</Link>
        {deal.paused ? <StatusChip label="Paused" tone="warning" /> : null}
        {deal.archived ? <StatusChip label="Archived" /> : null}
      </Box>
      <Typography sx={{ mt: 0.25, fontSize: font.size.caption, color: color.muted, lineHeight: 1.45, overflow: "hidden", textOverflow: "ellipsis", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}>
        {[deal.name && deal.name !== deal.company ? deal.company : "", deal.use_case].filter(Boolean).join(" · ") || "No use case yet"}
      </Typography>
    </Box>
  );
}

function AmountCell({ deal }: { deal: DealRow }) {
  const amount = formatAmount(deal.amount, deal.currency);
  return amount ? <>{amount}</> : <Box component="span" sx={{ color: color.muted }}>—</Box>;
}

/** The HubSpot close date; a past one on a live deal reads "Past" in the danger colour, under the date. */
function CloseCell({ deal }: { deal: DealRow }) {
  if (!deal.close_date) return <Box component="span" sx={{ color: color.muted }}>—</Box>;
  const past = !deal.archived && deal.close_date < todayInWorkspace();
  return (
    <Box component="span" sx={{ display: "inline-flex", flexDirection: "column", alignItems: "inherit", color: past ? color.danger : color.text }}>
      <Box component="span" sx={{ whiteSpace: "nowrap" }}>{formatDay(deal.close_date)}</Box>
      {past ? <Box component="span" sx={{ fontSize: font.size.label, whiteSpace: "nowrap" }}>Past close date</Box> : null}
    </Box>
  );
}

/**
 * The deal's next action and milestone, the same on rows and grid cards. The deal list has no field that says whether
 * the deal was prepared, so a deal with no open step and no milestone gets the prompt to prepare it.
 */
function NextLine({ deal, href, canManage, clamp }: { deal: DealRow; href: string; canManage: boolean; clamp?: boolean }) {
  const lines = clamp ? { display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" } : {};
  if (!deal.next_task && !deal.milestone) {
    return canManage ? (
      <Link component={NextLink} href={href} underline="hover" sx={{ fontSize: font.size.label, fontWeight: font.weight.medium, color: color.text, width: "fit-content" }}>
        Prepare this deal
      </Link>
    ) : (
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>No next step yet</Typography>
    );
  }
  return (
    <Box sx={{ display: "grid", gap: 0.25, minWidth: 0 }}>
      {deal.next_task ? (
        <Typography sx={{ fontSize: font.size.label, color: color.text, overflowWrap: "anywhere", ...lines }}>
          Next: {deal.next_task.title}{deal.next_task.due_date ? ` · ${formatDay(deal.next_task.due_date)}` : ""}
        </Typography>
      ) : null}
      {deal.milestone ? (
        <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere", ...lines }}>Milestone: {deal.milestone}</Typography>
      ) : null}
    </Box>
  );
}

type Step = { title: string; done: boolean; detail: string; action?: ReactNode };

/** Before HubSpot is set up, the empty list is a 3-step checklist: connect, choose the pipeline, pull. */
type Layout = "rows" | "grid";
const LAYOUT_KEY = "pos-sales-opportunities-layout";

/** Rows or grid, remembered in this browser (a per-viewer convenience; storage may be unavailable). */
function useLayout(member: string): [Layout, (layout: Layout) => void] {
  const [layout, setLayout] = useState<Layout>("rows");
  const key = `${LAYOUT_KEY}:${member}`;  // each member's own choice on a shared computer
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(key);
      if (saved === "grid" || saved === "rows") setLayout(saved);
    } catch {
      /* private window or blocked storage: keep rows */
    }
  }, [key]);
  const choose = (next: Layout) => {
    setLayout(next);
    try {
      window.localStorage.setItem(key, next);
    } catch {
      /* not remembered; still switched */
    }
  };
  return [layout, choose];
}

/** One opportunity as a grid card: every card has the same structure, so the grid lines up. */
function DealCard({ deal, href, canManage, onOpen }: { deal: DealRow; href: string; canManage: boolean; onOpen: (event: MouseEvent) => void }) {
  return (
    <Box onClick={onOpen} sx={{ display: "grid", gridTemplateRows: "auto auto 1fr auto", gap: 1, p: 2, minHeight: 176, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised, cursor: "pointer", minWidth: 0, "&:hover": { bgcolor: color.hoverFill } }}>
      <DealName deal={deal} href={href} />
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <StageChip stage={deal.stage} />
        <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{deal.owner_name || "Unassigned"}</Typography>
      </Box>
      <NextLine deal={deal} href={href} canManage={canManage} clamp />
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", fontSize: font.size.label, color: color.muted, fontVariantNumeric: "tabular-nums" }}>
        <span>{deal.amount ? formatAmount(deal.amount, deal.currency) : "No amount"}</span>
        <span>{deal.close_date ? <>Closes <CloseCell deal={deal} /></> : "No close date"}</span>
        <span>{deal.contact_count} contact{deal.contact_count === 1 ? "" : "s"}</span>
      </Box>
    </Box>
  );
}

function SetupChecklist({ overview, canManage, isAdmin, canConnect, onPull, onAdd }: {
  overview: SalesOverview;
  canManage: boolean;
  isAdmin: boolean;
  canConnect: boolean;
  onPull: () => void;
  onAdd: () => void;
}) {
  const connected = overview.hubspot.connected;
  const configured = overview.config.configured;
  const steps: Step[] = [
    {
      title: "Connect HubSpot",
      done: connected,
      detail: connected ? "HubSpot is connected for this workspace." : canConnect ? "Add the HubSpot key in Settings → Connections. It is shared by the team." : "Ask an admin to connect HubSpot in Settings → Connections.",
      action: !connected && canConnect ? <PillButton size="small" href="/settings/connections?provider=hubspot">Connect HubSpot</PillButton> : undefined,
    },
    {
      title: "Choose the pipeline and stages",
      done: configured,
      detail: configured
        ? `Pulling from ${overview.config.pipeline_label || "the saved pipeline"}${overview.config.stage_labels.length ? ` · ${overview.config.stage_labels.join(", ")}` : ""}.`
        : isAdmin ? "In Settings → Sales, pick which HubSpot pipeline and stages Loop reads." : "Ask an admin to choose the HubSpot pipeline and stages in Settings → Sales.",
      action: !configured && isAdmin ? <PillButton size="small" variant={connected ? "filled" : "gray"} disabled={!connected} href={connected ? "/settings/sales" : undefined}>Choose pipeline</PillButton> : undefined,
    },
    {
      title: "Pull deals",
      done: false,
      detail: "Find deals by owner, stage, last update or close date, and import them with their contacts.",
      action: canManage ? <PillButton size="small" variant={connected && configured ? "filled" : "gray"} disabled={!connected || !configured} startIcon={<CloudDownloadOutlinedIcon />} onClick={onPull}>Pull from HubSpot</PillButton> : undefined,
    },
  ];
  const current = steps.findIndex((step) => !step.done);
  return (
    <Box sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography component="h3" sx={{ ...typography.heading }}>Set up Sales</Typography>
      <Typography sx={{ ...typography.body, color: color.muted, mt: 0.5, maxWidth: 620 }}>Three steps to bring your HubSpot deals into Loop. After that, the daily sync keeps them current.</Typography>
      <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0, mt: 2.5, display: "grid", gap: 1.5 }}>
        {steps.map((step, index) => {
          const active = index === current;
          return (
            <Box component="li" key={step.title} sx={{ display: "flex", gap: 1.5, alignItems: "flex-start", p: 2, borderRadius: radii.lg, border: `1px solid ${active ? color.brandLine : color.hairline}`, bgcolor: active ? color.brandFill : color.raised }}>
              <Box aria-hidden sx={{ width: 28, height: 28, flexShrink: 0, borderRadius: "50%", display: "grid", placeItems: "center", fontSize: font.size.caption, fontWeight: font.weight.semibold,
                bgcolor: step.done ? color.success : active ? color.ink : color.nav, color: step.done || active ? color.onInk : color.muted, border: step.done || active ? 0 : `1px solid ${color.hairline}` }}>
                {step.done ? <CheckRoundedIcon sx={{ fontSize: 18 }} /> : index + 1}
              </Box>
              <Box sx={{ minWidth: 0, flex: 1 }}>
                <Typography sx={{ ...typography.subheading, fontSize: font.size.body }}>
                  {step.title}
                  <Box component="span" sx={visuallyHidden}>{step.done ? " (done)" : active ? " (next step)" : ""}</Box>
                </Typography>
                <Typography sx={{ ...typography.caption, color: color.muted, mt: 0.25, overflowWrap: "anywhere" }}>{step.detail}</Typography>
                {step.action && !step.done ? <Box sx={{ mt: 1.25 }}>{step.action}</Box> : null}
              </Box>
            </Box>
          );
        })}
      </Box>
      {canManage ? (
        <Typography sx={{ ...typography.caption, color: color.muted, mt: 2 }}>
          Not using HubSpot? <Link component="button" type="button" onClick={onAdd} sx={{ fontSize: "inherit", verticalAlign: "baseline", color: color.brandText }}>Add an opportunity by hand</Link>.
        </Typography>
      ) : null}
    </Box>
  );
}

function OpportunitiesView() {
  const router = useRouter();
  const toHref = useWsHref();
  const toast = useToast();
  const { tick } = useRefresh();
  const { allows, me } = useWorkspace();
  const canManage = allows("sales.manage");
  const isAdmin = allows("sales.admin");
  const canConnect = allows("connections.manage");
  const params = useSearchParams();
  const pathname = usePathname();
  const [view] = useSectionView(VIEWS);
  const [overview, setOverview] = useState<SalesOverview | null>(() => salesApi.peekOverview() ?? null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [stage, setStage] = useState("");
  const [owner, setOwner] = useState("");
  const [updated, setUpdated] = useState(0);
  const [close, setClose] = useState<DealCloseFilter>("");
  const [sort, setSort] = useState<DealSort>("updated");
  const [layout, setLayout] = useLayout(String(me?.user.id ?? "anon"));
  const [adding, setAdding] = useState(false);
  const [pulling, setPulling] = useState(false);
  const search = useDebounced(query.trim());
  // Wide screens show Amount and Close date as their own columns (and an Open button); narrower ones stack them.
  const wide = useMediaQuery((theme: Theme) => theme.breakpoints.up("xl"), { noSsr: true });

  // `?pull=1` (from Settings → Sales after saving the pipeline) opens Pull from HubSpot once, then leaves the URL.
  const wantsPull = params.get("pull") === "1";
  useEffect(() => {
    if (!wantsPull || !me) return;
    if (canManage) setPulling(true);
    const rest = new URLSearchParams(window.location.search);
    rest.delete("pull");
    const text = rest.toString();
    router.replace(`${pathname}${text ? `?${text}` : ""}`, { scroll: false });
  }, [wantsPull, me, canManage, pathname, router]);

  const list = usePaged<DealRow>(async (offset, limit) => {
    const page = await salesApi.deals({ view, q: search, stage, owner, updated, close, sort, offset, limit });
    return { items: page.deals, next: page.next_offset };
  }, JSON.stringify([view, search, stage, owner, updated, close, sort]), "sales-deals");
  const { refresh } = list;
  // Filter options with counts, for the deals the other filters leave (GET /sales/deals/facets).
  const [facets, setFacets] = useState<DealFacets | null>(null);
  useEffect(() => {
    let live = true;
    salesApi.dealFacets({ view, q: search, stage, owner, updated, close }).then((data) => { if (live) setFacets(data); }).catch(() => {});
    return () => { live = false; };
  }, [view, search, stage, owner, updated, close, tick]);

  const loadOverview = useCallback(async () => {
    try {
      setOverview(await salesApi.overview());
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, []);
  // Counts and filters on every Reload; the list loads its first page itself, then re-reads what is shown.
  const loadedOnce = useRef(false);
  useEffect(() => {
    void loadOverview();
    if (loadedOnce.current) void refresh();
    loadedOnce.current = true;
  }, [tick, loadOverview, refresh]);

  const reloadAll = () => Promise.all([loadOverview(), refresh()]);
  const counts = overview?.counts;
  const item = (id: DealView, label: string, icon: SectionNavGroup["items"][number]["icon"]) => ({ id, label, href: viewHref("/sales", VIEWS, id), icon, count: counts ? counts[id] : null });
  const nav: SectionNavGroup[] = [
    { items: [item("active", "Active", PlayCircleOutlineRoundedIcon), item("paused", "Paused", PauseCircleOutlineRoundedIcon), item("archived", "Archived", ArchiveOutlinedIcon)] },
    { items: [item("all", "All", ListAltRoundedIcon)] },
  ];
  const heading = VIEW_TITLES[view];
  const filtered = Boolean(query.trim() || stage || owner || updated || close);
  const setUp = Boolean(overview?.hubspot.connected && overview?.config.configured);
  // Not set up and nothing here yet: the list is the setup checklist (no filters to show).
  const checklist = Boolean(overview && !setUp && (view === "active" || view === "all") && counts && !counts.all && !filtered);
  const rows = list.items;
  const loading = list.loading && !rows.length;
  const dealHref = (id: number) => toHref(`/sales/${id}`);
  const open = (event: MouseEvent, id: number) => {
    if (fromControl(event)) return;
    router.push(dealHref(id));
  };
  const total = facets ? facets.total : counts ? counts[view] : null;
  const clear = () => {
    setQuery("");
    setStage("");
    setOwner("");
    setUpdated(0);
    setClose("");
  };
  const selectSx = { minWidth: 0 };
  const countItem = (item: { value: string; label: string; count: number }) => (
    <MenuItem key={item.value} value={item.value} sx={{ display: "flex", justifyContent: "space-between", gap: 2 }}>
      <span>{item.label}</span><Box component="span" sx={{ color: color.muted, fontVariantNumeric: "tabular-nums" }}>{item.count}</Box>
    </MenuItem>
  );

  return (
    <SectionLayout label="Opportunities" groups={nav} active={view}>
      <PageBody>
        <Box sx={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 2, flexWrap: "wrap", mb: 2.5 }}>
          <Box sx={{ minWidth: 0, flex: "1 1 360px" }}>
            <Typography component="h2" sx={{ ...typography.title }}>{heading.title}</Typography>
            <Typography sx={{ ...typography.body, color: color.muted, mt: 0.5, maxWidth: 680 }}>{heading.subtitle}</Typography>
          </Box>
          {canManage ? (
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
              <PillButton variant={setUp && counts && !counts.all ? "filled" : "gray"} startIcon={<CloudDownloadOutlinedIcon />} onClick={() => setPulling(true)}>Pull from HubSpot</PillButton>
              <PillButton variant={setUp && counts && !counts.all ? "gray" : "filled"} startIcon={<AddRoundedIcon />} onClick={() => setAdding(true)}>Add opportunity</PillButton>
            </Box>
          ) : null}
        </Box>
        {error ? <Banner severity="error" action={<PillButton size="small" variant="text" onClick={() => void reloadAll()}>Try again</PillButton>}>{error}</Banner> : null}
        {overview?.to_review ? (
          <Banner severity="info" action={<PillButton size="small" variant="text" href="/sales/review">Review</PillButton>}>
            {overview.to_review === 1 ? "1 meeting or email may belong to a deal." : `${overview.to_review} meetings or emails may belong to a deal.`} They count as evidence only after someone picks the deal.
          </Banner>
        ) : null}

        <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden" }}>
          <Box sx={{ display: checklist ? "none" : "grid", gap: 1.5, p: 2, borderBottom: `1px solid ${color.hairline}` }}>
            <Box sx={{ display: "flex", gap: 1.5, flexDirection: { xs: "column", sm: "row" }, alignItems: { sm: "center" } }}>
              <TextField
                size="small"
                placeholder="Search company, opportunity or use case"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                sx={{ flex: 1, minWidth: 0 }}
                slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search opportunities" } }}
              />
              <TextField select size="small" label="Sort by" value={sort} onChange={(e) => setSort(e.target.value as DealSort)} sx={{ minWidth: { sm: 210 } }} slotProps={{ inputLabel: { shrink: true } }}>
                {DEAL_SORTS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
              </TextField>
              <ToggleButtonGroup exclusive size="small" value={layout} onChange={(_e, next: Layout | null) => next && setLayout(next)} aria-label="Layout" sx={{ display: { xs: "none", md: "inline-flex" } }}>
                <ToggleButton value="rows" aria-label="Rows"><Tooltip title="Rows"><ViewListRoundedIcon fontSize="small" /></Tooltip></ToggleButton>
                <ToggleButton value="grid" aria-label="Grid"><Tooltip title="Grid"><GridViewRoundedIcon fontSize="small" /></Tooltip></ToggleButton>
              </ToggleButtonGroup>
            </Box>
            <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "repeat(2, minmax(0,1fr))", md: "repeat(4, minmax(0,1fr))" } }}>
              <TextField select size="small" label="Stage" value={stage} onChange={(e) => setStage(e.target.value)} sx={selectSx}
                slotProps={{ select: { displayEmpty: true, renderValue: (value) => (value ? String(value) : "All stages") }, inputLabel: { shrink: true } }}>
                <MenuItem value="">All stages</MenuItem>
                {(facets?.stages || []).map(countItem)}
              </TextField>
              <TextField select size="small" label="Owner" value={owner} onChange={(e) => setOwner(e.target.value)} sx={selectSx}
                slotProps={{ select: { displayEmpty: true, renderValue: (value) => (value ? facets?.owners.find((o) => o.value === value)?.label || String(value) : "All owners") }, inputLabel: { shrink: true } }}>
                <MenuItem value="">All owners</MenuItem>
                {(facets?.owners || []).map(countItem)}
              </TextField>
              <TextField select size="small" label="Last updated" value={updated} onChange={(e) => setUpdated(Number(e.target.value))} sx={selectSx} slotProps={{ inputLabel: { shrink: true } }}>
                {DEAL_UPDATED.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
              </TextField>
              <TextField select size="small" label="Close date" value={close} onChange={(e) => setClose(e.target.value as DealCloseFilter)} sx={selectSx}
                slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}>
                {DEAL_CLOSE.map(([value, label]) => <MenuItem key={value || "any"} value={value}>{label}</MenuItem>)}
              </TextField>
            </Box>
            {filtered ? (
              <Box><PillButton size="small" variant="text" onClick={clear}>Clear search and filters</PillButton></Box>
            ) : null}
          </Box>
          {list.error ? <Box sx={{ p: 2 }}><Banner severity="error">{list.error}</Banner></Box> : null}
          {loading ? (
            <Box sx={{ p: 3 }} role="status" aria-label="Loading opportunities">{[0, 1, 2, 3].map((n) => <Skeleton key={n} height={64} />)}</Box>
          ) : !rows.length ? (
            filtered ? (
              <Box sx={{ p: 3 }}>
                <EmptyState icon={BusinessCenterOutlinedIcon} title="No opportunities match" action={<PillButton size="small" variant="gray" onClick={clear}>Clear search and filters</PillButton>}>Try another search, stage, owner, update or close date.</EmptyState>
              </Box>
            ) : checklist && overview ? (
              <SetupChecklist overview={overview} canManage={canManage} isAdmin={isAdmin} canConnect={canConnect} onPull={() => setPulling(true)} onAdd={() => setAdding(true)} />
            ) : (
              <Box sx={{ p: 3 }}>
                <EmptyState
                  icon={BusinessCenterOutlinedIcon}
                  title={view === "active" || view === "all" ? "No opportunities yet" : view === "paused" ? "Nothing is paused" : "Nothing is archived"}
                  action={canManage && (view === "active" || view === "all") ? (
                    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "center" }}>
                      {setUp ? <PillButton size="small" startIcon={<CloudDownloadOutlinedIcon />} onClick={() => setPulling(true)}>Pull from HubSpot</PillButton> : null}
                      <PillButton size="small" variant={setUp ? "gray" : "filled"} startIcon={<AddRoundedIcon />} onClick={() => setAdding(true)}>Add opportunity</PillButton>
                    </Box>
                  ) : undefined}
                >
                  {view === "active" || view === "all"
                    ? setUp ? `HubSpot is set up (${overview?.config.pipeline_label || "your pipeline"}). Pull deals with their contacts and owner, or add one by hand.` : "Add a deal by hand."
                    : view === "paused" ? "Deals you pause from their page show here." : "Deals you archive from their page show here."}
                </EmptyState>
              </Box>
            )
          ) : (
            <>
              {layout === "grid" ? (
                <Box sx={{ display: { xs: "none", md: "grid" }, gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 1.5, p: 2 }}>
                  {rows.map((deal) => <DealCard key={deal.id} deal={deal} href={dealHref(deal.id)} canManage={canManage} onOpen={(event) => open(event, deal.id)} />)}
                </Box>
              ) : null}
              <TableContainer sx={{ display: { xs: "none", md: layout === "grid" ? "none" : "block" }, border: 0, borderRadius: 0, overflowX: "auto", width: "100%" }}>
                <Table size="small" aria-label="Opportunities" sx={{ tableLayout: "fixed", width: "100%", minWidth: wide ? 960 : 720, "& td": { py: 1.5, verticalAlign: "middle", borderColor: color.hairline }, "& th": { whiteSpace: "nowrap", py: 1.25 }, "& td:first-of-type, & th:first-of-type": { pl: 2.5 }, "& td:last-child, & th:last-child": { pr: 2.5 } }}>
                  <colgroup>
                    <col />
                    <col style={{ width: wide ? 190 : 150 }} />
                    <col style={{ width: wide ? 180 : 130 }} />
                    {wide ? <><col style={{ width: 130 }} /><col style={{ width: 140 }} /></> : <col style={{ width: 140 }} />}
                    <col style={{ width: wide ? 96 : 84 }} />
                    {wide ? <col style={{ width: 96 }} /> : null}
                  </colgroup>
                  <TableHead>
                    <TableRow>
                      <TableCell>Opportunity</TableCell>
                      <TableCell>Stage</TableCell>
                      <TableCell>Owner</TableCell>
                      {wide ? <><TableCell align="right">Amount</TableCell><TableCell>Close date</TableCell></> : <TableCell align="right">Amount · close</TableCell>}
                      <TableCell align="right">Contacts</TableCell>
                      {wide ? <TableCell align="right"><Box component="span" sx={visuallyHidden}>Actions</Box></TableCell> : null}
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {rows.map((deal) => (
                      <TableRow key={deal.id} hover onClick={(event) => open(event, deal.id)} sx={{ cursor: "pointer" }}>
                        <TableCell>
                          <DealName deal={deal} href={dealHref(deal.id)} />
                          <Box sx={{ mt: 0.75 }}><NextLine deal={deal} href={dealHref(deal.id)} canManage={canManage} clamp /></Box>
                        </TableCell>
                        <TableCell><StageChip stage={deal.stage} /></TableCell>
                        <TableCell sx={{ fontSize: font.size.caption, overflowWrap: "anywhere" }}>{deal.owner_name || <Box component="span" sx={{ color: color.muted }}>Unassigned</Box>}</TableCell>
                        {wide ? (
                          <>
                            <TableCell align="right" sx={{ fontSize: font.size.caption, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}><AmountCell deal={deal} /></TableCell>
                            <TableCell sx={{ fontSize: font.size.caption }}><CloseCell deal={deal} /></TableCell>
                          </>
                        ) : (
                          <TableCell align="right" sx={{ fontSize: font.size.caption, fontVariantNumeric: "tabular-nums" }}>
                            <Box sx={{ whiteSpace: "nowrap" }}><AmountCell deal={deal} /></Box>
                            {deal.close_date ? <Box sx={{ mt: 0.25, fontSize: font.size.label }}><CloseCell deal={deal} /></Box> : null}
                          </TableCell>
                        )}
                        <TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums", fontSize: font.size.caption }}>{deal.contact_count}</TableCell>
                        {wide ? <TableCell align="right"><PillButton size="small" variant="gray" href={`/sales/${deal.id}`}>Open</PillButton></TableCell> : null}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
              <Box sx={{ display: { xs: "block", md: "none" } }}>
                {rows.map((deal) => (
                  <Box key={deal.id} onClick={(event) => open(event, deal.id)} sx={{ p: 2, borderBottom: `1px solid ${color.hairline}`, cursor: "pointer", "&:hover": { bgcolor: color.hoverFill } }}>
                    <DealName deal={deal} href={dealHref(deal.id)} />
                    <Box sx={{ mt: 0.75 }}><NextLine deal={deal} href={dealHref(deal.id)} canManage={canManage} clamp /></Box>
                    <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mt: 1.25 }}>
                      <StageChip stage={deal.stage} />
                      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{deal.owner_name || "Unassigned"} · {deal.contact_count} contact{deal.contact_count === 1 ? "" : "s"}</Typography>
                    </Box>
                    {deal.amount || deal.close_date ? (
                      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", mt: 0.75, fontSize: font.size.label }}>
                        {deal.amount ? <Box component="span" sx={{ color: color.text, fontVariantNumeric: "tabular-nums" }}>{formatAmount(deal.amount, deal.currency)}</Box> : null}
                        {deal.close_date ? <Box component="span" sx={{ color: color.muted }}>Closes <CloseCell deal={deal} /></Box> : null}
                      </Box>
                    ) : null}
                  </Box>
                ))}
              </Box>
              <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Load more opportunities" />
            </>
          )}
          <Typography sx={{ display: checklist ? "none" : "block", px: 2.5, py: 1.5, borderTop: `1px solid ${color.hairline}`, fontSize: font.size.label, color: color.muted }}>
            Showing {rows.length}{list.hasMore ? "+" : ""}{total != null ? ` of ${total}${filtered ? " matching" : ""}` : ""}
          </Typography>
        </Paper>

        <AddDealDialog
          open={adding}
          onClose={() => setAdding(false)}
          stages={overview?.stages || []}
          owners={overview?.owners || []}
          defaultOwner={me?.user.name || ""}
          onCreated={(deal) => {
            setAdding(false);
            toast(`Added ${deal.name || deal.company}.`, { tone: "success" });
            void reloadAll();
            router.push(dealHref(deal.id));
          }}
        />
        <PullDialog
          open={pulling}
          onClose={() => setPulling(false)}
          overview={overview}
          onImported={({ created, updated, total: count, partial, prepared, prepareNote }) => {
            void reloadAll();
            if (partial) return;
            setPulling(false);
            const parts = [created ? `${created} new` : "", updated ? `${updated} updated` : ""].filter(Boolean).join(", ");
            toast(`Imported ${count} deal${count === 1 ? "" : "s"} from HubSpot${parts ? ` (${parts})` : ""}.${prepared ? ` Preparing ${prepared} new deal${prepared === 1 ? "" : "s"} in the background.` : ""}`, { tone: "success" });
            if (prepareNote) toast(prepareNote, { tone: "warning" });
          }}
        />
      </PageBody>
    </SectionLayout>
  );
}

export default function OpportunitiesPage() {
  return (
    <Suspense fallback={null}>
      <OpportunitiesView />
    </Suspense>
  );
}
