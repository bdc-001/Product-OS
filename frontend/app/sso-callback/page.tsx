"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, FootNote, Notice, TextLink, message } from "@/app/auth-ui";
import { authApi } from "@/lib/auth";
import { safeNext } from "@/lib/session";

/**
 * authn sends the browser back with `#token=…&state=…` (a fragment never reaches a server). We take it out
 * of the address bar at once, then the API checks the state against our cookie and asks authn who it is.
 */
function SsoCallback() {
  const provider = useSearchParams().get("provider") || "";
  const [error, setError] = useState("");
  const done = useRef(false);

  useEffect(() => {
    if (done.current) return;
    done.current = true;
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    const token = fragment.get("token") || "";
    const state = fragment.get("state") || "";
    if (!provider || !token || !state) {
      setError(fragment.get("error_description") || fragment.get("error") ? "The sign-in was cancelled or refused." : "The sign-in did not finish. Try again.");
      return;
    }
    authApi.ssoExchange(provider, token, state).then(
      ({ next }) => window.location.assign(safeNext(next) || "/enter"),
      (err) => setError(message(err)),
    );
  }, [provider]);

  return (
    <AuthForm title={error ? "Sign-in failed" : "Signing you in…"}>
      <Notice>{error}</Notice>
      {error ? <FootNote><TextLink href="/sign-in">Back to sign in</TextLink></FootNote> : null}
    </AuthForm>
  );
}

export default function SsoCallbackPage() {
  return <Suspense fallback={null}><AuthFrame><SsoCallback /></AuthFrame></Suspense>;
}
