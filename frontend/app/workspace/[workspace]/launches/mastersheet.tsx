"use client";

import Autocomplete from "@mui/material/Autocomplete";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useEffect, useRef, useState } from "react";
import { Alert, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, Drawer, IconButton, InputAdornment, Link, Paper, Skeleton, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, MenuItem, Tooltip, Typography } from "@mui/material";
import { visuallyHidden } from "@mui/utils";
import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import TuneRoundedIcon from "@mui/icons-material/TuneRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import Stack from "@/app/ui/stack";
import { marketingApi, type FeatureFilter, type FeatureInput, type FeatureStage, type GenerateOptions, type MarketingFeature, type RepositoryChoice, type TableTextInput } from "@/lib/marketing";
import { usePaged } from "@/lib/paged";
import { EmptyState, LoadMore, PillButton, StatusChip } from "@/app/ui/kit";
import { relativeTime } from "@/app/ui/platform";
import { workspaceLocale, workspaceZone } from "@/lib/workspace-time";
import { runState } from "./run-view";
import { VideoChips } from "./media";
import { canCreate, CreateContent, FeatureContent } from "./content";
import { FeatureScreens } from "./screens";

const fields: (keyof FeatureInput)[] = ["name", "module", "summary", "description", "hook", "audience", "benefit", "priority", "start_date", "end_date", "sheet_status", "script", "video", "notes", "status", "tag"];
const initial = (f: MarketingFeature): FeatureInput => Object.fromEntries([...fields.map(k => [k, f[k] || ""]), ["revision", f.revision]]) as FeatureInput;
// The stage is computed on the server (services/marketing_state.py) so the table can filter and count by it.
const STAGES: Record<FeatureStage, { label: string; color: string; bg: string }> = {
  needs_attention: { label: "Failed", color: color.danger, bg: color.dangerFill },
  in_production: { label: "In production", color: color.text, bg: color.hoverFill },
  review: { label: "Awaiting your review", color: color.warning, bg: color.warningFill },
  not_selected: { label: "Not selected", color: color.muted, bg: color.hoverFill },
  completed: { label: "Completed", color: color.success, bg: color.successFill },
  in_progress: { label: "In progress", color: color.text, bg: color.hoverFill },
  not_started: { label: "Not started", color: color.muted, bg: color.hoverFill },
};
function Status({ row }: { row: MarketingFeature }) {
  const s = STAGES[row.stage || "not_started"];
  return <Chip size="small" label={s.label} sx={{ bgcolor: s.bg, color: s.color, border: 0, fontWeight: font.weight.medium, whiteSpace: "nowrap" }} />;
}
const clamp = { display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" } as const;

function FeatureEditor({ row, current, areas, industryOptions, close, saved, openCampaign, onFormats, readOnly = false }: {
  row: MarketingFeature; current: MarketingFeature; areas: string[]; industryOptions: string[]; close: () => void; saved: () => Promise<void>; openCampaign: (id: number) => void;
  onFormats: () => void; readOnly?: boolean;
}) {
  const [draft, setDraft] = useState(initial(row));
  const [baseline, setBaseline] = useState(initial(row));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [discard, setDiscard] = useState(false);
  const dirty = fields.some(k => draft[k] !== baseline[k]);
  const conflict = current.revision !== baseline.revision;
  useEffect(() => {
    if (!dirty) { setDraft(initial(current)); setBaseline(initial(current)); }
  }, [current.revision]); // Preserve drafts when background refresh returns newer evidence.
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => { if (dirty) event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  async function save() {
    setSaving(true); setError("");
    try {
      const result = await marketingApi.save(draft, row.id);
      setDraft(initial(result)); setBaseline(initial(result));
      await saved();
    } catch (e) { setError(String(e)); }
    finally { setSaving(false); }
  }
  function field(key: keyof FeatureInput, label: string, multiline = false, maxLength = 4000) {
    return <TextField key={key} label={label} value={draft[key] || ""} fullWidth multiline={multiline} minRows={multiline ? 3 : undefined}
      onChange={e => setDraft({ ...draft, [key]: e.target.value })} slotProps={{ htmlInput: { maxLength } }} />;
  }
  const requestClose = () => !saving && (dirty ? setDiscard(true) : close());
  return <>
    <Drawer anchor="right" open onClose={requestClose} slotProps={{ paper: { sx: { width: { xs: "100%", sm: 580 }, maxWidth: "100%", borderRadius: 0 } } }}>
      <Box sx={{ p: 3, borderBottom: "1px solid", borderColor: "divider" }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center"><Typography variant="overline" color="text.secondary">FEATURE BRIEF · {row.id.toString().padStart(2, "0")}</Typography><IconButton aria-label="Close feature editor" onClick={requestClose}><CloseRoundedIcon /></IconButton></Stack>
        <Typography component="h2" sx={{ fontSize: font.size.metric, fontWeight: font.weight.semibold, lineHeight: 1.25, mt: 1 }}>{current.display_title || row.name}</Typography>
        {current.display_title && current.display_title !== row.name ? <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.5 }}>Feature: {row.name}</Typography> : null}
        <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}><Status row={current} /><Typography variant="caption" sx={{ alignSelf: "center" }}>Version {baseline.revision}</Typography></Stack>
        <FeatureDates feature={current} />
      </Box>
      <Stack spacing={3} sx={{ p: 3, overflowY: "auto", flex: 1 }}>
        {error && <Alert severity="error">{error}</Alert>}
        {conflict && <Alert severity="warning">This feature changed while you were editing. Your draft is preserved. Close and reopen to load the latest version before saving.</Alert>}
        <RunDetails feature={current} onFormats={onFormats} onView={openCampaign} />
        <TableTextEditor row={current} areas={areas} industryOptions={industryOptions} readOnly={readOnly} saved={saved} />
        <Divider />
        <FeatureScreens featureId={row.id} readOnly={readOnly} />
        <Divider />
        <Box><Typography sx={{ fontWeight: font.weight.semibold }}>Positioning & audience</Typography><Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25, mb: 2 }}>The full brief: these are the Google Sheet's columns and what content is written from.</Typography><Stack spacing={2.5}>
          {field("name", "Feature name", false, 180)}{field("module", "Module", false, 120)}{field("summary", "2-line description", true, 280)}{field("description", "Use case", true)}{field("audience", "Relevant industry", false, 500)}{field("hook", "Launch hook", true, 2000)}{field("benefit", "Customer benefit", true, 2000)}
        </Stack></Box>
        <Divider />
        <Box><Typography sx={{ fontWeight: font.weight.semibold, mb: 2 }}>Launch planning</Typography><Stack spacing={2.5}>
          <Stack direction="row" spacing={2}><TextField fullWidth label="Priority" select value={draft.priority} onChange={e => setDraft({ ...draft, priority: e.target.value })}>{[...new Set([draft.priority, "P1", "P2", "P3"])].map(p => <MenuItem key={p} value={p}>{p || "Unassigned"}</MenuItem>)}</TextField>
          <TextField fullWidth label="Sheet status" select value={draft.sheet_status} onChange={e => setDraft({ ...draft, sheet_status: e.target.value })}>{["Not started", "In Progress", "Completed"].map(s => <MenuItem key={s} value={s}>{s}</MenuItem>)}</TextField></Stack>
          <Stack direction="row" spacing={2}>{field("start_date", "Start date", false, 32)}{field("end_date", "Target date", false, 32)}</Stack>
          {field("script", "Script / link", true)}
          <Box>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1 }}>Video files</Typography>
            <VideoChips value={draft.video} empty="Add file names or links below" />
          </Box>
          {field("video", "Video files or links", true)}{field("notes", "Notes & creative constraints", true)}
        </Stack></Box>
        <Divider />
        <Box><Typography sx={{ fontWeight: font.weight.semibold, mb: 1 }}>Evidence & assessment</Typography>
          {row.decision && <Typography variant="body2" sx={{ mb: 2 }}>{row.decision.rationale}</Typography>}
          {row.decision?.missing_evidence?.map(item => <Alert key={item} severity="info" sx={{ mb: 1 }}>{item}</Alert>)}
          {row.evidence.map((item, i) => <Box key={i} sx={{ mb: 2, p: 2, bgcolor: color.hoverFill, borderRadius: radii.xl }}><Typography variant="caption">{item.module} · {item.branch} · {item.sha.slice(0, 8)}</Typography><Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mt: 1 }}>{item.quote}</Typography><Typography variant="caption" sx={{ overflowWrap: "anywhere" }}>{item.paths.join(" · ")}</Typography></Box>)}
          <Typography variant="caption">Source: {row.source}. Previous campaigns keep their original feature version.</Typography>
        </Box>
      </Stack>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ p: 2.5, borderTop: "1px solid", borderColor: "divider" }}><Typography variant="caption" role="status">{dirty ? "Unsaved changes" : "All changes saved"}</Typography>{readOnly ? <Typography variant="caption" color="text.secondary">View only · ask an admin to edit</Typography> : <Button variant="contained" disabled={saving || !dirty || conflict || !draft.name.trim()} onClick={save}>{saving ? "Saving…" : "Save changes"}</Button>}</Stack>
    </Drawer>
    <Dialog open={discard} onClose={() => setDiscard(false)}><DialogTitle>Keep your edits?</DialogTitle><DialogContent>Your changes have not been saved.</DialogContent><DialogActions><Button onClick={() => setDiscard(false)}>Keep editing</Button><Button color="error" onClick={close}>Discard changes</Button></DialogActions></Dialog>
  </>;
}

