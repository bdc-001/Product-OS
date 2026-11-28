"use client";

import ArticleOutlinedIcon from "@mui/icons-material/ArticleOutlined";
import CheckCircleRoundedIcon from "@mui/icons-material/CheckCircleRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import ContentCopyRoundedIcon from "@mui/icons-material/ContentCopyRounded";
import DoNotDisturbOnOutlinedIcon from "@mui/icons-material/DoNotDisturbOnOutlined";
import DownloadRoundedIcon from "@mui/icons-material/DownloadRounded";
import ErrorOutlineRoundedIcon from "@mui/icons-material/ErrorOutlineRounded";
import FolderOpenOutlinedIcon from "@mui/icons-material/FolderOpenOutlined";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import ReplayRoundedIcon from "@mui/icons-material/ReplayRounded";
import Box from "@mui/material/Box";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Banner, EmptyState, MarkdownBlock, PillButton, StatusChip, type StatusTone } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, shadow, typography } from "@/app/ui/tokens";
import { formatLabels, marketingApi, type Campaign, type MarketingAsset } from "@/lib/marketing";

/* ── Status vocabulary shared by the run panel, the Runs list and the Launches table ─────────────── */

export const RUNNING = ["queued", "planning", "generating", "rendering", "uploading"];

/** A run's (campaign's) state as a label and tone. */
export function runState(status: string): { label: string; tone: StatusTone; live?: boolean } {
  if (RUNNING.includes(status)) return { label: status === "queued" ? "Queued" : status === "planning" ? "PMM planning" : status === "uploading" ? "Saving to Drive" : "Running", tone: "info", live: true };
  switch (status) {
    case "review": return { label: "Awaiting review", tone: "warning" };
    case "narration": return { label: "Narration to approve", tone: "warning" };
    case "completed": return { label: "Completed", tone: "success" };
    case "partial": return { label: "Partly failed", tone: "danger" };
    case "failed": return { label: "Failed", tone: "danger" };
    case "skipped":
    case "deferred": return { label: "Not selected", tone: "default" };
    case "cancelled": return { label: "Cancelled", tone: "default" };
    default: return { label: status ? status[0].toUpperCase() + status.slice(1) : "Unknown", tone: "default" };
  }
}

const FORMAT_STATE: Record<string, { label: string; tone: StatusTone }> = {
  queued: { label: "Queued", tone: "default" }, generating: { label: "Writing", tone: "info" }, rendering: { label: "Designing", tone: "info" },
  uploading: { label: "Saving to Drive", tone: "info" }, completed: { label: "Ready", tone: "success" }, review: { label: "Awaiting review", tone: "warning" },
  narration: { label: "Narration to approve", tone: "warning" },
  failed: { label: "Failed", tone: "danger" }, needs_evidence: { label: "Not selected", tone: "default" }, not_selected: { label: "Not selected", tone: "default" },
};
const formatState = (status?: string) => FORMAT_STATE[status || "queued"] || { label: status || "Queued", tone: "default" as StatusTone };
const TONE_DOT: Record<StatusTone, string> = { default: color.hairlineHover, ink: color.ink, brand: color.brand, success: color.success, warning: color.warning, danger: color.danger, info: color.info };

/** The ISO timestamps the API sends are naive UTC. */
const utc = (iso?: string | null) => (iso ? (/[Zz]|[+-]\d{2}:\d{2}$/.test(iso) ? iso : `${iso}Z`) : "");

const VIDEO = new Set(["linkedin_portrait_video", "youtube_short", "youtube_landscape_video"]);
/** Designed documents: shown as their rendered A4 page(s). */
const DOCUMENT_PAGES: Record<string, number> = { feature_brief: 1, article: 2, case_study: 2 };
const PAGE = { width: 794, height: 1123 };

/** The Drive id of an uploaded file, from the asset or its link. */
const driveId = (asset?: MarketingAsset) => asset?.file_id || asset?.drive_url?.match(/\/d\/([\w-]+)/)?.[1] || "";

