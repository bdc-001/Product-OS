"use client";

import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import ErrorOutlineRoundedIcon from "@mui/icons-material/ErrorOutlineRounded";
import EventOutlinedIcon from "@mui/icons-material/EventOutlined";
import PauseCircleOutlineRoundedIcon from "@mui/icons-material/PauseCircleOutlineRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import TaskAltOutlinedIcon from "@mui/icons-material/TaskAltOutlined";
import TodayOutlinedIcon from "@mui/icons-material/TodayOutlined";
import Box from "@mui/material/Box";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { visuallyHidden } from "@mui/utils";
import NextLink from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRefresh } from "@/app/refresh";
import { Banner, EmptyState, LoadMore, PageBody, PillButton, SectionLayout, Segmented, StatusChip, useSectionView, useToast, viewHref, type SectionNavGroup } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { usePaged } from "@/lib/paged";
import { useWsHref } from "@/lib/paths";
import { channelLabel, topicLabel, workspaceTime, salesApi, type AttentionItem, type FacetOption, type SalesOverview, type SalesTask, type TaskView } from "@/lib/sales";
import { Readiness, StepActions } from "../step-actions";
import { DueText, message, useDebounced } from "../shared";

const VIEWS = ["today", "attention", "upcoming", "hold", "done_today", "done"] as const;
const VIEW_TITLES: Record<TaskView, { title: string; subtitle: string }> = {
  today: { title: "Today", subtitle: "Steps due today, anything overdue, and tasks without a date. Loop prepares; a person sends." },
  attention: { title: "Needs attention", subtitle: "Deals waiting for a decision: a failed or out-of-date preparation, a finished batch, an ended window, matches to review." },
  upcoming: { title: "Upcoming", subtitle: "Steps due in the next 7 days. Later ones stay on the deal." },
  hold: { title: "On hold", subtitle: "Steps waiting for a plan review, and steps of paused or stopped deals." },
  done_today: { title: "Done today", subtitle: "What was sent, done or skipped today." },
  done: { title: "Done", subtitle: "Everything sent, done or skipped, newest first." },
};
const ROLE_LABEL: Record<string, string> = { salesperson: "Salesperson", founder: "Founder", marketing: "Marketing" };
const SCOPE_KEY = "loop-sales-task-scope";

function TaskCell({ task }: { task: SalesTask }) {
  const [open, setOpen] = useState(false);
  const meta = [channelLabel(task.channel), task.sender_role ? ROLE_LABEL[task.sender_role] || task.sender_role : "",
    task.recipient_name ? `to ${task.recipient_name}` : "", task.status === "held" ? `On hold: ${task.hold_reason}` : "",
    task.note ? task.note : ""].filter(Boolean).join(" · ");
  const extras = ([["Topic", topicLabel(task.topic_type)], ["Why now", task.reason || ""], ["Conditions", task.conditions || ""], ["Do not send if", task.do_not_send || ""]] as [string, string][])
    .filter(([, text]) => text.trim());
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium, color: color.text, overflowWrap: "anywhere" }}>
        {task.title}{task.status === "reviewed" ? <Box component="span" sx={{ ml: 1 }}><StatusChip label="Checked" tone="success" /></Box> : null}
      </Typography>
      <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25, overflowWrap: "anywhere" }}>{meta}</Typography>
      {task.body || extras.length ? (
        <>
          <Link component="button" type="button" onClick={() => setOpen((v) => !v)} sx={{ fontSize: font.size.label }}>{open ? "Hide details" : task.body ? "Show message and details" : "Show details"}</Link>
          {open ? (
            <Box sx={{ mt: 0.5, display: "grid", gap: 0.5 }}>
              {task.body ? <Typography sx={{ fontSize: font.size.caption, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{task.subject ? `Subject: ${task.subject}\n\n` : ""}{task.body}</Typography> : null}
              {extras.map(([label, text]) => (
                <Typography key={label} sx={{ fontSize: font.size.label, color: color.text, overflowWrap: "anywhere" }}><b>{label}:</b> {text}</Typography>
              ))}
            </Box>
          ) : null}
        </>
      ) : null}
      <Readiness task={task} />
    </Box>
  );
}