function useDebounced<T>(value: T, ms = 300): T {
  const [current, setCurrent] = useState(value);
  useEffect(() => { const timer = setTimeout(() => setCurrent(value), ms); return () => clearTimeout(timer); }, [value, ms]);
  return current;
}

/** "Retail, Finance; Healthcare" → ["Retail", "Finance", "Healthcare"] (the Industry column's tags). */
export function industries(value: string): string[] {
  return (value || "").split(/[,;\n]|\s\/\s|\s·\s/).map(part => part.trim()).filter(Boolean);
}

/** The Industry column: the launch's industries from the workspace's list (never the brief's roles). */
function IndustryTags({ feature }: { feature: MarketingFeature }) {
  const chip = (text: string, muted = false) => <Box key={text} component="span" sx={{ px: 0.75, py: 0.25, borderRadius: radii.sm, bgcolor: color.hoverFill, border: `1px solid ${color.hairline}`, fontSize: font.size.label, color: muted ? color.muted : color.text, maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{text}</Box>;
  if (!feature.table_text_source) return <Typography sx={{ fontSize: font.size.caption, color: color.subtle }}>Sorting…</Typography>;
  const tags = feature.industries || [];
  if (!tags.length) return <Box sx={{ display: "flex" }}>{chip("All industries", true)}</Box>;
  const shown = tags.slice(0, 2);
  return <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 0.5 }}>
    {shown.map(tag => chip(tag))}
    {tags.length > shown.length ? <Tooltip title={tags.slice(2).join(", ")}><Box component="span" sx={{ px: 0.75, py: 0.25, fontSize: font.size.label, color: color.muted }}>+{tags.length - shown.length}</Box></Tooltip> : null}
  </Box>;
}

