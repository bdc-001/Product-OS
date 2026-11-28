"use client";

/**
 * Settings → Brand voices (AC-4640 K1). The workspace's own voices, picked from each provider's live list with ▶.
 * Nobody pastes a voice ID. The Brand narrator is required for films; other film roles are optional.
 */
import AddIcon from "@mui/icons-material/Add";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlineRounded";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import SearchIcon from "@mui/icons-material/Search";
import StopRoundedIcon from "@mui/icons-material/StopRounded";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import CircularProgress from "@mui/material/CircularProgress";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import MenuItem from "@mui/material/MenuItem";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { SaveFooter, SettingsCard, SettingsPage } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWsHref } from "@/lib/paths";
import { CloneVoiceDialog } from "@/app/workspace/[workspace]/settings/voices/clone";
import MicNoneRoundedIcon from "@mui/icons-material/MicNoneRounded";
import { brandVoicesApi, type BrandVoice, type BrandVoiceLibrary, type Pronunciation, type PronunciationItem, type ProviderVoice, type VoiceEdit, type VoiceProvider } from "@/lib/brand-voices";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));
const PACES = [0.9, 0.95, 1, 1.05, 1.1];
// MUI shows nothing for an empty select value: "no role" and "no tone" use this stand-in.
const NONE = "none";
const toneLabel = (t: string) => (t ? t[0].toUpperCase() + t.slice(1) : "Natural (no direction)");

/** One shared player: ▶ on another voice stops the first. */
function usePlayer() {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState("");
  const [loading, setLoading] = useState("");
  const toast = useToast();
  useEffect(() => () => audio.current?.pause(), []);
  const toggle = useCallback((key: string, src: string) => {
    if (audio.current) audio.current.pause();
    if (playing === key) {
      setPlaying("");
      return;
    }
    const next = new Audio(src);
    audio.current = next;
    setLoading(key);
    next.onended = () => setPlaying("");
    next.onerror = () => {
      setLoading("");
      setPlaying("");
      // The audio element cannot read the server's reason: ask for it, so the message says what to fix.
      fetch(src, { credentials: "same-origin" })
        .then(async (response) => {
          const body = response.ok ? null : await response.json().catch(() => null);
          const detail = body && typeof body.detail === "string" ? body.detail : "";
          toast(detail || "This voice's sample could not be played.", { tone: "error" });
        })
        .catch(() => toast("This voice's sample could not be played.", { tone: "error" }));
    };
    next.play().then(() => { setLoading(""); setPlaying(key); }).catch(() => setLoading(""));
  }, [playing, toast]);
  return { playing, loading, toggle };
}

function PlayButton({ id, src, name, player }: { id: string; src: string; name: string; player: ReturnType<typeof usePlayer> }) {
  const active = player.playing === id;
  return (
    <Tooltip title={active ? "Stop" : "Play a sample"}>
      <IconButton size="small" aria-label={`${active ? "Stop" : "Play"} ${name}`} onClick={() => player.toggle(id, src)} sx={{ border: `1px solid ${color.hairline}`, flexShrink: 0 }}>
        {player.loading === id ? <CircularProgress size={16} /> : active ? <StopRoundedIcon fontSize="small" /> : <PlayArrowRoundedIcon fontSize="small" />}
      </IconButton>
    </Tooltip>
  );
}

