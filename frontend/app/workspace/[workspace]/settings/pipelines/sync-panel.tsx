"use client";

/**
 * Settings → Pipelines → Sync (AC-4626, docs/sync-pipeline.md), in two parts:
 *
 * - Daily schedule: every sync job, one row each in Loop's order, with its own setting (off, manual only, every hour,
 *   every day, weekdays, once a week; a job that Loop starts once a day by itself, such as Storage cleanup, is only off
 *   or on), its last and next sync and Sync now. This is what runs by itself. A job that starts before or with Code
 *   and branches gets a hint (lib/sync-jobs.ts orderHints); nothing is blocked.
 * - Sync everything (pipeline `daily-sync`): the jobs its button runs, one after the other in Loop's fixed order
 *   (people never reorder them). "In Sync everything" only decides if the button runs a job; the job's daily schedule
 *   does not change. Remove takes a job out of the list (nothing is deleted); Add pipeline puts one in. Each change
 *   saves at once (PUT or DELETE /api/pipelines/daily-sync/jobs/{id}). A job that is Off never runs, not even here.
 */
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowForwardRoundedIcon from "@mui/icons-material/ArrowForwardRounded";
import LinkRoundedIcon from "@mui/icons-material/LinkRounded";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import WarningAmberRoundedIcon from "@mui/icons-material/WarningAmberRounded";
import Box from "@mui/material/Box";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useId, useState } from "react";
import { visuallyHidden } from "@mui/utils";
import { useWorkspace } from "@/app/workspace";
import { usePlatform } from "@/app/platform-state";
import { EmptyState, PillButton, RemoveButton, StatusChip, useToast } from "@/app/ui";
import { PipelineIcon, ToneChip, WEEKDAYS, describeSchedule, pipelineTone, relativeTime, requirementHref, requirementLabel, runTone } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { useWsHref } from "@/lib/paths";
import { platform, type Pipeline } from "@/lib/platform";
import { SYNC_EVERYTHING, addablePipelines, canChangeSyncJobs, noJobIncluded, orderHints, schedulePipelines, syncRows, type SyncRow } from "@/lib/sync-jobs";
import { build, parse, type Draft } from "./pipeline-config";
import { useRunParam } from "./run-view";

type Frequency = "off" | "manual" | "auto" | "hourly" | "daily" | "weekdays" | "weekly" | "custom";

const FREQUENCIES: { id: Frequency; label: string }[] = [
  { id: "off", label: "Off" },
  { id: "manual", label: "Manual only" },
  { id: "hourly", label: "Every hour" },
  { id: "daily", label: "Every day" },
  { id: "weekdays", label: "Weekdays" },
  { id: "weekly", label: "Once a week" },
];

/** A job that Loop starts once a day by itself (`auto_daily`): it is on or off, never on a schedule. */
const AUTO_FREQUENCIES: { id: Frequency; label: string }[] = [
  { id: "off", label: "Off" },
  { id: "auto", label: "Every day (automatic)" },
];

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** A setting this person cannot change (or one that is saving) stays readable: muted text, never faded. */
const readableWhenDisabled = {
  "& .MuiInputLabel-root.Mui-disabled, & .MuiInputBase-input.Mui-disabled, & .MuiSelect-select.Mui-disabled": { color: color.muted, WebkitTextFillColor: color.muted },
};

function frequencyOf(pipeline: Pipeline): Frequency {
  if (!pipeline.enabled) return "off";
  // A saved schedule still fires, also for a job Loop starts once a day by itself: show it, so it can be cleared.
  if (pipeline.schedule_enabled && pipeline.schedule) return pipeline.auto_daily ? "custom" : parse(pipeline.schedule).mode;
  return pipeline.auto_daily ? "auto" : "manual";
}

/** What still runs a job after it leaves Sync everything (the Remove message). */
function afterRemoval(frequency: Frequency): string {
  if (frequency === "off") return "It is off, so it does not run.";
  if (frequency === "manual") return "It now runs only when started.";
  if (frequency === "auto") return "It still runs once a day on its own.";
  return "Its daily schedule does not change.";
}

