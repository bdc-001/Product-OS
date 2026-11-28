"use client";

/**
 * Create with AI (Settings → Design system): a full design system and brand book from any mix of a brand guide PDF,
 * images (logo, website or app screenshots, ads), a website and notes. What the inputs state is used as is; the rest
 * is suggested by AI and marked so. The result is a draft: nothing is saved until the page's Save.
 * API: POST /api/design-system/import (lib/design-system.ts).
 */
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import ImageOutlinedIcon from "@mui/icons-material/ImageOutlined";
import PictureAsPdfOutlinedIcon from "@mui/icons-material/PictureAsPdfOutlined";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { Banner, PillButton } from "@/app/ui";
import { color, font, radii, shadow, typography } from "@/app/ui/tokens";
import {
  MAX_GUIDE_BYTES,
  MAX_IMAGE_BYTES,
  MAX_SOURCE_FILES,
  MAX_SOURCE_NOTES,
  designSystemApi,
  type DesignDraft,
} from "@/lib/design-system";

const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp", "image/svg+xml"];
const IMAGE_EXT = /\.(png|jpe?g|webp|svg)$/i;
const ACCEPT = "application/pdf,.pdf,image/png,image/jpeg,image/webp,image/svg+xml,.png,.jpg,.jpeg,.webp,.svg";
const MB = 1024 * 1024;

const isPdf = (file: File) => file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
const isImage = (file: File) => IMAGE_TYPES.includes(file.type) || IMAGE_EXT.test(file.name);

