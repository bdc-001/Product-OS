"use client";

/**
 * Settings → Product profile → Market (AC-4640): the country the workspace sells in, its languages, currency, phone
 * code and personal ID document. Films, examples and number formats follow it. Only the country is needed; the
 * other fields show the country's values and may be changed.
 */
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import { useEffect, useMemo, useState } from "react";
import { SaveFooter, SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, useToast } from "@/app/ui";
import { marketApi, type WorkspaceMarket } from "@/lib/platform";

// Languages a market can use (ISO 639-1); names come from the browser, in the reader's language.
const LANGUAGES = ["en", "hi", "bn", "ta", "te", "mr", "gu", "kn", "ml", "pa", "ur", "es", "pt", "fr", "de", "it", "nl", "sv", "pl", "tr",
  "ru", "ar", "he", "fa", "sw", "zu", "id", "ms", "tl", "th", "vi", "zh", "ja", "ko"];
const NONE = "none";
const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

function languageName(code: string) {
  try {
    return new Intl.DisplayNames(undefined, { type: "language" }).of(code) || code;
  } catch {
    return code;
  }
}

type Draft = { country: string; languages: string[]; currency: string; phone_code: string; id_document: string };
const toDraft = (m: WorkspaceMarket): Draft => ({ country: m.country, languages: m.languages, currency: m.currency, phone_code: m.phone_code, id_document: m.id_document });

export function MarketCard() {
  const toast = useToast();
  const [saved, setSaved] = useState<WorkspaceMarket | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);

  useEffect(() => {
    marketApi.get().then((m) => { setSaved(m); setDraft(toDraft(m)); }).catch((err) => setError(message(err)));
  }, []);
  const country = useMemo(() => saved?.countries.find((c) => c.code === draft?.country), [saved, draft?.country]);

  if (error) return <SettingsCard title="Market"><Banner severity="error">{error}</Banner></SettingsCard>;
  if (!saved || !draft) return <SettingsCard title="Market"><LoadingBlock rows={2} height={48} /></SettingsCard>;

  const canEdit = saved.can_edit;
  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(saved));
  const set = (patch: Partial<Draft>) => { setStatus(null); setDraft({ ...draft, ...patch }); };
  // A blank field follows the country: show its value as the placeholder.
  const hint = (value: string) => (country ? `${value} (from ${country.name})` : "");

  async function save() {
    if (!draft) return;
    setBusy(true);
    try {
      const next = await marketApi.save(draft);
      setSaved(next);
      setDraft(toDraft(next));
      setStatus({ tone: "success", message: "Saved. New content uses it." });
      toast("Market saved", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SettingsCard
      title="Market"
      description="Where you sell. Films and examples use it for people's names, languages, phone numbers, ID documents and number formats. Choose the country; the other fields follow it unless you change them."
      footer={<SaveFooter canEdit={canEdit} dirty={dirty} busy={busy} status={status} onSave={() => void save()} onReset={() => { setDraft(toDraft(saved)); setStatus(null); }} />}
    >
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        <TextField select size="small" label="Country" value={draft.country || NONE} onChange={(e) => set({ country: e.target.value === NONE ? "" : e.target.value })} disabled={!canEdit}
          helperText={draft.country ? undefined : "Not set: names, places and formats stay international."}>
          <MenuItem value={NONE}>Not set</MenuItem>
          {saved.countries.map((c) => <MenuItem key={c.code} value={c.code}>{c.name}</MenuItem>)}
        </TextField>
        <Autocomplete
          multiple
          size="small"
          options={LANGUAGES}
          value={draft.languages}
          onChange={(_, value) => set({ languages: value.slice(0, saved.max_languages) })}
          getOptionLabel={languageName}
          disabled={!canEdit}
          filterSelectedOptions
          renderValue={(value, getItemProps) => value.map((code, index) => <Chip size="small" label={languageName(code)} {...getItemProps({ index })} key={code} />)}
          renderInput={(params) => (
            <TextField {...params} label="Languages" placeholder={draft.languages.length ? "" : country ? country.languages.map(languageName).join(", ") : "English"}
              helperText="Main language first. Calls in films may switch between these." />
          )}
        />
        <TextField size="small" label="Currency" value={draft.currency} onChange={(e) => set({ currency: e.target.value.toUpperCase().slice(0, 3) })} disabled={!canEdit}
          placeholder={country?.currency || "e.g. EUR"} helperText={draft.currency ? undefined : hint(country?.currency || "") || "3-letter code"} />
        <TextField size="small" label="Phone code" value={draft.phone_code} onChange={(e) => set({ phone_code: e.target.value.replace(/[^+\d]/g, "").slice(0, 5) })} disabled={!canEdit}
          placeholder={country?.phone_code || "e.g. +44"} helperText={draft.phone_code ? undefined : hint(country?.phone_code || "") || "Used in phone numbers shown in films"} />
        <TextField size="small" label="Personal ID document" value={draft.id_document} onChange={(e) => set({ id_document: e.target.value.slice(0, 60) })} disabled={!canEdit}
          placeholder={country?.id_document || "national ID number"} sx={{ gridColumn: "1 / -1" }}
          helperText="The ID people there are asked for, used when a film shows private details being protected." />
      </Box>
    </SettingsCard>
  );
}
