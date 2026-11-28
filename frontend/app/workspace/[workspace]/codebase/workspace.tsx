"use client";

/**
 * Codebase: ask how the product works, in plain language. Answers come from the code of one repository,
 * branch and (optionally) project. Which repositories, projects and branches can be asked is set in
 * Settings → Repositories; this page only chooses among them (and, for people who manage the Codebase,
 * reads another branch on request).
 *
 * Layout (wide screens): questions on the left; on the right one conversation column with the scope on top,
 * the answers in the middle (scrolling) and the question box fixed at the bottom.
 */

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowUpwardRoundedIcon from "@mui/icons-material/ArrowUpwardRounded";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import CallSplitRoundedIcon from "@mui/icons-material/CallSplitRounded";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import FolderOutlinedIcon from "@mui/icons-material/FolderOutlined";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import SettingsOutlinedIcon from "@mui/icons-material/SettingsOutlined";
import ThumbDownAltOutlinedIcon from "@mui/icons-material/ThumbDownAltOutlined";
import ThumbUpAltOutlinedIcon from "@mui/icons-material/ThumbUpAltOutlined";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Collapse from "@mui/material/Collapse";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import IconButton from "@mui/material/IconButton";
import InputBase from "@mui/material/InputBase";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Skeleton from "@mui/material/Skeleton";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useWorkspace } from "@/app/workspace";
import { Banner, EmptyState, LoadMore, PageBody, PillButton, Segmented, useToast } from "@/app/ui";
import { chrome, color, font, radii, shadow, typography } from "@/app/ui/tokens";
import { setRepositoryChoice } from "@/lib/http";
import { usePaged } from "@/lib/paged";
import { useWsHref } from "@/lib/paths";
import { codebaseApi, indexLabel, type CodebaseHome, type CodeIndex, type CodeQuestion, type CodeRepository } from "@/lib/codebase";

const COLUMN = 760;

const STARTERS: { title: string; text: (scope: string) => string }[] = [
  { title: "What it does", text: (scope) => `What can a customer do in ${scope}?` },
  { title: "Settings", text: (scope) => `What can an admin configure in ${scope}?` },
  { title: "A flow, step by step", text: () => "What happens, step by step, when " },
  { title: "Limits and edge cases", text: () => "Is there a limit on " },
];

function when(raw: string | null): string {
  if (!raw) return "";
  const value = new Date(raw.endsWith("Z") ? raw : `${raw}Z`);
  if (Number.isNaN(value.getTime())) return "";
  const minutes = Math.round((Date.now() - value.getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;
  return value.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

function statusColor(index: CodeIndex | undefined): string {
  if (!index) return color.subtle;
  return index.status === "ready" ? color.success : index.status === "failed" ? color.danger : color.brand;
}

type Choice = { value: string; label: string; hint?: string; accent?: boolean };

/** One segment of the scope bar: an icon, the current choice and a menu of the others. */
function ScopeSegment({ icon, label, current, choices, onPick, trailing }: {
  icon: ReactNode; label: string; current: string; choices: Choice[]; onPick: (value: string) => void; trailing?: ReactNode;
}) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const many = choices.length > 1;
  return (
    <>
      <Tooltip title={label}>
        <ButtonBase onClick={(e) => (many ? setAnchor(e.currentTarget) : undefined)} aria-label={`${label}: ${current}`} aria-haspopup={many ? "menu" : undefined}
          sx={{ gap: 1, px: { xs: 1, sm: 1.5 }, height: 40, minWidth: 0, flexShrink: 0, maxWidth: { xs: 150, md: 260 }, fontFamily: font.family.sans, ...typography.body, fontWeight: font.weight.medium, color: color.text,
                cursor: many ? "pointer" : "default", "&:hover": many ? { bgcolor: color.hoverFill } : {} }}>
          <Box component="span" sx={{ display: "grid", color: color.muted, "& svg": { fontSize: 18 } }}>{icon}</Box>
          <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{current}</Box>
          {trailing}
          {many ? <ExpandMoreIcon sx={{ fontSize: 18, color: color.subtle }} /> : null}
        </ButtonBase>
      </Tooltip>
      <Menu anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)} slotProps={{ paper: { sx: { borderRadius: radii.lg, minWidth: 220 } } }}>
        {choices.map((choice) => (
          <MenuItem key={choice.value} selected={choice.label === current} onClick={() => { setAnchor(null); onPick(choice.value); }} sx={{ gap: 2, justifyContent: "space-between", color: choice.accent ? color.brandText : undefined }}>
            {choice.label}
            {choice.hint ? <Box component="span" sx={{ ...typography.label, fontWeight: font.weight.regular, color: color.muted }}>{choice.hint}</Box> : null}
          </MenuItem>
        ))}
      </Menu>
    </>
  );
}

