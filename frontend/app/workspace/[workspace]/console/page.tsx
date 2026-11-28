"use client";

import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import Switch from "@mui/material/Switch";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Banner, EmptyState, LoadingBlock, PageBody, PageHeader, PillButton, Segmented, StatusChip, useConfirm, useToast } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { workspacePath } from "@/lib/workspace-path";
import { platform, type DbQueryLogRow, type DbQueryResult, type InternalUser, type InternalWorkspace, type ServerSetting, type SignupRules as SignupRulesData } from "@/lib/platform";

function bytes(n: number): string {
  if (!n) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  return `${(n / 1024 ** i).toFixed(i ? 1 : 0)} ${units[i]}`;
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));
const cell = { fontSize: font.size.caption, py: 1, borderColor: color.hairline } as const;
const head = { ...cell, fontWeight: font.weight.semibold, color: color.muted, whiteSpace: "nowrap" } as const;

function CreateWorkspace({ onCreated }: { onCreated: () => void }) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [email, setEmail] = useState("");
  const [marketingOnly, setMarketingOnly] = useState(false);
  const [salesEnabled, setSalesEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const create = async () => {
    setBusy(true);
    setStatus(null);
    try {
      const made = await platform.internal.createWorkspace({ name, slug, owner_email: email, marketing_only: marketingOnly, sales_enabled: salesEnabled });
      const modes = [marketingOnly ? "in marketing-only mode" : "", salesEnabled ? "" : "without the Sales section"].filter(Boolean).join(", ");
      setStatus({ ok: true, text: `Created /${made.slug}${modes ? ` ${modes}` : ""}. ${email} has been invited as owner.` });
      setName("");
      setSlug("");
      setEmail("");
      setMarketingOnly(false);
      setSalesEnabled(true);
      onCreated();
    } catch (err) {
      setStatus({ ok: false, text: message(err) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Box component="form" onSubmit={(e) => { e.preventDefault(); void create(); }} sx={{ display: "grid", gap: 1.5, p: 2, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
      <Typography sx={{ fontWeight: font.weight.semibold, fontSize: font.size.bodyLg }}>Create a workspace</Typography>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Creates the workspace and emails the owner an invitation (7 days); they own the workspace when they accept it.</Typography>
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", md: "1fr 1fr 1.3fr auto" }, alignItems: "start" }}>
        <TextField size="small" label="Name" value={name} onChange={(e) => setName(e.target.value)} required />
        <TextField size="small" label="Address" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-"))} placeholder="acme" required helperText={slug ? `/workspace/${slug}` : " "} />
        <TextField size="small" label="Owner email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <PillButton type="submit" disabled={busy || !name.trim() || !slug.trim() || !email.trim()}>{busy ? "Creating…" : "Create"}</PillButton>
      </Box>
      <FormControlLabel
        control={<Checkbox size="small" checked={marketingOnly} onChange={(e) => setMarketingOnly(e.target.checked)} />}
        label={<Typography sx={{ fontSize: font.size.caption }}>Marketing-only mode: hide the product-management modules (briefing, Jira, Cliq, Codebase, Prototypes, PRDs, Roadmap, Avatar videos). You can change this later.</Typography>}
      />
      <FormControlLabel
        control={<Checkbox size="small" checked={salesEnabled} onChange={(e) => setSalesEnabled(e.target.checked)} />}
        label={<Typography sx={{ fontSize: font.size.caption }}>Sales section: Opportunities, Tasks and Settings → Sales. You can change this later.</Typography>}
      />
      {status ? <Banner severity={status.ok ? "success" : "error"}>{status.text}</Banner> : null}
    </Box>
  );
}

function Workspaces({ canManage }: { canManage: boolean }) {
  const confirm = useConfirm();
  const [rows, setRows] = useState<InternalWorkspace[] | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState<number | null>(null);
  const load = useCallback(() => {
    platform.internal.overview().then((data) => setRows(data.workspaces)).catch((err) => setError(message(err)));
  }, []);
  // Marketing-only mode hides the product-management modules in that workspace; nothing is deleted.
  const setMode = async (w: InternalWorkspace, on: boolean) => {
    const verb = on ? "Turn on marketing-only mode" : "Turn off marketing-only mode";
    const effect = on
      ? "Its members will no longer see the briefing, Jira, Cliq, Codebase, Prototypes, PRDs, Roadmap, Avatar videos or People. Nothing is deleted."
      : "Every module comes back as it was.";
    if (!(await confirm({ title: `${verb} for ${w.name}?`, body: `/${w.slug}: ${effect}`, confirmLabel: on ? "Turn on" : "Turn off" }))) return;
    setSaving(w.id);
    setError("");
    try {
      const saved = await platform.internal.setMarketingOnly(w.id, on);
      setRows((current) => (current || []).map((row) => (row.id === w.id ? { ...row, marketing_only: saved.marketing_only } : row)));
    } catch (err) {
      setError(message(err));
    } finally {
      setSaving(null);
    }
  };
  // The Sales section (Opportunities, Tasks, Settings → Sales) in that workspace; nothing is deleted.
  const setSales = async (w: InternalWorkspace, on: boolean) => {
    const effect = on ? "Its members will see Opportunities, Tasks and Settings → Sales." : "Its members will no longer see Opportunities, Tasks or Settings → Sales, and the Sales API is closed. Nothing is deleted.";
    if (!(await confirm({ title: `${on ? "Turn on" : "Turn off"} Sales for ${w.name}?`, body: `/${w.slug}: ${effect}`, confirmLabel: on ? "Turn on" : "Turn off" }))) return;
    setSaving(w.id);
    setError("");
    try {
      const saved = await platform.internal.setSalesEnabled(w.id, on);
      setRows((current) => (current || []).map((row) => (row.id === w.id ? { ...row, sales_enabled: saved.sales_enabled ?? on } : row)));
    } catch (err) {
      setError(message(err));
    } finally {
      setSaving(null);
    }
  };
  useEffect(load, [load]);
  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (rows || []).filter((w) => !needle || `${w.name} ${w.slug} ${w.owners.join(" ")}`.toLowerCase().includes(needle));
  }, [rows, query]);
  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      {canManage ? <CreateWorkspace onCreated={load} /> : null}
      {error ? <Banner severity="error">{error}</Banner> : null}
      <TextField size="small" placeholder="Search workspaces" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ maxWidth: 320 }} />
      {!rows ? <LoadingBlock rows={3} height={48} label="Loading workspaces" /> : !visible.length ? <EmptyState>No workspaces.</EmptyState> : (
        <Box sx={{ overflowX: "auto", border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                {["Workspace", "Owners", "Members", "Sign-up answers", "Last active", "AI tokens (30 d)", "Drive storage", "Created", "Marketing-only", "Sales", ""].map((label) => <TableCell key={label} sx={head}>{label}</TableCell>)}
              </TableRow>
            </TableHead>
            <TableBody>
              {visible.map((w) => (
                <TableRow key={w.id} hover>
                  <TableCell sx={cell}>
                    <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{w.name}{w.internal ? " · internal" : ""}</Typography>
                    <Typography sx={{ fontSize: font.size.label, color: color.muted }}>/{w.slug}</Typography>
                  </TableCell>
                  <TableCell sx={cell}>{w.owners.join(", ") || (w.invited_owner ? `Invited: ${w.invited_owner}` : "—")}</TableCell>
                  <TableCell sx={cell}>{w.members}</TableCell>
                  <TableCell sx={{ ...cell, minWidth: 200 }}>
                    {w.signup && (w.signup.role || w.signup.company_size) ? (
                      <>
                        <Typography sx={{ fontSize: font.size.caption }}>{[w.signup.role, w.signup.company_size].filter(Boolean).join(" · ")}</Typography>
                        {w.signup.reasons?.length ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{w.signup.reasons.join(", ")}</Typography> : null}
                        {w.signup.heard_from ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Heard from: {w.signup.heard_from}</Typography> : null}
                      </>
                    ) : "—"}
                  </TableCell>
                  <TableCell sx={cell}>{w.last_seen_at ? relativeTime(w.last_seen_at) : "—"}</TableCell>
                  <TableCell sx={cell}>{w.tokens_30d ? w.tokens_30d.toLocaleString() : "—"}</TableCell>
                  <TableCell sx={cell}>{bytes(w.storage_bytes)}</TableCell>
                  <TableCell sx={cell}>{w.created_at ? relativeTime(w.created_at) : "—"}</TableCell>
                  <TableCell sx={cell}>
                    {w.internal ? "—" : (
                      <Switch
                        size="small"
                        checked={w.marketing_only}
                        disabled={!canManage || saving === w.id}
                        onChange={(e) => void setMode(w, e.target.checked)}
                        slotProps={{ input: { "aria-label": `Marketing-only mode for ${w.name}` } }}
                      />
                    )}
                  </TableCell>
                  <TableCell sx={cell}>
                    {w.internal ? "—" : (
                      <Switch
                        size="small"
                        checked={w.sales_enabled !== false}
                        disabled={!canManage || saving === w.id}
                        onChange={(e) => void setSales(w, e.target.checked)}
                        slotProps={{ input: { "aria-label": `Sales section for ${w.name}` } }}
                      />
                    )}
                  </TableCell>
                  <TableCell sx={cell}>
                    {w.internal || !canManage ? null : (
                      // AC-4628: the only way into a customer workspace for staff (internal owners and admins). A full
                      // load: requests then carry this workspace; the visit is recorded in both audit logs.
                      <PillButton size="small" variant="gray" onClick={() => window.location.assign(workspacePath(w.slug))}>Open as support</PillButton>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Box>
      )}
    </Box>
  );
}

function Users() {
  const [rows, setRows] = useState<InternalUser[] | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    platform.internal.users().then((data) => setRows(data.users)).catch((err) => setError(message(err)));
  }, []);
  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (rows || []).filter((u) => !needle || `${u.email} ${u.name} ${u.workspaces.map((w) => w.workspace).join(" ")}`.toLowerCase().includes(needle));
  }, [rows, query]);
  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      {error ? <Banner severity="error">{error}</Banner> : null}
      <TextField size="small" placeholder="Search people or workspaces" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ maxWidth: 320 }} />
      {!rows ? <LoadingBlock rows={3} height={48} label="Loading users" /> : !visible.length ? <EmptyState>No users.</EmptyState> : (
        <Box sx={{ overflowX: "auto", border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
          <Table size="small">
            <TableHead>
              <TableRow>{["Person", "Workspaces", "Last active", "Joined"].map((label) => <TableCell key={label} sx={head}>{label}</TableCell>)}</TableRow>
            </TableHead>
            <TableBody>
              {visible.map((u) => (
                <TableRow key={u.id} hover>
                  <TableCell sx={cell}>
                    <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{u.name || u.email}</Typography>
                    <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{u.email}</Typography>
                  </TableCell>
                  <TableCell sx={cell}>{u.workspaces.map((w) => `${w.workspace} (${w.role})`).join(", ") || "—"}</TableCell>
                  <TableCell sx={cell}>{u.last_seen_at ? relativeTime(u.last_seen_at) : "—"}</TableCell>
                  <TableCell sx={cell}>{u.created_at ? relativeTime(u.created_at) : "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Box>
      )}
    </Box>
  );
}

function DbConsole() {
  const [state, setState] = useState<{ configured: boolean; max_rows: number; history: DbQueryLogRow[] } | null>(null);
  const [sql, setSql] = useState("select id, slug, name, created_at from workspaces order by id");
  const [result, setResult] = useState<DbQueryResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    platform.internal.db().then(setState).catch((err) => setError(message(err)));
  }, []);
  useEffect(load, [load]);
  const run = async () => {
    setBusy(true);
    setError("");
    try {
      setResult(await platform.internal.query(sql));
    } catch (err) {
      setResult(null);
      setError(message(err));
    } finally {
      setBusy(false);
      load();
    }
  };
  if (!state) return error ? <Banner severity="error">{error}</Banner> : <LoadingBlock rows={2} height={80} label="Loading DB console" />;
  if (!state.configured) {
    return <Banner severity="info">The DB console is off. Set READONLY_DATABASE_URL on the server to a Postgres login that can only SELECT (secret columns revoked).</Banner>;
  }
  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
        Read-only: one SELECT at a time, at most {state.max_rows.toLocaleString()} rows, 30 second timeout. Keys and connection secrets cannot be read. Every query is logged.
      </Typography>
      <TextField
        multiline
        minRows={4}
        value={sql}
        onChange={(e) => setSql(e.target.value)}
        onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") void run(); }}
        slotProps={{ htmlInput: { spellCheck: false, "aria-label": "SQL query", style: { fontFamily: font.family.mono, fontSize: font.size.caption } } }}
      />
      <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
        <PillButton onClick={() => void run()} disabled={busy || !sql.trim()}>{busy ? "Running…" : "Run"}</PillButton>
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Ctrl/⌘ + Enter</Typography>
        {result ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{result.row_count} rows · {result.duration_ms} ms{result.truncated ? " · truncated" : ""}</Typography> : null}
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : null}
      {result ? (
        <Box sx={{ overflow: "auto", maxHeight: 480, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>{result.columns.map((c) => <TableCell key={c} sx={head}>{c}</TableCell>)}</TableRow>
            </TableHead>
            <TableBody>
              {result.rows.map((row, i) => (
                <TableRow key={i} hover>
                  {row.map((value, j) => (
                    <TableCell key={j} sx={{ ...cell, fontFamily: font.family.mono, fontSize: font.size.label, maxWidth: 360, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={value === null ? "NULL" : String(typeof value === "object" ? JSON.stringify(value) : value)}>
                      {value === null ? <Box component="span" sx={{ color: color.muted }}>NULL</Box> : typeof value === "object" ? JSON.stringify(value) : String(value)}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Box>
      ) : null}
      <Box>
        <Typography sx={{ fontWeight: font.weight.semibold, fontSize: font.size.body, mb: 1 }}>Recent queries</Typography>
        {state.history.length ? (
          <Box sx={{ display: "grid", gap: 0.75 }}>
            {state.history.slice(0, 20).map((h) => (
              <Box key={h.id} component="button" type="button" onClick={() => setSql(h.sql)} sx={{ textAlign: "left", border: `1px solid ${color.hairline}`, borderRadius: radii.md, bgcolor: color.raised, p: 1, cursor: "pointer", font: "inherit", color: color.text }}>
                <Typography sx={{ fontFamily: font.family.mono, fontSize: font.size.label, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{h.sql}</Typography>
                <Typography sx={{ fontSize: font.size.micro, color: h.status === "ok" ? color.muted : color.danger }}>
                  {h.email} · {h.status}{h.status === "ok" ? ` · ${h.row_count} rows · ${h.duration_ms} ms` : h.error ? ` · ${h.error}` : ""} · {h.created_at ? relativeTime(h.created_at) : ""}
                </Typography>
              </Box>
            ))}
          </Box>
        ) : <EmptyState>No queries yet.</EmptyState>}
      </Box>
    </Box>
  );
}

function DomainList({ title, domains }: { title: string; domains: string[] }) {
  return (
    <Box component="details" sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md, bgcolor: color.raised, p: 1.25 }}>
      <Box component="summary" sx={{ cursor: "pointer", fontSize: font.size.caption, fontWeight: font.weight.semibold, color: color.text }}>
        {title} ({domains.length})
      </Box>
      <Typography sx={{ mt: 1, fontFamily: font.family.mono, fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{domains.join(", ")}</Typography>
    </Box>
  );
}

/** AC-4621: which email domains cannot sign up. Internal admins and owners add domains here, without a deploy. */
function SignupRules({ canManage }: { canManage: boolean }) {
  const toast = useToast();
  const [rules, setRules] = useState<SignupRulesData | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const show = (data: SignupRulesData) => {
    setRules(data);
    setText(data.extra.join("\n"));
  };
  useEffect(() => {
    platform.internal.signupRules().then(show).catch((err) => setError(message(err)));
  }, []);
  const domains = text.split(/[\s,]+/).map((d) => d.trim()).filter(Boolean);
  const changed = rules ? domains.join("\n") !== rules.extra.join("\n") : false;
  const save = async () => {
    setBusy(true);
    try {
      const saved = await platform.internal.saveSignupRules(domains);
      show(saved);
      toast(`Saved. ${saved.extra.length} extra blocked domain${saved.extra.length === 1 ? "" : "s"}.`, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  };
  if (!rules) return error ? <Banner severity="error">{error}</Banner> : <LoadingBlock rows={2} height={80} label="Loading sign-up rules" />;
  return (
    <Box sx={{ display: "grid", gap: 2, maxWidth: 760 }}>
      <Typography sx={{ fontSize: font.size.body, color: color.text }}>
        Only company emails can sign up and create a workspace. Personal and temporary email domains are refused, with their subdomains
        (for example <Box component="code">mail.yahoo.com</Box>). People with these addresses can still join a workspace when an owner or admin invites them.
      </Typography>
      <Box sx={{ display: "grid", gap: 1, p: 2, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
        <Typography sx={{ fontWeight: font.weight.semibold, fontSize: font.size.bodyLg }}>Extra blocked domains</Typography>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
          One domain per line. Applies at once, and on every server within a minute. Domains already in the built-in lists are not stored again.
        </Typography>
        <TextField
          multiline
          minRows={4}
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={!canManage || busy}
          placeholder={"freemail.example\nanother-provider.example"}
          slotProps={{ htmlInput: { spellCheck: false, "aria-label": "Extra blocked domains", style: { fontFamily: font.family.mono, fontSize: font.size.caption } } }}
        />
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
          {canManage ? <PillButton onClick={() => void save()} disabled={busy || !changed}>{busy ? "Saving…" : "Save"}</PillButton> : null}
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
            {canManage ? "" : "Only internal admins and owners can change this. "}
            {rules.updated_at ? `Last changed ${relativeTime(rules.updated_at)}.` : "Not changed yet."}
          </Typography>
        </Box>
      </Box>
      <DomainList title="Built-in: personal email providers" domains={rules.personal} />
      <DomainList title="Built-in: temporary (throwaway) inboxes" domains={rules.disposable} />
    </Box>
  );
}

const SOURCE: Record<ServerSetting["source"], [string, "success" | "default" | "warning"]> = {
  console: ["Console", "success"], env: ["Server env", "default"], default: ["Default", "default"],
};

function ServerSettingRow({ item, canManage, canSecrets, onSaved }: { item: ServerSetting; canManage: boolean; canSecrets: boolean; onSaved: (next: ServerSetting[]) => void }) {
  const toast = useToast();
  const [value, setValue] = useState(item.secret ? "" : String(item.value ?? ""));
  const [busy, setBusy] = useState(false);
  useEffect(() => setValue(item.secret ? "" : String(item.value ?? "")), [item]);
  const editable = canManage && (!item.secret || canSecrets);
  const changed = item.secret ? value.trim() !== "" : value !== String(item.value ?? "");
  const [label, tone] = SOURCE[item.source];
  async function run(action: () => Promise<{ settings: ServerSetting[] }>, done: string) {
    setBusy(true);
    try {
      onSaved((await action()).settings);
      toast(done, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Box sx={{ display: "grid", gap: 1, py: 1.5, borderBottom: `1px solid ${color.hairline}` }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <Typography sx={{ fontWeight: font.weight.semibold, fontSize: font.size.body }}>{item.label}</Typography>
        <StatusChip label={label} tone={tone} />
        <Typography component="code" sx={{ fontFamily: font.family.mono, fontSize: font.size.label, color: color.muted }}>{item.key.toUpperCase()}</Typography>
      </Box>
      {item.help ? <Typography sx={{ fontSize: font.size.caption, color: color.muted, maxWidth: 760 }}>{item.help}</Typography> : null}
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        <TextField size="small" sx={{ flex: "1 1 320px", maxWidth: 560 }} type={item.secret ? "password" : item.kind === "number" ? "number" : "text"}
          value={value} onChange={(e) => setValue(e.target.value)} disabled={!editable || busy} autoComplete="off"
          placeholder={item.secret ? (item.set ? "Set. Enter a new value to replace it." : "Not set") : ""}
          slotProps={{ htmlInput: { "aria-label": item.label, spellCheck: false } }} />
        {editable ? (
          <PillButton size="small" disabled={busy || !changed} onClick={() => run(() => platform.internal.saveServerSetting(item.key, value.trim()), `${item.label} saved. Every server uses it within a minute.`)}>Save</PillButton>
        ) : null}
        {editable && item.source === "console" ? (
          <PillButton size="small" variant="text" disabled={busy} onClick={() => run(() => platform.internal.clearServerSetting(item.key), `${item.label}: the server's own value applies again.`)}>Use server value</PillButton>
        ) : null}
      </Box>
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
        {item.source === "console" && item.updated_at ? `Changed ${relativeTime(item.updated_at)}${item.updated_by ? ` by ${item.updated_by}` : ""}.` : null}
        {item.source === "console" && item.env_set ? " Overrides the value in the server's environment; “Use server value” brings that back." : null}
        {item.secret && !canSecrets ? " Only internal owners and admins change secrets." : ""}
      </Typography>
    </Box>
  );
}

function ServerSettings({ canManage, canSecrets }: { canManage: boolean; canSecrets: boolean }) {
  const toast = useToast();
  const [items, setItems] = useState<ServerSetting[] | null>(null);
  const [error, setError] = useState("");
  const [testing, setTesting] = useState("");
  useEffect(() => {
    platform.internal.serverSettings().then((r) => setItems(r.settings)).catch((err) => setError(message(err)));
  }, []);
  if (!items) return error ? <Banner severity="error">{error}</Banner> : <LoadingBlock rows={3} height={80} label="Loading server settings" />;
  const groups = Array.from(new Set(items.map((i) => i.group)));
  async function test(key: string) {
    setTesting(key);
    try {
      const result = await platform.internal.testServerSetting(key);
      toast(result.message, { tone: result.ok ? "success" : "error" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setTesting("");
    }
  }
  return (
    <Box sx={{ display: "grid", gap: 2.5, maxWidth: 900 }}>
      <Typography sx={{ fontSize: font.size.body, color: color.text }}>
        Settings every server of this install reads, changed here without a deploy. A value saved here wins; without one the server&apos;s own
        environment value applies. An empty value saved here also wins: it turns that setting off on every server. Secrets are stored encrypted and never
        shown again. Database, encryption and sign-in keys stay in the server&apos;s environment.
      </Typography>
      {groups.map((group) => {
        const rows = items.filter((i) => i.group === group);
        const testKey = rows.find((r) => r.test)?.key;
        return (
          <Box key={group} sx={{ p: 2, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, bgcolor: color.raised }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, justifyContent: "space-between", flexWrap: "wrap" }}>
              <Typography component="h2" sx={{ fontWeight: font.weight.semibold, fontSize: font.size.bodyLg }}>{group}</Typography>
              {testKey && canManage ? (
                <PillButton size="small" variant="gray" loading={testing === testKey} onClick={() => test(testKey)}>Test</PillButton>
              ) : null}
            </Box>
            {rows.map((item) => <ServerSettingRow key={item.key} item={item} canManage={canManage} canSecrets={canSecrets} onSaved={setItems} />)}
          </Box>
        );
      })}
    </Box>
  );
}

/** The internal console: every workspace and user, workspace creation and the read-only DB console. */
export default function ConsolePage() {
  const { me } = useWorkspace();
  const allowed = me?.internal || [];
  const [tab, setTab] = useState("workspaces");
  if (!me) return <PageBody><LoadingBlock rows={3} height={60} /></PageBody>;
  if (!allowed.length) return <PageBody><EmptyState>The internal console is only available in the internal workspace.</EmptyState></PageBody>;
  const tabs = [
    { id: "workspaces", label: "Workspaces" },
    { id: "users", label: "Users" },
    { id: "signup", label: "Sign-up rules" },
    { id: "server", label: "Server settings" },
    ...(allowed.includes("internal.db") ? [{ id: "db", label: "DB console" }] : []),
  ];
  return (
    <PageBody wide>
      <PageHeader title="Internal console" subtitle="Every workspace on this install. Open one to support it with your internal role." />
      <Box sx={{ mb: 2.5, maxWidth: 560 }}>
        <Segmented value={tab} onChange={setTab} options={tabs} />
      </Box>
      {tab === "workspaces" ? <Workspaces canManage={allowed.includes("internal.manage")} />
        : tab === "users" ? <Users />
        : tab === "signup" ? <SignupRules canManage={allowed.includes("internal.manage")} />
        : tab === "server" ? <ServerSettings canManage={allowed.includes("internal.manage")} canSecrets={allowed.includes("internal.secrets")} />
        : <DbConsole />}
    </PageBody>
  );
}
