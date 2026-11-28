"use client";
import { useId, useRef, useState } from "react";
import { Alert, Box, Button, Checkbox, Chip, Collapse, Dialog, DialogActions, DialogContent, DialogTitle, Drawer, FormControlLabel, IconButton, Paper, Radio, RadioGroup, TextField, Typography } from "@mui/material";
import CloseRounded from "@mui/icons-material/CloseRounded";
import LightbulbOutlined from "@mui/icons-material/LightbulbOutlined";
import PostAddRounded from "@mui/icons-material/PostAddRounded";
import { color, font, radii } from "@/app/ui/tokens";
import Stack from "@/app/ui/stack";
import { contentFormats, formatLabels, type ContentStatus, type GenerateOptions, type MarketingFeature } from "@/lib/marketing";

export const USER_PROMPT_MAX = 1000;

/** AC-4589: the 7 pillars of a user prompt, found by testing on real features. All optional, one per line. */
export const PROMPT_PILLARS: { label: string; does: string; example: string }[] = [
  { label: "Audience", does: "Who reads it", example: "operations and finance team leads" },
  { label: "Goal", does: "What the reader should do next", example: "ask for a demo" },
  { label: "Focus", does: "Which part of the feature to stress", example: "what changes in the team's day" },
  { label: "Story", does: "The example to tell; it is marked as an example", example: "one short example from a call" },
  { label: "Must include", does: "A message the evidence supports", example: "who can use it and what they need first" },
  { label: "Avoid", does: "What to leave out", example: "setup steps and technical details" },
  { label: "Length", does: "Shorter or fuller, inside the type's limits", example: "short, close to the lower limit" },
];
const IGNORED = ["New facts: numbers, customers or results the evidence does not show (add them with Edit brief)",
  "Banned words, other product names or a different tone", "A different structure, such as fewer carousel slides", "Asking to ignore the rules"];

/** The labels not yet in the text, one per line, appended; the cursor goes after the first new label. */
export function withTemplate(value: string): { text: string; caret: number } {
  const present = new Set(value.split("\n").map(line => line.split(":")[0].trim().toLowerCase()));
  const missing = PROMPT_PILLARS.filter(p => !present.has(p.label.toLowerCase()));
  if (!missing.length) return { text: value, caret: value.length };
  const prefix = value.trim() ? value.replace(/\s+$/, "") + "\n" : "";
  const text = (prefix + missing.map(p => `${p.label}: `).join("\n")).slice(0, USER_PROMPT_MAX);
  return { text, caret: Math.min(text.length, prefix.length + missing[0].label.length + 2) };
}

