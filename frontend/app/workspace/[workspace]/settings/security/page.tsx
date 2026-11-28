"use client";

import KeyRoundedIcon from "@mui/icons-material/KeyRounded";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import VisibilityOffOutlinedIcon from "@mui/icons-material/VisibilityOffOutlined";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState, type ElementType } from "react";
import { SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, EmptyState, LoadMore, LoadingBlock, PillButton, useConfirm } from "@/app/ui";
import { absoluteTime, relativeTime } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { platform, type AuditEvent } from "@/lib/platform";
import { authApi } from "@/lib/auth";

const ACTIONS: Record<string, string> = {
  "connection.saved": "Updated a connection",
  "connection.removed": "Disconnected",
  "connection.oauth": "Linked an account",
  "pipeline.updated": "Changed a pipeline",
  "repository.saved": "Saved a repository",
  "repository.removed": "Removed a repository",
  "profile.saved": "Edited the product profile",
  "brand.uploaded": "Uploaded a brand asset",
  "brand.removed": "Removed a brand asset",
  "person.added": "Added a person",
  "person.updated": "Edited a person",
  "person.archived": "Archived a person",
  "member.role": "Changed a role",
  "member.removed": "Removed a member",
  "member.invited": "Invited a member",
  "role.created": "Created a role",
  "role.updated": "Edited a role",
  "role.deleted": "Deleted a role",
};

const FILTERS = [
  { id: "", label: "All" },
  { id: "connection", label: "Connections" },
  { id: "pipeline", label: "Pipelines" },
  { id: "repository", label: "Repositories" },
  { id: "member", label: "Access" },
  { id: "profile", label: "Profile & brand" },
  { id: "person", label: "People" },
];

function describe(event: AuditEvent): string {
  const detail = event.detail || {};
  const fields = Array.isArray(detail.fields) ? (detail.fields as string[]) : [];
  if (event.action === "member.role" && detail.role) return `→ ${String(detail.label || detail.role)}`;
  if (event.action === "pipeline.updated") {
    const parts = Object.entries(detail).map(([key, value]) => (key === "settings" ? "settings" : `${key.replace(/_/g, " ")} ${typeof value === "boolean" ? (value ? "on" : "off") : String(value)}`));
    return parts.join(", ");
  }
  if (fields.length) return fields.map((f) => f.replace(/_/g, " ")).join(", ");
  return "";
}

function Fact({ Icon, title, body }: { Icon: ElementType; title: string; body: string }) {
  return (
    <Box sx={{ display: "flex", gap: 1.25, alignItems: "flex-start" }}>
      <Box sx={{ width: 32, height: 32, borderRadius: radii.md, display: "grid", placeItems: "center", bgcolor: color.hoverFill, flexShrink: 0 }}>
        <Icon sx={{ fontSize: 18, color: color.muted }} />
      </Box>
      <Box>
        <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{title}</Typography>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.5, mt: 0.25 }}>{body}</Typography>
      </Box>
    </Box>
  );
}

