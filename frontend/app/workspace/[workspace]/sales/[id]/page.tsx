"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowBackRoundedIcon from "@mui/icons-material/ArrowBackRounded";
import BusinessCenterOutlinedIcon from "@mui/icons-material/BusinessCenterOutlined";
import CheckCircleRoundedIcon from "@mui/icons-material/CheckCircleRounded";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import ForumOutlinedIcon from "@mui/icons-material/ForumOutlined";
import HistoryRoundedIcon from "@mui/icons-material/HistoryRounded";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import PeopleOutlineRoundedIcon from "@mui/icons-material/PeopleOutlineRounded";
import RadioButtonUncheckedRoundedIcon from "@mui/icons-material/RadioButtonUncheckedRounded";
import TaskAltOutlinedIcon from "@mui/icons-material/TaskAltOutlined";
import Box from "@mui/material/Box";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useRefresh } from "@/app/refresh";
import { Banner, EmptyState, LoadMore, LoadingBlock, PageBody, PillButton, StatusChip, useConfirm, useToast } from "@/app/ui";
import { parseUtc, relativeTime } from "@/app/ui/platform";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { useWsHref } from "@/lib/paths";
import { channelLabel, formatDay, workspaceTime, interactionLabel, salesApi, type Contact, type DealDetail, type DealHistoryEvent, type SalesOverview, type SalesTask } from "@/lib/sales";
import { DueText, Field, StageChip, message } from "../shared";
import { SourcesCard } from "./sources";
import { UnderstandingCard } from "./understanding";
import { OutreachCard } from "./outreach";
import { CompleteTaskDialog, ContactDialog, DeleteDealDialog, EditDealDialog, InteractionDialog, TaskDialog } from "./dialogs";
import { workspaceLocale } from "@/lib/workspace-time";

const iconButton = { border: `1px solid ${color.hairline}`, borderRadius: radii.md, width: 36, height: 36 } as const;

/** A card on the deal page: a title, an optional action and its body. */
function Card({ title, icon: Icon, action, children }: { title: string; icon?: typeof TaskAltOutlinedIcon; action?: ReactNode; children: ReactNode }) {
  return (
    <Box component="section" sx={{ borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: { xs: 2, md: 2.5 }, py: 1.5, borderBottom: `1px solid ${color.hairline}`, flexWrap: "wrap" }}>
        {Icon ? <Icon sx={{ fontSize: 20, color: color.muted }} /> : null}
        <Typography component="h3" sx={{ ...typography.subheading, flex: 1, minWidth: 0 }}>{title}</Typography>
        {action}
      </Box>
      <Box sx={{ p: { xs: 2, md: 2.5 }, minWidth: 0 }}>{children}</Box>
    </Box>
  );
}

