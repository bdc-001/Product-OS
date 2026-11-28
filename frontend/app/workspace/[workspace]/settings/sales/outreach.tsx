"use client";

import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { SaveFooter, SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadMore, LoadingBlock, PillButton, RemoveButton, useConfirm } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { salesApi, workspaceTime, type OutreachSettings, type RoleKey, type Suppression } from "@/lib/sales";

const ROLES: RoleKey[] = ["salesperson", "founder", "marketing"];
const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Settings → Sales → Outreach: the plan defaults every deal starts from, the sender roles and the global pause. */
export function OutreachSettingsCard({ isAdmin }: { isAdmin: boolean }) {
  const confirm = useConfirm();
  const [saved, setSaved] = useState<OutreachSettings | null>(null);
  const [form, setForm] = useState<OutreachSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);
  useEffect(() => {
    salesApi.outreachSettings().then((s) => { setSaved(s); setForm(s); }).catch((err) => setError(message(err)));
  }, []);
  if (error) return <SettingsCard title="Outreach"><Banner severity="error">{error}</Banner></SettingsCard>;
  if (!form || !saved) return <SettingsCard title="Outreach"><LoadingBlock rows={2} /></SettingsCard>;
  const dirty = JSON.stringify(form) !== JSON.stringify(saved);
  const set = (patch: Partial<OutreachSettings>) => setForm((f) => (f ? { ...f, ...patch } : f));
  const setRole = (role: RoleKey, patch: Record<string, string>) => setForm((f) => (f ? { ...f, roles: { ...f.roles, [role]: { ...f.roles[role], ...patch } } } : f));
  async function save(next = form) {
    if (!next) return;
    setBusy(true);
    setStatus(null);
    try {
      const result = await salesApi.saveOutreachSettings(next);
      setSaved(result);
      setForm(result);
      setStatus({ tone: "success", message: "Saved." });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
    } finally {
      setBusy(false);
    }
  }
  async function togglePause(on: boolean) {
    if (on && !(await confirm({ title: "Pause all outreach?", body: "No step of any deal can be reviewed or copied until you turn this off. Plans and history stay.", confirmLabel: "Pause everything" }))) return;
    await save({ ...form!, global_pause: on });
  }
  return (
    <>
      <SettingsCard title="Pause all outreach" description="An emergency stop for the whole workspace: every step's check fails until it is off.">
        <FormControlLabel control={<Switch checked={saved.global_pause} disabled={!isAdmin || busy} onChange={(e) => void togglePause(e.target.checked)} />}
          label={saved.global_pause ? "Outreach is paused" : "Outreach is on"} />
      </SettingsCard>
      <SettingsCard title="Outreach defaults" description="Every new plan starts from these. A deal may change its own window, budget and roles from its page."
        footer={isAdmin ? <SaveFooter dirty={dirty} busy={busy} canEdit onSave={() => void save()} onReset={() => setForm(saved)} status={status} /> : undefined}>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "repeat(4, minmax(0,1fr))" } }}>
          <TextField label="Window (days, 7-180)" type="number" disabled={!isAdmin} value={form.horizon_days} onChange={(e) => set({ horizon_days: Number(e.target.value) })} />
          <TextField label="Personal touches (1-24)" type="number" disabled={!isAdmin} value={form.max_touches} onChange={(e) => set({ max_touches: Number(e.target.value) })} />
          <TextField label="Customer steps per batch (1-5)" type="number" disabled={!isAdmin} value={form.batch_size} onChange={(e) => set({ batch_size: Number(e.target.value) })} />
          <TextField label="Steps are due at" type="time" disabled={!isAdmin} value={form.due_time} onChange={(e) => set({ due_time: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
        </Box>
        <TextField label="Touches without a reply before the owner decides (1-5)" type="number" disabled={!isAdmin} value={form.silence_limit ?? 2}
          onChange={(e) => set({ silence_limit: Number(e.target.value) })} sx={{ maxWidth: { sm: 420 } }} slotProps={{ htmlInput: { min: 1, max: 5 } }}
          helperText="After this many unanswered messages, the plan asks the owner to continue, park or close the deal." />
        <Box sx={{ display: "grid", gap: 2 }}>
          {ROLES.map((role) => (
            <Box key={role} sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: role === "marketing" ? "1fr 1fr 1fr 1fr" : role === "founder" ? "1fr 1fr 1fr" : "1fr" }, p: 1.5, borderRadius: radii.md, bgcolor: color.hoverFill }}>
              <TextField size="small" label={`Name of the ${role} role`} disabled={!isAdmin} value={form.roles[role].label || ""} onChange={(e) => setRole(role, { label: e.target.value })} />
              {role !== "salesperson" ? <TextField size="small" label="Person" disabled={!isAdmin} value={form.roles[role].name || ""} onChange={(e) => setRole(role, { name: e.target.value })} /> : null}
              {role !== "salesperson" ? <TextField size="small" label={role === "marketing" ? "Shared email" : "Email"} disabled={!isAdmin} value={form.roles[role].email || ""} onChange={(e) => setRole(role, { email: e.target.value })} /> : null}
              {role === "marketing" ? <TextField size="small" label="Shared WhatsApp (+ and digits)" disabled={!isAdmin} value={form.roles[role].whatsapp || ""} onChange={(e) => setRole(role, { whatsapp: e.target.value })} /> : null}
            </Box>
          ))}
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>The salesperson of a deal is its owner. Plans use these names; nothing is sent from these addresses by Loop.</Typography>
        </Box>
        <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap", alignItems: "center" }}>
          <FormControlLabel control={<Checkbox checked={form.founder_enabled} disabled={!isAdmin} onChange={(e) => set({ founder_enabled: e.target.checked })} />} label={`${form.roles.founder.label} may take part`} />
          <TextField select size="small" label={`${form.roles.marketing.label} may contact deals`} disabled={!isAdmin} value={form.marketing_permission} onChange={(e) => set({ marketing_permission: e.target.value as OutreachSettings["marketing_permission"] })} sx={{ minWidth: 240 }}>
            <MenuItem value="unknown">Ask per deal (no until allowed)</MenuItem>
            <MenuItem value="allowed">Yes</MenuItem>
            <MenuItem value="not_allowed">No</MenuItem>
          </TextField>
        </Box>
        <TextField label="Signature (added to plan drafts)" multiline minRows={2} disabled={!isAdmin} value={form.signature} onChange={(e) => set({ signature: e.target.value })} />
      </SettingsCard>
    </>
  );
}

