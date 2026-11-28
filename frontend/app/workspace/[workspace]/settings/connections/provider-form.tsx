"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ContentCopyRoundedIcon from "@mui/icons-material/ContentCopyRounded";
import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";
import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import Box from "@mui/material/Box";
import Collapse from "@mui/material/Collapse";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMemo, useState } from "react";
import { Banner, PillButton, useToast } from "@/app/ui";
import { ToneChip, absoluteTime, relativeTime } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { HIDDEN_LLM_ROUTES } from "@/app/marketing-mode";
import { useWorkspace } from "@/app/workspace";
import CalendarMonthOutlinedIcon from "@mui/icons-material/CalendarMonthOutlined";
import MailOutlineRoundedIcon from "@mui/icons-material/MailOutlineRounded";
import KeyRoundedIcon from "@mui/icons-material/KeyRounded";
import { platform, type ConnectionView, type ModelChoice, type Provider, type ProviderField, type TestOutcome } from "@/lib/platform";
import { ModelPicker } from "./model-picker";

/**
 * Integration marks: each product's real logo (Simple Icons, CC0; public/brand/providers) on a white tile,
 * in the brand's own colour. AI models show both supported providers. Products without a published mark
 * (HeyGen, Cartesia) and generic protocols (email) use a flat tile with a glyph.
 */
const PROVIDER_LOGOS: Record<string, string[]> = {
  jira: ["jira"],
  cliq: ["zoho"],
  llm: ["anthropic", "openai"],
  google: ["googledrive"],
  elevenlabs: ["elevenlabs"],
  bitbucket: ["bitbucket"],
  github: ["github"],
  gitlab: ["gitlab"],
};
const PROVIDER_FALLBACK: Record<string, { bg: string; mark: string }> = {
  cartesia: { bg: "#c2410c", mark: "Ca" },
  heygen: { bg: "#5b3fd9", mark: "H" },
};

export function ProviderMark({ id, name, size = 40 }: { id: string; name: string; size?: number }) {
  const logos = PROVIDER_LOGOS[id];
  const tile = { width: size, height: size, borderRadius: `${Math.round(size * 0.25)}px`, display: "grid", placeItems: "center", flexShrink: 0 } as const;
  if (logos) {
    const each = Math.round(size * (logos.length > 1 ? 0.4 : 0.56));
    return (
      <Box aria-hidden sx={{ ...tile, bgcolor: "#ffffff", border: `1px solid ${color.hairline}`, boxSizing: "border-box", display: "flex", alignItems: "center", justifyContent: "center", gap: `${Math.round(size * 0.06)}px` }}>
        {logos.map((logo) => (
          <Box key={logo} component="img" src={`/brand/providers/${logo}.svg`} alt="" sx={{ width: each, height: each, display: "block" }} />
        ))}
      </Box>
    );
  }
  if (id === "smtp" || id === "gmail" || id === "google_calendar" || id === "google_app") {
    const Glyph = id === "google_calendar" ? CalendarMonthOutlinedIcon : id === "google_app" ? KeyRoundedIcon : MailOutlineRoundedIcon;
    return (
      <Box aria-hidden sx={{ ...tile, bgcolor: color.hoverFill, border: `1px solid ${color.hairline}`, boxSizing: "border-box", color: color.muted }}>
        <Glyph sx={{ fontSize: Math.round(size * 0.5) }} />
      </Box>
    );
  }
  const brand = PROVIDER_FALLBACK[id] || { bg: "#57534e", mark: name.slice(0, 2) };
  return (
    <Box aria-hidden sx={{ ...tile, bgcolor: brand.bg, color: "#ffffff", fontSize: Math.round(size * (brand.mark.length > 1 ? 0.34 : 0.44)), fontWeight: font.weight.semibold, letterSpacing: "-0.01em" }}>
      {brand.mark}
    </Box>
  );
}

export function connectionTone(view: ConnectionView | undefined) {
  const status = view?.connected ? view.status : "disconnected";
  switch (status) {
    case "connected":
      return { label: "Connected", color: color.success, fill: color.successFill };
    case "error":
      return { label: "Needs attention", color: color.danger, fill: color.dangerFill };
    case "untested":
      return { label: "Saved, not verified", color: color.warning, fill: color.warningFill };
    case "incomplete":
      return { label: "Incomplete", color: color.warning, fill: color.warningFill };
    default:
      return { label: "Not connected", color: color.muted, fill: color.hoverFill };
  }
}