function AttentionList({ items, canManage, onChanged }: { items: AttentionItem[]; canManage: boolean; onChanged: () => void }) {
  const toHref = useWsHref();
  const toast = useToast();
  async function toggle(item: AttentionItem) {
    try {
      await (item.reviewed_today ? salesApi.undoReviewed(item.key) : salesApi.markReviewed(item.key));
      onChanged();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  return (
    <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
      {items.map((item) => (
        <Box component="li" key={item.key} sx={{ display: "flex", gap: 1.5, alignItems: "flex-start", flexWrap: "wrap", p: 2, borderBottom: `1px solid ${color.hairline}`, opacity: item.reviewed_today ? 0.7 : 1 }}>
          <Box sx={{ flex: "1 1 260px", minWidth: 0 }}>
            <Link component={NextLink} href={toHref(`/sales/${item.deal_id}`)} underline="hover" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>{item.deal_name || item.company}</Link>
            <Typography sx={{ fontSize: font.size.body, mt: 0.25 }}>{item.title}</Typography>
            {item.detail ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{item.detail}</Typography> : null}
          </Box>
          <StatusChip label={item.priority === 0 ? "Now" : item.priority === 1 ? "Soon" : "When you can"} tone={item.priority === 0 ? "danger" : item.priority === 1 ? "warning" : "default"} />
          {canManage ? (
            <PillButton size="small" variant={item.reviewed_today ? "text" : "gray"} onClick={() => void toggle(item)}>
              {item.reviewed_today ? "Undo reviewed" : "Reviewed today"}
            </PillButton>
          ) : null}
        </Box>
      ))}
    </Box>
  );
}

function When({ task, done }: { task: SalesTask; done: boolean }) {
  if (done) return <Box component="span" sx={{ fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap" }}>{task.completed_at ? workspaceTime(task.completed_at) : "—"}</Box>;
  return <DueText day={task.due_date} />;
}

function TasksView() {
  const toHref = useWsHref();
  const toast = useToast();
  const { tick } = useRefresh();
  const { allows } = useWorkspace();
  const canManage = allows("sales.manage");
  const [view] = useSectionView(VIEWS);
  const [overview, setOverview] = useState<SalesOverview | null>(() => salesApi.peekOverview() ?? null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<"mine" | "all">("mine");
  const search = useDebounced(query.trim());
  const [role, setRole] = useState("");
  const [owner, setOwner] = useState("");
  const [owners, setOwners] = useState<FacetOption[]>([]);
  useEffect(() => {
    // The deal owners to pick from (the same list as the Opportunities owner filter).
    salesApi.dealFacets({ view: "active" }).then((f) => setOwners(f.owners.filter((o) => o.value && o.value !== "UNASSIGNED"))).catch(() => setOwners([]));
  }, []);
  useEffect(() => {
    try {
      if (window.localStorage.getItem(SCOPE_KEY) === "all") setScope("all");
    } catch {
      /* private mode */
    }
  }, []);
  const chooseScope = (next: string) => {
    const value = next === "all" ? "all" : "mine";
    setScope(value);
    if (value === "mine") setOwner("");
    try {
      window.localStorage.setItem(SCOPE_KEY, value);
    } catch {
      /* private mode */
    }
  };

  const [attention, setAttention] = useState<AttentionItem[]>([]);
  const list = usePaged<SalesTask>(async (offset, limit) => {
    const page = await salesApi.tasks({ view, mine: scope === "mine", q: search, role: view === "attention" ? "" : role, owner, offset, limit });
    if (view === "attention") setAttention((current) => (offset ? [...current, ...(page.attention || [])] : page.attention || []));
    // Needs attention lists deals, not tasks: they are kept in `attention`; the pager only counts them.
    const counted = (page.attention || []).map(() => ({ id: -1 }) as unknown as SalesTask);
    return { items: view === "attention" ? counted : page.tasks, next: page.next_offset };
  }, JSON.stringify([view, scope, search, role, owner]), "sales-tasks");
  const { refresh } = list;

  const loadOverview = useCallback(async () => {
    try {
      setOverview(await salesApi.overview());
      setError("");
    } catch (err) {
      setError(message(err));
    }
  }, []);
  const loadedOnce = useRef(false);
  useEffect(() => {
    void loadOverview();
    if (loadedOnce.current) void refresh();
    loadedOnce.current = true;
  }, [tick, loadOverview, refresh]);
  const reloadAll = () => Promise.all([loadOverview(), refresh()]);
  // "Sent by" does not apply to Needs attention; the owner filter only shows with All tasks.
  const filtered = Boolean(query.trim() || (view !== "attention" && role) || owner);
  const clearFilters = () => {
    setQuery("");
    setRole("");
    setOwner("");
  };


  const counts = overview?.task_counts;
  const nav: SectionNavGroup[] = [
    {
      items: [
        // Today includes what is overdue.
        { id: "today", label: "Today", href: viewHref("/sales/tasks", VIEWS, "today"), icon: TodayOutlinedIcon, count: counts ? counts.today : null },
        { id: "attention", label: "Needs attention", href: viewHref("/sales/tasks", VIEWS, "attention"), icon: ErrorOutlineRoundedIcon, count: counts ? counts.attention ?? null : null },
        { id: "upcoming", label: "Upcoming", href: viewHref("/sales/tasks", VIEWS, "upcoming"), icon: EventOutlinedIcon, count: counts ? counts.upcoming : null },
        { id: "hold", label: "On hold", href: viewHref("/sales/tasks", VIEWS, "hold"), icon: PauseCircleOutlineRoundedIcon, count: counts ? counts.hold ?? null : null },
      ],
    },
    {
      items: [
        { id: "done_today", label: "Done today", href: viewHref("/sales/tasks", VIEWS, "done_today"), icon: CheckRoundedIcon, count: counts ? counts.done_today ?? null : null },
        { id: "done", label: "Done", href: viewHref("/sales/tasks", VIEWS, "done"), icon: TaskAltOutlinedIcon, count: counts ? counts.done : null },
      ],
    },
  ];
  const heading = VIEW_TITLES[view];
  const done = view === "done" || view === "done_today";
  const rows = list.items;
  const loading = list.loading && !rows.length;
  const overdue = view === "today" && counts?.overdue ? `${counts.overdue} overdue` : "";

  const actions = (task: SalesTask) =>
    done ? (
      <StatusChip label={task.status === "skipped" ? "Skipped" : task.status === "sent" ? "Sent" : "Done"} tone={task.status === "skipped" ? "default" : "success"} />
    ) : (
      <StepActions task={task} canManage={canManage} compact onChanged={() => void reloadAll()} />
    );
  const deal = (task: SalesTask) => (
    <Box sx={{ minWidth: 0 }}>
      <Link component={NextLink} href={toHref(`/sales/${task.deal_id}`)} underline="hover" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, overflowWrap: "anywhere" }}>{task.deal_name || task.company}</Link>
      {task.company && task.company !== task.deal_name ? <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{task.company}</Typography> : null}
    </Box>
  );

  return (
    <SectionLayout label="Tasks" groups={nav} active={view}>
      <PageBody>
        <Box sx={{ mb: 2.5 }}>
          <Typography component="h2" sx={{ ...typography.title }}>{heading.title}</Typography>
          <Typography sx={{ ...typography.body, color: color.muted, mt: 0.5, maxWidth: 680 }}>{heading.subtitle}</Typography>
          {overdue ? <Typography sx={{ mt: 1, fontSize: font.size.label, fontWeight: font.weight.medium, color: color.danger }}>{overdue}</Typography> : null}
        </Box>
        {error ? <Banner severity="error" action={<PillButton size="small" variant="text" onClick={() => void reloadAll()}>Try again</PillButton>}>{error}</Banner> : null}

        <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden" }}>
          <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" }, gap: 1.5, alignItems: { md: "center" }, p: 2, borderBottom: `1px solid ${color.hairline}` }}>
            <TextField
              size="small"
              placeholder="Search tasks or opportunities"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              sx={{ flex: 1, minWidth: { md: 220 } }}
              slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search tasks" } }}
            />
            {view !== "attention" ? (
              <TextField select size="small" label="Sent by" value={role} onChange={(e) => setRole(e.target.value)} sx={{ minWidth: 150 }}>
                <MenuItem value="">Anyone</MenuItem>
                {Object.entries(ROLE_LABEL).map(([id, label]) => <MenuItem key={id} value={id}>{label}</MenuItem>)}
              </TextField>
            ) : null}
            {scope === "all" ? (
              <TextField select size="small" label="Owner" value={owner} onChange={(e) => setOwner(e.target.value)} sx={{ minWidth: 170 }}>
                <MenuItem value="">Everyone</MenuItem>
                {owners.map((o) => <MenuItem key={o.value} value={o.value}>{o.label}</MenuItem>)}
              </TextField>
            ) : null}
            {filtered ? <PillButton size="small" variant="text" onClick={clearFilters}>Clear filters</PillButton> : null}
            <Box sx={{ width: { xs: "100%", md: 240 } }}>
              <Segmented value={scope} onChange={chooseScope} options={[{ id: "mine", label: "My tasks" }, { id: "all", label: "All tasks" }]} />
            </Box>
          </Box>
          {list.error ? <Box sx={{ p: 2 }}><Banner severity="error">{list.error}</Banner></Box> : null}
          {view === "attention" && !loading ? (
            attention.length ? (
              <>
                <AttentionList items={attention} canManage={canManage} onChanged={() => void reloadAll()} />
                <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Load more" />
              </>
            ) : (
              <Box sx={{ p: 3 }}><EmptyState icon={TaskAltOutlinedIcon} title="Nothing needs attention">Deals show here when a decision is waiting.</EmptyState></Box>
            )
          ) : loading ? (
            <Box sx={{ p: 3 }} role="status" aria-label="Loading tasks">{[0, 1, 2].map((n) => <Skeleton key={n} height={56} />)}</Box>
          ) : !rows.length ? (
            <Box sx={{ p: 3 }}>
              {filtered ? (
                <EmptyState icon={TaskAltOutlinedIcon} title="No tasks match" action={<PillButton size="small" variant="gray" onClick={clearFilters}>Clear filters</PillButton>}>Try another word, sender or owner.</EmptyState>
              ) : (
                <EmptyState
                  icon={TaskAltOutlinedIcon}
                  title={view === "today" ? "Nothing due today" : view === "upcoming" ? "Nothing coming up" : view === "hold" ? "Nothing on hold" : "Nothing done yet"}
                  action={
                    scope === "mine" ? (
                      <PillButton size="small" variant="gray" onClick={() => chooseScope("all")}>Show all tasks</PillButton>
                    ) : (
                      <PillButton size="small" variant="gray" href="/sales">Open Opportunities</PillButton>
                    )
                  }
                >
                  {scope === "mine"
                    ? "Your tasks are the ones whose owner is your name or email."
                    : view === "done"
                      ? "Tasks you mark done or skip show here."
                      : "Add next steps from an opportunity's page."}
                </EmptyState>
              )}
            </Box>
          ) : (
            <>
              <TableContainer sx={{ display: { xs: "none", md: "block" }, border: 0, borderRadius: 0, overflowX: "auto", width: "100%" }}>
                <Table size="small" aria-label="Tasks" sx={{ tableLayout: "fixed", width: "100%", minWidth: 760, "& td": { py: 1.5, verticalAlign: "top", borderColor: color.hairline }, "& th": { whiteSpace: "nowrap", py: 1.25 }, "& td:last-child, & th:last-child": { pr: 1.5 } }}>
                  <colgroup>
                    <col style={{ width: "24%" }} />
                    <col style={{ width: 150 }} />
                    <col />
                    <col style={{ width: "14%" }} />
                    <col style={{ width: 168 }} />
                  </colgroup>
                  <TableHead>
                    <TableRow>
                      <TableCell>Opportunity</TableCell>
                      <TableCell>{done ? "Completed" : "When"}</TableCell>
                      <TableCell>Task</TableCell>
                      <TableCell>Owner</TableCell>
                      <TableCell align="right">{done ? "Status" : <Box component="span" sx={visuallyHidden}>Actions</Box>}</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {rows.map((task) => (
                      <TableRow key={task.id} hover>
                        <TableCell>{deal(task)}</TableCell>
                        <TableCell><When task={task} done={done} /></TableCell>
                        <TableCell><TaskCell task={task} /></TableCell>
                        <TableCell sx={{ fontSize: font.size.caption, overflowWrap: "anywhere" }}>{task.owner_name || <Box component="span" sx={{ color: color.muted }}>Unassigned</Box>}</TableCell>
                        <TableCell align="right">{actions(task)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
              <Box sx={{ display: { xs: "block", md: "none" } }}>
                {rows.map((task) => (
                  <Box key={task.id} sx={{ p: 2, borderBottom: `1px solid ${color.hairline}` }}>
                    <Box sx={{ display: "flex", justifyContent: "space-between", gap: 1, alignItems: "flex-start" }}>
                      {deal(task)}
                      <When task={task} done={done} />
                    </Box>
                    <Box sx={{ mt: 1 }}><TaskCell task={task} /></Box>
                    <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1, flexWrap: "wrap", mt: 1.25 }}>
                      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{task.owner_name || "Unassigned"}</Typography>
                      {actions(task)}
                    </Box>
                  </Box>
                ))}
              </Box>
              <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Load more tasks" />
            </>
          )}
        </Paper>
      </PageBody>
    </SectionLayout>
  );
}

export default function TasksPage() {
  return (
    <Suspense fallback={null}>
      <TasksView />
    </Suspense>
  );
}
