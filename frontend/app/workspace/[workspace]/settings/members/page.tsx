"use client";

import MailOutlineRoundedIcon from "@mui/icons-material/MailOutlineRounded";
import Box from "@mui/material/Box";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { fieldErrors, SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useConfirm, useToast } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { WorkspaceMark } from "@/app/workspace-switcher";
import { platform, type Member, type MembersResponse, type PendingInvitation, type RoleKey, type RolesResponse, type WorkspaceRole } from "@/lib/platform";
import { ROLE_MENU, roleOptions, RolesSection } from "./roles";

/** What the signed-in member may do to roles (the server enforces the same rules). */
type RoleRules = {
  /** Change other members' roles and invite (admins and owners). */
  assign: boolean;
  /** Give or take Admin (owners and admins; nobody gives Owner: ownership moves by a transfer). */
  admins: boolean;
  /** Remove a member who has this role. */
  remove: (role: RoleKey) => boolean;
};

const ADMIN_KEYS = new Set(["owner", "admin"]);
const isAdminRole = (key: RoleKey) => ADMIN_KEYS.has(key);

function roleLabel(roles: WorkspaceRole[], key: RoleKey, fallback?: string): string {
  return roles.find((role) => role.key === key)?.label || fallback || (key.startsWith("custom:") ? "Removed role" : key);
}

function MemberRow({ member, roles, rules, onChange, first }: { member: Member; roles: WorkspaceRole[]; rules: RoleRules; onChange: () => void; first: boolean }) {
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Owners and admins give anyone but the owner any role, admin included. The owner's own role moves only by
  // Transfer ownership, and nobody removes the owner.
  const locked = !rules.assign || member.role === "owner" || (isAdminRole(member.role) && !rules.admins);
  const label = member.role_label || roleLabel(roles, member.role);
  const canRemove = !member.you && member.role !== "owner" && rules.remove(member.role);

  const toast = useToast();
  async function change(role: RoleKey) {
    if (role === member.role) return;
    setBusy(true);
    setError("");
    try {
      await platform.changeRole(member.id, role);
      toast(`${member.name || member.email} is now ${roleLabel(roles, role)}`, { tone: "success" });
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!(await confirm({ title: `Remove ${member.name || member.email}?`, body: "They lose access to this workspace immediately. You can invite them again later.", confirmLabel: "Remove member", destructive: true }))) return;
    setBusy(true);
    setError("");
    try {
      await platform.removeMember(member.id);
      toast(`${member.name || member.email} removed`, { tone: "success" });
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <Box sx={{ px: 1.75, py: 1.25, borderTop: first ? "none" : `1px solid ${color.hairline}` }}>
      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0,1fr) auto", sm: "minmax(0,1fr) 120px 180px auto" }, gap: 1.5, alignItems: "center" }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, minWidth: 0 }}>
          {member.avatar_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={member.avatar_url} alt="" width={32} height={32} style={{ borderRadius: radii.round, objectFit: "cover" }} />
          ) : (
            <WorkspaceMark name={member.name || member.email} slug={member.email} size={32} />
          )}
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {member.name || member.email.split("@")[0]}
              {member.you ? <Box component="span" sx={{ ml: 0.75, fontSize: font.size.label, color: color.muted, fontWeight: font.weight.medium }}>you</Box> : null}
            </Typography>
            <Typography sx={{ fontSize: font.size.label, color: color.muted, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{member.email}</Typography>
          </Box>
        </Box>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted, display: { xs: "none", sm: "block" } }}>{member.last_seen_at ? `Active ${relativeTime(member.last_seen_at)}` : "Never signed in"}</Typography>
        {locked ? (
          <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, overflowWrap: "anywhere", maxWidth: { xs: 140, sm: "none" } }}>{label}</Typography>
        ) : (
          <TextField
            select
            size="small"
            value={member.role}
            onChange={(e) => void change(e.target.value)}
            disabled={busy}
            sx={{ width: { xs: 140, sm: 180 } }}
            slotProps={{
              select: { renderValue: () => label, MenuProps: ROLE_MENU, SelectDisplayProps: { "aria-label": `Role for ${member.name || member.email}: ${label}` } as React.HTMLAttributes<HTMLDivElement> },
            }}
          >
            {roleOptions(roles, (role) => role.key !== "owner" && (!role.admin || rules.admins))}
          </TextField>
        )}
        <Box sx={{ display: { xs: "none", sm: "flex" }, gap: 0.5, justifyContent: "flex-end" }}>
          {canRemove ? (
            <PillButton size="small" variant="text" disabled={busy} onClick={() => void remove()} sx={{ color: color.danger }}>
              Remove
            </PillButton>
          ) : null}
        </Box>
      </Box>
      {error ? <Typography sx={{ mt: 0.75, fontSize: font.size.caption, color: color.danger }}>{error}</Typography> : null}
    </Box>
  );
}