type SecretState = { set: boolean; hint: string };

function secretState(view: ConnectionView | undefined, key: string): SecretState {
  const raw = (view?.secrets as Record<string, SecretState> | undefined)?.[key];
  return raw && typeof raw === "object" && "set" in raw ? raw : { set: false, hint: "" };
}

function initialValue(field: ProviderField, view: ConnectionView | undefined): unknown {
  if (field.secret) return "";
  const saved = view?.config?.[field.key];
  if (saved !== undefined && saved !== null && saved !== "") return saved;
  return field.default ?? (field.kind === "bool" ? false : "");
}

function FieldInput({ field, value, onChange, secret, onClear, disabled, loadModels }: { field: ProviderField; value: unknown; onChange: (value: unknown) => void; secret?: SecretState; onClear?: () => void; disabled?: boolean; loadModels?: () => Promise<ModelChoice[]> }) {
  const help = field.help || undefined;
  if (field.kind === "model" && loadModels) {
    return <ModelPicker label={field.label} value={String(value ?? "")} onChange={onChange} load={loadModels} required={field.required} disabled={disabled} help={help} />;
  }
  if (field.kind === "bool") {
    return (
      <Box>
        <FormControlLabel control={<Switch checked={Boolean(value)} onChange={(event) => onChange(event.target.checked)} disabled={disabled} />} label={<Typography sx={{ fontSize: font.size.body }}>{field.label}</Typography>} />
        {help ? <Typography sx={{ fontSize: font.size.label, color: color.muted, ml: 6, mt: -0.5 }}>{help}</Typography> : null}
      </Box>
    );
  }
  if (field.kind === "select") {
    return (
      <TextField select size="small" fullWidth label={field.label} value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} helperText={help} disabled={disabled} required={field.required}>
        {field.options.map((option) => (
          <MenuItem key={option} value={option}>
            {option === "ssh_key" ? "SSH deploy key" : option === "token" ? "Access token" : option}
          </MenuItem>
        ))}
      </TextField>
    );
  }
  if (field.secret) {
    const multiline = field.kind === "json" || field.kind === "textarea";
    const saved = secret?.set;
    return (
      <Box sx={{ position: "relative" }}>
        <TextField
          size="small"
          fullWidth
          label={field.label}
          type={multiline ? "text" : "password"}
          multiline={multiline}
          minRows={multiline ? 4 : undefined}
          maxRows={multiline ? 10 : undefined}
          value={String(value ?? "")}
          onChange={(event) => onChange(event.target.value)}
          placeholder={saved ? `Saved ${secret?.hint ? `· ${secret.hint}` : ""} — paste to replace` : field.placeholder}
          helperText={help}
          disabled={disabled}
          required={field.required && !saved}
          autoComplete="new-password"
          slotProps={{ htmlInput: { spellCheck: false, style: multiline ? { fontFamily: font.family.mono, fontSize: font.size.label } : undefined } }}
        />
        {saved && onClear ? (
          <Tooltip title="Remove saved value">
            <IconButton size="small" onClick={onClear} disabled={disabled} aria-label={`Remove saved ${field.label}`} sx={{ position: "absolute", right: 6, top: 6 }}>
              <DeleteOutlineRoundedIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        ) : null}
      </Box>
    );
  }
  return (
    <TextField
      size="small"
      fullWidth
      label={field.label}
      type={field.kind === "number" ? "number" : field.kind === "email" ? "email" : field.kind === "url" ? "url" : "text"}
      multiline={field.kind === "textarea"}
      minRows={field.kind === "textarea" ? 3 : undefined}
      value={String(value ?? "")}
      onChange={(event) => onChange(field.kind === "number" ? (event.target.value === "" ? "" : Number(event.target.value)) : event.target.value)}
      placeholder={field.placeholder}
      helperText={help}
      disabled={disabled}
      required={field.required}
    />
  );
}

