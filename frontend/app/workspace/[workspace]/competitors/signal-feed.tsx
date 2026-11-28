"use client";
import { useEffect, useRef, useState } from "react";
import { remember, remembered } from "@/lib/remember";
import { parseUtc } from "@/app/ui/platform";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import TextField from "@mui/material/TextField";
import MenuItem from "@mui/material/MenuItem";
import InputAdornment from "@mui/material/InputAdornment";
import Drawer from "@mui/material/Drawer";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Pagination from "@mui/material/Pagination";
import Link from "@mui/material/Link";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import ArrowOutwardRounded from "@mui/icons-material/ArrowOutwardRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import StarRoundedIcon from "@mui/icons-material/StarRounded";
import StarBorderRoundedIcon from "@mui/icons-material/StarBorderRounded";
import TravelExploreOutlinedIcon from "@mui/icons-material/TravelExploreOutlined";
import AdjustRoundedIcon from "@mui/icons-material/AdjustRounded";
import { api, type Competitor, type FeedSignal } from "@/lib/api";
import { useWorkspace } from "@/app/workspace";
import { Banner, EmptyState, PillButton, RemoveButton, StatusChip, type StatusTone } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { workspaceLocale } from "@/lib/workspace-time";

export type FeedView = "news" | "industry" | "ai" | "starred";
const PAGE = 15;
// Stored timestamps are naive UTC.
const day = (value?: string | null) => parseUtc(value)?.toLocaleDateString(workspaceLocale(), { day: "numeric", month: "short" }) ?? "—";
const year = (value?: string | null) => parseUtc(value)?.getFullYear() ?? "";
const clamp = (lines: number) => ({ display: "-webkit-box", WebkitLineClamp: lines, WebkitBoxOrient: "vertical", overflow: "hidden" }) as const;

const NEWS_TAGS = ["all", "In the news", "Feature Release", "Feature Signal", "Price Change"];
const INDUSTRY_TAGS = ["all", "Industry News", "Feature Release", "Compliance", "Integration"];
const AI_TAGS = ["all", "Voice & speech", "New model", "Agent setup", "Tooling", "Research"];
const TAG_LABEL: Record<string, string> = { all: "All", "In the news": "In the news", "Feature Release": "Launches", "Feature Signal": "Product signals", "Price Change": "Pricing", "Industry News": "Industry", Compliance: "Regulation", Integration: "Integrations" };
const TONE: Record<string, StatusTone> = { "Feature Release": "ink", "Price Change": "warning", Compliance: "info", "New model": "ink", "Voice & speech": "ink" };

function StarToggle({ row, onToggle }: { row: FeedSignal; onToggle: (row: FeedSignal) => void }) {
  const on = Boolean(row.starred);
  return (
    <Tooltip title={on ? "Remove from starred" : "Star this update"}>
      <IconButton size="small" onClick={() => onToggle(row)} aria-label={on ? "Remove from starred" : "Star this update"} aria-pressed={on}>
        {on ? <StarRoundedIcon sx={{ fontSize: 20, color: color.warning }} /> : <StarBorderRoundedIcon sx={{ fontSize: 20, color: color.muted }} />}
      </IconButton>
    </Tooltip>
  );
}

