"use client";

import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useState, type ReactNode } from "react";
import { AppDialog, Banner, PillButton } from "@/app/ui";
import { color, font, typography } from "@/app/ui/tokens";
import {
  INTERACTION_KINDS,
  TASK_CHANNELS,
  workspaceLocalToIso,
  nowInWorkspaceLocal,
  salesApi,
  type Contact,
  type ContactInput,
  type DealDetail,
  type InteractionKind,
  type SalesTask,
  type TaskChannel,
} from "@/lib/sales";
import { message } from "../shared";
import { zoneLabel } from "@/lib/workspace-time";

/** The shared frame of the deal page's forms: a dialog with Cancel and one Save action, and an error line. */
function FormDialog({ open, title, id, busy, error, ready, saveLabel, onClose, onSave, children }: {
  open: boolean; title: string; id: string; busy: boolean; error: string; ready: boolean; saveLabel: string;
  onClose: () => void; onSave: () => void; children: ReactNode;
}) {
  return (
    <AppDialog
      open={open}
      onClose={() => !busy && onClose()}
      title={title}
      titleId={id}
      actions={
        <>
          <PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton>
          <PillButton disabled={busy || !ready} onClick={onSave}>{busy ? "Saving…" : saveLabel}</PillButton>
        </>
      }
    >
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {children}
      </Box>
    </AppDialog>
  );
}

/** Run a save, keep the dialog open with the error if it fails. */
function useSave(onDone: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await action();
      onDone();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, setError, run };
}

/* ── Deal ───────────────────────────────────────────────────────────────────────────────────── */