const utc = (iso?: string | null) => (iso ? (/[Zz]|[+-]\d{2}:\d{2}$/.test(iso) ? iso : `${iso}Z`) : "");

/** A stored UTC time in the workspace's zone and language: "18 Nov" (with the year when not this year), or with the time. */
function when(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "";
  const date = new Date(utc(iso));
  if (Number.isNaN(date.getTime())) return "";
  const thisYear = date.getFullYear() === new Date().getFullYear();
  try {
    return date.toLocaleString(workspaceLocale(), { timeZone: workspaceZone(), day: "numeric", month: "short", ...(thisYear ? {} : { year: "numeric" }),
      ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}) });
  } catch {
    return date.toISOString().slice(0, withTime ? 16 : 10).replace("T", " ");
  }
}

/** When the feature's change was released and when Loop found it (or someone added it). */
function FeatureDates({ feature }: { feature: MarketingFeature }) {
  const found = feature.source === "codebase" ? "Found" : "Added";
  const parts = [feature.released_at ? `Released ${when(feature.released_at)}` : "", feature.created_at ? `${found} ${when(feature.created_at)}` : ""].filter(Boolean);
  if (!parts.length) return null;
  const detail = [feature.released_at ? `Released: ${when(feature.released_at, true)}` : "", feature.created_at ? `${found}: ${when(feature.created_at, true)}` : ""].filter(Boolean).join(" · ");
  return <Tooltip title={detail}><Typography component="span" sx={{ display: "block", mt: 0.5, fontSize: font.size.micro, color: color.muted, width: "fit-content" }}>{parts.join(" · ")}</Typography></Tooltip>;
}

/** When content was last created for the feature: the run's start (Create clicked) and its last update. */
function RunWhen({ run }: { run: { created_at?: string | null; updated_at?: string | null; status: string } }) {
  if (!run.created_at) return null;
  const active = Boolean(runState(run.status).live);
  const label = active ? `Started ${relativeTime(utc(run.created_at))}` : `Created ${relativeTime(utc(run.created_at))}`;
  const detail = `Created: ${when(run.created_at, true)}` + (run.updated_at ? ` · Last update: ${when(run.updated_at, true)}` : "");
  return <Tooltip title={detail}><Typography component="span" sx={{ display: "block", mt: 0.5, fontSize: font.size.micro, color: color.muted, whiteSpace: "nowrap", width: "fit-content" }}>{label}</Typography></Tooltip>;
}