function InviteForm({ onInvited, roles, canInviteAdmins }: { onInvited: () => void; roles: WorkspaceRole[]; canInviteAdmins: boolean }) {
  const [email, setEmail] = useState("");
  // No default: the inviter chooses what the new member can open.
  const [role, setRole] = useState<RoleKey>("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; message: string } | null>(null);

  const toast = useToast();
  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (!role) return;
    setBusy(true);
    setStatus(null);
    try {
      const result = await platform.invite(email.trim(), role);
      const as = roleLabel(roles, role);
      setStatus(result.email_sent === false
        ? { ok: false, message: `The invitation for ${email.trim()} (${as}) is saved, but the email could not be sent. Try Resend in a few minutes.` }
        : { ok: true, message: `Invitation sent to ${email.trim()} as ${as}. The link works for 7 days.` });
      toast(result.email_sent === false ? "Invitation saved, but the email was not sent" : `Invitation sent to ${email.trim()}`, { tone: result.email_sent === false ? "warning" : "success" });
      setEmail("");
      setRole("");
      onInvited();
    } catch (err) {
      setStatus({ ok: false, message: err instanceof Error ? err.message : String(err) });
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Box component="form" onSubmit={send} sx={{ display: "grid", gap: 1 }}>
      <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "minmax(0,1fr) 200px auto" }, alignItems: "start" }}>
        <TextField size="small" type="email" label="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <TextField
          size="small"
          select
          required
          label="Role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          helperText={role ? undefined : "Choose what they can open"}
          slotProps={{
            select: { displayEmpty: true, renderValue: (value) => (value ? roleLabel(roles, String(value)) : <Box component="span" sx={{ color: color.muted }}>Choose a role</Box>), MenuProps: ROLE_MENU },
            inputLabel: { shrink: true },
          }}
        >
          {roleOptions(roles, (option) => option.key !== "owner" && (!option.admin || canInviteAdmins), true)}
        </TextField>
        <PillButton type="submit" startIcon={<MailOutlineRoundedIcon />} disabled={busy || !email.trim() || !role} sx={{ height: 40 }}>
          {busy ? "Sending…" : "Invite"}
        </PillButton>
      </Box>
      {status ? <Typography sx={{ fontSize: font.size.caption, color: status.ok ? color.muted : color.danger }}>{status.message}</Typography> : null}
    </Box>
  );
}

export default function MembersSettings() {
  const { me, allows, reload } = useWorkspace();
  const [data, setData] = useState<MembersResponse | null>(null);
  const [rolesData, setRolesData] = useState<RolesResponse | null>(null);
  const [inviteNote, setInviteNote] = useState<InviteNote | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    const [members, roles] = await Promise.allSettled([platform.members(), platform.roles()]);
    if (members.status === "fulfilled") setData(members.value);
    if (roles.status === "fulfilled") setRolesData(roles.value);
    const failed = [members, roles].find((result) => result.status === "rejected") as PromiseRejectedResult | undefined;
    setError(failed ? (failed.reason instanceof Error ? failed.reason.message : String(failed.reason)) : "");
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const role = me?.role || "member";
  const owner = role === "owner";
  const local = me?.auth_mode === "local";
  const canInvite = allows("members.invite");
  const roles = rolesData?.roles || data?.roles || [];
  const rules: RoleRules = {
    assign: canInvite,
    admins: canInvite,
    // Owners remove anyone else; admins remove everyone but owners and admins.
    remove: (key) => owner || (allows("members.remove") && !isAdminRole(key)),
  };

  return (
    <SettingsPage subtitle="Who can sign in to this workspace, and what each role can open and change.">
      {error ? <Banner severity="error">{error}</Banner> : null}
      {canInvite && data?.can_invite ? (
        <SettingsCard
          title="Invite a teammate"
          description={owner ? "Choose the role they join with: it decides which sections they see. To make someone the owner, invite them, then use Transfer ownership." : "Choose the role they join with: it decides which sections they see. Only the owner can make someone the owner."}
        >
          <InviteForm onInvited={() => void load()} roles={roles} canInviteAdmins={rules.admins} />
          {data.invitations.length ? (
            <Box sx={{ display: "grid", gap: 0.5 }}>
              <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: color.muted, textTransform: "uppercase", letterSpacing: "0.06em" }}>Pending</Typography>
              {data.invitations.map((invite) => (
                <InvitationRow key={invite.id} invite={invite} roleName={roleLabel(roles, invite.role)} onChange={() => void load()}
                  note={inviteNote?.email === invite.email ? inviteNote : null} onNote={setInviteNote} />
              ))}
            </Box>
          ) : null}
        </SettingsCard>
      ) : null}
      {local ? (
        <Banner severity="info">This server runs in single-user mode, so there is no one to invite. Set AUTH_MODE=native when you host it to add teammates.</Banner>
      ) : null}
      {canInvite && !local && data ? <DomainsCard domains={data.allowed_email_domains || []} onSaved={() => void load()} /> : null}
      <SettingsCard title={`Members${data ? ` · ${data.members.length}` : ""}`}>
        {!data ? (
          <LoadingBlock rows={3} height={52} />
        ) : (
          <Box sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
            {data.members.map((member, index) => (
              <MemberRow key={member.id} member={member} roles={roles} rules={rules} onChange={() => void load()} first={index === 0} />
            ))}
          </Box>
        )}
      </SettingsCard>
      {role === "owner" && !local && data ? (
        <TransferCard members={data.members} onTransferred={() => { void load(); void reload(); }} />
      ) : null}
      <RolesSection data={rolesData} myRole={role} onChanged={() => void load()} />
      {!local ? <LeaveCard owner={role === "owner"} support={Boolean(me?.support)} /> : null}
    </SettingsPage>
  );
}

