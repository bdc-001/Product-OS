"use client";

import { useWorkspace } from "@/app/workspace";
import ArrowForwardRoundedIcon from "@mui/icons-material/ArrowForwardRounded";
import LinkRoundedIcon from "@mui/icons-material/LinkRounded";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import ScheduleRoundedIcon from "@mui/icons-material/ScheduleRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import TouchAppOutlinedIcon from "@mui/icons-material/TouchAppOutlined";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { RunDrawer, RunList, useRunParam } from "@/app/workspace/[workspace]/settings/pipelines/run-view";
import { SyncPanel } from "@/app/workspace/[workspace]/settings/pipelines/sync-panel";
import { usePlatform } from "@/app/platform-state";
import { Banner, EmptyState, LoadingBlock, PageBody, PageHeader, PillButton, Segmented } from "@/app/ui";
import { PipelineIcon, ToneChip, describeSchedule, pipelineTone, relativeTime, requirementHref, requirementLabel, runTone } from "@/app/ui/platform";
import { accent, categoryAccent, color, font, motion, radii, shadow } from "@/app/ui/tokens";
import { platform, type Pipeline, type Run } from "@/lib/platform";
import { SYNC_EVERYTHING, scheduleJobIds } from "@/lib/sync-jobs";

const CATEGORY_ORDER = ["product", "marketing", "sales", "knowledge", "system"] as const;

function busy(pipeline: Pipeline) {
  return pipeline.status === "running" || pipeline.status === "queued";
}

function PipelineAction({ pipeline }: { pipeline: Pipeline }) {
  const { runPipeline } = usePlatform();
  const canRun = useWorkspace().allows("pipelines.run");
  const [starting, setStarting] = useState(false);
  const missing = pipeline.readiness.missing[0];
  if (!pipeline.enabled) return null;
  if (missing) {
    return (
      <PillButton size="small" variant="gray" href={requirementHref(missing)} startIcon={<LinkRoundedIcon />}>
        Connect {requirementLabel(missing)}
      </PillButton>
    );
  }
  if (!pipeline.runnable) {
    return (
      <PillButton size="small" variant="gray" href={pipeline.output} endIcon={<ArrowForwardRoundedIcon />}>
        Open
      </PillButton>
    );
  }
  if (!canRun) return null; // members see pipelines but do not run them
  return (
    <PillButton
      size="small"
      startIcon={<PlayArrowRoundedIcon />}
      disabled={starting || busy(pipeline)}
      onClick={async () => {
        setStarting(true);
        await runPipeline(pipeline.id);
        setStarting(false);
      }}
    >
      {busy(pipeline) ? "Running…" : starting ? "Starting…" : "Run"}
    </PillButton>
  );
}

function PipelineCard({ pipeline }: { pipeline: Pipeline }) {
  const tone = pipelineTone(pipeline);
  const last = pipeline.last_run;
  const tint = categoryAccent(pipeline.category);
  return (
    <Box
      sx={{
        position: "relative",
        display: "flex",
        flexDirection: "column",
        gap: 1.25,
        p: 2.25,
        borderRadius: radii.xl,
        border: `1px solid ${pipeline.status === "connection_error" ? color.dangerLine : color.hairline}`,
        bgcolor: color.raised,
        opacity: pipeline.enabled ? 1 : 0.65,
        transition: `border-color 0.2s ${motion.ease}, transform 0.35s ${motion.ease}, box-shadow 0.25s ${motion.ease}`,
        "&:hover": { borderColor: color.hairlineHover, transform: "translateY(-2px)", boxShadow: shadow.hover },
        "&:focus-within": { borderColor: color.hairlineHover },
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
        <PipelineIcon icon={pipeline.icon} category={pipeline.category} size={40} />
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Link
            component={NextLink}
            href={`/settings/pipelines/${pipeline.id}`}
            underline="none"
            sx={{
              fontSize: font.size.bodyLg,
              fontWeight: font.weight.semibold,
              letterSpacing: "-0.01em",
              color: color.text,
              "&::after": { content: '""', position: "absolute", inset: 0, borderRadius: radii.xl },
              "&:focus-visible": { outline: "none" },
              "&:focus-visible::after": { outline: `2px solid ${color.ink}`, outlineOffset: 2 },
            }}
          >
            {pipeline.name}
          </Link>
          <Typography sx={{ fontSize: font.size.label, color: tint.main, fontWeight: font.weight.semibold }}>{pipeline.category_label}</Typography>
        </Box>
        <ToneChip tone={tone} size="sm" title={pipeline.readiness.failing.length ? `${pipeline.readiness.failing.map(requirementLabel).join(", ")} failed its last check` : undefined} />
      </Box>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.5, flex: 1 }}>{pipeline.description}</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, minHeight: 32 }}>
        <Typography sx={{ display: "flex", alignItems: "center", gap: 0.5, fontSize: font.size.label, color: color.muted, flex: 1, minWidth: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {pipeline.interactive ? (
            <>
              <TouchAppOutlinedIcon sx={{ fontSize: 15 }} /> Runs from its page
            </>
          ) : pipeline.schedule_enabled && pipeline.schedule ? (
            <>
              <ScheduleRoundedIcon sx={{ fontSize: 15 }} /> {describeSchedule(pipeline.schedule)}{pipeline.personal ? " · for each member" : ""}
            </>
          ) : last ? (
            <>Last run {relativeTime(last.created_at)} · {runTone(last.status).label.toLowerCase()}</>
          ) : (
            <>Not run yet</>
          )}
        </Typography>
        <Box sx={{ position: "relative", zIndex: 1 }}>
          <PipelineAction pipeline={pipeline} />
        </Box>
      </Box>
    </Box>
  );
}

