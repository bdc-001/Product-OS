"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppDialog, Banner, EmptyState, LoadingBlock, PillButton, StatusChip, useToast, type StatusTone } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, typography } from "@/app/ui/tokens";
import {
  AFFILIATIONS,
  BELIEF_STATES,
  BUYING_ROLES,
  IDENTITIES,
  salesApi,
  workspaceTime,
  type Belief,
  type BeliefState,
  type DealCheck,
  type Citation,
  type Person,
  type PersonInput,
  type Source,
  type Understanding,
} from "@/lib/sales";
import { message } from "../shared";
import { SourceDialog } from "./sources";

const ACTIVE = new Set(["queued", "running"]);
const POLL_MS = 2500;
const STEPS: [string, string][] = [["recover", "Recover context"], ["history", "Read the evidence"], ["understand", "Understand the deal"], ["plan", "Prepare outreach"]];
const STATE_TONE: Record<string, StatusTone> = { strong: "success", partial: "warning", weak: "danger", unknown: "default", not_applicable: "default" };
const STATUS: Record<string, { label: string; tone: StatusTone }> = {
  draft: { label: "Draft: review it", tone: "warning" }, accepted: { label: "Accepted", tone: "success" },
  stale: { label: "Out of date", tone: "danger" }, superseded: { label: "Older version", tone: "default" },
};
const label = (pairs: [string, string][], value: string) => pairs.find(([key]) => key === value)?.[1] || value;

function Cite({ refs, sources, onOpen }: { refs?: Citation[]; sources: Record<string, { title: string }>; onOpen: (id: number) => void }) {
  if (!refs?.length) return null;
  return (
    <Box component="span" sx={{ display: "inline-flex", gap: 0.5, flexWrap: "wrap", ml: 0.5 }}>
      {refs.map((ref, n) => (
        <Tooltip key={`${ref.source_id}-${n}`} title={<><b>{sources[String(ref.source_id)]?.title || "Source"}</b><br />“{ref.quote}”</>}>
          <Link component="button" type="button" onClick={() => onOpen(ref.source_id)} sx={{ fontSize: font.size.label, verticalAlign: "baseline" }}>[{n + 1}]</Link>
        </Tooltip>
      ))}
    </Box>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Box sx={{ display: "grid", gap: 0.5, minWidth: 0 }}>
      <Typography sx={{ ...typography.overline, color: color.muted }}>{title}</Typography>
      <Box sx={{ fontSize: font.size.body, color: color.text, overflowWrap: "anywhere" }}>{children}</Box>
    </Box>
  );
}

function BeliefCell({ belief, sources, onOpen, onEdit }: { belief?: Belief; sources: Record<string, { title: string }>; onOpen: (id: number) => void; onEdit?: () => void }) {
  if (!belief) return <Typography sx={{ fontSize: font.size.label, color: color.muted }}>—</Typography>;
  const detail = [belief.missing && `Missing: ${belief.missing}`, belief.contradiction && `Against it: ${belief.contradiction}`,
    belief.intervention && `Next: ${belief.intervention}`, belief.reason && `Reason: ${belief.reason}`].filter(Boolean).join(" · ");
  return (
    <Box sx={{ display: "grid", gap: 0.25 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.25 }}>
        <Tooltip title={detail || BELIEF_STATES[belief.state]}><span><StatusChip label={BELIEF_STATES[belief.state]} tone={STATE_TONE[belief.state]} /></span></Tooltip>
        {onEdit ? (
          <Tooltip title="Set this belief">
            <IconButton size="small" aria-label="Set this belief" onClick={onEdit}><EditOutlinedIcon sx={{ fontSize: 16 }} /></IconButton>
          </Tooltip>
        ) : null}
      </Box>
      {belief.confidence ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Confidence: {belief.confidence}</Typography> : null}
      {belief.set_by ? <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>Set by {belief.set_by}</Typography> : null}
      {belief.evidence.length ? <Cite refs={belief.evidence} sources={sources} onOpen={onOpen} /> : null}
    </Box>
  );
}

