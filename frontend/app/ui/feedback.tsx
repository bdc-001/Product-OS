"use client";

import CheckCircleRoundedIcon from "@mui/icons-material/CheckCircleRounded";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import ErrorRoundedIcon from "@mui/icons-material/ErrorRounded";
import InfoRoundedIcon from "@mui/icons-material/InfoRounded";
import WarningRoundedIcon from "@mui/icons-material/WarningRounded";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import Typography from "@mui/material/Typography";
import { keyframes } from "@mui/material/styles";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppDialog, PillButton } from "@/app/ui/kit";
import { color, font, motion, radii, shadow, typography, zIndex } from "@/app/ui/tokens";

export type ToastTone = "success" | "info" | "warning" | "error";

const TONE_ICON = { success: CheckCircleRoundedIcon, info: InfoRoundedIcon, warning: WarningRoundedIcon, error: ErrorRoundedIcon };
const TONE_COLOR: Record<ToastTone, string> = { success: color.success, info: color.info, warning: color.warning, error: color.danger };

/**
 * The toast surface: an ink card (inverse of the page) with a tone icon, one line of copy, an optional
 * action and a close button. Used by `useToast()` and the platform's run notifications.
 */
export function ToastCard({ tone = "info", message, action, onClose }: { tone?: ToastTone; message: ReactNode; action?: ReactNode; onClose?: () => void }) {
  const Icon = TONE_ICON[tone];
  return (
    <Box
      role={tone === "error" ? "alert" : "status"}
      sx={{
        display: "flex",
        alignItems: "center",
        gap: 1.25,
        minWidth: 280,
        maxWidth: 440,
        pl: 1.75,
        pr: 0.75,
        py: 0.75,
        borderRadius: radii.lg,
        bgcolor: color.ink,
        color: color.onInk,
        boxShadow: shadow.raised,
      }}
    >
      <Box component="span" sx={{ display: "grid", placeItems: "center", width: 20, height: 20, borderRadius: radii.round, bgcolor: color.onInk, flexShrink: 0 }}>
        <Icon sx={{ fontSize: 20, color: TONE_COLOR[tone] }} />
      </Box>
      <Typography component="div" sx={{ ...typography.body, color: "inherit", flex: 1, minWidth: 0, py: 0.75 }}>{message}</Typography>
      {action ? <Box sx={{ flexShrink: 0, "& .MuiButton-root": { color: color.onInk, fontWeight: font.weight.semibold } }}>{action}</Box> : null}
      {onClose ? (
        <IconButton size="small" aria-label="Dismiss" onClick={onClose} sx={{ color: "inherit", opacity: 0.7, "&:hover": { opacity: 1, bgcolor: "rgba(127,127,127,0.18)", color: "inherit" } }}>
          <CloseRoundedIcon fontSize="small" />
        </IconButton>
      ) : null}
    </Box>
  );
}

type Toast = { id: number; tone: ToastTone; message: ReactNode; action?: { label: string; onClick: () => void } };
type ToastApi = (message: ReactNode, options?: { tone?: ToastTone; action?: { label: string; onClick: () => void } }) => void;

type ConfirmOptions = {
  title: ReactNode;
  body?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  /** Destructive actions get a red confirm button. */
  destructive?: boolean;
};
type ConfirmApi = (options: ConfirmOptions) => Promise<boolean>;

const ToastContext = createContext<ToastApi>(() => undefined);
const ConfirmContext = createContext<ConfirmApi>(async () => false);

/** `const toast = useToast(); toast("Saved", { tone: "success" })`. */
export function useToast(): ToastApi {
  return useContext(ToastContext);
}

/** `if (!(await confirm({ title: "Remove member?", destructive: true }))) return;` */
export function useConfirm(): ConfirmApi {
  return useContext(ConfirmContext);
}

/** How long a toast stays before it starts to fade, by tone (errors stay longer), and the fade itself. */
const TOAST_MS: Record<ToastTone, number> = { success: 3500, info: 4500, warning: 6000, error: 6000 };
const FADE_MS = 900;
const MAX_TOASTS = 5;
const slideIn = keyframes`from { opacity: 0; transform: translateX(24px); } to { opacity: 1; transform: none; }`;