type InviteNote = { email: string; ok: boolean; message: string };

/** The note is kept by the page, by email: Resend makes a new invitation (a new row id), and the list reloads. */
function InvitationRow({ invite, roleName, onChange, note, onNote }: {
  invite: PendingInvitation; roleName: string; onChange: () => void; note: InviteNote | null; onNote: (note: InviteNote | null) => void;
}) {
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const setNote = (value: { ok: boolean; message: string } | null) => onNote(value ? { email: invite.email, ...value } : null);
  async function act(kind: "resend" | "cancel") {
    if (kind === "cancel" && !(await confirm({ title: `Cancel the invitation for ${invite.email}?`, body: "The invitation link stops working.", confirmLabel: "Cancel invitation", cancelLabel: "Keep it", destructive: true }))) return;
    setBusy(true);
    setNote(null);
    try {
      if (kind === "cancel") {
        await platform.cancelInvite(invite.id);
      } else {
        const result = await platform.resendInvite(invite.id);
        setNote(result.email_sent === false ? { ok: false, message: "The email could not be sent. Try again in a few minutes." } : { ok: true, message: "A new link was sent. The old link stops working." });
      }
      onChange();
    } catch (err) {
      setNote({ ok: false, message: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Box>
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1, minWidth: 0 }}>
        <Typography sx={{ fontSize: font.size.body, minWidth: 0, flex: "1 1 200px", overflowWrap: "anywhere" }}>
          {invite.email} <Box component="span" sx={{ color: color.muted }}>· {roleName}{invite.expires_at ? ` · expires ${relativeTime(invite.expires_at)}` : ""}</Box>
        </Typography>
        <PillButton size="small" variant="text" disabled={busy} onClick={() => void act("resend")}>Resend</PillButton>
        <PillButton size="small" variant="text" disabled={busy} onClick={() => void act("cancel")} sx={{ color: color.danger }}>Cancel</PillButton>
      </Box>
      {note ? <Typography sx={{ fontSize: font.size.caption, color: note.ok ? color.muted : color.danger }}>{note.message}</Typography> : null}
    </Box>
  );
}

/** Only these email domains may be invited (empty: any). Existing members are not removed. */
function DomainsCard({ domains, onSaved }: { domains: string[]; onSaved: () => void }) {
  const [text, setText] = useState(domains.join(", "));
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; message: string } | null>(null);
  useEffect(() => setText(domains.join(", ")), [domains]);
  const toast = useToast();
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const problem = fieldErrors.domains(text);
    if (problem) {
      toast(problem, { tone: "error" });  // AC-4590: errors are top-right pop-ups, not text under the field
      return;
    }
    setBusy(true);
    setStatus(null);
    try {
      const list = text.split(/[\s,;]+/).map((d) => d.trim()).filter(Boolean);
      await platform.saveWorkspace({ allowed_email_domains: list });
      setStatus({ ok: true, message: list.length ? "Saved. Only these domains can be invited now." : "Saved. Any email address can be invited." });
      toast("Allowed domains saved", { tone: "success" });
      onSaved();
    } catch (err) {
      setStatus({ ok: false, message: err instanceof Error ? err.message : String(err) });
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Allowed email domains" description="Invitations and joins accept only these domains. Leave it empty to allow any domain. People who are members now stay members.">
      <Box component="form" onSubmit={save} sx={{ display: "grid", gap: 1 }}>
        <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "minmax(0,1fr) auto" }, alignItems: "start" }}>
          <TextField size="small" label="Domains" placeholder="example.com, example.org" value={text} onChange={(e) => setText(e.target.value)} />
          <PillButton type="submit" disabled={busy} sx={{ height: 40 }}>{busy ? "Saving…" : "Save"}</PillButton>
        </Box>
        {status ? <Typography sx={{ fontSize: font.size.caption, color: status.ok ? color.muted : color.danger }}>{status.message}</Typography> : null}
      </Box>
    </SettingsCard>
  );
}

