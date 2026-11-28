"use client";

/** Small building blocks shared by the sign-in pages (AuthFrame holds the layout). */
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import NextLink from "next/link";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Button from "@mui/material/Button";
import TextField, { type TextFieldProps } from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { PillButton } from "@/app/ui";
import { color, font, radii, typography } from "@/app/ui/tokens";
import { authApi, type AuthConfig } from "@/lib/auth";

export function AuthForm({ title, intro, onSubmit, children }: { title: string; intro?: ReactNode; onSubmit?: () => void; children?: ReactNode }) {
  return (
    <Box
      component={onSubmit ? "form" : "div"}
      noValidate
      onSubmit={onSubmit ? (event: FormEvent) => { event.preventDefault(); onSubmit(); } : undefined}
      sx={{ width: "100%", display: "grid", gap: 2.25 }}
    >
      <Box sx={{ mb: 0.5 }}>
        <Typography component="h1" sx={{ ...typography.headline, color: color.text }}>{title}</Typography>
        {intro ? <Typography component="div" sx={{ mt: 1, ...typography.body, color: color.muted }}>{intro}</Typography> : null}
      </Box>
      {children}
    </Box>
  );
}

/** Auth fields are 44px tall: a little more presence than in-app forms. */
export function Field({ sx, ...props }: TextFieldProps) {
  return <TextField fullWidth size="medium" sx={{ "& .MuiOutlinedInput-input": { py: "11.5px", px: "14px" }, ...sx }} {...props} />;
}

/** The form's main button. While busy it is disabled, shows a small spinner and keeps its busy label. */
export function Submit({ busy, disabled, children }: { busy?: boolean; disabled?: boolean; children: ReactNode }) {
  return (
    <PillButton type="submit" size="large" fullWidth disabled={busy || disabled} aria-busy={busy || undefined}
      startIcon={busy ? <CircularProgress size={16} thickness={5} color="inherit" aria-hidden /> : undefined}>
      {children}
    </PillButton>
  );
}

/** An error or a notice for the whole form (announced to screen readers). */
export function Notice({ tone = "error", children }: { tone?: "error" | "info"; children: ReactNode }) {
  if (!children) return null;
  return (
    <Typography role={tone === "error" ? "alert" : "status"} sx={{ fontSize: font.size.body, lineHeight: 1.5, color: tone === "error" ? color.danger : color.text }}>
      {children}
    </Typography>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Box component={NextLink} href={href} sx={{ color: color.brandText, fontSize: "inherit", fontWeight: font.weight.medium, textDecoration: "none", "&:hover": { textDecoration: "underline", textUnderlineOffset: "3px" } }}>
      {children}
    </Box>
  );
}

export function FootNote({ children }: { children: ReactNode }) {
  return <Typography component="div" sx={{ mt: 1, textAlign: "center", fontSize: font.size.caption, color: color.muted, lineHeight: 1.7 }}>{children}</Typography>;
}

/** The text to show for a failed auth call (AC-4590). The server's own messages are written for people and pass
 * through; network failures, proxy errors, crashes and unexplained validation errors get a plain sentence instead. */
export function message(err: unknown): string {
  const status = typeof (err as { status?: unknown })?.status === "number" ? (err as { status: number }).status : 0;
  const text = err instanceof Error ? err.message : String(err);
  if (!status && (err instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(text))) {
    return "Can't reach Loop right now. Check your internet connection and try again.";
  }
  if (status === 502 || status === 504) return "Loop is not reachable right now. Try again in a minute.";
  if (status >= 500 && status !== 503) return "Something went wrong on our side. Try again in a minute.";
  if (status === 422 && /^Something went wrong/.test(text)) return "Check the fields and try again.";
  return text || "Something went wrong. Please try again.";
}

/** Which sign-in methods the server offers (Google and Microsoft only when authn is configured). */
export function useAuthConfig(): AuthConfig | null {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  useEffect(() => {
    authApi.config().then(setConfig).catch(() => setConfig({ password: true, sso: false, providers: [] }));
  }, []);
  return config;
}

const PROVIDER_LABEL: Record<string, string> = { google: "Google", microsoft: "Microsoft" };

function ProviderMark({ provider }: { provider: string }) {
  // Brand marks keep their own colours (allowed: deliberate brand marks).
  if (provider === "google") {
    return (
      <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
        <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
        <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
        <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
        <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
      </svg>
    );
  }
  return (
    <svg width="18" height="18" viewBox="0 0 23 23" aria-hidden>
      <path fill="#f25022" d="M1 1h10v10H1z" /><path fill="#7fba00" d="M12 1h10v10H12z" />
      <path fill="#00a4ef" d="M1 12h10v10H1z" /><path fill="#ffb900" d="M12 12h10v10H12z" />
    </svg>
  );
}

