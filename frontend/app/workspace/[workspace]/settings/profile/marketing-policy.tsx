"use client";

import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { SaveFooter, SettingsCard, useProfileDraft } from "@/app/workspace/[workspace]/settings/shared";
import { AppDialog, Banner, LoadingBlock } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { marketingPolicyApi, type BuiltInPolicy } from "@/lib/marketing-policy";

const POLICY_KEYS = ["marketing_bar", "marketing_always", "marketing_never", "launch_rules"] as const;

/** Loop's built-in PMM rules (the same for every workspace), read only. */
function BuiltInRulesDialog({ open, onClose, data, error }: { open: boolean; onClose: () => void; data: BuiltInPolicy | null; error: string }) {
  return (
    <AppDialog open={open} onClose={onClose} title="Loop's built-in PMM rules" maxWidth="md">
      <Box sx={{ display: "grid", gap: 2 }}>
        <Typography sx={{ fontSize: font.size.body, color: color.muted, lineHeight: 1.55 }}>
          Loop&apos;s PMM uses these rules for every workspace. You cannot change them. Your marketing policy (the fields on
          this card) is added where the text says so. Your company, product and target buyers are already filled in.
        </Typography>
        {error ? <Banner severity="error">{error}</Banner> : null}
        {!data && !error ? <LoadingBlock rows={4} height={40} /> : null}
        {data?.sections.map((section) => (
          <Box key={section.id} sx={{ display: "grid", gap: 1 }}>
            <Typography component="h3" sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>
              {section.title}
            </Typography>
            <Box
              component="pre"
              sx={{
                m: 0, p: 1.5, maxHeight: 360, overflow: "auto", whiteSpace: "pre-wrap", wordBreak: "break-word",
                fontFamily: font.family.mono, fontSize: font.size.caption, lineHeight: 1.6, color: color.text,
                bgcolor: color.hoverFill, border: `1px solid ${color.hairline}`, borderRadius: radii.md,
              }}
            >
              {section.text}
            </Box>
          </Box>
        ))}
      </Box>
    </AppDialog>
  );
}

/** What is worth marketing: the workspace's own policy, read by the PMM when it finds and judges released features. */
export function MarketingPolicyCard() {
  const canEdit = useWorkspace().hasRole("admin");
  const form = useProfileDraft(POLICY_KEYS);
  const [open, setOpen] = useState(false);
  const [builtIn, setBuiltIn] = useState<BuiltInPolicy | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    marketingPolicyApi
      .builtIn()
      .then(setBuiltIn)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  if (!form.detail) return <LoadingBlock rows={3} height={56} />;
  const d = form.draft;
  const bars = builtIn?.bars ?? [];
  const bar = d.marketing_bar || builtIn?.default_bar || "balanced";
  const chosen = bars.find((item) => item.id === bar);

  return (
    <SettingsCard
      title="What is worth marketing"
      action={
        <Tooltip title="View Loop's built-in PMM rules">
          <IconButton size="small" aria-label="View Loop's built-in PMM rules" aria-haspopup="dialog" onClick={() => setOpen((value) => !value)}>
            <VisibilityOutlinedIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      }
      description="Loop's PMM reads this when it finds released features and decides which ones to market. It also uses your target buyers and industries from Product. Loop's built-in rules always apply too: select the eye icon to read them."
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => void form.save("Marketing policy saved. The next discovery uses it.")} onReset={form.reset} />}
    >
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField
          select
          size="small"
          label="How strict should the PMM be?"
          value={bars.length ? bar : ""}
          onChange={(e) => form.set({ marketing_bar: e.target.value })}
          disabled={!canEdit || !bars.length}
          sx={{ gridColumn: "1 / -1" }}
          helperText={chosen ? chosen.rule : "Loading the choices…"}
        >
          {bars.map((item) => (
            <MenuItem key={item.id} value={item.id}>
              {item.label}
              {item.id === builtIn?.default_bar ? " (default)" : ""}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          size="small"
          label="Always worth marketing"
          value={d.marketing_always || ""}
          onChange={(e) => form.set({ marketing_always: e.target.value })}
          disabled={!canEdit}
          multiline
          minRows={4}
          placeholder={"Integrations with other tools\nSmall tools buyers use every day"}
          helperText="Kinds of changes to market whenever the PMM finds them, one per line. A short line such as 'Public API' also lets features with that name pass Loop's check for developer-only work."
        />
        <TextField
          size="small"
          label="Never worth marketing"
          value={d.marketing_never || ""}
          onChange={(e) => form.set({ marketing_never: e.target.value })}
          disabled={!canEdit}
          multiline
          minRows={4}
          placeholder={"Pricing page changes\nSSO"}
          helperText="Kinds of changes the PMM must never market, one per line. Loop also removes any found feature whose name contains a short line here, such as 'SSO'."
        />
        <TextField
          size="small"
          label="Other rules for the PMM"
          value={d.launch_rules || ""}
          onChange={(e) => form.set({ launch_rules: e.target.value })}
          disabled={!canEdit}
          multiline
          minRows={2}
          sx={{ gridColumn: "1 / -1" }}
          slotProps={{ htmlInput: { maxLength: 3000 } }}
          helperText="Anything else the PMM must know when it decides, in plain words, e.g. 'Admin settings count only for enterprise plans.' or 'Never say a feature is free.' Empty: only the fields above and Loop's built-in rules apply."
        />
      </Box>
      <BuiltInRulesDialog open={open} onClose={() => setOpen(false)} data={builtIn} error={error} />
    </SettingsCard>
  );
}