function Catalog() {
  const { pipelines } = usePlatform();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [readyOnly, setReadyOnly] = useState(false);
  const list = pipelines?.pipelines || [];
  const syncIds = useMemo(() => new Set([SYNC_EVERYTHING, ...scheduleJobIds(pipelines)]), [pipelines]);
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return list.filter(
      (p) =>
        // Sync everything and every sync job (its daily schedule) live in the Sync panel above, which shows only without
        // a search and with "All"; otherwise the jobs show here as cards.
        (needle || category !== "all" ? p.id !== SYNC_EVERYTHING : !syncIds.has(p.id)) &&
        (category === "all" || p.category === category) &&
        (!readyOnly || (p.enabled && p.status !== "needs_connection")) &&
        (!needle || `${p.name} ${p.description} ${p.category_label}`.toLowerCase().includes(needle)),
    );
  }, [list, query, category, readyOnly, syncIds]);
  const groups = CATEGORY_ORDER.map((id) => ({ id, label: pipelines?.categories[id] || id, items: filtered.filter((p) => p.category === id) })).filter((g) => g.items.length);
  const waiting = list.filter((p) => p.status === "needs_connection").length;

  if (!pipelines) return <LoadingBlock rows={3} height={150} label="Loading pipelines" />;

  return (
    <>
      {!query && category === "all" ? <SyncPanel /> : null}
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", mb: 3 }}>
        <TextField
          size="small"
          placeholder="Search pipelines"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          sx={{ width: { xs: "100%", sm: 260 } }}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search pipelines" } }}
        />
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
          {/* One chip per section that has pipelines here (no Sales chip while the Sales section is off). */}
          {[{ id: "all", label: "All" }, ...CATEGORY_ORDER.filter((id) => id !== "system" && list.some((p) => p.category === id)).map((id) => ({ id, label: pipelines.categories[id] || id }))].map((item) => (
            <Chip key={item.id} label={item.label} onClick={() => setCategory(item.id)} variant={category === item.id ? "filled" : "outlined"} color={category === item.id ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
          ))}
          <Chip label="Ready to run" onClick={() => setReadyOnly((v) => !v)} variant={readyOnly ? "filled" : "outlined"} color={readyOnly ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
        </Box>
        {waiting ? (
          <Typography sx={{ ml: { sm: "auto" }, fontSize: font.size.caption, color: color.muted }}>
            {waiting} waiting on a connection ·{" "}
            <Link component={NextLink} href="/settings/connections" sx={{ fontWeight: font.weight.semibold }}>
              Connections
            </Link>
          </Typography>
        ) : null}
      </Box>
      {groups.map((group) => (
        <Box component="section" key={group.id} sx={{ mb: 4 }}>
          <Typography variant="h3" sx={{ mb: 1.5, display: "flex", alignItems: "center", gap: 1 }}>
            <Box component="span" sx={{ width: 8, height: 8, borderRadius: radii.xs, bgcolor: categoryAccent(group.id).main }} />
            {group.label} <Box component="span" sx={{ color: color.muted, fontWeight: font.weight.medium }}>· {group.items.length}</Box>
          </Typography>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0,1fr))", xl: "repeat(3, minmax(0,1fr))" } }}>
            {group.items.map((pipeline) => (
              <PipelineCard key={pipeline.id} pipeline={pipeline} />
            ))}
          </Box>
        </Box>
      ))}
      {!groups.length ? <EmptyState>No pipelines match{query ? ` “${query}”` : " these filters"}.</EmptyState> : null}
    </>
  );
}

