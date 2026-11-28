"use client";

import DarkModeOutlinedIcon from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlinedIcon from "@mui/icons-material/LightModeOutlined";
import LogoutRoundedIcon from "@mui/icons-material/LogoutRounded";
import SettingsBrightnessOutlinedIcon from "@mui/icons-material/SettingsBrightnessOutlined";
import SettingsOutlinedIcon from "@mui/icons-material/SettingsOutlined";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Divider from "@mui/material/Divider";
import ListItemIcon from "@mui/material/ListItemIcon";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useColorScheme } from "@mui/material/styles";
import NextLink from "next/link";
import { useState } from "react";
import { AppDialog, Banner, PillButton } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { useWsHref } from "@/lib/paths";
import { platform } from "@/lib/platform";
import { workspacePath } from "@/lib/workspace-path";
import { nativeAuth, setWorkspaceCookie } from "@/lib/session";
import { signOut } from "@/lib/auth";

/** Workspace avatars: a flat tile from a curated, accessible set (white initials pass 4.5:1 on each). */
const MARK_TONES = ["#1b1a1f", "#3d4fd1", "#0f7f74", "#b83d16", "#6c4bc4", "#1e6b45", "#8a5a00", "#2f5f8a"];

function toneFor(seed: string) {
  let h = 0;
  for (const char of seed) h = (h * 31 + char.charCodeAt(0)) % 9973;
  return MARK_TONES[h % MARK_TONES.length];
}

export function WorkspaceMark({ name, slug, size = 32 }: { name: string; slug: string; size?: number }) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase())
    .join("") || "W";
  return (
    <Box
      aria-hidden
      sx={{
        width: size,
        height: size,
        borderRadius: `${Math.round(size * 0.25)}px`,
        flexShrink: 0,
        display: "grid",
        placeItems: "center",
        color: "#ffffff",
        fontSize: Math.round(size * 0.38),
        fontWeight: font.weight.semibold,
        letterSpacing: "-0.01em",
        bgcolor: toneFor(slug || name),
      }}
    >
      {initials}
    </Box>
  );
}

const TIMEZONES = ["UTC", "Asia/Kolkata", "Europe/London", "Europe/Berlin", "America/New_York", "America/Chicago", "America/Los_Angeles", "Asia/Singapore", "Asia/Dubai", "Australia/Sydney"];

export function CreateWorkspaceDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    } catch {
      return "UTC";
    }
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError("");
    try {
      const ws = await platform.createWorkspace(name.trim(), timezone);
      setWorkspaceCookie(ws.slug);
      window.location.assign(workspacePath(ws.slug, "/onboarding"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  const zones = TIMEZONES.includes(timezone) ? TIMEZONES : [timezone, ...TIMEZONES];
  return (
    <AppDialog open={open} onClose={onClose} title="Create a workspace" titleId="create-workspace-title">
      <Box component="form" onSubmit={create} sx={{ display: "grid", gap: 2, mt: 1 }}>
        <Typography sx={{ fontSize: font.size.body, color: color.muted }}>
          A workspace keeps its own connections, repositories, pipelines and data. Use one per product or team.
        </Typography>
        <TextField autoFocus label="Workspace name" placeholder="Acme Analytics" value={name} onChange={(event) => setName(event.target.value)} size="small" fullWidth />
        <TextField select label="Timezone" value={timezone} onChange={(event) => setTimezone(event.target.value)} size="small" fullWidth helperText="Schedules and briefings run on this clock.">
          {zones.map((zone) => (
            <MenuItem key={zone} value={zone}>
              {zone}
            </MenuItem>
          ))}
        </TextField>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1 }}>
          <PillButton variant="text" onClick={onClose} disabled={busy}>
            Cancel
          </PillButton>
          <PillButton type="submit" disabled={busy || !name.trim()}>
            {busy ? "Creating…" : "Create and set up"}
          </PillButton>
        </Box>
      </Box>
    </AppDialog>
  );
}

/**
 * The workspace this session opened. It is not a switcher: a workspace is chosen once per sign-in on the
 * Enter page, so opening another one means signing out and entering its address (see UserMenu).
 */
