"use client";

import { useState } from "react";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, Field, FootNote, Notice, Submit, TextLink, message } from "@/app/auth-ui";
import { authApi } from "@/lib/auth";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");

  const submit = async () => {
    if (!email.trim()) return;
    setBusy(true);
    setError("");
    try {
      setSent((await authApi.forgotPassword(email.trim())).message);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthFrame>
      {sent ? (
        <AuthForm title="Check your email" intro={<>{sent} The link works for 30 minutes.</>}>
          <FootNote><TextLink href="/sign-in">Back to sign in</TextLink></FootNote>
        </AuthForm>
      ) : (
        <AuthForm title="Reset your password" intro="Type your email. We send you a link to choose a new password." onSubmit={() => void submit()}>
          <Field label="Work email" type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
          <Notice>{error}</Notice>
          <Submit busy={busy} disabled={!email.trim()}>{busy ? "Sending…" : "Send the link"}</Submit>
          <FootNote>
            Do you sign in with Google or Microsoft? Your password is with them, not here.
            <br />
            <TextLink href="/sign-in">Back to sign in</TextLink>
          </FootNote>
        </AuthForm>
      )}
    </AuthFrame>
  );
}