function Divider() {
  return <Box aria-hidden sx={{ width: "1px", alignSelf: "stretch", my: 1, bgcolor: color.hairline }} />;
}

function SectionLabel({ children }: { children: ReactNode }) {
  return <Typography sx={{ ...typography.overline, color: color.subtle, mb: 1 }}>{children}</Typography>;
}

function AnswerBlock({ item, onFollowUp, onFeedback }: { item: CodeQuestion; onFollowUp: (text: string) => void; onFeedback: (value: "" | "up" | "down") => void }) {
  const [open, setOpen] = useState<"" | "detail" | "sources">("");
  const paragraphs = item.answer.replace(/\*\*/g, "").split(/\n\s*\n/).map((text) => text.trim()).filter(Boolean);
  const hasDetail = item.steps.length > 0 || item.where.length > 0;
  const toggle = { gap: 0.5, px: 1, py: 0.5, borderRadius: radii.md, fontFamily: font.family.sans, ...typography.caption, color: color.muted, "&:hover": { bgcolor: color.hoverFill, color: color.text } };
  return (
    <Box component="article" sx={{ minWidth: 0, border: `1px solid ${color.hairline}`, borderRadius: radii.xl, bgcolor: color.raised, overflow: "hidden" }}>
      <Box sx={{ p: { xs: 2, md: 2.5 } }}>
        <Typography component="h2" sx={{ ...typography.heading, color: color.text, overflowWrap: "anywhere" }}>{item.question}</Typography>
        <Typography sx={{ mt: 0.25, ...typography.label, fontWeight: font.weight.regular, color: color.muted }}>
          {[item.project || item.repository, item.branch, item.created_at ? when(item.created_at) : ""].filter(Boolean).join(" · ")}
        </Typography>
        <Box sx={{ mt: 1.5, display: "grid", gap: 1 }}>
          {paragraphs.map((text, i) => <Typography key={i} sx={{ ...typography.body, fontSize: font.size.bodyLg, color: color.text, whiteSpace: "pre-wrap" }}>{text}</Typography>)}
        </Box>
        {item.limits ? (
          <Box sx={{ mt: 1.5, display: "flex", gap: 1, alignItems: "flex-start", px: 1.5, py: 1, borderRadius: radii.md, bgcolor: color.wash }}>
            <InfoOutlinedIcon sx={{ fontSize: 16, mt: "2px", color: color.muted, flexShrink: 0 }} />
            <Typography sx={{ ...typography.caption, color: color.muted }}>{item.limits}</Typography>
          </Box>
        ) : null}
      </Box>

      <Collapse in={open === "detail"} unmountOnExit>
        <Box sx={{ px: { xs: 2, md: 2.5 }, pb: 2, display: "grid", gap: 2 }}>
          {item.steps.length ? (
            <Box>
              <SectionLabel>How it works</SectionLabel>
              <Box component="ol" sx={{ m: 0, pl: 2.25, display: "grid", gap: 0.5 }}>
                {item.steps.map((step, i) => <Box component="li" key={i} sx={{ ...typography.body, color: color.text }}>{step}</Box>)}
              </Box>
            </Box>
          ) : null}
          {item.where.length ? (
            <Box>
              <SectionLabel>Where to find it</SectionLabel>
              <Box component="ul" sx={{ m: 0, pl: 2.25, display: "grid", gap: 0.5 }}>
                {item.where.map((place, i) => <Box component="li" key={i} sx={{ ...typography.body, color: color.text }}>{place}</Box>)}
              </Box>
            </Box>
          ) : null}
        </Box>
      </Collapse>
      <Collapse in={open === "sources"} unmountOnExit>
        <Box sx={{ px: { xs: 2, md: 2.5 }, pb: 2, display: "grid", gap: 1 }}>
          <SectionLabel>Sources for engineers · {item.branch}{item.commit_sha ? ` @ ${item.commit_sha}` : ""}</SectionLabel>
          {item.sources.map((source) => (
            <Box key={source.path} sx={{ minWidth: 0 }}>
              <Typography sx={{ fontFamily: font.family.mono, fontSize: font.size.label, color: color.text, overflowWrap: "anywhere" }}>{source.path}</Typography>
              {source.note ? <Typography sx={{ ...typography.caption, color: color.muted }}>{source.note}</Typography> : null}
            </Box>
          ))}
        </Box>
      </Collapse>

      <Box sx={{ px: { xs: 1.5, md: 2 }, py: 1, borderTop: `1px solid ${color.hairline}`, bgcolor: color.page, display: "flex", alignItems: "center", gap: 0.25, flexWrap: "wrap" }}>
        <Tooltip title="Helpful"><IconButton size="small" aria-label="Helpful" aria-pressed={item.feedback === "up"} onClick={() => onFeedback(item.feedback === "up" ? "" : "up")} sx={{ color: item.feedback === "up" ? color.success : color.subtle }}><ThumbUpAltOutlinedIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
        <Tooltip title="Not helpful"><IconButton size="small" aria-label="Not helpful" aria-pressed={item.feedback === "down"} onClick={() => onFeedback(item.feedback === "down" ? "" : "down")} sx={{ color: item.feedback === "down" ? color.danger : color.subtle }}><ThumbDownAltOutlinedIcon sx={{ fontSize: 18 }} /></IconButton></Tooltip>
        <Box sx={{ ml: "auto", display: "flex", gap: 0.25 }}>
          {hasDetail ? (
            <ButtonBase onClick={() => setOpen((v) => (v === "detail" ? "" : "detail"))} aria-expanded={open === "detail"} sx={toggle}>
              {open === "detail" ? "Less detail" : "More detail"}
              <ExpandMoreIcon sx={{ fontSize: 18, transform: open === "detail" ? "rotate(180deg)" : "none", transition: "transform 150ms" }} />
            </ButtonBase>
          ) : null}
          {item.sources.length ? (
            <ButtonBase onClick={() => setOpen((v) => (v === "sources" ? "" : "sources"))} aria-expanded={open === "sources"} sx={toggle}>
              Sources ({item.sources.length})
              <ExpandMoreIcon sx={{ fontSize: 18, transform: open === "sources" ? "rotate(180deg)" : "none", transition: "transform 150ms" }} />
            </ButtonBase>
          ) : null}
        </Box>
        {item.follow_ups.length ? (
          <Box sx={{ flexBasis: "100%", display: "flex", gap: 0.75, flexWrap: "wrap", pt: 0.5, pb: 0.5, px: 0.5 }}>
            {item.follow_ups.map((text) => (
              <ButtonBase key={text} onClick={() => onFollowUp(text)} sx={{ px: 1.25, py: 0.5, borderRadius: radii.pill, border: `1px solid ${color.hairline}`, bgcolor: color.raised, fontFamily: font.family.sans, ...typography.caption, color: color.text, textAlign: "left", "&:hover": { bgcolor: color.hoverFill, borderColor: color.hairlineHover } }}>
                {text}
              </ButtonBase>
            ))}
          </Box>
        ) : null}
      </Box>
    </Box>
  );
}

