"use client";

import { color, font, radii, typography } from "@/app/ui/tokens";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import NextLink from "next/link";
import { ContentRulesPanel } from "./content-rules";
import { Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, IconButton, InputAdornment, LinearProgress, Link, Menu, MenuItem, Paper, Tab, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Tabs, TextField, Tooltip, Typography } from "@mui/material";
import { visuallyHidden } from "@mui/utils";
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import DoNotDisturbOnOutlinedIcon from "@mui/icons-material/DoNotDisturbOnOutlined";
import DownloadRoundedIcon from "@mui/icons-material/DownloadRounded";
import ErrorOutlineRoundedIcon from "@mui/icons-material/ErrorOutlineRounded";
import HistoryRoundedIcon from "@mui/icons-material/HistoryRounded";
import ListAltRoundedIcon from "@mui/icons-material/ListAltRounded";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import PlayCircleOutlineRoundedIcon from "@mui/icons-material/PlayCircleOutlineRounded";
import ReplayRoundedIcon from "@mui/icons-material/ReplayRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import TaskAltRoundedIcon from "@mui/icons-material/TaskAltRounded";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import Stack from "@/app/ui/stack";
import { AppDialog, Banner, EmptyState, PageBody, MarkdownBlock, LoadMore, PillButton, SectionLayout, StatusChip, useSectionView, viewHref, type SectionNavGroup, type SectionNavItem } from "@/app/ui";
import { absoluteTime, relativeTime } from "@/app/ui/platform";
import { useRefresh } from "@/app/refresh";
import { useWorkspace } from "@/app/workspace";
import { marketingApi, type Campaign, type CampaignState, type FeatureFilter, type FeatureInput, type MarketingWorkspace } from "@/lib/marketing";
import { usePaged } from "@/lib/paged";
import { useWsHref } from "@/lib/paths";
import Mastersheet from "./mastersheet";
import DiscoveryReview from "./discovery-review";
import { RunError, RunPanel, runState as runVisual } from "./run-view";
import { SceneList, VideoStage } from "./media";
import type { BackgroundJob } from "@/lib/api";