function visibleFor(field: ProviderField, values: Record<string, unknown>) {
  if (field.key === "access_token" || field.key === "username") return String(values.auth_type || "token") !== "ssh_key";
  if (field.key === "ssh_private_key") return String(values.auth_type || "token") === "ssh_key";
  return true;
}

export function TestResult({ outcome }: { outcome: TestOutcome | null }) {
  if (!outcome) return null;
  return <Banner severity={outcome.ok ? "success" : "error"}>{outcome.message}</Banner>;
}

/** The generic credential form every provider without a custom UI uses. */
export function ProviderForm({
  provider,
  view,
  canEdit,
  name = "default",
  onSaved,
  compact,
}: {
  provider: Provider;
  view?: ConnectionView;
  canEdit: boolean;
  name?: string;
  onSaved?: (view: ConnectionView, test: TestOutcome | null) => void;
  compact?: boolean;
}) {
  const [values, setValues] = useState<Record<string, unknown>>(() => Object.fromEntries(provider.fields.map((field) => [field.key, initialValue(field, view)])));
  const [clear, setClear] = useState<string[]>([]);
  const [advanced, setAdvanced] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outcome, setOutcome] = useState<TestOutcome | null>(null);
  const basic = provider.fields.filter((field) => !field.advanced && visibleFor(field, values));
  const extra = provider.fields.filter((field) => field.advanced && visibleFor(field, values));

  const changed = useMemo(() => {
    const out: Record<string, unknown> = {};
    for (const field of provider.fields) {
      const value = values[field.key];
      if (field.secret) {
        if (typeof value === "string" && value.trim()) out[field.key] = value.trim();
      } else if (value !== initialValue(field, view) || !view?.connected) {
        out[field.key] = value;
      }
    }
    return out;
  }, [values, provider.fields, view]);

  const missing = provider.fields.filter((field) => field.required && visibleFor(field, values) && !(field.secret ? secretState(view, field.key).set && !clear.includes(field.key) : false) && !String(values[field.key] ?? "").trim());

  const toast = useToast();
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setOutcome(null);
    try {
      const result = await platform.saveConnection(provider.id, changed, { clear, name });
      setOutcome(result.test);
      setClear([]);
      setValues((previous) => Object.fromEntries(provider.fields.map((field) => [field.key, field.secret ? "" : previous[field.key]])));
      toast(result.test && !result.test.ok ? "Saved, but the connection test failed" : "Connection saved", { tone: result.test && !result.test.ok ? "warning" : "success" });
      onSaved?.(result.connection, result.test);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const render = (field: ProviderField) => (
    <FieldInput
      key={field.key}
      field={field}
      value={values[field.key]}
      secret={clear.includes(field.key) ? { set: false, hint: "" } : secretState(view, field.key)}
      disabled={!canEdit || busy}
      onChange={(value) => setValues((previous) => ({ ...previous, [field.key]: value }))}
      onClear={() => setClear((previous) => [...previous, field.key])}
      // Voice and avatar models: the provider's own list, with the key typed here (if any) or the saved one.
      loadModels={field.kind === "model" ? async () => (await platform.listModels(provider.id, { values: changed, name })).models : undefined}
    />
  );

  return (
    <Box component="form" onSubmit={save} sx={{ display: "grid", gap: compact ? 1.75 : 2 }}>
      {basic.map(render)}
      {extra.length ? (
        <Box>
          <Link component="button" type="button" underline="none" onClick={() => setAdvanced((value) => !value)} sx={{ display: "inline-flex", alignItems: "center", gap: 0.5, fontSize: font.size.caption, color: color.muted, fontWeight: font.weight.medium }}>
            <ExpandMoreRoundedIcon sx={{ fontSize: 18, transform: advanced ? "rotate(180deg)" : "none", transition: "transform 0.2s" }} />
            {advanced ? "Hide advanced" : `Advanced (${extra.length})`}
          </Link>
          <Collapse in={advanced} unmountOnExit>
            <Box sx={{ display: "grid", gap: 2, mt: 2 }}>{extra.map(render)}</Box>
          </Collapse>
        </Box>
      ) : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      <TestResult outcome={outcome} />
      {canEdit ? (
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          <PillButton type="submit" disabled={busy || (!Object.keys(changed).length && !clear.length) || missing.length > 0} title={missing.length ? `Fill in ${missing.map((f) => f.label).join(", ")}` : undefined}>
            {busy ? "Saving and testing…" : view?.connected ? "Save and test" : "Connect"}
          </PillButton>
          {missing.length && !busy ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Needs {missing.map((f) => f.label).join(", ")}</Typography> : null}
        </Box>
      ) : (
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Only workspace admins can change connections.</Typography>
      )}
    </Box>
  );
}

type LlmProvider = { id: string; label: string; protocol: string; base_url: string; project: string; api_key: string; hint: string; clear_api_key?: boolean };
const ROUTES: { key: string; label: string; help: string }[] = [
  { key: "default", label: "Default", help: "Required. Briefings, PRDs, codebase answers, market watch and anything without its own group. Groups left empty use this model." },
  { key: "copilot", label: "Copilot", help: "Plans Jira changes; benefits from a strong reasoning model." },
  { key: "prototype", label: "Prototypes", help: "Writes React code; use a strong coding model." },
  // backend/app/services/workspace.py route_key_for: DOCS_SURFACES (PRDs use Default).
  { key: "docs", label: "Docs", help: "Release notes, release screenshots and other long-form writing." },
  { key: "marketing", label: "Marketing", help: "Campaigns, scripts and films." },
  { key: "sales", label: "Sales", help: "Sales section: reading evidence screenshots, deal understanding and outreach plans." },
];
const PRESETS: Record<string, { label: string; protocol: string; base_url: string }> = {
  openai: { label: "OpenAI", protocol: "openai", base_url: "https://api.openai.com/v1" },
  anthropic: { label: "Anthropic", protocol: "anthropic", base_url: "https://api.anthropic.com/v1" },
  openrouter: { label: "OpenRouter", protocol: "openai", base_url: "https://openrouter.ai/api/v1" },
  custom: { label: "Custom (OpenAI-compatible)", protocol: "openai", base_url: "" },
};

/** Model providers plus per-task routing. */
export function LlmForm({ view, canEdit, onSaved }: { view?: ConnectionView; canEdit: boolean; onSaved?: (view: ConnectionView, test: TestOutcome | null) => void }) {
  const config = (view?.config || {}) as { providers?: Record<string, { label: string; protocol: string; base_url: string; project?: string }>; routes?: Record<string, { provider: string; model: string }> };
  const hints = ((view?.secrets as { provider_keys?: Record<string, string> } | undefined)?.provider_keys || {}) as Record<string, string>;
  const [providers, setProviders] = useState<LlmProvider[]>(() =>
    Object.entries(config.providers || {}).map(([id, meta]) => ({ id, label: meta.label, protocol: meta.protocol, base_url: meta.base_url, project: meta.project || "", api_key: "", hint: hints[id] || "" })),
  );
  const [routes, setRoutes] = useState<Record<string, { provider: string; model: string }>>(() => Object.fromEntries(ROUTES.map((route) => [route.key, config.routes?.[route.key] || { provider: "", model: "" }])));
  // The Copilot route is never shown (Copilot was removed); marketing-only mode also hides Prototypes.
  // Hidden routes keep their saved values and are sent unchanged.
  const { marketingOnly } = useWorkspace();
  const shownRoutes = ROUTES.filter((route) => route.key !== "copilot" && !(marketingOnly && HIDDEN_LLM_ROUTES.has(route.key)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outcome, setOutcome] = useState<TestOutcome | null>(null);

  function add(preset: keyof typeof PRESETS) {
    const base = PRESETS[preset];
    let id = preset === "custom" ? "custom" : preset;
    let n = 2;
    while (providers.some((p) => p.id === id)) id = `${preset}-${n++}`;
    setProviders((list) => [...list, { id, label: base.label, protocol: base.protocol, base_url: base.base_url, project: "", api_key: "", hint: "" }]);
    if (!providers.length) setRoutes((current) => Object.fromEntries(Object.entries(current).map(([key, route]) => [key, { ...route, provider: route.provider || id }])));
  }

  function update(index: number, patch: Partial<LlmProvider>) {
    setProviders((list) => list.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  const toast = useToast();
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setOutcome(null);
    try {
      const payload = {
        providers: providers.map((p) => ({ id: p.id, label: p.label, protocol: p.protocol, base_url: p.base_url, project: p.project, ...(p.api_key.trim() ? { api_key: p.api_key.trim() } : {}), ...(p.clear_api_key ? { clear_api_key: true } : {}) })),
        routes,
      };
      const result = await platform.saveConnection("llm", payload);
      setOutcome(result.test);
      const nextHints = ((result.connection.secrets as { provider_keys?: Record<string, string> } | undefined)?.provider_keys || {}) as Record<string, string>;
      setProviders((list) => list.map((p) => ({ ...p, api_key: "", clear_api_key: false, hint: nextHints[p.id] || "" })));
      toast(result.test && !result.test.ok ? "Saved, but the connection test failed" : "Connection saved", { tone: result.test && !result.test.ok ? "warning" : "success" });
      onSaved?.(result.connection, result.test);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const disabled = !canEdit || busy;
  return (
    <Box component="form" onSubmit={save} sx={{ display: "grid", gap: 2.5 }}>
      <Box>
        <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, mb: 1 }}>Providers</Typography>
        <Box sx={{ display: "grid", gap: 1.5 }}>
          {providers.map((item, index) => (
            <Box key={item.id} sx={{ p: 1.75, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, display: "grid", gap: 1.5 }}>
              <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
                <TextField size="small" label="Name" value={item.label} onChange={(event) => update(index, { label: event.target.value })} disabled={disabled} sx={{ flex: 1 }} />
                <TextField select size="small" label="Protocol" value={item.protocol} onChange={(event) => update(index, { protocol: event.target.value })} disabled={disabled} sx={{ width: 150 }}>
                  <MenuItem value="openai">OpenAI API</MenuItem>
                  <MenuItem value="anthropic">Anthropic API</MenuItem>
                </TextField>
                {canEdit ? (
                  <Tooltip title="Remove provider">
                    <IconButton size="small" onClick={() => setProviders((list) => list.filter((_, i) => i !== index))} disabled={busy} aria-label={`Remove ${item.label}`}>
                      <DeleteOutlineRoundedIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                ) : null}
              </Box>
              <TextField size="small" label="Base URL" value={item.base_url} onChange={(event) => update(index, { base_url: event.target.value })} disabled={disabled} placeholder={item.protocol === "anthropic" ? "https://api.anthropic.com/v1" : "https://api.openai.com/v1"} />
              <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: item.protocol === "openai" ? "2fr 1fr" : "1fr" } }}>
                <TextField
                  size="small"
                  type="password"
                  label="API key"
                  value={item.api_key}
                  onChange={(event) => update(index, { api_key: event.target.value, clear_api_key: false })}
                  disabled={disabled}
                  autoComplete="new-password"
                  placeholder={item.hint && !item.clear_api_key ? `Saved · ${item.hint} — paste to replace` : "Paste key"}
                />
                {item.protocol === "openai" ? <TextField size="small" label="Project (optional)" value={item.project} onChange={(event) => update(index, { project: event.target.value })} disabled={disabled} /> : null}
              </Box>
            </Box>
          ))}
          {canEdit ? (
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
              {(Object.keys(PRESETS) as (keyof typeof PRESETS)[]).map((preset) => (
                <PillButton key={preset} variant="gray" size="small" startIcon={<AddRoundedIcon />} onClick={() => add(preset)} disabled={busy}>
                  {PRESETS[preset].label}
                </PillButton>
              ))}
            </Box>
          ) : null}
        </Box>
      </Box>
      {providers.length ? (
        <Box>
          <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, mb: 0.5 }}>Routing</Typography>
          <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 1.5 }}>
            Pick a provider and a model for each kind of work. The models come from each provider's own list, with your key.
            Default is required; a group left empty uses the Default model.
          </Typography>
          <Box sx={{ display: "grid", gap: 1.25 }}>
            {shownRoutes.map((route) => (
              <Box key={route.key} sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", sm: "130px 1fr 1.3fr" }, alignItems: "center" }}>
                <Tooltip title={route.help} placement="left">
                  <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium }}>{route.label}{route.key === "default" ? <Box component="span" aria-hidden sx={{ color: color.danger }}> *</Box> : null}</Typography>
                </Tooltip>
                <TextField select size="small" value={routes[route.key]?.provider || providers[0]?.id || ""} onChange={(event) => setRoutes((current) => ({ ...current, [route.key]: { ...current[route.key], provider: event.target.value } }))} disabled={disabled} slotProps={{ htmlInput: { "aria-label": `${route.label} provider` } }}>
                  {providers.map((p) => (
                    <MenuItem key={p.id} value={p.id}>
                      {p.label}
                    </MenuItem>
                  ))}
                </TextField>
                {(() => {
                  const providerId = routes[route.key]?.provider || providers[0]?.id || "";
                  const chosen = providers.find((p) => p.id === providerId);
                  // The list is read with the provider's saved key and URL, so a new or changed provider is saved first.
                  const savedProvider = config.providers?.[providerId];
                  const unsaved = !chosen || !savedProvider || savedProvider.base_url !== chosen.base_url || savedProvider.protocol !== chosen.protocol || Boolean(chosen.api_key.trim()) || !chosen.hint;
                  return (
                    <ModelPicker
                      key={`${route.key}-${providerId}`}
                      value={routes[route.key]?.model || ""}
                      onChange={(model) => setRoutes((current) => ({ ...current, [route.key]: { ...current[route.key], model } }))}
                      load={async () => (await platform.listModels("llm", { llm_provider: providerId })).models}
                      blocked={unsaved ? "Save and test the provider first to load its models." : ""}
                      required={route.key === "default"}
                      disabled={disabled}
                      ariaLabel={`${route.label} model`}
                    />
                  );
                })()}
              </Box>
            ))}
          </Box>
        </Box>
      ) : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      <TestResult outcome={outcome} />
      {canEdit ? (
        <Box>
          <PillButton type="submit" disabled={busy || !providers.length}>
            {busy ? "Saving and testing…" : "Save and test"}
          </PillButton>
        </Box>
      ) : null}
    </Box>
  );
}

