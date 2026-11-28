"use client";

import ArrowForwardRoundedIcon from "@mui/icons-material/ArrowForwardRounded";
import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useMemo } from "react";
import { AdminNotice, SaveFooter, SettingsCard, SettingsPage, useProfileDraft } from "@/app/workspace/[workspace]/settings/shared";
import { LoadingBlock, PillButton } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { AppearanceToggle, WorkspaceMark } from "@/app/workspace-switcher";

const NO_KEYS = [] as const;
const FALLBACK_ZONES = ["UTC", "Asia/Kolkata", "Asia/Singapore", "Asia/Dubai", "Europe/London", "Europe/Berlin", "America/New_York", "America/Chicago", "America/Los_Angeles", "Australia/Sydney"];

// Browsers list some zones under an old name (Chrome: Asia/Calcutta, not Asia/Kolkata). The saved zone and the common
// ones are always offered, so the field never shows empty and nobody picks another zone by mistake.
function timezones(saved = ""): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
  let listed: string[] = [];
  try {
    listed = intl.supportedValuesOf?.("timeZone") || [];
  } catch {
    listed = [];
  }
  return [...new Set([...(saved ? [saved] : []), ...FALLBACK_ZONES, ...listed])];
}

function WorkspaceCard({ canEdit }: { canEdit: boolean }) {
  const form = useProfileDraft(NO_KEYS, { name: true, timezone: true });
  const saved = form.detail?.timezone || "";
  const zones = useMemo(() => timezones(saved), [saved]);
  if (!form.detail) return <LoadingBlock rows={2} height={56} />;
  return (
    <SettingsCard
      title="Workspace"
      description="Schedules, briefing windows and timestamps all use this timezone."
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => void form.save("Workspace saved.")} onReset={form.reset} />}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
        <WorkspaceMark name={form.draft.name || form.detail.name} slug={form.detail.slug} size={44} />
        <Box sx={{ minWidth: 0 }}>
          <Typography sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold }}>{form.draft.name || form.detail.name}</Typography>
          <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
            {form.detail.slug} · {form.detail.kind === "organization" ? "Organization" : "Personal"} workspace
          </Typography>
        </Box>
      </Box>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField size="small" label="Workspace name" value={form.draft.name || ""} onChange={(event) => form.set({ name: event.target.value })} disabled={!canEdit} />
        <Autocomplete
      size="small"
          options={zones}
          value={form.draft.timezone || null}
          onChange={(_, value) => value && form.set({ timezone: value })}
          disabled={!canEdit}
          renderInput={(params) => <TextField {...params} label="Timezone" />}
        />
      </Box>
    </SettingsCard>
  );
}

function SetupCard() {
  const form = useProfileDraft(NO_KEYS);
  if (!form.detail) return null;
  const steps = form.detail.onboarding.steps;
  const done = steps.filter((s) => s.done).length;
  return (
    <SettingsCard
      title="Setup"
      description={done === steps.length ? "Every setup step is complete." : `${done} of ${steps.length} setup steps done. The rest unlock more pipelines.`}
      footer={
        <PillButton size="small" variant="gray" href="/onboarding" endIcon={<ArrowForwardRoundedIcon />}>
          {done === steps.length ? "Review setup" : "Continue setup"}
                    </PillButton>
      }
    >
      <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        {steps.map((step) => (
          <Box key={step.id} sx={{ display: "flex", alignItems: "center", gap: 1.25 }}>
            <Box sx={{ width: 20, height: 20, borderRadius: radii.round, display: "grid", placeItems: "center", bgcolor: step.done ? color.success : "transparent", border: step.done ? "none" : `1.5px solid ${color.hairline}` }}>
              {step.done ? <CheckRoundedIcon sx={{ fontSize: 14, color: color.onInk }} /> : null}
            </Box>
            <Typography sx={{ fontSize: font.size.body, color: step.done ? color.text : color.muted }}>{step.label}</Typography>
          </Box>
        ))}
      </Box>
    </SettingsCard>
  );
}

export default function GeneralSettings() {
  const { hasRole, marketingOnly } = useWorkspace();
  const canEdit = hasRole("admin");
  return (
    <SettingsPage subtitle={marketingOnly ? "Workspace basics and how the app looks on this device." : "Workspace basics, who briefings are for, and how the app looks on this device."}>
      <AdminNotice />
      <WorkspaceCard canEdit={canEdit} />
      <SettingsCard title="Appearance" description="Saved on this device. Match system follows your OS light or dark setting.">
        <Box>
          <AppearanceToggle />
        </Box>
      </SettingsCard>
      <SetupCard />
    </SettingsPage>
  );
}
