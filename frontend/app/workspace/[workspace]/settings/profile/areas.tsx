"use client";

/**
 * Settings → Product profile → Product areas (AC-4640): the Launches table's areas, in tie-break order. Admins
 * edit, reorder and regenerate them from the code; Miscellaneous is always last. A rename keeps the area's
 * launches; adding, removing, reordering or redefining an area makes the agent sort the launches again.
 */
import AddIcon from "@mui/icons-material/Add";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlineRounded";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { SaveFooter, SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { AI_NOT_CONFIGURED } from "@/lib/http";
import { launchAreasApi, type LaunchArea, type LaunchAreas } from "@/lib/launch-areas";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));
const SOURCE: Record<LaunchAreas["source"], string> = {
  "": "",
  seed: "Set up for your workspace.",
  generated: "Generated from your code. Edit them freely.",
  person: "Edited by your team.",
};

type Row = LaunchArea & { key: number };
let nextKey = 1;
const toRows = (areas: LaunchArea[]): Row[] => areas.map((a) => ({ ...a, key: nextKey++ }));
const plain = (rows: Row[]) => JSON.stringify(rows.map(({ key: _key, ...a }) => ({ ...a, name: a.name.trim(), covers: a.covers.trim() })));

export function ProductAreasCard() {
  const toast = useToast();
  const confirm = useConfirm();
  const [saved, setSaved] = useState<LaunchAreas | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [base, setBase] = useState<Row[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);

  const apply = (next: LaunchAreas) => {
    const fresh = toRows(next.areas);
    setSaved(next);
    setRows(fresh);
    setBase(fresh);
  };
  useEffect(() => {
    launchAreasApi.get().then(apply).catch((err) => setError(message(err)));
  }, []);

  if (error) return <SettingsCard title="Product areas"><Banner severity="error">{error}</Banner></SettingsCard>;
  if (!saved) return <SettingsCard title="Product areas"><LoadingBlock rows={3} height={56} /></SettingsCard>;

  const canEdit = saved.can_edit;
  const dirty = plain(rows) !== plain(base);
  const running = Boolean(saved.active_run);
  const set = (next: Row[]) => {
    setStatus(null);
    setRows(next);
  };
  const edit = (key: number, patch: Partial<Row>) => set(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const move = (index: number, by: number) => {
    const next = [...rows];
    const [row] = next.splice(index, 1);
    next.splice(index + by, 0, row);
    set(next);
  };

  async function save() {
    setBusy(true);
    setStatus(null);
    try {
      apply(await launchAreasApi.save(rows.map(({ key: _key, ...a }) => a)));
      setStatus({ tone: "success", message: "Saved. Launches are sorted into the new areas in the next few minutes." });
      toast("Product areas saved", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function regenerate() {
    const ok = await confirm({
      title: "Generate the product areas again?",
      body: "The AI reads your code and launches and writes a new list. It replaces the areas below, and every launch is sorted again. Launches your team sorted by hand keep their area.",
      confirmLabel: "Generate again",
    });
    if (!ok) return;
    setBusy(true);
    try {
      apply(await launchAreasApi.regenerate());
      toast("Generating product areas. This takes a few minutes.", { tone: "success" });
    } catch (err) {
      // Without AI models the app shows its own setup prompt.
      if ((err as { code?: string }).code !== AI_NOT_CONFIGURED) toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SettingsCard
      title="Product areas"
      description="The areas of the Launches table. Each launch goes into one area: when it fits several, the first in this order wins."
      footer={canEdit ? <SaveFooter canEdit={canEdit} dirty={dirty} busy={busy} status={status} onSave={() => void save()} onReset={() => { setRows(base); setStatus(null); }} /> : undefined}
    >
      {running ? <Banner severity="info">Launch text is being written now. New areas apply when that run ends.</Banner> : null}
      {saved.source ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{SOURCE[saved.source]}</Typography> : null}
      {rows.length === 0 ? (
        <Typography sx={{ fontSize: font.size.body, color: color.muted }}>
          No product areas yet. The AI generates them from your code when it first writes launch text, or add your own.
        </Typography>
      ) : null}
      <Box sx={{ display: "grid", border: rows.length ? `1px solid ${color.hairline}` : 0, borderRadius: radii.lg, overflow: "hidden" }}>
        {rows.map((row, index) => (
          <Box key={row.key} sx={{ display: "grid", gap: 1.25, px: 1.5, py: 1.5, borderTop: index ? `1px solid ${color.hairline}` : 0 }}>
            <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
              <Typography sx={{ width: 22, flexShrink: 0, fontSize: font.size.label, color: color.muted, textAlign: "right" }}>{index + 1}</Typography>
              <TextField size="small" label="Area" value={row.name} onChange={(e) => edit(row.key, { name: e.target.value })} disabled={!canEdit} sx={{ flex: 1, minWidth: 0 }} slotProps={{ htmlInput: { maxLength: 40 } }} />
              {canEdit ? (
                <Box sx={{ display: "flex", flexShrink: 0 }}>
                  <Tooltip title="Move up"><span><IconButton size="small" aria-label={`Move ${row.name || "area"} up`} disabled={index === 0} onClick={() => move(index, -1)}><ArrowUpwardIcon fontSize="small" /></IconButton></span></Tooltip>
                  <Tooltip title="Move down"><span><IconButton size="small" aria-label={`Move ${row.name || "area"} down`} disabled={index === rows.length - 1} onClick={() => move(index, 1)}><ArrowDownwardIcon fontSize="small" /></IconButton></span></Tooltip>
                  <Tooltip title="Remove"><IconButton size="small" aria-label={`Remove ${row.name || "area"}`} onClick={() => set(rows.filter((r) => r.key !== row.key))}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip>
                </Box>
              ) : null}
            </Box>
            <TextField size="small" multiline minRows={1} label="What it covers" value={row.covers} onChange={(e) => edit(row.key, { covers: e.target.value })} disabled={!canEdit} sx={{ ml: { xs: 0, sm: "30px" } }} slotProps={{ htmlInput: { maxLength: 400 } }} />
          </Box>
        ))}
        {rows.length ? (
          <Box sx={{ display: "flex", gap: 1, alignItems: "baseline", px: 1.5, py: 1.25, borderTop: `1px solid ${color.hairline}`, bgcolor: color.wash }}>
            <Typography sx={{ width: 22, flexShrink: 0, fontSize: font.size.label, color: color.muted, textAlign: "right" }}>{rows.length + 1}</Typography>
            <Typography sx={{ fontSize: font.size.body, color: color.text }}>
              {saved.fallback} <Box component="span" sx={{ color: color.muted, fontSize: font.size.label }}>· always last, for launches that fit no area</Box>
            </Typography>
          </Box>
        ) : null}
      </Box>
      {canEdit ? (
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
          <PillButton size="small" variant="gray" startIcon={<AddIcon />} disabled={rows.length >= saved.limits.max} onClick={() => set([...rows, { key: nextKey++, name: "", covers: "" }])}>
            Add area
          </PillButton>
          <PillButton size="small" variant="text" startIcon={<AutoAwesomeOutlinedIcon />} disabled={busy || running || dirty} onClick={() => void regenerate()}>
            Generate again from code
          </PillButton>
        </Box>
      ) : (
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Only people who manage Launches change the product areas.</Typography>
      )}
    </SettingsCard>
  );
}
