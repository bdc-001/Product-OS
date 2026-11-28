"use client";

import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { ProductAreasCard } from "@/app/workspace/[workspace]/settings/profile/areas";
import { MarketCard } from "@/app/workspace/[workspace]/settings/profile/market";
import { MarketingPolicyCard } from "@/app/workspace/[workspace]/settings/profile/marketing-policy";
import { AdminNotice, fieldErrors, SaveFooter, SettingsCard, SettingsPage, useProfileDraft } from "@/app/workspace/[workspace]/settings/shared";
import { LoadingBlock, useToast } from "@/app/ui";
import { clockLabel } from "@/app/ui/platform";
import { useWorkspace } from "@/app/workspace";
import { platform } from "@/lib/platform";

const PRODUCT_KEYS = ["product_name", "company_name", "product_description", "website", "industries", "pm_personas", "product_modules"] as const;
const VOICE_KEYS = ["tone", "brand_rules", "film_rules", "banned_words", "product_names", "support_email", "newsletter_sender"] as const;
const JIRA_KEYS = ["project_keywords", "jira_scope_rules"] as const;
const TIMING_KEYS = ["standup_hour"] as const;
const BUILD_KEYS = ["data_branch", "prototype_kit"] as const;

const TONES = ["Clear and direct", "Warm and friendly", "Technical and precise", "Bold and energetic"];
const HOURS = Array.from({ length: 24 }, (_, h) => h);

function useCanEdit() {
  return useWorkspace().hasRole("admin");
}

function ProductCard() {
  const canEdit = useCanEdit();
  const toast = useToast();
  const form = useProfileDraft(PRODUCT_KEYS);
  if (!form.detail) return <LoadingBlock rows={3} height={56} />;
  const d = form.draft;
  return (
    <SettingsCard
      title="Product"
      description="Every prompt is grounded in this. Release notes, PRDs, campaigns and briefings name the product and its modules from here."
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => { const problem = fieldErrors.url(d.website); if (problem) toast(problem, { tone: "error" }); else void form.save("Product saved."); }} onReset={form.reset} />}
    >
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField size="small" label="Product name" value={d.product_name || ""} onChange={(e) => form.set({ product_name: e.target.value })} disabled={!canEdit} />
        <TextField size="small" label="Company" value={d.company_name || ""} onChange={(e) => form.set({ company_name: e.target.value })} disabled={!canEdit} />
        <TextField size="small" label="What it does" value={d.product_description || ""} onChange={(e) => form.set({ product_description: e.target.value })} disabled={!canEdit} multiline minRows={3} sx={{ gridColumn: "1 / -1" }} helperText="The problem, who has it, and how the product solves it." />
        <TextField size="small" label="Website" value={d.website || ""} onChange={(e) => form.set({ website: e.target.value })} disabled={!canEdit} placeholder="https://" />
        <TextField size="small" label="Industries" value={d.industries || ""} onChange={(e) => form.set({ industries: e.target.value })} disabled={!canEdit} placeholder="SaaS, fintech, retail" />
        <TextField size="small" label="Target buyers" value={d.pm_personas || ""} onChange={(e) => form.set({ pm_personas: e.target.value })} disabled={!canEdit} sx={{ gridColumn: "1 / -1" }} placeholder="e.g. Finance teams at mid-size companies, developers building voice apps" helperText="Who your product is for. Launches are chosen and written for them (see What is worth marketing below)." />
        <TextField size="small" label="Modules" value={d.product_modules || ""} onChange={(e) => form.set({ product_modules: e.target.value })} disabled={!canEdit} sx={{ gridColumn: "1 / -1" }} helperText="Comma-separated, main module first. Used to label features, notes and the roadmap." />
      </Box>
    </SettingsCard>
  );
}

function VoiceCard() {
  const canEdit = useCanEdit();
  const toast = useToast();
  const form = useProfileDraft(VOICE_KEYS);
  if (!form.detail) return null;
  const d = form.draft;
  const tone = d.tone || "";
  return (
    <SettingsCard
      title="Voice"
      description="How customer-facing writing sounds and who it comes from."
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => { const problem = fieldErrors.email(d.support_email); if (problem) toast(problem, { tone: "error" }); else void form.save("Voice saved."); }} onReset={form.reset} />}
    >
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField select size="small" label="Tone" value={tone} onChange={(e) => form.set({ tone: e.target.value })} disabled={!canEdit}>
          <MenuItem value="">Default</MenuItem>
          {[...TONES, ...(tone && !TONES.includes(tone) ? [tone] : [])].map((t) => (
            <MenuItem key={t} value={t}>
              {t}
            </MenuItem>
          ))}
        </TextField>
        <TextField size="small" label="Newsletter signed by" value={d.newsletter_sender || ""} onChange={(e) => form.set({ newsletter_sender: e.target.value })} disabled={!canEdit} helperText="Defaults to your first name." />
        <TextField size="small" type="email" label="Support email" value={d.support_email || ""} onChange={(e) => form.set({ support_email: e.target.value })} disabled={!canEdit} sx={{ gridColumn: "1 / -1" }} />
        <TextField size="small" label="Brand instructions" value={d.brand_rules || ""} onChange={(e) => form.set({ brand_rules: e.target.value })} disabled={!canEdit} multiline minRows={3} sx={{ gridColumn: "1 / -1" }} helperText="Naming and wording every generator follows, launch films included (their transcript, narration and on-screen text), e.g. 'Always write Acme Analytics in full; never say AA.'" />
        <TextField size="small" label="Film rules" value={d.film_rules || ""} onChange={(e) => form.set({ film_rules: e.target.value })} disabled={!canEdit} multiline minRows={2} sx={{ gridColumn: "1 / -1" }} slotProps={{ htmlInput: { maxLength: 1000 } }} helperText="What every launch film must or must not show, e.g. 'Every film shows a live customer call.' or 'No maps.' Empty: each film shows what its story needs." />
        <TextField
          size="small"
          label="Correct product names"
          value={d.product_names || ""}
          onChange={(e) => form.set({ product_names: e.target.value })}
          disabled={!canEdit}
          multiline
          minRows={3}
          placeholder={"Acme Billing = billing service, Invoicing\nHuman Handoff"}
          helperText="One name per line, spelled and capitalised exactly. After =, the wrong names to replace. Generated content is checked and rewritten when it uses a wrong name."
        />
        <TextField
          size="small"
          label="Banned words"
          value={d.banned_words || ""}
          onChange={(e) => form.set({ banned_words: e.target.value })}
          disabled={!canEdit}
          multiline
          minRows={3}
          placeholder="seamless, game-changing, guarantee, 100%"
          helperText="Words or phrases content must never use, separated by commas or lines. Generated content is checked and rewritten when it uses one."
        />
      </Box>
    </SettingsCard>
  );
}

