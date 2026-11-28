"use client";

import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import SyncRoundedIcon from "@mui/icons-material/SyncRounded";
import Box from "@mui/material/Box";
import Collapse from "@mui/material/Collapse";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppDialog, Banner, EmptyState, LoadMore, LoadingBlock, PillButton, Segmented, StatusChip, useToast, type StatusTone } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, typography } from "@/app/ui/tokens";
import {
  EVIDENCE_ACCEPT,
  SOURCE_FILTERS,
  nowInWorkspaceLocal,
  salesApi,
  workspaceLocalToIso,
  workspaceTime,
  type EvidenceUpload,
  type Recovery,
  type RecoveryProvider,
  type Source,
  type SourceStatus,
} from "@/lib/sales";
import { zoneLabel } from "@/lib/workspace-time";
import { message } from "../shared";

const ACTIVE = new Set(["queued", "running"]);
const POLL_MS = 2500;

const PROVIDER_TONE: Record<RecoveryProvider["status"], StatusTone> = {
  never: "default", done: "success", partial: "warning", failed: "danger", skipped: "default", waiting: "warning",
};
const PROVIDER_LABEL: Record<RecoveryProvider["status"], string> = {
  never: "Not searched yet", done: "Searched", partial: "Partly searched", failed: "Failed", skipped: "Skipped", waiting: "Waiting",
};

function count(searched: RecoveryProvider["searched"]): string {
  const parts = [];
  if (searched.accepted) parts.push(`${searched.accepted} new`);
  if (searched.pending) parts.push(`${searched.pending} to review`);
  if (searched.retired) parts.push(`${searched.retired} retired`);
  if (searched.found !== undefined && searched.checked) parts.push(`${searched.found} of ${searched.checked} recordings found`);
  return parts.join(" · ") || (searched.read ? `${searched.read} read, nothing new` : "");
}

/** One provider's last search: status, what was searched, and every warning (an empty search is not proof of silence). */
function ProviderCard({ row }: { row: RecoveryProvider }) {
  const [open, setOpen] = useState(false);
  const warnings = row.coverage.warnings || [];
  const detail = count(row.searched || {});
  return (
    <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: 1.25, minWidth: 0 }}>
      <Box component="button" type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        sx={{ all: "unset", cursor: "pointer", display: "grid", gap: 0.5, width: "100%", "&:focus-visible": { outline: `2px solid ${color.focus}`, borderRadius: radii.sm } }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, justifyContent: "space-between" }}>
          <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>{row.label}</Typography>
          <StatusChip label={PROVIDER_LABEL[row.status]} tone={PROVIDER_TONE[row.status]} />
        </Box>
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
          {row.finished_at ? relativeTime(row.finished_at) : "Never"}{detail ? ` · ${detail}` : ""}
        </Typography>
      </Box>
      <Collapse in={open}>
        <Box sx={{ display: "grid", gap: 0.5, mt: 1, fontSize: font.size.label, color: color.text }}>
          {row.searched.accounts?.length ? <span>Accounts: {row.searched.accounts.join(", ")}</span> : null}
          {row.searched.queries?.length ? <span>Searched for: {row.searched.queries.join(", ")}</span> : null}
          {row.next_check_at ? <span>Next try after {workspaceTime(row.next_check_at)}</span> : null}
          {row.error ? <Typography sx={{ fontSize: font.size.label, color: color.danger }}>{row.error}</Typography> : null}
          {warnings.map((w) => <span key={w}>• {w}</span>)}
          {row.status === "done" && row.coverage.complete ? <span>Everything in this search was read.</span> : null}
        </Box>
      </Collapse>
    </Box>
  );
}

function statusTone(status: SourceStatus): StatusTone {
  return status === "accepted" ? "success" : status === "pending" ? "warning" : "default";
}