/* ── The panel ─────────────────────────────────────────────────────────────────────────────────── */

/**
 * The content a run produced, one tab per content type: the post, the one-pager page, the film, the
 * release notes Google Doc. Opened from View run on the Launches table and from the Runs list.
 */
export function RunPanel({
  campaign, close, initialFormat = "", canApprove, approving, approve, canRetry, retrying, retry,
}: {
  campaign: Campaign; close: () => void; initialFormat?: string;
  canApprove?: boolean; approving?: boolean; approve?: () => void;
  canRetry?: boolean; retrying?: boolean; retry?: () => void;
}) {
  const decision = campaign.content.decision;
  const requested = campaign.content.requested_formats || [];
  const formatKeys = (decision?.assignments || []).length ? decision!.assignments.map((a) => a.format) : requested;
  const [tab, setTab] = useState(() => (initialFormat && formatKeys.includes(initialFormat) ? initialFormat : formatKeys[0] || ""));
  const current = formatKeys.includes(tab) ? tab : formatKeys[0] || "";
  const state = runState(campaign.status);
  const rejected = ["skipped", "deferred"].includes(campaign.status);

  return (
    <Drawer anchor="right" open onClose={close} slotProps={{ paper: { sx: { width: { xs: "100%", md: "min(1080px, 94vw)" }, p: 0, display: "flex", flexDirection: "column" } } }}>
      <Box sx={{ px: { xs: 2.5, md: 4 }, pt: 2.5, borderBottom: `1px solid ${color.hairline}` }}>
        <Box sx={{ display: "flex", alignItems: "flex-start", gap: 2, flexWrap: { xs: "wrap", md: "nowrap" } }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography component="h2" sx={{ ...typography.title, overflowWrap: "anywhere" }}>{campaign.feature_snapshot.name}</Typography>
            <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1, mt: 1, ...typography.caption, color: color.muted }}>
              <StatusChip label={state.label} tone={state.tone} dot />
              <span>Run #{campaign.id} · updated {relativeTime(utc(campaign.updated_at || campaign.created_at))}</span>
            </Box>
          </Box>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", order: { xs: 3, md: 0 }, width: { xs: "100%", md: "auto" } }}>
            {canApprove && approve ? <PillButton startIcon={<CheckCircleRoundedIcon />} disabled={approving} onClick={approve}>{approving ? "Uploading…" : "Approve & upload"}</PillButton> : null}
            {canRetry && retry ? <PillButton variant="gray" startIcon={<ReplayRoundedIcon />} disabled={retrying} onClick={retry}>Retry failed</PillButton> : null}
            {campaign.drive_url ? <PillButton variant="gray" startIcon={<FolderOpenOutlinedIcon />} href={campaign.drive_url} target="_blank" rel="noreferrer">Drive folder</PillButton> : null}
          </Box>
          <IconButton aria-label="Close" onClick={close} sx={{ mt: -0.5 }}>
            <CloseRoundedIcon />
          </IconButton>
        </Box>
        {formatKeys.length ? (
          <Tabs value={current} onChange={(_, next: string) => setTab(next)} variant="scrollable" scrollButtons="auto" aria-label="Content types" sx={{ mt: 1.5, minHeight: 44, "& .MuiTab-root": { minHeight: 44, textTransform: "none", fontSize: font.size.body, fontWeight: font.weight.medium, px: 1.5, mr: 1 } }}>
            {formatKeys.map((key) => {
              const s = formatState(campaign.content.formats?.[key]?.status);
              return (
                <Tab key={key} value={key} label={
                  <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 1 }}>
                    <Box component="span" aria-hidden sx={{ width: 7, height: 7, borderRadius: radii.round, bgcolor: TONE_DOT[s.tone] }} />
                    {formatLabels[key] || key}
                    <Box component="span" sx={visuallyHidden}>{`, ${s.label}`}</Box>
                  </Box>
                } />
              );
            })}
          </Tabs>
        ) : <Box sx={{ height: 16 }} />}
        {state.live ? <LinearProgress aria-label="Run in progress" sx={{ mx: { xs: -2.5, md: -4 }, height: 2 }} /> : null}
      </Box>

      <Box sx={{ flex: 1, minHeight: 0, overflowY: "auto", px: { xs: 2.5, md: 4 }, py: 3, bgcolor: color.page }}>
        {rejected ? (
          <EmptyState icon={DoNotDisturbOnOutlinedIcon} title="Not selected for marketing">{decision?.rationale || "The PMM decided this feature is not worth marketing content."}</EmptyState>
        ) : !current ? (
          <EmptyState title={state.live ? "The PMM is choosing the content types" : "No content in this run"}>{state.live ? "Each content type appears here as soon as it is written." : campaign.error || ""}</EmptyState>
        ) : (
          <ContentView key={current} campaign={campaign} format={current} />
        )}
      </Box>
    </Drawer>
  );
}

