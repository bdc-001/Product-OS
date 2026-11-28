"use client";

import AddRoundedIcon from "@mui/icons-material/AddRounded";
import Box from "@mui/material/Box";
import ListSubheader from "@mui/material/ListSubheader";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { useEffect, useId, useState } from "react";
import { accessSummary, LEVEL_LABELS, LEVELS, sectionLevel, type CatalogueSection, type Level } from "@/app/access";
import { SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { AppDialog, Banner, LoadingBlock, PillButton, StatusChip, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { platform, type RoleInput, type RoleKey, type RolesResponse, type WorkspaceRole } from "@/lib/platform";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** The level picker: No access / View / Edit / Manage. Arrow keys and Tab reach every option. */
function LevelPicker({ value, onChange, label, disabled }: { value: Level | ""; onChange: (level: Level) => void; label: string; disabled?: boolean }) {
  return (
    <ToggleButtonGroup
      exclusive
      size="small"
      value={value || null}
      onChange={(_, next: Level | null) => next && onChange(next)}
      aria-label={label}
      disabled={disabled}
      sx={{ width: { xs: "100%", sm: "auto" }, flexShrink: 0, "& .MuiToggleButton-root": { flex: { xs: 1, sm: "0 0 auto" }, px: { xs: 0.5, sm: 1.25 }, whiteSpace: "nowrap" } }}
    >
      {LEVELS.map((level) => (
        <ToggleButton key={level} value={level} aria-label={`${label}: ${LEVEL_LABELS[level]}`}>
          {LEVEL_LABELS[level]}
        </ToggleButton>
      ))}
    </ToggleButtonGroup>
  );
}

export type RoleDraft = { key?: RoleKey; name: string; description: string; access: Record<string, Level> };

/** Every module at `none`, then the given levels. */
function fullAccess(catalogue: CatalogueSection[], access: Partial<Record<string, Level>> = {}): Record<string, Level> {
  return Object.fromEntries(catalogue.flatMap((section) => section.modules.map((module) => [module.id, access[module.id] || "none"])));
}

/** Create or edit a custom role: a name, a description and a level per module, grouped by section. */
export function RoleEditor({ draft, catalogue, onClose, onSaved }: { draft: RoleDraft | null; catalogue: CatalogueSection[]; onClose: () => void; onSaved: (role: WorkspaceRole) => void }) {
  const toast = useToast();
  const titleId = useId();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [access, setAccess] = useState<Record<string, Level>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!draft) return;
    setName(draft.name);
    setDescription(draft.description);
    setAccess(fullAccess(catalogue, draft.access));
    setError("");
    setBusy(false);
  }, [draft, catalogue]);

  const editing = Boolean(draft?.key);
  const anyAccess = Object.values(access).some((level) => level !== "none");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return setError("Name the role.");
    if (!anyAccess) return setError("Give the role access to at least one module (View or more).");
    setBusy(true);
    setError("");
    const body: RoleInput = { name: name.trim(), description: description.trim(), access };
    try {
      const role = draft?.key ? await platform.updateRole(draft.key, body) : await platform.createRole(body);
      toast(editing ? `${role.label} saved` : `${role.label} created`, { tone: "success" });
      onSaved(role);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <AppDialog
      open={Boolean(draft)}
      onClose={onClose}
      titleId={titleId}
      maxWidth="md"
      title={editing ? `Edit ${draft?.name || "role"}` : "New role"}
      actions={
        <>
          <PillButton variant="text" onClick={onClose} disabled={busy}>
            Cancel
          </PillButton>
          <PillButton type="submit" form="role-editor" disabled={busy || !name.trim() || !anyAccess}>
            {busy ? "Saving…" : editing ? "Save role" : "Create role"}
          </PillButton>
        </>
      }
    >
      <Box component="form" id="role-editor" onSubmit={save} noValidate sx={{ display: "grid", gap: 2, pt: 1, minWidth: 0 }}>
        {error ? <Banner severity="error">{error}</Banner> : null}
        <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "minmax(0,1fr) minmax(0,2fr)" } }}>
          <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} required autoFocus slotProps={{ htmlInput: { maxLength: 60 } }} />
          <TextField label="Description" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What this role is for" slotProps={{ htmlInput: { maxLength: 300 } }} />
        </Box>
        {!anyAccess ? <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Give the role at least one module at View or more.</Typography> : null}
        {catalogue.map((section) => {
          const ids = section.modules.map((module) => module.id);
          const shared = sectionLevel(access, ids);
          return (
            <Box key={section.id} role="group" aria-labelledby={`${titleId}-${section.id}`} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden", minWidth: 0 }}>
              <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1, px: 1.75, py: 1.25, bgcolor: color.hoverFill }}>
                <Box sx={{ flex: "1 1 160px", minWidth: 0 }}>
                  <Typography id={`${titleId}-${section.id}`} component="h3" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold }}>{section.label}</Typography>
                  <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
                    {shared ? `Whole section: ${LEVEL_LABELS[shared]}` : "Modules differ. Set the whole section at once:"}
                  </Typography>
                </Box>
                <LevelPicker
                  label={`Whole ${section.label} section`}
                  value={shared}
                  onChange={(level) => setAccess((current) => ({ ...current, ...Object.fromEntries(ids.map((id) => [id, level])) }))}
                  disabled={busy}
                />
              </Box>
              {section.modules.map((module) => (
                <Box key={module.id} sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1, px: 1.75, py: 1.25, borderTop: `1px solid ${color.hairline}` }}>
                  <Box sx={{ flex: "1 1 220px", minWidth: 0 }}>
                    <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.medium }}>{module.label}</Typography>
                    <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.45 }}>{module.description}</Typography>
                  </Box>
                  <LevelPicker label={module.label} value={access[module.id] || "none"} onChange={(level) => setAccess((current) => ({ ...current, [module.id]: level }))} disabled={busy} />
                </Box>
              ))}
            </Box>
          );
        })}
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.5 }}>
          View: read only. Edit: create and change the work in it. Manage: also its settings, approvals, deletions and the section&apos;s integrations. Workspace settings, members and pipelines stay with owners and admins.
        </Typography>
      </Box>
    </AppDialog>
  );
}