export function EditDealDialog({ open, deal, stages, owners, onClose, onSaved }: {
  open: boolean; deal: DealDetail; stages: string[]; owners: string[]; onClose: () => void; onSaved: () => void;
}) {
  const initial = () => ({ name: deal.name, company: deal.company, use_case: deal.use_case, stage: deal.stage, owner_name: deal.owner_name, owner_email: deal.owner_email, milestone: deal.milestone, notes: deal.notes, hubspot_deal_id: deal.hubspot_deal_id || "" });
  const [form, setForm] = useState(initial);
  const save = useSave(onSaved);
  useEffect(() => {
    if (open) {
      setForm(initial());
      save.setError("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }));
  const stageOptions = Array.from(new Set([...(form.stage ? [form.stage] : []), ...stages]));
  const hubspotId = form.hubspot_deal_id.trim();
  const hubspotIdValid = !hubspotId || /^\d+$/.test(hubspotId);
  const ready = Boolean(form.company.trim() && form.use_case.trim()) && hubspotIdValid;
  const submit = () => {
    const linkChanged = hubspotId !== (deal.hubspot_deal_id || "");
    void save.run(() => salesApi.updateDeal(deal.id, {
      stage: form.stage, owner_name: form.owner_name, owner_email: form.owner_email, milestone: form.milestone, notes: form.notes, name: form.name.trim() || form.company.trim(), company: form.company.trim(), use_case: form.use_case.trim(),
      ...(linkChanged ? { hubspot_deal_id: hubspotId } : {}),
    }));
  };
  return (
    <FormDialog open={open} title="Edit opportunity" id="edit-deal-title" busy={save.busy} error={save.error} ready={ready} saveLabel="Save changes" onClose={onClose} onSave={submit}>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
        Changing the company, use case, milestone, notes or owner marks the deal&apos;s understanding out of date and takes back step reviews.
      </Typography>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField label="Opportunity name" value={form.name} onChange={(e) => set({ name: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Company" required value={form.company} onChange={(e) => set({ company: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
      </Box>
      <TextField label="Use case" required multiline minRows={2} value={form.use_case} onChange={(e) => set({ use_case: e.target.value })} slotProps={{ htmlInput: { maxLength: 2000 } }} />
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        {deal.stage_source === "hubspot" || deal.hubspot_deal_id ? (
          <TextField label="Stage" value={form.stage} disabled helperText="Set in HubSpot. It updates when you pull the deal again." />
        ) : (
          <TextField select label="Stage" value={form.stage} onChange={(e) => set({ stage: e.target.value })}>
            {stageOptions.map((stage) => <MenuItem key={stage} value={stage}>{stage}</MenuItem>)}
          </TextField>
        )}
        <TextField label="Milestone" value={form.milestone} onChange={(e) => set({ milestone: e.target.value })} placeholder="e.g. POC sign-off by Friday" slotProps={{ htmlInput: { maxLength: 300 } }} />
      </Box>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <Autocomplete freeSolo options={owners} value={form.owner_name} onInputChange={(_, value) => set({ owner_name: value })} renderInput={(params) => <TextField {...params} label="Owner" />} />
        <TextField label="Owner email" type="email" value={form.owner_email} onChange={(e) => set({ owner_email: e.target.value })} />
      </Box>
      <TextField label="Notes" multiline minRows={3} value={form.notes} onChange={(e) => set({ notes: e.target.value })} helperText="Context the team should know: budget, decision makers, risks." slotProps={{ htmlInput: { maxLength: 8000 } }} />
      <TextField
        label="HubSpot deal ID (optional)"
        value={form.hubspot_deal_id}
        onChange={(e) => set({ hubspot_deal_id: e.target.value })}
        error={!hubspotIdValid}
        helperText={hubspotIdValid ? "The number in the deal's HubSpot address. Leave empty for no link. A new link marks the understanding out of date." : "Use only digits, from the deal's HubSpot address."}
        slotProps={{ htmlInput: { maxLength: 40, inputMode: "numeric" } }}
      />
    </FormDialog>
  );
}

/** Compared the way the API compares: case and extra spaces do not matter. */
const same = (a: string, b: string) => a.trim().toLowerCase().split(/\s+/).join(" ") === (b || "").trim().toLowerCase().split(/\s+/).join(" ");

/** Delete needs the word DELETE typed: it removes the deal with its contacts, tasks and history. */
export function DeleteDealDialog({ open, deal, onClose, onDeleted }: { open: boolean; deal: DealDetail; onClose: () => void; onDeleted: () => void }) {
  const [typed, setTyped] = useState("");
  const [company, setCompany] = useState("");
  const [useCase, setUseCase] = useState("");
  const save = useSave(onDeleted);
  useEffect(() => {
    if (open) {
      setTyped("");
      setCompany("");
      setUseCase("");
      save.setError("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  return (
    <AppDialog
      open={open}
      onClose={() => !save.busy && onClose()}
      title="Delete this opportunity?"
      titleId="delete-deal-title"
      maxWidth="xs"
      actions={
        <>
          <PillButton variant="text" disabled={save.busy} onClick={onClose}>Cancel</PillButton>
          <PillButton variant="danger" disabled={save.busy || typed !== "DELETE" || !same(company, deal.company) || !same(useCase, deal.use_case)} onClick={() => void save.run(() => salesApi.deleteDeal(deal.id, company.trim(), useCase.trim()))}>{save.busy ? "Deleting…" : "Delete"}</PillButton>
        </>
      }
    >
      <Box sx={{ display: "grid", gap: 2 }}>
        {save.error ? <Banner severity="error">{save.error}</Banner> : null}
        <Typography sx={{ ...typography.body, color: color.muted }}>
          <b>{deal.name || deal.company}</b> and its contacts, tasks and activity are deleted for everyone. This cannot be undone. To keep it out of the way instead, archive it.
        </Typography>
        <TextField size="small" label={`Type the company name: ${deal.company}`} value={company} onChange={(e) => setCompany(e.target.value)} autoComplete="off" />
        <Box>
          <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 0.75, overflowWrap: "anywhere" }}>Use case: {deal.use_case}</Typography>
          <TextField size="small" fullWidth label="Type the use case exactly" value={useCase} onChange={(e) => setUseCase(e.target.value)} autoComplete="off" />
        </Box>
        <TextField size="small" label="Type DELETE to confirm" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
      </Box>
    </AppDialog>
  );
}

/* ── Tasks ──────────────────────────────────────────────────────────────────────────────────── */

export function TaskDialog({ open, dealId, task, owners, defaultOwner, onClose, onSaved }: {
  open: boolean; dealId: number; task: SalesTask | null; owners: string[]; defaultOwner: string; onClose: () => void; onSaved: () => void;
}) {
  const initial = () => ({ title: task?.title || "", channel: (task?.channel || "email") as TaskChannel, due_date: task?.due_date || "", owner_name: task ? task.owner_name : defaultOwner, body: task?.body || "" });
  const [form, setForm] = useState(initial);
  const save = useSave(onSaved);
  useEffect(() => {
    if (open) {
      setForm(initial());
      save.setError("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, task?.id]);
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }));
  const submit = () => {
    const body = { title: form.title.trim(), channel: form.channel, due_date: form.due_date || null, owner_name: form.owner_name.trim(), body: form.body };
    void save.run(() => (task ? salesApi.updateTask(task.id, body) : salesApi.addTask(dealId, body)));
  };
  return (
    <FormDialog open={open} title={task ? "Edit task" : "Add task"} id="task-dialog-title" busy={save.busy} error={save.error} ready={Boolean(form.title.trim())} saveLabel={task ? "Save task" : "Add task"} onClose={onClose} onSave={submit}>
      <TextField label="What needs doing" required autoFocus value={form.title} onChange={(e) => set({ title: e.target.value })} placeholder="e.g. Send the security questionnaire" slotProps={{ htmlInput: { maxLength: 300 } }} />
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField select label="Channel" value={form.channel} onChange={(e) => set({ channel: e.target.value as TaskChannel })}>
          {TASK_CHANNELS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
        </TextField>
        <TextField label="Due date" type="date" value={form.due_date} onChange={(e) => set({ due_date: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
      </Box>
      <Autocomplete freeSolo options={owners} value={form.owner_name} onInputChange={(_, value) => set({ owner_name: value })} renderInput={(params) => <TextField {...params} label="Owner" />} />
      <TextField label="Message (optional)" multiline minRows={3} value={form.body} onChange={(e) => set({ body: e.target.value })} helperText="A draft to send. Loop does not send it: a person does." slotProps={{ htmlInput: { maxLength: 8000 } }} />
    </FormDialog>
  );
}

/** Mark a task done, with an optional note on how it went. */
export function CompleteTaskDialog({ task, onClose, onSaved }: { task: SalesTask | null; onClose: () => void; onSaved: () => void }) {
  const [note, setNote] = useState("");
  const save = useSave(onSaved);
  useEffect(() => {
    setNote("");
    save.setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [task?.id]);
  return (
    <FormDialog open={Boolean(task)} title="Mark done" id="complete-task-title" busy={save.busy} error={save.error} ready saveLabel="Mark done" onClose={onClose}
      onSave={() => task && void save.run(() => salesApi.updateTask(task.id, { status: "done", ...(note.trim() ? { note: note.trim() } : {}) }))}>
      <Typography sx={{ ...typography.body }}>{task?.title}</Typography>
      <TextField label="Note (optional)" multiline minRows={2} autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder="What happened, what comes next" slotProps={{ htmlInput: { maxLength: 4000 } }} />
    </FormDialog>
  );
}

/* ── Activity ───────────────────────────────────────────────────────────────────────────────── */

export function InteractionDialog({ open, dealId, onClose, onSaved }: { open: boolean; dealId: number; onClose: () => void; onSaved: () => void }) {
  const [kind, setKind] = useState<InteractionKind>("note");
  const [when, setWhen] = useState("");
  const [text, setText] = useState("");
  const save = useSave(onSaved);
  useEffect(() => {
    if (!open) return;
    setKind("note");
    setWhen(nowInWorkspaceLocal());
    setText("");
    save.setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  return (
    <FormDialog open={open} title="Log interaction" id="interaction-dialog-title" busy={save.busy} error={save.error} ready={Boolean(text.trim() && when)} saveLabel="Log it" onClose={onClose}
      onSave={() => void save.run(() => salesApi.logInteraction(dealId, { kind, occurred_at: workspaceLocalToIso(when), text: text.trim() }))}>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField select label="Kind" value={kind} onChange={(e) => setKind(e.target.value as InteractionKind)}>
          {INTERACTION_KINDS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
        </TextField>
        <TextField label={`When (${zoneLabel()})`} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
      </Box>
      <TextField label="What happened" required multiline minRows={4} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Who you spoke to, what they said, what was agreed" slotProps={{ htmlInput: { maxLength: 8000 } }} />
    </FormDialog>
  );
}

/* ── People ─────────────────────────────────────────────────────────────────────────────────── */

export function ContactDialog({ open, dealId, contact, onClose, onSaved }: { open: boolean; dealId: number; contact: Contact | null; onClose: () => void; onSaved: () => void }) {
  const initial = (): Required<ContactInput> => ({
    name: contact?.name || "", email: contact?.email || "", phone: contact?.phone || "", mobile: contact?.mobile || "", role: contact?.role || "",
    department: contact?.department || "", linkedin: contact?.linkedin || "", whatsapp_consent: Boolean(contact?.whatsapp_consent),
  });
  const [form, setForm] = useState(initial);
  const save = useSave(onSaved);
  useEffect(() => {
    if (open) {
      setForm(initial());
      save.setError("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, contact?.id]);
  const set = (patch: Partial<ContactInput>) => setForm((current) => ({ ...current, ...patch }));
  const submit = () => {
    const body = {
      name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim(), mobile: form.mobile.trim(), role: form.role.trim(),
      department: form.department.trim(), linkedin: form.linkedin.trim(), whatsapp_consent: form.whatsapp_consent,
    };
    void save.run(() => (contact ? salesApi.updateContact(contact.id, body) : salesApi.addContact(dealId, body)));
  };
  return (
    <FormDialog open={open} title={contact ? "Edit contact" : "Add contact"} id="contact-dialog-title" busy={save.busy} error={save.error} ready={Boolean(form.name.trim())} saveLabel={contact ? "Save contact" : "Add contact"} onClose={onClose} onSave={submit}>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField label="Name" required autoFocus value={form.name} onChange={(e) => set({ name: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Role" value={form.role} onChange={(e) => set({ role: e.target.value })} placeholder="e.g. Head of CX" slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Department" value={form.department} onChange={(e) => set({ department: e.target.value })} placeholder="e.g. Operations" slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Email" type="email" value={form.email} onChange={(e) => set({ email: e.target.value })} />
        <TextField label="Phone" type="tel" value={form.phone} onChange={(e) => set({ phone: e.target.value })} slotProps={{ htmlInput: { maxLength: 40 } }} />
        <TextField label="Mobile" type="tel" value={form.mobile} onChange={(e) => set({ mobile: e.target.value })} slotProps={{ htmlInput: { maxLength: 40 } }} />
      </Box>
      <TextField label="LinkedIn" value={form.linkedin} onChange={(e) => set({ linkedin: e.target.value })} placeholder="https://www.linkedin.com/in/…" helperText="A profile link (…/in/…), or leave it empty." slotProps={{ htmlInput: { maxLength: 500 } }} />
      <FormControlLabel
        control={<Checkbox checked={form.whatsapp_consent} onChange={(e) => set({ whatsapp_consent: e.target.checked })} />}
        label="This person agreed to WhatsApp messages"
      />
    </FormDialog>
  );
}
