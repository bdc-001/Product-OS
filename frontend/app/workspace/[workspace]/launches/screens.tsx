"use client";

/**
 * "Screens for films" in a launch's brief: the feature's real screens, which its launch films rebuild. When a film is
 * made, Loop captures them from the product's code (marked "Captured from code"); uploads add or replace them
 * (backend/app/services/feature_screens.py, film_capture.py).
 */
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { Alert, Box, Checkbox, FormControlLabel, IconButton, TextField, Tooltip, Typography } from "@mui/material";
import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";
import CheckCircleOutlineRoundedIcon from "@mui/icons-material/CheckCircleOutlineRounded";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import { LoadingBlock, PillButton, useConfirm } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { marketingApi, type FeatureScreen, type FeatureScreens as Screens } from "@/lib/marketing";

const TYPES = ["image/png", "image/jpeg", "image/webp"];
const MAX_MB = 10;

function message(err: unknown) {
  return err instanceof Error ? err.message : String(err);
}

function ScreenCard({ screen, index, readOnly, busy, saveCaption, remove, markOutcome }: {
  screen: FeatureScreen; index: number; readOnly: boolean; busy: boolean;
  saveCaption: (screen: FeatureScreen, caption: string) => Promise<void>; remove: (screen: FeatureScreen) => Promise<void>;
  markOutcome: (screen: FeatureScreen, outcome: boolean) => Promise<void>;
}) {
  const [caption, setCaption] = useState(screen.caption);
  useEffect(() => setCaption(screen.caption), [screen.caption]);
  const commit = () => { if (caption.trim() !== screen.caption) void saveCaption(screen, caption.trim()); };
  return <Box sx={{ minWidth: 0, border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden", bgcolor: color.raised }}>
    <Box sx={{ position: "relative", aspectRatio: "16 / 10", bgcolor: color.hoverFill, display: "grid", placeItems: "center" }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={screen.url} alt={screen.caption || `Screen ${index + 1}`} loading="lazy" style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain", display: "block" }} />
      {readOnly ? null : <Tooltip title="Remove this screen">
        <IconButton size="small" aria-label={`Remove screen ${index + 1}`} disabled={busy} onClick={() => void remove(screen)}
          sx={{ position: "absolute", top: 4, right: 4, bgcolor: color.raised, color: color.text, border: `1px solid ${color.hairline}`, "&:hover": { bgcolor: color.hoverFill } }}>
          <DeleteOutlineRoundedIcon fontSize="small" />
        </IconButton>
      </Tooltip>}
    </Box>
    <Box sx={{ p: 1 }}>
      {screen.uploaded_by === "Captured from code"
        ? <Typography sx={{ fontSize: font.size.caption, color: color.muted, mb: 0.5 }}>Captured from code</Typography> : null}
      {readOnly
        ? <Typography sx={{ fontSize: font.size.label, color: screen.caption ? color.text : color.muted, overflowWrap: "anywhere" }}>{screen.caption || "No caption"}</Typography>
        : <TextField size="small" fullWidth placeholder="What this screen shows" value={caption} disabled={busy}
            onChange={(e) => setCaption(e.target.value)} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }}
            slotProps={{ htmlInput: { maxLength: 200, "aria-label": `Caption for screen ${index + 1}` } }} />}
      <FormControlLabel sx={{ mt: 0.5, mr: 0, "& .MuiFormControlLabel-label": { fontSize: font.size.caption, color: color.text } }}
        control={<Checkbox size="small" checked={!!screen.outcome} disabled={readOnly || busy} onChange={(e) => void markOutcome(screen, e.target.checked)}
          slotProps={{ input: { "aria-label": `Screen ${index + 1} shows the outcome` } }} />}
        label="Shows the outcome" />
    </Box>
  </Box>;
}

export function FeatureScreens({ featureId, readOnly }: { featureId: number; readOnly: boolean }) {
  const confirm = useConfirm();
  const [data, setData] = useState<Screens | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement | null>(null);

  const load = useCallback(() => marketingApi.screens(featureId).then(setData).catch((err) => setError(message(err))), [featureId]);
  useEffect(() => { void load(); }, [load]);

  const count = data?.screens.length ?? 0;
  const min = data?.min ?? 2;
  const max = data?.max ?? 5;
  const room = Math.max(0, max - count);

  async function upload(list: FileList | File[] | null | undefined) {
    const files = Array.from(list || []);
    if (!files.length || readOnly) return;
    setError("");
    const refused = files.find((f) => !TYPES.includes(f.type)) || files.find((f) => f.size > MAX_MB * 1024 * 1024);
    if (refused) {
      setError(!TYPES.includes(refused.type) ? `${refused.name}: upload a PNG, JPEG or WebP screenshot.` : `${refused.name}: keep each screenshot under ${MAX_MB} MB.`);
      return;
    }
    if (files.length > room) {
      setError(room ? `Only ${room} more ${room === 1 ? "screen fits" : "screens fit"} (${max} at most). Choose fewer.` : `A feature has at most ${max} screens. Remove one first.`);
      return;
    }
    setBusy(true);
    try {
      for (const file of files) setData(await marketingApi.addScreen(featureId, file));
    } catch (err) {
      setError(message(err));
      void load();
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  async function saveCaption(screen: FeatureScreen, caption: string) {
    setBusy(true); setError("");
    try { setData(await marketingApi.captionScreen(featureId, screen.id, caption)); } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  async function markOutcome(screen: FeatureScreen, outcome: boolean) {
    setBusy(true); setError("");
    try { setData(await marketingApi.markOutcome(featureId, screen.id, outcome)); } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  async function remove(screen: FeatureScreen) {
    if (!(await confirm({ title: "Remove this screen?", body: "Films made from now on will not show it. Films already made keep it.", confirmLabel: "Remove", destructive: true }))) return;
    setBusy(true); setError("");
    try { setData(await marketingApi.removeScreen(featureId, screen.id)); } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files);
  }

  const ready = data?.ready ?? false;
  return <Box>
    <Typography sx={{ fontWeight: font.weight.semibold }}>Screens for films</Typography>
    <Typography sx={{ fontSize: font.size.label, color: color.muted, mt: 0.25, mb: 1.5 }}>
      The feature&apos;s real screens, which its launch films rebuild. Loop captures them from your product&apos;s code when a film is made; upload screenshots to add your own or replace a capture. Caption each with what it shows, and mark at least one that shows the outcome for the buyer (the answer, the result): films prove the feature on it. A screen of another product (an assistant answering from your data) is fine.
    </Typography>
    {data ? <Box role="status" sx={{ display: "flex", alignItems: "flex-start", gap: 0.75, mb: 1.5, color: ready ? color.success : color.text }}>
      {ready ? <CheckCircleOutlineRoundedIcon fontSize="small" /> : <InfoOutlinedIcon fontSize="small" sx={{ color: color.muted }} />}
      <Typography sx={{ fontSize: font.size.caption, fontWeight: font.weight.medium, color: "inherit" }}>
        {ready ? `${count} of up to ${max} screens: ready for films` : count ? `${count} of up to ${max} screens. More are captured from code when a film is made.` : "No screens yet: they are captured from your product's code when a film is made."}
      </Typography>
    </Box> : null}
    {data && count && !data.has_outcome ? <Alert severity="info" sx={{ mb: 1.5 }}>Mark a screen that shows the outcome. Films need one to prove the feature.</Alert> : null}
    {error ? <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => setError("")}>{error}</Alert> : null}
    {!data && !error ? <LoadingBlock rows={1} height={96} /> : null}
    {data && count ? <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 1.5, mb: 1.5 }}>
      {data.screens.map((screen, index) => <ScreenCard key={screen.id} screen={screen} index={index} readOnly={readOnly} busy={busy} saveCaption={saveCaption} remove={remove} markOutcome={markOutcome} />)}
    </Box> : null}
    {data && !readOnly && room ? <Box onDragOver={(e) => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={onDrop}
      sx={{ border: `1px dashed ${dragging ? color.brand : color.hairlineHover}`, bgcolor: dragging ? color.brandFill : "transparent", borderRadius: radii.lg, p: 2,
        display: "flex", flexDirection: { xs: "column", sm: "row" }, alignItems: { xs: "stretch", sm: "center" }, justifyContent: "space-between", gap: 1.5 }}>
      <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
        Drop screenshots here: PNG, JPEG or WebP, up to {MAX_MB} MB each. {room} more {room === 1 ? "fits" : "fit"}.
      </Typography>
      <input ref={input} type="file" hidden multiple accept={TYPES.join(",")} onChange={(e) => void upload(e.target.files)} />
      <PillButton size="small" variant="gray" startIcon={<CloudUploadOutlinedIcon />} disabled={busy} onClick={() => input.current?.click()} sx={{ flexShrink: 0 }}>
        {busy ? "Uploading…" : "Upload screenshots"}
      </PillButton>
    </Box> : null}
    {data && readOnly && !count ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>No screens yet. People who can edit launches add them.</Typography> : null}
  </Box>;
}