/** Links typed by people: only http(s) is opened, and a bare `linkedin.com/...` gets https. */
function safeUrl(value: string): string {
  const text = (value || "").trim();
  if (!text) return "";
  if (/^https?:\/\//i.test(text)) return text;
  if (/^[\w.-]+\.[a-z]{2,}(\/|$)/i.test(text)) return `https://${text}`;
  return "";
}

function amountText(amount: string | number | null | undefined, currency: string): string {
  if (amount === null || amount === undefined || amount === "") return "";
  const number = typeof amount === "number" ? amount : Number(amount);
  const value = Number.isFinite(number) ? number.toLocaleString(workspaceLocale()) : String(amount);
  return currency ? `${currency} ${value}` : value;
}

function byDue(a: SalesTask, b: SalesTask) {
  if (a.due_date === b.due_date) return a.id - b.id;
  if (!a.due_date) return 1;
  if (!b.due_date) return -1;
  return a.due_date < b.due_date ? -1 : 1;
}

function TaskRow({ task, canManage, onToggle, onEdit, onSkip, onReopen, onDelete }: {
  task: SalesTask; canManage: boolean; onToggle: () => void; onEdit: () => void; onSkip: () => void; onReopen: () => void; onDelete: () => void;
}) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const done = task.status === "done";
  const skipped = task.status === "skipped";
  const closed = done || skipped;
  const pick = (action: () => void) => () => {
    setAnchor(null);
    action();
  };
  return (
    <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1, py: 1.25, borderBottom: `1px solid ${color.hairline}`, "&:last-child": { borderBottom: 0 } }}>
      <Tooltip title={!canManage ? "" : done ? "Mark not done" : "Mark done"}>
        <span>
          <IconButton size="small" disabled={!canManage} onClick={onToggle} aria-label={done ? `Mark ${task.title} not done` : `Mark ${task.title} done`} sx={{ mt: -0.25, color: done ? color.success : color.control }}>
            {done ? <CheckCircleRoundedIcon fontSize="small" /> : <RadioButtonUncheckedRoundedIcon fontSize="small" />}
          </IconButton>
        </span>
      </Tooltip>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium, color: closed ? color.muted : color.text, textDecoration: done ? "line-through" : "none", overflowWrap: "anywhere" }}>{task.title}</Typography>
        <Box sx={{ display: "flex", gap: 0.75, alignItems: "center", flexWrap: "wrap", mt: 0.25, fontSize: font.size.label, color: color.muted }}>
          <Box component="span">{channelLabel(task.channel)}</Box>
          <Box component="span">·</Box>
          {closed ? (
            <Box component="span">{skipped ? "Skipped" : "Done"}{task.completed_at ? ` ${workspaceTime(task.completed_at)}` : ""}</Box>
          ) : (
            <DueText day={task.due_date} />
          )}
          {task.owner_name ? <><Box component="span">·</Box><Box component="span">{task.owner_name}</Box></> : null}
        </Box>
        {task.body ? <Typography sx={{ mt: 0.75, fontSize: font.size.caption, color: color.muted, whiteSpace: "pre-wrap", overflowWrap: "anywhere", display: "-webkit-box", WebkitLineClamp: 4, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{task.body}</Typography> : null}
        {task.note ? <Typography sx={{ mt: 0.75, fontSize: font.size.caption, color: color.text, overflowWrap: "anywhere" }}><Box component="span" sx={{ color: color.muted }}>Note: </Box>{task.note}</Typography> : null}
      </Box>
      {canManage ? (
        <>
          <IconButton size="small" aria-label={`More actions for ${task.title}`} aria-haspopup="menu" onClick={(event) => setAnchor(event.currentTarget)}>
            <MoreHorizRoundedIcon fontSize="small" />
          </IconButton>
          <Menu anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
            <MenuItem onClick={pick(onEdit)}>Edit</MenuItem>
            {closed ? <MenuItem onClick={pick(onReopen)}>Reopen</MenuItem> : <MenuItem onClick={pick(onSkip)}>Skip</MenuItem>}
            <Divider />
            <MenuItem onClick={pick(onDelete)} sx={{ color: color.danger }}>Delete</MenuItem>
          </Menu>
        </>
      ) : null}
    </Box>
  );
}

function ContactRow({ contact, canManage, onEdit, onRemove }: { contact: Contact; canManage: boolean; onEdit: () => void; onRemove: () => void }) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const linkedin = safeUrl(contact.linkedin);
  const roleLine = [contact.role, contact.department].filter(Boolean).join(" · ");
  return (
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-start", py: 1.25, borderBottom: `1px solid ${color.hairline}`, "&:last-child": { borderBottom: 0 } }}>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, overflowWrap: "anywhere" }}>{contact.name}</Typography>
          {contact.removed_from_crm ? (
            <Tooltip title="This person is no longer on the deal in HubSpot.">
              <span><StatusChip label="Left HubSpot" tone="warning" /></span>
            </Tooltip>
          ) : null}
        </Box>
        {roleLine ? <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{roleLine}</Typography> : null}
        <Box sx={{ display: "grid", gap: 0.25, mt: 0.5, fontSize: font.size.caption }}>
          {contact.email ? <Link href={`mailto:${contact.email}`} sx={{ color: color.text, overflowWrap: "anywhere", width: "fit-content" }}>{contact.email}</Link> : null}
          {contact.phone ? <Link href={`tel:${contact.phone.replace(/[^\d+]/g, "")}`} sx={{ color: color.text, width: "fit-content" }}>{contact.phone}</Link> : null}
          {contact.mobile ? <Link href={`tel:${contact.mobile.replace(/[^\d+]/g, "")}`} sx={{ color: color.text, width: "fit-content" }}>{contact.mobile} (mobile)</Link> : null}
          <Box component="span" sx={{ color: color.muted }}>{contact.whatsapp_consent ? "Agreed to WhatsApp messages" : "No WhatsApp consent"}</Box>
          {linkedin ? (
            <Link href={linkedin} target="_blank" rel="noreferrer" sx={{ color: color.text, display: "inline-flex", alignItems: "center", gap: 0.5, width: "fit-content" }}>
              LinkedIn <OpenInNewRoundedIcon sx={{ fontSize: 14 }} />
            </Link>
          ) : null}
        </Box>
      </Box>
      {canManage ? (
        <>
          <IconButton size="small" aria-label={`More actions for ${contact.name}`} aria-haspopup="menu" onClick={(event) => setAnchor(event.currentTarget)}>
            <MoreHorizRoundedIcon fontSize="small" />
          </IconButton>
          <Menu anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
            <MenuItem onClick={() => { setAnchor(null); onEdit(); }}>Edit</MenuItem>
            <MenuItem onClick={() => { setAnchor(null); onRemove(); }} sx={{ color: color.danger }}>Remove</MenuItem>
          </Menu>
        </>
      ) : null}
    </Box>
  );
}

