"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, FootNote, Notice, Submit, TextLink, message } from "@/app/auth-ui";
import { authApi } from "@/lib/auth";

/** The link is used only when the person clicks: email scanners open links on their own, and a link
 * opened by a scanner must still work for the person. */
function VerifyEmail() {
  const token = useSearchParams().get("token") || "";
  const [busy, setBusy] = useState(false);
  const [state, setState] = useState<{ ok?: string; error?: string }>(
    token ? {} : { error: "This link is not complete. Open it again from your email." },
  );

  async function confirm() {
    if (busy || state.ok) return;
    setBusy(true);
    try {
      const r = await authApi.verifyEmail(token);
      setState({ ok: r.message });
    } catch (err) {
      setState({ error: message(err) });
    } finally {
      setBusy(false);
    }
  }

  const done = Boolean(state.ok || state.error);
  return (
    <AuthFrame>
      <AuthForm
        title={state.ok ? "Email confirmed" : state.error ? "Link not valid" : "Confirm your email"}
        intro={done ? undefined : "Click the button to confirm your email address."}
        onSubmit={done ? undefined : () => void confirm()}
      >
        <Notice tone="info">{state.ok}</Notice>
        <Notice>{state.error}</Notice>
        {done ? null : <Submit busy={busy}>{busy ? "Confirming…" : "Confirm email"}</Submit>}
        {done ? <FootNote><TextLink href="/sign-in">Go to sign in</TextLink></FootNote> : null}
      </AuthForm>
    </AuthFrame>
  );
}

export default function VerifyEmailPage() {
  return <Suspense fallback={null}><VerifyEmail /></Suspense>;
}