const empty: FeatureInput = {
  name: "", description: "", summary: "", audience: "", benefit: "", notes: "", status: "draft",
  module: "", priority: "P1", hook: "", start_date: "", end_date: "", sheet_status: "Not started",
  script: "", video: "", tag: "New",
};
const sheetStatuses = ["Not started", "In Progress", "Completed"] as const;
const priorities = ["P1", "P2", "P3"] as const;
const channels = ["linkedin", "youtube", "article", "document"] as const;
const channelLabels = { linkedin: "LinkedIn", youtube: "YouTube", article: "Article", document: "Documents" };
function LegacyCampaignPreview({ campaign, close }: { campaign: Campaign; close: () => void }) {
  const [tab, setTab] = useState("strategy");
  const [copyMessage, setCopyMessage] = useState("");
  const strategy = campaign.content.strategy;
  const copy = campaign.content[tab as typeof channels[number]];
  return <Dialog open onClose={close} maxWidth="lg" fullWidth><DialogTitle>{campaign.feature_snapshot.name}<Typography variant="body2" color="text.secondary">Campaign {campaign.id} · Feature version {campaign.feature_revision} · {campaign.status}</Typography></DialogTitle>
    <Tabs value={tab} onChange={(_, value) => { setTab(value); setCopyMessage(""); }} variant="scrollable" sx={{ px: 2 }}><Tab value="strategy" label="Strategy" />{channels.map(c => <Tab key={c} value={c} label={channelLabels[c]} />)}<Tab value="video" label="Video" /><Tab value="files" label="Files" /></Tabs>
    <DialogContent dividers sx={{ minHeight: 450 }}>
      {campaign.error && <Alert severity="warning" sx={{ mb: 2 }}>{campaign.error}</Alert>}
      {tab === "strategy" && (strategy ? <Stack spacing={3}><Typography variant="h5">{strategy.positioning}</Typography><Typography><strong>Buyer problem</strong><br />{strategy.buyer_pain}</Typography><Typography><strong>Why this feature</strong><br />{strategy.differentiation}</Typography><Box>{strategy.pillars?.map(p => <Chip key={p} label={p} sx={{ m: 0.5, maxWidth: "100%", height: "auto", "& .MuiChip-label": { whiteSpace: "normal", py: 1 } }} />)}</Box>{strategy.content_ideas?.map((idea, i) => <Paper key={i} variant="outlined" sx={{ p: 2 }}><Typography variant="overline">{idea.channel}</Typography><Typography sx={{ fontWeight: font.weight.semibold }}>{idea.idea}</Typography><Typography color="text.secondary">{idea.angle}</Typography></Paper>)}<Typography><strong>Call to action:</strong> {strategy.cta}</Typography></Stack> : <Typography>Content has not been generated yet.</Typography>)}
      {channels.includes(tab as typeof channels[number]) && (copy ? <><Stack direction="row" justifyContent="space-between" spacing={2} sx={{ mb: 2 }}><Typography variant="h5">{copy.title}</Typography><Button onClick={async () => { try { await navigator.clipboard.writeText(copy.body); setCopyMessage("Copied"); } catch { setCopyMessage("Copy unavailable; download the file instead."); } }}>Copy</Button></Stack>{copyMessage && <Typography variant="caption">{copyMessage}</Typography>}<MarkdownBlock>{copy.body}</MarkdownBlock></> : <Typography>This content is not available yet.</Typography>)}
      {tab === "video" && <Stack spacing={2}>
        <VideoStage campaign={campaign} assets={campaign.assets} />
        <SceneList scenes={campaign.content.video?.scenes} />
      </Stack>}
      {tab === "files" && <Stack spacing={1}>{campaign.assets.map(asset => <Paper key={asset.filename} variant="outlined" sx={{ p: 2, display: "flex", gap: 2, alignItems: "center" }}><Typography sx={{ flex: 1 }}>{asset.filename}</Typography><Button href={marketingApi.file(campaign.id, asset.filename)} startIcon={<DownloadRoundedIcon />}>Download</Button>{asset.drive_url && <Button href={asset.drive_url} target="_blank" rel="noreferrer">Drive</Button>}</Paper>)}{!campaign.assets.length && <Typography>No files generated yet.</Typography>}</Stack>}
    </DialogContent><DialogActions>{campaign.drive_url && <Button href={campaign.drive_url} target="_blank" rel="noreferrer">Open Drive folder</Button>}<Button onClick={close}>Close</Button></DialogActions>
  </Dialog>;
}

/** Films can be approved once rendered, even if another format of the same campaign needs a retry. */
function canApprove(item: Campaign): boolean {
  if (["queued", "planning", "generating", "rendering", "uploading"].includes(item.status)) return false;
  return item.status === "review" || Boolean(item.awaiting_review?.length);
}

/** The section's views: feature lists by stage, then the runs (all in the sub-bar). */
const VIEWS = ["all", "active", "attention", "completed", "not_selected", "runs"] as const;
type View = (typeof VIEWS)[number];
const FEATURE_VIEW_SET = new Set<string>(["active", "attention", "completed", "not_selected", "all"]);
const VIEW_TITLES: Record<View, { title: string; subtitle: string }> = {
  active: { title: "Ready to launch", subtitle: "Shipped features worth announcing. Create their content, or open what is already made." },
  attention: { title: "Needs fixing", subtitle: "Launches whose content could not be made. Open one to see why, then try again." },
  completed: { title: "Launched", subtitle: "Launches whose content is finished and filed in Drive." },
  not_selected: { title: "Not selected", subtitle: "Shipped features Loop chose not to announce, each with its reason. Edit a brief to have it checked again." },
  all: { title: "All launches", subtitle: "Every launch, kept in step with your Google Sheet." },
  runs: { title: "Content", subtitle: "Everything made for your launches: review it, approve it, or open its files." },
};
const RUN_FILTERS: [CampaignState, string][] = [["review", "Awaiting your review"], ["all", "All content"], ["active", "Being made"], ["attention", "Failed"], ["completed", "Completed"]];