export function FeedbackProvider({ children }: { children: ReactNode }) {
  // A stack, newest on top, at the top right: every toast() adds one, so a repeated mistake stacks its
  // messages, and each one fades out on its own timer (AC-4590).
  const [toasts, setToasts] = useState<(Toast & { leaving: boolean })[]>([]);
  const [ask, setAsk] = useState<(ConfirmOptions & { resolve: (ok: boolean) => void }) | null>(null);
  const seq = useRef(0);
  const timers = useRef(new Set<number>());

  useEffect(() => () => { timers.current.forEach((t) => window.clearTimeout(t)); }, []);
  const later = (fn: () => void, ms: number) => {
    const t = window.setTimeout(() => { timers.current.delete(t); fn(); }, ms);
    timers.current.add(t);
  };

  const dismiss = useCallback((id: number) => {
    setToasts((list) => list.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    later(() => setToasts((list) => list.filter((t) => t.id !== id)), FADE_MS);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const showToast = useCallback<ToastApi>((message, options) => {
    seq.current += 1;
    const id = seq.current;
    const tone = options?.tone || "info";
    setToasts((list) => [{ id, message, tone, action: options?.action, leaving: false }, ...list].slice(0, MAX_TOASTS));
    later(() => dismiss(id), TOAST_MS[tone]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dismiss]);

  const confirm = useCallback<ConfirmApi>((options) => new Promise<boolean>((resolve) => setAsk({ ...options, resolve })), []);

  const settle = (ok: boolean) => {
    ask?.resolve(ok);
    setAsk(null);
  };

  const confirmValue = useMemo(() => confirm, [confirm]);

  return (
    <ToastContext.Provider value={showToast}>
      <ConfirmContext.Provider value={confirmValue}>
        {children}
        <Box
          aria-live="polite"
          sx={{ position: "fixed", top: { xs: 12, md: 68 }, right: { xs: 12, md: 20 }, left: { xs: 12, sm: "auto" }, zIndex: zIndex.toast, display: "grid", gap: 1, justifyItems: "end", pointerEvents: "none" }}
        >
          {toasts.map((t) => (
            <Box
              key={t.id}
              sx={{
                pointerEvents: t.leaving ? "none" : "auto",
                maxWidth: "100%",
                animation: `${slideIn} ${motion.duration.slow}ms ${motion.enter}`,
                opacity: t.leaving ? 0 : 1,
                transform: t.leaving ? "translateX(24px)" : "none",
                transition: `opacity ${FADE_MS}ms ease-out, transform ${FADE_MS}ms ease-out`,
                "@media (prefers-reduced-motion: reduce)": { animation: "none", transform: "none" },
              }}
            >
              <ToastCard
                tone={t.tone}
                message={t.message}
                onClose={() => dismiss(t.id)}
                action={
                  t.action ? (
                    <PillButton
                      variant="text"
                      size="small"
                      onClick={() => {
                        t.action?.onClick();
                        dismiss(t.id);
                      }}
                    >
                      {t.action.label}
                    </PillButton>
                  ) : undefined
                }
              />
            </Box>
          ))}
        </Box>
        <AppDialog
          open={Boolean(ask)}
          onClose={() => settle(false)}
          title={ask?.title}
          titleId="confirm-dialog-title"
          maxWidth="xs"
          actions={
            <>
              <PillButton variant="text" onClick={() => settle(false)}>
                {ask?.cancelLabel || "Cancel"}
              </PillButton>
              <PillButton variant={ask?.destructive ? "danger" : "filled"} onClick={() => settle(true)} autoFocus>
                {ask?.confirmLabel || "Confirm"}
              </PillButton>
            </>
          }
        >
          {ask?.body ? <Typography sx={{ ...typography.body, color: color.muted }}>{ask.body}</Typography> : null}
        </AppDialog>
      </ConfirmContext.Provider>
    </ToastContext.Provider>
  );
}