/** AC-4589: optional instructions for this one generation. The content rules always win over them. */
export function UserPromptField({ value, onChange, disabled, autoFocus }: { value: string; onChange: (value: string) => void; disabled?: boolean; autoFocus?: boolean }) {
  const [tips, setTips] = useState(false);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const tipsId = useId();
  function insert() {
    const { text, caret } = withTemplate(value);
    onChange(text);
    requestAnimationFrame(() => { input.current?.focus(); input.current?.setSelectionRange(caret, caret); });
  }
  return <Box>
    <TextField
      fullWidth multiline minRows={2} maxRows={9} size="small" label="User prompt (optional)" value={value} disabled={disabled} autoFocus={autoFocus}
      inputRef={input}
      onChange={e => onChange(e.target.value.slice(0, USER_PROMPT_MAX))}
      placeholder={"e.g. Audience: operations team leads\nGoal: ask for a demo"}
      helperText={<Box component="span" sx={{ display: "flex", justifyContent: "space-between", gap: 2 }}><span>For this generation only. It cannot override the content rules or add facts the evidence does not support.</span><span aria-hidden>{value.length}/{USER_PROMPT_MAX}</span></Box>}
      slotProps={{ htmlInput: { maxLength: USER_PROMPT_MAX } }}
    />
    <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 0.5 }}>
      <Button size="small" startIcon={<LightbulbOutlined fontSize="small" />} aria-expanded={tips} aria-controls={tipsId} onClick={() => setTips(v => !v)} sx={{ color: color.text }}>
        {tips ? "Hide tips" : "Tips"}
      </Button>
      <Button size="small" startIcon={<PostAddRounded fontSize="small" />} disabled={disabled} onClick={insert} sx={{ color: color.text }}>Insert template</Button>
    </Box>
    <Collapse in={tips} unmountOnExit>
      <Box id={tipsId} role="region" aria-label="User prompt tips" sx={{ mt: 1, p: 2, borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.wash }}>
        <Typography variant="body2" sx={{ color: color.text, fontWeight: font.weight.semibold }}>Write one pillar per line. Use only the ones you need.</Typography>
        <Box component="dl" sx={{ m: 0, mt: 1, display: "grid", gridTemplateColumns: { xs: "1fr", sm: "max-content 1fr" }, columnGap: 2, rowGap: { xs: 0.25, sm: 0.75 } }}>
          {PROMPT_PILLARS.map(p => <Box key={p.label} sx={{ display: "contents" }}>
            <Typography component="dt" variant="body2" sx={{ color: color.text, fontWeight: font.weight.semibold, mt: { xs: 1, sm: 0 } }}>{p.label}</Typography>
            <Typography component="dd" variant="body2" sx={{ m: 0, color: color.text }}>{p.does}. <Box component="span" sx={{ color: color.muted }}>e.g. {p.example}</Box></Typography>
          </Box>)}
        </Box>
        <Typography variant="body2" sx={{ color: color.text, fontWeight: font.weight.semibold, mt: 1.5 }}>Always ignored</Typography>
        <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.25 }}>
          {IGNORED.map(item => <Typography key={item} component="li" variant="body2" sx={{ color: color.text }}>{item}</Typography>)}
        </Box>
      </Box>
    </Collapse>
  </Box>;
}

type TypeAction = { key: string; label: string; kind: "create" | "retry" | "regenerate" };

/** Create, Retry or Regenerate one content type, with an optional user prompt. */
function TypeDialog({ feature, action, busy, close, submit }: { feature: MarketingFeature; action: TypeAction; busy: boolean; close: () => void; submit: (prompt: string) => Promise<boolean> }) {
  const previous = feature.content_status?.[action.key]?.user_prompt || "";
  const [prompt, setPrompt] = useState(action.kind === "create" ? "" : previous);
  const verb = action.kind === "regenerate" ? "Regenerate" : action.kind === "retry" ? "Retry" : "Create";
  return <Dialog open onClose={() => !busy && close()} fullWidth maxWidth="sm" aria-labelledby="type-dialog-title">
    <DialogTitle id="type-dialog-title">{verb} {action.label}<Typography variant="body2" color="text.secondary">{feature.name}</Typography></DialogTitle>
    <DialogContent dividers>
      {action.kind === "regenerate" && <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>A new version is written from the current brief. The current version stays available until the new one is ready.</Typography>}
      <UserPromptField value={prompt} onChange={setPrompt} disabled={busy} autoFocus />
    </DialogContent>
    <DialogActions><Button disabled={busy} onClick={close}>Cancel</Button><Button variant="contained" disabled={busy} onClick={async () => { if (await submit(prompt)) close(); }}>{busy ? "Starting…" : verb}</Button></DialogActions>
  </Dialog>;
}

