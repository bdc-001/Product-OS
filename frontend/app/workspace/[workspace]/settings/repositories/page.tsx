"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import SyncRoundedIcon from "@mui/icons-material/SyncRounded";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import LinearProgress from "@mui/material/LinearProgress";
import ListItemText from "@mui/material/ListItemText";
import Switch from "@mui/material/Switch";
import Menu from "@mui/material/Menu";
import Divider from "@mui/material/Divider";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ProviderMark } from "@/app/workspace/[workspace]/settings/connections/provider-form";
import { RepositoryForm } from "@/app/workspace/[workspace]/settings/repositories/repository-form";
import { AskSetupPanel } from "@/app/workspace/[workspace]/settings/repositories/ask-setup";
import { usePlatform } from "@/app/platform-state";
import { Banner, EmptyState, LoadingBlock, PageBody, PageHeader, PillButton, Segmented, SideDrawer, useConfirm, useToast } from "@/app/ui";
import { ToneChip, absoluteTime, relativeTime, runTone } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { platform, type Branch, type RepositoriesResponse, type Repository } from "@/lib/platform";

const FETCH_TONES: Record<string, { label: string; color: string; fill: string }> = {
  ok: { label: "Fetched", color: color.success, fill: color.successFill },
  never: { label: "Not fetched yet", color: color.muted, fill: color.hoverFill },
  auth_failed: { label: "Credentials rejected", color: color.danger, fill: color.dangerFill },
  remote_blocked: { label: "IP not allowed", color: color.warning, fill: color.warningFill },
  not_found: { label: "Not found", color: color.danger, fill: color.dangerFill },
  unreachable: { label: "Unreachable", color: color.warning, fill: color.warningFill },
  error: { label: "Fetch failed", color: color.danger, fill: color.dangerFill },
  // Fetched, but the product branch could not be checked out (for example, it is not on the remote).
  checkout_failed: { label: "Product branch missing", color: color.danger, fill: color.dangerFill },
};

function fetchTone(repo: Pick<Repository, "last_fetch_status" | "mode">) {
  if (repo.mode === "local") return { label: "Local clone", color: color.text, fill: color.hoverFill };
  return FETCH_TONES[repo.last_fetch_status] || FETCH_TONES.error;
}