function MarketingView() {
  const toHref = useWsHref();
  const [data, setData] = useState<MarketingWorkspace | null>(() => marketingApi.peekWorkspace() ?? null);
  const [view, setView] = useSectionView(VIEWS);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [actionsAnchor, setActionsAnchor] = useState<HTMLElement | null>(null);
  const moreButton = useRef<HTMLButtonElement | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [add, setAdd] = useState(false);
  const [runQuery, setRunQuery] = useState("");
  const [runSearch, setRunSearch] = useState("");
  const [runState, setRunState] = useState<CampaignState>("all");
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [addError, setAddError] = useState("");
  const [newRow, setNewRow] = useState<FeatureInput>({ ...empty });
  const trackedRepositories = (data?.repositories || []).filter(r => r.tracked);
  const [saving, setSaving] = useState(false);
  const [starting, setStarting] = useState(false);
  const [approving, setApproving] = useState<number | null>(null);
  const [job, setJob] = useState<BackgroundJob | null>(null);
  const [preview, setPreview] = useState<number | null>(null);
  const [previewFormat, setPreviewFormat] = useState("");
  const openPreview = useCallback((id: number, format = "") => { setPreviewFormat(format); setPreview(id); }, []);
  const [reviewError, setReviewError] = useState("");
  const [reviewAttempt, setReviewAttempt] = useState(0);
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [focusedFeature, setFocusedFeature] = useState<number | null>(null);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const campaignId = Number(params.get("campaign"));
    const featureId = Number(params.get("feature"));
    // Links from before the redesign: ?view=campaigns is Runs, ?view=sheet is the default list.
    if (params.get("view") === "campaigns") setView("runs");
    if (campaignId > 0) openPreview(campaignId, params.get("format") || "");
    if (featureId > 0) setFocusedFeature(featureId);
  }, [openPreview, setView]);
  const { tick } = useRefresh();
  const { allows } = useWorkspace();
  const canManage = allows("marketing.manage");
  const canPublish = allows("publish.approve");
  const [resetOpen, setResetOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [resetting, setResetting] = useState<"" | "app" | "sheet">("");
  const clearFocus = useCallback(() => setFocusedFeature(null), []);
  const busy = starting || Boolean(job && ["queued", "running"].includes(job.status || ""));
  const productionActive = Boolean(data?.production_active);
  useEffect(() => { const timer = setTimeout(() => setRunSearch(runQuery.trim()), 300); return () => clearTimeout(timer); }, [runQuery]);
  const runList = usePaged<Campaign>(async (offset, limit) => {
    const page = await marketingApi.campaigns({ q: runSearch, state: runState, offset, limit });
    return { items: page.campaigns, next: page.next_offset };
  }, JSON.stringify([runSearch, runState]), "launch-content");
  const refreshRuns = runList.refresh;
  // Header data and counts, plus the rows already on screen (not every feature or run).
  const loadedOnce = useRef(false);
  const load = useCallback(async () => {
    const next = await marketingApi.workspace(); setData(next);
    if (next.active_job) setJob(next.active_job);
    if (loadedOnce.current) { setRefreshSignal(n => n + 1); void refreshRuns(); }
    loadedOnce.current = true; // the lists load their first page themselves
  }, [refreshRuns]);
  useEffect(() => { load().catch(err => setError(String(err))); }, [tick, load]);
  useEffect(() => {
    if (!busy && !productionActive) return;
    const timer = setInterval(() => { load().catch(() => {}); }, 6000);
    return () => clearInterval(timer);
  }, [busy, productionActive, load]);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status || "")) return;
    let stopped = false;
    const timer = setInterval(async () => {
      try {
        const next = await marketingApi.job(job.id);
        if (stopped) return;
        setJob(next);
        if (["completed", "failed"].includes(next.status || "")) {
          if (next.status === "failed") setError(next.error || "This content could not be made. Open it from Content to try again.");
          else setNotice(next.kind === "marketing-discovery"
            ? "Feature list updated from released features."
            : "Content is ready. Open it to review and approve.");
          await load();
        }
      } catch (err) { if (!stopped) setError(String(err)); }
    }, 2500);
    return () => { stopped = true; clearInterval(timer); };
  }, [job?.id, job?.status, load]);
  useEffect(() => {
    setReviewError("");
    if (preview == null) { setCampaign(null); return; }
    let cancelled = false;
    marketingApi.campaign(preview).then(row => {
      if (!cancelled) setCampaign(row);
    }).catch(err => { if (!cancelled) setReviewError(String(err)); });
    return () => { cancelled = true; };
  }, [preview, reviewAttempt, job?.status, data]);
  async function approve(id: number) {
    setApproving(id); setError(""); setNotice("");
    try { await marketingApi.approve(id); setNotice("Approved and uploaded to Drive."); await load(); }
    catch (err) { setError(String(err)); } finally { setApproving(null); }
  }
  async function start(action: () => Promise<BackgroundJob>) {
    setStarting(true); setError(""); setNotice("");
    try { setJob(await action()); return true; } catch (err) { setError(String(err)); return false; } finally { setStarting(false); }
  }
  async function create() {
    setSaving(true); setAddError("");
    try {
      await marketingApi.save({
        ...newRow,
        summary: newRow.summary || newRow.hook,
        description: newRow.description || newRow.hook || newRow.summary || "",
        benefit: newRow.hook || newRow.benefit,
        tag: "New",
        sheet_status: newRow.sheet_status || "Not started",
      });
      setAdd(false); setNewRow({ ...empty }); await load();
    } catch (err) { setAddError(String(err)); } finally { setSaving(false); }
  }
  const runs = runList.items;
  const runTotal = data?.campaign_counts.all ?? 0;
  const latestStep = Object.entries(job?.steps || {}).filter(([, value]) => value.status === "running").at(-1);
  const discovering = job?.kind === "marketing-discovery";
  const sync = data?.last_sync;
  const syncWhen = sync?.finished_at || sync?.created_at;
  const syncLabel = !sync ? "Not synced with the Google Sheet yet"
    : ["queued", "running"].includes(sync.status || "") ? "Finding released features…"
    : sync.status === "failed" ? `Last sync failed${syncWhen ? ` · ${relativeTime(utcIso(syncWhen))}` : ""}`
    : `Synced with the Google Sheet${syncWhen ? ` · ${relativeTime(utcIso(syncWhen))}` : ""}`;
  async function resetSync(winner: "app" | "sheet") {
    setResetting(winner); setError(""); setNotice("");
    try {
      const result = await marketingApi.resetSheetSync(winner);
      setResetOpen(false);
      setNotice(`Sheet sync reset: ${winner === "app" ? "the app's" : "the Google Sheet's"} values won. ${result.count} features written to the Sheet.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setResetting("");
    }
  }
  const counts = data?.feature_counts;
  const featureItem = (id: View, label: string, icon: SectionNavItem["icon"]) => ({ id, label, href: viewHref("/launches", VIEWS, id), icon, count: counts ? counts[id as keyof typeof counts] ?? null : null });
  const nav: SectionNavGroup[] = [
    { items: [featureItem("all", "All launches", ListAltRoundedIcon)] },
    { items: [
      featureItem("active", "Ready to launch", PlayCircleOutlineRoundedIcon),
      featureItem("attention", "Needs fixing", ErrorOutlineRoundedIcon),
      featureItem("completed", "Launched", TaskAltRoundedIcon),
      featureItem("not_selected", "Not selected", DoNotDisturbOnOutlinedIcon),
    ] },
    { items: [
      { id: "runs", label: "Content", href: viewHref("/launches", VIEWS, "runs"), icon: HistoryRoundedIcon, count: data ? runTotal : null },
    ] },
  ];
  const heading = VIEW_TITLES[view];
  const menu = (label: string, action: () => void, disabled = false) => <MenuItem disabled={disabled} onClick={() => { setActionsAnchor(null); action(); }}>{label}</MenuItem>;
  return <SectionLayout label="Launches" groups={nav} active={view}><PageBody>
    <DiscoveryReview open={reviewOpen} canRetry={canManage} onClose={() => setReviewOpen(false)} onRetried={message => { setNotice(message); void load(); }} />
    <AppDialog open={resetOpen} onClose={() => !resetting && setResetOpen(false)} title="Reset Google Sheet sync" titleId="reset-sync-title"
      actions={<>
        <PillButton variant="text" disabled={Boolean(resetting)} onClick={() => setResetOpen(false)}>Cancel</PillButton>
        <PillButton variant="gray" disabled={Boolean(resetting)} onClick={() => void resetSync("sheet")}>{resetting === "sheet" ? "Syncing…" : "Sheet wins"}</PillButton>
        <PillButton disabled={Boolean(resetting)} onClick={() => void resetSync("app")}>{resetting === "app" ? "Syncing…" : "App wins"}</PillButton>
      </>}>
      <Typography sx={{ ...typography.body, mb: 1.5 }}>Use this when the app and the Google Sheet show different values and a normal sync does not fix it (for example, after an old copy was pasted into the Sheet).</Typography>
      <Typography sx={{ ...typography.body, mb: 1.5 }}>The app forgets what it last wrote to the Sheet and syncs now. For every cell that is different, the side you choose wins. Empty Sheet cells never clear app data. Features that are only in the app stay, and are written to the Sheet again. Nothing is deleted.</Typography>
      <Typography sx={{ ...typography.caption, color: color.muted }}><b>App wins:</b> the Sheet gets the app&apos;s values. <b>Sheet wins:</b> the app takes the Sheet&apos;s values.</Typography>
    </AppDialog>

    {/* Page header: the view, sync status and the section's actions */}
    <Box sx={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 2, flexWrap: "wrap", mb: 2.5 }}>
      <Box sx={{ minWidth: 0, flex: "1 1 360px" }}>
        <Typography component="h2" sx={{ ...typography.title }}>{heading.title}</Typography>
        {heading.subtitle ? <Typography sx={{ ...typography.body, color: color.muted, mt: 0.5, maxWidth: 680 }}>{heading.subtitle}</Typography> : null}
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mt: 1, fontSize: font.size.label, color: sync?.status === "failed" ? color.danger : color.muted }}>
          <Box component="span" sx={{ width: 6, height: 6, borderRadius: radii.round, bgcolor: sync?.status === "failed" ? color.danger : sync ? color.success : color.hairlineHover }} />
          {data ? syncLabel : "Loading…"}
        </Box>
      </Box>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        {canManage ? <PillButton startIcon={<AddRoundedIcon />} onClick={() => { setAddError(""); setAdd(true); }}>Add feature</PillButton> : null}
        <Tooltip title="More actions"><IconButton ref={moreButton} aria-label="More actions" aria-haspopup="menu" aria-expanded={Boolean(actionsAnchor)} onClick={event => setActionsAnchor(event.currentTarget)} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md, width: 36, height: 36 }}><MoreHorizRoundedIcon /></IconButton></Tooltip>
        <Menu anchorEl={actionsAnchor} open={Boolean(actionsAnchor)} onClose={() => setActionsAnchor(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
          {menu("Content rules", () => setRulesOpen(true))}
          {Boolean(data?.discovery_review) && menu(`Discovery windows to review (${data?.discovery_review})`, () => setReviewOpen(true))}
          {canManage && data?.sheet?.configured ? menu("Reset Sheet sync…", () => setResetOpen(true), busy || Boolean(resetting)) : null}
          <Divider />
          <MenuItem component="a" href="/api/marketing/features.csv" onClick={() => setActionsAnchor(null)}>Export feature list (CSV)</MenuItem>
          {data?.sheet?.url && <MenuItem component="a" href={data.sheet.url} target="_blank" rel="noreferrer" onClick={() => setActionsAnchor(null)}>Open Google Sheet</MenuItem>}
          {data?.drive.url && <MenuItem component="a" href={data.drive.url} target="_blank" rel="noreferrer" onClick={() => setActionsAnchor(null)}>Open Drive folder</MenuItem>}
          <MenuItem component={NextLink} href={toHref("/settings/connections?provider=google")} onClick={() => setActionsAnchor(null)}>Content & storage settings</MenuItem>
        </Menu>
      </Box>
    </Box>
    <ContentRulesPanel open={rulesOpen} onClose={() => setRulesOpen(false)} returnFocus={() => moreButton.current?.focus()} />
    {error && <Banner severity="error" action={!data ? <PillButton size="small" variant="text" disabled={busy} onClick={() => load().then(() => setError("")).catch(err => setError(String(err)))}>Try again</PillButton> : undefined}>{error}</Banner>}
    {notice && <Banner severity="success" action={<IconButton size="small" aria-label="Dismiss" onClick={() => setNotice("")}><CloseRoundedIcon fontSize="small" /></IconButton>}>{notice}</Banner>}
    {busy && <Box sx={{ p: 2, mb: 2.5, borderRadius: radii.lg, border: `1px solid ${color.infoLine}`, bgcolor: color.infoFill }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
        <Box component="span" className="live-dot" sx={{ width: 8, height: 8, borderRadius: radii.round, bgcolor: color.info }} />
        <Typography sx={{ ...typography.subheading, flex: 1 }}>{discovering ? "Finding marketing-worthy features in new releases" : "Creating launch content"}</Typography>
        <Typography sx={{ ...typography.caption, color: color.muted }}>{latestStep ? `Now: ${latestStep[0].replace(/^\d+:/, "").replace(/_/g, " ")}` : "Starting"}</Typography>
        {!discovering ? <PillButton size="small" variant="text" onClick={() => setView("runs")}>Open Runs</PillButton> : null}
      </Box>
      <LinearProgress sx={{ mt: 1.5 }} />
      <Typography sx={{ ...typography.caption, color: color.muted, mt: 1 }}>{discovering ? "New buyer-facing features from the latest merges are added to this list and the Google Sheet. Content stays manual." : "This continues in the background. Each content type updates as its stage finishes; open View run to see each piece as it finishes."}</Typography>
    </Box>}

    {FEATURE_VIEW_SET.has(view) ? (
      !data && error ? <EmptyState title="Launches could not be loaded">Use Try again above.</EmptyState> : <Mastersheet filter={view as FeatureFilter} readOnly={!canManage} counts={data?.feature_counts} areas={data?.areas || []} industryOptions={data?.industries || []} repositories={data?.repositories || []} refreshSignal={refreshSignal} focusId={focusedFeature} focusHandled={clearFocus} loading={!data} busy={starting} configured={Boolean(data?.model_configured)} generate={(ids, formats, options) => start(() => marketingApi.generate(ids, formats, options))} saved={load} preview={openPreview} />
    ) : null}

    {view === "runs" ? <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden" }}>
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", p: 2, borderBottom: `1px solid ${color.hairline}` }}>
        <TextField size="small" placeholder="Search runs by feature" value={runQuery} onChange={e => setRunQuery(e.target.value)} sx={{ flex: 1, minWidth: 200 }} slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search runs" } }} />
        <TextField select size="small" label="Status" value={runState} onChange={e => setRunState(e.target.value as CampaignState)} sx={{ minWidth: 190 }}>{RUN_FILTERS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}</TextField>
      </Box>
      {runList.error && <Box sx={{ p: 2 }}><Banner severity="error">{runList.error}</Banner></Box>}
      {!runs.length && !runList.loading ? <Box sx={{ p: 3 }}><EmptyState icon={HistoryRoundedIcon} title={runTotal ? "No runs match" : "No runs yet"} action={<PillButton size="small" variant="gray" onClick={() => { if (runTotal) { setRunQuery(""); setRunState("all"); } else setView("all"); }}>{runTotal ? "Clear filters" : "Browse features"}</PillButton>}>{runTotal ? "Adjust your search or status filter." : "Create content for a feature to start its first run."}</EmptyState></Box> : (
        <TableContainer sx={{ border: 0, borderRadius: 0 }}><Table size="small" aria-label="Content" sx={{ minWidth: 760, "& td": { py: 1.5, verticalAlign: "top" } }}>
          <TableHead><TableRow><TableCell>Feature</TableCell><TableCell>Status</TableCell><TableCell>Started</TableCell><TableCell>Files</TableCell><TableCell align="right"><Box component="span" sx={visuallyHidden}>Actions</Box></TableCell></TableRow></TableHead>
          <TableBody>{runs.map(item => {
            const state = runVisual(item.status);
            return <TableRow key={item.id} hover>
              <TableCell sx={{ maxWidth: 360 }}>
                <Link component="button" type="button" underline="hover" onClick={() => openPreview(item.id)} sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, textAlign: "left", overflowWrap: "anywhere" }}>{item.feature_snapshot.name}</Link>
                <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25 }}>Run #{item.id} · Brief v{item.feature_revision}</Typography>
                {item.error ? <RunError text={item.error} /> : null}
              </TableCell>
              <TableCell><StatusChip label={state.label} tone={state.tone} dot /></TableCell>
              <TableCell sx={{ whiteSpace: "nowrap", color: color.muted }} title={absoluteTime(utcIso(item.created_at))}>{relativeTime(utcIso(item.created_at))}</TableCell>
              <TableCell sx={{ fontVariantNumeric: "tabular-nums" }}>{item.assets.length}</TableCell>
              <TableCell align="right"><Box sx={{ display: "flex", gap: 0.75, justifyContent: "flex-end", flexWrap: "wrap" }}>
                {canPublish && canApprove(item) ? <PillButton size="small" disabled={approving === item.id} onClick={() => approve(item.id)}>{approving === item.id ? "Uploading…" : "Approve & upload"}</PillButton> : null}
                {canManage && ["failed", "partial"].includes(item.status) ? <PillButton size="small" variant="gray" startIcon={<ReplayRoundedIcon />} disabled={starting} onClick={() => start(() => marketingApi.retry(item.id))}>Retry</PillButton> : null}
                <PillButton size="small" variant="gray" startIcon={<VisibilityOutlinedIcon />} onClick={() => openPreview(item.id)}>View run</PillButton>
              </Box></TableCell>
            </TableRow>;
          })}</TableBody>
        </Table></TableContainer>
      )}
      <LoadMore hasMore={runList.hasMore} loading={runList.loadingMore} onClick={() => void runList.loadMore()} label="Load more runs" />
    </Paper> : null}


    <Dialog open={add} onClose={() => !saving && setAdd(false)} maxWidth="sm" fullWidth>
      <DialogTitle>Add feature</DialogTitle>
      <DialogContent>
        {addError && <Alert severity="error" sx={{mb:2}}>{addError}</Alert>}
        <Stack spacing={2.5} sx={{ mt: 1 }}>
          {trackedRepositories.length > 0 && <TextField select required label="Repository" value={newRow.repository_id || ""} onChange={e => setNewRow({ ...newRow, repository_id: Number(e.target.value) || null })} helperText="The feature goes to this repository's Google Sheet tab and Drive folder. Only tracked repositories are listed.">{trackedRepositories.map(r => <MenuItem key={r.id} value={r.id}>{r.name}</MenuItem>)}</TextField>}
          {([
            ["name", "Feature"], ["module", "Product area"], ["summary", "Short marketing description"], ["description", "Use case"], ["audience", "Industries (comma-separated)"],
          ] as const).map(([key, label]) => (
            <TextField key={key} label={label} required={key === "name"} helperText={key === "summary" ? "One or two lines a buyer would understand." : undefined} value={newRow[key]} onChange={e => setNewRow({ ...newRow, [key]: e.target.value })} multiline={["summary", "description"].includes(key)} minRows={key === "description" ? 3 : 1} />
          ))}
          <Box component="details"><Typography component="summary" sx={{cursor:"pointer",mb:2}}>Launch planning (optional)</Typography><Stack spacing={2.5}>
            <TextField label="Priority" select value={newRow.priority} onChange={e => setNewRow({...newRow, priority:e.target.value})}>{priorities.map(value => <MenuItem key={value} value={value}>{value}</MenuItem>)}</TextField>
            <TextField label="Launch hook" multiline minRows={2} value={newRow.hook} onChange={e => setNewRow({...newRow,hook:e.target.value})}/>
            <TextField label="Notes" multiline minRows={2} value={newRow.notes} onChange={e => setNewRow({...newRow,notes:e.target.value})}/>
            <TextField label="Sheet status" select value={newRow.sheet_status} onChange={e => setNewRow({ ...newRow, sheet_status: e.target.value })}>
              {sheetStatuses.map(value => <MenuItem key={value} value={value}>{value}</MenuItem>)}
            </TextField>
          </Stack></Box>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button disabled={saving} onClick={() => setAdd(false)}>Cancel</Button>
        <Button variant="contained" disabled={saving || (trackedRepositories.length > 0 && !newRow.repository_id) || !newRow.name.trim() || !(newRow.description.trim() || (newRow.summary || "").trim() || newRow.hook.trim())} onClick={create}>{saving ? "Saving…" : "Add feature"}</Button>
      </DialogActions>
    </Dialog>
    {preview != null && (campaign?.id === preview ? (
      campaign.content.version
        ? <RunPanel key={`${campaign.id}:${previewFormat}`} campaign={campaign} initialFormat={previewFormat} close={() => setPreview(null)}
            canApprove={canPublish && canApprove(campaign)} approving={approving === campaign.id} approve={() => approve(campaign.id)}
            canRetry={canManage && ["failed", "partial"].includes(campaign.status)} retrying={starting} retry={() => void start(() => marketingApi.retry(campaign.id))} />
        : <LegacyCampaignPreview campaign={campaign} close={() => setPreview(null)} />
    ) : <AppDialog open onClose={() => setPreview(null)} title={`Run #${preview}`} titleId="run-loading-title" actions={reviewError ? <PillButton variant="gray" onClick={() => setReviewAttempt(n => n + 1)}>Try again</PillButton> : undefined}>{reviewError ? <Banner severity="error">Could not load this run. {reviewError}</Banner> : <Box role="status"><Typography sx={{ ...typography.body, mb: 2 }}>Loading the run…</Typography><LinearProgress /></Box>}</AppDialog>)}
  </PageBody></SectionLayout>;
}

/** The ISO timestamps the API sends are naive UTC. */
function utcIso(iso?: string | null) { return iso ? (/[Zz]|[+-]\d{2}:\d{2}$/.test(iso) ? iso : `${iso}Z`) : ""; }

export default function MarketingPage() {
  return <Suspense fallback={null}><MarketingView /></Suspense>;
}
