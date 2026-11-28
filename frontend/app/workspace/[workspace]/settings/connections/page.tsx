"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import ArrowForwardRoundedIcon from "@mui/icons-material/ArrowForwardRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import OpenInNewRoundedIcon from "@mui/icons-material/OpenInNewRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Chip from "@mui/material/Chip";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { CliqConnect, ConnectionMeta, GoogleAppSetup, GoogleCalendarConnect, LlmForm, ProviderForm, ProviderMark, TestResult, connectionTone } from "@/app/workspace/[workspace]/settings/connections/provider-form";
import { OPTIONAL_PROVIDERS } from "@/app/marketing-mode";
import { usePlatform } from "@/app/platform-state";
import { Banner, LoadingBlock, PageBody, PageHeader, PillButton, SideDrawer, StatusChip, useConfirm } from "@/app/ui";
import { ToneChip, relativeTime } from "@/app/ui/platform";
import { color, font, motion, radii, shadow } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { platform, type ConnectionArea, type ConnectionView, type ConnectionsResponse, type Provider, type TestOutcome } from "@/lib/platform";

const OPTIONAL_TONE = { label: "Optional", color: color.muted, fill: color.hoverFill };
const UNAVAILABLE_TONE = { label: "Not available yet", color: color.muted, fill: color.hoverFill };
/** Providers connected by an OAuth round trip, and what the return banner calls them. */
const OAUTH_RETURNS: Record<string, { name: string; via: string }> = {
  cliq: { name: "Zoho Cliq", via: "Zoho" },
  google_calendar: { name: "Google Calendar", via: "Google" },
  gmail: { name: "Gmail", via: "Google" },
};

/** The page's sections, in order: the business areas first. Providers carry their `area`; older APIs are grouped by category. */
const AREAS: { id: ConnectionArea; label: string; description: string; marketingOnly?: string }[] = [
  { id: "sales", label: "Sales", description: "For the Sales section: where deals and calls come from." },
  { id: "marketing", label: "Marketing", description: "For launch content: voices, narration and avatar video." },
  { id: "shared", label: "General", description: "Used by both Sales and Marketing: AI models, Google Drive, Docs and Sheets, and email." },
  { id: "product", label: "Product", description: "For the product modules: Jira, Cliq and Git.", marketingOnly: "Optional: no marketing pipeline needs them." },
];

/** Who an integration belongs to: set once for everyone, or each member's own. */
type Scope = "organization" | "personal";
const SCOPES: { id: Scope; label: string; description: string }[] = [
  { id: "organization", label: "Organization-wide", description: "Set once for the whole workspace by an owner or admin, and used by everyone's work. Saved keys show only as hints." },
  { id: "personal", label: "Personal", description: "Yours alone: each member connects their own account, and nobody else, admins included, can use it." },
];
const scopeOf = (provider: Provider): Scope => (provider.personal ? "personal" : "organization");
const AREA_BY_CATEGORY: Record<string, ConnectionArea> = {
  AI: "shared", Documents: "shared", Delivery: "shared",
  Voice: "marketing", Video: "marketing",
  CRM: "sales", Sales: "sales", Meetings: "sales", Calls: "sales", Calendar: "sales",
  "Work tracking": "product", Chat: "product", Code: "product",
};

function providerArea(provider: Provider): ConnectionArea {
  if (provider.area && AREAS.some((area) => area.id === provider.area)) return provider.area;
  if (["hubspot", "fireflies", "google_calendar", "gmail", "google_app"].includes(provider.id)) return "sales";
  return AREA_BY_CATEGORY[provider.category] || "shared";
}

const connectedFirst = (a: Provider, b: Provider) => Number(b.connections.some((c) => c.connected)) - Number(a.connections.some((c) => c.connected));

function primaryView(provider: Provider): ConnectionView | undefined {
  return provider.connections.find((c) => c.name === "default") || provider.connections[0];
}

