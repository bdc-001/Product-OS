"use client";

/**
 * AC-4640: a workspace's own example pages and (advanced) design guides. All optional: without
 * them, collaterals follow the Design system alone. Edits need brand.manage; everyone with Settings access reads.
 */
import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import Box from "@mui/material/Box";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { designSystemApi, type BrandGuide, type BrandReferences, type ReferenceKind } from "@/lib/design-system";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

const KINDS: { kind: ReferenceKind; title: string; description: string; empty: string }[] = [
  {
    kind: "reference-brief",
    title: "Example pages",
    description: "Optional. Images of one-pagers or pages you like. The AI copies their layout and visual weight, never their words.",
    empty: "No example pages. One-pagers follow your design system alone.",
  },
  {
    kind: "template-cover",
    title: "Cover template",
    description: "Optional. One A4 image (794 × 1123 or larger, portrait) used as the background of the first page of one-pagers and articles. Social posts and slides never use it.",
    empty: "No cover template. First pages use your colours.",
  },
  {
    kind: "template-page",
    title: "Page template",
    description: "Optional. One A4 image used as the background of the later pages (a letterhead). Without a cover template it is used on every page.",
    empty: "No page template. Pages use your colours.",
  },
];

export function BrandReferenceImages() {
  const canEdit = useWorkspace().allows("brand.manage");
  const toast = useToast();
  const confirm = useConfirm();
  const [data, setData] = useState<BrandReferences | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<ReferenceKind | number | "">("");
  const inputs = useRef<Partial<Record<ReferenceKind, HTMLInputElement | null>>>({});

  const load = useCallback(() => designSystemApi.references().then(setData).catch((err) => setError(message(err))), []);
  useEffect(() => {
    void load();
  }, [load]);

  async function upload(kind: ReferenceKind, files: FileList | null) {
    if (!files?.length || !data) return;
    setBusy(kind);
    setError("");
    try {
      let latest = data;
      for (const file of Array.from(files)) {
        if (latest[kind].length >= latest.max) {
          toast(`Keep at most ${latest.max} images here.`, { tone: "error" });
          break;
        }
        if (file.size > latest.max_bytes) {
          toast(`${file.name}: keep each image under ${Math.round(latest.max_bytes / 1024 / 1024)} MB.`, { tone: "error" });
          continue;
        }
        latest = await designSystemApi.addReference(kind, file);
        setData(latest);
      }
      toast("Images uploaded", { tone: "success" });
    } catch (err) {
      setError(message(err));
      toast(message(err), { tone: "error" });
    } finally {
      setBusy("");
      const input = inputs.current[kind];
      if (input) input.value = "";
    }
  }

  async function remove(id: number, name: string) {
    if (!(await confirm({ title: `Remove ${name}?`, body: "New content stops using it. Content already made does not change.", confirmLabel: "Remove", destructive: true }))) return;
    setBusy(id);
    setError("");
    try {
      setData(await designSystemApi.removeReference(id));
      toast("Image removed", { tone: "success" });
    } catch (err) {
      setError(message(err));
      toast(message(err), { tone: "error" });
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      {KINDS.map(({ kind, title, description, empty }) => {
        const rows = data?.[kind] ?? [];
        // A template holds one image: a new upload replaces it.
        const full = data && !kind.startsWith("template-") ? rows.length >= data.max : false;
        return (
          <SettingsCard key={kind} title={title} description={description}>
            {error ? <Banner severity="error">{error}</Banner> : null}
            {!data ? (
              <LoadingBlock rows={1} height={96} />
            ) : rows.length === 0 ? (
              <Typography sx={{ fontSize: font.size.label, color: color.muted }}>{empty}</Typography>
            ) : (
              <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))", gap: 1.5 }}>
                {rows.map((row) => (
                  <Box key={row.id} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md, overflow: "hidden", minWidth: 0 }}>
                    <Box sx={{ aspectRatio: "3 / 4", bgcolor: color.wash, display: "grid", placeItems: "center" }}>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={designSystemApi.referenceHref(row.id)} alt={row.name} loading="lazy" style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain" }} />
                    </Box>
                    <Box sx={{ px: 1, py: 0.75, display: "flex", alignItems: "center", gap: 0.5 }}>
                      <Typography title={row.name} sx={{ flex: 1, minWidth: 0, fontSize: font.size.label, color: color.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {row.name}
                      </Typography>
                      {canEdit ? (
                        <PillButton size="small" variant="text" disabled={busy === row.id} onClick={() => void remove(row.id, row.name)} sx={{ color: color.muted, minWidth: 0 }}>
                          Remove
                        </PillButton>
                      ) : null}
                    </Box>
                  </Box>
                ))}
              </Box>
            )}
            {data && canEdit ? (
              <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
                <input ref={(el) => { inputs.current[kind] = el; }} type="file" hidden multiple accept="image/png,image/jpeg,image/webp" onChange={(e) => void upload(kind, e.target.files)} />
                <PillButton size="small" variant="gray" startIcon={<CloudUploadOutlinedIcon />} disabled={busy === kind || full} onClick={() => inputs.current[kind]?.click()}>
                  {busy === kind ? "Uploading…" : "Upload images"}
                </PillButton>
                <Typography sx={{ fontSize: font.size.label, color: color.muted }}>
                  {rows.length} of {data.max} · PNG, JPEG or WebP, under {Math.round(data.max_bytes / 1024 / 1024)} MB each
                </Typography>
              </Box>
            ) : null}
            {data && !canEdit ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Only owners, admins and Launches managers change these images.</Typography> : null}
          </SettingsCard>
        );
      })}
    </>
  );
}