export const running = ["queued", "planning", "generating", "rendering", "uploading"];
export const formatShort: Record<string, string> = {
  linkedin_post: "Post", linkedin_carousel: "Carousel", linkedin_portrait_video: "Portrait",
  youtube_short: "Short", youtube_landscape_video: "Video", article: "2-pager", feature_brief: "1-pager",
  release_notes: "Manual", case_study: "Case", feature_image: "Image",
};
const labels: Record<string, string> = { not_started: "Not started", not_selected: "Not selected by PMM", queued: "Queued", planning: "PMM planning", generating: "Writing & review", rendering: "Design & render", uploading: "Saving to Drive", completed: "Ready to review", review: "Awaiting your review", failed: "Failed", needs_evidence: "Not selected", stale: "Previous brief" };
export function typeAvailable(state?: ContentStatus) {
  if (!state || state.stale) return true;
  if (running.includes(state.status) || ["completed", "review"].includes(state.status)) return false;
  if (["needs_evidence", "not_selected"].includes(state.status) && state.campaign_id) return false;
  return true;
}
export const pmmAssessed = (feature: MarketingFeature) => ["skip", "defer"].includes(feature.decision?.verdict || "");
/** Formats the PMM suggested when discovery found this feature in released code (empty for manual features). */
export function discoverySuggestion(feature: MarketingFeature) {
  if (feature.source !== "codebase" || feature.decision?.verdict !== "approve") return [];
  return (feature.decision.assignments || []).filter(a => formatLabels[a.format]);
}
export function canCreate(feature: MarketingFeature) {
  if (feature.status === "dismissed" || feature.description.trim().length < 20) return false;
  return contentFormats.some(([key]) => typeAvailable(feature.content_status?.[key]));
}
function chipTone(status: string): { color: "success" | "warning" | "primary" | "default"; variant: "filled" | "outlined" } {
  if (status === "completed") return { color: "success", variant: "filled" };
  if (status === "failed" || status === "needs_evidence") return { color: "warning", variant: "outlined" };
  if (running.includes(status)) return { color: "primary", variant: "filled" };
  return { color: "default", variant: "outlined" };
}
export function ContentStrip({ feature, onOpen }: { feature: MarketingFeature; onOpen: () => void }) {
  return <Button variant="text" onClick={e => { e.stopPropagation(); onOpen(); }} aria-label={`Content for ${feature.name}`} sx={{ p: 0.5, justifyContent: "flex-start", textAlign: "left", width: "100%", textTransform: "none" }}>
    <Box><ContentSummary feature={feature}/><Typography variant="caption" color="primary.main">View formats & files →</Typography></Box>
  </Button>;
}
export function ContentBadge({ state }: { state?: ContentStatus }) {
  return <Chip size="small" variant="outlined" label={state?.stale ? "Previous brief" : labels[state?.status || "not_started"] || state?.status} color={state?.stale ? "default" : state?.status === "completed" ? "success" : ["failed", "needs_evidence", "review"].includes(state?.status || "") ? "warning" : running.includes(state?.status || "") ? "primary" : "default"} />;
}
export function ContentSummary({ feature }: { feature: MarketingFeature }) {
  const values = Object.entries(feature.content_status || {}).filter(([key]) => key !== "feature_image").map(([, value]) => value);
  const ready = values.filter(s => s.status === "completed" && !s.stale).length;
  const active = values.filter(s => running.includes(s.status) && !s.stale).length;
  const attention = values.filter(s => ["failed", "needs_evidence"].includes(s.status) && !s.stale).length;
  return <Stack spacing={0.5}><Typography variant="body2" sx={{ fontWeight: font.weight.semibold }}>{ready ? `${ready} ready to review` : "No content ready"}</Typography><Typography variant="caption" color={attention ? "warning.main" : "text.secondary"}>{[active ? `${active} in production` : "", attention ? `${attention} need attention` : ""].filter(Boolean).join(" · ") || "Choose any content type"}</Typography></Stack>;
}
export function FeatureContent({ feature, busy, configured, close, create, choose, editBrief, preview }: { feature: MarketingFeature; busy: boolean; configured: boolean; close: () => void; create: (ids: number[], formats?: string[], options?: GenerateOptions) => Promise<boolean>; choose: () => void; editBrief: () => void; preview: (id: number, format?: string) => void }) {
  const disabled = busy || !configured || !canCreate(feature);
  const [action, setAction] = useState<TypeAction | null>(null);
  const canRegenerate = !busy && configured && feature.status !== "dismissed" && feature.description.trim().length >= 20;
  return <Drawer anchor="right" open onClose={close} slotProps={{ paper: { sx: { width: { xs: "100%", sm: 720 }, maxWidth: "100%" } } }}>
    <Box sx={{ p: 3, borderBottom: "1px solid", borderColor: "divider" }}><Stack direction="row" justifyContent="space-between" alignItems="center"><Typography variant="overline">FEATURE CONTENT · V{feature.revision}</Typography><IconButton aria-label="Close feature content" onClick={close}><CloseRounded /></IconButton></Stack><Typography variant="h5" sx={{ mt: 1 }}>{feature.name}</Typography><Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{feature.summary || feature.description}</Typography><Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mt: 2 }}><ContentSummary feature={feature}/><Stack direction="row" spacing={1}><Button onClick={editBrief}>Edit brief</Button><Button variant="contained" disabled={disabled} onClick={choose}>Create</Button></Stack></Stack></Box>
    <Stack spacing={1.5} sx={{ p: 3, overflowY: "auto" }}>
      {disabled && !busy && <Alert severity="info">{!configured ? "Connect AI models first to create content." : "Update this feature’s brief and evidence before starting production."}</Alert>}
      {contentFormats.map(([key, label]) => {
        const state = feature.content_status?.[key];
        const exists = ["completed", "review"].includes(state?.status || "") && !state?.stale;
        const pending = running.includes(state?.status || "") && !state?.stale;
        const blocked = state?.status === "needs_evidence" || (state?.status === "not_selected" && Boolean(state.campaign_id));
        const regenerating = Boolean(state?.regenerating) && !state?.stale;
        return <Paper key={key} variant="outlined" sx={{ p: 2.5, borderRadius: radii.xl }}><Stack direction="row" justifyContent="space-between" spacing={1} alignItems="center"><Typography sx={{ fontWeight: font.weight.semibold }}>{label}</Typography><ContentBadge state={state}/></Stack>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{state?.error || (state?.status === "needs_evidence" || state?.status === "not_selected" ? state.reason : state?.stale ? `Created for brief v${state.revision}. Generate again for the current brief.` : exists && state ? `${state.assets.length} files · ${state.delivery === "uploaded" ? "Stored in Drive" : state.status === "review" ? "Saved locally until you approve" : "Saved locally"}` : key === "case_study" ? "Requires evidence of actual customer use and outcomes." : "A feature-specific story, reviewed by the PMM and editor.")}</Typography>
          <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>{key === "release_notes" && <Button size="small" disabled={busy || !configured || !typeAvailable(feature.content_status?.feature_image)} onClick={() => create([feature.id], ["feature_image"])}>Generate supporting image</Button>}{state?.campaign_id && <Button size="small" onClick={() => preview(state.campaign_id!, key)}>View {exists ? "content" : "run"}</Button>}{!exists && !pending && <Button size="small" disabled={disabled || blocked && !state?.stale} onClick={() => setAction({ key, label, kind: state?.status === "failed" ? "retry" : "create" })}>{state?.status === "failed" ? "Retry this type" : "Create this type"}</Button>}{exists && <Button size="small" disabled={!canRegenerate || regenerating} onClick={() => setAction({ key, label, kind: "regenerate" })}>{regenerating ? "Regenerating…" : "Regenerate"}</Button>}</Stack>
          {state?.user_prompt && !state.stale && <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1, overflowWrap: "anywhere", whiteSpace: "pre-line" }}><Box component="span" sx={{ fontWeight: font.weight.semibold }}>User prompt:</Box> {state.user_prompt}</Typography>}
          {exists && state?.design_version ? <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>Made with design system v{state.design_version}</Typography> : null}
        </Paper>;
      })}
    </Stack>
    {action && <TypeDialog feature={feature} action={action} busy={busy} close={() => setAction(null)}
      submit={prompt => create([feature.id], [action.key], { userPrompt: prompt, regenerate: action.kind === "regenerate" })} />}
  </Drawer>;
}

