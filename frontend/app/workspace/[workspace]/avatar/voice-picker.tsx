"use client";

import ExpandMoreRoundedIcon from "@mui/icons-material/ExpandMoreRounded";
import PauseRoundedIcon from "@mui/icons-material/PauseRounded";
import PlayArrowRoundedIcon from "@mui/icons-material/PlayArrowRounded";
import SearchRoundedIcon from "@mui/icons-material/SearchRounded";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Collapse from "@mui/material/Collapse";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import MenuItem from "@mui/material/MenuItem";
import Skeleton from "@mui/material/Skeleton";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import Link from "@mui/material/Link";
import NextLink from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { VoiceBadge, errorText, mk, providerNote, useAudioPreview } from "@/app/workspace/[workspace]/avatar/shared";
import { Banner, PillButton, Segmented } from "@/app/ui";
import { color, font, motion, radii } from "@/app/ui/tokens";
import { PROVIDER_LABEL, avatarApi, voiceProvider, type HeyGenVoice, type VoiceRef } from "@/lib/avatar";
import { useWsHref } from "@/lib/paths";

function VoiceRow({ voice, selected, isDefault, onPick }: { voice: VoiceRef; selected: boolean; isDefault: boolean; onPick: () => void }) {
  const provider = voiceProvider(voice.id);
  return (
    <ButtonBase
      onClick={onPick}
      role="radio"
      aria-checked={selected}
      sx={{
        display: "flex",
        alignItems: "center",
        gap: 1.5,
        width: "100%",
        textAlign: "left",
        p: 1.25,
        borderRadius: radii.lg,
        border: `1.5px solid ${selected ? mk.main : color.hairline}`,
        boxShadow: selected ? `0 0 0 3px ${mk.fill}` : "none",
        bgcolor: color.raised,
        transition: `border-color 0.2s ${motion.ease}, box-shadow 0.2s ${motion.ease}`,
        "&:hover": { borderColor: selected ? mk.main : color.hairlineHover },
        "&.Mui-focusVisible": { outline: `2px solid ${color.ink}`, outlineOffset: 2 },
      }}
    >
      <VoiceBadge id={voice.id} />
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
          <Typography noWrap sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>
            {voice.name || "Unnamed voice"}
          </Typography>
          <Box component="span" sx={{ fontSize: font.size.micro, fontWeight: font.weight.semibold, px: 0.75, py: 0.1, borderRadius: radii.pill, bgcolor: color.hoverFill, color: color.muted }}>
            {PROVIDER_LABEL[provider]}
          </Box>
          {isDefault ? (
            <Box component="span" sx={{ fontSize: font.size.micro, fontWeight: font.weight.semibold, px: 0.75, py: 0.1, borderRadius: radii.pill, bgcolor: color.successFill, color: color.success }}>
              Workspace default
            </Box>
          ) : null}
        </Box>
        <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{providerNote(voice.id)}</Typography>
      </Box>
      <Box aria-hidden sx={{ width: 18, height: 18, borderRadius: radii.round, border: `2px solid ${selected ? mk.main : color.hairlineHover}`, display: "grid", placeItems: "center", flexShrink: 0 }}>
        {selected ? <Box sx={{ width: 8, height: 8, borderRadius: radii.round, bgcolor: mk.main }} /> : null}
      </Box>
    </ButtonBase>
  );
}