export function CustomGuides() {
  const canEdit = useWorkspace().allows("brand.manage");
  const toast = useToast();
  const [files, setFiles] = useState<BrandGuide[] | null>(null);
  const [open, setOpen] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    designSystemApi.guides().then((r) => setFiles(r.files)).catch((err) => setError(message(err)));
  }, []);

  function edit(guide: BrandGuide) {
    setOpen(guide.name);
    setDraft(guide.text);
  }

  async function save(name: string, text: string, done: string) {
    setBusy(true);
    setError("");
    try {
      const result = await designSystemApi.saveGuide(name, text);
      setFiles(result.files);
      setOpen("");
      toast(done, { tone: "success" });
    } catch (err) {
      setError(message(err));
      toast(message(err), { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SettingsCard
      title="Custom guides (advanced)"
      description="The written rules the AI follows for one-pagers, slides and films. Loop's built-in guides suit most teams. Change one only to give the AI your own rules."
    >
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!files ? (
        <LoadingBlock rows={3} height={48} />
      ) : (
        <Box sx={{ display: "grid", border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
          {files.map((guide, index) => (
            <Box key={guide.name} sx={{ px: 1.5, py: 1.25, borderTop: index ? `1px solid ${color.hairline}` : 0, display: "grid", gap: 1 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>{guide.label}</Typography>
                  <Typography sx={{ fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>
                    {guide.name} · {guide.custom ? "Your own" : "Loop's built-in"}
                  </Typography>
                </Box>
                {open !== guide.name ? (
                  <Box sx={{ display: "flex", gap: 0.5 }}>
                    {canEdit && guide.custom ? (
                      <PillButton size="small" variant="text" disabled={busy} onClick={() => void save(guide.name, "", "Back to Loop's guide")} sx={{ color: color.muted }}>
                        Use Loop&apos;s
                      </PillButton>
                    ) : null}
                    <PillButton size="small" variant="gray" aria-label={`${canEdit ? "Edit" : "View"} ${guide.label}`} onClick={() => edit(guide)}>
                      {canEdit ? "Edit" : "View"}
                    </PillButton>
                  </Box>
                ) : null}
              </Box>
              {open === guide.name ? (
                <>
                  <TextField
                    multiline
                    minRows={8}
                    maxRows={24}
                    fullWidth
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    slotProps={{ input: { readOnly: !canEdit, sx: { fontFamily: font.family.mono, fontSize: font.size.label } }, htmlInput: { "aria-label": guide.label } }}
                  />
                  <Box sx={{ display: "flex", gap: 0.5, justifyContent: "flex-end" }}>
                    <PillButton size="small" variant="text" disabled={busy} onClick={() => setOpen("")} sx={{ color: color.muted }}>
                      {canEdit ? "Cancel" : "Close"}
                    </PillButton>
                    {canEdit ? (
                      <PillButton size="small" disabled={busy || draft === guide.text || !draft.trim()} onClick={() => void save(guide.name, draft, "Guide saved")}>
                        {busy ? "Saving…" : "Save"}
                      </PillButton>
                    ) : null}
                  </Box>
                </>
              ) : null}
            </Box>
          ))}
        </Box>
      )}
    </SettingsCard>
  );
}
