"use client";

import Box from "@mui/material/Box";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, Field, FootNote, Notice, OrDivider, SsoButtons, Submit, TextLink, message, useAuthConfig } from "@/app/auth-ui";
import { authApi } from "@/lib/auth";
import { safeNext } from "@/lib/session";

function SignIn() {
  const params = useSearchParams();
  const next = safeNext(params.get("redirect_url"));
  const config = useAuthConfig();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async () => {
    if (!email.trim() || !password) return;
    setBusy(true);
    setError("");
    try {
      await authApi.login(email.trim(), password);
      // A new sign-in enters a workspace first (the middleware sends a workspace link through /enter).
      window.location.assign(next || "/enter");
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  };

  const sso = Boolean(config?.sso && config.providers.length);
  return (
    <AuthFrame>
      <AuthForm title="Welcome back" intro="Sign in to open your workspace." onSubmit={() => void submit()}>
        <SsoButtons config={config} intent="login" onError={setError} />
        <OrDivider show={sso} />
        <Field label="Work email" type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        <Box sx={{ display: "grid", gap: 1 }}>
          <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
            <TextLink href="/forgot-password">Forgot password?</TextLink>
          </Box>
        </Box>
        <Notice>{error}</Notice>
        <Submit busy={busy} disabled={!email.trim() || !password}>{busy ? "Signing in…" : "Sign in"}</Submit>
        <FootNote>
          New to Loop? <TextLink href="/sign-up">Create a workspace</TextLink>
          <br />
          Joining a team? Open the invitation in your email.
        </FootNote>
      </AuthForm>
    </AuthFrame>
  );
}

export default function SignInPage() {
  return <Suspense fallback={null}><SignIn /></Suspense>;
}