export function WorkspaceIdentity({ collapsed = false }: { collapsed?: boolean }) {
  const { me } = useWorkspace();
  const current = me?.workspace;
  const label = current?.name || "Workspace";
  const sub = current?.product_name || (me ? me.role_label || me.role : "Loading…");
  const block = (
    <Box
      sx={{
        width: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: collapsed ? "center" : "flex-start",
        gap: 1.25,
        p: collapsed ? 0.5 : 1,
        minWidth: 0,
        borderRadius: radii.lg,
        border: collapsed ? "1px solid transparent" : `1px solid ${color.hairline}`,
        bgcolor: collapsed ? "transparent" : color.raised,
        boxSizing: "border-box",
      }}
    >
      <WorkspaceMark name={label} slug={current?.slug || ""} size={collapsed ? 32 : 30} />
      {collapsed ? null : (
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography component="p" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, lineHeight: 1.3, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{label}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted, lineHeight: 1.3, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{sub}</Typography>
        </Box>
      )}
    </Box>
  );
  return collapsed ? (
    <Tooltip title={label} placement="right">
      <Box tabIndex={0} aria-label={`Workspace: ${label}`} sx={{ borderRadius: radii.lg }}>{block}</Box>
    </Tooltip>
  ) : (
    <Box aria-label={`Workspace: ${label}`}>{block}</Box>
  );
}

function SignOutItem({ onDone }: { onDone: () => void }) {
  return (
    <MenuItem
      onClick={() => {
        onDone();
        void signOut();
      }}
      sx={{ py: 1 }}
    >
      <ListItemIcon>
        <LogoutRoundedIcon fontSize="small" />
      </ListItemIcon>
      Sign out
    </MenuItem>
  );
}

export function AppearanceToggle() {
  const { mode, setMode } = useColorScheme();
  return (
    <ToggleButtonGroup
      exclusive
      size="small"
      value={mode || "light"}
      onChange={(_, next) => next && setMode(next)}
      aria-label="Appearance"
      sx={{ "& .MuiToggleButton-root": { px: 1, py: 0.5 } }}
    >
      <ToggleButton value="light" aria-label="Light">
        <LightModeOutlinedIcon sx={{ fontSize: 16 }} />
      </ToggleButton>
      <ToggleButton value="dark" aria-label="Dark">
        <DarkModeOutlinedIcon sx={{ fontSize: 16 }} />
      </ToggleButton>
      <ToggleButton value="system" aria-label="Match system">
        <SettingsBrightnessOutlinedIcon sx={{ fontSize: 16 }} />
      </ToggleButton>
    </ToggleButtonGroup>
  );
}

export function UserMenu({ collapsed = false }: { collapsed?: boolean }) {
  const { me, roleLabel } = useWorkspace();
  const toHref = useWsHref();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const name = me?.user.name || me?.user.email?.split("@")[0] || "You";
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase())
    .join("");
  const avatar = (
    <Avatar src={me?.user.avatar_url || undefined} sx={{ width: 28, height: 28, fontSize: font.size.label, fontWeight: font.weight.semibold, bgcolor: color.ink, color: color.onInk }}>
      {initials}
    </Avatar>
  );
  return (
    <>
      <ButtonBase
        onClick={(event) => setAnchor(event.currentTarget)}
        aria-label="Account and appearance"
        aria-haspopup="menu"
        sx={{ width: "100%", display: "flex", alignItems: "center", justifyContent: collapsed ? "center" : "flex-start", gap: 1.25, p: 0.75, borderRadius: radii.lg, textAlign: "left", "&:hover": { bgcolor: color.hoverFill } }}
      >
        {avatar}
        {collapsed ? null : (
          <Box sx={{ minWidth: 0, flex: 1 }}>
            <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{name}</Typography>
            <Typography sx={{ fontSize: font.size.micro, color: color.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {me ? `${roleLabel} · ${me.workspace.name}` : "Loading…"}
            </Typography>
          </Box>
        )}
      </ButtonBase>
      <Menu
        anchorEl={anchor}
        open={Boolean(anchor)}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "top", horizontal: "left" }}
        transformOrigin={{ vertical: "bottom", horizontal: "left" }}
        slotProps={{ paper: { sx: { minWidth: 250, mb: 0.5, borderRadius: radii.lg } } }}
      >
        <Box sx={{ px: 2, pt: 1, pb: 1.25 }}>
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{name}</Typography>
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{me?.user.email}</Typography>
        </Box>
        <Divider />
        <Box sx={{ px: 2, py: 1.25, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 2 }}>
          <Typography sx={{ fontSize: font.size.caption }}>Appearance</Typography>
          <AppearanceToggle />
        </Box>
        <Divider />
        <MenuItem component={NextLink} href={toHref("/settings")} onClick={() => setAnchor(null)} sx={{ py: 1 }}>
          <ListItemIcon>
            <SettingsOutlinedIcon fontSize="small" />
          </ListItemIcon>
          Settings
        </MenuItem>
        {nativeAuth ? <SignOutItem onDone={() => setAnchor(null)} /> : null}
        {nativeAuth ? (
          <Typography sx={{ px: 2, pt: 0.5, pb: 1, maxWidth: 260, fontSize: font.size.label, lineHeight: 1.45, color: color.muted }}>
            To open another workspace, sign out, sign in again and enter its address.
          </Typography>
        ) : null}
      </Menu>
    </>
  );
}
