"use client";

import CableOutlinedIcon from "@mui/icons-material/CableOutlined";
import CloudDownloadOutlinedIcon from "@mui/icons-material/CloudDownloadOutlined";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SaveFooter, SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, InfoPanel, LoadingBlock, PillButton, StatusChip, useToast, type StatusTone } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { salesApi, type AiTestResult, type HubspotSchema, type Option, type SalesSettings } from "@/lib/sales";
import { OutreachSettingsCard, SuppressionsCard } from "./outreach";
import { KnowledgeCard } from "./knowledge";
import { ExportCard, IssuesCard, RemindersCard } from "./reminders";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** Stages with the same label (HubSpot repeats names across pipelines) show as one checkbox. */
function groupStages(options: Option[]): { label: string; values: string[] }[] {
  const groups = new Map<string, string[]>();
  for (const option of options) {
    const label = (option.label || option.value).trim();
    groups.set(label, [...(groups.get(label) || []), option.value]);
  }
  return Array.from(groups, ([label, values]) => ({ label, values }));
}

function connectionChip(state: { connected: boolean; tested: boolean } | undefined): { label: string; tone: StatusTone } {
  if (!state?.connected) return { label: "Not connected", tone: "default" };
  if (!state.tested) return { label: "Connected · not tested", tone: "warning" };
  return { label: "Connected", tone: "success" };
}

function ConnectionLine({ name, provider, state, account, note }: { name: string; provider: string; state?: { connected: boolean; tested: boolean }; account?: string; note: string }) {
  const chip = connectionChip(state);
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", py: 1.5, borderBottom: `1px solid ${color.hairline}`, "&:last-child": { borderBottom: 0, pb: 0 }, "&:first-of-type": { pt: 0 } }}>
      <Box sx={{ flex: "1 1 240px", minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{name}</Typography>
          <StatusChip label={chip.label} tone={chip.tone} dot />
        </Box>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, mt: 0.25, overflowWrap: "anywhere" }}>{account ? `${account} · ` : ""}{note}</Typography>
      </Box>
      <PillButton size="small" variant="gray" href={`/settings/connections?provider=${provider}`}>{state?.connected ? "Manage" : "Connect"}</PillButton>
    </Box>
  );
}

/** Admins: run the Sales AI on built-in sample evidence (nothing is saved) and show the result here. */
function AiTestCard() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AiTestResult | null>(null);
  const [error, setError] = useState("");
  async function run() {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await salesApi.aiTest());
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Test the Sales AI" description="Runs the deal understanding on a short sample call with your Sales AI model. Nothing is saved.">
      <Box sx={{ display: "grid", gap: 1.5 }}>
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
          <PillButton size="small" variant="gray" disabled={busy} onClick={() => void run()}>{busy ? "Testing…" : "Test the Sales AI"}</PillButton>
          {busy ? <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>This can take up to a minute.</Typography> : null}
        </Box>
        {busy ? <LinearProgress aria-label="Testing the Sales AI" /> : null}
        {error ? <Banner severity="error">{error}</Banner> : null}
        {result ? (
          <Box role="status" sx={{ display: "grid", gap: 0.75 }}>
            <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
              <StatusChip label={result.ok ? "Works" : "Problems found"} tone={result.ok ? "success" : "danger"} dot />
              <Typography sx={{ fontSize: font.size.caption, color: color.muted, overflowWrap: "anywhere" }}>
                {[result.model, `${result.seconds} s`, result.repairs ? `${result.repairs} repair${result.repairs === 1 ? "" : "s"}` : ""].filter(Boolean).join(" · ")}
              </Typography>
            </Box>
            {result.problems.length ? (
              <Box component="ul" sx={{ m: 0, pl: 2.5, fontSize: font.size.caption, color: color.text, overflowWrap: "anywhere" }}>
                {result.problems.map((problem, n) => <li key={n}>{problem}</li>)}
              </Box>
            ) : null}
          </Box>
        ) : null}
      </Box>
    </SettingsCard>
  );
}