const STATUS_FILTERS = [
  { id: "", label: "All" },
  { id: "queued,running", label: "Active" },
  { id: "failed", label: "Failed" },
  { id: "completed", label: "Completed" },
];

function History({ onOpen, selected }: { onOpen: (id: number) => void; selected: number | null }) {
  const { pipelines, running } = usePlatform();
  const [status, setStatus] = useState("");
  const [pipeline, setPipeline] = useState("");
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [more, setMore] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await platform.runs({ status, pipeline, limit: 20 });
      setRuns(data.runs);
      setNext(data.next_before);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [status, pipeline]);

  useEffect(() => {
    setRuns(null);
    void load();
  }, [load]);

  const activeCount = running.length;
  useEffect(() => {
    if (!activeCount) return;
    const timer = window.setInterval(() => void load(), 5_000);
    return () => window.clearInterval(timer);
  }, [activeCount, load]);

  async function loadMore() {
    if (!next) return;
    setMore(true);
    try {
      const data = await platform.runs({ status, pipeline, limit: 20, before: next });
      setRuns((current) => [...(current || []), ...data.runs]);
      setNext(data.next_before);
    } finally {
      setMore(false);
    }
  }

  const runnable = (pipelines?.pipelines || []).filter((p) => p.runnable);
  return (
    <>
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", mb: 2 }}>
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
          {STATUS_FILTERS.map((item) => (
            <Chip key={item.id || "all"} label={item.label} onClick={() => setStatus(item.id)} variant={status === item.id ? "filled" : "outlined"} color={status === item.id ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
          ))}
        </Box>
        <TextField select size="small" label="Pipeline" value={pipeline} onChange={(event) => setPipeline(event.target.value)} sx={{ minWidth: 220 }}>
          <MenuItem value="">All pipelines</MenuItem>
          {runnable.map((p) => (
            <MenuItem key={p.id} value={p.id}>
              {p.name}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!runs ? (
        <LoadingBlock rows={6} height={52} label="Loading runs" />
      ) : runs.length ? (
        <>
          <RunList runs={runs} onOpen={onOpen} showPipeline selected={selected} />
          {next ? (
            <Box sx={{ mt: 2, display: "flex", justifyContent: "center" }}>
              <PillButton variant="gray" size="small" disabled={more} onClick={() => void loadMore()}>
                {more ? "Loading…" : "Load older runs"}
              </PillButton>
            </Box>
          ) : null}
        </>
      ) : (
        <EmptyState>{status || pipeline ? "No runs match these filters." : "Nothing has run yet. Start a pipeline from the catalog and it will show up here."}</EmptyState>
      )}
    </>
  );
}

function PipelinesHub() {
  const router = useRouter();
  const path = usePathname() || "/settings/pipelines";
  const params = useSearchParams();
  const tab = params.get("tab") === "runs" ? "runs" : "catalog";
  const [runId, setRunId] = useRunParam();
  const { running } = usePlatform();

  const setTab = (next: string) => {
    const query = new URLSearchParams(params.toString());
    if (next === "runs") query.set("tab", "runs");
    else query.delete("tab");
    router.replace(`${path}${query.toString() ? `?${query}` : ""}`, { scroll: false });
  };

  return (
    <PageBody>
      <PageHeader
        title="Pipelines"
        subtitle="Everything this workspace can produce. Connect what a pipeline needs, then run it now or put it on a schedule."
        tabs={
          <Segmented
            value={tab}
            onChange={setTab}
            options={[
              { id: "catalog", label: "Catalog" },
              { id: "runs", label: running.length ? `Run history · ${running.length} active` : "Run history" },
            ]}
          />
        }
      />
      {tab === "runs" ? <History onOpen={setRunId} selected={runId} /> : <Catalog />}
      <RunDrawer runId={runId} onClose={() => setRunId(null)} onOpenRun={setRunId} />
    </PageBody>
  );
}

export default function PipelinesPage() {
  return (
    <Suspense fallback={<PageBody><LoadingBlock rows={3} height={150} /></PageBody>}>
      <PipelinesHub />
    </Suspense>
  );
}