/** Move keyboard focus to an element the next render shows (a row that moved, or the list). */
function focusSoon(...ids: string[]) {
  window.setTimeout(() => {
    for (const id of ids) {
      const element = document.getElementById(id);
      if (element) {
        element.focus();
        return;
      }
    }
  }, 0);
}

const JOBS_LIST = "sync-everything-jobs";
const jobLink = (id: string) => `sync-job-${id}`;

function scheduleLine(pipeline: Pipeline, frequency: Frequency, timezone: string): string {
  if (frequency === "off") return "Off: never runs, not even in Sync everything";
  if (frequency === "auto") return "Runs once a day on its own";
  if (frequency === "manual") return "Runs only when started";
  return pipeline.next_run_at ? `Next ${relativeTime(pipeline.next_run_at)} · ${timezone}` : describeSchedule(pipeline.schedule);
}

function SyncNow({ pipeline, label = "Sync now" }: { pipeline: Pipeline; label?: string }) {
  const { runPipeline } = usePlatform();
  const canRun = useWorkspace().allows("pipelines.run");
  const [starting, setStarting] = useState(false);
  const missing = pipeline.readiness.missing[0];
  const busy = pipeline.status === "running" || pipeline.status === "queued";
  if (missing) {
    return (
      <PillButton size="small" variant="gray" href={requirementHref(missing)} startIcon={<LinkRoundedIcon />}>
        Connect {requirementLabel(missing)}
      </PillButton>
    );
  }
  if (!canRun || !pipeline.enabled) return null;
  return (
    <PillButton
      size="small"
      variant="gray"
      startIcon={<PlayArrowRoundedIcon />}
      disabled={starting || busy}
      onClick={async () => {
        setStarting(true);
        await runPipeline(pipeline.id);
        setStarting(false);
      }}
    >
      {busy ? "Syncing…" : starting ? "Starting…" : label}
    </PillButton>
  );
}