function IndexOtherDialog({ open, repo, onClose, onQueued }: { open: boolean; repo: CodeRepository; onClose: () => void; onQueued: (row: CodeIndex) => void }) {
  const [branch, setBranch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { if (open) { setBranch(""); setError(""); } }, [open]);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onQueued(await codebaseApi.indexBranch(repo.id, branch.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs" component="form" onSubmit={submit}>
      <DialogTitle>Ask another branch</DialogTitle>
      <DialogContent>
        <Typography sx={{ ...typography.body, color: color.muted, mb: 2 }}>
          Loop reads that branch of {repo.name} once so it can be asked. It is not kept up to date; to keep a branch fresh, add it in Settings → Repositories.
        </Typography>
        <TextField autoFocus fullWidth size="small" label="Branch name" value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="feature/new-checkout" />
        {error ? <Box sx={{ mt: 1.5 }}><Banner severity="error">{error}</Banner></Box> : null}
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2.5 }}>
        <PillButton variant="gray" onClick={onClose}>Cancel</PillButton>
        <PillButton type="submit" disabled={busy || !branch.trim()}>{busy ? "Starting…" : "Read this branch"}</PillButton>
      </DialogActions>
    </Dialog>
  );
}

/** Left panel: start a new question, and the list of earlier ones. */
function QuestionList({ repoId, selected, onOpen, onNew, reloadKey }: { repoId: number; selected: number; onOpen: (id: number) => void; onNew: () => void; reloadKey: number }) {
  const [scope, setScope] = useState("mine");
  const list = usePaged<CodeQuestion>(
    async (offset, limit) => {
      const page = await codebaseApi.questions(offset, limit, repoId, scope === "mine");
      return { items: page.questions, next: page.next_offset };
    },
    `${repoId}-${scope}-${reloadKey}`,
    "codebase-questions",
  );
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5, height: { lg: "100%" }, minHeight: 0, p: 1.5, border: { lg: `1px solid ${color.hairline}` }, borderRadius: { lg: radii.xl }, bgcolor: { lg: color.raised }, boxSizing: "border-box" }}>
      <PillButton startIcon={<AddRoundedIcon />} onClick={onNew} sx={{ width: "100%" }}>New question</PillButton>
      <Segmented value={scope} onChange={setScope} options={[{ id: "mine", label: "Yours" }, { id: "all", label: "Everyone's" }]} />
      <Box sx={{ flex: 1, minHeight: 0, overflowY: { lg: "auto" }, mx: -0.5, px: 0.5 }}>
        {list.loading ? (
          <Box sx={{ display: "grid", gap: 1 }}>{[0, 1, 2].map((i) => <Skeleton key={i} variant="rounded" height={44} />)}</Box>
        ) : list.items.length ? (
          <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none", display: "grid", gap: 0.25 }}>
            {list.items.map((row) => (
              <li key={row.id}>
                <ButtonBase onClick={() => onOpen(row.id)} aria-current={row.id === selected ? "true" : undefined}
                  sx={{ display: "block", width: "100%", textAlign: "left", px: 1.25, py: 1, borderRadius: radii.md, bgcolor: row.id === selected ? color.selFill : "transparent", "&:hover": { bgcolor: row.id === selected ? color.selFill : color.hoverFill } }}>
                  <Typography sx={{ ...typography.body, color: color.text, overflow: "hidden", textOverflow: "ellipsis", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}>{row.question}</Typography>
                  <Typography sx={{ ...typography.label, fontWeight: font.weight.regular, color: color.muted, mt: 0.25 }}>{[row.project, when(row.created_at)].filter(Boolean).join(" · ")}</Typography>
                </ButtonBase>
              </li>
            ))}
            <LoadMore hasMore={list.hasMore} loading={list.loadingMore} onClick={() => void list.loadMore()} label="Older questions" />
          </Box>
        ) : (
          <Typography sx={{ ...typography.caption, color: color.muted, px: 1.25, py: 1 }}>{scope === "mine" ? "Your questions will appear here." : "Nobody has asked this repository anything yet."}</Typography>
        )}
      </Box>
    </Box>
  );
}