/** Zoho needs an OAuth round trip after the client ID and secret are saved. */
export function CliqConnect({ view, redirectUri, canEdit }: { view?: ConnectionView; redirectUri: string; canEdit: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const ready = Boolean(view?.config?.client_id) && secretState(view, "client_secret").set;
  const authorized = secretState(view, "refresh_token").set;
  async function connect() {
    setBusy(true);
    setError("");
    try {
      const { url } = await platform.cliqAuthorize();
      // Only ever navigate to the Zoho sign-in page, never a `javascript:` or other scheme.
      if (new URL(url).protocol !== "https:") throw new Error("The Zoho sign-in address is not an https:// URL.");
      window.location.assign(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }
  return (
    <Box sx={{ p: 1.75, borderRadius: radii.lg, bgcolor: color.hoverFill, display: "grid", gap: 1.25 }}>
      <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>{authorized ? "Zoho account linked" : "Link your Zoho account"}</Typography>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
        Add this redirect URI to your Zoho server-based app, save the client ID and secret below, then connect.
      </Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, p: 1, borderRadius: radii.md, bgcolor: color.raised, border: `1px solid ${color.hairline}` }}>
        <Typography sx={{ fontSize: font.size.label, fontFamily: font.family.mono, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{redirectUri}</Typography>
        <Tooltip title={copied ? "Copied" : "Copy"}>
          <IconButton
            size="small"
            aria-label="Copy redirect URI"
            onClick={() => {
              void navigator.clipboard?.writeText(redirectUri);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1500);
            }}
          >
            <ContentCopyRoundedIcon sx={{ fontSize: 16 }} />
          </IconButton>
        </Tooltip>
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : null}
      {canEdit ? (
        <Box>
          <PillButton variant={authorized ? "gray" : "filled"} onClick={connect} disabled={!ready || busy} endIcon={<OpenInNewRoundedIcon />}>
            {busy ? "Opening Zoho…" : authorized ? "Reconnect with Zoho" : "Connect with Zoho"}
          </PillButton>
        </Box>
      ) : null}
    </Box>
  );
}

/** What each Google integration reads, shown above its Connect button. */
const GOOGLE_READS: Record<string, string> = {
  google_calendar: "Loop reads your primary calendar (read only) once a day and logs meetings with prospects on the matching Sales opportunity. Calls already logged from Fireflies are not repeated.",
  gmail: "Loop reads your mailbox (read only) only when someone refreshes a Sales opportunity's sources: emails with that deal's people. It can never send, change or delete mail.",
};

/** Google Calendar and Gmail: tokens come only from Google's sign-in (nothing to type). Calendar uses the server's
 *  OAuth client; Gmail the workspace's own Google sign-in app. */
export function GoogleCalendarConnect({ provider, view, canEdit }: { provider: Provider; view?: ConnectionView; canEdit: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const unavailable = provider.unavailable || "";
  const linked = Boolean(view?.connected) && secretState(view, "refresh_token").set;
  const account = String(view?.verified?.account || view?.config?.email || "");
  async function connect() {
    setBusy(true);
    setError("");
    try {
      const { url } = await platform.googleAuthorize(provider.id);
      // Only ever navigate to Google's own sign-in page.
      const target = new URL(url);
      if (target.protocol !== "https:" || target.hostname !== "accounts.google.com") throw new Error("The Google sign-in address is not on accounts.google.com.");
      window.location.assign(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }
  return (
    <Box sx={{ p: 1.75, borderRadius: radii.lg, bgcolor: color.hoverFill, display: "grid", gap: 1.25 }}>
      <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>
        {linked ? `Google account linked${account ? `: ${account}` : ""}` : "Link your Google account"}
      </Typography>
      <Typography sx={{ fontSize: font.size.caption, color: color.text }}>
        {GOOGLE_READS[provider.id] || "Loop reads this Google account (read only)."}
      </Typography>
      {unavailable ? <Banner severity="info">{unavailable}</Banner> : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      {canEdit ? (
        <Box>
          <PillButton variant={linked ? "gray" : "filled"} onClick={connect} disabled={Boolean(unavailable) || busy} endIcon={<OpenInNewRoundedIcon />}>
            {busy ? "Opening Google…" : linked ? "Reconnect with Google" : "Connect with Google"}
          </PillButton>
        </Box>
      ) : null}
    </Box>
  );
}

/** The workspace's own Google sign-in app: the steps in Google Cloud and the redirect address to register. */
export function GoogleAppSetup({ redirectUri }: { redirectUri: string }) {
  const [copied, setCopied] = useState(false);
  const steps = [
    "In Google Cloud (your company's project), open APIs & Services → OAuth consent screen and choose Internal.",
    "Enable the Gmail API (APIs & Services → Library → Gmail API).",
    "Create credentials → OAuth client ID → Web application, and add the redirect URI below.",
    "Paste the client ID and secret here and save. Then each member connects their own Gmail in Personal.",
  ];
  return (
    <Box sx={{ p: 1.75, borderRadius: radii.lg, bgcolor: color.hoverFill, display: "grid", gap: 1.25 }}>
      <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>Set up once for the whole workspace</Typography>
      <Box component="ol" sx={{ m: 0, pl: 2.5, display: "grid", gap: 0.5, fontSize: font.size.caption, color: color.text }}>
        {steps.map((step) => <li key={step}>{step}</li>)}
      </Box>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>An Internal app serves only your own Google Workspace accounts, so Google needs no review. Loop never sees anyone's password.</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, p: 1, borderRadius: radii.md, bgcolor: color.raised, border: `1px solid ${color.hairline}` }}>
        <Typography sx={{ fontSize: font.size.label, fontFamily: font.family.mono, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{redirectUri}</Typography>
        <Tooltip title={copied ? "Copied" : "Copy"}>
          <IconButton size="small" aria-label="Copy redirect URI" onClick={() => { void navigator.clipboard?.writeText(redirectUri).then(() => setCopied(true)); }}>
            <ContentCopyRoundedIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </Box>
    </Box>
  );
}

export function ConnectionMeta({ view }: { view?: ConnectionView }) {
  if (!view?.connected) return null;
  return (
    <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", fontSize: font.size.caption, color: color.muted }}>
      <ToneChip tone={connectionTone(view)} size="sm" />
      {view.last_verified_at ? <Tooltip title={absoluteTime(view.last_verified_at)}><span>Verified {relativeTime(view.last_verified_at)}</span></Tooltip> : <span>Never verified</span>}
      {view.updated_by ? <span>Updated by {view.updated_by}</span> : null}
    </Box>
  );
}