/** The table's status: one chip. When it ran, how many formats are ready and the run itself are in the drawer. */
function RunStatus({ feature }: { feature: MarketingFeature }) {
  const run = feature.latest_campaign || feature.last_campaign;
  if (feature.stage === "not_selected") {
    // Every rejection is "Not selected"; the PMM's reason is on hover and in the drawer.
    const reason = feature.not_selected_reason || feature.decision?.rationale || "";
    return <Tooltip title={reason}><Box component="span" sx={{ display: "inline-flex" }}><StatusChip label="Not selected" tone="default" dot /></Box></Tooltip>;
  }
  if (!run) {
    const stage = STAGES[feature.stage || "not_started"];
    if (feature.stage && !["not_started", "in_progress"].includes(feature.stage)) return <StatusChip label={stage.label} tone={feature.stage === "needs_attention" ? "danger" : feature.stage === "completed" ? "success" : "default"} dot />;
    return <Box sx={{ display: "inline-flex", alignItems: "center", gap: 0.75, fontSize: font.size.caption, color: color.muted, whiteSpace: "nowrap" }}>
      <Box component="span" sx={{ width: 6, height: 6, borderRadius: radii.round, border: `1.5px solid ${color.hairlineHover}` }} />Not run yet
    </Box>;
  }
  const state = runState(run.status);
  return <Box><StatusChip label={state.label} tone={state.tone} dot /><RunWhen run={run} /></Box>;
}

/** The drawer's run block: state, when it last ran, formats ready, and the way into the run. */
function RunDetails({ feature, onFormats, onView }: { feature: MarketingFeature; onFormats: () => void; onView: (id: number) => void }) {
  const run = feature.latest_campaign || feature.last_campaign;
  if (!run) return null;
  // Only the formats this feature's runs planned count (not every format the app can make).
  const values = Object.entries(feature.content_status || {}).filter(([key]) => key !== "feature_image").map(([, value]) => value).filter(v => !v.stale && !["not_started", "not_selected"].includes(v.status));
  const ready = values.filter(v => ["completed", "review"].includes(v.status)).length;
  const state = runState(run.status);
  return <Paper variant="outlined" sx={{ p: 2, borderRadius: radii.xl }}>
    <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1.5}>
      <Box sx={{ minWidth: 0 }}>
        <Typography sx={{ fontWeight: font.weight.semibold, mb: 0.75 }}>Latest run</Typography>
        <StatusChip label={state.label} tone={state.tone} dot />
        <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 1 }}>
          {feature.latest_campaign ? "Created" : "Created on an older brief"}{run.created_at ? ` ${when(run.created_at, true)} (${relativeTime(utc(run.created_at))})` : ""}
        </Typography>
        {run.updated_at && run.updated_at !== run.created_at ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Last update {when(run.updated_at, true)} ({relativeTime(utc(run.updated_at))})</Typography> : null}
        {values.length ? <Link component="button" type="button" onClick={onFormats} underline="hover" sx={{ display: "block", mt: 0.25, fontSize: font.size.label, color: color.text, textAlign: "left" }}>{ready} of {values.length} formats ready</Link> : null}
        {run.error ? <Typography sx={{ fontSize: font.size.label, color: color.danger, mt: 0.75, overflowWrap: "anywhere" }}>{run.error}</Typography> : null}
      </Box>
      <PillButton size="small" variant="gray" startIcon={<VisibilityOutlinedIcon />} onClick={() => onView(run.id)}>View run</PillButton>
    </Stack>
  </Paper>;
}

/** The use case in 2-3 words; the plain details are behind the info icon. */
function UseCase({ feature }: { feature: MarketingFeature }) {
  const label = feature.use_case_label || "";
  const detail = feature.use_case_detail || feature.description || "";
  const info = detail ? <Tooltip enterTouchDelay={0} leaveTouchDelay={6000} title={<Box sx={{ p: 0.5 }}>{label ? <Box sx={{ fontWeight: font.weight.semibold, mb: 0.5 }}>{label}</Box> : null}<Box sx={{ lineHeight: 1.5 }}>{detail}</Box></Box>}>
    <IconButton size="small" aria-label={`About the use case of ${feature.name}`} sx={{ p: 0.25, color: color.muted, flexShrink: 0 }}><InfoOutlinedIcon sx={{ fontSize: 16 }} /></IconButton>
  </Tooltip> : null;
  // The icon sits right after the words (inline), also when a label wraps to a second line.
  return <Typography component="div" sx={{ fontSize: font.size.caption, lineHeight: 1.4, minWidth: 0, overflowWrap: "anywhere" }}>
    {label ? <Box component="span" sx={{ fontWeight: font.weight.medium, color: color.text }}>{label}</Box>
      : <Box component="span" sx={{ color: color.subtle }}>{feature.table_text_source ? "—" : "Being written"}</Box>}
    {info ? <Box component="span" sx={{ display: "inline-flex", verticalAlign: "middle", ml: 0.5 }}>{info}</Box> : null}
  </Typography>;
}