/** Settings → Sales → Do not contact: accounts, emails and phone numbers no step may be ready for. */
export function SuppressionsCard({ isAdmin }: { isAdmin: boolean }) {
  const [rows, setRows] = useState<Suppression[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async (offset = 0) => {
    try {
      const page = await salesApi.suppressions({ offset });
      setRows((current) => (offset ? [...(current || []), ...page.suppressions] : page.suppressions));
      setNext(page.next_offset);
    } catch (err) {
      setError(message(err));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  async function add() {
    setBusy(true);
    setError("");
    try {
      await salesApi.addSuppression(value.trim(), reason.trim());
      setValue("");
      setReason("");
      await load();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Do not contact" description="A company name, an email or a phone number. Every step to them fails its check. An opt-out adds its company here.">
      {error ? <Banner severity="error">{error}</Banner> : null}
      {isAdmin ? (
        <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "2fr 2fr auto" }, alignItems: "center" }}>
          <TextField size="small" label="Company, email or +phone" value={value} onChange={(e) => setValue(e.target.value)} />
          <TextField size="small" label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          <PillButton size="small" disabled={busy || value.trim().length < 2} onClick={() => void add()}>Add</PillButton>
        </Box>
      ) : null}
      {rows === null ? <LoadingBlock rows={1} /> : !rows.length ? (
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Nobody is on the list.</Typography>
      ) : (
        <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
          {rows.map((row) => (
            <Box component="li" key={row.id} sx={{ display: "flex", gap: 1, alignItems: "center", py: 1, borderBottom: `1px solid ${color.hairline}` }}>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography sx={{ fontSize: font.size.body, overflowWrap: "anywhere" }}>{row.value}</Typography>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{row.kind}{row.reason ? ` · ${row.reason}` : ""} · {workspaceTime(row.created_at)}</Typography>
              </Box>
              {isAdmin ? <RemoveButton title={`Remove ${row.value}`} onClick={() => void salesApi.removeSuppression(row.id).then(() => load())} /> : null}
            </Box>
          ))}
        </Box>
      )}
      <LoadMore hasMore={next !== null} onClick={() => void load(next || 0)} />
    </SettingsCard>
  );
}