const visuallyHidden = { position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap" } as const;

/* ── One content type ──────────────────────────────────────────────────────────────────────────── */

function ContentView({ campaign, format }: { campaign: Campaign; format: string }) {
  const state = campaign.content.formats?.[format];
  const status = state?.status || "queued";
  const assets = campaign.assets.filter((a) => a.channel === format);
  const body = state?.content?.body || "";
  const pdf = assets.find((a) => a.mime === "application/pdf");
  const drive = assets.find((a) => a.drive_url && a.mime !== "application/json") || assets.find((a) => a.drive_url);
  const working = RUNNING.includes(status);
  const s = formatState(status);

  let view: ReactNode = null;
  if (VIDEO.has(format)) view = <VideoView campaign={campaign} assets={assets} />;
  else if (format === "release_notes") view = <ReleaseNotesView asset={assets.find((a) => driveId(a))} content={state?.content as ReleaseNoteContent | undefined} />;
  else if (format in DOCUMENT_PAGES) view = <DocumentView campaign={campaign} format={format} assets={assets} body={body} />;
  else if (assets.some((a) => a.mime === "image/png")) view = <ImagesView campaign={campaign} format={format} assets={assets} />;
  else if (body) view = <PostView title={campaign.feature_snapshot.name} body={body} />;

  return (
    <Box sx={{ maxWidth: 880, mx: "auto" }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 2 }}>
        <StatusChip label={s.label} tone={s.tone} dot />
        <Box sx={{ flex: 1 }} />
        {body && format !== "release_notes" ? <CopyButton text={body} label={VIDEO.has(format) ? "Copy caption" : "Copy text"} /> : null}
        {pdf && !pdf.local_deleted_at ? <PillButton size="small" variant="gray" startIcon={<DownloadRoundedIcon />} href={marketingApi.file(campaign.id, pdf.filename)}>PDF</PillButton> : null}
        {drive?.drive_url ? <PillButton size="small" variant="gray" startIcon={format === "release_notes" ? <ArticleOutlinedIcon /> : <OpenInNewRoundedIcon />} href={drive.drive_url} target="_blank" rel="noreferrer">{format === "release_notes" ? "Open in Google Docs" : "Open in Drive"}</PillButton> : null}
      </Box>
      {state?.error ? <Banner severity="error" title="This content failed">{state.error}</Banner> : null}
      {view || (working
        ? <Box sx={{ py: 6, textAlign: "center" }}><LinearProgress sx={{ maxWidth: 280, mx: "auto", mb: 2 }} /><Typography sx={{ ...typography.body, color: color.muted }}>{s.label}… it appears here when it is ready.</Typography></Box>
        : state?.error ? null : <EmptyState title="Nothing to show yet">This content has not been produced.</EmptyState>)}
      {VIDEO.has(format) && body ? (
        <Box sx={{ mt: 3 }}>
          <Typography sx={{ ...typography.overline, color: color.muted, mb: 1 }}>Caption</Typography>
          <Typography sx={{ ...typography.body, whiteSpace: "pre-wrap" }}>{body}</Typography>
        </Box>
      ) : null}
      {VIDEO.has(format) && status === "narration" ? <NarrationView campaign={campaign} content={state?.content as FilmStoryContent | undefined} /> : null}
      {VIDEO.has(format) ? <TranscriptView content={state?.content as FilmTranscript | undefined} /> : null}
    </Box>
  );
}