/** The table's own short text (never the Sheet's). A person's edit is kept; "Let the agent rewrite it" hands it back. */
function TableTextEditor({ row, areas, industryOptions, readOnly, saved }: { row: MarketingFeature; areas: string[]; industryOptions: string[]; readOnly: boolean; saved: () => Promise<void> }) {
  const stored: TableTextInput = { area: row.area || "", display_title: row.display_title || "", plain_summary: row.plain_summary || "", use_case_label: row.use_case_label || "", use_case_detail: row.use_case_detail || "", industries: row.industries || [] };
  const [draft, setDraft] = useState(stored);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const changed = (Object.keys(stored) as (keyof TableTextInput)[]).some(k => JSON.stringify(draft[k]) !== JSON.stringify(stored[k]));
  useEffect(() => { if (!changed) setDraft(stored); }, [row.area, row.display_title, row.plain_summary, row.use_case_label, row.use_case_detail, (row.industries || []).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  const words = draft.use_case_label.trim().split(/\s+/).filter(Boolean).length;
  async function run(action: () => Promise<unknown>) {
    setSaving(true); setError("");
    try { await action(); await saved(); } catch (e) { setError(String(e instanceof Error ? e.message : e)); } finally { setSaving(false); }
  }
  const options = draft.area && !areas.includes(draft.area) ? [draft.area, ...areas] : areas;
  const note = row.table_text_source === "person" ? "Edited by your team, so the agent leaves it alone."
    : row.table_text_stale ? "The brief changed. The agent rewrites this shortly."
    : !row.table_text_source ? "The agent writes this shortly." : "Written by the agent from the brief.";
  return <Box>
    <Typography sx={{ fontWeight: font.weight.semibold }}>In the Launches table</Typography>
    <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25, mb: 2 }}>Short, plain text for this table only. {note}{row.table_text_source === "person" && !readOnly ? <> <Link component="button" type="button" disabled={saving} onClick={() => run(() => marketingApi.resetTableText(row.id))} underline="hover" sx={{ fontSize: font.size.label, verticalAlign: "baseline" }}>Let the agent rewrite it</Link></> : null}</Typography>
    {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
    <Stack spacing={2.5}>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField select fullWidth label="Product area" value={draft.area} disabled={readOnly} onChange={e => setDraft({ ...draft, area: e.target.value })}>{options.map(a => <MenuItem key={a} value={a}>{a}</MenuItem>)}</TextField>
        <TextField fullWidth label="Use case (2 or 3 words)" value={draft.use_case_label} disabled={readOnly} error={words > 3} helperText={words > 3 ? "Keep it to 3 words" : undefined} onChange={e => setDraft({ ...draft, use_case_label: e.target.value })} slotProps={{ htmlInput: { maxLength: 40 } }} />
      </Stack>
      <TextField fullWidth label="Launch title" value={draft.display_title || ""} disabled={readOnly} onChange={e => setDraft({ ...draft, display_title: e.target.value })}
        helperText={`What the table shows. The feature's own name stays "${row.name}" in the brief and the Sheet.`} slotProps={{ htmlInput: { maxLength: 120 } }} />
      <TextField fullWidth label="One-line description" value={draft.plain_summary} disabled={readOnly} onChange={e => setDraft({ ...draft, plain_summary: e.target.value })} multiline slotProps={{ htmlInput: { maxLength: 200 } }} />
      <Autocomplete multiple options={industryOptions} value={draft.industries || []} disabled={readOnly}
        onChange={(_, value) => setDraft({ ...draft, industries: value.slice(0, 3) })}
        renderInput={(params) => <TextField {...params} label="Industries" helperText="Up to 3, from the workspace's list (Settings → Product profile). Leave empty when it fits every industry." />} />
      <TextField fullWidth label="Use case details (behind the info icon)" value={draft.use_case_detail} disabled={readOnly} onChange={e => setDraft({ ...draft, use_case_detail: e.target.value })} multiline minRows={2} slotProps={{ htmlInput: { maxLength: 600 } }} />
      {readOnly ? null : <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1 }}>
        {changed ? <PillButton size="small" variant="text" disabled={saving} onClick={() => setDraft(stored)}>Undo</PillButton> : null}
        <PillButton size="small" disabled={saving || !changed || !draft.area || !draft.plain_summary.trim() || !words || words > 3} onClick={() => run(() => marketingApi.saveTableText(row.id, draft))}>{saving ? "Saving…" : "Save table text"}</PillButton>
      </Box>}
    </Stack>
  </Box>;
}