function JiraScopeCard() {
  const canEdit = useCanEdit();
  const form = useProfileDraft(JIRA_KEYS);
  if (!form.detail) return null;
  const d = form.draft;
  return (
    <SettingsCard
      title="Relevance"
      description={
        <>
          How briefings decide a ticket or chat is about this product. Which Jira projects sync is set on the{" "}
          <Link component={NextLink} href="/settings/connections?provider=jira">
            Jira connection
          </Link>
          .
        </>
      }
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => void form.save("Saved. The next sync uses it.")} onReset={form.reset} />}
    >
      <Box sx={{ display: "grid", gap: 2 }}>
        <TextField size="small" label="Product keywords" value={d.project_keywords || ""} onChange={(e) => form.set({ project_keywords: e.target.value })} disabled={!canEdit} helperText="Comma-separated words that mark a ticket or chat as relevant." />
        <TextField size="small" label="Scope rules" value={d.jira_scope_rules || ""} onChange={(e) => form.set({ jira_scope_rules: e.target.value })} disabled={!canEdit} multiline minRows={3} helperText="Plain-language rules for edge cases, e.g. 'Support tickets count only when a developer from the team is assigned.'" />
      </Box>
    </SettingsCard>
  );
}

function TimingCard() {
  const canEdit = useCanEdit();
  const form = useProfileDraft(TIMING_KEYS);
  if (!form.detail) return null;
  const d = form.draft;
  return (
    <SettingsCard
      title="Workday"
      description={`Briefings cover work since this time on the previous working day (or today, after it). Times are in ${form.detail.timezone}; when pipelines run is set on each pipeline.`}
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => void form.save("Workday saved.")} onReset={form.reset} />}
    >
      <Box sx={{ maxWidth: 260 }}>
        <TextField select size="small" fullWidth label="Workday starts at" value={d.standup_hour ?? 9} onChange={(e) => form.set({ standup_hour: Number(e.target.value) })} disabled={!canEdit}>
          {HOURS.map((h) => (
            <MenuItem key={h} value={h}>
              {clockLabel(h, 0)}
            </MenuItem>
          ))}
        </TextField>
      </Box>
    </SettingsCard>
  );
}

function BuildCard() {
  const canEdit = useCanEdit();
  const form = useProfileDraft(BUILD_KEYS);
  if (!form.detail) return null;
  const d = form.draft;
  const kit = d.prototype_kit || "starter";
  return (
    <SettingsCard
      title="Code and prototypes"
      description="Which branch codebase answers read by default, and which UI kit new prototypes start from."
      footer={<SaveFooter canEdit={canEdit} dirty={form.dirty} busy={form.busy} status={form.status} onSave={() => void form.save("Saved.")} onReset={form.reset} />}
    >
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField size="small" label="Default data branch" value={d.data_branch || ""} onChange={(e) => form.set({ data_branch: e.target.value })} disabled={!canEdit} helperText="Leave empty to use the most recently indexed branch." />
        <TextField select size="small" label="Prototype kit" value={kit} onChange={(e) => form.set({ prototype_kit: e.target.value })} disabled={!canEdit}>
          <MenuItem value="starter">Starter (neutral UI kit)</MenuItem>
          {kit !== "starter" ? <MenuItem value={kit}>{kit[0].toUpperCase() + kit.slice(1)} kit</MenuItem> : null}
        </TextField>
      </Box>
    </SettingsCard>
  );
}

export default function ProfileSettings() {
  // Marketing-only mode hides the product-management cards (Jira and Cliq relevance, the briefing workday,
  // default branch and prototype kit). Each card saves only its own fields, so their values stay.
  const { marketingOnly } = useWorkspace();
  return (
    <SettingsPage subtitle="What every pipeline knows about your product. Changes apply to the next run; nothing already generated is rewritten.">
      <AdminNotice />
      <ProductCard />
      <MarketingPolicyCard />
      <MarketCard />
      <ProductAreasCard />
      <VoiceCard />
      {marketingOnly ? null : <JiraScopeCard />}
      {marketingOnly ? null : <TimingCard />}
      {marketingOnly ? null : <BuildCard />}
    </SettingsPage>
  );
}