function ProviderCard({ provider, onOpen, optional = false }: { provider: Provider; onOpen: () => void; optional?: boolean }) {
  const connected = provider.connections.filter((c) => c.connected);
  const view = primaryView(provider);
  // Marketing-only mode: Jira, Cliq and email feed only hidden modules, so they are optional, never errors.
  const working = Boolean(view?.connected && view.status === "connected");
  const tone = provider.unavailable && !view?.connected ? UNAVAILABLE_TONE : optional && !working ? OPTIONAL_TONE : provider.multiple ? (connected.length ? { ...connectionTone(connected.find((c) => c.status === "error") || connected[0]), label: connected.some((c) => c.status === "error") ? "Needs attention" : `${connected.length} credential${connected.length === 1 ? "" : "s"}` } : connectionTone(undefined)) : connectionTone(view);
  return (
    <ButtonBase
      onClick={onOpen}
      sx={{
        display: "flex",
        flexDirection: "column",
        alignItems: "stretch",
        textAlign: "left",
        gap: 1.5,
        p: 2.25,
        borderRadius: radii.xl,
        border: `1px solid ${view?.status === "error" && !optional ? color.dangerLine : color.hairline}`,
        bgcolor: color.raised,
        transition: `border-color 0.2s ${motion.ease}, transform 0.35s ${motion.ease}, box-shadow 0.25s ${motion.ease}`,
        "&:hover": { borderColor: color.hairlineHover, transform: "translateY(-2px)", boxShadow: shadow.hover },
        "&:focus-visible": { outline: `2px solid ${color.ink}`, outlineOffset: 2 },
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
        <ProviderMark id={provider.id} name={provider.name} />
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, letterSpacing: "-0.01em" }}>{provider.name}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{provider.category} · {provider.personal ? "Yours" : "Organization"}</Typography>
        </Box>
        <ArrowForwardRoundedIcon sx={{ fontSize: 18, color: color.muted }} />
      </Box>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.5, flex: 1 }}>{provider.description}</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        <ToneChip tone={tone} size="sm" />
        {view?.last_verified_at && !provider.multiple ? <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>Verified {relativeTime(view.last_verified_at)}</Typography> : null}
      </Box>
      {provider.used_by.length ? (
        <Typography sx={{ fontSize: font.size.micro, color: color.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          Used by {provider.used_by.slice(0, 3).join(", ")}
          {provider.used_by.length > 3 ? ` +${provider.used_by.length - 3}` : ""}
        </Typography>
      ) : null}
    </ButtonBase>
  );
}

