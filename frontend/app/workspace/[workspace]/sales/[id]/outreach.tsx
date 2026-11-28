"use client";

import CampaignOutlinedIcon from "@mui/icons-material/CampaignOutlined";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import Collapse from "@mui/material/Collapse";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { AppDialog, Banner, EmptyState, LoadingBlock, PillButton, StatusChip, useToast } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { zoneLabel } from "@/lib/workspace-time";
import {
  OUTCOME_TYPES,
  resumeOutreach,
  channelLabel,
  formatDay,
  nowInWorkspaceLocal,
  salesApi,
  topicLabel,
  workspaceLocalToIso,
  workspaceTime,
  type OutcomeType,
  type PlanView,
  type SalesTask,
  type LibraryFile,
  type TaskInput,
} from "@/lib/sales";
import { useWorkspace } from "@/app/workspace";
import { message } from "../shared";
import { Readiness, StepActions } from "../step-actions";
import { SourceDialog } from "./sources";

const ACTIVE = new Set(["queued", "running"]);
const POLL_MS = 2500;
const ROLE: Record<string, string> = { salesperson: "Salesperson", founder: "Founder", marketing: "Marketing" };
const STATUS_LABEL: Record<string, [string, "default" | "success" | "warning" | "danger" | "info"]> = {
  open: ["To do", "info"], reviewed: ["Checked", "success"], held: ["On hold", "warning"], superseded: ["Replaced", "default"],
  done: ["Done", "success"], sent: ["Sent", "success"], skipped: ["Skipped", "default"],
};

/** The plan's decision brief, in the order a person reads it. Keys the page does not know are shown after these. */
const BRIEF_LABELS: [string, string][] = [
  ["relationship_state", "Where the relationship is"], ["objective", "Objective"], ["cadence", "Cadence"], ["channel_choice", "Channel"],
  ["sender_choice", "Sender"], ["content_choice", "Content"], ["review_triggers", "Review the plan when"], ["uncertainties", "Not sure yet"],
];

function DecisionBrief({ brief }: { brief: Record<string, string | string[]> }) {
  const known = new Set(BRIEF_LABELS.map(([key]) => key));
  const rows: [string, string | string[]][] = [
    ...BRIEF_LABELS.map(([key, text]): [string, string | string[]] => [text, brief[key]]),
    ...Object.entries(brief).filter(([key]) => !known.has(key)).map(([key, value]): [string, string | string[]] => [key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, " "), value]),
  ].filter(([, value]) => (Array.isArray(value) ? value.some((v) => String(v).trim()) : String(value || "").trim()));
  if (!rows.length) return null;
  return (
    <Box sx={{ display: "grid", gap: 0.75, p: 1.25, borderRadius: radii.md, bgcolor: color.hoverFill, minWidth: 0 }}>
      {rows.map(([text, value]) => Array.isArray(value) ? (
        <Box key={text} sx={{ minWidth: 0 }}>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>{text}:</Typography>
          <Box component="ul" sx={{ m: 0, pl: 2.5, fontSize: font.size.label, overflowWrap: "anywhere" }}>
            {value.filter((v) => String(v).trim()).map((v, n) => <li key={n}>{String(v)}</li>)}
          </Box>
        </Box>
      ) : <Line key={text} label={text}>{String(value)}</Line>)}
    </Box>
  );
}

function Line({ label, children }: { label: string; children: ReactNode }) {
  if (!children) return null;
  return <Typography sx={{ fontSize: font.size.label, color: color.text, overflowWrap: "anywhere" }}><b>{label}:</b> {children}</Typography>;
}