/* ── A film's narration, waiting for a person's sign-off before any voice or animation ───────────── */

type StoryLine = { speaker: string; character?: string; text: string };
type FilmStoryContent = { story?: Record<string, StoryLine[] | unknown> & { end_card?: { line: string; cta: string }; reveal?: { on_screen: string } };
  decisions?: string; script_review?: { pass?: boolean; notes?: string[]; rewritten?: boolean }; missing_info?: string[] };
const ACT_LABELS: [string, string][] = [["hook", "Hook"], ["stakes", "Stakes"], ["promise", "Promise"], ["proof", "Proof"], ["payoff", "Payoff"]];

function NarrationView({ campaign, content }: { campaign: Campaign; content?: FilmStoryContent }) {
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const story = content?.story;
  if (!story) return null;
  async function send(withNotes: boolean) {
    setBusy(true); setError("");
    try { await marketingApi.narration(campaign.id, withNotes ? notes.trim() : ""); setDone(withNotes ? "Sent back with your notes: the narration is being rewritten." : "Approved: the film is being made."); }
    catch (err) { setError(err instanceof Error ? err.message : String(err)); } finally { setBusy(false); }
  }
  return (
    <Box sx={{ mt: 3, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: 2.5, bgcolor: color.raised }}>
      <Typography sx={{ ...typography.overline, color: color.muted, mb: 0.5 }}>Narration to approve</Typography>
      <Typography sx={{ ...typography.body, color: color.muted, mb: 2 }}>Read what the film will say. Nothing is voiced or animated until you approve.</Typography>
      {ACT_LABELS.map(([key, label]) => {
        const lines = (story[key] as StoryLine[] | undefined) || [];
        return lines.length ? (
          <Box key={key} sx={{ mb: 1.5 }}>
            <Typography sx={{ ...typography.caption, fontWeight: font.weight.semibold, color: color.muted }}>{label}</Typography>
            {lines.map((line, i) => <Typography key={i} sx={{ ...typography.body }}>{line.speaker !== "narrator" ? <b>{line.character || line.speaker}: </b> : null}{line.text}</Typography>)}
          </Box>
        ) : null;
      })}
      {story.end_card ? <Typography sx={{ ...typography.body, mb: 1.5 }}><b>End card: </b>{story.end_card.line} · {story.end_card.cta}</Typography> : null}
      {content?.decisions ? <Typography sx={{ ...typography.caption, color: color.muted, mb: 1.5, whiteSpace: "pre-wrap" }}>Why: {content.decisions}</Typography> : null}
      {content?.script_review?.notes?.length ? <Banner severity={content.script_review.rewritten ? "info" : "warning"} title={content.script_review.rewritten ? "Rewritten after the script review" : "Script review notes"}>{content.script_review.notes.join(" ")}</Banner> : null}
      {content?.missing_info?.length ? <Banner severity="info" title="Not in the brief">{content.missing_info.join(" ")}</Banner> : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      {done ? <Banner severity="success">{done}</Banner> : (
        <Box sx={{ mt: 2 }}>
          <Box component="textarea" aria-label="Notes for a rewrite" placeholder="Notes for a rewrite (optional)" value={notes} onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setNotes(e.target.value)} disabled={busy}
            sx={{ width: "100%", minHeight: 72, p: 1.25, borderRadius: radii.md, border: `1px solid ${color.hairlineHover}`, bgcolor: color.page, color: color.text, font: "inherit", mb: 1.5 }} />
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <PillButton startIcon={<CheckCircleRoundedIcon />} disabled={busy} onClick={() => void send(false)}>Approve narration</PillButton>
            <PillButton variant="gray" disabled={busy || !notes.trim()} onClick={() => void send(true)}>Rewrite with my notes</PillButton>
          </Box>
        </Box>
      )}
    </Box>
  );
}