function Row({ row, onOpen, onStar }: { row: FeedSignal; onOpen: (row: FeedSignal) => void; onStar?: (row: FeedSignal) => void }) {
  return (
    <Box component="article" sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "88px minmax(0,1fr) auto" }, gap: { xs: 1, md: 2.5 }, px: { xs: 2, md: 2.5 }, py: 2, borderTop: `1px solid ${color.hairline}`, "&:first-of-type": { borderTop: 0 }, "&:hover": { bgcolor: color.hoverFill } }}>
      <Box sx={{ display: { xs: "flex", md: "block" }, gap: 1, alignItems: "baseline" }}>
        <Typography sx={{ ...typography.subheading, fontVariantNumeric: "tabular-nums" }}>{day(row.seen_at)}</Typography>
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{year(row.seen_at)}</Typography>
      </Box>
      <Box sx={{ minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 0.5 }}>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: color.muted, textTransform: "uppercase", letterSpacing: ".04em" }}>{row.competitor_name}</Typography>
          <StatusChip label={TAG_LABEL[row.news_tag] || row.news_tag} tone={TONE[row.news_tag] || "default"} />
          {row.relevant === false ? <StatusChip label="Low relevance" /> : null}
          {row.similar ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>+{row.similar} similar {row.similar === 1 ? "story" : "stories"}</Typography> : null}
        </Box>
        <Typography component="h3" sx={{ ...clamp(2), fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, lineHeight: 1.45, overflowWrap: "anywhere" }}>
          <Link component="button" type="button" onClick={() => onOpen(row)} underline="hover" color="inherit" sx={{ textAlign: "left", font: "inherit", verticalAlign: "baseline" }}>{row.display_title || row.title}</Link>
        </Typography>
        {row.summary && row.summary !== row.title ? <Typography sx={{ ...clamp(2), mt: 0.5, fontSize: font.size.caption, color: color.muted, lineHeight: 1.55, overflowWrap: "anywhere" }}>{row.summary}</Typography> : null}
        {row.why ? (
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mt: 1, color: color.brandText }}>
            <AdjustRoundedIcon sx={{ fontSize: 14 }} aria-hidden />
            <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.medium }}>Why it&apos;s here: {row.why}</Typography>
          </Box>
        ) : null}
      </Box>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 0.5, justifyContent: { xs: "flex-start", md: "flex-end" } }}>
        {onStar ? <StarToggle row={row} onToggle={onStar} /> : null}
        {row.url ? (
          <Tooltip title="Open the original">
            <IconButton size="small" component="a" href={row.url} target="_blank" rel="noopener noreferrer" aria-label={`Open the original: ${row.title}`}>
              <ArrowOutwardRounded sx={{ fontSize: 18 }} />
            </IconButton>
          </Tooltip>
        ) : null}
      </Box>
    </Box>
  );
}