function RoleCard({ role, catalogue, mine, canManage, onDuplicate, onEdit, onDeleted }: {
  role: WorkspaceRole; catalogue: CatalogueSection[]; mine: boolean; canManage: boolean;
  onDuplicate: () => void; onEdit: () => void; onDeleted: () => void;
}) {
  const confirm = useConfirm();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const summary = role.admin ? "Every section at Manage, plus workspace settings, members, pipelines and integrations." : accessSummary(role.access, catalogue);

  async function remove() {
    if (!(await confirm({ title: `Delete the ${role.label} role?`, body: "It can be deleted only when no member or pending invitation has it.", confirmLabel: "Delete role", destructive: true }))) return;
    setBusy(true);
    try {
      await platform.deleteRole(role.key);
      toast(`${role.label} deleted`, { tone: "success" });
      onDeleted();
    } catch (err) {
      toast(message(err), { tone: "error" });
      setBusy(false);
    }
  }

  return (
    <Box sx={{ px: 1.75, py: 1.5, display: "grid", gap: 0.75, minWidth: 0, bgcolor: mine ? color.selFill : "transparent" }}>
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1, minWidth: 0 }}>
        <Typography component="h3" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, overflowWrap: "anywhere" }}>{role.label}</Typography>
        <StatusChip label={role.builtin ? "Built-in" : "Custom"} tone={role.builtin ? "default" : "info"} />
        {mine ? <Typography component="span" sx={{ fontSize: font.size.label, color: color.muted }}>your role</Typography> : null}
        <Typography component="span" sx={{ fontSize: font.size.label, color: color.muted, ml: { sm: "auto" } }}>
          {role.members} member{role.members === 1 ? "" : "s"}
        </Typography>
      </Box>
      {role.description ? <Typography sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.5 }}>{role.description}</Typography> : null}
      <Typography sx={{ fontSize: font.size.caption, color: color.text, lineHeight: 1.5, overflowWrap: "anywhere" }}>{summary}</Typography>
      {canManage && !role.admin ? (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5, ml: -1 }}>
          {role.builtin ? (
            <PillButton size="small" variant="text" onClick={onDuplicate} aria-label={`Duplicate ${role.label} as a new role`}>Duplicate</PillButton>
          ) : (
            <>
              <PillButton size="small" variant="text" onClick={onEdit} disabled={busy} aria-label={`Edit ${role.label}`}>Edit</PillButton>
              <PillButton size="small" variant="text" onClick={onDuplicate} disabled={busy} aria-label={`Duplicate ${role.label} as a new role`}>Duplicate</PillButton>
              <PillButton size="small" variant="text" onClick={() => void remove()} disabled={busy} sx={{ color: color.danger }} aria-label={`Delete ${role.label}`}>Delete</PillButton>
            </>
          )}
        </Box>
      ) : null}
    </Box>
  );
}