function Thinking() {
  return <Box sx={{ display: "grid", gap: 1 }}><Skeleton width="60%" height={28} /><Skeleton /><Skeleton /><Skeleton width="80%" /></Box>;
}

function CodebaseView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const wsHref = useWsHref();
  const toast = useToast();
  const workspace = useWorkspace();
  const [home, setHome] = useState<CodebaseHome | null>(null);
  const [loadError, setLoadError] = useState("");
  const [draft, setDraft] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState("");
  const [thread, setThread] = useState<CodeQuestion[]>([]);
  const [indexing, setIndexing] = useState(false);
  const [historyKey, setHistoryKey] = useState(0);
  const scroller = useRef<HTMLDivElement | null>(null);
  const input = useRef<HTMLTextAreaElement | null>(null);

  const loadHome = useCallback(async () => {
    try {
      setHome(await codebaseApi.home());
      setLoadError("");
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : String(err));
    }
  }, []);
  useEffect(() => { void loadHome(); }, [loadHome]);

  const repo = useMemo(() => {
    if (!home?.repositories.length) return null;
    const wanted = Number(params.get("repo") || 0);
    return home.repositories.find((r) => r.id === wanted) || home.repositories[0];
  }, [home, params]);
  const projectId = repo && repo.projects.some((p) => p.id === Number(params.get("project") || 0)) ? Number(params.get("project")) : 0;
  const branch = (repo && (params.get("branch") || repo.product_branch || repo.indexes[0]?.branch)) || "";
  const index = repo?.indexes.find((row) => row.branch === branch);
  const ready = index?.status === "ready";
  const busyIndex = Boolean(index && (index.status === "queued" || index.status === "indexing"));
  const openId = Number(params.get("q") || 0);
  const scopeName = repo ? (repo.projects.find((p) => p.id === projectId)?.name || repo.name) : "";
  const last = thread[thread.length - 1];

  const setParams = useCallback((next: Record<string, string | number | null>) => {
    const query = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(next)) {
      if (value === null || value === "" || value === 0) query.delete(key);
      else query.set(key, String(value));
    }
    router.replace(`${pathname}${query.toString() ? `?${query}` : ""}`, { scroll: false });
  }, [params, pathname, router]);

  useEffect(() => { if (repo) setRepositoryChoice(repo.id); }, [repo]);

  // While the chosen branch is being read, follow it and refresh when it changes state.
  useEffect(() => {
    if (!index || !busyIndex) return;
    const timer = window.setInterval(async () => {
      try {
        const now = await codebaseApi.index(index.id);
        if (now.status !== index.status || now.step !== index.step) void loadHome();
      } catch { /* keep polling */ }
    }, 4000);
    return () => window.clearInterval(timer);
  }, [index, busyIndex, loadHome]);

  const [threadLoading, setThreadLoading] = useState(false);
  useEffect(() => {
    if (!openId) { setThread([]); return; }
    if (thread.some((row) => row.id === openId)) return; // just asked: already shown
    let live = true;
    setThreadLoading(true);
    codebaseApi.thread(openId)
      .then((data) => { if (live) setThread(data.thread); })
      .catch(() => {
        // A link to a question that no longer exists: back to a fresh question, one question box.
        if (!live) return;
        setThread([]);
        const query = new URLSearchParams(window.location.search);
        query.delete("q");
        router.replace(`${pathname}${query.toString() ? `?${query}` : ""}`, { scroll: false });
      })
      .finally(() => { if (live) setThreadLoading(false); });
    return () => { live = false; };
  }, [openId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (thread.length > 1) scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [thread.length]);

  async function send(text: string) {
    if (!repo || !text.trim() || asking) return;
    const parentId = last?.id ?? null;
    setAsking(true);
    setAskError("");
    try {
      const row = await codebaseApi.ask({ question: text.trim(), repository_id: repo.id, branch, project_id: projectId || null, parent_id: parentId });
      setDraft("");
      if (parentId) setThread((rows) => [...rows, row]);
      else {
        setThread([row]);
        setParams({ q: row.id });
      }
      setHistoryKey((k) => k + 1);
    } catch (err) {
      setAskError(err instanceof Error ? err.message : String(err));
    } finally {
      setAsking(false);
    }
  }

  function startNew() {
    setParams({ q: null });
    setDraft("");
    setAskError("");
    window.setTimeout(() => input.current?.focus(), 50);
  }

  async function feedback(row: CodeQuestion, value: "" | "up" | "down") {
    setThread((rows) => rows.map((r) => (r.id === row.id ? { ...r, feedback: value } : r)));
    try { await codebaseApi.feedback(row.id, value); } catch { toast("Could not save your feedback.", { tone: "error" }); }
  }

  if (loadError) return <PageBody><Banner severity="error">{loadError}</Banner></PageBody>;
  if (!home) return <PageBody><LinearProgress aria-label="Loading" /></PageBody>;
  if (!repo) {
    return (
      <PageBody>
        <EmptyState icon={AutoAwesomeOutlinedIcon} title="Ask how your product works" action={home.can_setup ? <PillButton href={wsHref("/settings/repositories")}>Add a repository</PillButton> : undefined}>
          {home.can_setup ? "Add your product's repository in Settings → Repositories. Loop reads its code, and then anyone can ask how the product works in plain words." : "Ask a workspace admin to add the product's repository in Settings → Repositories."}
        </EmptyState>
      </PageBody>
    );
  }

  // One question box at a time: centred until a conversation is on screen, then docked at the bottom.
  const landing = !thread.length;
  const answersReady = home.answers_ready;

  function composer(hero: boolean) {
    return (
      <Box component="form" onSubmit={(e: FormEvent) => { e.preventDefault(); void send(draft); }}>
            {askError ? <Box sx={{ mb: 1.5 }}><Banner severity={/not ready/i.test(askError) ? "info" : "error"}>{askError}</Banner></Box> : null}
        <Box sx={{ borderRadius: radii.xl, border: `1px solid ${hero ? color.brandLine : color.hairline}`, bgcolor: color.raised, overflow: "hidden", boxShadow: hero ? shadow.raised : "none", "&:focus-within": { borderColor: color.focus, boxShadow: hero ? shadow.focus : "none" } }}>
        {!answersReady ? (
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: 2, py: 1, bgcolor: color.wash, borderBottom: `1px solid ${color.hairline}` }}>
            <InfoOutlinedIcon sx={{ fontSize: 16, color: color.muted }} />
            <Typography sx={{ ...typography.caption, color: color.muted, flex: 1 }}>No AI model is set up, so answers list the matching code only.</Typography>
            {workspace.allows("connections.manage") ? <Link component={NextLink} href={wsHref("/settings/connections")} sx={{ ...typography.caption, color: color.text, fontWeight: font.weight.medium }}>Set up AI models</Link> : null}
          </Box>
        ) : null}
        <Box sx={{ display: "flex", alignItems: "flex-end", gap: 1, p: 1, pl: 2 }}>
          <InputBase
            inputRef={input}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(draft); } }}
            placeholder={!ready ? "This version is not ready to answer yet" : last ? "Ask a follow-up" : `Ask anything about ${scopeName}`}
            inputProps={{ "aria-label": last ? "Follow-up question" : "Your question" }}
            disabled={!ready || asking}
            multiline
            maxRows={6}
            minRows={hero ? 3 : 1}
                sx={{ flex: 1, py: 0.75, ...typography.bodyLg }}
          />
          <Tooltip title="Ask (Enter)">
            <span>
              <IconButton type="submit" aria-label="Ask" disabled={!ready || asking || !draft.trim()}
                sx={{ bgcolor: color.ink, color: color.onInk, "&:hover": { bgcolor: color.inkHover }, "&.Mui-disabled": { bgcolor: color.wash, color: color.subtle } }}>
                <ArrowUpwardRoundedIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
        </Box>
        </Box>
      </Box>
    );
  }

  const statusText = ready
    ? `Up to date · read ${when(index?.indexed_at ?? null)}`
    : index?.status === "failed" ? "Could not read this version"
      : busyIndex ? indexLabel(index) : "Not read yet";

  return (
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0,1fr)", lg: "300px minmax(0,1fr)" }, height: { lg: `calc(100vh - ${chrome.header}px)` }, overflow: { lg: "hidden" }, minWidth: 0 }}>
      {/* Questions */}
      <Box sx={{ order: { xs: 2, lg: 1 }, minHeight: 0, p: 2, borderRight: { lg: `1px solid ${color.hairline}` }, borderTop: { xs: `1px solid ${color.hairline}`, lg: 0 } }}>
        <QuestionList repoId={repo.id} selected={thread[0]?.id || 0} onOpen={(id) => setParams({ q: id })} onNew={startNew} reloadKey={historyKey} />
      </Box>

      {/* Conversation */}
      <Box sx={{ order: { xs: 1, lg: 2 }, minWidth: 0, minHeight: 0, display: "flex", flexDirection: "column" }}>
        {/* Scope: repository › part › version, one contained bar */}
        <Box sx={{ px: { xs: 2, md: 3 }, py: 1.5, borderBottom: `1px solid ${color.hairline}` }}>
          <Box sx={{ maxWidth: COLUMN, mx: "auto" }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "nowrap", minWidth: 0 }}>
            <Box sx={{ display: "inline-flex", alignItems: "stretch", flexWrap: "nowrap", flex: "0 1 auto", minWidth: 0, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised, overflowX: "auto", overflowY: "hidden", scrollbarWidth: "none" }}>
              <ScopeSegment icon={<Inventory2OutlinedIcon />} label="Repository" current={repo.name}
                choices={home.repositories.map((row) => ({ value: String(row.id), label: row.name }))}
                onPick={(v) => setParams({ repo: Number(v), project: null, branch: null, q: null })} />
              <Divider />
              <ScopeSegment icon={<FolderOutlinedIcon />} label="Part of the product" current={projectId ? scopeName : "Whole repository"}
                choices={[{ value: "0", label: "Whole repository" }, ...repo.projects.map((p) => ({ value: String(p.id), label: p.name, hint: p.path }))]}
                onPick={(v) => setParams({ project: Number(v) })} />
              <Divider />
              <ScopeSegment icon={<CallSplitRoundedIcon />} label={`Branch · ${statusText}`} current={branch}
                trailing={<Tooltip title={statusText}><Box component="span" aria-label={statusText} sx={{ width: 8, height: 8, borderRadius: radii.round, bgcolor: statusColor(index), flexShrink: 0 }} /></Tooltip>}
                choices={[
                  ...repo.indexes.map((row) => ({ value: row.branch, label: row.branch, hint: row.product ? "Live product" : row.status === "ready" ? "" : indexLabel(row) })),
                  ...(home.can_index ? [{ value: "__other__", label: "Another branch…", accent: true }] : []),
                ]}
                onPick={(v) => (v === "__other__" ? setIndexing(true) : setParams({ branch: v === repo.product_branch ? null : v }))} />
            </Box>
            {home.can_setup ? (
              <Tooltip title="Set up repositories, parts and branches">
                <IconButton component={NextLink} href={wsHref("/settings/repositories")} aria-label="Set up repositories" sx={{ flexShrink: 0, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, width: 42, height: 42, color: color.muted }}>
                  <SettingsOutlinedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            ) : null}
          </Box>
          {busyIndex || index?.status === "failed" || (!ready && !busyIndex) ? (
            <Box sx={{ mt: 1.25 }}>
              <Banner severity={index?.status === "failed" ? "error" : "info"}>
                {index?.status === "failed" ? `Could not read ${branch}. ${index.error || ""}` : busyIndex ? `Reading ${branch}: ${index?.step || "waiting to start"}. You can ask as soon as it is ready.`
                  : home.can_index ? `${branch} has not been read yet. Read it from Settings → Repositories.` : `${branch} has not been read yet. Ask a workspace admin.`}
              </Banner>
              {busyIndex ? <LinearProgress aria-label="Reading the code" sx={{ mt: 1, borderRadius: radii.pill }} /> : null}
            </Box>
          ) : null}
          </Box>
        </Box>

        {/* Answers */}
        <Box ref={scroller} sx={{ flex: 1, minHeight: 0, overflowY: { lg: "auto" }, overscrollBehavior: { lg: "contain" } }}>
          <Box sx={{ maxWidth: COLUMN, mx: "auto", px: { xs: 2, md: 3 }, py: 3, boxSizing: "content-box" }}>
            {threadLoading && !thread.length ? <Thinking /> : thread.length ? (
              <Box sx={{ display: "grid", gap: 2 }}>
                {thread.map((item) => (
                  <AnswerBlock key={item.id} item={item} onFeedback={(value) => void feedback(item, value)} onFollowUp={(text) => (ready ? void send(text) : setDraft(text))} />
                ))}
                {asking ? <Thinking /> : null}
              </Box>
            ) : (
              <Box sx={{ minHeight: { lg: "calc(100vh - 260px)" }, display: "flex", flexDirection: "column", justifyContent: "center", py: { xs: 2, md: 4 } }}>
                <Box sx={{ textAlign: "center", mb: 3 }}>
                  <Box sx={{ width: 48, height: 48, mx: "auto", mb: 2, borderRadius: radii.lg, bgcolor: color.brandFill, color: color.brandText, display: "grid", placeItems: "center" }}>
                    <AutoAwesomeOutlinedIcon />
                  </Box>
                  <Typography component="h1" sx={{ ...typography.headline, color: color.text }}>Ask how {scopeName} works</Typography>
                  <Typography sx={{ mt: 1, ...typography.bodyLg, color: color.muted, maxWidth: 520, mx: "auto" }}>
                    Plain-language answers from the code. No code knowledge needed.
                  </Typography>
                </Box>
                {composer(true)}
                <Box sx={{ mt: 2, display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
                  {STARTERS.map((starter) => (
                    <ButtonBase key={starter.title} disabled={!ready} onClick={() => { setDraft(starter.text(scopeName)); input.current?.focus(); }}
                      sx={{ display: "block", textAlign: "left", px: 1.75, py: 1.25, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, bgcolor: color.raised, "&:hover": { borderColor: color.hairlineHover, bgcolor: color.hoverFill } }}>
                      <Typography sx={{ ...typography.label, color: color.muted }}>{starter.title}</Typography>
                      <Typography sx={{ mt: 0.25, ...typography.body, color: color.text }}>{starter.text(scopeName).trim()}{starter.text(scopeName).endsWith(" ") ? " …" : ""}</Typography>
                    </ButtonBase>
                  ))}
                </Box>
                {asking ? <Box sx={{ mt: 4 }}><Thinking /></Box> : null}
              </Box>
            )}
          </Box>
        </Box>

        {/* Question box: docked at the bottom once a conversation is open */}
        {!landing ? (
          <Box sx={{ borderTop: `1px solid ${color.hairline}`, bgcolor: color.page, position: { xs: "sticky", lg: "static" }, bottom: 0, zIndex: 1 }}>
            <Box sx={{ maxWidth: COLUMN, mx: "auto", px: { xs: 2, md: 3 }, py: 2, boxSizing: "content-box" }}>{composer(false)}</Box>
          </Box>
        ) : null}
      </Box>

      <IndexOtherDialog
        open={indexing}
        repo={repo}
        onClose={() => setIndexing(false)}
        onQueued={(row) => {
          setIndexing(false);
          toast(`Reading ${row.branch}. You can ask it when it is ready.`, { tone: "success" });
          setParams({ branch: row.branch });
          void loadHome();
        }}
      />
    </Box>
  );
}

export default function CodebasePage() {
  return (
    <Suspense fallback={null}>
      <CodebaseView />
    </Suspense>
  );
}
