"use client";

import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AppDialog, Banner, EmptyState, PillButton } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { useWsHref } from "@/lib/paths";
import {
  DuplicateDealError, PULL_CLOSE, PULL_DAYS, PULL_SORTS, formatAmount, formatDay, workspaceDay, salesApi, todayInWorkspace,
  type DealDetail, type DealMatch, type HubspotPreview, type HubspotPreviewRow, type NewDeal, type PullClose, type PullSort, type SalesOverview,
} from "@/lib/sales";
import { workspaceLocale } from "@/lib/workspace-time";
import { message } from "./shared";

const blank = { company: "", name: "", use_case: "", owner_name: "", stage: "", contact_name: "", contact_email: "" };

/** Add opportunity: company and use case are required; a possible duplicate asks before creating a second one. */
export function AddDealDialog({ open, onClose, stages, owners, defaultOwner, onCreated }: {
  open: boolean;
  onClose: () => void;
  stages: string[];
  owners: string[];
  defaultOwner?: string;
  onCreated: (deal: DealDetail) => void;
}) {
  const toHref = useWsHref();
  const [form, setForm] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [matches, setMatches] = useState<DealMatch[] | null>(null);
  const [separate, setSeparate] = useState(false);
  useEffect(() => {
    if (!open) return;
    setForm({ ...blank, owner_name: defaultOwner || "" });
    setError("");
    setMatches(null);
    setSeparate(false);
    // Reset only when the dialog opens: the stage list may arrive while it is open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  const stage = form.stage || stages[0] || "";
  const set = (patch: Partial<typeof blank>) => {
    setForm((current) => ({ ...current, ...patch }));
    if ("company" in patch) {
      setMatches(null);
      setSeparate(false);
    }
  };
  const ready = Boolean(form.company.trim() && form.use_case.trim()) && (!matches || separate);
  async function submit() {
    setBusy(true);
    setError("");
    const body: NewDeal = {
      company: form.company.trim(),
      use_case: form.use_case.trim(),
      ...(form.name.trim() ? { name: form.name.trim() } : {}),
      ...(stage ? { stage } : {}),
      ...(form.owner_name.trim() ? { owner_name: form.owner_name.trim() } : {}),
      ...(form.contact_name.trim() ? { contact_name: form.contact_name.trim() } : {}),
      ...(form.contact_email.trim() ? { contact_email: form.contact_email.trim() } : {}),
      ...(matches && separate ? { separate: true } : {}),
    };
    try {
      onCreated(await salesApi.createDeal(body));
    } catch (err) {
      if (err instanceof DuplicateDealError) {
        setMatches(err.matches);
        setSeparate(false);
      } else setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AppDialog
      open={open}
      onClose={() => !busy && onClose()}
      title="Add opportunity"
      titleId="add-deal-title"
      actions={
        <>
          <PillButton variant="text" disabled={busy} onClick={onClose}>Cancel</PillButton>
          <PillButton disabled={busy || !ready} onClick={() => void submit()}>{busy ? "Adding…" : matches ? "Add as separate opportunity" : "Add opportunity"}</PillButton>
        </>
      }
    >
      <Box component="form" onSubmit={(event) => { event.preventDefault(); if (ready && !busy) void submit(); }} sx={{ display: "grid", gap: 2, pt: 1 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <TextField label="Company" required autoFocus value={form.company} onChange={(e) => set({ company: e.target.value })} slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Opportunity name" value={form.name} onChange={(e) => set({ name: e.target.value })} placeholder={form.company.trim() || "Same as the company"} helperText="Optional. Leave it empty to use the company name." slotProps={{ htmlInput: { maxLength: 200 } }} />
        <TextField label="Use case" required multiline minRows={2} value={form.use_case} onChange={(e) => set({ use_case: e.target.value })} helperText="What they want to solve, in a line or two." slotProps={{ htmlInput: { maxLength: 2000 } }} />
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
          <Autocomplete
            freeSolo
            options={owners}
            value={form.owner_name}
            onInputChange={(_, value) => set({ owner_name: value })}
            renderInput={(params) => <TextField {...params} label="Owner" />}
          />
          <TextField select label="Stage" value={stages.includes(stage) ? stage : ""} onChange={(e) => set({ stage: e.target.value })}>
            {stages.map((stage) => <MenuItem key={stage} value={stage}>{stage}</MenuItem>)}
          </TextField>
        </Box>
        <Box>
          <Typography sx={{ ...typography.label, color: color.muted, mb: 1 }}>First contact (optional)</Typography>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
            <TextField label="Name" value={form.contact_name} onChange={(e) => set({ contact_name: e.target.value })} />
            <TextField label="Email" type="email" value={form.contact_email} onChange={(e) => set({ contact_email: e.target.value })} />
          </Box>
        </Box>
        {matches ? (
          <Box sx={{ p: 2, borderRadius: radii.lg, border: `1px solid ${color.warningLine}`, bgcolor: color.warningFill, display: "grid", gap: 1 }}>
            <Typography sx={{ ...typography.subheading, fontSize: font.size.body, color: color.text }}>{form.company.trim()} may already have an opportunity</Typography>
            <Box component="ul" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.5 }}>
              {matches.map((match) => (
                <Box component="li" key={match.id} sx={{ fontSize: font.size.body, color: color.text }}>
                  <Link component={NextLink} href={toHref(`/sales/${match.id}`)} sx={{ fontWeight: font.weight.semibold, color: color.text }}>{match.name}</Link>
                  <Box component="span" sx={{ color: color.muted }}> · {[match.stage, match.use_case].filter(Boolean).join(" · ")}</Box>
                </Box>
              ))}
            </Box>
            <FormControlLabel
              control={<Checkbox size="small" checked={separate} onChange={(e) => setSeparate(e.target.checked)} />}
              label={<Typography sx={{ fontSize: font.size.body }}>This is a separate opportunity</Typography>}
            />
          </Box>
        ) : null}
      </Box>
    </AppDialog>
  );
}

// One import run: imports go 25 deals per request; larger pipelines are added over several runs.
const MAX_SELECTED = 100;
// Rows drawn at once: a pull can list up to 10,000 deals.
const PAGE_ROWS = 200;

const selectProps = { select: { displayEmpty: true }, inputLabel: { shrink: true } } as const;

/** One HubSpot deal in the Pull list: name, stage and owner; amount, close date and last update on the right. */
function PullRow({ row, on, disabled, onToggle }: { row: HubspotPreviewRow; on: boolean; disabled: boolean; onToggle: () => void }) {
  const amount = formatAmount(row.amount, row.currency);
  const today = todayInWorkspace();
  const past = Boolean(row.close_date && row.close_date < today);
  return (
    <Box component="label" sx={{ display: "flex", alignItems: "flex-start", gap: 1, px: 1, py: 0.75, borderBottom: `1px solid ${color.hairline}`, cursor: disabled ? "default" : "pointer", "&:last-child": { borderBottom: 0 }, "&:hover": { bgcolor: color.hoverFill } }}>
      <Checkbox size="small" checked={on} disabled={disabled} onChange={onToggle} sx={{ mt: -0.25 }} />
      <Box sx={{ minWidth: 0, flex: 1, py: 0.5, display: "flex", flexWrap: "wrap", columnGap: 2, rowGap: 0.25 }}>
        <Box sx={{ minWidth: 0, flex: "1 1 240px" }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium, overflowWrap: "anywhere" }}>{row.name || `Deal ${row.id}`}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{[row.stage, row.owner_name || "No owner"].filter(Boolean).join(" · ")}</Typography>
        </Box>
        <Box sx={{ flex: { xs: "1 1 100%", sm: "0 0 auto" }, textAlign: { xs: "left", sm: "right" }, minWidth: 0 }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium, fontVariantNumeric: "tabular-nums", color: amount ? color.text : color.muted }}>{amount || "No amount"}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted, whiteSpace: { sm: "nowrap" } }}>
            {row.close_date ? <Box component="span" sx={{ color: past ? color.danger : color.muted }}>{past ? `Close date ${formatDay(row.close_date)} · past` : `Closes ${formatDay(row.close_date)}`}</Box> : "No close date"}
            {row.last_modified ? ` · Updated ${workspaceDay(row.last_modified)}` : ""}
          </Typography>
        </Box>
      </Box>
    </Box>
  );
}

