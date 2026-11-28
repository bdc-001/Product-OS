"use client";

import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, RemoveButton, StatusChip, useConfirm, useToast } from "@/app/ui";
import { color, font } from "@/app/ui/tokens";
import { KNOWLEDGE_CATEGORIES, salesApi, workspaceTime, type KnowledgeView } from "@/lib/sales";

const ACTIVE = new Set(["queued", "running"]);
const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Settings → Sales → Product knowledge: the Drive folders and files plans read product facts from. */
export function KnowledgeCard({ isAdmin }: { isAdmin: boolean }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [view, setView] = useState<KnowledgeView | null>(null);
  const [link, setLink] = useState("");
  const [category, setCategory] = useState("product_features");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const wasRunning = useRef(false);
  const load = useCallback(async () => {
    try {
      setView(await salesApi.knowledge());
    } catch (err) {
      setError(message(err));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const running = Boolean(view?.run && ACTIVE.has(view.run.status));
  useEffect(() => {
    if (!running) {
      wasRunning.current = false;
      return;
    }
    wasRunning.current = true;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [running, load]);

  async function add() {
    setBusy(true);
    setError("");
    try {
      await salesApi.addKnowledgeRoot(link.trim(), category);
      setLink("");
      await load();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  async function refresh() {
    try {
      await salesApi.refreshKnowledge();
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }
  async function remove(id: number, name: string) {
    if (!(await confirm({ title: `Stop reading “${name}”?`, body: "Its passages leave the index; plans no longer use them. Nothing changes in Drive.", confirmLabel: "Remove", destructive: true }))) return;
    try {
      await salesApi.removeKnowledgeRoot(id);
      await load();
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }

  if (!view) return <SettingsCard title="Product knowledge">{error ? <Banner severity="error">{error}</Banner> : <LoadingBlock rows={1} />}</SettingsCard>;
  const total = Object.entries(view.counts).filter(([k]) => k !== "removed").reduce((n, [, v]) => n + v, 0);
  return (
    <SettingsCard title="Product knowledge"
      description="Google Drive folders and files plans read product facts from (features, release notes, customer stories). Read only, with the workspace's Google service account; refreshed when an admin asks.">
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!view.configured ? <Banner severity="info">Connect Google first (Settings → Connections → Google).</Banner> : null}
      {view.service_account ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Share each folder with {view.service_account} (Viewer). Drive files that these files link to are read too, when they are shared with it.</Typography> : null}
      {isAdmin ? (
        <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "3fr 2fr auto" }, alignItems: "center" }}>
          <TextField size="small" label="Drive folder or file link" value={link} onChange={(e) => setLink(e.target.value)} />
          <TextField select size="small" label="What it holds" value={category} onChange={(e) => setCategory(e.target.value)}>
            {Object.entries(KNOWLEDGE_CATEGORIES).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <PillButton size="small" disabled={busy || link.trim().length < 10} onClick={() => void add()}>Add</PillButton>
        </Box>
      ) : null}
      <Box sx={{ display: "grid", gap: 1 }}>
        {view.roots.map((r) => (
          <Box key={r.id} sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", py: 0.75, borderBottom: `1px solid ${color.hairline}` }}>
            <Box sx={{ flex: "1 1 240px", minWidth: 0 }}>
              <Typography sx={{ fontSize: font.size.body, overflowWrap: "anywhere" }}>{r.name}</Typography>
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                {KNOWLEDGE_CATEGORIES[r.category] || r.category} · {r.files.indexed || 0} read{r.files.failed ? ` · ${r.files.failed} failed` : ""}{r.files.unsupported ? ` · ${r.files.unsupported} unsupported` : ""}
                {r.last_crawl_at ? ` · refreshed ${workspaceTime(r.last_crawl_at)}` : " · not read yet"}
              </Typography>
              {r.error ? <Typography sx={{ fontSize: font.size.label, color: color.danger }}>{r.error}</Typography> : null}
            </Box>
            <StatusChip label={r.status === "ok" ? "OK" : r.status === "failed" ? "Problems" : "New"} tone={r.status === "ok" ? "success" : r.status === "failed" ? "warning" : "default"} />
            {isAdmin ? <RemoveButton title={`Remove ${r.name}`} onClick={() => void remove(r.id, r.name)} /> : null}
          </Box>
        ))}
      </Box>
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
        {isAdmin && view.roots.length ? <PillButton size="small" variant="gray" disabled={running} onClick={() => void refresh()}>{running ? "Reading Drive…" : "Refresh product sources"}</PillButton> : null}
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
          {total} file{total === 1 ? "" : "s"} known{view.last_refresh ? ` · last refresh ${workspaceTime(view.last_refresh)}` : ""}{view.stale ? " · over 30 days old" : ""}
        </Typography>
      </Box>
      {view.run?.status === "failed" && !running ? <Banner severity="error">The last refresh stopped: {view.run.error || "unknown error"}</Banner> : null}
      {view.problems.length ? (
        <Box>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold }}>Files not read</Typography>
          {view.problems.slice(0, 10).map((p) => (
            <Typography key={p.id} sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
              {p.url && /^https:\/\//.test(p.url) ? <Link href={p.url} target="_blank" rel="noopener noreferrer">{p.name}</Link> : p.name}{p.folder_path ? ` (${p.folder_path})` : ""}: {p.error}
            </Typography>
          ))}
        </Box>
      ) : null}
    </SettingsCard>
  );
}