function LibraryRow({ voice, library, player, onSave, onRemove }: {
  voice: BrandVoice; library: BrandVoiceLibrary; player: ReturnType<typeof usePlayer>;
  onSave: (id: number, patch: VoiceEdit) => Promise<void>; onRemove: (voice: BrandVoice) => void;
}) {
  const [draft, setDraft] = useState({ name: voice.name, description: voice.description });
  const [busy, setBusy] = useState(false);
  const canEdit = library.can_edit;
  const filmVoice = (library.film_providers || [library.film_provider]).includes(voice.provider);
  const dirty = draft.name !== voice.name || draft.description !== voice.description;
  const save = async (patch: VoiceEdit) => {
    setBusy(true);
    try { await onSave(voice.id, patch); } finally { setBusy(false); }
  };
  return (
    <Box sx={{ display: "grid", gap: 1.25, px: 1.5, py: 1.5 }}>
      <Box sx={{ display: "flex", gap: 1.25, alignItems: "center" }}>
        <PlayButton id={`lib-${voice.id}`} src={brandVoicesApi.sampleHref(voice.provider, voice.voice_id)} name={voice.name} player={player} />
        <TextField size="small" label="Name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} disabled={!canEdit} sx={{ flex: 1, minWidth: 0 }} slotProps={{ htmlInput: { maxLength: 60 } }} />
        <Typography sx={{ fontSize: font.size.label, color: color.muted, flexShrink: 0, display: { xs: "none", sm: "block" } }}>{voice.provider_label}</Typography>
        {canEdit ? <Tooltip title="Remove"><IconButton size="small" aria-label={`Remove ${voice.name}`} onClick={() => onRemove(voice)}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip> : null}
      </Box>
      <TextField size="small" label="Description" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} disabled={!canEdit}
        helperText="Gender, age, accent and tone, e.g. 'Female, 30s, British English, warm'. Used to cast this voice." slotProps={{ htmlInput: { maxLength: 300 } }} />
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "1.4fr 1fr 1.2fr auto" }, alignItems: "start" }}>
        <TextField select size="small" label="Role" value={voice.role || NONE} onChange={(e) => void save({ role: e.target.value === NONE ? "" : e.target.value })} disabled={!canEdit || busy}
          helperText={filmVoice ? undefined : `Films speak with ${(library.film_providers || [library.film_provider]).map((id) => library.providers.find((p) => p.id === id)?.label).join(" or ")}; this voice can present avatar videos.`}>
          <MenuItem value={NONE}>No fixed role</MenuItem>
          {library.roles.filter((r) => filmVoice || r.id === "presenter").map((r) => <MenuItem key={r.id} value={r.id}>{r.label}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Pace" value={voice.speed} onChange={(e) => void save({ speed: Number(e.target.value) })} disabled={!canEdit || busy}>
          {[...new Set([...PACES, voice.speed])].sort().map((p) => <MenuItem key={p} value={p}>{p === 1 ? "Normal" : `${p}×`}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Tone" value={voice.emotion || NONE} onChange={(e) => void save({ emotion: e.target.value === NONE ? "" : e.target.value })} disabled={!canEdit || busy}>
          {library.emotions.map((t) => <MenuItem key={t || NONE} value={t || NONE}>{toneLabel(t)}</MenuItem>)}
        </TextField>
        {canEdit ? (
          <PillButton size="small" disabled={!dirty || busy || !draft.name.trim()} onClick={() => void save({ name: draft.name, description: draft.description })} sx={{ mt: 0.25 }}>
            {busy ? "Saving…" : "Save"}
          </PillButton>
        ) : null}
      </Box>
    </Box>
  );
}

function Browser({ library, player, onAdded }: { library: BrandVoiceLibrary; player: ReturnType<typeof usePlayer>; onAdded: (next: BrandVoiceLibrary) => void }) {
  const toast = useToast();
  const href = useWsHref();
  const [provider, setProvider] = useState<VoiceProvider>(library.film_provider);
  const [q, setQ] = useState("");
  const [gender, setGender] = useState("");
  const [items, setItems] = useState<ProviderVoice[]>([]);
  const [cursor, setCursor] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState("");
  const [cloning, setCloning] = useState(false);
  const connected = library.providers.find((p) => p.id === provider)?.connected;
  const have = new Set(library.voices.filter((v) => v.provider === provider).map((v) => v.voice_id));

  const load = useCallback(async (more = false, from = "") => {
    setLoading(true);
    setError("");
    try {
      const page = await brandVoicesApi.browse(provider, { q: q.trim(), gender, cursor: more ? from : "" });
      setItems((prev) => (more ? [...prev, ...page.items] : page.items));
      setCursor(page.next_cursor);
    } catch (err) {
      setError(message(err));
      if (!more) setItems([]);
    } finally {
      setLoading(false);
    }
  }, [provider, q, gender]);

  useEffect(() => {
    if (!connected) { setItems([]); setCursor(""); return; }
    const timer = window.setTimeout(() => void load(), 350);
    return () => window.clearTimeout(timer);
  }, [connected, load]);

  async function add(item: ProviderVoice) {
    setAdding(item.voice_id);
    try {
      const role = (library.film_providers || [library.film_provider]).includes(provider) && !library.has_narrator ? "narrator" : "";
      onAdded(await brandVoicesApi.add({ provider, voice_id: item.voice_id, name: item.name.slice(0, 60), description: [item.gender, item.description].filter(Boolean).join(", ").slice(0, 300), language: item.language.slice(0, 16) || "en", role }));
      toast(role ? `${item.name} is now your brand narrator` : `${item.name} added`, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    } finally {
      setAdding("");
    }
  }

  return (
    <SettingsCard title="Add voices" description="Voices from your providers, loaded live with your workspace's keys. Play a sample, then add the ones that fit your brand. Or clone your own voice from a recording.">
      {library.providers.some((p) => p.id !== "heygen" && p.connected) ? (
        <Box>
          <PillButton size="small" variant="gray" startIcon={<MicNoneRoundedIcon />} disabled={library.voices.length >= library.max} onClick={() => setCloning(true)}>Clone a voice</PillButton>
          <CloneVoiceDialog open={cloning} library={library} onClose={() => setCloning(false)} onCloned={(next, note) => { setCloning(false); onAdded(next); toast(note, { tone: "success" }); }} />
        </Box>
      ) : null}
      <Tabs value={provider} onChange={(_, v) => setProvider(v)} variant="scrollable" allowScrollButtonsMobile sx={{ minHeight: 36, borderBottom: `1px solid ${color.hairline}` }}>
        {library.providers.map((p) => <Tab key={p.id} value={p.id} label={p.label} sx={{ minHeight: 36, textTransform: "none" }} />)}
      </Tabs>
      {!connected ? (
        <Banner severity="info">
          Connect {library.providers.find((p) => p.id === provider)?.label} in <a href={href("/settings/connections?provider=" + provider)}>Settings → Connections</a> to see its voices.
        </Banner>
      ) : (
        <>
          <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "1fr", sm: "1fr 160px" } }}>
            <TextField size="small" placeholder="Search by name or description" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search voices"
              slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
            <TextField select size="small" label="Gender" value={gender} onChange={(e) => setGender(e.target.value)}>
              <MenuItem value="">Any</MenuItem>
              <MenuItem value="female">Female</MenuItem>
              <MenuItem value="male">Male</MenuItem>
              <MenuItem value="neutral">Neutral</MenuItem>
            </TextField>
          </Box>
          {error ? <Banner severity="error">{error}</Banner> : null}
          {loading && !items.length ? <LoadingBlock rows={4} height={52} /> : null}
          {!loading && !error && !items.length ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>No voices match.</Typography> : null}
          <Box sx={{ display: "grid", border: items.length ? `1px solid ${color.hairline}` : 0, borderRadius: radii.lg, overflow: "hidden" }}>
            {items.map((item, index) => (
              <Box key={item.voice_id} sx={{ display: "flex", gap: 1.25, alignItems: "center", px: 1.5, py: 1, borderTop: index ? `1px solid ${color.hairline}` : 0 }}>
                {item.has_preview ? <PlayButton id={`${provider}-${item.voice_id}`} src={brandVoicesApi.sampleHref(provider, item.voice_id)} name={item.name} player={player} /> : <Box sx={{ width: 32, flexShrink: 0 }} />}
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>
                    {item.name}{item.own ? <Box component="span" sx={{ ml: 1, fontSize: font.size.label, fontWeight: font.weight.regular, color: color.muted }}>Your account</Box> : null}
                  </Typography>
                  <Typography sx={{ fontSize: font.size.label, color: color.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {[item.gender, item.language, item.description].filter(Boolean).join(" · ") || "No description"}
                  </Typography>
                </Box>
                {library.can_edit ? (
                  <PillButton size="small" variant="gray" startIcon={have.has(item.voice_id) ? undefined : <AddIcon />} disabled={have.has(item.voice_id) || adding === item.voice_id || library.voices.length >= library.max} onClick={() => void add(item)}>
                    {have.has(item.voice_id) ? "Added" : adding === item.voice_id ? "Adding…" : "Add"}
                  </PillButton>
                ) : null}
              </Box>
            ))}
          </Box>
          {cursor ? <Box><PillButton size="small" variant="text" disabled={loading} onClick={() => void load(true, cursor)}>{loading ? "Loading…" : "Show more"}</PillButton></Box> : null}
        </>
      )}
    </SettingsCard>
  );
}

function PronunciationCard({ library, player }: { library: BrandVoiceLibrary; player: ReturnType<typeof usePlayer> }) {
  const toast = useToast();
  const [data, setData] = useState<Pronunciation | null>(null);
  const [rows, setRows] = useState<(PronunciationItem & { key: number })[]>([]);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error"; message: string } | null>(null);
  const [error, setError] = useState("");
  const apply = (next: Pronunciation) => {
    setData(next);
    setRows(next.items.map((item, i) => ({ ...item, key: i + 1 })));
  };
  useEffect(() => {
    brandVoicesApi.pronunciation().then(apply).catch((err) => setError(message(err)));
  }, []);
  if (error) return <SettingsCard title="Pronunciation"><Banner severity="error">{error}</Banner></SettingsCard>;
  if (!data) return <SettingsCard title="Pronunciation"><LoadingBlock rows={2} height={48} /></SettingsCard>;
  const canEdit = library.can_edit;
  const plain = (list: PronunciationItem[]) => JSON.stringify(list.map(({ text, pronunciation, case_sensitive }) => [text.trim(), pronunciation.trim(), case_sensitive]));
  const dirty = plain(rows) !== plain(data.items);
  const saved = new Set(data.items.map((i) => i.text));
  const canPlay = data.synced && data.provider_connected && library.has_narrator && !dirty;
  const edit = (key: number, patch: Partial<PronunciationItem>) => { setStatus(null); setRows(rows.map((r) => (r.key === key ? { ...r, ...patch } : r))); };

  async function save() {
    setBusy(true);
    setStatus(null);
    try {
      const next = await brandVoicesApi.savePronunciation(rows.map(({ key: _key, ...item }) => item));
      apply(next);
      setStatus({ tone: "success", message: next.synced ? "Saved. Films use it from now on." : "Saved in Loop. Connect Cartesia and save again to use it in films." });
      toast("Pronunciation saved", { tone: "success" });
    } catch (err) {
      setStatus({ tone: "error", message: message(err) });
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SettingsCard
      title="Pronunciation"
      description="Words your voices should say your way: product names, brand terms, abbreviations. Loop sends this list to your voice provider; a film uses it only when its script has one of the words."
      footer={canEdit ? <SaveFooter canEdit={canEdit} dirty={dirty} busy={busy} status={status} onSave={() => void save()} onReset={() => { apply(data); setStatus(null); }} /> : undefined}
    >
      {data.items.length && !data.synced ? <Banner severity="warning">This list is not with your voice provider yet. Connect Cartesia, then save again.</Banner> : null}
      {rows.length === 0 ? <Typography sx={{ fontSize: font.size.body, color: color.muted }}>No words yet. Add one when a voice says a word wrong.</Typography> : null}
      {rows.map((row) => (
        <Box key={row.key} sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr auto", sm: "minmax(0, 1fr) minmax(0, 1.4fr) auto auto" }, alignItems: "center" }}>
          <TextField size="small" label="Word" value={row.text} onChange={(e) => edit(row.key, { text: e.target.value })} disabled={!canEdit} slotProps={{ htmlInput: { maxLength: 60 } }} />
          <TextField size="small" label="How to say it" value={row.pronunciation} onChange={(e) => edit(row.key, { pronunciation: e.target.value })} disabled={!canEdit}
            placeholder="e.g. ACK-mee" sx={{ gridColumn: { xs: "1 / -1", sm: "auto" }, gridRow: { xs: 2, sm: "auto" } }} slotProps={{ htmlInput: { maxLength: 200 } }} />
          <Tooltip title="Match capital letters exactly (e.g. an abbreviation)">
            <FormControlLabel control={<Checkbox size="small" checked={row.case_sensitive} onChange={(e) => edit(row.key, { case_sensitive: e.target.checked })} disabled={!canEdit} />}
              label={<Typography sx={{ fontSize: font.size.label }}>Aa</Typography>} sx={{ mr: 0, display: { xs: "none", sm: "flex" } }} />
          </Tooltip>
          <Box sx={{ display: "flex", gap: 0.5, justifyContent: "flex-end" }}>
            {canPlay && saved.has(row.text) ? <PlayButton id={`say-${row.text}`} src={brandVoicesApi.pronunciationSampleHref(row.text)} name={row.text} player={player} /> : null}
            {canEdit ? <Tooltip title="Remove"><IconButton size="small" aria-label={`Remove ${row.text || "word"}`} onClick={() => { setStatus(null); setRows(rows.filter((r) => r.key !== row.key)); }}><DeleteOutlineIcon fontSize="small" /></IconButton></Tooltip> : null}
          </Box>
        </Box>
      ))}
      {canEdit ? (
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
          <PillButton size="small" variant="gray" startIcon={<AddIcon />} disabled={rows.length >= data.max} onClick={() => setRows([...rows, { key: Date.now(), text: "", pronunciation: "", case_sensitive: false }])}>Add word</PillButton>
          <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Spell it the way it sounds, or use IPA. Save, then ▶ to hear your narrator say it.</Typography>
        </Box>
      ) : null}
    </SettingsCard>
  );
}

export default function BrandVoicesPage() {
  const toast = useToast();
  const confirm = useConfirm();
  const player = usePlayer();
  const [library, setLibrary] = useState<BrandVoiceLibrary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    brandVoicesApi.library().then(setLibrary).catch((err) => setError(message(err)));
  }, []);

  if (error) return <SettingsPage><Banner severity="error">{error}</Banner></SettingsPage>;
  if (!library) return <SettingsPage><LoadingBlock rows={4} height={72} /></SettingsPage>;

  async function save(id: number, patch: VoiceEdit) {
    try {
      setLibrary(await brandVoicesApi.edit(id, patch));
      toast("Voice saved", { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }

  async function remove(voice: BrandVoice) {
    const narrator = voice.role === "narrator";
    if (!(await confirm({ title: `Remove ${voice.name}?`, body: narrator ? "It is your brand narrator. New films wait until you choose another one. Films already made keep their voice." : "New films stop using it. Films already made keep their voice.", confirmLabel: "Remove", destructive: true }))) return;
    try {
      setLibrary(await brandVoicesApi.remove(voice.id));
      toast(`${voice.name} removed`, { tone: "success" });
    } catch (err) {
      toast(message(err), { tone: "error" });
    }
  }

  return (
    <SettingsPage subtitle="The voices your launch films and presenter videos speak with. Your voice is part of your brand: pick it here once, and every film uses it.">
      {!library.has_narrator ? (
        <Banner severity="warning">Choose a brand narrator. Launch films need one: add a {(library.film_providers || [library.film_provider]).map((id) => library.providers.find((p) => p.id === id)?.label).join(" or ")} voice below and set its role to Brand narrator.</Banner>
      ) : null}
      <SettingsCard title="Your voices" description="The narrator speaks in every film. Pin other voices to the speakers a film may need; a role without a voice is asked for when a film needs it. Avatar videos use the presenter, else the narrator.">
        {library.voices.length === 0 ? (
          <Typography sx={{ fontSize: font.size.body, color: color.muted }}>No voices yet. Add your first one below; it becomes your brand narrator.</Typography>
        ) : (
          <Box sx={{ display: "grid", border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden", "& > * + *": { borderTop: `1px solid ${color.hairline}` } }}>
            {library.voices.map((voice) => (
              <LibraryRow key={`${voice.id}-${voice.name}-${voice.description}`} voice={voice} library={library} player={player} onSave={save} onRemove={(v) => void remove(v)} />
            ))}
          </Box>
        )}
        {!library.can_edit ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Only owners, admins and Launches managers change the brand voices.</Typography> : null}
      </SettingsCard>
      {library.can_edit ? <Browser library={library} player={player} onAdded={setLibrary} /> : null}
      <PronunciationCard library={library} player={player} />
    </SettingsPage>
  );
}