/* ── A film's transcript: Timestamp · Visual · Voiceover / Audio ───────────────────────────────── */

type FilmLine = { speaker: string; character?: string; text: string; language?: string; subtitle?: string };
type FilmRow = { id: string; start: number; end: number; visual: string; on_screen?: string; audio?: FilmLine[]; sfx?: { note?: string; sound?: string }[] };
type FilmTranscript = { look?: string; scenes?: FilmRow[] };

const clock = (seconds: number) => `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(Math.round(seconds % 60)).padStart(2, "0")}`;

function TranscriptView({ content }: { content?: FilmTranscript }) {
  const rows = (content?.scenes || []).filter((row) => typeof row.visual === "string");
  if (!rows.length) return null;
  return (
    <Box sx={{ mt: 3 }}>
      <Typography sx={{ ...typography.overline, color: color.muted, mb: 1 }}>Transcript</Typography>
      {content?.look ? <Typography sx={{ ...typography.body, color: color.muted, mb: 1.5 }}>{content.look}</Typography> : null}
      <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
        <Box sx={{ display: { xs: "none", md: "grid" }, gridTemplateColumns: "96px 1fr 1fr", gap: 2, px: 2, py: 1, bgcolor: color.wash }}>
          {["Timestamp", "Visual", "Voiceover / Audio"].map((h) => <Typography key={h} sx={{ ...typography.caption, color: color.muted, fontWeight: font.weight.semibold }}>{h}</Typography>)}
        </Box>
        {rows.map((row) => (
          <Box key={row.id} sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "96px 1fr 1fr" }, gap: { xs: 0.75, md: 2 }, px: 2, py: 1.5, borderTop: `1px solid ${color.hairline}` }}>
            <Typography sx={{ ...typography.caption, color: color.muted, fontVariantNumeric: "tabular-nums" }}>{clock(row.start)}–{clock(row.end)}</Typography>
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ ...typography.body }}>{row.visual}</Typography>
              {row.on_screen ? <Typography sx={{ ...typography.caption, color: color.muted, mt: 0.5 }}>On screen: {row.on_screen}</Typography> : null}
            </Box>
            <Box sx={{ minWidth: 0 }}>
              {(row.audio || []).map((line, i) => (
                <Typography key={i} sx={{ ...typography.body, mb: 0.5 }}>
                  {line.speaker !== "narrator" ? <Box component="span" sx={{ fontWeight: font.weight.semibold }}>{line.character || line.speaker}: </Box> : null}
                  {line.speaker !== "narrator" ? `“${line.text}”` : line.text}
                  {line.subtitle && line.language && line.language !== "en" ? <Box component="span" sx={{ color: color.muted }}> ({line.subtitle})</Box> : null}
                </Typography>
              ))}
              {(row.sfx || []).map((cue, i) => <Typography key={`s${i}`} sx={{ ...typography.caption, color: color.muted }}>({cue.note || cue.sound})</Typography>)}
            </Box>
          </Box>
        ))}
      </Box>
    </Box>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <PillButton size="small" variant="gray" startIcon={<ContentCopyRoundedIcon />} onClick={async () => { try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); } }}>
      {copied ? "Copied" : label}
    </PillButton>
  );
}

