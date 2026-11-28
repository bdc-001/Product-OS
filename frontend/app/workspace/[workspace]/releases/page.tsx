"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { remember, remembered } from "@/lib/remember";
import NextLink from "next/link";
import { Box, Button, Chip, IconButton, Link, LinearProgress, MenuItem, Tooltip, Tab, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TableSortLabel, Tabs, TextField, Typography } from "@mui/material";
import { Banner, EmptyState, FrostCard, LoadingBlock, LoadMore, PageBody, PageHeader, PillButton, Section, SectionLayout, SideDrawer, Stack, StatusChip, useConfirm, useSectionView, useToast, viewHref, type SectionNavGroup } from "@/app/ui";
import CheckCircleOutlineRoundedIcon from "@mui/icons-material/CheckCircleOutlineRounded";
import AutorenewRoundedIcon from "@mui/icons-material/AutorenewRounded";
import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import ReplayRoundedIcon from "@mui/icons-material/ReplayRounded";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import CodeOutlinedIcon from "@mui/icons-material/CodeOutlined";
import ErrorOutlineRoundedIcon from "@mui/icons-material/ErrorOutlineRounded";
import NewReleasesOutlinedIcon from "@mui/icons-material/NewReleasesOutlined";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import RateReviewOutlinedIcon from "@mui/icons-material/RateReviewOutlined";
import ScheduleRoundedIcon from "@mui/icons-material/ScheduleRounded";
import TravelExploreRoundedIcon from "@mui/icons-material/TravelExploreRounded";
import { useRefresh } from "@/app/refresh";
import { useWorkspace } from "@/app/workspace";
import { loadReleases, RELEASE_STATUSES, releaseName, releaseStatus, releaseSummary, releaseTitle, type ReleaseQuery, type ReleaseSort, type ReleaseView, type ReleaseWorkspace } from "@/lib/releases";
import { color, font, radii } from "@/app/ui/tokens";

