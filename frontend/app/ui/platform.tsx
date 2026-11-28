"use client";

import AccountTreeOutlinedIcon from "@mui/icons-material/AccountTreeOutlined";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import BoltOutlinedIcon from "@mui/icons-material/BoltOutlined";
import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import ChatBubbleOutlineRoundedIcon from "@mui/icons-material/ChatBubbleOutlineRounded";
import CodeOutlinedIcon from "@mui/icons-material/CodeOutlined";
import ConfirmationNumberOutlinedIcon from "@mui/icons-material/ConfirmationNumberOutlined";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import ExploreOutlinedIcon from "@mui/icons-material/ExploreOutlined";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import MapOutlinedIcon from "@mui/icons-material/MapOutlined";
import MenuBookOutlinedIcon from "@mui/icons-material/MenuBookOutlined";
import MovieCreationOutlinedIcon from "@mui/icons-material/MovieCreationOutlined";
import NewReleasesOutlinedIcon from "@mui/icons-material/NewReleasesOutlined";
import NotesOutlinedIcon from "@mui/icons-material/NotesOutlined";
import RadarOutlinedIcon from "@mui/icons-material/RadarOutlined";
import SummarizeOutlinedIcon from "@mui/icons-material/SummarizeOutlined";
import SyncRoundedIcon from "@mui/icons-material/SyncRounded";
import VideoCameraFrontOutlinedIcon from "@mui/icons-material/VideoCameraFrontOutlined";
import ViewQuiltOutlinedIcon from "@mui/icons-material/ViewQuiltOutlined";
import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";
import type { ElementType, ReactNode } from "react";
import { categoryAccent, color, font, radii, typography } from "@/app/ui/tokens";
import type { Pipeline } from "@/lib/platform";

export const PIPELINE_ICONS: Record<string, ElementType> = {
  sync: SyncRoundedIcon,
  jira: ConfirmationNumberOutlinedIcon,
  chat: ChatBubbleOutlineRoundedIcon,
  briefing: SummarizeOutlinedIcon,
  roadmap: MapOutlinedIcon,
  code: CodeOutlinedIcon,
  release: NewReleasesOutlinedIcon,
  doc: DescriptionOutlinedIcon,
  prototype: ViewQuiltOutlinedIcon,
  copilot: AutoAwesomeOutlinedIcon,
  discover: ExploreOutlinedIcon,
  campaign: CampaignOutlinedIcon,
  film: MovieCreationOutlinedIcon,
  avatar: VideoCameraFrontOutlinedIcon,
  artifact: Inventory2OutlinedIcon,
  radar: RadarOutlinedIcon,
  notes: NotesOutlinedIcon,
  library: MenuBookOutlinedIcon,
  bolt: BoltOutlinedIcon,
  pipeline: AccountTreeOutlinedIcon,
};

export const REQUIREMENT_LABELS: Record<string, string> = {
  jira: "Jira",
  cliq: "Zoho Cliq",
  llm: "AI models",
  repository: "a repository",
  google: "Google Drive",
  smtp: "Email",
  heygen: "HeyGen",
  cartesia: "Cartesia",
  elevenlabs: "ElevenLabs",
  bitbucket: "Bitbucket",
  github: "GitHub",
  gitlab: "GitLab",
  hubspot: "HubSpot",
  fireflies: "Fireflies",
  google_calendar: "Google Calendar",
};

export function requirementLabel(id: string) {
  // A provider without a label still reads as words ("some_tool" → "Some tool"), never as a raw id.
  return REQUIREMENT_LABELS[id] || (id.charAt(0).toUpperCase() + id.slice(1)).replace(/_/g, " ");
}

/** Where to fix a missing requirement. */
export function requirementHref(id: string) {
  return id === "repository" ? "/settings/repositories" : `/settings/connections?provider=${encodeURIComponent(id)}`;
}

export function PipelineIcon({ icon, category, size = 36 }: { icon: string; category: string; size?: number }) {
  const Icon = PIPELINE_ICONS[icon] || BoltOutlinedIcon;
  const tone = categoryAccent(category);
  return (
    <Box
      aria-hidden
      sx={{
        width: size,
        height: size,
        borderRadius: `${Math.round(size * 0.25)}px`,
        display: "grid",
        placeItems: "center",
        flexShrink: 0,
        bgcolor: tone.fill,
        color: tone.main,
      }}
    >
      <Icon sx={{ fontSize: Math.round(size * 0.5) }} />
    </Box>
  );
}