/**
 * One owner per workspace: the owner picks a member who has joined and makes them the owner; the owner becomes an
 * admin in the same step. Only the owner sees this (the server allows only the owner, or an internal owner on support).
 */
function TransferCard({ members, onTransferred }: { members: Member[]; onTransferred: () => void }) {
  const confirm = useConfirm();
  const toast = useToast();
  const candidates = members.filter((m) => m.role !== "owner");
  const [picked, setPicked] = useState<number | "">("");
  const [busy, setBusy] = useState(false);
  const chosen = candidates.find((m) => m.id === picked);
  async function transfer() {
    if (!chosen) return;
    const who = chosen.name || chosen.email;
    if (!(await confirm({
      title: `Make ${who} the owner?`,
      body: `A workspace has one owner. ${who} becomes the owner and the current owner becomes an admin. Only the new owner can give ownership back.`,
      confirmLabel: "Transfer ownership",
      destructive: true,
    }))) return;
    setBusy(true);
    try {
      await platform.transferOwnership(chosen.id);
      toast(`${who} is now the owner.`, { tone: "success" });
      setPicked("");
      onTransferred();
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Transfer ownership" description="A workspace has one owner. Choose a member or admin who has joined; they become the owner and you become an admin.">
      {candidates.length ? (
        <Box sx={{ display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", sm: "minmax(0,1fr) auto" }, alignItems: "start" }}>
          <TextField select size="small" label="New owner" value={picked} onChange={(e) => setPicked(e.target.value === "" ? "" : Number(e.target.value))} disabled={busy}>
            {candidates.map((m) => (
              <MenuItem key={m.id} value={m.id}>
                <Box sx={{ minWidth: 0 }}>
                  <Box component="span" sx={{ fontWeight: font.weight.semibold }}>{m.name || m.email.split("@")[0]}</Box>
                  <Box component="span" sx={{ ml: 1, color: color.muted, fontSize: font.size.caption }}>{m.email} · {m.role_label || m.role}</Box>
                </Box>
              </MenuItem>
            ))}
          </TextField>
          <PillButton variant="gray" disabled={busy || !chosen} onClick={() => void transfer()} sx={{ height: 40, color: color.danger }}>
            {busy ? "Transferring…" : "Make owner"}
          </PillButton>
        </Box>
      ) : (
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Invite someone first. Ownership can go only to a member or admin who has joined.</Typography>
      )}
    </SettingsCard>
  );
}

/** Leave this workspace. The owner transfers ownership first; never during support access (the server enforces both). */
function LeaveCard({ owner, support }: { owner: boolean; support: boolean }) {
  const blocked = owner || support;
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function leave() {
    if (!(await confirm({ title: "Leave this workspace?", body: "You lose access until someone invites you again.", confirmLabel: "Leave workspace", destructive: true }))) return;
    setBusy(true);
    setError("");
    try {
      await platform.leaveWorkspace();
      window.location.assign("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }
  return (
    <SettingsCard title="Leave workspace" tone="danger" description={
      support ? "Not available during support access."
        : owner ? "You are the owner. Transfer ownership to an admin or member (above) before you leave."
          : "You lose access to this workspace immediately."}>
      <Box>
        <PillButton variant="gray" disabled={busy || blocked} onClick={() => void leave()} sx={{ color: color.danger }}>
          {busy ? "Leaving…" : "Leave workspace"}
        </PillButton>
        {error ? <Typography sx={{ mt: 0.75, fontSize: font.size.caption, color: color.danger }}>{error}</Typography> : null}
      </Box>
    </SettingsCard>
  );
}
