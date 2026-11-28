"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, Field, FootNote, Notice, PASSWORD_HINT, Submit, TextLink, message } from "@/app/auth-ui";
import { authApi } from "@/lib/auth";

function ResetPassword() {
  const token = useSearchParams().get("token") || "";
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const mismatch = Boolean(again) && again !== password;

  const submit = async () => {
    if (!password || mismatch) return;
    setBusy(true);
    setError("");
    try {
      setDone((await authApi.resetPassword(token, password)).message);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <AuthForm title="Password changed" intro={<>{done} You are signed out on every device.</>}>
        <FootNote><TextLink href="/sign-in">Go to sign in</TextLink></FootNote>
      </AuthForm>
    );
  }
  if (!token) {
    return (
      <AuthForm title="Link not valid">
        <Notice>This link is not complete. Open it again from your email, or ask for a new one.</Notice>
        <FootNote><TextLink href="/forgot-password">Ask for a new link</TextLink></FootNote>
      </AuthForm>
    );
  }
  return (
    <AuthForm title="Choose a new password" onSubmit={() => void submit()}>
      <Field label="New password" type="password" autoComplete="new-password" autoFocus helperText={PASSWORD_HINT} value={password} onChange={(e) => setPassword(e.target.value)} />
      <Field label="Type it again" type="password" autoComplete="new-password" error={mismatch} helperText={mismatch ? "The two passwords are not the same." : " "} value={again} onChange={(e) => setAgain(e.target.value)} />
      <Notice>{error}</Notice>
      <Submit busy={busy} disabled={!password || !again || mismatch}>{busy ? "Saving…" : "Change password"}</Submit>
      <FootNote><TextLink href="/forgot-password">Ask for a new link</TextLink></FootNote>
    </AuthForm>
  );
}

export default function ResetPasswordPage() {
  return <Suspense fallback={null}><AuthFrame><ResetPassword /></AuthFrame></Suspense>;
}