/** One job's daily schedule: what runs by itself, when, its last and next sync, Sync now and an order hint. */
function ScheduleRow({ pipeline, first, canEdit, timezone, hint }: { pipeline: Pipeline; first: boolean; canEdit: boolean; timezone: string; hint?: string }) {
  const { reloadPipelines } = usePlatform();
  const toast = useToast();
  const toHref = useWsHref();
  const [saving, setSaving] = useState(false);
  const frequency = frequencyOf(pipeline);
  const draft = parse(pipeline.schedule || pipeline.default_schedule || "0 8 * * *");
  const last = pipeline.last_run;

  async function save(patch: { enabled?: boolean; schedule?: string; schedule_enabled?: boolean }) {
    setSaving(true);
    try {
      await platform.updatePipeline(pipeline.id, patch);
      await reloadPipelines();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  function choose(next: Frequency) {
    if (next === "off") return save({ enabled: false, schedule_enabled: false });
    if (next === "manual" || next === "auto") return save({ enabled: true, schedule_enabled: false });
    if (next === "custom") return undefined;
    const base: Draft = { ...draft, mode: next, cron: draft.cron };
    return save({ enabled: true, schedule: build(base), schedule_enabled: true });
  }

  function retime(patch: Partial<Draft>) {
    const next = { ...draft, ...patch };
    return save({ schedule: build(next), schedule_enabled: true });
  }

  const timed = frequency === "daily" || frequency === "weekdays" || frequency === "weekly";
  const choices = pipeline.auto_daily ? AUTO_FREQUENCIES : FREQUENCIES;
  return (
    <Box
      component="li"
      sx={{
        display: "grid",
        gridTemplateColumns: "auto minmax(0,1fr)",
        gridTemplateAreas: '"lead name" "own own"',
        columnGap: 1.25,
        rowGap: 1.25,
        alignItems: "center",
        px: { xs: 1.5, md: 2 },
        py: 1.75,
        borderTop: first ? "none" : `1px solid ${color.hairline}`,
      }}
    >
      <Box sx={{ gridArea: "lead", alignSelf: "start" }}>
        <PipelineIcon icon={pipeline.icon} category={pipeline.category} size={36} />
      </Box>

      <Box sx={{ gridArea: "name", minWidth: 0 }}>
        <Typography component={NextLink} href={toHref(`/settings/pipelines/${pipeline.id}`)} sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, textDecoration: "none", overflowWrap: "anywhere", "&:hover": { textDecoration: "underline" } }}>
          {pipeline.name}
        </Typography>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.45 }}>{pipeline.description}</Typography>
        {hint ? (
          <Box role="note" sx={{ mt: 0.75, display: "flex", gap: 0.75, alignItems: "flex-start", px: 1, py: 0.75, borderRadius: radii.md, bgcolor: color.warningFill, border: `1px solid ${color.warningLine}` }}>
            <WarningAmberRoundedIcon aria-hidden sx={{ fontSize: 16, mt: "1px", color: color.warning }} />
            <Typography sx={{ fontSize: font.size.caption, color: color.text, lineHeight: 1.45 }}>{hint}</Typography>
          </Box>
        ) : null}
      </Box>

      <Box sx={{ gridArea: "own", minWidth: 0, display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: 2, rowGap: 1.25 }}>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", minWidth: 0 }}>
          <TextField
            select
            size="small"
            label="Runs"
            value={frequency}
            onChange={(event) => void choose(event.target.value as Frequency)}
            disabled={!canEdit || saving}
            sx={{ minWidth: 150, ...readableWhenDisabled }}
          >
            {choices.map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
            {frequency === "custom" ? <MenuItem value="custom">Custom ({describeSchedule(pipeline.schedule)})</MenuItem> : null}
          </TextField>
          {frequency === "weekly" ? (
            <TextField select size="small" label="Day" value={draft.day} onChange={(event) => void retime({ day: Number(event.target.value) })} disabled={!canEdit || saving} sx={{ minWidth: 130, ...readableWhenDisabled }}>
              {WEEKDAYS.map((day, index) => <MenuItem key={day} value={index}>{day}</MenuItem>)}
            </TextField>
          ) : null}
          {timed ? (
            <TextField
              size="small"
              type="time"
              label="At"
              defaultValue={draft.time}
              key={`${pipeline.id}-${draft.time}`}
              onBlur={(event) => event.target.value && event.target.value !== draft.time && void retime({ time: event.target.value })}
              disabled={!canEdit || saving}
              sx={{ width: 120, ...readableWhenDisabled }}
              slotProps={{ inputLabel: { shrink: true } }}
            />
          ) : null}
          {frequency === "custom" ? (
            <PillButton size="small" variant="text" href={`/settings/pipelines/${pipeline.id}`} endIcon={<ArrowForwardRoundedIcon />}>Edit</PillButton>
          ) : null}
        </Box>

        <Box sx={{ flex: "1 1 150px", minWidth: 0 }}>
          <Box sx={{ display: "flex", gap: 0.75, alignItems: "center", flexWrap: "wrap" }}>
            {last ? <ToneChip tone={runTone(last.status, pipeline.category)} size="sm" /> : null}
            <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
              {last ? `Last ${relativeTime(last.created_at)}` : "Never synced"}
            </Typography>
          </Box>
          <Typography sx={{ mt: 0.25, fontSize: font.size.caption, color: color.muted }}>{scheduleLine(pipeline, frequency, timezone)}</Typography>
        </Box>

        <Box sx={{ ml: "auto" }}>
          <SyncNow pipeline={pipeline} />
        </Box>
      </Box>
    </Box>
  );
}