/** Backend timestamps are naive UTC. */
export function parseUtc(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const text = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  const date = new Date(text);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function relativeTime(iso: string | null | undefined, now = Date.now()): string {
  const date = parseUtc(iso);
  if (!date) return "";
  const diff = Math.round((date.getTime() - now) / 1000);
  const abs = Math.abs(diff);
  const future = diff > 0;
  const fmt = (value: number, unit: string) => (future ? `in ${value}${unit}` : `${value}${unit} ago`);
  if (abs < 45) return future ? "in a moment" : "just now";
  if (abs < 3600) return fmt(Math.round(abs / 60), "m");
  if (abs < 86400) return fmt(Math.round(abs / 3600), "h");
  if (abs < 86400 * 7) return fmt(Math.round(abs / 86400), "d");
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function absoluteTime(iso: string | null | undefined): string {
  const date = parseUtc(iso);
  return date ? date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "";
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${seconds % 60}s`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

export type Tone = { label: string; color: string; fill: string; live?: boolean };

/** A finished run whose result lists warnings (for example discovery windows left for the next run). */
export function runWarned(run: { status: string; result?: Record<string, unknown> | null }): boolean {
  const warnings = run.result?.warnings;
  return run.status === "completed" && Array.isArray(warnings) && warnings.length > 0;
}

export function runTone(status: string, category = "product", warned = false): Tone {
  const accent = categoryAccent(category);
  if (status === "completed" && warned) return { label: "Completed with warnings", color: color.warning, fill: color.warningFill };
  switch (status) {
    case "queued":
      return { label: "Queued", color: color.muted, fill: color.hoverFill, live: true };
    case "running":
      return { label: "Running", color: accent.main, fill: accent.fill, live: true };
    case "completed":
      return { label: "Completed", color: color.success, fill: color.successFill };
    case "failed":
      return { label: "Failed", color: color.danger, fill: color.dangerFill };
    case "cancelled":
      return { label: "Cancelled", color: color.muted, fill: color.hoverFill };
    default:
      return { label: status ? status[0].toUpperCase() + status.slice(1) : "Unknown", color: color.muted, fill: color.hoverFill };
  }
}

export function pipelineTone(pipeline: Pick<Pipeline, "status" | "enabled" | "readiness" | "category" | "runnable">): Tone {
  if (!pipeline.enabled) return { label: "Off", color: color.muted, fill: color.hoverFill };
  if (pipeline.status === "needs_connection") {
    const first = pipeline.readiness.missing[0];
    return { label: first ? `Needs ${requirementLabel(first)}` : "Needs setup", color: color.warning, fill: color.warningFill };
  }
  if (pipeline.status === "connection_error") return { label: "Connection error", color: color.danger, fill: color.dangerFill };
  if (pipeline.status === "running" || pipeline.status === "queued") return runTone(pipeline.status, pipeline.category);
  return { label: pipeline.runnable ? "Ready" : "Interactive", color: color.success, fill: color.successFill };
}

export function ToneChip({ tone, size = "md", title }: { tone: Tone; size?: "sm" | "md"; title?: string }) {
  // Never wider than its space: a long label ("Completed with warnings") ends in "…" and shows in full on hover.
  const chip = (
    <Box
      component="span"
      title={title ? undefined : tone.label}
      sx={{
        maxWidth: "100%",
        minWidth: 0,
        display: "inline-flex",
        alignItems: "center",
        gap: 0.75,
        px: size === "sm" ? 0.75 : 1,
        minHeight: size === "sm" ? 20 : 22,
        borderRadius: radii.sm,
        bgcolor: tone.fill,
        color: tone.color,
        fontSize: font.size.label,
        fontWeight: font.weight.medium,
        whiteSpace: "nowrap",
        lineHeight: 1.4,
      }}
    >
      <Box component="span" className={tone.live ? "live-dot" : undefined} sx={{ width: 6, height: 6, borderRadius: radii.round, bgcolor: "currentColor", flexShrink: 0 }} />
      <Box component="span" sx={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{tone.label}</Box>
    </Box>
  );
  return title ? <Tooltip title={title}>{chip}</Tooltip> : chip;
}

/** A key number with its label and an optional hint. `accent` marks the tile's category. */
export function StatTile({ label, value, hint, accent, children }: { label: string; value: ReactNode; hint?: ReactNode; accent?: string; children?: ReactNode }) {
  return (
    <Box sx={{ position: "relative", p: 2.25, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, bgcolor: color.raised, overflow: "hidden", minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, ...typography.label, color: color.muted }}>
        {accent ? <Box aria-hidden component="span" sx={{ width: 6, height: 6, borderRadius: radii.round, bgcolor: accent }} /> : null}
        {label}
      </Box>
      <Box sx={{ mt: 1, ...typography.metric, color: color.text }}>{value}</Box>
      {hint ? <Box sx={{ mt: 0.75, ...typography.caption, color: color.muted, minHeight: 18 }}>{hint}</Box> : null}
      {children}
    </Box>
  );
}

export const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

export function clockLabel(hour: number, minute: number) {
  return new Date(2000, 0, 1, hour, minute).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

/** Plain-English reading of the 5-field cron shapes the schedule editor writes; anything else is shown as-is. */
export function describeSchedule(expr: string): string {
  const parts = expr.trim().split(/\s+/);
  if (!expr.trim()) return "No schedule";
  if (parts.length !== 5) return expr;
  const [m, h, dom, mon, dow] = parts;
  const num = (value: string) => (/^\d+$/.test(value) ? Number(value) : null);
  const minute = num(m);
  const hour = num(h);
  if (dom !== "*" || mon !== "*") return expr;
  if (minute !== null && hour !== null) {
    const at = clockLabel(hour, minute);
    if (dow === "*") return `Every day at ${at}`;
    if (dow === "1-5") return `Weekdays at ${at}`;
    if (dow === "0,6" || dow === "6,0") return `Weekends at ${at}`;
    const day = num(dow);
    if (day !== null && day <= 7) return `Every ${WEEKDAYS[day % 7]} at ${at}`;
    if (/^[0-7](,[0-7])+$/.test(dow)) return `${dow.split(",").map((d) => WEEKDAYS[Number(d) % 7].slice(0, 3)).join(", ")} at ${at}`;
  }
  if (dow !== "*") return expr;
  if (minute !== null && h === "*") return minute === 0 ? "Every hour" : `Every hour at :${String(minute).padStart(2, "0")}`;
  const everyHours = /^\*\/(\d+)$/.exec(h);
  if (minute !== null && everyHours) return `Every ${everyHours[1]} hours`;
  const everyMinutes = /^\*\/(\d+)$/.exec(m);
  if (everyMinutes && h === "*") return `Every ${everyMinutes[1]} minutes`;
  return expr;
}

/** Step names written by refresh pipelines, in the order they run. */
export const STEP_LABELS: Record<string, string> = {
  repositories: "Repositories",
  jira: "Jira",
  cliq: "Cliq",
  roadmap: "Roadmap",
  codebase: "Codebase",
  branches: "Branches",
  releases: "Releases",
  competitors: "Market watch",
  competitive: "Market watch",   // Market watch's own run
  marketing: "Feature discovery",
  sheet: "Google Sheet",
  briefing: "Briefing",
  fetch: "Fetch",
  index: "Index",
  "source-index": "Source index",
  detect: "Detect",
  // Jobs that Sync everything starts as their own runs.
  "sales-sync": "Sales sync",
  "storage-cleanup": "Storage cleanup",
  // Sales sync's own steps.
  hubspot: "HubSpot",
  fireflies: "Fireflies",
  calendar: "Google Calendar",
  // Storage cleanup's own steps: the server copies of each kind of file.
  campaigns: "Campaign files",
  artifacts: "Artifact files",
  release_notes: "Release note files",
};

export function stepTone(step: { status?: string; ok?: boolean } | undefined): Tone {
  if (!step) return { label: "Pending", color: color.muted, fill: color.hoverFill };
  if (step.status === "running") return { label: "Running", color: color.text, fill: color.hoverFill, live: true };
  if (step.ok === false || step.status === "failed") return { label: "Failed", color: color.danger, fill: color.dangerFill };
  if (step.status === "skipped") return { label: "Skipped", color: color.muted, fill: color.hoverFill };
  if (step.ok || step.status === "completed" || step.status === "ok") return { label: "Done", color: color.success, fill: color.successFill };
  return { label: step.status || "Pending", color: color.muted, fill: color.hoverFill };
}