function Fact({ label, value, mono }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography sx={{ fontSize: font.size.micro, fontWeight: font.weight.semibold, letterSpacing: "0.04em", textTransform: "uppercase", color: color.muted }}>{label}</Typography>
      <Typography sx={{ mt: 0.25, fontSize: font.size.body, fontWeight: font.weight.medium, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", fontFamily: mono ? "ui-monospace, SFMono-Regular, Menlo, monospace" : undefined }}>{value || "—"}</Typography>
    </Box>
  );
}

type Tab = "branches" | "ask" | "settings";

function RepoCard({ repo, canEdit, onOpen, onChanged }: { repo: Repository; canEdit: boolean; onOpen: (tab: Tab) => void; onChanged: () => void }) {
  const confirm = useConfirm();
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState<{ ok: boolean; message: string } | null>(null);
  const syncing = repo.sync_run && (repo.sync_run.status === "queued" || repo.sync_run.status === "running");
  const tone = fetchTone(repo);

  const toast = useToast();
  async function act(kind: "sync" | "test" | "track" | "untrack" | "remove") {
    setMenu(null);
    setBusy(kind);
    setNote(null);
    try {
      if (kind === "sync") await platform.syncRepository(repo.id);
      if (kind === "test") {
        const result = await platform.testRepository(repo.id);
        setNote({ ok: result.ok, message: result.message });
      }
      if (kind === "track" || kind === "untrack") await platform.editRepository(repo.id, { tracked: kind === "track" });
      if (kind === "remove") {
        if (!(await confirm({ title: `Remove ${repo.name}?`, body: "The server mirror and checkouts are deleted. Pipelines that need a repository pause until you add one.", confirmLabel: "Remove repository", destructive: true }))) return;
        await platform.removeRepository(repo.id);
      }
      if (kind !== "test") toast(kind === "sync" ? `Syncing ${repo.name}` : kind === "remove" ? `${repo.name} removed` : kind === "track" ? `${repo.name} is tracked` : `${repo.name} is no longer tracked`, { tone: "success" });
      onChanged();
    } catch (err) {
      setNote({ ok: false, message: err instanceof Error ? err.message : String(err) });
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy("");
    }
  }

  return (
    <Box sx={{ position: "relative", borderRadius: radii.xl, border: `1px solid ${repo.last_fetch_status !== "ok" && repo.last_fetch_status !== "never" && repo.mode !== "local" ? color.dangerLine : color.hairline}`, bgcolor: color.raised, overflow: "hidden" }}>
      {syncing ? <LinearProgress aria-label="Syncing" sx={{ position: "absolute", top: 0, left: 0, right: 0, height: 2 }} /> : null}
      <Box sx={{ p: 2.25, display: "grid", gap: 2 }}>
        <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5 }}>
          <ProviderMark id={repo.provider} name={repo.provider} size={40} />
          <Box sx={{ minWidth: 0, flex: 1 }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
              <Typography sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, letterSpacing: "-0.01em" }}>{repo.name}</Typography>
              <ToneChip tone={repo.tracked ? { label: "Tracked", color: color.success, fill: color.successFill } : { label: "Not tracked", color: color.muted, fill: color.hoverFill }} size="sm" />
            </Box>
            <Typography sx={{ fontSize: font.size.caption, color: color.muted, fontFamily: font.family.mono, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{repo.mode === "local" ? repo.local_path : repo.remote_url}</Typography>
          </Box>
          <Box sx={{ display: "flex", gap: 0.5, alignItems: "center" }}>
            <Tooltip title={repo.tracked
              ? "On: the sync fetches and indexes it, makes its daily release, finds its features and syncs its Google Sheet tab (Settings → Pipelines → Sync). Turn off to pause all of that; nothing is deleted."
              : "Off: nothing runs on it. Turn on to include it in the sync: code, daily releases, feature discovery and its own Google Sheet tab. Discovery starts from the newest commit, not the whole history."}>
              <span>
                <Switch checked={repo.tracked} disabled={!canEdit || Boolean(busy)} onChange={(event) => act(event.target.checked ? "track" : "untrack")}
                  slotProps={{ input: { "aria-label": `Track ${repo.name}` } }} />
              </span>
            </Tooltip>
            {canEdit ? <Tooltip title={syncing ? `Sync ${runTone(repo.sync_run?.status || "running").label.toLowerCase()}` : "Fetch and update now"}>
              <span>
                <IconButton size="small" onClick={() => act("sync")} disabled={Boolean(syncing) || Boolean(busy)} aria-label={`Sync ${repo.name}`} sx={{ border: `1px solid ${color.hairline}` }}>
                  <SyncRoundedIcon fontSize="small" className={syncing ? "sync-spinning" : undefined} />
                </IconButton>
              </span>
            </Tooltip> : null}
            <IconButton size="small" onClick={(event) => setMenu(event.currentTarget)} aria-label={`More actions for ${repo.name}`} sx={{ border: `1px solid ${color.hairline}` }}>
              <MoreHorizRoundedIcon fontSize="small" />
            </IconButton>
            <Menu anchorEl={menu} open={Boolean(menu)} onClose={() => setMenu(null)} slotProps={{ paper: { sx: { borderRadius: radii.lg, minWidth: 200 } } }}>
              <MenuItem onClick={() => { setMenu(null); onOpen("branches"); }}>Browse branches</MenuItem>
              <MenuItem onClick={() => { setMenu(null); onOpen("ask"); }}>Codebase questions</MenuItem>
              {canEdit ? <MenuItem onClick={() => { setMenu(null); onOpen("settings"); }}>Edit settings</MenuItem> : null}
              {canEdit ? <MenuItem onClick={() => act("test")}>Test access</MenuItem> : null}
              {canEdit ? <Divider sx={{ my: 0.5 }} /> : null}
              {canEdit ? <MenuItem onClick={() => act("remove")} sx={{ color: color.danger }}>Remove repository…</MenuItem> : null}
            </Menu>
          </Box>
        </Box>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr 1fr", md: "repeat(4, minmax(0,1fr))" } }}>
          <Fact label="Product branch" value={repo.product_branch} mono />
          <Fact label="Releases" value={repo.release_pattern} mono />
          <Fact label="Branches" value={repo.branch_count ? repo.branch_count.toLocaleString() : "—"} />
          <Fact label="Indexed" value={repo.indexed_branches.length ? repo.indexed_branches.slice(0, 2).join(", ") : "Not yet"} />
        </Box>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, flexWrap: "wrap" }}>
          <ToneChip tone={syncing ? runTone(repo.sync_run?.status || "running", "product") : tone} size="sm" />
          {repo.last_fetch_at ? (
            <Tooltip title={absoluteTime(repo.last_fetch_at)}>
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Last fetch {relativeTime(repo.last_fetch_at)}</Typography>
            </Tooltip>
          ) : null}
          {repo.path_scopes.length ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Scoped to {repo.path_scopes.join(", ")}</Typography> : null}
          {repo.mainline_path_scopes?.length ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Released on merge to {repo.default_branch || "the default branch"}: {repo.mainline_path_scopes.join(", ")} · daily release notes</Typography> : null}
          <PillButton variant="text" size="small" onClick={() => onOpen("ask")} sx={{ ml: "auto", fontSize: font.size.caption }}>
            Codebase questions
          </PillButton>
          <PillButton variant="text" size="small" onClick={() => onOpen("branches")} sx={{ fontSize: font.size.caption }}>
            Branches
          </PillButton>
        </Box>
        {repo.last_fetch_error && repo.last_fetch_status !== "ok" ? <Banner severity={repo.last_fetch_status === "remote_blocked" ? "warning" : "error"}>{repo.last_fetch_error}</Banner> : null}
        {note ? <Banner severity={note.ok ? "success" : "error"}>{note.message}</Banner> : null}
      </Box>
    </Box>
  );
}