export default function SignalFeed({ view, rivals, tick }: { view: FeedView; rivals: Competitor[]; tick: number }) {
  const { allows } = useWorkspace();
  const canStar = allows("marketwatch.manage");
  const [tag, setTag] = useState("all");
  const [q, setQ] = useState("");
  const [rival, setRival] = useState(0);
  const [focus, setFocus] = useState("all");
  const [page, setPage] = useState(1);
  const [showAll, setShowAll] = useState(false);
  // Shown before with the default filters: start from it, so going back to Market watch needs no skeleton.
  const [firstSeen] = useState(() => remembered<{ signals: FeedSignal[]; starred?: FeedSignal[]; total: number; hidden?: number }>(
    `feed|${JSON.stringify([view === "starred" ? "all" : view, "", 0, "all", "all", false, 1, view === "starred"])}`));
  const [rows, setRows] = useState<FeedSignal[]>(() => firstSeen?.signals ?? []);
  const [starred, setStarred] = useState<FeedSignal[]>(() => firstSeen?.starred ?? []);
  const [total, setTotal] = useState(firstSeen?.total ?? 0);
  const [hidden, setHidden] = useState(firstSeen?.hidden ?? 0);
  const [loading, setLoading] = useState(!firstSeen);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<FeedSignal | null>(null);
  const starredOnly = view === "starred";
  const feedView = view === "starred" ? "all" : view;

  async function toggleStar(row: FeedSignal) {
    const next = !row.starred;
    const update = (item: FeedSignal) => (item.id === row.id ? { ...item, starred: next } : item);
    setRows((current) => (starredOnly && !next ? current.filter((item) => item.id !== row.id) : current.map(update)));
    setStarred((current) => (next ? [{ ...row, starred: true }, ...current] : current.filter((item) => item.id !== row.id)));
    if (selected?.id === row.id) setSelected({ ...row, starred: next });
    try { await api.starNews(row.id, next); } catch (e) { setError(String(e)); }
  }

  // Wait only while someone types in the search box; a tab, filter or page change loads at once.
  const lastQuery = useRef(q);
  useEffect(() => {
    let active = true;
    const memoryKey = `feed|${JSON.stringify([feedView, q, rival, focus, tag, showAll, page, starredOnly])}`;
    type Feed = { signals: FeedSignal[]; starred?: FeedSignal[]; total: number; hidden?: number };
    const show = (data: Feed) => { setRows(data.signals); setStarred(data.starred || []); setTotal(data.total); setHidden(data.hidden || 0); };
    const seen = remembered<Feed>(memoryKey);
    if (seen) { show(seen); setLoading(false); } else setLoading(true);
    setError("");
    const typing = lastQuery.current !== q;
    lastQuery.current = q;
    const timer = setTimeout(() => api.competitorSignals({
      view: feedView, q, rival, focus, tag, snapshots: showAll, starred: starredOnly, show_all: showAll, offset: (page - 1) * PAGE, limit: PAGE,
    }).then((data) => {
      if (!active) return;
      show(remember(memoryKey, data));
    }).catch((e) => { if (active) setError(String(e)); }).finally(() => { if (active) setLoading(false); }), typing ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [feedView, q, rival, focus, tag, showAll, page, tick, starredOnly]);

  const tags = feedView === "ai" ? AI_TAGS : feedView === "industry" ? INDUSTRY_TAGS : NEWS_TAGS;
  const reset = () => setPage(1);
  // Starred items show first on page 1 of the main feed; the Starred view lists them alone.
  const list = !starredOnly && page === 1 ? [...starred.map((r) => ({ ...r, starred: true })), ...rows] : rows;

  return (
    <Box>
      <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden" }}>
        <Box sx={{ p: 2, display: "grid", gap: 1.5, borderBottom: `1px solid ${color.hairline}` }}>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: feedView === "news" ? "minmax(0,1fr) 200px 200px" : "minmax(0,1fr) 200px" }, gap: 1.5 }}>
            <TextField size="small" placeholder={feedView === "ai" ? "Search AI updates" : "Search news, competitors, topics"} value={q} onChange={(e) => { setQ(e.target.value); reset(); }}
              slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search updates" } }} />
            {feedView === "news" ? (
              <TextField select size="small" label="Competitor" value={rival} onChange={(e) => { setRival(Number(e.target.value)); reset(); }}>
                <MenuItem value={0}>All competitors</MenuItem>
                {rivals.filter((r) => r.active !== false).map((r) => <MenuItem key={r.id} value={r.id}>{r.name}</MenuItem>)}
              </TextField>
            ) : null}
            <TextField select size="small" label="Product area" value={focus} onChange={(e) => { setFocus(e.target.value); reset(); }}>
              <MenuItem value="all">All areas</MenuItem>
              <MenuItem value="Voicebots">Voice agents</MenuItem>
              <MenuItem value="Omnichannel orchestration">Omnichannel</MenuItem>
              <MenuItem value="Platform">Platform &amp; models</MenuItem>
            </TextField>
          </Box>
          {!starredOnly ? (
            <Box role="group" aria-label="Type of update" sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
              {tags.map((label) => <PillButton key={label} size="small" variant={tag === label ? "filled" : "gray"} aria-pressed={tag === label} onClick={() => { setTag(label); reset(); }}>{TAG_LABEL[label] || label}</PillButton>)}
            </Box>
          ) : null}
        </Box>
        {error ? <Box sx={{ p: 2 }}><Banner severity="error">{error}</Banner></Box> : null}
        {loading ? <Box sx={{ p: 2.5, display: "grid", gap: 2 }}>{[1, 2, 3, 4].map((n) => <Skeleton key={n} variant="rounded" height={72} />)}</Box>
          : !list.length ? (
            <Box sx={{ p: 3 }}>
              <EmptyState icon={TravelExploreOutlinedIcon} title={starredOnly ? "Nothing starred yet" : "No relevant updates"}
                action={hidden && !showAll ? <PillButton size="small" variant="gray" onClick={() => { setShowAll(true); reset(); }}>Show {hidden} hidden items</PillButton> : undefined}>
                {starredOnly ? "Star an update to keep it here." : hidden ? `${hidden} items were found but don't match your market. Refresh later for new articles.` : "Try another filter, or refresh the sources."}
              </EmptyState>
            </Box>
          ) : <Box>{list.map((row) => <Row key={`${row.id}-${row.starred ? "s" : ""}`} row={row} onOpen={setSelected} onStar={canStar ? toggleStar : undefined} />)}</Box>}
        <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 2, flexWrap: "wrap", px: 2.5, py: 1.5, borderTop: `1px solid ${color.hairline}` }}>
          <Typography role="status" sx={{ fontSize: font.size.label, color: color.muted }}>
            {loading ? "Loading…" : `${total} ${starredOnly ? "starred" : "relevant"} update${total === 1 ? "" : "s"}${hidden && !showAll ? ` · ${hidden} hidden as not relevant to your market` : showAll ? " · showing everything, including low-relevance items" : ""}`}
          </Typography>
          {!starredOnly && (hidden || showAll) ? <PillButton size="small" variant="text" onClick={() => { setShowAll((v) => !v); reset(); }}>{showAll ? "Show only relevant" : "Show hidden items"}</PillButton> : null}
        </Box>
      </Paper>
      {!loading && total > PAGE ? <Pagination aria-label="Update pages" count={Math.ceil(total / PAGE)} page={page} onChange={(_, p) => { setPage(p); (document.querySelector("[data-section-scroll]") ?? window).scrollTo({ top: 0, behavior: "smooth" }); }} sx={{ mt: 3 }} /> : null}
      <Drawer anchor="right" open={Boolean(selected)} onClose={() => setSelected(null)} slotProps={{ paper: { sx: { width: { xs: "100%", md: 640 }, p: { xs: 2.5, md: 4 } } } }}>
        {selected ? <>
          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", mb: 2 }}>
            <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
              <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>{selected.competitor_name}</Typography>
              <StatusChip label={TAG_LABEL[selected.news_tag] || selected.news_tag} tone={TONE[selected.news_tag] || "default"} />
            </Box>
            <Box sx={{ display: "flex", alignItems: "center" }}>
              {canStar ? <StarToggle row={selected} onToggle={toggleStar} /> : null}
              <RemoveButton title="Close details" onClick={() => setSelected(null)} />
            </Box>
          </Box>
          <Typography component="h2" sx={{ ...typography.title, lineHeight: 1.35, mb: 1 }}>{selected.display_title || selected.title}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted, mb: 2.5 }}>Found {day(selected.seen_at)} {year(selected.seen_at)} · {selected.is_snapshot ? "website snapshot; release date not verified" : selected.release_status}</Typography>
          {selected.why ? <Box sx={{ p: 2, borderRadius: radii.lg, bgcolor: color.brandFill, mb: 2.5 }}><Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: color.brandText }}>Why it&apos;s here</Typography><Typography sx={{ fontSize: font.size.caption, mt: 0.5 }}>{selected.why}</Typography></Box> : null}
          {/* A brief of the saved page, not its raw text: the full article is one click away. */}
          {selected.brief ? <>
            <Typography sx={{ ...typography.overline, color: color.muted, mb: 0.75 }}>Summary</Typography>
            <Typography sx={{ fontSize: font.size.body, lineHeight: 1.7, overflowWrap: "anywhere" }}>{selected.brief}</Typography>
          </> : (
            <Typography sx={{ fontSize: font.size.body, color: color.muted, lineHeight: 1.7 }}>A news headline: Market watch has only the headline. Open the original to read the article.</Typography>
          )}
          {selected.points?.length ? (
            <Box sx={{ mt: 2.5 }}>
              <Typography sx={{ ...typography.overline, color: color.muted, mb: 0.75 }}>Key points</Typography>
              <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 1 }}>
                {selected.points.map((point) => (
                  <Typography component="li" key={point} sx={{ fontSize: font.size.body, lineHeight: 1.6, overflowWrap: "anywhere" }}>{point}</Typography>
                ))}
              </Box>
            </Box>
          ) : null}
          {feedView === "ai" && selected.product_relevance ? <Box sx={{ mt: 2.5, p: 2, borderRadius: radii.lg, border: `1px solid ${color.hairline}` }}><Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>What to explore</Typography><Typography sx={{ fontSize: font.size.caption, mt: 0.5 }}>{selected.product_relevance}</Typography></Box> : null}
          <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 2.5 }}>Summarised from the saved page. The date is when Market watch found it, not when it was published.</Typography>
          {selected.url ? <PillButton sx={{ mt: 2 }} variant="gray" endIcon={<ArrowOutwardRounded />} href={selected.url} target="_blank" rel="noopener noreferrer">Read the original</PillButton> : null}
        </> : null}
      </Drawer>
    </Box>
  );
}
