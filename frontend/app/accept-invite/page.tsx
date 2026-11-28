"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Box from "@mui/material/Box";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, Field, FootNote, Notice, OrDivider, PASSWORD_HINT, SsoButtons, Submit, TextLink, message, useAuthConfig } from "@/app/auth-ui";
import { authApi, type Invitation } from "@/lib/auth";
import { workspacePath } from "@/lib/workspace-path";
import { font } from "@/app/ui/tokens";

function AcceptInvite() {
  const token = useSearchParams().get("token") || "";
  const config = useAuthConfig();
  const [invite, setInvite] = useState<Invitation | null>(null);
  const [loadError, setLoadError] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) { setLoadError("This link is not complete. Open it again from your email."); return; }
    authApi.invitation(token).then(setInvite, (err) => setLoadError(message(err)));
  }, [token]);

  const submit = async () => {
    if (!password) return;
    setBusy(true);
    setError("");
    try {
      const { slug } = await authApi.acceptInvitation(token, password, name.trim());
      window.location.assign(workspacePath(slug));
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  };

  if (loadError) {
    return (
      <AuthForm title="Invitation not valid">
        <Notice>{loadError}</Notice>
        <FootNote>Ask the person who invited you to send a new invitation. <TextLink href="/sign-in">Go to sign in</TextLink></FootNote>
      </AuthForm>
    );
  }
  if (!invite) return <AuthForm title="Opening your invitation…" />;

  const intro = (
    <>
      {invite.inviter_name ? <>{invite.inviter_name} invited you</> : <>You are invited</>} to join{" "}
      <Box component="strong" sx={{ fontWeight: font.weight.semibold }}>{invite.workspace_name}</Box> {invitedAs(invite.role, invite.role_label)}.
      {" "}The invitation is for <Box component="strong" sx={{ fontWeight: font.weight.semibold }}>{invite.email}</Box>.
    </>
  );
  const sso = Boolean(config?.sso && config.providers.length);
  if (invite.sso_only) {
    return (
      <AuthForm title="Join the workspace" intro={intro}>
        <FootNote>Sign in with your {invite.email.split("@")[1]} account to accept.</FootNote>
        <SsoButtons config={config} intent="invite" inviteToken={token} onError={setError} />
        {!sso && config ? <Notice>Google and Microsoft sign-in is not set up on this server yet. Ask your admin.</Notice> : null}
        <Notice>{error}</Notice>
      </AuthForm>
    );
  }
  return (
    <AuthForm title="Join the workspace" intro={intro} onSubmit={() => void submit()}>
      <SsoButtons config={config} intent="invite" inviteToken={token} onError={setError} />
      <OrDivider show={sso} />
      <input type="email" name="email" autoComplete="username" value={invite.email} readOnly hidden />
      {invite.account_exists ? (
        <Field label="Your password" type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)}
          helperText="You already have an account: sign in to accept." />
      ) : (
        <>
          <Field label="Your name" autoComplete="name" autoFocus value={name} onChange={(e) => setName(e.target.value)} />
          <Field label="Choose a password" type="password" autoComplete="new-password" helperText={PASSWORD_HINT} value={password} onChange={(e) => setPassword(e.target.value)} />
        </>
      )}
      <Notice>{error}</Notice>
      <Submit busy={busy} disabled={!password}>{busy ? "Joining…" : "Accept and join"}</Submit>
      {invite.account_exists ? <FootNote><TextLink href="/forgot-password">Forgot your password?</TextLink></FootNote> : null}
    </AuthForm>
  );
}

const BUILTIN_ROLES: Record<string, string> = { owner: "an owner", admin: "an admin", sales: "a Sales member", marketing: "a Marketing member", product: "a Product member", member: "a member" };

/** "as an admin", "as a Sales member", "as Field sales" (a custom role's name, when the API sends it). */
function invitedAs(role: string, label?: string): string {
  if (BUILTIN_ROLES[role]) return `as ${BUILTIN_ROLES[role]}`;
  return label ? `with the ${label} role` : "with a custom role";
}

export default function AcceptInvitePage() {
  return <Suspense fallback={null}><AuthFrame><AcceptInvite /></AuthFrame></Suspense>;
}
