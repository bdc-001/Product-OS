"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { AuthFrame } from "@/app/auth-frame";
import { Field, InfoNote, Submit, TextLink } from "@/app/auth-ui";
import { color, font, typography } from "@/app/ui/tokens";
import { signOut } from "@/lib/auth";
import { workspacePath } from "@/lib/workspace-path";
import { platform } from "@/lib/platform";
import { nativeAuth, safeNext, setWorkspaceCookie } from "@/lib/session";

function Enter() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const requested = params.get("workspace") || "";
  const [name, setName] = useState(requested);
  const [email, setEmail] = useState("");
  const [canCreate, setCanCreate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tried = useRef(false);

  const open = useCallback(async (workspace: string) => {
    if (!workspace.trim()) return;
    setBusy(true);
    setError("");
    try {
      const entered = await platform.enterWorkspace(workspace.trim());
      if (!nativeAuth) setWorkspaceCookie(entered.slug);
      // A full load so every request carries the new workspace.
      window.location.assign(workspacePath(entered.slug, next));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }, [next]);

  useEffect(() => {
    platform.session().then((s) => {
      setEmail(s.user.email);
      setCanCreate(Boolean(s.can_create_workspace));
      // AC-4622: no workspace at all (a sign-up that stopped after the account step): go on to create one.
      if (nativeAuth && !requested && s.workspaces === 0 && s.can_create_workspace) window.location.replace("/create-workspace");
    }).catch(() => undefined);
    // Local (laptop) mode has one user: go straight to their workspace unless a link names another.
    if (!nativeAuth && !requested) {
      platform.me().then((me) => window.location.assign(workspacePath(me.workspace.slug, next))).catch(() => undefined);
    }
  }, [requested, next]);

  useEffect(() => {
    if (tried.current || !requested) return;
    tried.current = true;
    void open(requested); // a link to /workspace/<workspace>/... opened right after sign-in
  }, [requested, open]);

  return (
    <AuthFrame>
      <Box component="form" onSubmit={(event) => { event.preventDefault(); void open(name); }} sx={{ width: "100%", maxWidth: 380, display: "grid", gap: 2 }}>
        <Box>
          <Typography component="h1" sx={{ ...typography.headline, color: color.text }}>Enter your workspace</Typography>
          <Typography sx={{ mt: 1, ...typography.body, color: color.muted }}>
            Type your workspace&apos;s address, for example <Box component="span" sx={{ fontFamily: font.family.mono }}>acme</Box>.
          </Typography>
        </Box>
        <Field
          autoFocus
          label="Workspace"
          value={name}
          onChange={(event) => setName(event.target.value)}
          error={Boolean(error)}
          helperText={error || " "}
          autoComplete="organization"
          slotProps={{ htmlInput: { maxLength: 80, "aria-label": "Workspace" } }}
        />
        <Submit busy={busy} disabled={!name.trim()}>{busy ? "Opening…" : "Continue"}</Submit>
        {nativeAuth && canCreate ? (
          <InfoNote>
            <Box component="strong" sx={{ fontWeight: font.weight.semibold, color: color.info }}>Starting a new team?</Box>{" "}
            <TextLink href="/create-workspace">Create a workspace</TextLink>. You will be its owner.
          </InfoNote>
        ) : null}
        {nativeAuth ? (
          <Typography component="div" sx={{ fontSize: font.size.caption, color: color.muted, lineHeight: 1.6 }}>
            {email ? <>Signed in as {email} · </> : null}
            <Box component="button" type="button" onClick={() => void signOut()} sx={{ border: 0, p: 0, bgcolor: "transparent", color: color.text, fontWeight: font.weight.semibold, cursor: "pointer", font: "inherit", textDecoration: "underline", textUnderlineOffset: "3px" }}>
              Sign out
            </Box>
          </Typography>
        ) : null}
      </Box>
    </AuthFrame>
  );
}

export default function EnterPage() {
  return <Suspense fallback={null}><Enter /></Suspense>;
}