/** Settings → Sales: which HubSpot pipeline and stages "Pull from HubSpot" reads, and the Sales connections. */
export default function SalesSettingsPage() {
  const { allows, me } = useWorkspace();
  const isAdmin = allows("sales.admin");
  const [saved, setSaved] = useState<SalesSettings | null>(null);
  const [error, setError] = useState("");
  const [schema, setSchema] = useState<HubspotSchema | null>(null);
  const [loadingSchema, setLoadingSchema] = useState(false);
  const [pipeline, setPipeline] = useState("");
  const [stages, setStages] = useState<string[]>([]);
  const [autoImport, setAutoImport] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);
  // Set after a successful save: the card then offers the next step (pull deals).
  const [justSaved, setJustSaved] = useState(false);
  const [schemaError, setSchemaError] = useState("");
  const toast = useToast();

  const apply = (next: SalesSettings) => {
    setSaved(next);
    setPipeline(next.pipeline_id || "");
    setStages(next.stage_ids || []);
    setAutoImport(next.auto_import ?? true);
  };
  useEffect(() => {
    salesApi.settings().then(apply).catch((err) => setError(message(err)));
  }, []);

  const pipelineOptions: Option[] = useMemo(() => {
    if (schema) return schema.pipelines.map(({ value, label }) => ({ value, label }));
    return saved?.pipeline_options?.length ? saved.pipeline_options : saved?.pipeline_id ? [{ value: saved.pipeline_id, label: saved.pipeline_label || saved.pipeline_id }] : [];
  }, [schema, saved]);
  const stageOptions: Option[] = useMemo(() => {
    const fromSchema = schema?.pipelines.find((item) => item.value === pipeline)?.stages;
    if (fromSchema) return fromSchema;
    return pipeline && pipeline === saved?.pipeline_id ? saved?.stage_options || [] : [];
  }, [schema, pipeline, saved]);
  const groups = useMemo(() => groupStages(stageOptions), [stageOptions]);

  const loadSchema = useCallback(async () => {
    setLoadingSchema(true);
    setSchemaError("");
    try {
      const next = await salesApi.hubspotSchema();
      setSchema(next);
      // One pipeline: nothing to choose, so it is preselected.
      if (next.pipelines.length === 1) setPipeline((current) => current || next.pipelines[0].value);
    } catch (err) {
      setSchemaError(message(err));
    } finally {
      setLoadingSchema(false);
    }
  }, []);

  // With HubSpot connected and no pipeline saved yet, read the pipelines on open (no button to hunt for).
  const autoLoaded = useRef(false);
  useEffect(() => {
    if (!saved || !isAdmin || autoLoaded.current || !saved.hubspot.connected) return;
    if (saved.pipeline_id && saved.stage_ids.length && saved.pipeline_options.length) return;
    autoLoaded.current = true;
    void loadSchema();
  }, [saved, isAdmin, loadSchema]);

  async function save() {
    setBusy(true);
    setStatus(null);
    try {
      apply(await salesApi.saveSettings({ pipeline_id: pipeline, stage_ids: stages, auto_import: autoImport }));
      setStatus(null);
      setJustSaved(true);
      toast("Saved. Pull from HubSpot now reads this pipeline.", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
    } finally {
      setBusy(false);
    }
  }

  if (error) return <SettingsPage><Banner severity="error">{error}</Banner></SettingsPage>;
  if (!saved) return <SettingsPage><LoadingBlock rows={2} height={140} label="Loading Sales settings" /></SettingsPage>;

  const dirty = pipeline !== (saved.pipeline_id || "") || JSON.stringify([...stages].sort()) !== JSON.stringify([...(saved.stage_ids || [])].sort())
    || autoImport !== (saved.auto_import ?? true);
  const toggle = (values: string[], on: boolean) => setStages((current) => (on ? Array.from(new Set([...current, ...values])) : current.filter((value) => !values.includes(value))));
  const savedStageLabels = groupStages((saved.stage_options || []).filter((option) => saved.stage_ids.includes(option.value))).map((group) => group.label);
  const connected = saved.hubspot.connected;
  const configured = Boolean(saved.pipeline_id && saved.stage_ids.length);
  const nextStep = configured && !dirty ? (
    justSaved ? (
      <Box role="status" sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", p: 2, borderRadius: radii.lg, border: `1px solid ${color.successLine}`, bgcolor: color.successFill }}>
        <Box sx={{ flex: "1 1 260px", minWidth: 0 }}>
          <Typography sx={{ ...typography.subheading, fontSize: font.size.body, color: color.text }}>Next: pull your deals</Typography>
          <Typography sx={{ ...typography.caption, color: color.text, mt: 0.25 }}>Pick deals from {saved.pipeline_label || "this pipeline"} by owner, stage, last update or close date, and import them with their contacts.</Typography>
        </Box>
        <PillButton startIcon={<CloudDownloadOutlinedIcon />} href="/sales?pull=1">Pull deals now</PillButton>
      </Box>
    ) : (
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Deals are pulled from Sales → Opportunities.</Typography>
        <PillButton size="small" variant="text" startIcon={<CloudDownloadOutlinedIcon />} href="/sales?pull=1">Pull deals</PillButton>
      </Box>
    )
  ) : null;

  return (
    <SettingsPage subtitle="How the Sales section reads HubSpot. Opportunities and tasks live in Loop; HubSpot is where deals come from.">
      {me && !isAdmin ? <Banner severity="info">Only owners and admins can change the HubSpot pipeline.</Banner> : null}
      <SettingsCard
        title="HubSpot pipeline"
        description="Pull from HubSpot lists deals in this pipeline and these stages that are not in Loop yet."
        footer={connected && isAdmin ? <SaveFooter dirty={dirty && (!pipeline || stages.length > 0)} busy={busy} canEdit onSave={() => void save()} onReset={() => apply(saved)} status={status} /> : undefined}
      >
        {!connected ? (
          <InfoPanel
            icon={CableOutlinedIcon}
            title="Connect HubSpot first"
            action={<PillButton size="small" variant="gray" href="/settings/connections?provider=hubspot">Open Connections</PillButton>}
          >
            Add the HubSpot service key in Settings → Connections (organization-wide), then come back to choose the pipeline.
          </InfoPanel>
        ) : !isAdmin ? (
          <Box sx={{ display: "grid", gap: 1 }}>
            <Typography sx={{ fontSize: font.size.body }}>
              <Box component="span" sx={{ color: color.muted }}>Pipeline: </Box>
              {saved.pipeline_label || "Not chosen yet"}
            </Typography>
            <Typography sx={{ fontSize: font.size.body }}>
              <Box component="span" sx={{ color: color.muted }}>Stages: </Box>
              {savedStageLabels.join(", ") || "None"}
            </Typography>
            {nextStep}
          </Box>
        ) : (
          <Box sx={{ display: "grid", gap: 2 }}>
            {schemaError ? (
              <Banner severity="error" action={<PillButton size="small" variant="text" disabled={loadingSchema} onClick={() => void loadSchema()}>Try again</PillButton>}>{schemaError}</Banner>
            ) : null}
            {status?.tone === "error" ? <Banner severity="error">{status.message}</Banner> : null}
            {loadingSchema && !schema ? (
              <Box role="status" sx={{ display: "grid", gap: 1 }}>
                <LinearProgress aria-label="Reading pipelines from HubSpot" />
                <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Reading your pipelines and stages from HubSpot…</Typography>
              </Box>
            ) : null}
            {pipelineOptions.length ? (
              <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
                <TextField
                  select
                  size="small"
                  label="Pipeline"
                  value={pipelineOptions.some((option) => option.value === pipeline) ? pipeline : ""}
                  onChange={(e) => {
                    setPipeline(e.target.value);
                    setStages([]);
                    setStatus(null);
                    setJustSaved(false);
                    // Another pipeline's stages come from HubSpot: read them if they are not here yet.
                    if (!schema && !loadingSchema && e.target.value !== saved.pipeline_id) void loadSchema();
                  }}
                  helperText={pipelineOptions.length === 1 ? "Your HubSpot account has one deal pipeline." : undefined}
                  sx={{ flex: "1 1 260px", maxWidth: 420 }}
                >
                  {pipelineOptions.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
                </TextField>
                <PillButton size="small" variant="text" disabled={loadingSchema} onClick={() => void loadSchema()}>{loadingSchema ? "Reading HubSpot…" : "Reload from HubSpot"}</PillButton>
              </Box>
            ) : !loadingSchema ? (
              <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
                <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>No pipelines read from HubSpot yet.</Typography>
                <PillButton size="small" variant="gray" onClick={() => void loadSchema()}>Read pipelines from HubSpot</PillButton>
              </Box>
            ) : null}
            {pipeline ? (
              groups.length ? (
                <Box>
                  <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, mb: 0.5 }}>Stages to pull</Typography>
                  <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0,1fr))" }, columnGap: 2 }}>
                    {groups.map((group) => {
                      const picked = group.values.filter((value) => stages.includes(value)).length;
                      return (
                        <FormControlLabel
                          key={group.label}
                          control={<Checkbox size="small" checked={picked === group.values.length} indeterminate={picked > 0 && picked < group.values.length} onChange={(e) => { toggle(group.values, e.target.checked); setJustSaved(false); }} />}
                          label={<Typography sx={{ fontSize: font.size.body, overflowWrap: "anywhere" }}>{group.label}</Typography>}
                        />
                      );
                    })}
                  </Box>
                  {!stages.length ? <Typography sx={{ fontSize: font.size.caption, color: color.warning, mt: 0.5 }}>Pick at least one stage.</Typography> : null}
                  <FormControlLabel
                    sx={{ mt: 1.5, alignItems: "flex-start" }}
                    control={<Checkbox size="small" checked={autoImport} disabled={!isAdmin} onChange={(e) => setAutoImport(e.target.checked)} sx={{ mt: -0.5 }} />}
                    label={
                      <Box>
                        <Typography sx={{ fontSize: font.size.body }}>Import new deals in the daily sync</Typography>
                        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
                          Every night Loop updates imported deals (stage, owner, amount, close date) from HubSpot. With this on, it also imports new deals in these stages, up to 200 a night.
                        </Typography>
                      </Box>
                    }
                  />
                </Box>
              ) : (
                <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>{loadingSchema ? "Reading this pipeline's stages…" : "Reload from HubSpot to see this pipeline's stages."}</Typography>
              )
            ) : pipelineOptions.length ? (
              <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Choose the pipeline your team sells from, then the stages to pull.</Typography>
            ) : null}
            {nextStep}
          </Box>
        )}
      </SettingsCard>

      {isAdmin ? <AiTestCard /> : null}
      <OutreachSettingsCard isAdmin={isAdmin} />
      {isAdmin ? <SuppressionsCard isAdmin={isAdmin} /> : null}
      <KnowledgeCard isAdmin={isAdmin} />
      {isAdmin ? <RemindersCard /> : null}
      {isAdmin ? <IssuesCard /> : null}
      {isAdmin ? <ExportCard /> : null}

      <SettingsCard title="Sales connections" description="HubSpot and the Google sign-in app are organization-wide (set once); Fireflies, Google Calendar and Gmail are personal (each salesperson connects their own). Manage them in Settings → Connections.">
        <Box>
          <ConnectionLine name="HubSpot" provider="hubspot" state={saved.hubspot} account={saved.hubspot.account} note="Deals, contacts and owners for Pull from HubSpot." />
          <ConnectionLine name="Fireflies" provider="fireflies" state={saved.fireflies} account={saved.fireflies.account} note="Yours: each night your recorded meetings are logged on the matching deal." />
          {saved.google_calendar ? (
            <ConnectionLine name="Google Calendar" provider="google_calendar" state={saved.google_calendar} account={saved.google_calendar.account} note="Yours: each night your meetings with prospects are logged on the matching deal." />
          ) : null}
          {saved.google_app ? (
            <ConnectionLine name="Google sign-in app" provider="google_app" state={saved.google_app} note="Organization-wide: your company's own Google OAuth client. Members connect Gmail through it." />
          ) : null}
          {saved.gmail ? (
            <ConnectionLine name="Gmail" provider="gmail" state={saved.gmail} account={saved.gmail.account} note="Yours: emails with a deal's people are found when someone refreshes that deal's sources. Read only." />
          ) : null}
        </Box>
      </SettingsCard>
    </SettingsPage>
  );
}
