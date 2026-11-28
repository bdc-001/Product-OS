"use client";

/**
 * Steps 3 and 4 of sign-up (AC-4622): name the workspace, then "About you". Reached after the account step
 * (password), straight after Google / Microsoft sign-up, from /enter for someone who owns no workspace, and on
 * the next sign-in when someone stopped after the account step. The answers are for qualifying only.
 */
import { useEffect, useRef, useState } from "react";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { AuthFrame } from "@/app/auth-frame";
import { AuthForm, ChoiceChips, Field, FootNote, InfoNote, Notice, Submit, TextLink, message } from "@/app/auth-ui";
import { PillButton } from "@/app/ui";
import { color, font } from "@/app/ui/tokens";
import { addressFrom, authApi, type AddressCheck, type WorkspaceSetup } from "@/lib/auth";
import { workspacePath } from "@/lib/workspace-path";

type Answers = Record<string, string[]>;

function useAddressCheck(address: string) {
  const [check, setCheck] = useState<AddressCheck | null>(null);
  const seq = useRef(0);
  useEffect(() => {
    const wanted = address.trim();
    setCheck(null);
    if (!wanted) return;
    const mine = ++seq.current;
    const timer = window.setTimeout(() => {
      authApi.workspaceAddress(wanted).then((answer) => { if (mine === seq.current) setCheck(answer); }).catch(() => undefined);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [address]);
  return check;
}

function WorkspaceStep({ setup, name, setName, address, setAddress, onNext }: {
  setup: WorkspaceSetup; name: string; setName: (v: string) => void; address: string; setAddress: (v: string) => void; onNext: () => void;
}) {
  const [touched, setTouched] = useState(address !== addressFrom(name) && Boolean(address));
  const check = useAddressCheck(address);
  const fits = check && check.address === address.trim();
  const ready = name.trim() && address.trim() && fits && check.available;
  const domain = setup.email.split("@")[1] || "";
  return (
    <AuthForm title="Name your workspace" intro="Your team's home in Loop. You will be its owner." onSubmit={() => { if (ready) onNext(); }}>
      <Field label="Company name" autoComplete="organization" autoFocus value={name}
        helperText={setup.suggested_name ? "Filled from your email domain. Change it if needed." : " "}
        onChange={(e) => { setName(e.target.value); if (!touched) setAddress(addressFrom(e.target.value)); }} />
      <Field label="Workspace address" value={address}
        onChange={(e) => { setTouched(true); setAddress(e.target.value.toLowerCase().replace(/\s+/g, "-")); }}
        slotProps={{ htmlInput: { maxLength: 60, spellCheck: false, "aria-describedby": "address-check" },
          input: { startAdornment: <Box component="span" sx={{ color: color.muted, whiteSpace: "nowrap", mr: "1px", fontSize: font.size.body }}>{typeof window === "undefined" ? "" : window.location.host}/workspace/</Box> } }} />
      <Typography id="address-check" role="status" sx={{ mt: -1.5, minHeight: 20, fontSize: font.size.caption, fontWeight: font.weight.semibold,
        color: !fits ? color.muted : check.available ? color.success : color.danger }}>
        {!address.trim() ? "Lowercase letters, numbers and dashes." : !fits ? "Checking…" : check.available ? `✓ ${check.message}` : check.message}
        {fits && !check.available && check.suggestion ? (
          <Box component="button" type="button" onClick={() => { setTouched(true); setAddress(check.suggestion || ""); }}
            sx={{ ml: 0.75, border: 0, p: 0, bgcolor: "transparent", color: color.brandText, font: "inherit", fontWeight: font.weight.semibold, cursor: "pointer", textDecoration: "underline", textUnderlineOffset: "3px" }}>
            Use {check.suggestion}
          </Box>
        ) : null}
      </Typography>
      {setup.domain_in_use && domain ? (
        <InfoNote>
          <Box component="strong" sx={{ fontWeight: font.weight.semibold, color: color.info }}>People from {domain} already use Loop.</Box>{" "}
          Ask your admin for an invitation to join their workspace, or continue to create a separate one.
        </InfoNote>
      ) : null}
      <Submit disabled={!ready}>Continue</Submit>
    </AuthForm>
  );
}

function AboutStep({ setup, answers, setAnswers, busy, error, onBack, onCreate }: {
  setup: WorkspaceSetup; answers: Answers; setAnswers: (a: Answers) => void; busy: boolean; error: string; onBack: () => void; onCreate: () => void;
}) {
  const required = setup.questions.filter((q) => q.required);
  const optional = setup.questions.filter((q) => !q.required);
  const ready = required.every((q) => (answers[q.id] || []).length > 0);
  const question = (q: WorkspaceSetup["questions"][number]) => (
    <ChoiceChips key={q.id} label={q.label} hint={q.multiple ? "Choose all that apply" : undefined} options={q.options} multiple={q.multiple}
      value={answers[q.id] || []} onChange={(next) => setAnswers({ ...answers, [q.id]: next })} />
  );
  return (
    <AuthForm title="A little about you" intro="Three quick questions so we can support you well. About 15 seconds." onSubmit={() => { if (ready) onCreate(); }}>
      <Box sx={{ display: "grid", gap: 2.75 }}>{required.map(question)}</Box>
      {optional.length ? (
        <>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, color: color.muted, fontSize: font.size.label, fontWeight: font.weight.semibold,
            letterSpacing: "0.06em", textTransform: "uppercase", "&::after": { content: '""', flex: 1, height: "1px", bgcolor: color.hairline } }}>
            Optional
          </Box>
          {optional.map(question)}
        </>
      ) : null}
      <Notice>{error}</Notice>
      <Box sx={{ display: "flex", gap: 1.25 }}>
        <PillButton variant="gray" size="large" onClick={onBack} disabled={busy}>Back</PillButton>
        <Box sx={{ flex: 1 }}><Submit busy={busy} disabled={!ready}>{busy ? "Creating…" : "Create workspace"}</Submit></Box>
      </Box>
      <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>Your answers help our team. Loop works the same for everyone.</Typography>
    </AuthForm>
  );
}

export default function CreateWorkspacePage() {
  const [setup, setSetup] = useState<WorkspaceSetup | null>(null);
  const [loadError, setLoadError] = useState("");
  const [step, setStep] = useState<3 | 4>(3);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [answers, setAnswers] = useState<Answers>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    authApi.workspaceSetup().then((data) => {
      setSetup(data);
      setName(data.suggested_name);
      setAddress(data.suggested_address || addressFrom(data.suggested_name));
    }).catch((err) => {
      if ((err as { status?: number }).status === 401) window.location.assign("/sign-in?next=/create-workspace");
      else setLoadError(message(err));
    });
  }, []);

  const create = async () => {
    if (!setup) return;
    setBusy(true);
    setError("");
    const about = Object.fromEntries(setup.questions.filter((q) => (answers[q.id] || []).length)
      .map((q) => [q.id, q.multiple ? answers[q.id] : answers[q.id][0]]));
    try {
      const { slug } = await authApi.createWorkspace(name.trim(), address.trim(), about);
      window.location.assign(workspacePath(slug));
    } catch (err) {
      const text = message(err);
      setBusy(false);
      // The address was taken meanwhile: back to step 3, where the live check shows it and suggests another.
      if (/address/i.test(text)) { setStep(3); setAddress(address.trim()); }
      setError(text);
    }
  };

  let body;
  if (loadError) {
    body = <AuthForm title="Something went wrong" intro={loadError}><FootNote><TextLink href="/enter">Back</TextLink></FootNote></AuthForm>;
  } else if (!setup) {
    body = <AuthForm title="Name your workspace" intro="Loading…" />;
  } else if (setup.refusal) {
    body = (
      <AuthForm title="You can't create a workspace" intro={setup.refusal}>
        <FootNote><TextLink href="/enter">Enter a workspace</TextLink></FootNote>
      </AuthForm>
    );
  } else if (step === 3) {
    body = (
      <>
        <WorkspaceStep setup={setup} name={name} setName={setName} address={address} setAddress={setAddress} onNext={() => { setError(""); setStep(4); }} />
        {error ? <Box sx={{ mt: 2 }}><Notice>{error}</Notice></Box> : null}
      </>
    );
  } else {
    body = <AboutStep setup={setup} answers={answers} setAnswers={setAnswers} busy={busy} error={error} onBack={() => setStep(3)} onCreate={() => void create()} />;
  }
  return <AuthFrame step={setup && !setup.refusal ? step : undefined} wide={step === 4 && Boolean(setup && !setup.refusal)}>{body}</AuthFrame>;
}