/** "Continue with Google / Microsoft": asks the API for authn's sign-in page and goes there. */
export function SsoButtons({ config, intent, inviteToken = "", onError }: {
  config: AuthConfig | null; intent: "login" | "signup" | "invite"; inviteToken?: string; onError: (text: string) => void;
}) {
  const [busy, setBusy] = useState("");
  if (!config?.sso || !config.providers.length) return null;
  const start = async (provider: string) => {
    setBusy(provider);
    onError("");
    try {
      const { auth_url } = await authApi.ssoStart(provider, intent, inviteToken);
      window.location.assign(auth_url);
    } catch (err) {
      onError(message(err));
      setBusy("");
    }
  };
  return (
    <Box sx={{ display: "grid", gap: 1 }}>
      {config.providers.map((provider) => (
        <Button
          key={provider}
          variant="outlined"
          color="inherit"
          disabled={Boolean(busy)}
          onClick={() => void start(provider)}
          size="large"
          fullWidth
          sx={{
            position: "relative",
            fontWeight: font.weight.medium,
            borderColor: color.hairlineHover,
            bgcolor: color.raised,
            color: color.text,
            "&:hover": { borderColor: color.text, bgcolor: color.raised },
          }}
        >
          <Box component="span" aria-hidden sx={{ position: "absolute", left: 16, top: "50%", transform: "translateY(-50%)", display: "flex" }}>
            <ProviderMark provider={provider} />
          </Box>
          {busy === provider ? "Opening…" : `Continue with ${PROVIDER_LABEL[provider] || provider}`}
        </Button>
      ))}
    </Box>
  );
}

export function OrDivider({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, color: color.subtle, fontSize: font.size.label, textTransform: "uppercase", letterSpacing: font.tracking.overline }}>
      <Box sx={{ flex: 1, height: "1px", bgcolor: color.hairline }} />or<Box sx={{ flex: 1, height: "1px", bgcolor: color.hairline }} />
    </Box>
  );
}

export const PASSWORD_HINT = "10 to 128 characters. Do not use a common password or your email.";

/** A boxed note inside a form: `info` (blue, with an "i") or `success` (a confirmed fact, with a tick). */
export function InfoNote({ tone = "info", children }: { tone?: "info" | "success"; children: ReactNode }) {
  const success = tone === "success";
  return (
    <Box role="status" sx={{ display: "flex", gap: 1.25, alignItems: "flex-start", px: 1.75, py: 1.5, borderRadius: radii.md,
      bgcolor: success ? color.successFill : color.infoFill, color: color.text, fontSize: font.size.body, lineHeight: 1.5 }}>
      <Box component="span" aria-hidden sx={{ flexShrink: 0, mt: "2px", width: 18, height: 18, borderRadius: radii.round, display: "grid", placeItems: "center",
        bgcolor: success ? color.success : color.info, color: color.onInk, fontSize: 12, fontWeight: font.weight.bold }}>
        {success ? "✓" : "i"}
      </Box>
      <Box sx={{ minWidth: 0, overflowWrap: "anywhere" }}>{children}</Box>
    </Box>
  );
}

export type Choice = { id: string; label: string };

/**
 * One question as pill chips (AC-4622 "About you"). Single choice is a radio group (arrow keys move and select);
 * multiple choice is a group of checkboxes (Tab moves, Space toggles).
 */
export function ChoiceChips({ label, hint, options, value, multiple, onChange }: {
  label: string; hint?: string; options: Choice[]; value: string[]; multiple?: boolean; onChange: (next: string[]) => void;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const labelId = `q-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  const pick = (id: string) => {
    if (!multiple) return onChange([id]);
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  };
  const focusIndex = multiple ? -1 : Math.max(0, options.findIndex((o) => value.includes(o.id)));
  const onKey = (event: KeyboardEvent, index: number) => {
    if (multiple || !["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    const step = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
    const next = (index + step + options.length) % options.length;
    refs.current[next]?.focus();
    onChange([options[next].id]);
  };
  return (
    <Box>
      <Typography id={labelId} sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text, mb: 1.25 }}>
        {label}
        {hint ? <Box component="span" sx={{ ml: 0.75, fontWeight: font.weight.medium, color: color.muted, fontSize: font.size.caption }}>{hint}</Box> : null}
      </Typography>
      <Box role={multiple ? "group" : "radiogroup"} aria-labelledby={labelId} sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
        {options.map((option, index) => {
          const on = value.includes(option.id);
          return (
            <Box key={option.id} component="button" type="button" ref={(el: HTMLButtonElement | null) => { refs.current[index] = el; }}
              role={multiple ? "checkbox" : "radio"} aria-checked={on} tabIndex={multiple || index === focusIndex ? 0 : -1}
              onClick={() => pick(option.id)} onKeyDown={(event: KeyboardEvent) => onKey(event, index)}
              sx={{ display: "inline-flex", alignItems: "center", gap: 0.75, px: 1.75, py: 1.1, borderRadius: radii.pill, cursor: "pointer",
                font: "inherit", fontSize: font.size.body, lineHeight: 1.2, border: `1px solid ${on ? color.ink : color.hairlineHover}`,
                bgcolor: on ? color.ink : color.raised, color: on ? color.onInk : color.text,
                "&:hover": { bgcolor: on ? color.ink : color.hoverFill },
                "&:focus-visible": { outline: `2px solid ${color.focus}`, outlineOffset: 2 } }}>
              {on ? <Box component="span" aria-hidden sx={{ fontSize: 12 }}>✓</Box> : null}
              {option.label}
            </Box>
          );
        })}
      </Box>
    </Box>
  );
}