function SourceRow({ source, canManage, onOpen, onDecide }: {
  source: Source; canManage: boolean; onOpen: () => void; onDecide: (source: Source, accept: boolean) => void;
}) {
  const outside = source.participants.filter((p) => !p.internal).map((p) => p.name || p.email);
  return (
    <Box component="li" sx={{ display: "grid", gap: 0.5, py: 1.5, borderBottom: `1px solid ${color.hairline}`, "&:last-of-type": { borderBottom: 0 } }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Link component="button" type="button" onClick={onOpen} underline="hover" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.ink, textAlign: "left", overflowWrap: "anywhere" }}>
          {source.title}
        </Link>
        {source.upcoming ? <StatusChip label="Upcoming" tone="info" /> : null}
        {source.status !== "accepted" ? <StatusChip label={source.status === "pending" ? "To review" : source.status === "rejected" ? "Not this deal" : "Retired"} tone={statusTone(source.status)} /> : null}
      </Box>
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
        {source.provider_label}{source.occurred_at ? ` · ${workspaceTime(source.occurred_at)}` : ""}{source.found_by ? ` · found by ${source.found_by}` : ""}
        {source.direction === "outbound" ? " · sent by the team" : ""}
      </Typography>
      {outside.length ? <Typography sx={{ fontSize: font.size.label, color: color.text }}>With {outside.slice(0, 4).join(", ")}{outside.length > 4 ? ` and ${outside.length - 4} more` : ""}</Typography> : null}
      {source.snippet ? (
        <Typography sx={{ fontSize: font.size.caption, color: color.text, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden", overflowWrap: "anywhere" }}>
          {source.snippet}
        </Typography>
      ) : null}
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
        {source.reason_label}{source.reason_detail ? `: ${source.reason_detail}` : ""}
        {source.other_deals.length ? ` · also offered to ${source.other_deals.map((d) => d.name).join(", ")}` : ""}
        {source.status_reason ? ` · ${source.status_reason}` : ""}
      </Typography>
      {canManage && source.status !== "retired" ? (
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", mt: 0.5 }}>
          {source.status !== "accepted" ? <PillButton size="small" onClick={() => onDecide(source, true)}>Belongs to this deal</PillButton> : null}
          {source.status !== "rejected" ? <PillButton size="small" variant="gray" onClick={() => onDecide(source, false)}>Not this deal</PillButton> : null}
        </Box>
      ) : null}
    </Box>
  );
}

/** The full original text of one source (transcripts, emails, uploads), read only. */
export function SourceDialog({ sourceId, onClose }: { sourceId: number | null; onClose: () => void }) {
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (sourceId === null) return;
    setSource(null);
    setError("");
    salesApi.source(sourceId).then(setSource).catch((err) => setError(message(err)));
  }, [sourceId]);
  return (
    <AppDialog open={sourceId !== null} onClose={onClose} title={source?.title || "Source"} titleId="source-dialog-title" maxWidth="md"
      actions={<PillButton variant="text" onClick={onClose}>Close</PillButton>}>
      {error ? <Banner severity="error">{error}</Banner> : !source ? <LoadingBlock /> : (
        <Box sx={{ display: "grid", gap: 1.5 }}>
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
            {source.provider_label}{source.occurred_at ? ` · ${workspaceTime(source.occurred_at)}` : ""} · {source.reason_label}
          </Typography>
          {source.participants.length ? (
            <Typography sx={{ fontSize: font.size.caption }}>
              {source.participants.map((p) => `${p.name ? `${p.name} <${p.email}>` : p.email}${p.internal ? " (team)" : ""}`).join(", ")}
            </Typography>
          ) : null}
          {source.url && /^https:\/\//.test(source.url) ? (
            <Link href={source.url} target="_blank" rel="noopener noreferrer" sx={{ fontSize: font.size.caption, display: "inline-flex", gap: 0.5, alignItems: "center" }}>
              Open at the source <OpenInNewRoundedIcon sx={{ fontSize: 14 }} />
            </Link>
          ) : null}
          {source.text_cut ? <Banner severity="info">This text was very long; only its beginning is kept.</Banner> : null}
          <Box component="pre" sx={{ m: 0, p: 1.5, borderRadius: radii.md, bgcolor: color.hoverFill, fontFamily: font.family.sans, fontSize: font.size.caption, whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: "60vh", overflow: "auto" }}>
            {source.text || "(no text)"}
          </Box>
        </Box>
      )}
    </AppDialog>
  );
}

function UploadDialog({ open, dealId, onClose, onSaved }: { open: boolean; dealId: number; onClose: () => void; onSaved: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  const [when, setWhen] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    setFile(null);
    setNote("");
    setWhen(nowInWorkspaceLocal());
    setError("");
  }, [open]);
  async function save() {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      await salesApi.addUpload(dealId, file, note.trim(), when ? workspaceLocalToIso(when) : "");
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open={open} onClose={() => !busy && onClose()} title="Add evidence" titleId="upload-dialog-title"
      actions={<>
        <PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton>
        <PillButton disabled={busy || !file} onClick={() => void save()}>{busy ? "Uploading…" : "Add file"}</PillButton>
      </>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.caption, color: color.text }}>
          A transcript, call notes, a screenshot of a chat or a recording. Text and Markdown up to 200 KB; PDF (text only, up to 40 pages), Word, PNG, JPG and WebP up to 8 MB; recordings up to 20 MB.
        </Typography>
        <PillButton component="label" variant="gray" startIcon={<CloudUploadOutlinedIcon />}>
          {file ? file.name : "Choose a file"}
          <input hidden type="file" accept={EVIDENCE_ACCEPT} onChange={(e) => setFile(e.target.files?.[0] || null)} />
        </PillButton>
        <TextField label={`When it happened (${zoneLabel()})`} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        <TextField label="Note (optional)" multiline minRows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Where this came from" slotProps={{ htmlInput: { maxLength: 4000 } }} />
      </Box>
    </AppDialog>
  );
}