function ConnectionActions({ provider, view, canEdit, onChange }: { provider: Provider; view?: ConnectionView; canEdit: boolean; onChange: () => void }) {
  const confirm = useConfirm();
  const [busy, setBusy] = useState<"" | "test" | "remove">("");
  const [outcome, setOutcome] = useState<TestOutcome | null>(null);
  const [error, setError] = useState("");
  if (!view?.connected || !canEdit) return null;
  return (
    <Box sx={{ display: "grid", gap: 1 }}>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        <PillButton
          variant="gray"
          size="small"
          disabled={Boolean(busy)}
          onClick={async () => {
            setBusy("test");
            setError("");
            try {
              setOutcome(await platform.testConnection(provider.id, view.name));
              onChange();
            } catch (err) {
              setError(err instanceof Error ? err.message : String(err));
            } finally {
              setBusy("");
            }
          }}
        >
          {busy === "test" ? "Testing…" : "Test connection"}
        </PillButton>
      </Box>
      <TestResult outcome={outcome} />
      {error ? <Banner severity="error">{error}</Banner> : null}
      {view.status === "error" && view.last_error && !outcome ? <Banner severity="error">{view.last_error}</Banner> : null}
      {/* AC-4590: the destructive action sits apart from Test connection, in its own danger zone. */}
      <Box sx={{ mt: 2, pt: 2, borderTop: `1px solid ${color.dangerLine}`, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
        <Box sx={{ flex: 1, minWidth: 200 }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>Danger zone</Typography>
          <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Removes the saved credentials. Pipelines that need it pause until you connect it again.</Typography>
        </Box>
      <PillButton
        variant="danger"
        size="small"
        disabled={Boolean(busy)}
        onClick={async () => {
          if (!(await confirm({ title: `Disconnect ${provider.name}${view.name !== "default" ? ` (${view.name})` : ""}?`, body: "Its saved credentials are removed. Pipelines that need it pause until you connect it again.", confirmLabel: "Disconnect", destructive: true }))) return;
          setBusy("remove");
          setError("");
          try {
            await platform.disconnect(provider.id, view.name);
            onChange();
          } catch (err) {
            setError(err instanceof Error ? err.message : String(err));
          } finally {
            setBusy("");
          }
        }}
      >
        {busy === "remove" ? "Disconnecting…" : "Disconnect"}
      </PillButton>
      </Box>
    </Box>
  );
}

function ProviderSheet({ provider, data, onClose, onChange }: { provider: Provider; data: ConnectionsResponse; onClose: () => void; onChange: () => void }) {
  const canEdit = provider.can_edit ?? data.can_edit;
  const view = primaryView(provider);
  const [adding, setAdding] = useState("");
  const [selected, setSelected] = useState<string>(() => (provider.multiple ? provider.connections.find((c) => c.connected)?.name || "" : "default"));
  const credentials = provider.connections.filter((c) => c.connected);
  const current = provider.multiple ? provider.connections.find((c) => c.name === selected && c.connected) : view;
  const formKey = `${provider.id}:${selected}:${current?.updated_at || "new"}`;

  return (
    <Box sx={{ display: "grid", gap: 2.5 }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5 }}>
        <ProviderMark id={provider.id} name={provider.name} size={44} />
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography component="h2" sx={{ fontSize: font.size.title, fontWeight: font.weight.semibold, letterSpacing: "-0.02em" }}>
            {provider.name}
          </Typography>
          <Typography sx={{ fontSize: font.size.caption, color: color.muted, mt: 0.25 }}>{provider.description}</Typography>
        </Box>
        <IconButton onClick={onClose} aria-label="Close" size="small">
          <CloseRoundedIcon fontSize="small" />
        </IconButton>
      </Box>
      {provider.help_url ? (
        <Link href={provider.help_url} target="_blank" rel="noreferrer" sx={{ fontSize: font.size.caption, display: "inline-flex", alignItems: "center", gap: 0.5, width: "fit-content" }}>
          Where to find these credentials <OpenInNewRoundedIcon sx={{ fontSize: 14 }} />
        </Link>
      ) : null}

      {provider.multiple ? (
        <Box sx={{ display: "grid", gap: 1 }}>
          <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>Credentials</Typography>
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            {credentials.map((c) => (
              <Chip key={c.name} label={c.name} onClick={() => setSelected(c.name)} variant={selected === c.name ? "filled" : "outlined"} color={selected === c.name ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
            ))}
            {canEdit ? <Chip icon={<AddRoundedIcon />} label="Add credential" onClick={() => setSelected("")} variant={selected === "" ? "filled" : "outlined"} sx={{ borderRadius: radii.md }} /> : null}
          </Box>
          {selected === "" && canEdit ? (
            <TextField size="small" label="Credential name" value={adding} onChange={(event) => setAdding(event.target.value.replace(/[^a-zA-Z0-9_-]/g, "-").toLowerCase())} placeholder="e.g. main or deploy-key" helperText="Repositories pick a credential by this name." />
          ) : null}
        </Box>
      ) : null}

      {provider.personal ? (
        <Banner severity="info">
          This is your own {provider.name}: only {providerArea(provider) === "sales" ? "your own Sales syncs" : "your board, briefing and messages"} use it, and no one else in the workspace can see it.
        </Banner>
      ) : null}
      {current ? <ConnectionMeta view={current} /> : null}
      {provider.id === "cliq" ? <CliqConnect view={view} redirectUri={data.cliq_redirect_uri} canEdit={canEdit} /> : null}
      {provider.id === "google_app" && data.google_app_redirect_uri ? <GoogleAppSetup redirectUri={data.google_app_redirect_uri} /> : null}

      {provider.custom_ui === "google_oauth" ? (
        // Tokens come only from Google's sign-in: no form to type them into.
        <GoogleCalendarConnect provider={provider} view={view} canEdit={canEdit} />
      ) : !canEdit && !current?.connected ? (
        <Banner severity="info">Ask a workspace admin to connect {provider.name}.</Banner>
      ) : provider.custom_ui === "llm" ? (
        // Members see the saved values read-only; keys only as redacted hints.
        <LlmForm key={formKey} view={view} canEdit={canEdit} onSaved={onChange} />
      ) : (
        <ProviderForm
          key={formKey}
          provider={provider}
          view={current}
          canEdit={canEdit && (!provider.multiple || selected !== "" || Boolean(adding.trim()))}
          name={provider.multiple ? selected || adding.trim() || "default" : "default"}
          onSaved={(saved) => {
            if (provider.multiple) {
              setSelected(saved.name);
              setAdding("");
            }
            onChange();
          }}
        />
      )}

      <ConnectionActions key={`${formKey}:actions`} provider={provider} view={current} canEdit={canEdit} onChange={onChange} />

      {provider.used_by.length ? (
        <Box sx={{ pt: 1, borderTop: `1px solid ${color.hairline}` }}>
          <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: color.muted, mb: 1, textTransform: "uppercase", letterSpacing: "0.06em" }}>Used by</Typography>
          <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
            {provider.used_by.map((name) => (
              <Chip key={name} size="small" label={name} variant="outlined" sx={{ borderRadius: radii.md }} />
            ))}
          </Box>
        </Box>
      ) : null}
      {provider.category === "Code" ? (
        <PillButton variant="gray" href="/settings/repositories" endIcon={<ArrowForwardRoundedIcon />} sx={{ justifySelf: "start" }}>
          Manage repositories
        </PillButton>
      ) : null}
    </Box>
  );
}

/** AC-4590: connection health at a glance, above the cards. */
function HealthSummary({ providers }: { providers: Provider[] }) {
  const views = providers.flatMap((p) => p.connections.filter((c) => c.connected || c.status === "error"));
  const attention = views.filter((c) => c.status === "error" || c.status === "incomplete").length;
  const healthy = views.filter((c) => c.status === "connected").length;
  const unverified = views.filter((c) => c.status === "untested").length;
  const notConnected = providers.filter((p) => !p.connections.some((c) => c.connected)).length;
  return (
    <Box role="status" aria-label="Connection health" sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", mb: 2 }}>
      <StatusChip dot tone="success" label={`${healthy} connected`} />
      {attention ? <StatusChip dot tone="danger" label={`${attention} need${attention === 1 ? "s" : ""} attention`} /> : null}
      {unverified ? <StatusChip dot tone="warning" label={`${unverified} not verified`} /> : null}
      <StatusChip dot tone="default" label={`${notConnected} not connected`} />
    </Box>
  );
}

function ConnectionsHub() {
  const router = useRouter();
  const path = usePathname() || "/settings/connections";
  const params = useSearchParams();
  const { reloadPipelines } = usePlatform();
  const { marketingOnly, salesEnabled } = useWorkspace();
  const [data, setData] = useState<ConnectionsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [area, setArea] = useState<"all" | ConnectionArea>("all");
  const scopeParam = params.get("scope") === "personal" ? "personal" : "organization";
  const openId = params.get("provider") || "";
  const oauthReturn = OAUTH_RETURNS[openId];
  const oauthResult = oauthReturn ? params.get("status") : null;
  const oauthMessage = params.get("message") || "";

  const load = useCallback(async () => {
    try {
      setData(await platform.connections());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const setOpen = (id: string) => {
    const next = new URLSearchParams(params.toString());
    if (id) next.set("provider", id);
    else next.delete("provider");
    next.delete("status");
    next.delete("message");
    router.replace(`${path}${next.toString() ? `?${next}` : ""}`, { scroll: false });
  };

  // Sales connections leave the page when the workspace's Sales section is off.
  const allProviders = useMemo(() => (data?.providers || []).filter((p) => salesEnabled || providerArea(p) !== "sales"), [data, salesEnabled]);
  // A ?provider= link opens that integration on its own tab (organization-wide or personal).
  const linked = allProviders.find((p) => p.id === openId);
  const scope: Scope = linked ? scopeOf(linked) : scopeParam;
  const setScope = (next: Scope) => {
    const query = new URLSearchParams(params.toString());
    if (next === "personal") query.set("scope", "personal");
    else query.delete("scope");
    query.delete("provider");
    setArea("all");
    router.replace(`${path}${query.toString() ? `?${query}` : ""}`, { scroll: false });
  };
  const providers = useMemo(() => allProviders.filter((p) => scopeOf(p) === scope), [allProviders, scope]);
  const areas = useMemo(() => AREAS.filter((item) => providers.some((p) => providerArea(p) === item.id)), [providers]);
  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return providers.filter((p) => (area === "all" || providerArea(p) === area) && (!needle || `${p.name} ${p.category} ${providerArea(p)} ${p.description} ${p.used_by.join(" ")}`.toLowerCase().includes(needle)));
  }, [providers, query, area]);
  const scopeCounts = (id: Scope) => {
    const list = allProviders.filter((p) => scopeOf(p) === id);
    return { total: list.length, connected: list.filter((p) => p.connections.some((c) => c.connected)).length };
  };
  const readOnlyOrg = scope === "organization" && providers.length > 0 && providers.every((p) => p.can_edit === false);
  const sections = areas.map((item) => ({ ...item, providers: visible.filter((p) => providerArea(p) === item.id).sort(connectedFirst) })).filter((item) => item.providers.length);
  const open = allProviders.find((p) => p.id === openId) || null;
  const failing = providers.filter((p) => p.connections.some((c) => c.status === "error") && !(marketingOnly && OPTIONAL_PROVIDERS.has(p.id)));

  async function changed() {
    await load();
    void reloadPipelines();
  }

  return (
    <PageBody>
      <PageHeader
        title="Connections"
        subtitle={marketingOnly
          ? "Every service Loop connects to, in one place. Keys are encrypted and never shown again after saving. Jira, Cliq and email are optional: no marketing pipeline needs them."
          : "Every service Loop connects to, in one place. Keys are encrypted and never shown again after saving."}
      />
      {oauthReturn && oauthResult === "connected" ? <Banner severity="success">{oauthReturn.name} is connected.</Banner> : null}
      {oauthReturn && oauthResult === "error" ? <Banner severity="error">{oauthReturn.via} did not finish connecting{oauthMessage ? `: ${oauthMessage}` : "."}</Banner> : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      {data ? <HealthSummary providers={data.providers.filter((p) => !(marketingOnly && OPTIONAL_PROVIDERS.has(p.id)))} /> : null}
      {failing.length ? (
        <Banner severity="warning">
          {failing.map((p) => p.name).join(", ")} {failing.length === 1 ? "needs" : "need"} attention. Pipelines that rely on {failing.length === 1 ? "it" : "them"} will fail until the credential is fixed.
        </Banner>
      ) : null}
      <Tabs value={scope} onChange={(_, value: Scope) => setScope(value)} aria-label="Who the integrations belong to" variant="scrollable" allowScrollButtonsMobile
        sx={{ mb: 1.5, borderBottom: `1px solid ${color.hairline}` }}>
        {SCOPES.map((item) => {
          const count = scopeCounts(item.id);
          return <Tab key={item.id} value={item.id} label={data ? `${item.label} · ${count.connected}/${count.total}` : item.label} />;
        })}
      </Tabs>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 2.5 }}>{SCOPES.find((item) => item.id === scope)?.description}</Typography>
      {readOnlyOrg ? <Banner severity="info">You can see these integrations but not change them. Ask an owner or admin.</Banner> : null}
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", mb: 3 }}>
        <TextField
          size="small"
          placeholder="Search services"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          sx={{ width: { xs: "100%", sm: 260 } }}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon fontSize="small" /></InputAdornment> }, htmlInput: { "aria-label": "Search services" } }}
        />
        <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
          {[{ id: "all" as const, label: "All" }, ...areas].map((item) => (
            <Chip key={item.id} label={item.label} onClick={() => setArea(item.id)} variant={area === item.id ? "filled" : "outlined"} color={area === item.id ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
          ))}
        </Box>
      </Box>
      {!data ? (
        <LoadingBlock rows={3} height={140} label="Loading integrations" />
      ) : (
        <>
          {sections.map((section) => {
            const connected = section.providers.filter((p) => p.connections.some((c) => c.connected)).length;
            return (
              <Box component="section" key={section.id} sx={{ mb: 4 }}>
                <Typography variant="h3" sx={{ mb: 0.5 }}>
                  {section.label} <Box component="span" sx={{ color: color.muted, fontWeight: font.weight.medium }}>· {connected} of {section.providers.length} connected</Box>
                </Typography>
                <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 1.5 }}>{(marketingOnly && section.marketingOnly) || section.description}</Typography>
                <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0,1fr))", xl: "repeat(3, minmax(0,1fr))" } }}>
                  {section.providers.map((provider) => (
                    <ProviderCard key={provider.id} provider={provider} onOpen={() => setOpen(provider.id)} optional={marketingOnly && OPTIONAL_PROVIDERS.has(provider.id)} />
                  ))}
                </Box>
              </Box>
            );
          })}
          {!visible.length ? <Typography sx={{ color: color.muted, fontSize: font.size.body }}>{query.trim() ? `No services match “${query}”.` : scope === "personal" ? "No personal integrations in this area." : "No organization-wide integrations in this area."}</Typography> : null}
        </>
      )}
      <SideDrawer open={Boolean(open)} onClose={() => setOpen("")} width={{ xs: "100%", sm: 520 }}>
        {open && data ? <ProviderSheet key={open.id} provider={open} data={data} onClose={() => setOpen("")} onChange={changed} /> : null}
      </SideDrawer>
    </PageBody>
  );
}

export default function ConnectionsPage() {
  return (
    <Suspense fallback={<PageBody><LoadingBlock rows={3} height={140} /></PageBody>}>
      <ConnectionsHub />
    </Suspense>
  );
}
