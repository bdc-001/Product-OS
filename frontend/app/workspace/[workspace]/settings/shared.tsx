"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Banner, PillButton, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { platform, type Profile, type WorkspaceDetail } from "@/lib/platform";

/** `action` sits next to the title (e.g. an icon button that opens a dialog). */
export function SettingsCard({ title, description, children, footer, tone, action }: { title: string; description?: ReactNode; children?: ReactNode; footer?: ReactNode; tone?: "danger"; action?: ReactNode }) {
  return (
    <Box component="section" sx={{ borderRadius: radii.xl, border: `1px solid ${tone === "danger" ? color.dangerLine : color.hairline}`, bgcolor: color.raised, overflow: "hidden", minWidth: 0 }}>
      <Box sx={{ p: { xs: 2, md: 2.5 }, display: "grid", gap: 2 }}>
        <Box>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, minWidth: 0 }}>
            <Typography component="h2" sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, letterSpacing: "-0.01em", color: tone === "danger" ? color.danger : color.text }}>
              {title}
            </Typography>
            {action}
          </Box>
          {description ? <Typography sx={{ mt: 0.5, fontSize: font.size.caption, color: color.muted, lineHeight: 1.55, maxWidth: 680 }}>{description}</Typography> : null}
        </Box>
        {children}
      </Box>
      {footer ? <Box sx={{ px: { xs: 2, md: 2.5 }, py: 1.5, borderTop: `1px solid ${color.hairline}`, bgcolor: color.hoverFill, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>{footer}</Box> : null}
    </Box>
  );
}

export function SettingsPage({ subtitle, children }: { subtitle?: string; children: ReactNode }) {
  return (
    <Box sx={{ px: { xs: 2, md: 4 }, py: { xs: 2.5, md: 3 }, maxWidth: 920, minWidth: 0 }}>
      {subtitle ? <Typography sx={{ mb: 2.5, fontSize: font.size.body, color: color.muted, lineHeight: 1.55, maxWidth: 680 }}>{subtitle}</Typography> : null}
      <Box sx={{ display: "grid", gap: 2.5 }}>{children}</Box>
    </Box>
  );
}

export function AdminNotice() {
  const { hasRole, me } = useWorkspace();
  if (!me || hasRole("admin")) return null;
  return <Banner severity="info">You are a member of this workspace. Only owners and admins can change these settings.</Banner>;
}

/** Load the workspace once, edit a local draft of the fields a page owns, and save just those. */
export function useProfileDraft<K extends keyof Profile>(keys: readonly K[], extra: { name?: boolean; timezone?: boolean } = {}) {
  const { reload } = useWorkspace();
  const toast = useToast();
  const [detail, setDetail] = useState<WorkspaceDetail | null>(null);
  const [draft, setDraft] = useState<Pick<Profile, K> & { name?: string; timezone?: string }>({} as Pick<Profile, K>);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback(
    (next: WorkspaceDetail) => {
      setDetail(next);
      const values = Object.fromEntries(keys.map((key) => [key, next.profile[key]])) as Pick<Profile, K>;
      setDraft({ ...values, ...(extra.name ? { name: next.name } : {}), ...(extra.timezone ? { timezone: next.timezone } : {}) });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [keys.join(","), extra.name, extra.timezone],
  );

  useEffect(() => {
    platform
      .workspace()
      .then(apply)
      .catch((err) => setStatus({ tone: "error", message: err instanceof Error ? err.message : String(err) }));
  }, [apply]);

  const dirty = Boolean(
    detail &&
      (keys.some((key) => JSON.stringify(draft[key]) !== JSON.stringify(detail.profile[key])) ||
        (extra.name && draft.name !== detail.name) ||
        (extra.timezone && draft.timezone !== detail.timezone)),
  );

  async function save(message = "Saved.") {
    setBusy(true);
    setStatus(null);
    try {
      const profile = Object.fromEntries(keys.map((key) => [key, draft[key]])) as Partial<Profile>;
      const next = await platform.saveWorkspace({ profile, ...(extra.name ? { name: draft.name } : {}), ...(extra.timezone ? { timezone: draft.timezone } : {}) });
      apply(next);
      setStatus({ tone: "success", message });
      toast(message, { tone: "success" });  // AC-4590: every settings save confirms with a toast
      if (extra.name || extra.timezone) void reload();
    } catch (err) {
      const text = err instanceof Error ? err.message : String(err);
      setStatus({ tone: "error", message: text });
      toast(text, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const set = (patch: Partial<Pick<Profile, K> & { name: string; timezone: string }>) => {
    setStatus(null);
    setDraft((current) => ({ ...current, ...patch }));
  };

  const reset = () => detail && apply(detail);

  return { detail, draft, set, save, reset, dirty, busy, status };
}

export function SaveFooter({ dirty, busy, canEdit, onSave, onReset, status, label = "Save changes" }: { dirty: boolean; busy: boolean; canEdit: boolean; onSave: () => void; onReset: () => void; status: { tone: "success" | "error"; message: string } | null; label?: string }) {
  if (!canEdit) return null;
  return (
    <>
      <PillButton size="small" disabled={!dirty || busy} onClick={onSave}>
        {busy ? "Saving…" : label}
      </PillButton>
      {dirty && !busy ? (
        <PillButton size="small" variant="text" onClick={onReset} sx={{ color: color.muted }}>
          Discard
        </PillButton>
      ) : null}
      {/* Success and errors are top-right pop-ups (toasts); nothing is printed beside the button. */}
    </>
  );
}

/** AC-4590 inline validation: empty is allowed (the fields are optional); a value must have the right shape. */
export const fieldErrors = {
  email: (value?: string) => (value?.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim()) ? "Enter an email address, like support@acme.com." : ""),
  url: (value?: string) => (value?.trim() && !/^https?:\/\/[^\s.]+\.[^\s]+$/i.test(value.trim()) ? "Enter the full address, starting with https://" : ""),
  domains: (value?: string) => {
    const bad = (value || "").split(/[\s,;]+/).map((d) => d.trim()).filter(Boolean).filter((d) => !/^(?=.{3,253}$)([a-z0-9-]+\.)+[a-z]{2,}$/i.test(d.replace(/^@/, "")));
    return bad.length ? `Not a domain: ${bad.join(", ")}. Use names like acme.com.` : "";
  },
};