/** A LinkedIn-style post card. */
function PostView({ title, body }: { title: string; body: string }) {
  return (
    <Box sx={{ maxWidth: 560, mx: "auto", bgcolor: color.raised, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, boxShadow: shadow.rest, p: 2.5 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, mb: 2 }}>
        <Box aria-hidden sx={{ width: 40, height: 40, borderRadius: radii.round, bgcolor: color.brandFill, color: color.brandText, display: "grid", placeItems: "center", fontWeight: font.weight.semibold }}>{title.slice(0, 1).toUpperCase()}</Box>
        <Box sx={{ minWidth: 0 }}>
          <Typography sx={{ ...typography.subheading }}>Your company page</Typography>
          <Typography sx={{ ...typography.caption, color: color.muted }}>Post preview</Typography>
        </Box>
      </Box>
      <Typography sx={{ ...typography.body, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{body}</Typography>
    </Box>
  );
}

/** The designed one-pager (or two-pager / case study) at its real layout, scaled to the panel. */
function DocumentView({ campaign, format, assets, body }: { campaign: Campaign; format: string; assets: MarketingAsset[]; body: string }) {
  const html = assets.find((a) => a.mime === "text/html" && !a.local_deleted_at);
  const pdf = assets.find((a) => a.mime === "application/pdf");
  if (html) return <ScaledPage src={marketingApi.file(campaign.id, html.filename, true)} title={`${formatLabels[format] || format} for ${campaign.feature_snapshot.name}`} pages={DOCUMENT_PAGES[format] || 1} />;
  if (driveId(pdf)) return <DriveFrame id={driveId(pdf)} title={formatLabels[format] || format} ratio={PAGE.height / PAGE.width} />;
  return body ? <Box sx={{ bgcolor: color.raised, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: 3 }}><MarkdownBlock>{body}</MarkdownBlock></Box> : null;
}

function ScaledPage({ src, title, pages }: { src: string; title: string; pages: number }) {
  const frame = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setScale(Math.min(1, entry.contentRect.width / PAGE.width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return (
    <Box ref={frame} sx={{ width: "100%", maxWidth: PAGE.width, mx: "auto" }}>
      <Box sx={{ height: PAGE.height * pages * scale, overflow: "hidden", borderRadius: radii.md, border: `1px solid ${color.hairline}`, boxShadow: shadow.raised, bgcolor: "#fff" /* preview of a printed page */ }}>
        {/* The server sends it sandboxed with no scripts or outside requests; the frame is sandboxed too. */}
        <Box component="iframe" src={src} title={title} sandbox="" loading="lazy" sx={{ display: "block", width: PAGE.width, height: PAGE.height * pages, border: 0, transform: `scale(${scale})`, transformOrigin: "0 0", bgcolor: "#fff" }} />
      </Box>
    </Box>
  );
}

/** A Drive preview of an uploaded file (used when the server copy was cleaned up). */
function DriveFrame({ id, title, ratio }: { id: string; title: string; ratio: number }) {
  return (
    <Box sx={{ position: "relative", width: "100%", pt: `${ratio * 100}%`, borderRadius: radii.md, overflow: "hidden", border: `1px solid ${color.hairline}`, bgcolor: color.raised }}>
      <Box component="iframe" src={`https://drive.google.com/file/d/${encodeURIComponent(id)}/preview`} title={title} allow="autoplay; fullscreen" sx={{ position: "absolute", inset: 0, width: "100%", height: "100%", border: 0 }} />
    </Box>
  );
}

function VideoView({ campaign, assets }: { campaign: Campaign; assets: MarketingAsset[] }) {
  const videos = assets.filter((a) => a.mime === "video/mp4");
  if (!videos.length) return null;
  return (
    <Box sx={{ display: "grid", gap: 2, justifyItems: "center" }}>
      {videos.map((asset) => {
        const portrait = /portrait|short|9x16|vertical/i.test(asset.filename);
        if (asset.local_deleted_at) return driveId(asset) ? <Box key={asset.filename} sx={{ width: "100%", maxWidth: portrait ? 360 : 880 }}><DriveFrame id={driveId(asset)} title="Video" ratio={portrait ? 16 / 9 : 9 / 16} /></Box> : null;
        return (
          <Box key={asset.filename} component="video" controls playsInline preload="metadata" src={marketingApi.file(campaign.id, asset.filename, true)}
            sx={{ display: "block", width: "100%", maxWidth: portrait ? 360 : 880, aspectRatio: portrait ? "9 / 16" : "16 / 9", maxHeight: "70vh", objectFit: "contain", bgcolor: "#000" /* video letterbox */, borderRadius: radii.lg }} />
        );
      })}
    </Box>
  );
}

function ImagesView({ campaign, format, assets }: { campaign: Campaign; format: string; assets: MarketingAsset[] }) {
  const images = assets.filter((a) => a.mime === "image/png");
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: format === "feature_image" ? "1fr" : { xs: "1fr", sm: "1fr 1fr" }, gap: 2 }}>
      {images.map((a, i) => (a.local_deleted_at
        ? (driveId(a) ? <DriveFrame key={a.filename} id={driveId(a)} title={`Image ${i + 1}`} ratio={1.25} /> : null)
        : <Box key={a.filename} component="img" alt={`${formatLabels[format] || format} ${i + 1} for ${campaign.feature_snapshot.name}`} src={marketingApi.file(campaign.id, a.filename, true)} sx={{ width: "100%", height: "auto", borderRadius: radii.md, border: `1px solid ${color.hairline}` }} />))}
    </Box>
  );
}

type ReleaseNoteContent = { title?: string; dek?: string; cta?: string; sections?: { heading?: string; items?: { lead?: string; text?: string }[] }[] };

/** The release notes Google Doc, embedded; the note's text when the Doc is not reachable. */
function ReleaseNotesView({ asset, content }: { asset?: MarketingAsset; content?: ReleaseNoteContent }) {
  const id = driveId(asset);
  if (id) {
    return (
      <Box>
        <Box sx={{ height: "75vh", minHeight: 480, borderRadius: radii.md, overflow: "hidden", border: `1px solid ${color.hairline}`, boxShadow: shadow.raised, bgcolor: "#fff" /* Google Docs page */ }}>
          <Box component="iframe" src={`https://docs.google.com/document/d/${encodeURIComponent(id)}/preview`} title="Release notes Google Doc" sx={{ display: "block", width: "100%", height: "100%", border: 0 }} />
        </Box>
        <Typography sx={{ ...typography.caption, color: color.muted, mt: 1 }}>Shown from Google Docs. If it asks you to sign in, use Open in Google Docs.</Typography>
      </Box>
    );
  }
  if (!content?.title && !content?.sections?.length) return null;
  return (
    <Box sx={{ bgcolor: color.raised, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: { xs: 2.5, md: 4 } }}>
      <Typography sx={{ ...typography.title }}>{content.title}</Typography>
      {content.dek ? <Typography sx={{ ...typography.bodyLg, color: color.muted, mt: 1 }}>{content.dek}</Typography> : null}
      {(content.sections || []).map((section, i) => (
        <Box key={i} sx={{ mt: 3 }}>
          <Typography sx={{ ...typography.heading, mb: 1 }}>{section.heading}</Typography>
          <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.75 }}>
            {(section.items || []).map((item, j) => <Typography key={j} component="li" sx={typography.body}>{item.lead ? <b>{item.lead}: </b> : null}{item.text}</Typography>)}
          </Box>
        </Box>
      ))}
      {content.cta ? <Typography sx={{ ...typography.body, mt: 3, color: color.muted }}>{content.cta.replace("__CTA__", "")}</Typography> : null}
    </Box>
  );
}

/** A failed run's reason, shown inline in the Runs list. */
export function RunError({ text }: { text: string }) {
  return (
    <Box sx={{ display: "flex", alignItems: "flex-start", gap: 0.75, color: color.danger, ...typography.caption, mt: 0.5 }}>
      <ErrorOutlineRoundedIcon sx={{ fontSize: 15, mt: "1px" }} />
      <Box component="span" sx={{ overflowWrap: "anywhere" }}>{text}</Box>
    </Box>
  );
}