/** The Launches table: search, filters, sort and paging run on the server (GET /api/marketing/features). */
export default function Mastersheet({ filter, counts, areas, industryOptions = [], repositories = [], refreshSignal, loading, busy, configured, readOnly = false, generate, saved, preview, focusId, focusHandled }: {
  /** The view chosen in the section's sub-bar. */
  filter: FeatureFilter;
  focusId?: number | null; focusHandled?: () => void;
  /** Members see the table but cannot edit features or start content (marketing.manage). */
  readOnly?: boolean;
  counts?: Partial<Record<FeatureFilter, number>>; areas: string[]; industryOptions?: string[]; repositories?: RepositoryChoice[]; refreshSignal: number; loading: boolean; busy: boolean; configured: boolean;
  generate: (ids: number[], formats?: string[], options?: GenerateOptions) => Promise<boolean>; saved: () => Promise<void>; preview: (id: number, format?: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [area, setArea] = useState("all");
  const [repository, setRepository] = useState(0);  // 0: every repository
  const [sort, setSort] = useState("priority");
  const [selected, setSelected] = useState<number[]>([]);
  const [editing, setEditing] = useState<MarketingFeature | null>(null);
  const [inventory, setInventory] = useState<number | null>(null);
  const [creating, setCreating] = useState<{ ids: number[]; formats?: string[] } | null>(null);
  const [focusAll, setFocusAll] = useState(false); // a ?feature= link shows that feature whatever the view
  const search = useDebounced(query.trim());
  const effective: FeatureFilter = focusAll ? "all" : filter;
  const list = usePaged<MarketingFeature>(async (offset, limit) => {
    const page = await marketingApi.features({ q: search, filter: effective, area: area === "all" ? undefined : area, repository: repository || undefined, sort, offset, limit });
    return { items: page.features, next: page.next_offset };
  }, JSON.stringify([search, effective, area, repository, sort]), "launches");
  const { refresh } = list;
  useEffect(() => { if (refreshSignal) void refresh(); }, [refreshSignal, refresh]);
  useEffect(() => { setFocusAll(false); }, [filter]);
  // Rows seen on any page, so a selection or an open drawer survives paging and filter changes.
  const seen = useRef(new Map<number, MarketingFeature>());
  for (const row of list.items) seen.current.set(row.id, row);
  const features = list.items;
  useEffect(() => {
    if (!focusId) return;
    marketingApi.features({ ids: [focusId] }).then(page => {
      const row = page.features[0];
      if (row) { seen.current.set(row.id, row); setEditing(row); setQuery(row.name); setFocusAll(true); }
    }).catch(() => {}).finally(() => focusHandled?.());
  }, [focusId, focusHandled]);
  const canStart = (f: MarketingFeature) => canCreate(f);
  const rows = features;
  const eligible = rows.filter(canStart);
  const pick = (id: number) => seen.current.get(id);
  const targets = selected.map(pick).filter((f): f is MarketingFeature => Boolean(f && canStart(f)));
  const visibleSelected = eligible.filter(f => selected.includes(f.id));
  const inventoried = inventory != null ? pick(inventory) || null : null;
  const creatingRows = (creating?.ids || []).map(pick).filter((f): f is MarketingFeature => Boolean(f));
  const tableLoading = loading || (list.loading && !features.length);
  const filtered = Boolean(query || area !== "all" || repository);
  function toggle(id: number) { setSelected(s => s.includes(id) ? s.filter(n => n !== id) : [...s, id]); }
  function selection(f: MarketingFeature) { return <Checkbox size="small" checked={targets.some(t => t.id === f.id)} disabled={readOnly || !canStart(f) || busy} onChange={() => toggle(f.id)} slotProps={{ input: { "aria-label": `Select ${f.name}` } }} />; }
  function name(f: MarketingFeature) {
    return <Box sx={{ minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap", mb: 0.5 }}>
        <Box component="span" sx={{ fontSize: font.size.micro, fontWeight: font.weight.semibold, letterSpacing: font.tracking.overline, textTransform: "uppercase", color: color.muted }}>{f.area || "Unassigned"}</Box>
        {repositories.length > 1 && f.repository ? <Box component="span" sx={{ fontSize: font.size.micro, color: color.subtle }}>· {f.repository}</Box> : null}
      </Box>
      <Link component="button" type="button" onClick={() => setEditing(f)} underline="hover" sx={{ display: "block", textAlign: "left", fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, color: color.text, lineHeight: 1.35, overflowWrap: "anywhere" }}>{f.display_title || f.name}</Link>
      <Typography sx={{ ...clamp, mt: 0.5, fontSize: font.size.caption, color: color.muted, lineHeight: 1.45 }}>{f.plain_summary || f.summary || f.hook || "No description yet."}</Typography>
      <FeatureDates feature={f} />
    </Box>;
  }
  function action(f: MarketingFeature) {
    const run = f.latest_campaign || f.last_campaign;
    const createTip = !configured ? "Connect AI models first to create content" : !canStart(f) ? "Every content type exists for this brief, or the brief needs more detail" : "Create content for this feature";
    if (!run) {
      return readOnly ? null : <Box sx={{ display: "flex", justifyContent: "flex-end" }}><Tooltip title={createTip}><span><PillButton size="small" startIcon={<PlayArrowRoundedIcon />} disabled={busy || !configured || !canStart(f)} onClick={() => setCreating({ ids: [f.id] })}>Create</PillButton></span></Tooltip></Box>;
    }
    return <Box sx={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 0.5, whiteSpace: "nowrap" }}>
      {/* Content: each type's status with Create, Retry and Regenerate (with a user prompt), and more types. */}
      <Tooltip title="Create, retry or regenerate each content type"><PillButton size="small" variant="gray" startIcon={<TuneRoundedIcon />} onClick={() => setInventory(f.id)} aria-label={`Content for ${f.name}`}>Content</PillButton></Tooltip>
      <Tooltip title="View the latest run"><IconButton size="small" aria-label={`View the latest run of ${f.name}`} onClick={() => preview(run.id)} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md }}><VisibilityOutlinedIcon fontSize="small" /></IconButton></Tooltip>
    </Box>;
  }
  return <>
    <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden" }}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} alignItems={{ md: "center" }} sx={{ p: 2, borderBottom: "1px solid", borderColor: "divider" }}>
        <TextField size="small" placeholder="Search features, use cases, industries" value={query} onChange={e => setQuery(e.target.value)} sx={{ flex: 1, minWidth: 200 }} slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search features" } }} />
        <TextField select size="small" label="Product area" value={area} onChange={e => setArea(e.target.value)} sx={{ minWidth: 180 }}><MenuItem value="all">All areas</MenuItem>{areas.map(a => <MenuItem key={a} value={a}>{a}</MenuItem>)}</TextField>
        {repositories.length > 1 && <TextField select size="small" label="Repository" value={repository} onChange={e => setRepository(Number(e.target.value))} sx={{ minWidth: 160 }}><MenuItem value={0}>All repositories</MenuItem>{repositories.map(r => <MenuItem key={r.id} value={r.id}>{r.name}{r.tracked ? "" : " (not tracked)"}</MenuItem>)}</TextField>}
        <TextField select size="small" label="Sort by" value={sort} onChange={e => setSort(e.target.value)} sx={{ minWidth: 150 }}><MenuItem value="priority">Priority</MenuItem><MenuItem value="recent">Recently updated</MenuItem><MenuItem value="name">Feature name</MenuItem></TextField>
      </Stack>
      {targets.length > 0 && <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems={{ sm: "center" }} sx={{ px: 2, py: 1.25, bgcolor: color.brandFill, borderBottom: `1px solid ${color.brandLine}` }}><Typography variant="body2" sx={{ flex: 1, fontWeight: font.weight.medium }}>{targets.length} selected{targets.length > visibleSelected.length ? ` · ${targets.length - visibleSelected.length} outside this view` : ""}</Typography><PillButton size="small" variant="text" onClick={() => setSelected([])}>Clear</PillButton><PillButton size="small" disabled={busy || !configured || targets.length > 50} onClick={() => setCreating({ ids: targets.map(f => f.id) })} startIcon={<PlayArrowRoundedIcon />}>{targets.length > 50 ? "Select up to 50" : `Create for ${targets.length}`}</PillButton></Stack>}
      {list.error && <Alert severity="error" sx={{ m: 2 }}>{list.error}</Alert>}
      {tableLoading ? <Box sx={{ p: 3 }}>{[0, 1, 2, 3].map(n => <Skeleton key={n} height={76} />)}</Box> : rows.length === 0 ? <Box sx={{ p: 3 }}><EmptyState icon={CampaignOutlinedIcon}
        title={filtered ? "No launches match" : repositories.length === 0 && filter === "all" ? "No launches yet" : "Nothing here yet"}
        action={filtered ? <PillButton size="small" variant="gray" onClick={() => { setQuery(""); setArea("all"); setRepository(0); }}>Clear search and filters</PillButton>
          : repositories.length === 0 && !readOnly ? <PillButton size="small" href="/settings/repositories">Connect repository</PillButton> : undefined}>
        {filtered ? "Try another search, product area or repository."
          : repositories.length === 0 ? "Connect your repository and Loop finds what is worth announcing in what your team ships."
          : "Loop adds launches here as it finds them in what your team ships. It looks every day."}
      </EmptyState></Box> : <>
        <TableContainer sx={{ display: { xs: "none", md: "block" }, border: 0, borderRadius: 0, overflowX: "auto", width: "100%" }}><Table stickyHeader size="small" aria-label="Launches" sx={{ tableLayout: "fixed", width: "100%", minWidth: 860,
            // One rule for every cell: centred vertically, the same side padding, so each row reads on one line.
            "& td, & th": { px: 1.25, verticalAlign: "middle", borderColor: color.hairline },
            "& td": { py: 2 },
            "& th": { ...typography.overline, color: color.muted, bgcolor: color.nav, whiteSpace: "nowrap", py: 1.5, borderBottom: `1px solid ${color.hairline}` },
            "& .MuiTableCell-paddingCheckbox": { width: 48, minWidth: 48, maxWidth: 48, boxSizing: "border-box", pl: 1, pr: 0 },
            "& td:last-child, & th:last-child": { pr: 2 } }}>
          <colgroup>
            <col style={{ width: 48 }} />
            {/* Feature takes the rest; the middle columns grow with the screen; the buttons need a fixed width. */}
            <col />
            <col style={{ width: "18%" }} />
            <col style={{ width: "16%" }} />
            <col style={{ width: "16%" }} />
            <col style={{ width: 160 }} />
          </colgroup>
          <TableHead><TableRow><TableCell padding="checkbox"><Checkbox size="small" disabled={readOnly || busy || !eligible.length} checked={!!eligible.length && visibleSelected.length === eligible.length} indeterminate={visibleSelected.length > 0 && visibleSelected.length < eligible.length} onChange={() => setSelected(s => visibleSelected.length === eligible.length ? s.filter(id => !eligible.some(f => f.id === id)) : [...new Set([...s, ...eligible.map(f => f.id)])])} slotProps={{ input: { "aria-label": "Select all eligible visible features" } }} /></TableCell><TableCell>Feature</TableCell><TableCell>Use case</TableCell><TableCell>Industry</TableCell><TableCell>Status</TableCell><TableCell align="right"><Box component="span" sx={visuallyHidden}>Actions</Box></TableCell></TableRow></TableHead>
          <TableBody>{rows.map(f => <TableRow key={f.id} hover selected={targets.some(t => t.id === f.id)}><TableCell padding="checkbox">{selection(f)}</TableCell><TableCell>{name(f)}</TableCell><TableCell><UseCase feature={f} /></TableCell><TableCell><IndustryTags feature={f} /></TableCell><TableCell><RunStatus feature={f} /></TableCell><TableCell align="right"><Box sx={{ display: "flex", justifyContent: "flex-end" }}>{action(f)}</Box></TableCell></TableRow>)}</TableBody>
        </Table></TableContainer>
        <Stack sx={{ display: { xs: "flex", md: "none" } }}>{rows.map(f => <Box key={f.id} sx={{ p: 2.5, borderBottom: "1px solid", borderColor: "divider" }}><Stack direction="row" spacing={1} alignItems="flex-start">{selection(f)}<Box sx={{ flex: 1, minWidth: 0 }}>{name(f)}</Box></Stack><Box sx={{ mt: 1.25 }}><UseCase feature={f} /></Box><Box sx={{ mt: 1.25 }}><IndustryTags feature={f} /></Box><Stack direction="row" justifyContent="space-between" alignItems="flex-end" spacing={1} sx={{ mt: 1.5 }}><RunStatus feature={f} />{action(f)}</Stack></Box>)}</Stack>
        <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Load more features" />
      </>}
      <Typography sx={{ display: "block", px: 2.5, py: 1.5, borderTop: "1px solid", borderColor: "divider", fontSize: font.size.label, color: color.muted }}>Showing {rows.length}{list.hasMore ? "+" : ""} of {counts?.[effective] ?? counts?.all ?? "—"} · kept in sync with the Google Sheet</Typography>
    </Paper>
    {editing && <FeatureEditor key={editing.id} readOnly={readOnly} row={editing} current={pick(editing.id) || editing} areas={areas} industryOptions={industryOptions} close={() => setEditing(null)} saved={async () => { await saved(); await refresh(); }} openCampaign={preview} onFormats={() => { setInventory(editing.id); setEditing(null); }} />}
    {inventoried && <FeatureContent feature={inventoried} busy={busy} configured={configured && !readOnly} close={() => setInventory(null)} create={(ids, formats, options) => generate(ids, formats, options)} choose={() => { setCreating({ ids: [inventoried.id] }); setInventory(null); }} editBrief={() => { setEditing(inventoried); setInventory(null); }} preview={preview} />}
    {creating && creatingRows.length > 0 && <CreateContent features={creatingRows} initialFormats={creating.formats} busy={busy} close={() => setCreating(null)} submit={async (formats, options) => generate(creating.ids, formats, options)} />}
  </>;
}