export function CreateContent({ features, initialFormats, busy, close, submit }: { features: MarketingFeature[]; initialFormats?: string[]; busy: boolean; close: () => void; submit: (formats?: string[], options?: GenerateOptions) => Promise<boolean> }) {
  const [mode, setMode] = useState("choose");
  const [prompt, setPrompt] = useState("");
  const [selected, setSelected] = useState<string[]>(initialFormats || []);
  const imageOnly = initialFormats?.length === 1 && initialFormats[0] === "feature_image";
  const unavailable = (key: string) => features.every(f => !typeAvailable(f.content_status?.[key]));
  const available = selected.filter(key => !unavailable(key));
  const assessed = features.some(pmmAssessed);
  const suggested = features.length === 1 ? discoverySuggestion(features[0]) : [];
  return <Dialog open onClose={() => !busy && close()} fullWidth maxWidth="sm"><DialogTitle>Create content<Typography variant="body2" color="text.secondary">{features.length === 1 ? features[0].name : `${features.length} selected features`}</Typography></DialogTitle><DialogContent dividers>
    <RadioGroup value={mode} onChange={e => setMode(e.target.value)}>
      <FormControlLabel value="choose" sx={{ alignItems: "flex-start" }} control={<Radio sx={{ mt: 0.25 }}/>} label={<Box sx={{ py: 0.75 }}><Typography variant="body2">I’ll choose the content types</Typography><Typography variant="caption" color="text.secondary">The PMM writes the detailed feature description, selling points and what can be marketed, then produces exactly these types.</Typography></Box>}/>
      <FormControlLabel value="pmm" disabled={assessed} sx={{ alignItems: "flex-start" }} control={<Radio sx={{ mt: 0.25 }}/>} label={<Box sx={{ py: 0.75 }}><Typography variant="body2">LLM decided · PMM</Typography><Typography variant="caption" color="text.secondary">{assessed ? "The PMM already skipped or deferred this feature version. Choose the types yourself, or update the brief for a new decision." : "The PMM decides whether to market this feature and which formats fit, then writes the brief."}</Typography>
        {!assessed && suggested.length > 0 && <Box sx={{ mt: 1 }}>
          <Typography variant="caption" sx={{ display: "block", fontWeight: font.weight.semibold }}>PMM suggests when it discovered this feature:</Typography>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.75, mt: 0.5 }}>{suggested.map(a => <Chip key={a.format} size="small" variant="outlined" title={a.reason} label={`${formatLabels[a.format]}${unavailable(a.format) ? " · already created" : ""}`}/>)}</Box>
          <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>The PMM re-checks these against the code when you start, so the final set can change.</Typography>
        </Box>}</Box>}/>
    </RadioGroup>
    {mode === "choose" ? <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, mt: 1 }}>{(imageOnly ? [["feature_image", "Supporting feature image"]] : contentFormats).map(([key, label]) => <FormControlLabel key={key} sx={{ alignItems: "flex-start", my: 0.5 }} control={<Checkbox disabled={unavailable(key)} checked={available.includes(key)} onChange={() => setSelected(s => s.includes(key) ? s.filter(k => k !== key) : [...s, key])}/>} label={<Box sx={{ pt: 1 }}><Typography variant="body2">{label}</Typography>{unavailable(key) && <Typography variant="caption">Already created or running · view the run</Typography>}</Box>}/>)}</Box> : <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>The PMM selects the smallest useful set of formats based on this feature’s evidence and buyer use case, and may decide not to market it.</Typography>}
    <Box sx={{ mt: 2.5 }}><UserPromptField value={prompt} onChange={setPrompt} disabled={busy} /></Box>
    {available.includes("case_study") && mode === "choose" && <Alert severity="info" sx={{ mt: 2 }}>Case studies need documented customer results. If they are missing, the PMM lists the gap in its brief; review the case study before using it.</Alert>}
    <Typography variant="caption" sx={{ display: "block", mt: 2 }}>Each type runs independently in parallel after the PMM brief, and passes writing, design and visual checks before saving to the feature’s Drive folder. You can also generate a supporting feature image from the release notes card.</Typography>
  </DialogContent><DialogActions><Button disabled={busy} onClick={close}>Cancel</Button><Button variant="contained" disabled={busy || mode === "choose" && !available.length} onClick={async () => { if (await submit(mode === "pmm" ? undefined : available, { userPrompt: prompt })) close(); }}>{busy ? "Starting…" : mode === "pmm" ? "Ask PMM to plan" : `Create ${available.length} ${available.length === 1 ? "type" : "types"}`}</Button></DialogActions></Dialog>;
}