/** Ends every session of this account, this device too (e.g. after a lost laptop). */
function SessionsCard() {
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function endAll() {
    if (!(await confirm({ title: "Sign out of all devices?", body: "Every session of this account ends, including this one. You sign in again here.", confirmLabel: "Sign out everywhere", destructive: true }))) return;
    setBusy(true);
    setError("");
    try {
      await authApi.logoutAll();
      window.location.assign("/sign-in");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Your sessions" description="Lost a device, or signed in on a shared computer? End every session of your account at once.">
      <Box>
        <PillButton variant="gray" disabled={busy} onClick={() => void endAll()}>{busy ? "Signing out…" : "Sign out of all devices"}</PillButton>
        {error ? <Typography sx={{ mt: 0.75, fontSize: font.size.caption, color: color.danger }}>{error}</Typography> : null}
      </Box>
    </SettingsCard>
  );
}

export default function SecuritySettings() {
  const { me, hasRole } = useWorkspace();
  const admin = hasRole("admin");
  const native = me?.auth_mode === "native";
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");

  const [nextEvents, setNextEvents] = useState<number | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  useEffect(() => {
    if (!admin) return;
    platform
      .audit()
      .then((data) => { setEvents(data.events); setNextEvents(data.next_offset ?? null); })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [admin]);
  async function loadMore() {
    if (nextEvents === null) return;
    setLoadingMore(true);
    try {
      const data = await platform.audit(nextEvents);
      setEvents((current) => [...(current || []), ...data.events]);
      setNextEvents(data.next_offset ?? null);
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); } finally { setLoadingMore(false); }
  }

  const visible = useMemo(
    () => (events || []).filter((e) => !filter || e.action.startsWith(filter) || (filter === "profile" && e.action.startsWith("brand"))),
    [events, filter],
  );

  return (
    <SettingsPage subtitle="How this workspace protects credentials, and a record of who changed what.">
      <SettingsCard title="Credentials">
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "repeat(3, minmax(0,1fr))" } }}>
          <Fact Icon={KeyRoundedIcon} title="A key per workspace" body="Secrets are encrypted with this workspace's own data key, which is itself encrypted by the server's master key." />
          <Fact Icon={VisibilityOffOutlinedIcon} title="Write-only in the browser" body="After saving, keys are never sent back. Connections show only that a value is set and its last few characters." />
          <Fact Icon={LockOutlinedIcon} title={native ? "Signed-in sessions" : "Single-user mode"} body={native ? "Every request carries a verified session that ends after 4 hours without use, and each workspace only sees its own data." : "This server trusts whoever can reach it. Set AUTH_MODE=native before exposing it to the internet."} />
        </Box>
      </SettingsCard>

      {native ? <SessionsCard /> : null}

      <SettingsCard title="Activity" description={admin ? "Changes to connections, pipelines, repositories, the profile and access. Pipeline runs are in Run history." : undefined}>
        {!admin ? (
          <Typography sx={{ fontSize: font.size.body, color: color.muted }}>Only owners and admins can see workspace activity.</Typography>
        ) : (
          <>
            <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
              {FILTERS.map((item) => (
                <Chip key={item.id || "all"} label={item.label} onClick={() => setFilter(item.id)} variant={filter === item.id ? "filled" : "outlined"} color={filter === item.id ? "primary" : "default"} sx={{ borderRadius: radii.md }} />
              ))}
            </Box>
            {error ? <Banner severity="error">{error}</Banner> : null}
            {!events ? (
              <LoadingBlock rows={6} height={44} />
            ) : visible.length ? (
              <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
                {visible.map((event, index) => {
                  const extra = describe(event);
                  return (
                    <Box component="li" key={event.id} sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "minmax(0,1fr) 140px" }, gap: { xs: 0.25, sm: 1.5 }, px: 1.75, py: 1.1, borderTop: index ? `1px solid ${color.hairline}` : "none" }}>
                      <Box sx={{ minWidth: 0 }}>
                        <Typography sx={{ fontSize: font.size.body }}>
                          <Box component="span" sx={{ fontWeight: font.weight.semibold }}>{event.actor || "System"}</Box> {(ACTIONS[event.action] || event.action).toLowerCase()}{" "}
                          <Box component="span" sx={{ fontFamily: font.family.mono, fontSize: font.size.caption }}>{event.target}</Box>
                        </Typography>
                        {extra ? <Typography sx={{ fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{extra}</Typography> : null}
                      </Box>
                      <Typography title={absoluteTime(event.at)} sx={{ fontSize: font.size.caption, color: color.muted, textAlign: { sm: "right" } }}>
                        {relativeTime(event.at)}
                      </Typography>
                    </Box>
                  );
                })}
              </Box>
            ) : (
              <EmptyState>{events.length ? "Nothing in this category yet." : "No changes recorded yet."}</EmptyState>
            )}
            {events ? <LoadMore hasMore={nextEvents !== null} loading={loadingMore} onClick={() => void loadMore()} label="Load older changes" /> : null}
          </>
        )}
      </SettingsCard>
    </SettingsPage>
  );
}