function UploadsLine({ uploads, canManage, onRetry }: { uploads: EvidenceUpload[]; canManage: boolean; onRetry: (u: EvidenceUpload) => void }) {
  const open = uploads.filter((u) => u.status !== "done");
  const failed = (u: EvidenceUpload) => u.status === "failed" || u.stalled;
  if (!open.length) return null;
  return (
    <Box sx={{ display: "grid", gap: 1, mb: 1.5 }}>
      {open.map((u) => (
        <Box key={u.id} sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", p: 1, borderRadius: radii.md, bgcolor: color.hoverFill }}>
          <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{u.filename}</Typography>
          <StatusChip label={u.status === "failed" ? "Could not be read" : u.stalled ? "Stopped" : "Reading…"} tone={failed(u) ? "danger" : "info"} />
          {failed(u) && canManage ? <PillButton size="small" variant="gray" onClick={() => onRetry(u)}>Retry</PillButton> : null}
          {u.error ? <Typography sx={{ fontSize: font.size.label, color: color.danger, width: "100%" }}>{u.error}</Typography> : null}
        </Box>
      ))}
    </Box>
  );
}

/** Deal page → Sources: the deal's evidence, possible matches to review, Refresh sources and Add evidence. */
export function SourcesCard({ dealId, canManage, onChanged }: { dealId: number; canManage: boolean; onChanged: () => void }) {
  const toast = useToast();
  const [status, setStatus] = useState<SourceStatus | "all">("accepted");
  const [sources, setSources] = useState<Source[] | null>(null);
  const [counts, setCounts] = useState<Record<SourceStatus, number> | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [recovery, setRecovery] = useState<Recovery | null>(null);
  const [uploads, setUploads] = useState<EvidenceUpload[]>([]);
  const [error, setError] = useState("");
  const [viewing, setViewing] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const wasRunning = useRef(false);
  const changed = useRef(onChanged);
  changed.current = onChanged; // the parent may pass a new function each render; the timers must not restart

  /** The list (first page) and its counts. */
  const loadList = useCallback(async () => {
    try {
      const list = await salesApi.sources(dealId, { status });
      setSources(list.sources);
      setCounts(list.counts);
      setNext(list.next_offset);
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [dealId, status]);
  /** What is running: the refresh and the files being read (polled while work goes on). */
  const loadStatus = useCallback(async () => {
    try {
      const [rec, ups] = await Promise.all([salesApi.recovery(dealId), salesApi.uploads(dealId, { limit: 20 })]);
      setRecovery(rec);
      setUploads(ups.uploads);
    } catch (err) {
      setError(message(err));
    }
  }, [dealId]);
  const load = useCallback(async () => { await Promise.all([loadList(), loadStatus()]); }, [loadList, loadStatus]);

  useEffect(() => { void loadList(); }, [loadList]);
  useEffect(() => { void loadStatus(); }, [loadStatus]);

  const running = Boolean(recovery?.run && ACTIVE.has(recovery.run.status));
  const reading = uploads.some((u) => (u.status === "queued" || u.status === "extracting") && !u.stalled);
  const busyNow = running || reading;
  useEffect(() => {
    if (!busyNow) {
      if (wasRunning.current) {
        wasRunning.current = false;
        void loadList(); // new sources arrived: show them once, and the timeline may have new items
        changed.current();
      }
      return;
    }
    wasRunning.current = true;
    // An interval, not a chain of timeouts: a failed poll never stops the polling.
    const timer = window.setInterval(() => void loadStatus(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [busyNow, loadStatus, loadList]);

  async function refresh() {
    setBusy(true);
    try {
      await salesApi.recover(dealId);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  async function stop() {
    setBusy(true);
    try {
      await salesApi.stopRecover(dealId);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  async function decide(source: Source, accept: boolean) {
    try {
      await (accept ? salesApi.confirmSource(source.id) : salesApi.rejectSource(source.id));
      toast(accept ? "Added to this deal's evidence." : "Marked as not about this deal.", { tone: "success" });
      await load();
      changed.current();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function retry(upload: EvidenceUpload) {
    try {
      await salesApi.retryUpload(upload.id);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function more() {
    if (next === null) return;
    setLoadingMore(true);
    try {
      const page = await salesApi.sources(dealId, { status, offset: next });
      setSources((current) => [...(current || []), ...page.sources]);
      setNext(page.next_offset);
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setLoadingMore(false);
    }
  }

  const filters = SOURCE_FILTERS.map(([id, label]) => ({ id, label: counts && id !== "all" && counts[id as SourceStatus] ? `${label} (${counts[id as SourceStatus]})` : label }));
  const budget = recovery?.fireflies_budget;
  return (
    <Box component="section" sx={{ borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: { xs: 2, md: 2.5 }, py: 1.5, borderBottom: `1px solid ${color.hairline}`, flexWrap: "wrap" }}>
        <FactCheckOutlinedIcon sx={{ fontSize: 20, color: color.muted }} />
        <Typography component="h3" sx={{ ...typography.subheading, flex: 1, minWidth: 0 }}>Sources</Typography>
        {canManage ? (
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <PillButton size="small" variant="gray" startIcon={<CloudUploadOutlinedIcon />} onClick={() => setAdding(true)}>Add evidence</PillButton>
            {running ? (
              <PillButton size="small" variant="gray" disabled={busy || Boolean(recovery?.run?.cancel_requested)} onClick={() => void stop()}>
                {recovery?.run?.cancel_requested ? "Stopping…" : "Stop"}
              </PillButton>
            ) : (
              <PillButton size="small" startIcon={<SyncRoundedIcon />} disabled={busy} onClick={() => void refresh()}>Refresh sources</PillButton>
            )}
          </Box>
        ) : null}
      </Box>
      <Box sx={{ p: { xs: 2, md: 2.5 }, display: "grid", gap: 2, minWidth: 0 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {running ? <Banner severity="info">Searching Google Calendar, Fireflies, Gmail and HubSpot for this deal. It keeps going if you leave this page.</Banner> : null}
        {recovery?.run?.status === "failed" && !running ? <Banner severity="error">The last refresh failed: {recovery.run.error || "unknown error"}</Banner> : null}
        {recovery ? (
          <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "minmax(0,1fr)", sm: "repeat(2, minmax(0,1fr))", xl: "repeat(4, minmax(0,1fr))" } }}>
            {recovery.providers.map((row) => <ProviderCard key={row.provider} row={row} />)}
          </Box>
        ) : null}
        {recovery && (!recovery.my_connections.google_calendar || !recovery.my_connections.gmail || !recovery.my_connections.fireflies) ? (
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
            Refresh searches your own accounts only (each member's connections are theirs alone). Not connected by you:{" "}
            {[!recovery.my_connections.google_calendar && "Google Calendar", !recovery.my_connections.gmail && "Gmail", !recovery.my_connections.fireflies && "Fireflies"].filter(Boolean).join(", ")}
            {" "}(Settings → Connections → Personal).
          </Typography>
        ) : null}
        {budget?.waiting_until ? <Banner severity="warning">Your Fireflies requests wait until {workspaceTime(budget.waiting_until)} ({budget.used_today} used today{budget.daily_limit ? ` of ${budget.daily_limit}` : ""}).</Banner> : null}
        <Segmented value={status} onChange={(id) => setStatus(id as SourceStatus)} options={filters} />
        <UploadsLine uploads={uploads} canManage={canManage} onRetry={(u) => void retry(u)} />
        {sources === null ? <LoadingBlock /> : !sources.length ? (
          <EmptyState compact title={status === "pending" ? "Nothing to review" : status === "accepted" ? "No evidence yet" : "Nothing here"}>
            {status === "accepted" ? "Refresh sources to find meetings, recordings, emails and HubSpot activity with this deal's people, or add a file." :
              status === "pending" ? "Possible matches (only the company's domain, or more than one deal) wait here until someone decides." : ""}
          </EmptyState>
        ) : (
          <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
            {sources.map((source) => <SourceRow key={source.id} source={source} canManage={canManage} onOpen={() => setViewing(source.id)} onDecide={(s, accept) => void decide(s, accept)} />)}
          </Box>
        )}
        <LoadMore hasMore={next !== null} loading={loadingMore} onClick={() => void more()} />
      </Box>
      <SourceDialog sourceId={viewing} onClose={() => setViewing(null)} />
      <UploadDialog open={adding} dealId={dealId} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); void load(); }} />
    </Box>
  );
}