/** Every role in the workspace with what it can open, and (for owners and admins) custom roles to create and edit. */
export function RolesSection({ data, myRole, onChanged }: { data: RolesResponse | null; myRole: string; onChanged: () => void }) {
  const [draft, setDraft] = useState<RoleDraft | null>(null);
  const catalogue = data?.catalogue || [];
  const copyName = (label: string) => {
    const taken = new Set((data?.roles || []).map((role) => role.label.toLowerCase()));
    let name = `${label} (copy)`;
    for (let n = 2; taken.has(name.toLowerCase()); n += 1) name = `${label} (copy ${n})`;
    return name;
  };

  return (
    <SettingsCard
      title="Roles"
      description="A role gives each section and module a level: No access hides it, View is read only, Edit lets people create and change the work, Manage adds its settings, approvals and integrations. Built-in roles are fixed; duplicate one to change it."
    >
      {data?.can_manage ? (
        <Box>
          <PillButton startIcon={<AddRoundedIcon />} onClick={() => setDraft({ name: "", description: "", access: fullAccess(catalogue) })}>
            New role
          </PillButton>
        </Box>
      ) : null}
      {!data ? (
        <LoadingBlock rows={3} height={64} />
      ) : (
        <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden", "& > * + *": { borderTop: `1px solid ${color.hairline}` } }}>
          {data.roles.map((role) => (
            <RoleCard
              key={role.key}
              role={role}
              catalogue={catalogue}
              mine={role.key === myRole}
              canManage={data.can_manage}
              onDuplicate={() => setDraft({ name: copyName(role.label), description: role.description, access: fullAccess(catalogue, role.access) })}
              onEdit={() => setDraft({ key: role.key, name: role.label, description: role.description, access: fullAccess(catalogue, role.access) })}
              onDeleted={onChanged}
            />
          ))}
        </Box>
      )}
      <RoleEditor
        draft={draft}
        catalogue={catalogue}
        onClose={() => setDraft(null)}
        onSaved={() => {
          setDraft(null);
          onChanged();
        }}
      />
    </SettingsCard>
  );
}

/** Role options for a select: built-in roles, then custom ones; roles the caller may not give are disabled
 * (or left out with `hideDisabled`). Each option shows the role's description. */
export function roleOptions(roles: WorkspaceRole[], mayAssign: (role: WorkspaceRole) => boolean, hideDisabled = false) {
  const builtin = roles.filter((role) => role.builtin && (!hideDisabled || mayAssign(role)));
  const custom = roles.filter((role) => !role.builtin && (!hideDisabled || mayAssign(role)));
  const item = (role: WorkspaceRole) => (
    <MenuItem key={role.key} value={role.key} disabled={!mayAssign(role)} sx={{ display: "block", whiteSpace: "normal", py: 1 }}>
      <Typography component="span" sx={{ display: "block", fontSize: font.size.body, fontWeight: font.weight.medium }}>{role.label}</Typography>
      {role.description ? (
        <Typography component="span" sx={{ display: "block", fontSize: font.size.caption, color: color.muted, lineHeight: 1.4 }}>{role.description}</Typography>
      ) : null}
    </MenuItem>
  );
  return [
    ...builtin.map(item),
    ...(custom.length ? [<ListSubheader key="custom-heading">Custom roles</ListSubheader>, ...custom.map(item)] : []),
  ];
}

/** The menu of a role select: never wider than the screen. */
export const ROLE_MENU = { slotProps: { paper: { sx: { maxWidth: "min(420px, calc(100vw - 32px))" } } } };