const labels: Record<string, string> = { approve: "Buyer-facing", skip: "Not selected", defer: "Not selected", unassessed: "Not assessed", draft: "Draft", published: "Published", approved_locally: "Approved · local only" };
function Association({ value }: { value: string }) {
  return value === "commit" ? null : <Typography variant="caption" color="text.secondary">{value === "branch" ? "Linked by branch · commit not recorded" : "Related feature content · release commit not recorded"}</Typography>;
}
function Detail({ release }: { release: ReleaseView }) {
  const [tab, setTab] = useState("shipped");
  return <FrostCard sx={{ p: { xs: 2, md: 3 }, minWidth: 0 }}>
    <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" alignItems="center">
      <Typography component="h2" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold, overflowWrap: "anywhere", flex: 1 }}>{releaseTitle(release)}</Typography>
      <StatusChip dot label={(releaseStatus[release.status] || releaseStatus.detected).label} tone={(releaseStatus[release.status] || releaseStatus.detected).tone} />
    </Stack>
    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{releaseSummary(release)}</Typography>
    <Box sx={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0,1fr))", gap: 1, my: 3 }}>
      {[["Buyer-facing rows", release.counts.buyer_facing], ["Files available", release.counts.artifacts], ["Release notes", release.jobs.length]].map(([label, count]) => <Box key={label} sx={{ p: 1.5, border: `1px solid ${color.hairline}`, borderRadius: radii.xl }}><Typography sx={{ fontSize: font.size.metric, fontWeight: font.weight.semibold }}>{count}</Typography><Typography sx={{ fontSize: font.size.label, color: color.muted }}>{label}</Typography></Box>)}
    </Box>
    <Tabs value={tab} onChange={(_, value) => setTab(value)} variant="scrollable" allowScrollButtonsMobile sx={{ mb: 3, borderBottom: `1px solid ${color.hairline}` }} aria-label="Release details">
      <Tab value="shipped" label="What shipped" /><Tab value="buyers" label="Buyer-facing" /><Tab value="files" label="Files" /><Tab value="notes" label="Release notes" />
    </Tabs>
    {tab === "shipped" && <>
      {!!release.commits.length && <Box sx={{ mb: 3 }}><Section title="Changes included" count={release.commits.length}><Stack spacing={1}>{release.commits.map((commit) => <Stack key={commit.sha} direction="row" spacing={1} useFlexGap flexWrap="wrap" alignItems="center">
        <Typography variant="body2" sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{commit.subject.replace(/^Merged in /, "").replace(/ \(pull request #\d+\)$/, "")}</Typography>
        {(commit.products || []).map((product) => <Chip key={product} size="small" label={product} />)}
        <Typography variant="caption" color="text.secondary">{(commit.merged_at || "").slice(0, 10)} · {commit.sha.slice(0, 7)}</Typography>
      </Stack>)}</Stack></Section></Box>}
      {release.changes.length ? <Stack spacing={2}>{release.changes.map((change, i) => <Box key={i} sx={{ pb: 2, borderBottom: `1px solid ${color.hairline}` }}>
        <Typography sx={{ fontWeight: font.weight.semibold }}>{change.name}</Typography>
        {change.what && <Typography variant="body2" sx={{ mt: .5 }}>{change.what}</Typography>}
        <Stack direction="row" spacing={1} sx={{ mt: 1 }}>{change.internal && <Chip size="small" label="Internal" />}{change.confidence && <Chip size="small" label={`${change.confidence.toLowerCase()} confidence`} />}</Stack>
        {change.evidence && <Box component="details" sx={{ mt: 1, fontSize: font.size.caption, color: color.muted }}><summary>Source evidence</summary><Typography variant="body2" sx={{ mt: 1, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{change.evidence}</Typography></Box>}
      </Box>)}</Stack> : <EmptyState>No release summary has been extracted yet. Marketing findings below cover only the changes it assessed.</EmptyState>}
      {!!release.assessments.length && <Box sx={{ mt: 3 }}><Section title="Marketing findings" count={release.assessments.length}><Stack spacing={2}>{release.assessments.map((item, i) => <Box key={i}><Stack direction="row" spacing={1} useFlexGap flexWrap="wrap"><Typography sx={{ fontWeight: font.weight.semibold }}>{item.name}</Typography><Chip size="small" label={labels[item.verdict] || item.verdict} /></Stack><Typography variant="body2" sx={{ mt: .5 }}>{item.summary}</Typography>{item.rationale && <Typography variant="body2" color="text.secondary" sx={{ mt: .5 }}>{item.rationale}</Typography>}</Box>)}</Stack></Section></Box>}
      {!release.changes.length && !release.assessments.length && <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>This release is visible from its merge record. Discovery and drafting have not recorded findings for it.</Typography>}
    </>}
    {tab === "buyers" && <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">Rows linked by release evidence. Buyer-facing reflects the saved Marketing assessment; it does not approve publication.</Typography>
      {release.features.map(feature => <Box key={feature.id} sx={{ pb: 2, borderBottom: `1px solid ${color.hairline}` }}>
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap"><Link component={NextLink} href={feature.url} sx={{ fontWeight: font.weight.semibold }}>{feature.name}</Link><Chip size="small" label={feature.buyer_facing ? "Buyer-facing" : feature.status === "dismissed" ? "Dismissed" : labels[feature.verdict] || feature.verdict} /></Stack>
        <Typography variant="body2" sx={{ mt: 1 }}>{feature.summary}</Typography><Typography variant="caption" color="text.secondary">{feature.module}</Typography>
        {feature.rationale && <Typography variant="body2" color="text.secondary" sx={{ mt: .5 }}>{feature.rationale}</Typography>}
      </Box>)}
      {!release.features.length && <EmptyState>No mastersheet rows are linked to this release. This does not mean every change is internal.</EmptyState>}
      {!!release.campaigns.length && <Section title="Related campaigns"><Stack spacing={2}>{release.campaigns.map(c => <Box key={c.id}><Link component={NextLink} href={c.url}>{c.name} · Campaign {c.id}</Link><Typography variant="body2" color="text.secondary">{c.status}</Typography><Association value={c.association} />{c.error && <Typography variant="body2" color="error">{c.error}</Typography>}</Box>)}</Stack></Section>}
    </Stack>}
    {tab === "files" && <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">Files from release notes and Marketing campaigns.</Typography>
      {release.artifacts.map(a => <Box key={a.url} sx={{ pb: 2, borderBottom: `1px solid ${color.hairline}`, overflowWrap: "anywhere" }}><Link href={a.url} target="_blank" rel="noreferrer">{a.name}</Link><Typography variant="caption" sx={{ display: "block" }} color="text.secondary">{a.source}</Typography><Association value={a.association} />{a.drive_url && a.drive_url !== a.url && <Link href={a.drive_url} target="_blank" rel="noreferrer" sx={{ display: "block", fontSize: font.size.caption, mt: .5 }}>Open in Drive</Link>}</Box>)}
      {!release.artifacts.length && <EmptyState>No accessible files are linked yet. Create content from its feature in Marketing.</EmptyState>}
    </Stack>}
    {tab === "notes" && <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">Release notes are written from the shipped code and filed in Google Drive automatically.</Typography>
      {release.jobs.map(job => {
        const filed = job.status === "uploaded";
        const failed = job.status.startsWith("error:");
        return <Box key={job.id} sx={{ p: 2, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ fontWeight: font.weight.semibold }}>Release notes{job.notes?.length ? ` · ${job.notes.length} feature${job.notes.length === 1 ? "" : "s"}` : ""}</Typography>
            {job.error && <Typography variant="body2" color="error" sx={{ mt: 0.5, overflowWrap: "anywhere" }}>{job.error}</Typography>}
          </Box>
          <StatusChip dot label={filed ? "Approved" : failed ? `Failed: ${job.status.replace("error:", "").replaceAll("_", " ")}` : job.status === "pending_review" ? "Ready for review" : "Generating"} tone={filed ? "success" : failed ? "danger" : job.status === "pending_review" ? "warning" : "info"} />
          {!job.notes?.length && job.url ? <PillButton variant="gray" size="small" href={job.url} target="_blank" rel="noreferrer">Open in Drive</PillButton> : null}
          {/* Every feature has its own note: list them all (the job's link is only the first one). */}
          {job.notes?.length ? <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none", width: "100%", display: "grid", gap: 0.75 }}>
            {job.notes.map((note, i) => <Box component="li" key={`${note.feature}-${i}`} sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", pt: 1, borderTop: `1px solid ${color.hairline}` }}>
              <Typography variant="body2" sx={{ flex: 1, minWidth: 160, overflowWrap: "anywhere" }}>{note.feature}</Typography>
              {note.url ? <PillButton variant="gray" size="small" href={note.url} target="_blank" rel="noreferrer" aria-label={`Open the ${note.feature} note in Google Docs`}>Doc</PillButton> : null}
              {note.pdf_url ? <PillButton variant="text" size="small" href={note.pdf_url} target="_blank" rel="noreferrer" aria-label={`Open the ${note.feature} PDF in Drive`}>PDF</PillButton> : null}
            </Box>)}
          </Box> : null}
        </Box>;
      })}
      {!release.jobs.length && <EmptyState>No release notes for this release yet. They are written after the daily sync detects the merge.</EmptyState>}
    </Stack>}
  </FrostCard>;
}

type JobAction = "regenerate" | "retry" | "publish";

/** One table row's actions: always-visible icon buttons with tooltips, not hidden in a menu (AC-4590). */
function RowActions({ release, view, busy, act }: { release: ReleaseView; view: () => void; busy: boolean; act: (release: ReleaseView, action: JobAction) => void }) {
  const { allows } = useWorkspace();
  const job = release.job;
  const failed = Boolean(job && job.status.startsWith("error:"));
  const inFlight = release.status === "generating" || release.status === "ready_for_review" || job?.status === "detected";
  const name = releaseName(release);
  const icon = (label: string, Icon: typeof VisibilityOutlinedIcon, onClick: () => void, disabled = false) =>
    <Tooltip title={label}><span><IconButton size="small" aria-label={`${label}: ${name}`} disabled={disabled} onClick={onClick} sx={{ color: color.text }}><Icon fontSize="small" /></IconButton></span></Tooltip>;
  return <Stack direction="row" spacing={0.25} justifyContent="flex-end" sx={{ whiteSpace: "nowrap" }}>
    {icon("View", VisibilityOutlinedIcon, view)}
    {job && allows("comms.manage") && !failed && icon(inFlight ? "Regenerate (wait until it finishes)" : "Regenerate", AutorenewRoundedIcon, () => act(release, "regenerate"), busy || inFlight)}
    {job && failed && job.status !== "error:publishing" && allows("comms.manage") && icon("Retry", ReplayRoundedIcon, () => act(release, "retry"), busy)}
    {job && job.status === "error:publishing" && allows("publish.approve") && icon("Retry publish", CloudUploadOutlinedIcon, () => act(release, "publish"), busy)}
    {job?.url && <Tooltip title={(job.notes?.length || 0) > 1 ? `Open the first of ${job.notes!.length} notes in Drive (View lists them all)` : "Open in Drive"}><IconButton size="small" aria-label={`Open in Drive: ${name}`} href={job.url} target="_blank" rel="noreferrer" sx={{ color: color.text }}><OpenInNewRoundedIcon fontSize="small" /></IconButton></Tooltip>}
  </Stack>;
}

const COLUMNS: { id: ReleaseSort | ""; label: string; align?: "right" }[] = [
  { id: "release", label: "Release" }, { id: "date", label: "Date" }, { id: "repository", label: "Repository" },
  { id: "status", label: "Status" }, { id: "", label: "Artifacts" }, { id: "", label: "Actions", align: "right" },
];
const RELEASE_VIEWS = ["all", ...RELEASE_STATUSES] as const;
const STATUS_ICONS: Record<string, typeof NewReleasesOutlinedIcon> = {
  all: NewReleasesOutlinedIcon, failed: ErrorOutlineRoundedIcon, generating: AutorenewRoundedIcon, ready_for_review: RateReviewOutlinedIcon,
  approved: CheckCircleOutlineRoundedIcon, detected: TravelExploreRoundedIcon, upcoming: ScheduleRoundedIcon,
};

function Releases() {
  const { marketingOnly } = useWorkspace();
  const toast = useToast();
  const confirm = useConfirm();
  // Shown before with this URL: start from it, so going back to Release notes needs no skeleton.
  const [data, setData] = useState<ReleaseWorkspace | null>(() => (typeof window === "undefined" ? null : remembered<ReleaseWorkspace>(`releases|${window.location.search}`) ?? null));
  const [rows, setRows] = useState<ReleaseView[]>(() => data?.releases ?? []);
  const [next, setNext] = useState<number | null>(() => data?.next_offset ?? null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [acting, setActing] = useState("");
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [query, setQuery] = useState(params.get("q") || "");
  const [search, setSearch] = useState(query.trim());
  const [status] = useSectionView(RELEASE_VIEWS, "status");
  const { tick } = useRefresh();
  // Repository, dates and sorting live in the URL like the status, so a filtered view can be shared or reloaded.
  const repository = Number(params.get("repository") || 0);
  const dateFrom = params.get("from") || "";
  const dateTo = params.get("to") || "";
  const sort = (["date", "release", "repository", "status"].includes(params.get("sort") || "") ? params.get("sort") : "date") as ReleaseSort;
  const order = params.get("order") === "asc" ? "asc" : "desc";
  const requested = params.get("release");
  // Like useSectionView: start from the live URL (not this render's copy), so quick successive changes all stick.
  const setParams = useCallback((changes: Record<string, string>) => {
    const nextParams = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(changes)) { if (value) nextParams.set(key, value); else nextParams.delete(key); }
    const text = nextParams.toString();
    router.replace(`${pathname}${text ? `?${text}` : ""}`, { scroll: false });
  }, [pathname, router]);
  useEffect(() => { const timer = setTimeout(() => setSearch(query.trim()), 300); return () => clearTimeout(timer); }, [query]);
  const filters: ReleaseQuery = { q: search, status, repository, date_from: dateFrom, date_to: dateTo, sort, order };
  const filterKey = JSON.stringify(filters);
  // Search, filters and sorting run on the server; the table shows 20 releases at a time.
  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    loadReleases({ ...filters, release: requested || "" })
      .then(value => { if (active) { remember(`releases|${window.location.search}`, value); setData(value); setRows(value.releases); setNext(value.next_offset); } })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : String(err)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, attempt, filterKey, requested]);
  async function loadMore() {
    if (next === null) return;
    setLoadingMore(true);
    try {
      const value = await loadReleases({ ...filters, offset: next });
      setRows(current => [...current, ...value.releases.filter(r => !current.some(item => item.id === r.id))]);
      setNext(value.next_offset);
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); } finally { setLoadingMore(false); }
  }
  async function act(release: ReleaseView, action: JobAction) {
    const job = release.job;
    if (!job) return;
    if (action === "regenerate" && !(await confirm({ title: `Regenerate the release notes for ${releaseName(release)}?`, body: "The notes are written again from the shipped code and filed in Drive. The current Drive file is updated.", confirmLabel: "Regenerate" }))) return;
    setActing(release.id);
    try {
      if (action === "regenerate") await api.regenerateReleaseJob(job.id, {});
      else if (action === "retry") await api.retryReleaseJob(job.id);
      else await api.approveReleaseJob(job.id);
      toast(action === "regenerate" ? "Regenerating the release notes" : action === "retry" ? "Retrying the release notes" : "Publishing to Drive again", { tone: "success" });
      setAttempt(n => n + 1);
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally { setActing(""); }
  }
  const filtered = Boolean(search || status !== "all" || repository || dateFrom || dateTo);
  const selected = requested ? (data?.selected ?? rows.find(r => r.id === requested) ?? null) : null;
  const views: SectionNavGroup[] = [
    { items: RELEASE_VIEWS.map(id => ({ id, label: id === "all" ? "All releases" : releaseStatus[id].label, href: viewHref("/releases", RELEASE_VIEWS, id, "status"), icon: STATUS_ICONS[id] })) },
    // The Codebase page is hidden in marketing-only mode.
    { items: marketingOnly ? [] : [{ id: "codebase", label: "Codebase", href: "/codebase", icon: CodeOutlinedIcon }] },
  ];
  const sortBy = (column: ReleaseSort) => setParams({ sort: column === "date" ? "" : column, order: sort === column ? (order === "asc" ? "" : "asc") : (column === "date" ? "" : "asc") });
  return <SectionLayout label="Releases" groups={views} active={status}><PageBody wide>
    <PageHeader title="Releases" subtitle="One thread from shipped code to buyer-facing content. Release notes are written and filed in Google Drive automatically." />
    {data?.warnings.map(w => <Banner key={w} severity="warning">{w}</Banner>)}
    {error && <Banner severity="error">{error} <Button onClick={() => setAttempt(n => n + 1)}>Retry</Button></Banner>}
    {/* Wraps instead of squeezing: date inputs are wider in some locales (dd-mm-yyyy), so nothing may overlap. */}
    <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1.5, alignItems: "center", mb: 2 }}>
      <TextField size="small" label="Search releases or features" value={query} onChange={e => setQuery(e.target.value)} sx={{ flex: "2 1 260px", minWidth: 0 }} />
      <TextField select size="small" label="Repository" value={repository ? String(repository) : ""} onChange={e => setParams({ repository: e.target.value })} sx={{ flex: "1 1 180px", minWidth: 0 }}>
        <MenuItem value="">All repositories</MenuItem>
        {(data?.repositories || []).map(repo => <MenuItem key={repo.id} value={String(repo.id)}>{repo.name}</MenuItem>)}
      </TextField>
      <TextField size="small" type="date" label="From" value={dateFrom} onChange={e => setParams({ from: e.target.value })} slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: dateTo || undefined } }} sx={{ flex: "1 1 175px", minWidth: 175 }} />
      <TextField size="small" type="date" label="To" value={dateTo} onChange={e => setParams({ to: e.target.value })} slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: dateFrom || undefined } }} sx={{ flex: "1 1 175px", minWidth: 175 }} />
      <Stack direction="row" spacing={1} sx={{ flex: "0 0 auto", ml: "auto" }}>
        {filtered && <Button onClick={() => { setQuery(""); setSearch(""); router.replace(pathname, { scroll: false }); }}>Clear filters</Button>}
        <Button disabled={loading} onClick={() => setAttempt(n => n + 1)}>Refresh</Button>
      </Stack>
    </Box>
    {!data && loading ? <LoadingBlock rows={6} height={52} label="Loading releases" /> : data && <>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }} aria-live="polite">{data.total} release{data.total === 1 ? "" : "s"}{loading ? " · updating…" : ""}</Typography>
      <TableContainer sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.xl, overflowX: "auto", opacity: loading ? 0.72 : 1, transition: "opacity 120ms" }}>
        <Table size="small" sx={{ minWidth: 820 }} aria-label="Releases">
          <TableHead><TableRow>
            {COLUMNS.map(col => <TableCell key={col.label} align={col.align} sortDirection={col.id && sort === col.id ? order : false} sx={{ whiteSpace: "nowrap", fontWeight: font.weight.semibold }}>
              {col.id ? <TableSortLabel active={sort === col.id} direction={sort === col.id ? order : "asc"} onClick={() => sortBy(col.id as ReleaseSort)}>{col.label}</TableSortLabel> : col.label}
            </TableCell>)}
          </TableRow></TableHead>
          <TableBody>
            {rows.map(r => {
              const badge = releaseStatus[r.status] || releaseStatus.detected;
              const stage = r.job?.status.startsWith("error:") ? r.job.status.replace("error:", "").replaceAll("_", " ") : "";
              const open = () => setParams({ release: r.id });
              return <TableRow key={r.id} hover selected={selected?.id === r.id}>
                <TableCell sx={{ minWidth: 220 }}>
                  <Link component="button" type="button" onClick={open} underline="hover" sx={{ fontWeight: font.weight.semibold, color: color.text, textAlign: "left" }}>{releaseName(r)}</Link>
                  <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{r.kind === "branch" ? r.sha.slice(0, 7) : `${r.products.join(" + ") || "Product"} · ${r.commits.length} change${r.commits.length === 1 ? "" : "s"}`}</Typography>
                </TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{r.merged_at ? r.merged_at.slice(0, 10) : "—"}</TableCell>
                <TableCell>{r.repository || "—"}</TableCell>
                <TableCell><StatusChip dot label={badge.label} tone={badge.tone} />{stage && <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25 }}>at {stage}</Typography>}</TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{r.counts.artifacts} file{r.counts.artifacts === 1 ? "" : "s"} · {r.counts.buyer_facing} buyer-facing</TableCell>
                <TableCell align="right"><RowActions release={r} view={open} busy={acting === r.id} act={(release, action) => void act(release, action)} /></TableCell>
              </TableRow>;
            })}
            {!rows.length && <TableRow><TableCell colSpan={COLUMNS.length} sx={{ border: 0 }}>
              <EmptyState compact title={filtered ? "No releases match these filters" : "No releases yet"}>{filtered ? "Change or clear the filters to see more." : "Product changes merged into your default branch appear here, and are released once a day."}</EmptyState>
            </TableCell></TableRow>}
          </TableBody>
        </Table>
      </TableContainer>
      <LoadMore hasMore={next !== null} loading={loadingMore} onClick={() => void loadMore()} label="Older releases" />
      <Box component="details" sx={{ mt: 3, fontSize: font.size.caption, color: color.muted }}><summary>Records without release evidence</summary><Typography variant="body2" sx={{ mt: 1 }}>{data.unlinked.features} Marketing rows · {data.unlinked.comms} release-note drafts · {data.unlinked.artifacts} artifact PDFs. Names alone are not used to attach them to a release.</Typography></Box>
    </>}
    <SideDrawer open={Boolean(requested)} onClose={() => setParams({ release: "" })} width={{ xs: "100%", md: 760 }}>
      <Stack direction="row" justifyContent="flex-end" sx={{ mb: 1 }}><IconButton aria-label="Close release" onClick={() => setParams({ release: "" })}><CloseRoundedIcon /></IconButton></Stack>
      {selected ? <Detail key={selected.id} release={selected} /> : requested && !loading ? <EmptyState>This release is not in the available history.</EmptyState> : <LoadingBlock rows={3} />}
    </SideDrawer>
  </PageBody></SectionLayout>;
}

export default function ReleasesPage() { return <Suspense fallback={<LinearProgress />}><Releases /></Suspense>; }