function BranchList({ repo }: { repo: Repository }) {
  const [rows, setRows] = useState<Branch[] | null>(null);
  const [meta, setMeta] = useState<{ last_fetch_at: string | null; last_fetch_status: string; last_fetch_error: string } | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(
    async (refresh = false) => {
      setBusy(true);
      setError("");
      try {
        const data = await platform.branches(repo.id, { refresh });
        setRows(data.branches);
        setMeta(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setBusy(false);
      }
    },
    [repo.id],
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (rows || [])
      .filter((b) => (filter === "release" ? b.is_release : filter === "open" ? !b.merged : filter === "indexed" ? b.indexed : true))
      .filter((b) => !needle || b.name.toLowerCase().includes(needle) || (b.message || "").toLowerCase().includes(needle));
  }, [rows, query, filter]);

  return (
    <Box sx={{ display: "grid", gap: 1.5 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
        <TextField
          size="small"
          fullWidth
          placeholder="Filter branches"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Filter branches" } }}
        />
        <Tooltip title="Fetch from the remote and refresh the list">
          <span>
            <PillButton variant="gray" size="small" onClick={() => load(true)} disabled={busy} startIcon={<SyncRoundedIcon className={busy ? "sync-spinning" : undefined} />}>
              Fetch
            </PillButton>
          </span>
        </Tooltip>
      </Box>
      <Segmented
        value={filter}
        onChange={setFilter}
        options={[
          { id: "all", label: `All${rows ? ` · ${rows.length}` : ""}` },
          { id: "release", label: "Releases" },
          { id: "open", label: "Unmerged" },
          { id: "indexed", label: "Indexed" },
        ]}
      />
      {meta ? (
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
          {meta.last_fetch_at ? `Fetched ${relativeTime(meta.last_fetch_at)}` : "Never fetched"}
          {meta.last_fetch_status !== "ok" && meta.last_fetch_status !== "never" ? ` · ${FETCH_TONES[meta.last_fetch_status]?.label || meta.last_fetch_status}` : ""}
        </Typography>
      ) : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      {meta?.last_fetch_error && meta.last_fetch_status !== "ok" ? <Banner severity="warning">{meta.last_fetch_error}</Banner> : null}
      {rows === null ? (
        <LoadingBlock rows={6} height={44} label="Loading branches" />
      ) : visible.length ? (
        <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
          {visible.slice(0, 200).map((branch, index) => (
            <Box key={branch.name} sx={{ display: "flex", alignItems: "center", gap: 1.25, px: 1.5, py: 1, borderTop: index ? `1px solid ${color.hairline}` : "none" }}>
              <ListItemText
                primary={
                  <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
                    <Box component="span" sx={{ fontFamily: font.family.mono, fontSize: font.size.caption, fontWeight: font.weight.medium }}>{branch.name}</Box>
                    {branch.is_product ? <Chip size="small" label="product" sx={{ height: 18, fontSize: font.size.micro, borderRadius: radii.sm, bgcolor: color.successFill, color: color.success }} /> : null}
                    {branch.is_default && !branch.is_product ? <Chip size="small" label="default" sx={{ height: 18, fontSize: font.size.micro, borderRadius: radii.sm }} /> : null}
                    {branch.is_release ? <Chip size="small" label="release" sx={{ height: 18, fontSize: font.size.micro, borderRadius: radii.sm, bgcolor: color.warningFill, color: color.warning }} /> : null}
                    {branch.indexed ? <Chip size="small" label="indexed" variant="outlined" sx={{ height: 18, fontSize: font.size.micro, borderRadius: radii.sm }} /> : null}
                  </Box>
                }
                secondary={branch.message ? `${branch.message.split("\n")[0]}` : undefined}
                slotProps={{ secondary: { sx: { fontSize: font.size.label, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" } } }}
                sx={{ minWidth: 0, m: 0 }}
              />
              <Box sx={{ textAlign: "right", flexShrink: 0 }}>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{relativeTime(branch.committed_at)}</Typography>
                <Typography sx={{ fontSize: font.size.micro, color: branch.merged ? color.success : color.muted }}>{branch.merged ? "merged" : branch.sha.slice(0, 7)}</Typography>
              </Box>
            </Box>
          ))}
        </Box>
      ) : (
        <EmptyState>{rows.length ? "No branches match." : "No branches cached yet. Fetch to load them."}</EmptyState>
      )}
    </Box>
  );
}

export default function RepositoriesPage() {
  const { reloadPipelines } = usePlatform();
  const [data, setData] = useState<RepositoriesResponse | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<{ id: number; tab: Tab } | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await platform.repositories());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const syncing = (data?.repositories || []).some((r) => r.sync_run && (r.sync_run.status === "queued" || r.sync_run.status === "running"));
  useEffect(() => {
    if (!syncing) return;
    const timer = window.setInterval(() => void load(), 4000);
    return () => window.clearInterval(timer);
  }, [syncing, load]);

  const selected = data?.repositories.find((r) => r.id === open?.id) || null;
  const changed = () => {
    void load();
    void reloadPipelines();
  };

  return (
    <PageBody>
      <Box sx={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 2, flexWrap: "wrap" }}>
        <PageHeader title="Repositories" subtitle="Each repository is mirrored on the server and checked out at its product branch. Codebase questions, release detection and feature discovery read from here." />
        {data?.can_edit ? (
          <PillButton startIcon={<AddRoundedIcon />} onClick={() => setAdding(true)}>
            Add repository
          </PillButton>
        ) : null}
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!data ? (
        <LoadingBlock rows={2} height={180} label="Loading repositories" />
      ) : data.repositories.length ? (
        <Box sx={{ display: "grid", gap: 2 }}>
          {data.repositories.map((repo) => (
            <RepoCard key={repo.id} repo={repo} canEdit={data.can_edit} onOpen={(tab) => setOpen({ id: repo.id, tab })} onChanged={changed} />
          ))}
        </Box>
      ) : (
        <Box sx={{ p: { xs: 3, md: 5 }, borderRadius: radii.xl, border: `1px dashed ${color.hairline}`, textAlign: "center", bgcolor: color.hoverFill }}>
          <Typography sx={{ fontSize: font.size.heading, fontWeight: font.weight.semibold }}>Connect your first repository</Typography>
          <Typography sx={{ mt: 1, mb: 2.5, fontSize: font.size.body, color: color.muted, maxWidth: 520, mx: "auto" }}>
            Add a GitHub, GitLab or Bitbucket remote. The server keeps a read-only mirror, tracks branches and detects releases from the pattern you set.
          </Typography>
          {data.can_edit ? (
            <PillButton startIcon={<AddRoundedIcon />} onClick={() => setAdding(true)}>
              Add repository
            </PillButton>
          ) : (
            <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Ask a workspace admin to add one.</Typography>
          )}
        </Box>
      )}

      <SideDrawer open={adding} onClose={() => setAdding(false)} width={{ xs: "100%", sm: 560 }}>
        <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", mb: 2.5 }}>
          <Typography component="h2" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold }}>
            Add a repository
          </Typography>
          <IconButton onClick={() => setAdding(false)} aria-label="Close" size="small">
            <CloseRoundedIcon fontSize="small" />
          </IconButton>
        </Box>
        {data ? (
          <RepositoryForm
            options={data}
            onCancel={() => setAdding(false)}
            onSaved={() => {
              setAdding(false);
              changed();
            }}
          />
        ) : null}
      </SideDrawer>

      <SideDrawer open={Boolean(selected)} onClose={() => setOpen(null)} width={{ xs: "100%", sm: 600 }}>
        {selected && data && open ? (
          <Box sx={{ display: "grid", gap: 2 }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
              <ProviderMark id={selected.provider} name={selected.provider} size={36} />
              <Typography component="h2" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold, flex: 1, minWidth: 0 }}>
                {selected.name}
              </Typography>
              <IconButton onClick={() => setOpen(null)} aria-label="Close" size="small">
                <CloseRoundedIcon fontSize="small" />
              </IconButton>
            </Box>
            <Segmented
              value={open.tab}
              onChange={(tab) => setOpen({ id: selected.id, tab: tab as Tab })}
              options={[
                { id: "branches", label: "Branches" },
                { id: "ask", label: "Codebase questions" },
                ...(data.can_edit ? [{ id: "settings", label: "Settings" }] : []),
              ]}
            />
            {open.tab === "ask" ? (
              <AskSetupPanel key={selected.id} repositoryId={selected.id} canEdit={data.can_edit} />
            ) : open.tab === "settings" && data.can_edit ? (
              <RepositoryForm
                key={selected.id}
                options={data}
                repo={selected}
                onSaved={() => {
                  setOpen({ id: selected.id, tab: "branches" });
                  changed();
                }}
              />
            ) : (
              <BranchList key={selected.id} repo={selected} />
            )}
          </Box>
        ) : null}
      </SideDrawer>
    </PageBody>
  );
}