/* ── History (the deal's decision trail) ─────────────────────────────────────────────────────── */

const HISTORY_LABELS: Record<string, string> = {
  deal_edited: "Edited the deal",
  crm_link_changed: "Changed the HubSpot link",
  contact_added: "Added a contact",
  contact_edited: "Edited a contact",
  deal_deleted: "Deleted the deal",
  person_edited: "Edited a person",
  belief_set: "Set a belief",
  understanding_accepted: "Accepted the understanding",
  outcome_recorded: "Logged an outcome",
  batch_continued: "Reported the batch and asked for the next one",
  plan_settings_changed: "Changed the plan settings",
  outreach_resumed: "Started outreach again",
};

const BELIEF_STATES: Record<string, string> = { strong: "strong", partial: "partial", weak: "weak", unknown: "unknown", not_applicable: "not applicable" };
const OUTCOMES: Record<string, string> = { reply: "a reply", conversation: "a conversation", no_response: "no response", defer: "deferred",
  opt_out: "opted out", rejected: "rejected" };
const plain = (value: string) => value.replace(/_/g, " ");

/** "plan_settings_changed" → "Plan settings changed": a readable label for actions this page does not know yet. */
function actionLabel(action: string): string {
  if (HISTORY_LABELS[action]) return HISTORY_LABELS[action];
  const words = action.replace(/^sales\./, "").replace(/[._]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "Change";
}

const fieldNames = (value: unknown) =>
  (Array.isArray(value) ? value : []).map((field) => String(field).replace(/_/g, " ")).filter(Boolean).join(", ");

/** One plain-language line for an event's detail ("" when there is nothing to add). */
function historyDetail(action: string, detail: Record<string, unknown>): string {
  const text = (key: string) => (typeof detail[key] === "string" ? (detail[key] as string) : "");
  const consent = typeof detail.whatsapp_consent === "boolean" ? (detail.whatsapp_consent ? "agreed to WhatsApp messages" : "no WhatsApp consent") : "";
  switch (action) {
    case "deal_edited":
      return fieldNames(detail.fields) ? `Changed: ${fieldNames(detail.fields)}.` : "";
    case "crm_link_changed": {
      const from = text("from");
      const to = text("to");
      if (!to) return from ? `Removed the link to HubSpot deal ${from}.` : "";
      return from ? `HubSpot deal ${from} → ${to}.` : `Linked to HubSpot deal ${to}.`;
    }
    case "contact_added":
      return [text("contact"), consent].filter(Boolean).join(" · ");
    case "contact_edited": {
      const parts = [text("contact"), fieldNames(detail.fields) ? `changed: ${fieldNames(detail.fields)}` : "", consent ? `now ${consent}` : ""];
      return parts.filter(Boolean).join(" · ");
    }
    case "person_edited":
      return [text("person"), fieldNames(detail.fields) ? `changed: ${fieldNames(detail.fields)}` : ""].filter(Boolean).join(" · ");
    case "belief_set": {
      const from = BELIEF_STATES[text("from")] || plain(text("from"));
      const to = BELIEF_STATES[text("to")] || plain(text("to"));
      return `${plain(text("dimension")).replace(/^./, (c) => c.toUpperCase())}: ${from ? `${from} → ` : ""}${to}.`;
    }
    case "understanding_accepted":
      return typeof detail.version === "number" ? `Version ${detail.version}.` : "";
    case "outcome_recorded":
      return [OUTCOMES[text("type")] || plain(text("type")), text("step") ? `for “${text("step")}”` : "",
        text("review_date") ? `review on ${formatDay(text("review_date"))}` : ""].filter(Boolean).join(" · ");
    case "plan_settings_changed":
      return fieldNames(detail.fields) ? `Changed: ${fieldNames(detail.fields)}.` : "";
    case "batch_continued": {
      const steps = Array.isArray(detail.steps) ? (detail.steps as { status?: string }[]) : [];
      const sent = steps.filter((x) => x.status === "sent").length;
      const skipped = steps.filter((x) => x.status === "skipped").length;
      return steps.length ? `${sent} sent, ${skipped} skipped.` : "";
    }
    case "outreach_resumed":
      return "";
    default: {
      // Unknown actions: show short text values only (never raw objects).
      const parts = Object.entries(detail)
        .filter(([, value]) => typeof value === "string" || typeof value === "number" || typeof value === "boolean")
        .slice(0, 4)
        .map(([key, value]) => `${key.replace(/_/g, " ")}: ${typeof value === "boolean" ? (value ? "yes" : "no") : String(value)}`);
      return parts.join(" · ");
    }
  }
}

function HistoryCard({ dealId, tick }: { dealId: number; tick: number }) {
  const [events, setEvents] = useState<DealHistoryEvent[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadPage = useCallback(async (offset: number) => {
    setLoading(true);
    try {
      const page = await salesApi.dealHistory(dealId, { offset });
      setEvents((current) => (offset && current ? [...current, ...page.events] : page.events));
      setNext(page.next_offset);
      setError("");
    } catch (err) {
      setError(message(err));
    } finally {
      setLoading(false);
    }
  }, [dealId]);

  useEffect(() => {
    void loadPage(0);
  }, [loadPage, tick]);

  return (
    <Card title="History" icon={HistoryRoundedIcon}>
      {error ? <Banner severity="error" action={<PillButton size="small" variant="text" onClick={() => void loadPage(0)}>Try again</PillButton>}>{error}</Banner> : null}
      {events === null ? (
        error ? null : <LoadingBlock rows={2} height={40} label="Loading the history" />
      ) : !events.length ? (
        <EmptyState compact title="No changes yet">Edits, HubSpot links and contact changes show here, with who made them.</EmptyState>
      ) : (
        <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0 }}>
          {events.map((event) => {
            const line = historyDetail(event.action, event.detail || {});
            return (
              <Box component="li" key={event.id} sx={{ py: 1, borderBottom: `1px solid ${color.hairline}`, "&:last-child": { borderBottom: 0 } }}>
                <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium, overflowWrap: "anywhere" }}>{actionLabel(event.action)}</Typography>
                {line ? <Typography sx={{ fontSize: font.size.caption, color: color.text, overflowWrap: "anywhere" }}>{line}</Typography> : null}
                <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
                  {[workspaceTime(event.at), event.by].filter(Boolean).join(" · ")}
                </Typography>
              </Box>
            );
          })}
        </Box>
      )}
      <LoadMore hasMore={next !== null} loading={loading} onClick={() => next !== null && void loadPage(next)} />
    </Card>
  );
}

