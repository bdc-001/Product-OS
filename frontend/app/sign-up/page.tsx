"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Box from "@mui/material/Box";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, Field, FootNote, InfoNote, Notice, OrDivider, PASSWORD_HINT, SsoButtons, Submit, TextLink, message, useAuthConfig } from "@/app/auth-ui";
import { font } from "@/app/ui/tokens";
import { authApi } from "@/lib/auth";

/** Step 1 (AC-4622): a work email gets a confirm link (or Google / Microsoft, which skip step 2). */
function StartSignUp() {
  const config = useAuthConfig();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sentTo, setSentTo] = useState("");

  const send = async (address: string) => {
    if (!address.trim()) return;
    setBusy(true);
    setError("");
    try {
      await authApi.signup(address.trim());
      setSentTo(address.trim());
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  if (sentTo) {
    return (
      <AuthForm title="Check your inbox" intro={<>We sent a link to <Box component="strong" sx={{ fontWeight: font.weight.semibold }}>{sentTo}</Box>. It works for 24 hours.</>}>
        <FootNote>
          No email? Check spam, or{" "}
          <Box component="button" type="button" disabled={busy} onClick={() => void send(sentTo)}
            sx={{ border: 0, p: 0, bgcolor: "transparent", color: "inherit", font: "inherit", fontWeight: font.weight.semibold, textDecoration: "underline", textUnderlineOffset: "3px", cursor: "pointer" }}>
            {busy ? "sending…" : "send it again"}
          </Box>. Wrong address? <TextLink href="/sign-up">Start again</TextLink>.
        </FootNote>
      </AuthForm>
    );
  }
  const sso = Boolean(config?.sso && config.providers.length);
  return (
    <AuthForm title="Create your workspace" intro="Start with your work email. Joining a team? Open the invitation in your email instead." onSubmit={() => void send(email)}>
      <SsoButtons config={config} intent="signup" onError={setError} />
      <OrDivider show={sso} />
      <Field label="Work email" type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} error={Boolean(error)} />
      <Notice>{error}</Notice>
      <Submit busy={busy} disabled={!email.trim()}>{busy ? "Sending…" : "Continue"}</Submit>
      <FootNote>Already have an account? <TextLink href="/sign-in">Sign in</TextLink></FootNote>
    </AuthForm>
  );
}

/** Step 2 (the emailed link): name and password. The workspace comes next, on /create-workspace. */
function FinishSignUp({ token }: { token: string }) {
  const [email, setEmail] = useState("");
  const [linkError, setLinkError] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ready = name.trim() && password;

  useEffect(() => {
    authApi.signupLink(token).then((link) => setEmail(link.email)).catch((err) => setLinkError(message(err)));
  }, [token]);

  const submit = async () => {
    if (!ready) return;
    setBusy(true);
    setError("");
    try {
      const done = await authApi.completeSignup({ token, name: name.trim(), password });
      window.location.assign(done.next || "/create-workspace");
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  };

  if (linkError) {
    return (
      <AuthForm title="This link has expired" intro={linkError}>
        <FootNote><TextLink href="/sign-up">Sign up again</TextLink> · Already finished? <TextLink href="/sign-in">Sign in</TextLink></FootNote>
      </AuthForm>
    );
  }
  return (
    <AuthForm title="Set up your account" intro="You use these to sign in to Loop." onSubmit={() => void submit()}>
      <input type="email" name="email" autoComplete="username" value={email} readOnly hidden />
      {email ? <InfoNote tone="success"><Box component="strong" sx={{ fontWeight: font.weight.semibold }}>{email}</Box> is confirmed.</InfoNote> : null}
      <Field label="Your name" autoComplete="name" autoFocus value={name} onChange={(e) => setName(e.target.value)} />
      <Field label="Password" type="password" autoComplete="new-password" helperText={PASSWORD_HINT} value={password} onChange={(e) => setPassword(e.target.value)} />
      <Notice>{error}</Notice>
      <Submit busy={busy} disabled={!ready}>{busy ? "Saving…" : "Continue"}</Submit>
    </AuthForm>
  );
}

function SignUp() {
  const token = useSearchParams().get("token") || "";
  return <AuthFrame step={token ? 2 : 1}>{token ? <FinishSignUp token={token} /> : <StartSignUp />}</AuthFrame>;
}

export default function SignUpPage() {
  return <Suspense fallback={null}><SignUp /></Suspense>;
}
