"use client";
import { useState } from "react";
import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import TextField from "@mui/material/TextField";
import Link from "@mui/material/Link";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import GroupsOutlinedIcon from "@mui/icons-material/GroupsOutlined";
import { api, type Competitor } from "@/lib/api";
import { AppDialog, Banner, EmptyState, PillButton, StatusChip, useConfirm, useToast } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, typography } from "@/app/ui/tokens";

type Draft = { name: string; aliases: string; website: string; blog_url: string; changelog_url: string; pricing_url: string; notes: string };
const EMPTY: Draft = { name: "", aliases: "", website: "", blog_url: "", changelog_url: "", pricing_url: "", notes: "" };
const toDraft = (c: Competitor): Draft => ({ name: c.name, aliases: (c.aliases || []).join(", "), website: c.website || "", blog_url: c.blog_url || "", changelog_url: c.changelog_url || "", pricing_url: c.pricing_url || "", notes: c.notes || "" });
const utc = (v?: string | null) => (v ? (/[Zz]|[+-]\d{2}:\d{2}$/.test(v) ? v : `${v}Z`) : "");
const host = (url?: string) => { try { return url ? new URL(url).hostname.replace(/^www\./, "") : ""; } catch { return url || ""; } };

/** Market watch → Competitors: the team's own list. News is collected for each active competitor. */
export default function CompetitorsPanel({ rivals, canManage, reload }: { rivals: Competitor[]; canManage: boolean; reload: () => Promise<unknown> }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [editing, setEditing] = useState<Competitor | "new" | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [menu, setMenu] = useState<{ anchor: HTMLElement; row: Competitor } | null>(null);
  const active = rivals.filter((r) => r.active !== false);
  const paused = rivals.filter((r) => r.active === false);

  function open(row: Competitor | "new") { setEditing(row); setDraft(row === "new" ? EMPTY : toDraft(row)); setError(""); }
  async function save() {
    setSaving(true); setError("");
    try {
      const body = { ...draft, name: draft.name.trim(), aliases: draft.aliases.split(",").map((a) => a.trim()).filter(Boolean) };
      await api.saveCompetitor(body, editing && editing !== "new" ? editing.id : undefined);
      await reload();
      toast(editing === "new" ? `${body.name} added. News will be collected on the next check.` : `${body.name} saved.`);
      setEditing(null);
    } catch (e) { setError(String(e instanceof Error ? e.message : e)); }
    finally { setSaving(false); }
  }
  async function setActive(row: Competitor, on: boolean) {
    setMenu(null);
    if (!on && !(await confirm({ title: `Stop watching ${row.name}?`, body: "Its news leaves the feed and no new items are collected. Saved items are kept; you can resume it any time.", confirmLabel: "Stop watching" }))) return;
    try { await api.saveCompetitor({ name: row.name, active: on }, row.id); await reload(); toast(on ? `Watching ${row.name} again.` : `${row.name} paused.`); }
    catch (e) { toast(String(e), { tone: "error" }); }
  }

  const table = (rows: Competitor[], label: string) => (
    <Paper variant="outlined" sx={{ borderRadius: radii.lg, overflow: "hidden", mb: 3 }}>
      <Box sx={{ px: 2.5, py: 1.5, borderBottom: `1px solid ${color.hairline}`, bgcolor: color.nav }}>
        <Typography sx={{ ...typography.overline, color: color.muted }}>{label} · {rows.length}</Typography>
      </Box>
      {rows.map((r, i) => {
        const sources = [r.website && "Website", r.blog_url && "Blog", r.changelog_url && "Changelog", r.pricing_url && "Pricing"].filter(Boolean) as string[];
        return (
          <Box key={r.id} sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0,1fr) auto", md: "minmax(0,1.3fr) minmax(0,1.4fr) 150px auto" }, gap: 2, alignItems: "center", px: 2.5, py: 1.75, borderTop: i ? `1px solid ${color.hairline}` : 0 }}>
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ ...typography.subheading, overflowWrap: "anywhere" }}>{r.name}</Typography>
              <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{[host(r.website), (r.aliases || []).length ? `also "${(r.aliases || []).join('", "')}"` : ""].filter(Boolean).join(" · ") || "No website"}</Typography>
            </Box>
            <Box sx={{ display: { xs: "none", md: "flex" }, gap: 0.75, flexWrap: "wrap" }}>
              <StatusChip label="News search" tone="brand" />
              {sources.map((s) => <StatusChip key={s} label={s} />)}
            </Box>
            <Typography sx={{ display: { xs: "none", md: "block" }, fontSize: font.size.label, color: color.muted }}>{r.last_fetched_at ? `Checked ${relativeTime(utc(r.last_fetched_at))}` : "Not checked yet"}</Typography>
            <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 0.5 }}>
              {canManage ? <>
                {r.active === false ? <PillButton size="small" variant="gray" onClick={() => setActive(r, true)}>Resume</PillButton> : <PillButton size="small" variant="gray" onClick={() => open(r)}>Edit</PillButton>}
                <IconButton size="small" aria-label={`More actions for ${r.name}`} onClick={(e) => setMenu({ anchor: e.currentTarget, row: r })}><MoreHorizRoundedIcon fontSize="small" /></IconButton>
              </> : null}
            </Box>
          </Box>
        );
      })}
    </Paper>
  );

  const field = (key: keyof Draft, label: string, help = "", placeholder = "") => (
    <TextField label={label} size="small" fullWidth value={draft[key]} placeholder={placeholder} helperText={help || undefined} required={key === "name"}
      onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))} multiline={key === "notes"} minRows={key === "notes" ? 2 : undefined} />
  );

  return (
    <Box>
      {canManage ? <Box sx={{ display: "flex", justifyContent: "flex-end", mb: 2 }}><PillButton startIcon={<AddRoundedIcon />} onClick={() => open("new")}>Add competitor</PillButton></Box> : null}
      {!rivals.length ? (
        <EmptyState icon={GroupsOutlinedIcon} title="No competitors yet" action={canManage ? <PillButton size="small" onClick={() => open("new")}>Add competitor</PillButton> : undefined}>
          Add the companies you compete with. Market watch searches the news for each one and reads their blog, changelog and pricing page.
        </EmptyState>
      ) : <>
        {active.length ? table(active, "Watching") : null}
        {paused.length ? table(paused, "Paused") : null}
      </>}
      <Menu anchorEl={menu?.anchor} open={Boolean(menu)} onClose={() => setMenu(null)}>
        {menu?.row.active !== false ? <MenuItem onClick={() => { const r = menu!.row; setMenu(null); open(r); }}>Edit</MenuItem> : null}
        {menu?.row.website ? <MenuItem component={Link} href={menu.row.website} target="_blank" rel="noopener noreferrer" onClick={() => setMenu(null)}>Open website</MenuItem> : null}
        {menu ? (menu.row.active === false ? <MenuItem onClick={() => setActive(menu.row, true)}>Resume watching</MenuItem> : <MenuItem onClick={() => setActive(menu.row, false)} sx={{ color: color.danger }}>Stop watching</MenuItem>) : null}
      </Menu>
      <AppDialog open={Boolean(editing)} onClose={() => !saving && setEditing(null)} title={editing === "new" ? "Add competitor" : "Edit competitor"} titleId="competitor-dialog"
        actions={<>
          <PillButton variant="text" disabled={saving} onClick={() => setEditing(null)}>Cancel</PillButton>
          <PillButton disabled={saving || !draft.name.trim()} onClick={save}>{saving ? "Saving…" : editing === "new" ? "Add competitor" : "Save"}</PillButton>
        </>}>
        <Box sx={{ display: "grid", gap: 2, pt: 1 }}>
          {error ? <Banner severity="error">{error}</Banner> : null}
          {field("name", "Company name", "News is searched for this exact name.", "e.g. Acme AI")}
          {field("aliases", "Other names", "Comma-separated, e.g. Acme, acme.ai. One-word names are only used together with the full name.")}
          {field("website", "Website", "", "https://")}
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, gap: 2 }}>
            {field("blog_url", "Blog or RSS feed", "", "https://")}
            {field("changelog_url", "Changelog", "", "https://")}
          </Box>
          {field("pricing_url", "Pricing page", "We note when the page changes.", "https://")}
          {field("notes", "Notes for the team", "")}
        </Box>
      </AppDialog>
    </Box>
  );
}
