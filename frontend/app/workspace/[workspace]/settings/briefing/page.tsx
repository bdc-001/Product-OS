"use client";

import Box from "@mui/material/Box";
import FormControlLabel from "@mui/material/FormControlLabel";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import { useEffect, useState } from "react";
import { SaveFooter, SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useToast } from "@/app/ui";
import { color, font } from "@/app/ui/tokens";
import { platform, type DetectedIdentity, type Preferences } from "@/lib/platform";

/** Every member's own settings: how their scheduled briefing reaches them and how it knows them. */
export default function BriefingSettings() {
  const [saved, setSaved] = useState<Preferences | null>(null);
  const [draft, setDraft] = useState<Preferences | null>(null);
  const [detected, setDetected] = useState<DetectedIdentity | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);

  useEffect(() => {
    platform
      .preferences()
      .then(({ preferences, detected }) => {
        setSaved(preferences);
        setDraft(preferences);
        setDetected(detected);
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  if (error) return <SettingsPage><Banner severity="error">{error}</Banner></SettingsPage>;
  if (!draft || !saved) return <SettingsPage><LoadingBlock rows={2} height={120} label="Loading your briefing settings" /></SettingsPage>;

  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => setDraft({ ...draft, [key]: value });
  const toast = useToast();
  const save = async () => {
    setBusy(true);
    setStatus(null);
    try {
      const { preferences } = await platform.savePreferences(draft);
      setSaved(preferences);
      setDraft(preferences);
      setStatus({ tone: "success", message: "Saved." });
      toast("Briefing settings saved", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: err instanceof Error ? err.message : String(err) });
      toast(err instanceof Error ? err.message : String(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  };
  const footer = <SaveFooter dirty={dirty} busy={busy} canEdit onSave={save} onReset={() => setDraft(saved)} status={status} />;

  return (
    <SettingsPage subtitle="Your briefing is built from your own Jira and Cliq on the schedule your admin sets. These settings are yours alone.">
      <SettingsCard
        title="Delivery"
        description="After each scheduled briefing. You can always read it on the Week page."
        footer={footer}
      >
        <Box sx={{ display: "grid", gap: 1 }}>
          <FormControlLabel control={<Switch checked={draft.briefing_cliq} onChange={(e) => set("briefing_cliq", e.target.checked)} />} label="Send it to me on Cliq" />
          <FormControlLabel control={<Switch checked={draft.briefing_email} onChange={(e) => set("briefing_email", e.target.checked)} />} label="Email it to me from my own mailbox" />
          {draft.briefing_email ? (
            <TextField size="small" label="Email to" value={draft.briefing_email_to} onChange={(e) => set("briefing_email_to", e.target.value)} placeholder="Your SMTP from-address" sx={{ maxWidth: 420 }} />
          ) : null}
        </Box>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
          <PillButton variant="gray" size="small" href="/settings/connections?provider=cliq">Your Cliq connection</PillButton>
          <PillButton variant="gray" size="small" href="/settings/connections?provider=smtp">Your email connection</PillButton>
        </Box>
      </SettingsCard>
      <SettingsCard
        title="How the briefing knows you"
        description="Your briefing uses these to find messages meant for you and the replies you sent."
        footer={footer}
      >
        <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "repeat(2, minmax(0,1fr))" } }}>
          <TextField
            size="small"
            label="Your name"
            value={detected?.name || ""}
            slotProps={{ input: { readOnly: true } }}
            helperText={detected?.cliq_name ? "From your Cliq profile." : "From your sign-in. Connect Cliq to use your Cliq name."}
          />
          <TextField
            size="small"
            label="Your Cliq user ID"
            value={detected?.cliq_user_id || ""}
            placeholder="Not detected yet"
            slotProps={{ input: { readOnly: true } }}
            helperText={detected?.cliq_user_id ? "Detected when you connected Cliq. Messages that tag you are matched by it." : "Connect (or reconnect) your Cliq and it is detected automatically."}
          />
          <TextField
            size="small"
            label="Nicknames (optional)"
            value={draft.pm_cliq_mentions}
            onChange={(e) => set("pm_cliq_mentions", e.target.value)}
            placeholder="e.g. alex, sam"
            helperText="Other names people use for you in chat without tagging you, comma separated. A message containing one counts as meant for you, so avoid very short ones."
            sx={{ gridColumn: { sm: "1 / -1" } }}
          />
        </Box>
        {!detected?.cliq_user_id ? (
          <Box sx={{ fontSize: font.size.caption, color: color.muted }}>
            <PillButton variant="gray" size="small" href="/settings/connections?provider=cliq">Connect your Cliq</PillButton>
          </Box>
        ) : null}
      </SettingsCard>
    </SettingsPage>
  );
}
