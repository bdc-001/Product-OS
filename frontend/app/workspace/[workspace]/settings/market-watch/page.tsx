"use client";

/**
 * Settings → Market watch (AC-4640): the workspace's own market. Topics are plain words that make a news item
 * relevant; news words, region and "names that are everyday words" tune the competitor news search. Nothing here
 * comes from another company: a workspace without topics is scored against its product profile.
 */
import AddIcon from "@mui/icons-material/Add";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlineRounded";
import Box from "@mui/material/Box";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";
import { SaveFooter, SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { marketWatchApi, type MarketSettings, type MarketTopic } from "@/lib/market-watch";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

// Points a topic adds to an item's score (0-100). An item is shown at 30 points or more, when a core topic (or a
// named competitor) matched.
const SHOW_AT = 30;
const MAX_POINTS = 100;
const toPoints = (raw: string) => Math.max(0, Math.min(MAX_POINTS, Math.round(Number(raw) || 0)));
// Google News editions people pick most; names come from the browser in the reader's language.
const REGIONS = ["US", "GB", "CA", "AU", "NZ", "IE", "IN", "SG", "MY", "PH", "ID", "AE", "SA", "ZA", "NG", "KE", "DE", "FR", "ES", "IT", "NL", "BR", "MX", "JP", "KR"];

type TopicDraft = { key: number; label: string; core: boolean; weight: number; words: string; coreWith: string };
type Draft = { focus: string; topics: TopicDraft[]; ambiguous: string; terms: string; region: string };

let nextKey = 1;
const splitWords = (text: string) => text.split(/[,\n]/).map((w) => w.trim()).filter(Boolean);
const toDraftTopic = (t: MarketTopic): TopicDraft => ({ key: nextKey++, label: t.label, core: t.core, weight: t.weight, words: t.words.join(", "), coreWith: (t.core_with || []).join(", ") });
const toDraft = (s: MarketSettings): Draft => ({
  focus: s.focus,
  topics: s.topics.map(toDraftTopic),
  ambiguous: s.ambiguous_names.join(", "),
  terms: s.news_terms.join(", "),
  region: s.news_region,
});
const same = (a: Draft, b: Draft) =>
  JSON.stringify({ ...a, topics: a.topics.map(({ key: _key, ...t }) => t) }) === JSON.stringify({ ...b, topics: b.topics.map(({ key: _key, ...t }) => t) });

function regionName(code: string) {
  try {
    return new Intl.DisplayNames(undefined, { type: "region" }).of(code) || code;
  } catch {
    return code;
  }
}

export default function MarketWatchSettingsPage() {
  const toast = useToast();
  const [saved, setSaved] = useState<MarketSettings | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);

  const apply = (next: MarketSettings) => {
    setSaved(next);
    setDraft(toDraft(next));
  };
  useEffect(() => {
    marketWatchApi.settings().then(apply).catch((err) => setError(message(err)));
  }, []);

  const base = useMemo(() => (saved ? toDraft(saved) : null), [saved]);
  const dirty = Boolean(draft && base && !same(draft, base));
  const canEdit = Boolean(saved?.can_edit);

  if (error) return <SettingsPage><Banner severity="error">{error}</Banner></SettingsPage>;
  if (!saved || !draft) return <SettingsPage><LoadingBlock rows={4} height={72} /></SettingsPage>;

  const set = (patch: Partial<Draft>) => {
    setStatus(null);
    setDraft({ ...draft, ...patch });
  };
  const setTopic = (key: number, patch: Partial<TopicDraft>) => set({ topics: draft.topics.map((t) => (t.key === key ? { ...t, ...patch } : t)) });
  const move = (index: number, by: number) => {
    const topics = [...draft.topics];
    const [row] = topics.splice(index, 1);
    topics.splice(index + by, 0, row);
    set({ topics });
  };

  async function save() {
    if (!draft) return;
    setBusy(true);
    setStatus(null);
    try {
      const next = await marketWatchApi.save({
        focus: draft.focus,
        topics: draft.topics.map((t) => ({ label: t.label.trim(), core: t.core, weight: t.weight, words: splitWords(t.words), core_with: splitWords(t.coreWith) })),
        ambiguous_names: splitWords(draft.ambiguous),
        news_terms: splitWords(draft.terms),
        news_region: draft.region,
      });
      apply(next);
      setStatus({ tone: "success", message: "Saved. The next Market watch refresh uses it." });
      toast("Market watch saved", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  const footer = <SaveFooter canEdit={canEdit} dirty={dirty} busy={busy} status={status} onSave={() => void save()} onReset={() => { setDraft(toDraft(saved)); setStatus(null); }} />;
  const full = draft.topics.length >= saved.limits.topics;

  return (
    <SettingsPage subtitle="What Market watch looks for. News, competitor posts and AI updates are shown when they match your market. Everything here is your workspace's own.">
      {!canEdit ? <Banner severity="info">Only owners, admins and Market watch managers change these settings.</Banner> : null}

      <SettingsCard title="Focus" description="The category you compete in and what matters to buyers. The AI reads this when it summarises competitor news." footer={footer}>
        <TextField size="small" fullWidth multiline minRows={2} label="Focus" value={draft.focus} onChange={(e) => set({ focus: e.target.value })} disabled={!canEdit} slotProps={{ htmlInput: { maxLength: 1000 } }} />
      </SettingsCard>

      <SettingsCard
        title="Topics"
        description={`Market watch reads every news item, competitor post and AI update, and gives it points for each topic its words match. An item is shown when it has ${SHOW_AT} points or more and a core topic (or a competitor's name) matched; the rest is hidden behind "Show hidden". Each word also finds its plural, and a space also finds a hyphen. End a word with * to find any ending (bank* finds banking).`}
        footer={footer}
      >
        {draft.topics.length === 0 ? (
          <Box sx={{ display: "grid", gap: 1.25, p: 1.5, borderRadius: radii.md, bgcolor: color.wash }}>
            <Typography sx={{ fontSize: font.size.body, color: color.text }}>No topics yet. Until you add some, news is matched against your product profile:</Typography>
            {saved.profile_topics.length ? (
              saved.profile_topics.map((t) => (
                <Typography key={t.label} sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
                  <Box component="span" sx={{ fontWeight: font.weight.semibold, color: color.text }}>{t.label}:</Box> {t.words.join(", ")}
                </Typography>
              ))
            ) : (
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Your product profile is empty, so nothing is matched. Add topics here, or describe your product in Settings → Product profile.</Typography>
            )}
            {canEdit && saved.profile_topics.length ? (
              <Box>
                <PillButton size="small" variant="gray" onClick={() => set({ topics: saved.profile_topics.map(toDraftTopic) })}>Start from my product profile</PillButton>
              </Box>
            ) : null}
          </Box>
        ) : null}

        {draft.topics.map((topic, index) => (
          <Box key={topic.key} sx={{ display: "grid", gap: 1.5, p: 1.5, border: `1px solid ${color.hairline}`, borderRadius: radii.lg }}>
            <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "minmax(0, 1fr) 150px auto" }, alignItems: "center" }}>
              <TextField size="small" label="Topic name" value={topic.label} onChange={(e) => setTopic(topic.key, { label: e.target.value })} disabled={!canEdit} slotProps={{ htmlInput: { maxLength: 80 } }} />
              <TextField size="small" type="number" label="Points" value={topic.weight} onChange={(e) => setTopic(topic.key, { weight: toPoints(e.target.value) })}
                disabled={!canEdit} helperText={topic.weight >= SHOW_AT ? "Enough to show an item" : `0–${MAX_POINTS}`}
                slotProps={{ htmlInput: { min: 0, max: MAX_POINTS, step: 1, inputMode: "numeric" } }} />
              <Box sx={{ display: "flex", alignItems: "center", justifyContent: { xs: "space-between", sm: "flex-end" }, gap: 0.5 }}>
                <FormControlLabel
                  control={<Switch size="small" checked={topic.core} onChange={(e) => setTopic(topic.key, { core: e.target.checked })} disabled={!canEdit} />}
                  label={<Tooltip title="Core: this topic is your market, so a match can show an item. Off: it only adds points to items a core topic or a competitor already matched."><Typography sx={{ fontSize: font.size.label, color: color.text }}>Core</Typography></Tooltip>}
                  sx={{ mr: 0.5 }}
                />
                {canEdit ? (
                  <Box sx={{ display: "flex" }}>
                    <Tooltip title="Move up"><span><IconButton size="small" aria-label={`Move ${topic.label || "topic"} up`} disabled={index === 0} onClick={() => move(index, -1)}><ArrowUpwardIcon fontSize="small" /></IconButton></span></Tooltip>
                    <Tooltip title="Move down"><span><IconButton size="small" aria-label={`Move ${topic.label || "topic"} down`} disabled={index === draft.topics.length - 1} onClick={() => move(index, 1)}><ArrowDownwardIcon fontSize="small" /></IconButton></span></Tooltip>
                    <Tooltip title="Remove"><IconButton size="small" aria-label={`Remove ${topic.label || "topic"}`} onClick={() => set({ topics: draft.topics.filter((t) => t.key !== topic.key) })}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip>
                  </Box>
                ) : null}
              </Box>
            </Box>
            <TextField size="small" multiline minRows={2} label="Words" value={topic.words} onChange={(e) => setTopic(topic.key, { words: e.target.value })} disabled={!canEdit} helperText={`Separate with commas. Up to ${saved.limits.words}.`} />
            {!topic.core ? (
              <TextField size="small" label="Counts as core next to (optional)" value={topic.coreWith} onChange={(e) => setTopic(topic.key, { coreWith: e.target.value })} disabled={!canEdit} helperText="When one of these words is also in the item, this topic can show it on its own. Example: a regulation, next to the activity it rules." />
            ) : null}
          </Box>
        ))}

        {canEdit ? (
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
            <PillButton size="small" variant="gray" startIcon={<AddIcon />} disabled={full} onClick={() => set({ topics: [...draft.topics, { key: nextKey++, label: "", core: draft.topics.length === 0, weight: 20, words: "", coreWith: "" }] })}>
              Add topic
            </PillButton>
            <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{draft.topics.length} of {saved.limits.topics}</Typography>
          </Box>
        ) : null}
      </SettingsCard>

      <SettingsCard title="News search" description="Where the news comes from: for each competitor, Market watch searches Google News for its name together with news words. These settings shape that search; the topics above then decide what is shown." footer={footer}>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
          <TextField size="small" label="Extra news words" value={draft.terms} onChange={(e) => set({ terms: e.target.value })} disabled={!canEdit} helperText="Words of your market added to the search, e.g. payroll, HR. Separate with commas." />
          <TextField select size="small" label="News region" value={draft.region} onChange={(e) => set({ region: e.target.value })} disabled={!canEdit} helperText="The Google News edition to search.">
            <MenuItem value="">From the workspace market ({regionName(saved.timezone_region)})</MenuItem>
            {[...new Set([...REGIONS, ...(draft.region ? [draft.region] : [])])].map((code) => (
              <MenuItem key={code} value={code}>{regionName(code)}</MenuItem>
            ))}
          </TextField>
          <TextField size="small" label="Names that are also everyday words" value={draft.ambiguous} onChange={(e) => set({ ambiguous: e.target.value })} disabled={!canEdit} sx={{ gridColumn: "1 / -1" }} helperText="Competitor names or aliases that alone prove nothing (a rival named Echo, and 'an echo in the hall'). Market watch then needs the full name. Separate with commas." />
        </Box>
      </SettingsCard>
    </SettingsPage>
  );
}
