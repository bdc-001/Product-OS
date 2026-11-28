"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { SaveFooter, SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { AppDialog, Banner, LoadingBlock, PillButton, RemoveButton, StatusChip, useToast, type StatusTone } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { salesApi, workspaceTime, type ReminderRecipient, type ReminderSettings, type RemindersView, type SalesIssueRow } from "@/lib/sales";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));
const DECISION: Record<string, [string, StatusTone]> = {
  ready: ["Ready to send", "success"], wait: ["Waiting", "default"], quiet: ["Nothing due", "default"], paused: ["Off", "default"],
  snoozed: ["Snoozed", "default"], needs_attention: ["Check the last delivery", "danger"], setup_needed: ["No channel set up", "warning"],
};

/** Settings → Sales → Team reminders (admins): who gets one daily reminder of their due steps, and how. */
export function RemindersCard() {
  const toast = useToast();
  const [view, setView] = useState<RemindersView | null>(null);
  const [form, setForm] = useState<ReminderSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);
  const [error, setError] = useState("");
  const [resolving, setResolving] = useState<{ id: number; status: "accepted" | "failed"; note: string } | null>(null);
  const load = useCallback(async () => {
    try {
      const next = await salesApi.reminders();
      setView(next);
      setForm(next.settings);
    } catch (err) {
      setError(message(err));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  if (error) return <SettingsCard title="Team reminders"><Banner severity="error">{error}</Banner></SettingsCard>;
  if (!view || !form) return <SettingsCard title="Team reminders"><LoadingBlock rows={2} /></SettingsCard>;
  const dirty = JSON.stringify(form) !== JSON.stringify(view.settings);
  const setRecipient = (i: number, patch: Partial<ReminderRecipient>) =>
    setForm((f) => (f ? { ...f, recipients: f.recipients.map((r, n) => (n === i ? { ...r, ...patch } : r)) } : f));
  async function save() {
    setBusy(true);
    setStatus(null);
    try {
      const next = await salesApi.saveReminders(form!);
      setView(next);
      setForm(next.settings);
      setStatus({ tone: "success", message: "Saved." });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
    } finally {
      setBusy(false);
    }
  }
  async function act(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      toast(done, { tone: "success" });
      // Refresh what happened (preview, deliveries) without throwing away unsaved edits in the form.
      const next = await salesApi.reminders();
      setView((current) => (current ? { ...next, settings: current.settings } : next));
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  return (
    <SettingsCard title="Team reminders"
      description="One reminder a day for each person below: their steps due and deals needing attention, with a link to Tasks. Only for the team, never for customers. Email goes through Loop's mail service; WhatsApp needs the WhatsApp connection. Turning reminders on also turns on the Sales team reminders schedule (Settings → Pipelines)."
      footer={<SaveFooter dirty={dirty} busy={busy} canEdit onSave={() => void save()} onReset={() => setForm(view.settings)} status={status} />}>
      <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap", alignItems: "center" }}>
        <FormControlLabel control={<Switch checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />} label={form.enabled ? "On" : "Off"} />
        <TextField size="small" type="time" label="Send at (workspace time)" value={form.time} onChange={(e) => setForm({ ...form, time: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
        <FormControlLabel control={<Checkbox checked={form.weekdays_only} onChange={(e) => setForm({ ...form, weekdays_only: e.target.checked })} />} label="Weekdays only" />
      </Box>
      {!view.whatsapp_ready ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>WhatsApp is not set up (Settings → Connections → WhatsApp): reminders go by email.</Typography> : null}
      {form.recipients.map((r, i) => (
        <Box key={r.id || i} sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", md: "1.2fr 1.4fr 1.1fr 1fr 1fr auto" }, alignItems: "center", p: 1.25, borderRadius: radii.md, bgcolor: color.hoverFill }}>
          <TextField size="small" label="Name" value={r.name} onChange={(e) => setRecipient(i, { name: e.target.value })} />
          <TextField size="small" label="Email" value={r.email} onChange={(e) => setRecipient(i, { email: e.target.value })} />
          <TextField size="small" label="WhatsApp (+ and digits)" value={r.whatsapp} onChange={(e) => setRecipient(i, { whatsapp: e.target.value })} />
          <TextField select size="small" label="Prefer" value={r.preferred_channel} onChange={(e) => setRecipient(i, { preferred_channel: e.target.value as ReminderRecipient["preferred_channel"] })}>
            <MenuItem value="email">Email</MenuItem>
            <MenuItem value="whatsapp">WhatsApp</MenuItem>
          </TextField>
          <TextField select size="small" label="About" value={r.scope} onChange={(e) => setRecipient(i, { scope: e.target.value as ReminderRecipient["scope"] })}>
            <MenuItem value="own">Their own deals</MenuItem>
            <MenuItem value="team">The whole team</MenuItem>
          </TextField>
          <RemoveButton title={`Remove ${r.name || "this person"}`} onClick={() => setForm({ ...form, recipients: form.recipients.filter((_, n) => n !== i) })} />
        </Box>
      ))}
      <Box>
        <PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} disabled={form.recipients.length >= 30}
          onClick={() => setForm({ ...form, recipients: [...form.recipients, { name: "", email: "", whatsapp: "", preferred_channel: "email", scope: "own", enabled: true }] })}>
          Add person
        </PillButton>
      </Box>
      {view.preview.length ? (
        <Box sx={{ display: "grid", gap: 1 }}>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>Today</Typography>
          {view.preview.map((p) => {
            const [label, tone] = DECISION[p.decision] || [p.decision, "default"];
            return (
              <Box key={p.recipient.id} sx={{ display: "flex", gap: 1, alignItems: "flex-start", flexWrap: "wrap", py: 1, borderBottom: `1px solid ${color.hairline}` }}>
                <Box sx={{ flex: "1 1 280px", minWidth: 0 }}>
                  <Typography sx={{ fontSize: font.size.body }}>{p.recipient.name} <Box component="span" sx={{ color: color.muted, fontSize: font.size.label }}>· {p.channel}</Box></Typography>
                  <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{p.reason || p.summary}</Typography>
                </Box>
                <StatusChip label={label} tone={tone} />
                {p.fingerprint && (p.decision === "ready" || p.decision === "wait") && !p.reason.startsWith("Already") && !p.reason.startsWith("The same") ? (
                  <PillButton size="small" variant="gray" onClick={() => void act(() => salesApi.sendReminder(p.recipient.id, p.fingerprint), "Sent to the provider.")}>Send now</PillButton>
                ) : null}
                <TextField select size="small" value="" label="Snooze" sx={{ minWidth: 110 }}
                  onChange={(e) => void act(() => salesApi.snoozeReminder(p.recipient.id, Number(e.target.value)), "Snoozed.")}>
                  <MenuItem value={0}>Not snoozed</MenuItem>
                  <MenuItem value={24}>1 day</MenuItem>
                  <MenuItem value={72}>3 days</MenuItem>
                  <MenuItem value={168}>1 week</MenuItem>
                </TextField>
              </Box>
            );
          })}
        </Box>
      ) : null}
      {view.deliveries.length ? (
        <Box sx={{ display: "grid", gap: 0.5 }}>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>Recent deliveries</Typography>
          {view.deliveries.slice(0, 10).map((d) => (
            <Box key={d.id} sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", fontSize: font.size.label }}>
              <span>{workspaceTime(d.created_at)} · {d.recipient} · {d.channel} · {d.items} item(s)</span>
              <StatusChip label={d.status} tone={d.status === "accepted" ? "success" : d.status === "failed" ? "danger" : "warning"} />
              {d.error ? <span>{d.error}</span> : null}
              {d.status === "unknown" || d.status === "pending" ? (
                <PillButton size="small" variant="text" onClick={() => setResolving({ id: d.id, status: "accepted", note: "" })}>Resolve</PillButton>
              ) : null}
            </Box>
          ))}
        </Box>
      ) : null}
      <AppDialog open={resolving !== null} onClose={() => setResolving(null)} title="Resolve an uncertain delivery" titleId="resolve-title"
        actions={<><PillButton variant="text" onClick={() => setResolving(null)}>Cancel</PillButton>
          <PillButton disabled={!resolving || resolving.note.trim().length < 10} onClick={() => resolving && void act(() => salesApi.resolveReminder(resolving.id, resolving.status, resolving.note), "Resolved.").then(() => setResolving(null))}>Save</PillButton></>}>
        {resolving ? (
          <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
            <Typography sx={{ fontSize: font.size.caption }}>Check the provider's own log first (Bark or Meta). Until this is resolved, this person gets no new reminder.</Typography>
            <TextField select label="It was" value={resolving.status} onChange={(e) => setResolving({ ...resolving, status: e.target.value as "accepted" | "failed" })}>
              <MenuItem value="accepted">Delivered</MenuItem>
              <MenuItem value="failed">Not delivered</MenuItem>
            </TextField>
            <TextField label="What you checked (at least 10 characters)" multiline minRows={2} value={resolving.note} onChange={(e) => setResolving({ ...resolving, note: e.target.value })} />
          </Box>
        ) : null}
      </AppDialog>
    </SettingsCard>
  );
}

/** Settings → Sales → Export (admins): the Sales records as JSON. */
export function ExportCard() {
  return (
    <SettingsCard title="Export Sales data" description="Deals, contacts, source details, understandings, plans, steps, outcomes and the do-not-contact list as one JSON file. No source texts, files or keys: a record export, not a backup.">
      <Box><PillButton size="small" variant="gray" href={salesApi.exportUrl()}>Download JSON</PillButton></Box>
    </SettingsCard>
  );
}

/** Settings → Sales → Problems (admins): failures on deals that Loop could not fix by itself, grouped by ticket. */
export function IssuesCard() {
  const [state, setState] = useState<"open" | "resolved" | "all">("open");
  const [rows, setRows] = useState<SalesIssueRow[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async (offset = 0) => {
    try {
      const page = await salesApi.issues({ state, offset, limit: 20 });
      setRows((current) => (offset && current ? [...current, ...page.issues] : page.issues));
      setNext(page.next_offset);
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [state]);
  useEffect(() => { void load(); }, [load]);
  return (
    <SettingsCard title="Problems on deals" description="Failed steps of deal preparations, one ticket per repeated problem with a count. Quote the ticket number to support. A ticket closes by itself when the same step works again on that deal.">
      <Box>
        <TextField select size="small" label="Show" value={state} onChange={(e) => setState(e.target.value as typeof state)} sx={{ minWidth: 150 }}>
          <MenuItem value="open">Open</MenuItem>
          <MenuItem value="resolved">Resolved</MenuItem>
          <MenuItem value="all">All</MenuItem>
        </TextField>
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : rows === null ? <LoadingBlock rows={2} /> : !rows.length ? (
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{state === "open" ? "No open problems." : "Nothing to show."}</Typography>
      ) : (
        <Box sx={{ display: "grid", gap: 0.5 }}>
          {rows.map((i) => (
            <Box key={i.id} sx={{ display: "flex", gap: 1, alignItems: "flex-start", flexWrap: "wrap", py: 1, borderBottom: `1px solid ${color.hairline}` }}>
              <Box sx={{ flex: "1 1 280px", minWidth: 0 }}>
                <Typography sx={{ fontSize: font.size.body, overflowWrap: "anywhere" }}>{i.deal_name} · {i.step}</Typography>
                <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{i.message}</Typography>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Ticket {i.ticket} · {i.occurrences}× · last {workspaceTime(i.last_seen)}</Typography>
              </Box>
              <StatusChip label={i.state === "open" ? "Open" : "Resolved"} tone={i.state === "open" ? "danger" : "success"} />
            </Box>
          ))}
          {next !== null ? <Box><PillButton size="small" variant="gray" onClick={() => void load(next)}>Load more</PillButton></Box> : null}
        </Box>
      )}
    </SettingsCard>
  );
}