/** Pull from HubSpot: find deals in the saved pipeline and stages, pick some, import them in batches of 25. */
export function PullDialog({ open, onClose, overview, onImported }: {
  open: boolean;
  onClose: () => void;
  overview: SalesOverview | null;
  onImported: (result: { created: number; updated: number; total: number; partial?: boolean; prepared?: number; prepareNote?: string }) => void;
}) {
  const { allows } = useWorkspace();
  const [owner, setOwner] = useState("");
  const [stage, setStage] = useState("");
  const [updatedDays, setUpdatedDays] = useState(0);
  const [createdDays, setCreatedDays] = useState(0);
  const [close, setClose] = useState<PullClose>("");
  const [sort, setSort] = useState<PullSort>("updated");
  // The filters the shown list was found with: changing one asks for "Find again".
  const [foundWith, setFoundWith] = useState("");
  const [filter, setFilter] = useState("");
  const [shown, setShown] = useState(PAGE_ROWS);
  const [preview, setPreview] = useState<HubspotPreview | null>(null);
  const [owners, setOwners] = useState<{ id: string; name: string }[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [prepareNew, setPrepareNew] = useState(false);

  const [finding, setFinding] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [error, setError] = useState("");
  const [loadingOwners, setLoadingOwners] = useState(false);
  const [ownerWarning, setOwnerWarning] = useState("");
  useEffect(() => {
    if (!open) return;
    setPreview(null);
    setSelected([]);
    setError("");
    setProgress(null);
    // Owners load on their own (not from a search): when a pipeline has more than 1,000 deals the search is
    // refused, and choosing an owner is how to narrow it. Start with the signed-in member's own deals.
    let live = true;
    setLoadingOwners(true);
    setOwnerWarning("");
    salesApi.hubspotOwners()
      .then((data) => { if (!live) return; setOwners(data.owners); if (data.mine) setOwner((current) => current || data.mine); })
      .catch((err) => { if (live) setOwnerWarning(message(err)); })
      .finally(() => { if (live) setLoadingOwners(false); });
    return () => { live = false; };
  }, [open]);
  const importing = progress !== null;
  const allRows = useMemo(() => preview?.rows || [], [preview]);
  const rows = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return needle ? allRows.filter((row) => `${row.name} ${row.owner_name} ${row.stage}`.toLowerCase().includes(needle)) : allRows;
  }, [allRows, filter]);
  const selectable = rows.slice(0, MAX_SELECTED).map((row) => row.id);
  const allSelected = selectable.length > 0 && selectable.every((id) => selected.includes(id));

  const filters = { owner_id: owner, stage_id: stage, updated_days: updatedDays, created_days: createdDays, close, sort };
  const filterKey = JSON.stringify(filters);
  const narrowed = Boolean(owner || stage || updatedDays || createdDays || close);
  const stale = Boolean(preview) && foundWith !== filterKey;

  async function find() {
    setFinding(true);
    setError("");
    setSelected([]);
    try {
      const next = await salesApi.hubspotPreview(filters);
      setPreview(next);
      setFoundWith(filterKey);
      setShown(PAGE_ROWS);
      setFilter("");
      if (next.owners?.length) setOwners(next.owners);
    } catch (err) {
      setError(message(err));
    } finally {
      setFinding(false);
    }
  }

  async function run() {
    // The import runs on the server (closing this dialog or the tab does not stop it); this only shows its progress.
    const ids = [...selected];
    setError("");
    setProgress({ done: 0, total: ids.length });
    try {
      await salesApi.hubspotImportRun(ids, prepareNew);
      for (;;) {
        await new Promise((resolve) => window.setTimeout(resolve, 1500));
        const status = await salesApi.hubspotImportStatus();
        const step = (status.run?.steps?.import || {}) as { done?: number; total?: number };
        if (status.run && ["queued", "running"].includes(status.run.status)) {
          setProgress({ done: step.done || 0, total: step.total || ids.length });
          continue;
        }
        const result = status.result as { created?: number; updated?: number; prepared?: number[]; prepare_note?: string; error?: string; status?: string };
        setProgress(null);
        if (status.run?.status === "failed" && !(result.created || result.updated)) {
          setError(result.error || status.run.error || "The import failed.");
          return;
        }
        if (result.error) setError(`Some deals could not be imported: ${result.error}`);
        onImported({ created: result.created || 0, updated: result.updated || 0, total: ids.length, prepared: result.prepared?.length || 0,
          prepareNote: result.prepare_note || "", partial: Boolean(result.error) });
        if (result.error) setSelected([]);
        return;
      }
    } catch (err) {
      setProgress(null);
      setError(message(err));
    }
  }


  const toggle = (id: string) => setSelected((current) => (current.includes(id) ? current.filter((value) => value !== id) : current.length >= MAX_SELECTED ? current : [...current, id]));
  const connected = Boolean(overview?.hubspot.connected);
  const configured = Boolean(overview?.config.configured);
  const isAdmin = allows("sales.admin");

  return (
    <AppDialog
      open={open}
      onClose={() => !importing && onClose()}
      title="Pull from HubSpot"
      titleId="pull-hubspot-title"
      maxWidth="md"
      actions={
        connected && configured ? (
          <>
            <FormControlLabel sx={{ mr: "auto", ml: 0.5 }} control={<Checkbox size="small" checked={prepareNew} disabled={importing} onChange={(e) => setPrepareNew(e.target.checked)} />}
              label={<Typography sx={{ fontSize: font.size.caption }}>Prepare each new deal (find its sources, then write its understanding)</Typography>} />
            <PillButton variant="text" disabled={importing} onClick={onClose}>{preview ? "Close" : "Cancel"}</PillButton>
            <PillButton disabled={importing || finding || !selected.length} onClick={() => void run()}>
              {importing ? "Importing…" : selected.length ? `Import ${selected.length} deal${selected.length === 1 ? "" : "s"}` : "Import deals"}
            </PillButton>
          </>
        ) : (
          <PillButton variant="text" onClick={onClose}>Close</PillButton>
        )
      }
    >
      {!overview ? (
        <LinearProgress aria-label="Loading" />
      ) : !connected ? (
        <Banner severity="info" title="HubSpot is not connected" action={<PillButton size="small" variant="text" href="/settings/connections?provider=hubspot" onClick={onClose}>Connect</PillButton>}>
          Connect HubSpot in Settings → Connections to pull its deals here.
        </Banner>
      ) : !configured ? (
        <Banner severity="info" title="Choose a HubSpot pipeline first" action={isAdmin ? <PillButton size="small" variant="text" href="/settings/sales" onClick={onClose}>Open settings</PillButton> : undefined}>
          {isAdmin ? "In Settings → Sales, pick the pipeline and stages to pull deals from." : "Ask an admin to pick the HubSpot pipeline and stages in Settings → Sales."}
        </Banner>
      ) : (
        <Box sx={{ display: "grid", gap: 2, pt: 0.5 }}>
          <Typography sx={{ ...typography.body, color: color.muted }}>
            Reads <b>{overview.config.pipeline_label || "the saved pipeline"}</b>
            {overview.config.stage_labels.length ? <> · {overview.config.stage_labels.join(", ")}</> : null}. Imported deals come with their contacts and owner. Importing a deal again refreshes it.
          </Typography>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "repeat(2, minmax(0,1fr))", sm: "repeat(3, minmax(0,1fr))" } }}>
            <TextField select size="small" label="Owner" value={owner} onChange={(e) => setOwner(e.target.value)} disabled={importing} slotProps={selectProps}>
              <MenuItem value="">All owners</MenuItem>
              <MenuItem value="unassigned">No owner</MenuItem>
              {loadingOwners ? <MenuItem disabled value="loading">Loading owners…</MenuItem> : null}
              {owners.map((item) => <MenuItem key={item.id} value={item.id}>{item.name || item.id}</MenuItem>)}
            </TextField>
            {(overview.config.stages || []).length > 1 ? (
              <TextField select size="small" label="Stage" value={stage} onChange={(e) => setStage(e.target.value)} disabled={importing} slotProps={selectProps}>
                <MenuItem value="">All tracked stages</MenuItem>
                {(overview.config.stages || []).map((item) => <MenuItem key={item.id} value={item.id}>{item.label}</MenuItem>)}
              </TextField>
            ) : null}
            <TextField select size="small" label="Last updated" value={updatedDays} onChange={(e) => setUpdatedDays(Number(e.target.value))} disabled={importing} slotProps={selectProps}>
              {PULL_DAYS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Created" value={createdDays} onChange={(e) => setCreatedDays(Number(e.target.value))} disabled={importing} slotProps={selectProps}>
              {PULL_DAYS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Close date" value={close} onChange={(e) => setClose(e.target.value as PullClose)} disabled={importing} slotProps={selectProps}>
              {PULL_CLOSE.map(([value, label]) => <MenuItem key={value || "any"} value={value}>{label}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Sort by" value={sort} onChange={(e) => setSort(e.target.value as PullSort)} disabled={importing} slotProps={selectProps}>
              {PULL_SORTS.map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
            </TextField>
          </Box>
          <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
            <PillButton variant={preview && !stale ? "gray" : "filled"} disabled={finding || importing} onClick={() => void find()}>{finding ? "Finding…" : preview ? "Find again" : "Find deals"}</PillButton>
            {narrowed ? (
              <PillButton variant="text" size="small" disabled={finding || importing} onClick={() => { setOwner(""); setStage(""); setUpdatedDays(0); setCreatedDays(0); setClose(""); }}>Clear filters</PillButton>
            ) : null}
            {stale ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Filters changed: find again to update the list.</Typography> : null}
          </Box>
          {error ? <Banner severity="error">{error}</Banner> : null}
          {!error && (ownerWarning || preview?.owner_warning) ? <Banner severity="warning">{ownerWarning || preview?.owner_warning}</Banner> : null}
          {finding ? <Box role="status" sx={{ display: "grid", gap: 1 }}><LinearProgress aria-label="Finding deals" /><Typography sx={{ fontSize: font.size.label, color: color.muted }}>Reading deals from HubSpot. A large pipeline can take a minute.</Typography></Box> : null}
          {progress ? (
            <Box role="status" sx={{ display: "grid", gap: 1 }}>
              <Typography sx={{ ...typography.body }}>Imported {progress.done} of {progress.total}…</Typography>
              <LinearProgress variant="determinate" value={progress.total ? (progress.done / progress.total) * 100 : 0} />
            </Box>
          ) : null}
          {preview && !finding ? (
            <Box sx={{ display: "grid", gap: 1 }}>
              <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
                {preview.total.toLocaleString(workspaceLocale())} deal{preview.total === 1 ? "" : "s"} in HubSpot{narrowed ? " match" : ""}{preview.tracked ? ` · ${preview.tracked.toLocaleString(workspaceLocale())} already imported` : ""}
                {allRows.length > MAX_SELECTED ? ` · import up to ${MAX_SELECTED} at a time, then find again for the rest` : ""}
              </Typography>
              {allRows.length > 20 ? <TextField size="small" placeholder="Filter by deal, owner or stage" value={filter} onChange={(e) => { setFilter(e.target.value); setShown(PAGE_ROWS); }} disabled={importing} slotProps={{ htmlInput: { "aria-label": "Filter deals" } }} /> : null}
              {!rows.length ? (
                filter.trim() ? <EmptyState compact title="No deals match">Try another name, owner or stage.</EmptyState>
                : !preview.total && narrowed ? <EmptyState compact title="No HubSpot deals match these filters">Widen the dates, or clear the filters and find again.</EmptyState>
                : <EmptyState compact title="Nothing new to import">Every deal {narrowed ? "matching these filters" : "in this pipeline and these stages"} is already here.</EmptyState>
              ) : (
                <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
                  <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: 1, py: 0.5, borderBottom: `1px solid ${color.hairline}`, bgcolor: color.nav }}>
                    <Checkbox
                      size="small"
                      checked={allSelected}
                      indeterminate={selected.length > 0 && !allSelected}
                      disabled={importing}
                      onChange={() => setSelected(allSelected ? [] : selectable)}
                      slotProps={{ input: { "aria-label": "Select all" } }}
                    />
                    <Typography sx={{ fontSize: font.size.caption, color: color.muted, flex: 1 }}>{selected.length ? `${selected.length} selected` : rows.length > MAX_SELECTED ? `Select the first ${MAX_SELECTED}` : "Select all"}</Typography>
                  </Box>
                  <Box sx={{ maxHeight: 360, overflowY: "auto" }}>
                    {rows.slice(0, shown).map((row) => {
                      const on = selected.includes(row.id);
                      return <PullRow key={row.id} row={row} on={on} disabled={importing || (!on && selected.length >= MAX_SELECTED)} onToggle={() => toggle(row.id)} />;
                    })}
                    {rows.length > shown ? (
                      <Box sx={{ display: "flex", justifyContent: "center", py: 1 }}>
                        <PillButton size="small" variant="text" onClick={() => setShown((n) => n + PAGE_ROWS)}>Show {Math.min(PAGE_ROWS, rows.length - shown)} more of {(rows.length - shown).toLocaleString(workspaceLocale())}</PillButton>
                      </Box>
                    ) : null}
                  </Box>
                </Box>
              )}
            </Box>
          ) : null}
        </Box>
      )}
    </AppDialog>
  );
}
