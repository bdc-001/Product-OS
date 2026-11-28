"use client";

import ContentCopyRoundedIcon from "@mui/icons-material/ContentCopyRounded";
import Box from "@mui/material/Box";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { AppDialog, Banner, PillButton, useToast } from "@/app/ui";
import { color, font } from "@/app/ui/tokens";
import { nowInWorkspaceLocal, salesApi, todayInWorkspace, workspaceLocalToIso, type SalesTask } from "@/lib/sales";
import { zoneLabel } from "@/lib/workspace-time";
import { message } from "./shared";

type Ask = null | "sent" | "done" | "skip" | "snooze";

/** What a person copies to send themselves: the subject (emails) and the message. */
export function copyText(task: SalesTask): string {
  return [task.channel === "email" && task.subject ? `Subject: ${task.subject}` : "", task.body || ""].filter(Boolean).join("\n\n");
}

/** A WhatsApp hand-off: opens the person's own WhatsApp with the draft (they send it; nothing is sent by Loop). */
export function whatsappLink(task: SalesTask): string {
  const phone = (task.recipient_phone || "").replace(/[^\d]/g, "");
  return phone ? `https://wa.me/${phone}?text=${encodeURIComponent(task.body || "")}` : "";
}

/** The step's actions. Every action goes through the server's rules (readiness, history, revision). */
export function StepActions({ task, canManage, revision, onChanged, compact = false }: {
  task: SalesTask; canManage: boolean; revision?: number; onChanged: () => void; compact?: boolean;
}) {
  const toast = useToast();
  const [ask, setAsk] = useState<Ask>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const [day, setDay] = useState("");
  const [sentAt, setSentAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!ask) return;
    setText(ask === "sent" ? copyText(task) : "");
    setNote("");
    setDay(task.due_date && task.due_date >= todayInWorkspace() ? task.due_date : todayInWorkspace());
    setSentAt(nowInWorkspaceLocal());
    setError("");
  }, [ask, task]);

  if (!canManage) return null;
  const open = task.status === "open" || task.status === "reviewed";
  const held = task.status === "held";
  const external = task.kind === "external";
  const reasons = task.readiness || [];
  const ready = open && reasons.length === 0;

  async function event(name: string, extra: { text?: string; note?: string; snooze_to?: string; occurred_at?: string } = {}, done?: string): Promise<boolean> {
    setBusy(true);
    setError("");
    try {
      const current = revision ?? task.deal_revision;
      if (current === undefined || current === null) throw new Error("Reload the page, then try again.");
      await salesApi.taskEvent(task.id, { event: name, ...extra, revision: current });
      if (done) toast(done, { tone: "success" });
      setAsk(null);
      onChanged();
      return true;
    } catch (err) {
      if (ask) setError(message(err));
      else toast(message(err), { tone: "error" });
      return false;
    } finally {
      setBusy(false);
    }
  }
  // The server checks the step first (readiness may have changed since the page loaded); only then is the text
  // copied or WhatsApp opened. Nothing is handed off for a step the server refuses.
  async function copy() {
    if (!(await event("copied"))) return;
    try {
      await navigator.clipboard.writeText(copyText(task));
      toast("Copied. Send it yourself, then report it as sent.", { tone: "success" });
    } catch {
      toast("Copying is blocked in this browser. Select the message and copy it yourself.", { tone: "warning" });
    }
  }
  async function openWhatsApp(link: string) {
    const tab = window.open("", "_blank");  // opened in the click, so the browser does not block it
    if (tab) tab.opener = null;
    if (!(await event("opened"))) {
      tab?.close();
      return;
    }
    if (tab) tab.location.href = link;
    else window.open(link, "_blank", "noopener,noreferrer");
  }

  const why = reasons.length ? reasons.join(" ") : "";
  const wa = external && task.channel === "whatsapp" ? whatsappLink(task) : "";
  return (
    <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", justifyContent: compact ? "flex-end" : "flex-start" }}>
      {open && external && task.status === "open" ? (
        <Tooltip title={why || "Mark the message checked: recipient, copy and conditions."}>
          <span><PillButton size="small" variant="gray" disabled={busy || !ready} onClick={() => void event("review", {}, "Checked.")}>Review</PillButton></span>
        </Tooltip>
      ) : null}
      {open && external && task.channel !== "call" ? (
        <Tooltip title={why || "Copy the message to send it yourself."}>
          <span><PillButton size="small" variant="gray" startIcon={<ContentCopyRoundedIcon />} disabled={busy || !ready} onClick={() => void copy()}>Copy</PillButton></span>
        </Tooltip>
      ) : null}
      {open && wa && ready ? (
        <PillButton size="small" variant="gray" disabled={busy} onClick={() => void openWhatsApp(wa)}>Open WhatsApp</PillButton>
      ) : null}
      {open && external ? <PillButton size="small" disabled={busy} onClick={() => setAsk("sent")}>Report sent</PillButton> : null}
      {(open || held) && (!external || task.origin !== "plan") ? <PillButton size="small" variant={external ? "gray" : "filled"} disabled={busy} onClick={() => setAsk("done")}>Done</PillButton> : null}
      {open || held ? <PillButton size="small" variant="text" disabled={busy} onClick={() => setAsk("skip")}>Skip</PillButton> : null}
      {open || held ? <PillButton size="small" variant="text" disabled={busy} onClick={() => setAsk("snooze")}>Move</PillButton> : null}
      {held || (task.origin !== "plan" && (task.status === "done" || task.status === "skipped")) ? (
        <PillButton size="small" variant="text" disabled={busy} onClick={() => void event("reopen", {}, "Reopened.")}>Reopen</PillButton>
      ) : null}
      <AppDialog open={ask !== null} onClose={() => !busy && setAsk(null)} titleId="step-action-title"
        title={ask === "sent" ? "Report as sent" : ask === "done" ? "Mark done" : ask === "skip" ? "Skip this step" : "Move to another day"}
        actions={<>
          <PillButton variant="text" disabled={busy} onClick={() => setAsk(null)}>Cancel</PillButton>
          <PillButton disabled={busy || (ask === "skip" && !note.trim()) || (ask === "snooze" && !day)}
            onClick={() => void (ask === "sent" ? event("reported_sent", { text, note, occurred_at: sentAt ? workspaceLocalToIso(sentAt) : undefined }, "Reported as sent.")
              : ask === "done" ? event("complete", { note }, "Done.")
                : ask === "skip" ? event("skip", { note }, "Skipped.") : event("snooze", { snooze_to: day, note }, "Moved."))}>
            {busy ? "Saving…" : "Save"}
          </PillButton>
        </>}>
        <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
          {error ? <Banner severity="error">{error}</Banner> : null}
          {ask === "sent" ? (
            <>
              <Typography sx={{ fontSize: font.size.caption, color: color.text }}>Loop never sends messages. Report only what you really sent, as you sent it.</Typography>
              <TextField label="What you sent" multiline minRows={5} value={text} onChange={(e) => setText(e.target.value)} />
              <TextField label={`When you sent it (${zoneLabel()})`} type="datetime-local" value={sentAt} onChange={(e) => setSentAt(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
              <TextField label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
            </>
          ) : ask === "snooze" ? (
            <TextField label="New day" type="date" value={day} onChange={(e) => setDay(e.target.value)} slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: todayInWorkspace() } }} />
          ) : (
            <TextField label={ask === "skip" ? "Why (required)" : "Note (optional)"} required={ask === "skip"} multiline minRows={2} value={note} onChange={(e) => setNote(e.target.value)} />
          )}
          {task.ends_sequence && ask === "done" ? <Banner severity="info">This is the end-of-window decision: marking it done stops further outreach for this deal.</Banner> : null}
        </Box>
      </AppDialog>
    </Box>
  );
}

/** The step's checks in words (why it is not ready yet). */
export function Readiness({ task }: { task: SalesTask }) {
  const reasons = task.readiness || [];
  if (!reasons.length) return null;
  return (
    <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.25, fontSize: font.size.label, color: color.muted }}>
      {reasons.slice(0, 4).map((r) => <li key={r}>{r}</li>)}
    </Box>
  );
}