export default function DealPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const router = useRouter();
  const toHref = useWsHref();
  const toast = useToast();
  const confirm = useConfirm();
  const { tick } = useRefresh();
  const { allows, me } = useWorkspace();
  const canManage = allows("sales.manage");
  const isAdmin = allows("sales.admin");
  const [deal, setDeal] = useState<DealDetail | null>(null);
  const [overview, setOverview] = useState<SalesOverview | null>(() => salesApi.peekOverview() ?? null);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [taskDialog, setTaskDialog] = useState<{ task: SalesTask | null } | null>(null);
  const [completing, setCompleting] = useState<SalesTask | null>(null);
  const [logging, setLogging] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [contactDialog, setContactDialog] = useState<{ contact: Contact | null } | null>(null);
  const [showClosed, setShowClosed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [historyTick, setHistoryTick] = useState(0);

  const load = useCallback(async () => {
    if (!Number.isFinite(id) || id <= 0) {
      setMissing(true);
      return;
    }
    try {
      setDeal(await salesApi.deal(id));
      setError("");
      setMissing(false);
    } catch (err) {
      const text = message(err);
      if (/not found/i.test(text)) setMissing(true);
      else setError(text);
    }
  }, [id]);

  useEffect(() => {
    void load();
    salesApi.overview().then(setOverview).catch(() => null);
  }, [load, tick]);

  // Plan steps live in the Outreach plan card; this card is the team's own tasks.
  const ownTasks = useMemo(() => (deal?.tasks || []).filter((task) => task.origin !== "plan"), [deal]);
  const openTasks = useMemo(() => ownTasks.filter((task) => task.status === "open").sort(byDue), [ownTasks]);
  const closedTasks = useMemo(() => ownTasks.filter((task) => task.status !== "open").sort((a, b) => (parseUtc(b.completed_at)?.getTime() || 0) - (parseUtc(a.completed_at)?.getTime() || 0) || b.id - a.id), [ownTasks]);
  const interactions = useMemo(() => [...(deal?.interactions || [])].sort((a, b) => (parseUtc(b.occurred_at)?.getTime() || 0) - (parseUtc(a.occurred_at)?.getTime() || 0) || b.id - a.id), [deal]);

  /** Run a quick change (no dialog), then reload the deal. */
  async function change(action: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await action();
      await load();
      setHistoryTick((value) => value + 1);
      if (done) toast(done, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  const reloadAll = () => {
    void load();
    setHistoryTick((value) => value + 1);
  };
  const saved = (close: () => void, done?: string) => () => {
    close();
    void load();
    setHistoryTick((value) => value + 1);
    if (done) toast(done, { tone: "success" });
  };

  const back = (
    <Link component={NextLink} href={toHref("/sales")} underline="hover" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5, fontSize: font.size.caption, color: color.muted, mb: 1.5, "&:hover": { color: color.text } }}>
      <ArrowBackRoundedIcon sx={{ fontSize: 16 }} /> Opportunities
    </Link>
  );

  if (missing) {
    return (
      <PageBody>
        {back}
        <EmptyState icon={BusinessCenterOutlinedIcon} title="This opportunity was not found" action={<PillButton size="small" variant="gray" href="/sales">Back to Opportunities</PillButton>}>It may have been deleted, or the link is wrong.</EmptyState>
      </PageBody>
    );
  }
  if (!deal) {
    return (
      <PageBody>
        {back}
        {error ? <Banner severity="error" action={<PillButton size="small" variant="text" onClick={() => void load()}>Try again</PillButton>}>{error}</Banner> : <LoadingBlock rows={3} height={120} label="Loading the opportunity" />}
      </PageBody>
    );
  }

  const owners = overview?.owners || [];
  const defaultOwner = deal.owner_name || me?.user.name || "";
  const snapshot = deal.hubspot;
  async function refreshFromHubspot() {
    if (!deal?.hubspot_deal_id) return;
    setSyncing(true);
    try {
      const result = await salesApi.hubspotImport([deal.hubspot_deal_id]);
      const skipped = result.skipped || [];
      toast(skipped.length ? skipped[0].reason : "Refreshed from HubSpot.", { tone: skipped.length ? "warning" : "success" });
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setSyncing(false);
    }
  }
  const hubspotUrl = safeUrl(deal.hubspot_url || snapshot?.url || "");
  const subtitle = [deal.name && deal.name !== deal.company ? deal.company : "", deal.use_case].filter(Boolean).join(" · ");

  return (
    <PageBody>
      {back}
      {error ? <Banner severity="error">{error}</Banner> : null}
      <Box sx={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 2, flexWrap: "wrap", mb: 3 }}>
        <Box sx={{ minWidth: 0, flex: "1 1 360px" }}>
          <Typography component="h2" sx={{ ...typography.headline, fontSize: { xs: font.size.title, md: font.size.headline }, overflowWrap: "anywhere" }}>{deal.name || deal.company}</Typography>
          {subtitle ? <Typography sx={{ ...typography.body, color: color.muted, mt: 0.75, maxWidth: 720, overflowWrap: "anywhere" }}>{subtitle}</Typography> : null}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mt: 1.5 }}>
            <StageChip stage={deal.stage} />
            {deal.paused ? <StatusChip label="Paused" tone="warning" /> : null}
            {deal.archived ? <StatusChip label="Archived" /> : null}
            <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Owner: {deal.owner_name || "Unassigned"}</Typography>
          </Box>
        </Box>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
          {canManage ? <PillButton variant="gray" startIcon={<EditOutlinedIcon />} onClick={() => setEditing(true)}>Edit</PillButton> : null}
          {hubspotUrl ? <PillButton variant="gray" href={hubspotUrl} target="_blank" rel="noreferrer" endIcon={<OpenInNewRoundedIcon />}>Open in HubSpot</PillButton> : null}
          {canManage ? (
            <>
              <Tooltip title="More actions">
                <IconButton aria-label="More actions" aria-haspopup="menu" aria-expanded={Boolean(menu)} disabled={busy} onClick={(event) => setMenu(event.currentTarget)} sx={iconButton}>
                  <MoreHorizRoundedIcon />
                </IconButton>
              </Tooltip>
              <Menu anchorEl={menu} open={Boolean(menu)} onClose={() => setMenu(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
                <MenuItem onClick={() => { setMenu(null); void change(() => salesApi.updateDeal(deal.id, { paused: !deal.paused }), deal.paused ? "Resumed." : "Paused. Its tasks stay as they are."); }}>{deal.paused ? "Resume" : "Pause"}</MenuItem>
                <MenuItem onClick={() => { setMenu(null); void change(() => salesApi.updateDeal(deal.id, { archived: !deal.archived }), deal.archived ? "Restored." : "Archived. Nothing is deleted."); }}>{deal.archived ? "Restore" : "Archive"}</MenuItem>
                {isAdmin ? <Divider /> : null}
                {isAdmin ? <MenuItem onClick={() => { setMenu(null); setDeleting(true); }} sx={{ color: color.danger }}>Delete…</MenuItem> : null}
              </Menu>
            </>
          ) : null}
        </Box>
      </Box>

      <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: { xs: "minmax(0,1fr)", lg: "minmax(0,1fr) 360px" }, alignItems: "start" }}>
        <Box sx={{ display: "grid", gap: 2.5, minWidth: 0 }}>
          <Card
            title="Next steps"
            icon={TaskAltOutlinedIcon}
            action={canManage ? <PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} onClick={() => setTaskDialog({ task: null })}>Add task</PillButton> : null}
          >
            {!openTasks.length ? (
              <EmptyState compact title="No open tasks">{canManage ? "Add the next thing to do for this deal: an email, a call, a WhatsApp or an internal step." : "Nothing is planned for this deal yet."}</EmptyState>
            ) : (
              <Box>
                {openTasks.map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    canManage={canManage}
                    onToggle={() => setCompleting(task)}
                    onEdit={() => setTaskDialog({ task })}
                    onSkip={() => void change(() => salesApi.updateTask(task.id, { status: "skipped" }), "Task skipped.")}
                    onReopen={() => void change(() => salesApi.updateTask(task.id, { status: "open" }))}
                    onDelete={async () => {
                      if (await confirm({ title: "Delete this task?", body: task.title, confirmLabel: "Delete", destructive: true })) void change(() => salesApi.deleteTask(task.id), "Task deleted.");
                    }}
                  />
                ))}
              </Box>
            )}
            {closedTasks.length ? (
              <Box sx={{ mt: 1.5 }}>
                <PillButton size="small" variant="text" onClick={() => setShowClosed((value) => !value)}>
                  {showClosed ? "Hide" : "Show"} {closedTasks.length} done or skipped
                </PillButton>
                {showClosed ? (
                  <Box sx={{ mt: 0.5 }}>
                    {closedTasks.map((task) => (
                      <TaskRow
                        key={task.id}
                        task={task}
                        canManage={canManage}
                        onToggle={() => void change(() => salesApi.updateTask(task.id, { status: "open" }))}
                        onEdit={() => setTaskDialog({ task })}
                        onSkip={() => undefined}
                        onReopen={() => void change(() => salesApi.updateTask(task.id, { status: "open" }))}
                        onDelete={async () => {
                          if (await confirm({ title: "Delete this task?", body: task.title, confirmLabel: "Delete", destructive: true })) void change(() => salesApi.deleteTask(task.id), "Task deleted.");
                        }}
                      />
                    ))}
                  </Box>
                ) : null}
              </Box>
            ) : null}
          </Card>

          <UnderstandingCard dealId={deal.id} canManage={canManage} onChanged={reloadAll} />

          <OutreachCard dealId={deal.id} canManage={canManage} onChanged={reloadAll} />

          <SourcesCard dealId={deal.id} canManage={canManage} onChanged={reloadAll} />

          <Card title="Activity" icon={ForumOutlinedIcon} action={canManage ? <PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} onClick={() => setLogging(true)}>Log interaction</PillButton> : null}>
            {!interactions.length ? (
              <EmptyState compact title="No activity yet">{canManage ? "Log calls, meetings, emails and replies so the whole team sees where this deal stands." : "Calls, meetings and replies show here once someone logs them."}</EmptyState>
            ) : (
              <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0 }}>
                {interactions.map((item, index) => (
                  <Box component="li" key={item.id} sx={{ display: "grid", gridTemplateColumns: "16px minmax(0,1fr)", gap: 1.5 }}>
                    <Box sx={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
                      <Box sx={{ width: 8, height: 8, borderRadius: radii.round, bgcolor: color.control, mt: "7px", flexShrink: 0 }} />
                      {index < interactions.length - 1 ? <Box sx={{ width: "1px", flex: 1, bgcolor: color.hairline, mt: 0.5 }} /> : null}
                    </Box>
                    <Box sx={{ pb: index < interactions.length - 1 ? 2.25 : 0, minWidth: 0 }}>
                      <Box sx={{ display: "flex", gap: 0.75, alignItems: "center", flexWrap: "wrap" }}>
                        <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{interactionLabel(item.kind)}</Typography>
                        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{workspaceTime(item.occurred_at)}{item.created_by ? ` · ${item.created_by}` : ""}</Typography>
                      </Box>
                      <Typography sx={{ mt: 0.5, fontSize: font.size.body, color: color.text, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{item.text}</Typography>
                    </Box>
                  </Box>
                ))}
              </Box>
            )}
          </Card>
        </Box>

        <Box sx={{ display: "grid", gap: 2.5, minWidth: 0 }}>
          <Card title="Details" action={canManage ? <PillButton size="small" variant="text" onClick={() => setEditing(true)}>Edit</PillButton> : null}>
            <Box sx={{ display: "grid", gap: 1.75 }}>
              <Field label="Milestone">{deal.milestone}</Field>
              <Field label="Owner">{deal.owner_name ? `${deal.owner_name}${deal.owner_email ? ` · ${deal.owner_email}` : ""}` : ""}</Field>
              <Field label="Notes">{deal.notes ? <Box component="span" sx={{ whiteSpace: "pre-wrap" }}>{deal.notes}</Box> : ""}</Field>
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Added {workspaceTime(deal.created_at)} · updated {relativeTime(deal.updated_at)}</Typography>
            </Box>
            {snapshot ? (
              <Box sx={{ mt: 2.5, pt: 2, borderTop: `1px solid ${color.hairline}`, display: "grid", gap: 1.75 }}>
                <Typography sx={{ ...typography.overline, color: color.muted }}>From HubSpot</Typography>
                <Box sx={{ display: "grid", gap: 1.75, gridTemplateColumns: "repeat(2, minmax(0,1fr))" }}>
                  <Field label="Pipeline">{snapshot.pipeline_label}</Field>
                  <Field label="CRM stage">{snapshot.stage_label}</Field>
                  <Field label="Amount">{amountText(snapshot.amount, snapshot.currency)}</Field>
                  <Field label="Close date">{formatDay(snapshot.close_date)}</Field>
                </Box>
                {snapshot.companies?.length ? (
                  <Field label={snapshot.companies.length === 1 ? "Company in HubSpot" : "Companies in HubSpot"}>
                    {snapshot.companies.map((c) => (c.domain ? `${c.name || c.domain} (${c.domain})` : c.name)).join(", ")}
                  </Field>
                ) : null}
                {snapshot.description ? <Field label="Description"><Box component="span" sx={{ whiteSpace: "pre-wrap" }}>{snapshot.description}</Box></Field> : null}
                {snapshot.kept_edits?.length ? (
                  <Banner severity="info">
                    Edited in Loop, so HubSpot no longer changes them: {snapshot.kept_edits.map((k) => `${k.field} “${k.loop}” (HubSpot: “${k.hubspot}”)`).join("; ")}.
                  </Banner>
                ) : null}
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                  {snapshot.deal_id ? `HubSpot deal ${snapshot.deal_id}. ` : ""}
                  {snapshot.synced_at ? `Last synced ${workspaceTime(snapshot.synced_at)}.` : "Not synced yet."}
                  {snapshot.last_modified ? ` Changed in HubSpot ${workspaceTime(snapshot.last_modified)}.` : ""}
                </Typography>
                {canManage && deal.hubspot_deal_id ? (
                  <Box><PillButton size="small" variant="gray" disabled={syncing} onClick={() => void refreshFromHubspot()}>{syncing ? "Refreshing…" : "Refresh from HubSpot"}</PillButton></Box>
                ) : null}
              </Box>
            ) : null}
          </Card>

          <Card title="People" icon={PeopleOutlineRoundedIcon} action={canManage ? <PillButton size="small" variant="gray" startIcon={<AddRoundedIcon />} onClick={() => setContactDialog({ contact: null })}>Add</PillButton> : null}>
            {!deal.contacts.length ? (
              <EmptyState compact title="No contacts yet">{canManage ? "Add the people you deal with: champion, buyer, security, procurement." : "No one is linked to this deal yet."}</EmptyState>
            ) : (
              <Box>
                {deal.contacts.map((contact) => (
                  <ContactRow
                    key={contact.id}
                    contact={contact}
                    canManage={canManage}
                    onEdit={() => setContactDialog({ contact })}
                    onRemove={async () => {
                      if (await confirm({ title: `Remove ${contact.name}?`, body: "They are removed from this deal only.", confirmLabel: "Remove", destructive: true })) void change(() => salesApi.deleteContact(contact.id), "Contact removed.");
                    }}
                  />
                ))}
              </Box>
            )}
          </Card>

          <HistoryCard dealId={deal.id} tick={tick + historyTick} />
        </Box>
      </Box>

      {canManage ? (
        <>
          <EditDealDialog open={editing} deal={deal} stages={overview?.stages || []} owners={owners} onClose={() => setEditing(false)} onSaved={saved(() => setEditing(false), "Saved.")} />
          <TaskDialog open={Boolean(taskDialog)} dealId={deal.id} task={taskDialog?.task || null} owners={owners} defaultOwner={defaultOwner} onClose={() => setTaskDialog(null)} onSaved={saved(() => setTaskDialog(null), taskDialog?.task ? "Task saved." : "Task added.")} />
          <CompleteTaskDialog task={completing} onClose={() => setCompleting(null)} onSaved={saved(() => setCompleting(null), "Done.")} />
          <InteractionDialog open={logging} dealId={deal.id} onClose={() => setLogging(false)} onSaved={saved(() => setLogging(false), "Logged.")} />
          <ContactDialog open={Boolean(contactDialog)} dealId={deal.id} contact={contactDialog?.contact || null} onClose={() => setContactDialog(null)} onSaved={saved(() => setContactDialog(null), contactDialog?.contact ? "Contact saved." : "Contact added.")} />
        </>
      ) : null}
      {isAdmin ? (
        <DeleteDealDialog
          open={deleting}
          deal={deal}
          onClose={() => setDeleting(false)}
          onDeleted={() => {
            setDeleting(false);
            toast(`Deleted ${deal.name || deal.company}.`, { tone: "success" });
            router.replace(toHref("/sales"));
          }}
        />
      ) : null}
    </PageBody>
  );
}