const EVIDENCE_STATES: BeliefState[] = ["strong", "partial", "weak"];
const MAX_EVIDENCE = 5;

/** A person sets a belief: the state, a reason, and the exact words from accepted evidence it rests on. */
function BeliefDialog({ dealId, target, onClose, onSaved }: {
  dealId: number; target: { belief: Belief; dimension: string; person: string } | null; onClose: () => void; onSaved: () => void;
}) {
  const [state, setState] = useState<BeliefState>("unknown");
  const [reason, setReason] = useState("");
  const [evidence, setEvidence] = useState<Citation[]>([]);
  const [accepted, setAccepted] = useState<Source[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const belief = target?.belief;
  useEffect(() => {
    if (!belief) return;
    setState(belief.state);
    setReason(belief.reason || "");
    setEvidence(belief.evidence.map((e) => ({ source_id: e.source_id, quote: e.quote })));
    setError("");
    salesApi.sources(dealId, { status: "accepted", limit: 100 }).then((page) => setAccepted(page.sources)).catch((err) => { setAccepted([]); setError(message(err)); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [belief, dealId]);
  const needsEvidence = EVIDENCE_STATES.includes(state);
  const filled = evidence.filter((e) => e.source_id && e.quote.trim().length >= 8);
  const problem = needsEvidence && !filled.length
    ? "Add at least one quote from an accepted source."
    : state === "not_applicable" && reason.trim().length < 10 ? "Say why it does not apply (10 characters or more)." : "";
  const setItem = (index: number, patch: Partial<Citation>) => setEvidence((list) => list.map((item, n) => (n === index ? { ...item, ...patch } : item)));
  async function save() {
    if (!belief?.id) return;
    setBusy(true);
    setError("");
    try {
      await salesApi.setBelief(belief.id, { state, reason: reason.trim(), evidence: needsEvidence ? filled.map((e) => ({ source_id: e.source_id, quote: e.quote.trim() })) : filled });
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open={Boolean(target)} onClose={() => !busy && onClose()} title={target ? `${target.dimension}: ${target.person}` : "Set belief"} titleId="belief-dialog-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy || Boolean(problem) || !belief?.id} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
          Strong, partial and weak need the customer&apos;s exact words from an accepted source. The next understanding keeps what you set.
        </Typography>
        <TextField select label="State" value={state} onChange={(e) => setState(e.target.value as BeliefState)}>
          {(Object.keys(BELIEF_STATES) as BeliefState[]).map((key) => <MenuItem key={key} value={key}>{BELIEF_STATES[key]}</MenuItem>)}
        </TextField>
        <TextField label={state === "not_applicable" ? "Why it does not apply" : "Reason (optional)"} required={state === "not_applicable"} multiline minRows={2} value={reason} onChange={(e) => setReason(e.target.value)} slotProps={{ htmlInput: { maxLength: 2000 } }} />
        <Box sx={{ display: "grid", gap: 1.5 }}>
          <Typography sx={{ ...typography.overline, color: color.muted }}>Evidence</Typography>
          {accepted === null ? <LoadingBlock rows={1} height={40} label="Loading the sources" /> : !accepted.length ? (
            <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>This deal has no accepted sources yet.</Typography>
          ) : null}
          {evidence.map((item, index) => (
            <Box key={index} sx={{ display: "grid", gap: 1, p: 1.25, borderRadius: radii.md, border: `1px solid ${color.hairline}` }}>
              <TextField select size="small" label="Source" value={accepted?.some((src) => src.id === item.source_id) ? item.source_id : ""} onChange={(e) => setItem(index, { source_id: Number(e.target.value) })}>
                {(accepted || []).map((src) => <MenuItem key={src.id} value={src.id}>{src.title || src.provider_label}{src.occurred_at ? ` · ${workspaceTime(src.occurred_at)}` : ""}</MenuItem>)}
              </TextField>
              <TextField size="small" label="Quote (word for word)" multiline minRows={2} value={item.quote} onChange={(e) => setItem(index, { quote: e.target.value })} helperText="Copy the exact words from the source (8 to 400 characters)." slotProps={{ htmlInput: { maxLength: 400 } }} />
              <Box><PillButton size="small" variant="text" onClick={() => setEvidence((list) => list.filter((_, n) => n !== index))}>Remove</PillButton></Box>
            </Box>
          ))}
          {accepted?.length && evidence.length < MAX_EVIDENCE ? (
            <Box><PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} onClick={() => setEvidence((list) => [...list, { source_id: accepted[0].id, quote: "" }])}>Add a quote</PillButton></Box>
          ) : null}
        </Box>
        {problem ? <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>{problem}</Typography> : null}
      </Box>
    </AppDialog>
  );
}

function linkedinHref(value: string): string {
  const text = (value || "").trim();
  return /^https:\/\/([\w-]+\.)?linkedin\.com\//i.test(text) ? text : "";
}

/** A person's phone, LinkedIn and WhatsApp consent, under their name. */
function PersonContact({ person }: { person: Person }) {
  const linkedin = linkedinHref(person.linkedin);
  const consent = person.whatsapp_consent === undefined ? "" : person.whatsapp_consent ? "Agreed to WhatsApp messages" : "No WhatsApp consent";
  if (!person.phone && !linkedin && !consent) return null;
  return (
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", fontSize: font.size.label, color: color.muted }}>
      {person.phone ? <Link href={`tel:${person.phone.replace(/[^\d+]/g, "")}`} sx={{ color: color.text }}>{person.phone}</Link> : null}
      {linkedin ? <Link href={linkedin} target="_blank" rel="noreferrer" sx={{ color: color.text }}>LinkedIn</Link> : null}
      {consent ? <Box component="span">{consent}</Box> : null}
    </Box>
  );
}

function PersonDialog({ open, dealId, person, onClose, onSaved }: { open: boolean; dealId: number; person: Person | null; onClose: () => void; onSaved: () => void }) {
  const blank: PersonInput = { name: "", email: "", phone: "", linkedin: "", whatsapp_consent: false, role: "", affiliation: "customer", buying_role: "unknown", identity: "unconfirmed", priorities: "", concerns: "", restrictions: "", relationship_owner: "" };
  const [form, setForm] = useState<PersonInput>(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    setForm(person ? { name: person.name, email: person.email, phone: person.phone, linkedin: person.linkedin, whatsapp_consent: Boolean(person.whatsapp_consent), role: person.role, affiliation: person.affiliation, buying_role: person.buying_role,
      identity: person.identity, priorities: person.priorities, concerns: person.concerns, restrictions: person.restrictions, relationship_owner: person.relationship_owner } : blank);
    setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, person?.id]);
  const set = (patch: PersonInput) => setForm((current) => ({ ...current, ...patch }));
  async function save() {
    setBusy(true);
    setError("");
    try {
      if (person) await salesApi.updatePerson(person.id, form);
      else await salesApi.addPerson(dealId, { ...form, name: (form.name || "").trim() });
      onSaved();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog open={open} onClose={() => !busy && onClose()} title={person ? `Edit ${person.name}` : "Add a person"} titleId="person-dialog-title"
      actions={<><PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton><PillButton disabled={busy || !(form.name || "").trim()} onClick={() => void save()}>{busy ? "Saving…" : "Save"}</PillButton></>}>
      <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>What you change here is kept: a later understanding never overwrites it.</Typography>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
          <TextField label="Name" required value={form.name || ""} onChange={(e) => set({ name: e.target.value })} />
          <TextField label="Email" value={form.email || ""} onChange={(e) => set({ email: e.target.value })} />
          <TextField label="Phone" type="tel" value={form.phone || ""} onChange={(e) => set({ phone: e.target.value })} slotProps={{ htmlInput: { maxLength: 40 } }} />
          <TextField label="LinkedIn" value={form.linkedin || ""} onChange={(e) => set({ linkedin: e.target.value })} placeholder="https://www.linkedin.com/in/…" helperText="A profile link (…/in/…), or leave it empty." slotProps={{ htmlInput: { maxLength: 500 } }} />
          <TextField label="Job title" value={form.role || ""} onChange={(e) => set({ role: e.target.value })} />
          <TextField select label="Side" value={form.affiliation || "unknown"} onChange={(e) => set({ affiliation: e.target.value as Person["affiliation"] })}>
            {AFFILIATIONS.map(([v, l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}
          </TextField>
          <TextField select label="Buying role" value={form.buying_role || "unknown"} disabled={form.affiliation === "own_team"} onChange={(e) => set({ buying_role: e.target.value })}>
            {BUYING_ROLES.map(([v, l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}
          </TextField>
          <TextField select label="Identity" value={form.identity || "unconfirmed"} onChange={(e) => set({ identity: e.target.value as Person["identity"] })}>
            {IDENTITIES.map(([v, l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}
          </TextField>
        </Box>
        <TextField label="Priorities" multiline minRows={2} value={form.priorities || ""} onChange={(e) => set({ priorities: e.target.value })} />
        <TextField label="Concerns" multiline minRows={2} value={form.concerns || ""} onChange={(e) => set({ concerns: e.target.value })} />
        <TextField label="Restrictions (who not to contact, when, how)" multiline minRows={2} value={form.restrictions || ""} onChange={(e) => set({ restrictions: e.target.value })} />
        <TextField label="Relationship owner on our side" value={form.relationship_owner || ""} onChange={(e) => set({ relationship_owner: e.target.value })} />
        <FormControlLabel control={<Checkbox checked={Boolean(form.whatsapp_consent)} onChange={(e) => set({ whatsapp_consent: e.target.checked })} />} label="This person agreed to WhatsApp messages" />
      </Box>
    </AppDialog>
  );
}

/** Deal page → Deal understanding: Prepare deal, the checked understanding with its sources, people and beliefs. */
export function UnderstandingCard({ dealId, canManage, onChanged }: { dealId: number; canManage: boolean; onChanged: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<Understanding | null>(null);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [viewing, setViewing] = useState<number | null>(null);
  const [editing, setEditing] = useState<{ person: Person | null } | null>(null);
  const [showPast, setShowPast] = useState(false);
  const [beliefTarget, setBeliefTarget] = useState<{ belief: Belief; dimension: string; person: string } | null>(null);
  const wasRunning = useRef(false);
  const changed = useRef(onChanged);
  changed.current = onChanged; // the parent may pass a new function each render; the timers must not restart

  const [checks, setChecks] = useState<{ checks: DealCheck[]; run: Understanding["run"] } | null>(null);
  const load = useCallback(async () => {
    try {
      const [understanding, checkView] = await Promise.all([salesApi.understanding(dealId, version), salesApi.checks(dealId)]);
      setData(understanding);
      setChecks(checkView);
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, [dealId, version]);
  useEffect(() => { void load(); }, [load]);

  const checking = Boolean(checks?.run && ACTIVE.has(checks.run.status));
  const running = Boolean(data?.run && ACTIVE.has(data.run.status)) || checking;
  // The work running now (a check runs its own preparation inside it): its steps and its Stop.
  const activeRun = checking ? checks?.run : data?.run;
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

  async function act(action: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await action();
      if (done) toast(done, { tone: "success" });
      await load();
    } catch (err) {
      const text = message(err);
      if (!/AI models/i.test(text)) toast(text, { tone: "error" }); // the shell already shows the AI setup prompt
    } finally {
      setBusy(false);
    }
  }

  const a = data?.assessment;
  const sources = a?.sources || {};
  const people = useMemo(() => (data?.people || []).filter((p) => showPast || p.current), [data, showPast]);
  const customers = people.filter((p) => p.affiliation !== "own_team");
  const team = people.filter((p) => p.affiliation === "own_team");
  const believers = customers.filter((p) => a?.beliefs.some((b) => b.person_id === p.id));
  const beliefFor = (personId: number | null, dimension: string) => a?.beliefs.find((b) => b.person_id === personId && b.dimension === dimension);
  const steps = activeRun?.steps || {};
  // Only the latest version's beliefs with an id can be set (older versions are kept as they were).
  const editBelief = (belief: Belief | undefined, dimension: string, person: string) =>
    canManage && !version && belief?.id ? () => setBeliefTarget({ belief, dimension, person }) : undefined;
  const status = a ? STATUS[a.status] : null;

  return (
    <Box component="section" sx={{ borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: { xs: 2, md: 2.5 }, py: 1.5, borderBottom: `1px solid ${color.hairline}`, flexWrap: "wrap" }}>
        <AutoAwesomeOutlinedIcon sx={{ fontSize: 20, color: color.muted }} />
        <Typography component="h3" sx={{ ...typography.subheading, flex: 1, minWidth: 0 }}>Deal understanding</Typography>
        {status ? <StatusChip label={`v${a!.version} · ${status.label}`} tone={status.tone} /> : null}
        {data && data.versions.length > 1 ? (
          <TextField select size="small" value={version} onChange={(e) => setVersion(Number(e.target.value))} sx={{ minWidth: 130 }} slotProps={{ htmlInput: { "aria-label": "Version" } }}>
            <MenuItem value={0}>Latest</MenuItem>
            {data.versions.map((v) => <MenuItem key={v.id} value={v.version}>Version {v.version}</MenuItem>)}
          </TextField>
        ) : null}
        {canManage ? (
          running ? (
            <PillButton size="small" variant="gray" disabled={busy || Boolean(activeRun?.cancel_requested)} onClick={() => void act(() => salesApi.stopDeal(dealId))}>
              {activeRun?.cancel_requested ? "Stopping…" : checking ? "Stop the check" : "Stop"}
            </PillButton>
          ) : (
            <>
              {a?.status === "draft" && !version ? <PillButton size="small" variant="gray" disabled={busy} onClick={() => void act(() => salesApi.acceptAssessment(a.id), "Understanding accepted.")}>Accept</PillButton> : null}
              {a ? <PillButton size="small" variant="gray" disabled={busy} onClick={() => void act(() => salesApi.checkDeal(dealId), "Checking for news…")}>Check for news</PillButton> : null}
              {data?.run?.status === "failed" ? (
                <Tooltip title="Keep the evidence already read and write the understanding and outreach again.">
                  <span><PillButton size="small" variant="gray" disabled={busy} onClick={() => void act(() => salesApi.prepare(dealId, "understand"))}>Retry from understanding</PillButton></span>
                </Tooltip>
              ) : null}
              <PillButton size="small" disabled={busy} onClick={() => void act(() => salesApi.prepare(dealId, "all"))}>{a ? "Prepare again" : "Prepare deal"}</PillButton>
            </>
          )
        ) : null}
      </Box>
      <Box sx={{ p: { xs: 2, md: 2.5 }, display: "grid", gap: 2.5, minWidth: 0 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {running ? (
          <Box role="status" sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            {STEPS.map(([key, text]) => {
              const s = steps[key]?.status || "waiting";
              return <StatusChip key={key} label={`${text}: ${s === "done" ? "done" : s === "running" || s === "saving" ? "working" : s === "retrying" ? "retrying" : "waiting"}`} tone={s === "done" ? "success" : s === "running" || s === "saving" || s === "retrying" ? "info" : "default"} />;
            })}
          </Box>
        ) : null}
        {data?.run?.status === "failed" && !running ? <Banner severity="error">The last preparation stopped: {data.run.error || "unknown error"}</Banner> : null}
        {checking ? <Banner severity="info">Checking for new meetings, recordings and emails…</Banner> : null}
        {!checking && checks?.checks[0] ? (
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
            Last check {relativeTime(checks.checks[0].created_at)}: {checks.checks[0].summary}
          </Typography>
        ) : null}
        {data && !data.has_conversation ? (
          <Banner severity="info">Add a conversation first: a recording, an email, an uploaded transcript or a note of what the customer said. Invites and CRM fields alone cannot show what the customer thinks.</Banner>
        ) : null}
        {a?.status === "stale" ? <Banner severity="warning">{a.stale_reason || "The evidence changed."} Prepare again to bring it up to date.</Banner> : null}
        {data?.issues.length ? (
          <Banner severity="warning">{data.issues.map((i) => `${i.ticket} (${i.step}, ${i.occurrences}×): ${i.message}`).join(" · ")}</Banner>
        ) : null}
        {!data ? <LoadingBlock /> : !a ? (
          <EmptyState compact title="Not prepared yet">Prepare deal searches the sources, reads the evidence and writes who is involved, what they believe and what is still unknown. Every point links to the exact words it rests on.</EmptyState>
        ) : (
          <>
            <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "minmax(0,1fr)", md: "repeat(2, minmax(0,1fr))" } }}>
              <Block title="Decision">{a.decision || "Unknown"}</Block>
              <Block title="Next milestone">{a.milestone || "Unknown"}</Block>
              <Block title="Thesis">{a.thesis || "Unknown"}</Block>
              <Block title="Relationship">{a.relationship_state || "Unknown"}</Block>
              <Block title="Commercials">{a.commercials.text || "Unknown"}<Cite refs={a.commercials.evidence} sources={sources} onOpen={setViewing} /></Block>
              {a.unknowns.length ? <Block title="Still unknown"><Box component="ul" sx={{ m: 0, pl: 2.5 }}>{a.unknowns.map((u) => <li key={u}>{u}</li>)}</Box></Block> : null}
            </Box>
            {a.risks.length ? (
              <Block title="Risks">
                <Box component="ul" sx={{ m: 0, pl: 0, listStyle: "none", display: "grid", gap: 0.75 }}>
                  {a.risks.map((r) => (
                    <li key={r.text}><StatusChip label={r.severity} tone={r.severity === "high" ? "danger" : r.severity === "medium" ? "warning" : "default"} /> {r.text}<Cite refs={r.evidence} sources={sources} onOpen={setViewing} /></li>
                  ))}
                </Box>
              </Block>
            ) : null}

            <Box sx={{ display: "grid", gap: 1 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                <Typography sx={{ ...typography.overline, color: color.muted, flex: 1 }}>People</Typography>
                {(data.people || []).some((p) => !p.current) ? <PillButton size="small" variant="text" onClick={() => setShowPast((v) => !v)}>{showPast ? "Hide people no longer found" : "Show people no longer found"}</PillButton> : null}
                {canManage ? <PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} onClick={() => setEditing({ person: null })}>Add person</PillButton> : null}
              </Box>
              {[["Customer side", customers], ["Our team", team]].map(([title, list]) => (list as Person[]).length ? (
                <Box key={title as string} sx={{ display: "grid", gap: 0.75 }}>
                  <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: color.muted }}>{title as string}</Typography>
                  {(list as Person[]).map((p) => (
                    <Box key={p.id} sx={{ display: "flex", gap: 1, alignItems: "flex-start", p: 1, borderRadius: radii.md, bgcolor: color.hoverFill, opacity: p.current ? 1 : 0.75 }}>
                      <Box sx={{ flex: 1, minWidth: 0 }}>
                        <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, overflowWrap: "anywhere" }}>
                          {p.name}{p.role ? <Box component="span" sx={{ fontWeight: font.weight.regular, color: color.muted }}> · {p.role}</Box> : null}
                        </Typography>
                        <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
                          {p.affiliation !== "own_team" ? `${label(BUYING_ROLES, p.buying_role)} · ` : ""}{label(IDENTITIES, p.identity)}{p.email ? ` · ${p.email}` : ""}{p.edited_fields.length ? " · edited by a person" : ""}{p.current ? "" : " · no longer found"}
                        </Typography>
                        <PersonContact person={p} />
                        {p.priorities ? <Typography sx={{ fontSize: font.size.label }}>Priorities: {p.priorities}</Typography> : null}
                        {p.concerns ? <Typography sx={{ fontSize: font.size.label }}>Concerns: {p.concerns}</Typography> : null}
                        {p.restrictions ? <Typography sx={{ fontSize: font.size.label, color: color.danger }}>Restrictions: {p.restrictions}</Typography> : null}
                        <Cite refs={p.evidence} sources={sources} onOpen={setViewing} />
                      </Box>
                      {canManage ? <IconButton size="small" aria-label={`Edit ${p.name}`} onClick={() => setEditing({ person: p })}><EditOutlinedIcon fontSize="small" /></IconButton> : null}
                    </Box>
                  ))}
                </Box>
              ) : null)}
            </Box>

            <Box sx={{ display: "grid", gap: 1, minWidth: 0 }}>
              <Typography sx={{ ...typography.overline, color: color.muted }}>Beliefs</Typography>
              <Box sx={{ overflowX: "auto" }}>
                <Box component="table" sx={{ borderCollapse: "collapse", minWidth: 640, width: "100%", "& td, & th": { p: 0.75, borderBottom: `1px solid ${color.hairline}`, textAlign: "left", verticalAlign: "top", fontSize: font.size.label } }}>
                  <thead><tr><th>Dimension</th><th>Account</th>{believers.map((p) => <th key={p.id}>{p.name}</th>)}</tr></thead>
                  <tbody>
                    {data.dimensions.map((d) => (
                      <tr key={d.id}>
                        <th scope="row" style={{ fontWeight: 600 }}>{d.label}</th>
                        <td><BeliefCell belief={beliefFor(null, d.id)} sources={sources} onOpen={setViewing} onEdit={editBelief(beliefFor(null, d.id), d.label, "Account")} /></td>
                        {believers.map((p) => <td key={p.id}><BeliefCell belief={beliefFor(p.id, d.id)} sources={sources} onOpen={setViewing} onEdit={editBelief(beliefFor(p.id, d.id), d.label, p.name)} /></td>)}
                      </tr>
                    ))}
                  </tbody>
                </Box>
              </Box>
            </Box>

            {a.timeline.length ? (
              <Block title="Timeline">
                <Box component="ol" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.5 }}>
                  {a.timeline.map((t, n) => <li key={n}>{t.day ? `${t.day}: ` : ""}{t.text}{t.source_id ? <Cite refs={[{ source_id: t.source_id, quote: t.quote }]} sources={sources} onOpen={setViewing} /> : null}</li>)}
                </Box>
              </Block>
            ) : null}
            {a.facts.length ? (
              <Block title="Facts">
                <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.5 }}>
                  {a.facts.map((f, n) => <li key={n}>{f.text}{f.category !== "explicit" ? <Box component="span" sx={{ color: color.muted }}> ({f.category.replace("_", " ")})</Box> : null}{f.source_id ? <Cite refs={[{ source_id: f.source_id, quote: f.quote }]} sources={sources} onOpen={setViewing} /> : null}</li>)}
                </Box>
              </Block>
            ) : null}
            <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
              Written {relativeTime(a.created_at)} from {a.coverage.sources ?? 0} sources{a.coverage.digest ? " (long evidence was digested)" : ""}
              {a.coverage.dropped ? `; ${a.coverage.dropped} unsupported point(s) were left out` : ""}{a.accepted_at ? `; accepted ${workspaceTime(a.accepted_at)}` : ""}.
            </Typography>
          </>
        )}
      </Box>
      <SourceDialog sourceId={viewing} onClose={() => setViewing(null)} />
      <BeliefDialog dealId={dealId} target={beliefTarget} onClose={() => setBeliefTarget(null)} onSaved={() => { setBeliefTarget(null); toast("Belief saved.", { tone: "success" }); void load(); changed.current(); }} />
      <PersonDialog open={editing !== null} dealId={dealId} person={editing?.person || null} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void load(); changed.current(); }} />
    </Box>
  );
}
