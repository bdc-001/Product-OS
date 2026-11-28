"use client";

/**
 * Settings → Brand voices → Clone a voice (AC-4640 K1). The only place a voice is cloned: the clone joins the
 * library with a name, a description and the role chosen. Cartesia takes one recording, ElevenLabs up to five.
 */
import MicNoneRoundedIcon from "@mui/icons-material/MicNoneRounded";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import { DropZone } from "@/app/workspace/[workspace]/avatar/shared";
import { AppDialog, Banner, PillButton, Segmented } from "@/app/ui";
import { brandVoicesApi, type BrandVoiceLibrary } from "@/lib/brand-voices";

const AUDIO_ACCEPT = ".m4a,.mp3,.wav,.aac,.ogg,.flac,.webm,audio/*";
const MAX_SAMPLE_BYTES = 25 * 1024 * 1024;
// The languages Cartesia clones in; names come from the browser, in the reader's language.
const LANGUAGES = ["en", "es", "fr", "de", "it", "pt", "nl", "pl", "sv", "tr", "ru", "ar", "hi", "bn", "ta", "te", "mr", "gu", "kn", "ml", "ja", "ko", "zh", "id", "ms", "th", "vi", "tl"];
const NONE = "none";

function languageName(code: string) {
  try {
    return new Intl.DisplayNames(undefined, { type: "language" }).of(code) || code;
  } catch {
    return code;
  }
}

type Provider = "cartesia" | "elevenlabs";

export function CloneVoiceDialog({ open, library, onClose, onCloned }: {
  open: boolean;
  library: BrandVoiceLibrary;
  onClose: () => void;
  onCloned: (next: BrandVoiceLibrary, message: string) => void;
}) {
  const connected = (id: Provider) => Boolean(library.providers.find((p) => p.id === id)?.connected);
  const [provider, setProvider] = useState<Provider>(connected("cartesia") ? "cartesia" : "elevenlabs");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("en");
  const [role, setRole] = useState(!library.has_narrator && connected(library.film_provider as Provider) ? "narrator" : NONE);
  const [files, setFiles] = useState<File[]>([]);
  const [denoise, setDenoise] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const limit = provider === "cartesia" ? 1 : 5;
  const filmVoice = (library.film_providers || [library.film_provider]).includes(provider);
  const roles = library.roles.filter((r) => filmVoice || r.id === "presenter");

  const reset = () => {
    setName("");
    setDescription("");
    setFiles([]);
    setError("");
    setDenoise(false);
  };
  const close = () => {
    if (busy) return;
    reset();
    onClose();
  };
  const add = (picked: File[]) => {
    const tooBig = picked.some((file) => file.size > MAX_SAMPLE_BYTES);
    const ok = picked.filter((file) => file.size <= MAX_SAMPLE_BYTES);
    setError(tooBig ? "Each recording must be under 25 MB." : "");
    setFiles((current) => (limit === 1 ? ok.slice(0, 1) : [...current, ...ok].slice(0, limit)));
  };

  async function submit() {
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("name", name.trim());
    form.append("description", description.trim());
    form.append("role", role === NONE ? "" : role);
    try {
      let next: BrandVoiceLibrary & { cloned?: { name: string; accent_error?: string; requires_verification?: boolean } };
      if (provider === "cartesia") {
        form.append("language", language);
        form.append("sample", files[0], files[0].name);
        next = await brandVoicesApi.cloneCartesia(form);
      } else {
        form.append("remove_background_noise", String(denoise));
        files.forEach((file) => form.append("samples", file, file.name));
        next = await brandVoicesApi.cloneElevenLabs(form);
      }
      const note = next.cloned?.requires_verification ? " ElevenLabs asks you to verify it in its dashboard for full quality." : "";
      reset();
      onCloned(next, `${name.trim()} is cloned and in your library.${note}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The voice could not be cloned.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppDialog
      open={open}
      onClose={close}
      title="Clone a voice"
      titleId="clone-voice-title"
      actions={
        <>
          <PillButton variant="text" onClick={close} disabled={busy}>Cancel</PillButton>
          <PillButton onClick={() => void submit()} disabled={busy || !name.trim() || !files.length}>{busy ? "Cloning…" : "Clone voice"}</PillButton>
        </>
      }
    >
      <Box sx={{ display: "grid", gap: 2 }}>
        {connected("cartesia") && connected("elevenlabs") ? (
          <Box sx={{ maxWidth: 280 }}>
            <Segmented
              value={provider}
              onChange={(id) => {
                setProvider(id as Provider);
                setFiles([]);
                if (!(library.film_providers || [library.film_provider]).includes(id as Provider) && role !== "presenter") setRole(NONE);
              }}
              options={[{ id: "cartesia", label: "Cartesia" }, { id: "elevenlabs", label: "ElevenLabs" }]}
            />
          </Box>
        ) : null}
        <TextField size="small" label="Voice name" value={name} onChange={(e) => setName(e.target.value.slice(0, 60))} disabled={busy} autoFocus />
        <TextField size="small" label="Description" value={description} onChange={(e) => setDescription(e.target.value.slice(0, 300))} disabled={busy}
          helperText="Gender, age, accent and tone, e.g. 'Male, 40s, Australian English, calm'. Used to cast this voice." />
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: provider === "cartesia" ? "1fr 1fr" : "1fr" } }}>
          {provider === "cartesia" ? (
            <TextField select size="small" label="Language of the recording" value={language} onChange={(e) => setLanguage(e.target.value)} disabled={busy}>
              {LANGUAGES.map((code) => <MenuItem key={code} value={code}>{languageName(code)}</MenuItem>)}
            </TextField>
          ) : null}
          <TextField select size="small" label="Role" value={role} onChange={(e) => setRole(e.target.value)} disabled={busy}
            helperText={filmVoice ? undefined : "Films speak with Cartesia; this voice can present avatar videos."}>
            <MenuItem value={NONE}>No fixed role</MenuItem>
            {roles.map((r) => <MenuItem key={r.id} value={r.id}>{r.label}</MenuItem>)}
          </TextField>
        </Box>
        <DropZone
          accept={AUDIO_ACCEPT}
          multiple={limit > 1}
          onFiles={add}
          disabled={busy}
          icon={<MicNoneRoundedIcon />}
          title={files.length ? files.map((file) => file.name).join(", ") : limit > 1 ? "Drop up to 5 recordings or browse" : "Drop a recording or browse"}
          hint={provider === "cartesia"
            ? "M4A, MP3, WAV, AAC, OGG, FLAC or WebM. At least 8 seconds of clean speech; Cartesia learns from the first 60."
            : "M4A, MP3, WAV, AAC, OGG, FLAC or WebM. Clean speech from one person; a few minutes in total works best."}
        />
        {provider === "elevenlabs" ? (
          <FormControlLabel control={<Checkbox checked={denoise} onChange={(e) => setDenoise(e.target.checked)} disabled={busy} />} label="Remove background noise" />
        ) : null}
        <Banner severity="info">Clone only a voice you have the right to use: your own, or one the speaker agreed to.</Banner>
        {error ? <Banner severity="error">{error}</Banner> : null}
      </Box>
    </AppDialog>
  );
}