/** One job in Sync everything's list: its place in the run order, "In Sync everything" and Remove. */
function MemberRow({ row, position, next, canChange }: { row: SyncRow; position: number; next?: string; canChange: boolean }) {
  const { pipeline } = row;
  const { reloadPipelines } = usePlatform();
  const toast = useToast();
  const [saving, setSaving] = useState(false);
  // The switch shows the new value while it saves; the list from the server replaces it after the reload.
  const [pending, setPending] = useState<boolean | null>(null);
  const included = pending ?? row.included;
  const off = !pipeline.enabled;

  async function include(nextValue: boolean) {
    if (saving) return; // one change at a time; the switch stays focusable while it saves
    setPending(nextValue);
    setSaving(true);
    try {
      await platform.setSyncJob(pipeline.id, nextValue);
      await reloadPipelines();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setPending(null);
      setSaving(false);
    }
  }

  // Undo puts the job back as it was, in or out of the run. The row is gone by then, so it uses no row state.
  async function putBack(wasIncluded: boolean) {
    try {
      await platform.setSyncJob(pipeline.id, wasIncluded);
      await reloadPipelines();
      focusSoon(jobLink(pipeline.id));
      toast(`${pipeline.name} is back in Sync everything`, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }

  async function remove() {
    const wasIncluded = row.included;
    const nextFocus = next ? jobLink(next) : null;
    setSaving(true);
    try {
      await platform.removeSyncJob(pipeline.id);
      await reloadPipelines();
      focusSoon(nextFocus ?? "", JOBS_LIST);
      toast(`${pipeline.name} removed from Sync everything. ${afterRemoval(frequencyOf(pipeline))}`, {
        tone: "success",
        action: { label: "Undo", onClick: () => void putBack(wasIncluded) },
      });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  const hint = off ? "This job is off. Turn it on in its daily schedule to run it in Sync everything."
    : "On: Sync everything runs this job. Off: Sync everything skips it. Its daily schedule does not change.";
  return (
    <Box
      component="li"
      sx={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        columnGap: 1.25,
        rowGap: 0.75,
        px: { xs: 1.5, md: 2 },
        py: 1.25,
        borderTop: position > 1 ? `1px solid ${color.hairline}` : "none",
      }}
    >
      <Typography aria-hidden sx={{ width: 20, textAlign: "right", fontSize: font.size.label, fontWeight: font.weight.medium, color: color.muted, fontVariantNumeric: "tabular-nums" }}>
        {position}
      </Typography>
      <PipelineIcon icon={pipeline.icon} category={pipeline.category} size={28} />
      <Box sx={{ flex: "1 1 160px", minWidth: 0, display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography id={jobLink(pipeline.id)} tabIndex={-1} sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, overflowWrap: "anywhere", outline: "none" }}>
          {pipeline.name}
        </Typography>
        {included ? null : <StatusChip label="Skipped by Sync everything" dot />}
        {off ? <StatusChip label="Off" dot /> : null}
      </Box>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, ml: "auto" }}>
        <Box component="span" id={`included-hint-${pipeline.id}`} sx={visuallyHidden}>{hint}</Box>
        <Tooltip title={hint}>
          <FormControlLabel
            labelPlacement="start"
            label="In Sync everything"
            disabled={!canChange || off}
            control={<Switch checked={included} onChange={(event) => void include(event.target.checked)}
              slotProps={{ input: { "aria-label": `In Sync everything: ${pipeline.name}`, "aria-describedby": `included-hint-${pipeline.id}`, "aria-busy": saving } }} />}
            sx={{ m: 0, "& .MuiFormControlLabel-label": { fontSize: font.size.caption, fontWeight: font.weight.medium, color: color.text }, "& .MuiFormControlLabel-label.Mui-disabled": { color: color.muted } }}
          />
        </Tooltip>
        {canChange ? (
          // 36px, the touch target size of the design system.
          <Box sx={{ display: "inline-flex", "& .MuiIconButton-root": { width: 36, height: 36 } }}>
            <RemoveButton title={`Remove ${pipeline.name} from Sync everything`} onClick={() => void remove()} disabled={saving} />
          </Box>
        ) : null}
      </Box>
    </Box>
  );
}

/** Where a job that can join stands now: its section, and why it would not run (off, needs a connection). */
function joinHint(pipeline: Pipeline): string {
  const tone = pipelineTone(pipeline);
  return [pipeline.category_label, tone.label === "Ready" ? "" : tone.label].filter(Boolean).join(" · ");
}

/** "Add pipeline": a menu of the jobs that can join. The server puts the job in its place in Loop's order. */
function AddJob({ choices }: { choices: Pipeline[] }) {
  const { reloadPipelines } = usePlatform();
  const toast = useToast();
  const menuId = useId();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const [adding, setAdding] = useState(false);
  const open = Boolean(anchor);

  async function add(pipeline: Pipeline) {
    setAnchor(null);
    if (adding) return;
    setAdding(true);
    try {
      await platform.setSyncJob(pipeline.id, true);
      await reloadPipelines();
      focusSoon(jobLink(pipeline.id), JOBS_LIST);
      toast(`${pipeline.name} added to Sync everything`, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setAdding(false);
    }
  }

  return (
    <>
      <PillButton
        size="small"
        variant="gray"
        startIcon={<AddRoundedIcon />}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-disabled={adding || undefined}
        onClick={(event) => { if (!adding) setAnchor(event.currentTarget); }}
      >
        {adding ? "Adding…" : "Add pipeline"}
      </PillButton>
      <Menu
        id={menuId}
        anchorEl={anchor}
        open={open}
        onClose={() => setAnchor(null)}
        slotProps={{
          paper: { sx: { borderRadius: radii.lg, minWidth: 260, maxWidth: "calc(100vw - 32px)" } },
          list: { "aria-label": "Pipelines that can join Sync everything" },
        }}
      >
        {choices.map((pipeline) => (
          <MenuItem key={pipeline.id} onClick={() => void add(pipeline)} sx={{ whiteSpace: "normal", py: 1 }}>
            <ListItemIcon>
              <PipelineIcon icon={pipeline.icon} category={pipeline.category} size={28} />
            </ListItemIcon>
            <ListItemText
              primary={pipeline.name}
              secondary={joinHint(pipeline)}
              slotProps={{ primary: { sx: { fontSize: font.size.body, fontWeight: font.weight.medium } }, secondary: { sx: { fontSize: font.size.label, color: color.muted } } }}
              sx={{ m: 0, minWidth: 0 }}
            />
          </MenuItem>
        ))}
      </Menu>
    </>
  );
}

export function SyncPanel() {
  const { pipelines, byId } = usePlatform();
  const [, openRun] = useRunParam();
  const toHref = useWsHref();
  if (!pipelines) return null;
  const everything = byId[SYNC_EVERYTHING];
  const scheduled = schedulePipelines(pipelines);
  const hints = orderHints(scheduled);
  const rows = syncRows(pipelines);
  const choices = addablePipelines(pipelines);
  const canChange = canChangeSyncJobs(pipelines);
  const last = everything?.last_run;
  const running = everything?.status === "running" || everything?.status === "queued";
  const sales = Boolean(byId["sales-sync"]);
  const caption = { mt: 0.75, fontSize: font.size.caption, color: color.muted, lineHeight: 1.5 } as const;
  const part = { fontSize: font.size.bodyLg, fontWeight: font.weight.semibold } as const;
  const list = { listStyle: "none", m: 0, p: 0, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, bgcolor: color.raised } as const;
  const addAction = canChange && choices.length ? <AddJob choices={choices} /> : undefined;

  return (
    <Box component="section" aria-label="Sync" sx={{ mb: 4, p: { xs: 2, md: 2.5 }, borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.nav }}>
      <Typography component="h2" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold, letterSpacing: "-0.02em" }}>Sync</Typography>
      <Typography sx={{ mt: 0.5, fontSize: font.size.body, color: color.muted, lineHeight: 1.55, maxWidth: 760 }}>
        Each job runs by itself at its daily time. Sync everything runs the jobs in its list one after the other, only when you click it.
      </Typography>

      {scheduled.length ? (
        <Box component="section" aria-labelledby="sync-daily-schedule" sx={{ mt: 2.5 }}>
          <Typography id="sync-daily-schedule" component="h3" sx={part}>Daily schedule</Typography>
          <Typography sx={{ ...caption, mt: 0.25, maxWidth: 760 }}>
            When each job runs by itself. Give Code and branches the earliest time: release notes and discovery read the code it brings in. Set a job to Off to stop it completely.
          </Typography>
          <Box component="ul" aria-label="Daily schedule of the sync jobs" sx={{ ...list, mt: 1.25 }}>
            {scheduled.map((pipeline, index) => (
              <ScheduleRow key={pipeline.id} pipeline={pipeline} first={index === 0} canEdit={pipelines.can_edit} timezone={pipelines.timezone} hint={hints[pipeline.id]} />
            ))}
          </Box>
        </Box>
      ) : null}

      <Box component="section" aria-labelledby="sync-everything" sx={{ mt: 3 }}>
        <Box sx={{ display: "flex", gap: 2, alignItems: "flex-start", flexWrap: "wrap" }}>
          <Box sx={{ minWidth: 0, flex: "1 1 320px" }}>
            <Typography id="sync-everything" component="h3" sx={part}>Sync everything</Typography>
            <Typography sx={{ ...caption, mt: 0.25, maxWidth: 760 }}>
              Runs the jobs in this list now, one after the other, in a fixed order: code first, then release notes, discovery and the Sheet, then market watch{sales ? ", Sales sync" : ""} and Storage cleanup. One failed job never stops the others.{" "}
              {sales ? "Sales sync and Storage cleanup start as their own runs." : "Storage cleanup starts as its own run."} This list does not change the daily schedule.
            </Typography>
            {last ? (
              <Typography sx={caption}>
                Sync everything last ran {relativeTime(last.created_at)} ({runTone(last.status).label.toLowerCase()}) ·{" "}
                <Link component="button" type="button" onClick={() => openRun(last.id)} sx={{ fontSize: "inherit", verticalAlign: "baseline" }}>
                  View run
                </Link>
              </Typography>
            ) : null}
            {running ? <Typography sx={caption}>Changes apply to the next run.</Typography> : null}
            {everything && !everything.enabled ? (
              <Typography sx={caption}>
                Sync everything is off: Run now is refused. Update now in the top bar still runs it.{" "}
                <Link component={NextLink} href={toHref(`/settings/pipelines/${SYNC_EVERYTHING}`)} sx={{ fontSize: "inherit" }}>
                  Open Sync everything
                </Link>
              </Typography>
            ) : null}
            {noJobIncluded(rows) ? <Typography sx={caption}>No job is in the run. Sync everything does nothing until you switch one on.</Typography> : null}
          </Box>
          {everything && rows.length ? <SyncNow pipeline={everything} label="Sync everything now" /> : null}
        </Box>

        {rows.length ? (
          <Box component="ol" id={JOBS_LIST} tabIndex={-1} aria-label="Jobs in Sync everything, in run order" sx={{ ...list, mt: 1.25 }}>
            {rows.map((row, index) => (
              <MemberRow key={row.id} row={row} position={index + 1} next={rows[index + 1]?.id ?? rows[index - 1]?.id} canChange={canChange} />
            ))}
          </Box>
        ) : (
          <Box sx={{ mt: 1.25 }}>
            <EmptyState compact title="Sync everything has no jobs" action={addAction}>
              {addAction ? "Add a pipeline. Sync everything runs it in Loop's order." : canChange ? "No pipeline can join Sync everything in this workspace." : "A workspace admin can add jobs here."}
            </EmptyState>
          </Box>
        )}

        {rows.length && canChange ? (
          <Box sx={{ mt: 1.5, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
            {addAction || <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Every job that can join is in Sync everything.</Typography>}
          </Box>
        ) : null}
      </Box>
    </Box>
  );
}