function HeyGenBrowser({ selectedId, onPick }: { selectedId: string; onPick: (voice: VoiceRef) => void }) {
  const [type, setType] = useState<"private" | "public">("public");
  const [gender, setGender] = useState("");
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<HeyGenVoice[] | null>(null);
  const [next, setNext] = useState("");
  const [error, setError] = useState("");
  const [more, setMore] = useState(false);
  const request = useRef(0);
  const { playing, toggle } = useAudioPreview();

  useEffect(() => {
    const id = ++request.current;
    setItems(null);
    setError("");
    avatarApi
      .voices({ type, gender })
      .then((page) => {
        if (id !== request.current) return;
        setItems(page.items);
        setNext(page.has_more ? page.next_token : "");
      })
      .catch((err) => {
        if (id !== request.current) return;
        setItems([]);
        setNext("");
        setError(errorText(err, "Could not load HeyGen voices."));
      });
  }, [type, gender]);

  const loadMore = async () => {
    setMore(true);
    try {
      const page = await avatarApi.voices({ type, gender, token: next });
      setItems((current) => [...(current || []), ...page.items]);
      setNext(page.has_more ? page.next_token : "");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setMore(false);
    }
  };

  const needle = search.trim().toLowerCase();
  const visible = (items || []).filter((voice) => !needle || `${voice.name} ${voice.language}`.toLowerCase().includes(needle));

  return (
    <Box sx={{ mt: 1.5, p: 1.5, borderRadius: radii.lg, bgcolor: color.hoverFill }}>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", mb: 1.25 }}>
        <Box sx={{ width: 200 }}>
          <Segmented value={type} onChange={(id) => setType(id as "private" | "public")} options={[{ id: "public", label: "Library" }, { id: "private", label: "My HeyGen" }]} />
        </Box>
        <TextField select size="small" value={gender} onChange={(event) => setGender(event.target.value)} sx={{ width: 130 }} slotProps={{ htmlInput: { "aria-label": "Gender" } }}>
          <MenuItem value="">Any gender</MenuItem>
          <MenuItem value="female">Female</MenuItem>
          <MenuItem value="male">Male</MenuItem>
        </TextField>
        <TextField
          size="small"
          placeholder="Name or language"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          sx={{ flex: "1 1 160px" }}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRoundedIcon sx={{ fontSize: 18 }} /></InputAdornment> } }}
        />
      </Box>
      {error ? <Banner severity="error">{error}</Banner> : null}
      <Box sx={{ maxHeight: 300, overflow: "auto", display: "grid", gap: 0.5 }}>
        {items === null
          ? Array.from({ length: 4 }, (_, index) => <Skeleton key={index} variant="rounded" height={44} sx={{ borderRadius: radii.md }} />)
          : visible.map((voice) => {
              const on = voice.id === selectedId;
              return (
                <Box key={voice.id} sx={{ display: "flex", alignItems: "center", gap: 1, px: 1, py: 0.6, borderRadius: radii.md, bgcolor: on ? mk.fill : color.raised }}>
                  <IconButton size="small" onClick={() => toggle(voice.id, voice.preview_audio_url)} disabled={!voice.preview_audio_url} aria-label={playing === voice.id ? `Stop ${voice.name}` : `Play ${voice.name}`}>
                    {playing === voice.id ? <PauseRoundedIcon fontSize="small" /> : <PlayArrowRoundedIcon fontSize="small" />}
                  </IconButton>
                  <Box sx={{ minWidth: 0, flex: 1 }}>
                    <Typography noWrap sx={{ fontSize: font.size.caption, fontWeight: font.weight.semibold }}>{voice.name}</Typography>
                    <Typography noWrap sx={{ fontSize: font.size.micro, color: color.muted }}>{[voice.language, voice.gender].filter(Boolean).join(" · ") || "HeyGen voice"}</Typography>
                  </Box>
                  <PillButton size="small" variant={on ? "filled" : "gray"} onClick={() => onPick({ id: voice.id, name: voice.name })}>
                    {on ? "Selected" : "Use"}
                  </PillButton>
                </Box>
              );
            })}
        {items !== null && !visible.length && !error ? <Typography sx={{ fontSize: font.size.caption, color: color.muted, p: 1 }}>No voices match.</Typography> : null}
      </Box>
      {next ? (
        <Box sx={{ mt: 1 }}>
          <PillButton variant="text" size="small" onClick={() => void loadMore()} disabled={more}>
            {more ? "Loading…" : "Load more voices"}
          </PillButton>
        </Box>
      ) : null}
    </Box>
  );
}

export function VoicePicker({
  value,
  onPick,
  voices,
  defaultId,
}: {
  value: VoiceRef;
  onPick: (voice: VoiceRef) => void;
  voices: VoiceRef[];
  defaultId: string;
}) {
  const [browse, setBrowse] = useState(false);
  const voicesHref = useWsHref()("/settings/voices");
  const rows = useMemo(() => {
    const seen = new Set<string>();
    return [value, ...voices].filter((voice) => voice.id && !seen.has(voice.id) && seen.add(voice.id));
  }, [value, voices]);

  return (
    <Box>
      <Box role="radiogroup" aria-label="Voice" sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", lg: "1fr 1fr" }, gap: 1 }}>
        {rows.map((voice) => (
          <VoiceRow key={voice.id} voice={voice} selected={voice.id === value.id} isDefault={voice.id === defaultId} onPick={() => onPick(voice)} />
        ))}
      </Box>
      {!rows.length ? (
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>No voice yet. Add or clone one in Brand voices, or pick a HeyGen voice below.</Typography>
      ) : null}
      <Box sx={{ mt: 1.5, display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <Typography sx={{ fontSize: font.size.caption, color: color.muted }}>
          <Link component={NextLink} href={voicesHref} sx={{ color: color.text }}>
            Add or clone voices in Settings → Brand voices
          </Link>
        </Typography>
        <PillButton
          size="small"
          variant="text"
          onClick={() => setBrowse((open) => !open)}
          aria-expanded={browse}
          endIcon={<ExpandMoreRoundedIcon sx={{ transform: browse ? "rotate(180deg)" : "none", transition: `transform 0.25s ${motion.ease}` }} />}
        >
          Browse HeyGen voices
        </PillButton>
      </Box>
      <Collapse in={browse} unmountOnExit>
        <HeyGenBrowser selectedId={value.id} onPick={onPick} />
      </Collapse>
    </Box>
  );
}