function sizeText(bytes: number) {
  return bytes >= MB ? `${(bytes / MB).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** `example.com/brand` → `https://example.com/brand`; "" when blank; null when it is not a web address. */
function tidyUrl(raw: string): string | null {
  const text = raw.trim();
  if (!text) return "";
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `https://${text}`;
  try {
    const url = new URL(withScheme);
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    if (!url.hostname.includes(".")) return null;
    return url.toString();
  } catch {
    return null;
  }
}

/** What the person is still waiting for, by elapsed time (the server does not stream steps). */
function stage(seconds: number) {
  if (seconds < 20) return "Reading your files and website";
  if (seconds < 60) return "Pulling out colours, type and brand language";
  if (seconds < 120) return "Filling in what the inputs don't say";
  return "Checking contrast and writing the brand book";
}

export function CreateWithAi({ onImported, onBusyChange }: { onImported: (draft: DesignDraft) => void; onBusyChange?: (busy: boolean) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [url, setUrl] = useState("");
  const [notes, setNotes] = useState("");
  const [fileError, setFileError] = useState("");
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    onBusyChange?.(busy);
    if (!busy) return;
    setElapsed(0);
    const started = Date.now();
    const timer = window.setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [busy, onBusyChange]);

  const tidy = tidyUrl(url);
  const urlBad = tidy === null;
  const hasInput = files.length > 0 || Boolean(tidy) || Boolean(notes.trim());
  const pdfCount = files.filter(isPdf).length;

  function add(list: FileList | File[] | null | undefined) {
    if (!list || busy) return;
    if (input.current) input.current.value = "";
    const problems: string[] = [];
    const next = [...files];
    for (const file of Array.from(list)) {
      if (next.some((f) => f.name === file.name && f.size === file.size)) continue;
      if (!isPdf(file) && !isImage(file)) {
        problems.push(`${file.name}: use a PDF, PNG, JPEG, WebP or SVG.`);
      } else if (isPdf(file) && next.some(isPdf)) {
        problems.push(`${file.name}: one brand guide PDF at a time. Remove the other PDF first.`);
      } else if (isPdf(file) && file.size > MAX_GUIDE_BYTES) {
        problems.push(`${file.name}: the PDF is larger than 25 MB. Upload a smaller copy (the brand guide pages are enough).`);
      } else if (!isPdf(file) && file.size > MAX_IMAGE_BYTES) {
        problems.push(`${file.name}: images can be up to ${MAX_IMAGE_BYTES / MB} MB.`);
      } else if (next.length >= MAX_SOURCE_FILES) {
        problems.push(`${file.name}: up to ${MAX_SOURCE_FILES} files, the PDF included.`);
      } else {
        next.push(file);
      }
    }
    setFiles(next);
    setFileError(problems.join(" "));
  }

  function drop(event: DragEvent<HTMLElement>) {
    event.preventDefault();
    setOver(false);
    add(event.dataTransfer.files);
  }

  async function create() {
    if (busy || !hasInput || urlBad) return;
    setError("");
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true);
    try {
      const result = await designSystemApi.importSources({ files, url: tidy || "", notes: notes.slice(0, MAX_SOURCE_NOTES) }, controller.signal);
      const named = result.file_name || files[0]?.name || (tidy ? new URL(tidy).hostname : "") || "your notes";
      onImported({ ...result, file_name: named, inputs: result.inputs || [], brand_book: result.brand_book ?? null });
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (abort.current === controller) abort.current = null;
      setBusy(false);
    }
  }

  return (
    <Box sx={{ display: "grid", gap: 2, pt: 0.5, minWidth: 0 }}>
      <Box sx={{ display: "grid", gap: 0.75 }}>
        <Typography sx={{ ...typography.caption, color: color.text }}>
          Give AI whatever you have. It builds a full design system and brand book: colours with shades and a dark theme,
          type scale, spacing, components, patterns and voice.
        </Typography>
        <Typography sx={{ ...typography.caption, color: color.muted }}>
          What your inputs state is used as is. Everything they don&apos;t cover is suggested by AI and marked
          &quot;Suggested&quot;, so you can check it. Nothing is saved until you review the draft and click Save.
        </Typography>
      </Box>

      <Box component="fieldset" disabled={busy} sx={{ border: 0, m: 0, p: 0, minWidth: 0, display: "grid", gap: 2 }}>
        <Box sx={{ display: "grid", gap: 1 }}>
          <Typography component="h3" sx={{ ...typography.label, color: color.text }}>Files</Typography>
          <Box
            role="button"
            tabIndex={busy ? -1 : 0}
            aria-label="Choose files (a brand guide PDF and images), or drop them here"
            aria-disabled={busy}
            onClick={() => !busy && input.current?.click()}
            onKeyDown={(event) => {
              if (!busy && (event.key === "Enter" || event.key === " ")) {
                event.preventDefault();
                input.current?.click();
              }
            }}
            onDragOver={(event) => {
              event.preventDefault();
              if (!busy) setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={drop}
            sx={{
              display: "grid",
              justifyItems: "center",
              textAlign: "center",
              gap: 0.5,
              px: 2,
              py: 2,
              borderRadius: radii.lg,
              border: `1px dashed ${over ? color.brand : color.hairlineHover}`,
              bgcolor: over ? color.brandFill : color.nav,
              cursor: busy ? "progress" : "pointer",
              outline: "none",
              "&:focus-visible": { boxShadow: shadow.focus, borderColor: color.focus },
            }}
          >
            <UploadFileOutlinedIcon sx={{ fontSize: 24, color: color.muted }} />
            <Typography sx={{ ...typography.label, color: color.text }}>Drop files here, or choose them</Typography>
            <Typography sx={{ ...typography.caption, color: color.muted }}>
              One brand guide PDF (up to 25 MB) and images: logo, website or app screenshots, ads (PNG, JPEG, WebP, SVG). Up to {MAX_SOURCE_FILES} files.
            </Typography>
          </Box>
          <input ref={input} type="file" hidden multiple accept={ACCEPT} onChange={(event) => add(event.target.files)} />
          {files.length ? (
            <Box component="ul" aria-label="Chosen files" sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 0.5 }}>
              {files.map((file, index) => {
                const Icon = isPdf(file) ? PictureAsPdfOutlinedIcon : ImageOutlinedIcon;
                return (
                  <Box component="li" key={`${file.name}-${file.size}`} sx={{ display: "flex", alignItems: "center", gap: 1, px: 1.25, py: 0.5, borderRadius: radii.md, border: `1px solid ${color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
                    <Icon sx={{ fontSize: 18, color: color.muted, flexShrink: 0 }} />
                    <Typography sx={{ ...typography.caption, color: color.text, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={file.name}>
                      {file.name}
                    </Typography>
                    <Typography sx={{ ...typography.caption, color: color.muted, flexShrink: 0, fontVariantNumeric: "tabular-nums" }}>
                      {isPdf(file) ? "Brand guide · " : ""}{sizeText(file.size)}
                    </Typography>
                    <IconButton size="small" aria-label={`Remove ${file.name}`} disabled={busy} onClick={() => setFiles(files.filter((_, i) => i !== index))}>
                      <CloseRoundedIcon fontSize="small" />
                    </IconButton>
                  </Box>
                );
              })}
              <Typography sx={{ ...typography.caption, color: color.muted }}>
                {files.length} of {MAX_SOURCE_FILES} files{pdfCount ? " · brand guide included" : ""}
              </Typography>
            </Box>
          ) : null}
          {fileError ? <Typography role="alert" sx={{ ...typography.caption, color: color.danger }}>{fileError}</Typography> : null}
        </Box>

        <TextField
          label="Website"
          placeholder="https://yourcompany.com"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          error={urlBad}
          helperText={urlBad ? "Enter a web address, like yourcompany.com." : "Optional. AI reads the page's colours, fonts and wording."}
          slotProps={{ htmlInput: { maxLength: 500, inputMode: "url", spellCheck: false, autoComplete: "url" } }}
        />

        <TextField
          label="Notes"
          multiline
          minRows={3}
          placeholder="Who you sell to, how you want to sound, anything the files don't say"
          value={notes}
          onChange={(event) => setNotes(event.target.value.slice(0, MAX_SOURCE_NOTES))}
          helperText={`Optional · ${notes.length} / ${MAX_SOURCE_NOTES}`}
          slotProps={{ htmlInput: { maxLength: MAX_SOURCE_NOTES } }}
        />
      </Box>

      {busy ? (
        <Box role="status" aria-live="polite" sx={{ display: "grid", gap: 1, p: 1.5, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, bgcolor: color.nav }}>
          <Box sx={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 1, flexWrap: "wrap" }}>
            <Typography sx={{ ...typography.label, color: color.text }}>{stage(elapsed)}…</Typography>
            <Typography sx={{ ...typography.caption, color: color.muted, fontVariantNumeric: "tabular-nums" }}>{clock(elapsed)} · usually 1 to 3 minutes</Typography>
          </Box>
          <LinearProgress aria-label="Building the design system" />
          <Typography sx={{ ...typography.caption, color: color.muted }}>Keep this window open; closing it cancels the build.</Typography>
        </Box>
      ) : null}

      {error ? <Banner severity="error">{error}</Banner> : null}

      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <PillButton size="small" startIcon={<AutoAwesomeOutlinedIcon />} disabled={busy || !hasInput || urlBad} onClick={() => void create()}>
          {busy ? "Building…" : "Build design system"}
        </PillButton>
        {busy ? (
          <PillButton size="small" variant="text" onClick={() => abort.current?.abort()} sx={{ color: color.muted }}>
            Cancel
          </PillButton>
        ) : !hasInput ? (
          <Typography sx={{ ...typography.caption, color: color.muted }}>Add a file, a website or notes to start.</Typography>
        ) : null}
      </Box>
      <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>
        Avoid screenshots that show customer data.
      </Typography>
    </Box>
  );
}