function StepCard({ step, canManage, revision, roleLabel, files, onEdit, onChanged, onSource }: {
  step: SalesTask; canManage: boolean; revision: number; roleLabel: (r: string) => string; files: Record<number, LibraryFile>;
  onEdit: () => void; onChanged: () => void; onSource: (id: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const [label, tone] = STATUS_LABEL[step.status] || [step.status, "default"];
  const history = !["open", "reviewed", "held"].includes(step.status);
  return (
    <Box component="li" sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: 1.5, display: "grid", gap: 0.75, minWidth: 0 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, whiteSpace: "nowrap" }}>{formatDay(step.due_date)}</Typography>
        <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{step.title}</Typography>
        <StatusChip label={label} tone={tone} />
        {canManage && !history ? <IconButton size="small" aria-label={`Edit ${step.title}`} onClick={onEdit}><EditOutlinedIcon fontSize="small" /></IconButton> : null}
      </Box>
      <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
        {step.kind === "external" ? `${channelLabel(step.channel)} · from ${roleLabel(step.sender_role || "salesperson")}${step.owner_name ? ` (${step.owner_name})` : ""} · to ${step.recipient_name || "someone not chosen yet"}${step.recipient_email ? ` <${step.recipient_email}>` : step.recipient_phone ? ` ${step.recipient_phone}` : ""}` : `Internal · ${step.owner_name || "unassigned"}`}
        {step.trigger && !["planned", "internal"].includes(step.trigger) ? ` · ${step.trigger === "no_response" ? "only if there is no reply" : "only after a reply"}` : ""}
        {step.topic_type ? ` · Topic: ${topicLabel(step.topic_type)}` : ""}
      </Typography>
      {step.status === "held" ? <Typography sx={{ fontSize: font.size.label, color: color.warning }}>{step.hold_reason}</Typography> : null}
      {step.coordination?.length ? <Banner severity="warning">{step.coordination.join(" ")}</Banner> : null}
      {step.attachments?.length ? (
        <Typography sx={{ fontSize: font.size.label, overflowWrap: "anywhere" }}>
          <b>Attached:</b>{" "}
          {step.attachments.map((id) => files[id] ? (
            <Link key={id} href={salesApi.libraryDownloadUrl(id)} sx={{ mr: 0.75 }}>{files[id].title}{files[id].shareable_problem ? " (not yet shareable)" : ""}</Link>
          ) : <Box key={id} component="span" sx={{ mr: 0.75 }}>a removed file</Box>)}
        </Typography>
      ) : null}
      {step.body || step.reported_text ? (
        <>
          <Link component="button" type="button" onClick={() => setOpen((v) => !v)} sx={{ fontSize: font.size.label, justifySelf: "start" }}>{open ? "Hide details" : "Show message and details"}</Link>
          <Collapse in={open}>
            <Box sx={{ display: "grid", gap: 0.75, p: 1.25, borderRadius: radii.md, bgcolor: color.hoverFill }}>
              {step.subject ? <Line label="Subject">{step.subject}</Line> : null}
              <Typography sx={{ fontSize: font.size.caption, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{step.status === "sent" ? step.reported_text : step.body}</Typography>
              <Line label="Call to action">{step.cta}</Line>
              <Line label="Why now">{step.reason}</Line>
              <Line label="Conditions">{step.conditions}</Line>
              <Line label="Do not send if">{step.do_not_send}</Line>
              <Line label="Depends on">{step.dependencies}</Line>
              <Line label="If they answer">{step.branches}</Line>
              {step.evidence?.length ? (
                <Typography sx={{ fontSize: font.size.label }}>
                  <b>Based on:</b>{" "}
                  {step.evidence.map((ref, n) => "file" in ref && (ref as { file?: string }).file ? (
                    <Box key={n} component="span" sx={{ mr: 0.75 }}>product doc “{(ref as { file?: string }).file}”</Box>
                  ) : (
                    <Link key={n} component="button" type="button" onClick={() => onSource(ref.source_id)} sx={{ mr: 0.75 }}>“{ref.quote.slice(0, 60)}”</Link>
                  ))}
                </Typography>
              ) : null}
            </Box>
          </Collapse>
        </>
      ) : null}
      {!history ? <Readiness task={step} /> : null}
      {!history ? <StepActions task={step} canManage={canManage} revision={revision} onChanged={onChanged} /> : null}
    </Box>
  );
}

function EditStepDialog({ step, files, onClose, onSaved }: { step: SalesTask | null; files: LibraryFile[]; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<TaskInput>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!step) return;
    setForm({ title: step.title, due_date: step.due_date || "", recipient_name: step.recipient_name || "", recipient_email: step.recipient_email || "",
      recipient_phone: step.recipient_phone || "", subject: step.subject || "", body: step.body || "", cta: step.cta || "",
      recipient_confirmed: Boolean(step.recipient_confirmed), conditions_confirmed: Boolean(step.conditions_confirmed),
      dependencies_confirmed: Boolean(step.dependencies_confirmed), attachments: step.attachments || [],
      owner_name: step.owner_name || "", owner_email: step.owner_email || "" });
    setError("");
  }, [step]);
  if (!step) return null;
  const set = (patch: TaskInput) => setForm((f) => ({ ...f, ...patch }));
  async function save() {
    setBusy(true);
    setError("");
    try {
      // The sender is sent only when it changed: a new sender takes back the step's check.
      const { owner_name, owner_email, ...rest } = form;
      const senderChanged = (owner_name || "").trim() !== (step!.owner_name || "") || (owner_email || "").trim().toLowerCase() !== (step!.owner_email || "").toLowerCase();
      await salesApi.updateTask(step!.id, { ...rest, ...(senderChanged ? { owner_name: (owner_name || "").trim(), owner_email: (owner_email || "").trim() } : {}), version: step!.version });
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  const external = step.kind === "external";
  return (
    <AppDialog open onClose={() => !busy && onClose()} title="Edit step" titleId="edit-step-title" maxWidth="md"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {step.status === "reviewed" ? <Banner severity="info">Changing the message, recipient or day takes back its check: review it again after saving.</Banner> : null}
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "2fr 1fr" } }}>
          <TextField label="Title" value={form.title || ""} onChange={(e) => set({ title: e.target.value })} />
          <TextField label="Day" type="date" value={form.due_date || ""} onChange={(e) => set({ due_date: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
        </Box>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
          <TextField label={external ? "Sender" : "Owner"} value={form.owner_name || ""} onChange={(e) => set({ owner_name: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
          <TextField label={external ? "Sender email" : "Owner email"} type="email" value={form.owner_email || ""} onChange={(e) => set({ owner_email: e.target.value })} slotProps={{ htmlInput: { maxLength: 320 } }} />
        </Box>
        <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: -1 }}>A new {external ? "sender" : "owner"} takes back the step&apos;s check: review it again after saving.</Typography>
        {external ? (
          <>
            <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr 1fr" } }}>
              <TextField label="Recipient" value={form.recipient_name || ""} onChange={(e) => set({ recipient_name: e.target.value })} />
              <TextField label="Email" value={form.recipient_email || ""} onChange={(e) => set({ recipient_email: e.target.value })} />
              <TextField label="Phone (+ and digits)" value={form.recipient_phone || ""} onChange={(e) => set({ recipient_phone: e.target.value })} />
            </Box>
            {step.channel === "email" ? <TextField label="Subject" value={form.subject || ""} onChange={(e) => set({ subject: e.target.value })} /> : null}
            <TextField label="Message" multiline minRows={6} value={form.body || ""} onChange={(e) => set({ body: e.target.value })} />
            <TextField label="Call to action" value={form.cta || ""} onChange={(e) => set({ cta: e.target.value })} />
            <TextField select label="Attachments (from the content library)" value={form.attachments || []}
              onChange={(e) => set({ attachments: (typeof e.target.value === "string" ? [] : (e.target.value as unknown as number[])).slice(0, 5) })}
              slotProps={{ select: { multiple: true, renderValue: (value) => (value as number[]).map((id) => files.find((f) => f.id === id)?.title || "a removed file").join(", ") } }}>
              {files.map((f) => <MenuItem key={f.id} value={f.id}>{f.title}{f.shareable_problem ? " (not shareable yet)" : ""}</MenuItem>)}
            </TextField>
          </>
        ) : null}
        <Box sx={{ display: "grid", gap: 0.5 }}>
          {external ? <FormControlLabel control={<Checkbox checked={Boolean(form.recipient_confirmed)} onChange={(e) => set({ recipient_confirmed: e.target.checked })} />} label="I checked the recipient and the address" /> : null}
          {step.conditions || step.coordination?.length || step.sender_role === "founder" ? (
            <FormControlLabel control={<Checkbox checked={Boolean(form.conditions_confirmed)} onChange={(e) => set({ conditions_confirmed: e.target.checked })} />}
              label={`The conditions are met${step.conditions ? `: ${step.conditions}` : ""}`} />
          ) : null}
          {step.dependencies ? (
            <FormControlLabel control={<Checkbox checked={Boolean(form.dependencies_confirmed)} onChange={(e) => set({ dependencies_confirmed: e.target.checked })} />}
              label={`What it depends on is done: ${step.dependencies}`} />
          ) : null}
        </Box>
      </Box>
    </AppDialog>
  );
}

function OutcomeDialog({ open, dealId, revision, steps, onClose, onSaved }: { open: boolean; dealId: number; revision: number; steps: SalesTask[]; onClose: () => void; onSaved: (view: PlanView) => void }) {
  const [type, setType] = useState<OutcomeType>("reply");
  const [taskId, setTaskId] = useState<number | "">("");
  const [note, setNote] = useState("");
  const [when, setWhen] = useState("");
  const [review, setReview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    setType("reply");
    setNote("");
    setWhen(nowInWorkspaceLocal());
    setReview("");
    setTaskId("");
    setError("");
  }, [open]);
  async function save() {
    setBusy(true);
    setError("");
    try {
      onSaved(await salesApi.outcome(dealId, { type, note: note.trim(), occurred_at: when ? workspaceLocalToIso(when) : undefined, review_date: review, ...(taskId ? { task_id: taskId } : {}), revision }));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open={open} onClose={() => !busy && onClose()} title="What happened?" titleId="outcome-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy || ((type === "reply" || type === "conversation") && !note.trim()) || (type === "defer" && !review)} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <TextField select label="Outcome" value={type} onChange={(e) => setType(e.target.value as OutcomeType)}>
          {OUTCOME_TYPES.map(([v, l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}
        </TextField>
        <TextField label={`When (${zoneLabel()})`} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        {steps.length ? (
          <TextField select label="Related step (optional)" value={taskId} onChange={(e) => setTaskId(e.target.value === "" ? "" : Number(e.target.value))}>
            <MenuItem value="">None</MenuItem>
            {steps.map((s) => <MenuItem key={s.id} value={s.id}>{[formatDay(s.due_date), s.title].filter(Boolean).join(" · ")}</MenuItem>)}
          </TextField>
        ) : null}
        {type === "defer" ? <TextField label="Review on" type="date" value={review} onChange={(e) => setReview(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} /> : null}
        <TextField label={type === "reply" || type === "conversation" ? "What the customer said (required)" : "Note"} multiline minRows={4} value={note} onChange={(e) => setNote(e.target.value)} />
        {type === "reply" || type === "conversation" ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>This becomes evidence, holds the unsent steps and asks for a plan review.</Typography> : null}
        {type === "opt_out" ? <Banner severity="warning">Opting out stops outreach on this deal and adds the account to the suppression list.</Banner> : null}
      </Box>
    </AppDialog>
  );
}

function ContinueDialog({ view, onClose, onSaved }: { view: PlanView | null; onClose: () => void; onSaved: (next: PlanView) => void }) {
  const [updates, setUpdates] = useState<Record<number, { status: "" | "sent" | "skipped"; note: string }>>({});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const outstanding = (view?.steps || []).filter((s) => view?.batch.outstanding.includes(s.id));
  useEffect(() => {
    if (!view) return;
    // A held step was not sent (it waited for a review): it starts as skipped, with the reason filled in.
    setUpdates(Object.fromEntries(outstanding.map((s) => [s.id, s.status === "held" ? { status: "skipped" as const, note: s.hold_reason || "Held" } : { status: "" as const, note: "" }])));
    // Nothing starts as "Sent": the person says what really happened to each step.
    setConfirm(false);
    setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view?.revision]);
  if (!view) return null;
  async function save() {
    setBusy(true);
    setError("");
    try {
      onSaved(await salesApi.continueBatch(view!.deal_id, { updates: Object.entries(updates).map(([id, u]) => ({ task_id: Number(id), status: u.status as "sent" | "skipped", note: u.note })), confirm_no_reply: confirm, revision: view!.revision }));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  const missingReason = Object.values(updates).some((u) => !u.status || (u.status === "skipped" && !u.note.trim()));
  return (
    <AppDialog open onClose={() => !busy && onClose()} title="Continue after this batch" titleId="continue-title" maxWidth="md"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy || !confirm || missingReason} onClick={() => void save()}>{busy ? "Saving…" : "Plan the next batch"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.caption }}>Say what really happened to each open step. Never mark a step sent to unlock more steps. If the customer replied, log the reply instead.</Typography>
        {outstanding.map((s) => (
          <Box key={s.id} sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", sm: "2fr 1fr 2fr" }, alignItems: "center" }}>
            <Typography sx={{ fontSize: font.size.caption, overflowWrap: "anywhere" }}>{formatDay(s.due_date)} · {s.title}</Typography>
            <TextField select size="small" label="What happened" value={updates[s.id]?.status || ""} onChange={(e) => setUpdates((u) => ({ ...u, [s.id]: { ...u[s.id], status: e.target.value as "sent" | "skipped" } }))}>
              <MenuItem value="" disabled>Choose</MenuItem>
              <MenuItem value="sent">Sent</MenuItem>
              <MenuItem value="skipped">Not sent (skipped)</MenuItem>
            </TextField>
            <TextField size="small" placeholder={updates[s.id]?.status === "skipped" ? "Why (required)" : "Note"} value={updates[s.id]?.note || ""} onChange={(e) => setUpdates((u) => ({ ...u, [s.id]: { ...u[s.id], note: e.target.value } }))} />
          </Box>
        ))}
        <FormControlLabel control={<Checkbox checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />} label="The customer has not replied since this batch." />
      </Box>
    </AppDialog>
  );
}

function SettingsDialog({ view, onClose, onSaved }: { view: PlanView | null; onClose: () => void; onSaved: (next: PlanView) => void }) {
  const [form, setForm] = useState({ start_date: "", horizon_days: 120, max_touches: 24, silence_limit: 2, founder_enabled: true, marketing_permission: "unknown" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [initial, setInitial] = useState<typeof form | null>(null);
  useEffect(() => {
    // Once, when the dialog opens: polling while a plan runs must not reset what the person typed.
    if (!view || initial) return;
    const s = view.settings;
    const start = { start_date: (view.deal_settings.start_date as string) || "", horizon_days: s.horizon_days, max_touches: s.max_touches, silence_limit: s.silence_limit ?? 2,
      founder_enabled: s.founder_enabled, marketing_permission: s.marketing_permission };
    setForm(start);
    setInitial(start);
    setError("");
  }, [view, initial]);
  if (!view) return null;
  async function save() {
    setBusy(true);
    setError("");
    try {
      // Only what the person changed becomes this deal's own setting; the rest keeps following the workspace defaults.
      const changed = Object.fromEntries(Object.entries(form).filter(([k, v]) => initial && initial[k as keyof typeof form] !== v));
      onSaved(await salesApi.planSettings(view!.deal_id, { ...changed, revision: view!.revision } as Parameters<typeof salesApi.planSettings>[1]));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open onClose={() => !busy && onClose()} title="Plan settings for this deal" titleId="plan-settings-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>They apply from the next plan. Workspace defaults are in Settings → Sales.</Typography>
        <TextField label="Start date (empty = the day it is planned)" type="date" value={form.start_date} onChange={(e) => setForm((f) => ({ ...f, start_date: e.target.value }))} slotProps={{ inputLabel: { shrink: true } }} />
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "1fr 1fr" }}>
          <TextField label="Window (7-180 days)" type="number" value={form.horizon_days} onChange={(e) => setForm((f) => ({ ...f, horizon_days: Number(e.target.value) }))} />
          <TextField label="Personal touches (1-24)" type="number" value={form.max_touches} onChange={(e) => setForm((f) => ({ ...f, max_touches: Number(e.target.value) }))} />
        </Box>
        <TextField label="Touches without a reply before the owner decides (1-5)" type="number" value={form.silence_limit}
          onChange={(e) => setForm((f) => ({ ...f, silence_limit: Number(e.target.value) }))} slotProps={{ htmlInput: { min: 1, max: 5 } }} />
        <FormControlLabel control={<Checkbox checked={form.founder_enabled} onChange={(e) => setForm((f) => ({ ...f, founder_enabled: e.target.checked }))} />} label={`${view.settings.roles.founder.label} may take part`} />
        <TextField select label={`${view.settings.roles.marketing.label} may contact this deal`} value={form.marketing_permission} onChange={(e) => setForm((f) => ({ ...f, marketing_permission: e.target.value }))}>
          <MenuItem value="unknown">Not decided (no)</MenuItem>
          <MenuItem value="allowed">Yes</MenuItem>
          <MenuItem value="not_allowed">No</MenuItem>
        </TextField>
      </Box>
    </AppDialog>
  );
}

/** Deal page → Outreach plan: the current batch, its checks and actions, outcomes and history. */
export function OutreachCard({ dealId, canManage, onChanged }: { dealId: number; canManage: boolean; onChanged: () => void }) {
  const toast = useToast();
  const { allows } = useWorkspace();
  const isAdmin = allows("sales.admin");
  const [view, setView] = useState<PlanView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<SalesTask | null>(null);
  const [logging, setLogging] = useState(false);
  const [continuing, setContinuing] = useState(false);
  const [settings, setSettings] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [showBrief, setShowBrief] = useState(false);
  const [showEarlier, setShowEarlier] = useState(false);
  const [source, setSource] = useState<number | null>(null);
  const [files, setFiles] = useState<LibraryFile[]>([]);
  useEffect(() => {
    salesApi.dealLibrary(dealId).then((r) => setFiles(r.files)).catch(() => setFiles([]));
  }, [dealId, view?.revision]);
  const fileMap = Object.fromEntries(files.map((f) => [f.id, f]));
  const changed = useRef(onChanged);
  changed.current = onChanged;
  const wasRunning = useRef(false);

  const load = useCallback(async () => {
    try {
      setView(await salesApi.plan(dealId));
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [dealId]);
  useEffect(() => { void load(); }, [load]);
  const running = Boolean(view?.run && ACTIVE.has(view.run.status));
  useEffect(() => {
    if (!running) {
      if (wasRunning.current) {
        wasRunning.current = false;
        changed.current();
      }
      return;
    }
    wasRunning.current = true;
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const after = (next: PlanView) => {
    setView(next);
    if (next.note) toast(next.note, { tone: "warning" });
    changed.current();
  };
  async function replan() {
    if (!view) return;
    setBusy(true);
    try {
      await salesApi.replan(dealId, view.revision);
      await load();
    } catch (err) {
      const text = message(err);
      if (!/AI models/i.test(text)) toast(text, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  async function resume() {
    if (!view) return;
    setBusy(true);
    try {
      after(await resumeOutreach(dealId, view.revision));
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  const roleLabel = (r: string) => view?.settings.roles[r as "salesperson"]?.label || ROLE[r] || r;
  const plan = view?.plan;
  const brief = plan?.decision_brief || {};
  // Unfinished steps whose day has passed are grouped apart, so today's work stays on top.
  const isEarlier = (step: SalesTask) => Boolean(step.overdue) && ["open", "reviewed", "held"].includes(step.status);
  const earlier = (view?.steps || []).filter(isEarlier);
  const current = (view?.steps || []).filter((step) => !isEarlier(step));

  return (
    <Box component="section" sx={{ borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: { xs: 2, md: 2.5 }, py: 1.5, borderBottom: `1px solid ${color.hairline}`, flexWrap: "wrap" }}>
        <CampaignOutlinedIcon sx={{ fontSize: 20, color: color.muted }} />
        <Typography component="h3" sx={{ ...typography.subheading, flex: 1, minWidth: 0 }}>Outreach plan</Typography>
        {canManage && view ? (
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <PillButton size="small" variant="gray" onClick={() => setLogging(true)}>Log outcome</PillButton>
            {plan ? <PillButton size="small" variant="gray" disabled={!plan || Boolean(view.stopped) || view.next_batch_requested} onClick={() => setContinuing(true)}>Continue</PillButton> : null}
            <PillButton size="small" variant="text" onClick={() => setSettings(true)}>Settings</PillButton>
            {view.stopped && isAdmin ? <PillButton size="small" variant="gray" disabled={busy} onClick={() => void resume()}>Resume outreach</PillButton> : null}
            <PillButton size="small" disabled={busy || running} onClick={() => void replan()}>{plan ? "Plan again" : "Make a plan"}</PillButton>
          </Box>
        ) : null}
      </Box>
      <Box sx={{ p: { xs: 2, md: 2.5 }, display: "grid", gap: 2, minWidth: 0 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {!view ? <LoadingBlock /> : (
          <>
            {running ? <Banner severity="info">Planning… it keeps going if you leave this page.</Banner> : null}
            {view.stopped ? <Banner severity="warning">{view.stopped} Only internal steps are planned.</Banner> : null}
            {view.next_batch_requested && !running ? <Banner severity="info">The next batch is due. Plan again to write it.</Banner> : null}
            {view.batch.completed && !view.next_batch_requested ? <Banner severity="info">This batch is finished. Report what happened (Continue), or log the customer's reply.</Banner> : null}
            {!plan ? (
              <EmptyState compact title="No plan yet">Prepare the deal first, then make a plan: at most {view.settings.batch_size} customer steps at a time, each checked before anyone sends it.</EmptyState>
            ) : (
              <>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                  Batch {plan.batch_number} · {formatDay(plan.start_date)} to {formatDay(plan.end_date)} · {view.batch.accounted} of {view.batch.external} customer steps accounted for · {view.personal_touches_left} personal touches left in the window
                </Typography>
                {brief.objective || plan.reason ? (
                  <Typography sx={{ fontSize: font.size.body, overflowWrap: "anywhere" }}>{String(brief.objective || plan.reason)}{brief.cadence ? <Box component="span" sx={{ color: color.muted }}> · {String(brief.cadence)}</Box> : null}</Typography>
                ) : null}
                {Object.keys(brief).length ? (
                  <Box>
                    <PillButton size="small" variant="text" onClick={() => setShowBrief((v) => !v)}>{showBrief ? "Hide the decision brief" : "Show the decision brief"}</PillButton>
                    <Collapse in={showBrief}><Box sx={{ mt: 1 }}><DecisionBrief brief={brief} /></Box></Collapse>
                  </Box>
                ) : null}
                {earlier.length ? (
                  <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, p: 1.25 }}>
                    <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                      <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, flex: 1, minWidth: 0 }}>Earlier, not done ({earlier.length})</Typography>
                      <PillButton size="small" variant="text" aria-expanded={showEarlier} onClick={() => setShowEarlier((v) => !v)}>{showEarlier ? "Hide" : "Show"}</PillButton>
                    </Box>
                    <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Their day has passed. Send them, skip them or move them to a new day.</Typography>
                    <Collapse in={showEarlier}>
                      <Box component="ul" sx={{ listStyle: "none", m: 0, mt: 1, p: 0, display: "grid", gap: 1 }}>
                        {earlier.map((step) => (
                          <StepCard key={step.id} step={step} canManage={canManage} revision={view.revision} roleLabel={roleLabel} files={fileMap} onEdit={() => setEditing(step)} onChanged={() => void load()} onSource={setSource} />
                        ))}
                      </Box>
                    </Collapse>
                  </Box>
                ) : null}
                <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 1 }}>
                  {current.map((step) => (
                    <StepCard key={step.id} step={step} canManage={canManage} revision={view.revision} roleLabel={roleLabel} files={fileMap} onEdit={() => setEditing(step)} onChanged={() => void load()} onSource={setSource} />
                  ))}
                </Box>
                {plan.omitted.length ? (
                  <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Left out by the rules: {plan.omitted.map((o) => `${o.title} (${o.reason})`).join("; ")}</Typography>
                ) : null}
              </>
            )}
            {view.outcomes.length ? (
              <Box sx={{ display: "grid", gap: 0.5 }}>
                <Typography sx={{ ...typography.overline, color: color.muted }}>What happened</Typography>
                {view.outcomes.slice(0, 8).map((o) => (
                  <Typography key={o.id} sx={{ fontSize: font.size.label, overflowWrap: "anywhere" }}>
                    {workspaceTime(o.occurred_at)} · {OUTCOME_TYPES.find(([k]) => k === o.type)?.[1] || o.type}{o.note ? `: ${o.note.slice(0, 160)}` : ""}{o.review_date ? ` (review ${o.review_date})` : ""}
                  </Typography>
                ))}
              </Box>
            ) : null}
            {view.history.length ? (
              <Box>
                <PillButton size="small" variant="text" onClick={() => setShowHistory((v) => !v)}>{showHistory ? "Hide history" : `History (${view.history.length})`}</PillButton>
                <Collapse in={showHistory}>
                  <Box component="ul" sx={{ listStyle: "none", m: 0, mt: 1, p: 0, display: "grid", gap: 1 }}>
                    {view.history.map((step) => <StepCard key={step.id} step={step} canManage={false} revision={view.revision} roleLabel={roleLabel} files={fileMap} onEdit={() => undefined} onChanged={() => undefined} onSource={setSource} />)}
                  </Box>
                </Collapse>
              </Box>
            ) : null}
          </>
        )}
      </Box>
      <EditStepDialog step={editing} files={files} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void load(); }} />
      {view ? <OutcomeDialog open={logging} dealId={dealId} revision={view.revision} steps={[...view.steps, ...view.history].filter((s) => s.kind === "external").slice(0, 40)} onClose={() => setLogging(false)} onSaved={(next) => { setLogging(false); after(next); }} /> : null}
      {continuing ? <ContinueDialog view={view} onClose={() => setContinuing(false)} onSaved={(next) => { setContinuing(false); after(next); }} /> : null}
      {settings ? <SettingsDialog view={view} onClose={() => setSettings(false)} onSaved={(next) => { setSettings(false); setView(next); }} /> : null}
      <SourceDialog sourceId={source} onClose={() => setSource(null)} />
    </Box>
  );
}
