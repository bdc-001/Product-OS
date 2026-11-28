"use client";

/**
 * The logos every artifact, slide, film and release-note PDF uses (AC-4590). Shown as the "Logos" section of
 * Settings → Content design (it was Settings → Brand). Upload and remove go to /api/workspace/brand/<stem>
 * (brand.manage: owners, admins and Launches managers).
 */
import CloudUploadOutlinedIcon from "@mui/icons-material/CloudUploadOutlined";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { Banner, LoadingBlock, PillButton, useConfirm, useToast } from "@/app/ui";
import { color, font, radii } from "@/app/ui/tokens";
import { useWorkspace } from "@/app/workspace";
import { platform, type BrandAssets, type BrandStem } from "@/lib/platform";

/** `missing`: what is used without an upload. The mark and the wordmark are the logo's parts: films build the logo from them. */
const BRAND_LABELS: Record<BrandStem, { title: string; hint: string; missing: string; dark?: boolean }> = {
  "logo-light": { title: "Logo on light", hint: "SVG or PNG", missing: "Not uploaded: a text wordmark is used" },
  "logo-dark": { title: "Logo on dark", hint: "SVG or PNG", dark: true, missing: "Not uploaded: a text wordmark is used" },
  mark: { title: "Mark", hint: "The symbol without the name, used when films build the logo from its parts · SVG preferred, PNG accepted", missing: "Not uploaded: films use the full logo" },
  wordmark: { title: "Wordmark", hint: "The name without the mark, used when films build the logo from its parts and in PDF headers · SVG preferred, PNG accepted", missing: "Not uploaded: films use the full logo, PDFs print the name" },
  icon: { title: "Favicon / app icon", hint: "SVG, PNG or ICO, square", missing: "Not uploaded: generated pages use the mark" },
};

export function BrandLogos({ children }: { children?: ReactNode } = {}) {
  const canEdit = useWorkspace().allows("brand.manage");
  const toast = useToast();
  const confirm = useConfirm();
  const [assets, setAssets] = useState<BrandAssets | null>(null);
  const [busy, setBusy] = useState<BrandStem | "">("");
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const inputs = useRef<Partial<Record<BrandStem, HTMLInputElement | null>>>({});

  const load = useCallback(() => platform.brand().then(setAssets).catch((err) => setError(err instanceof Error ? err.message : String(err))), []);
  useEffect(() => {
    void load();
  }, [load]);

  async function upload(stem: BrandStem, file: File | undefined) {
    if (!file) return;
    setBusy(stem);
    setError("");
    try {
      setAssets(await platform.uploadBrand(stem, file));
      setVersion((v) => v + 1);
      toast(`${BRAND_LABELS[stem].title} uploaded`, { tone: "success" });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      toast(message, { tone: "error" });
    } finally {
      setBusy("");
      const input = inputs.current[stem];
      if (input) input.value = "";
    }
  }

  async function remove(stem: BrandStem) {
    if (!(await confirm({ title: `Remove the ${BRAND_LABELS[stem].title.toLowerCase()}?`, body: `${BRAND_LABELS[stem].missing.replace("Not uploaded: ", "Until you upload another one, ")}. Content already made keeps its logo.`, confirmLabel: "Remove", destructive: true }))) return;
    setBusy(stem);
    setError("");
    try {
      setAssets(await platform.removeBrand(stem));
      toast(`${BRAND_LABELS[stem].title} removed`, { tone: "success" });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      toast(message, { tone: "error" });
    } finally {
      setBusy("");
    }
  }

  const sourceLabel = (stem: BrandStem, _inUse: string | undefined, uploaded: boolean) =>
    uploaded ? "Uploaded" : BRAND_LABELS[stem].missing;

  return (
    <SettingsCard title="Name and logos" description="Logos appear on every one-pager, slide, film and release-note PDF. Uploads apply to content made from now on.">
      {children}
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!assets ? (
        <LoadingBlock rows={3} height={56} />
      ) : (
        <Box sx={{ display: "grid", border: `1px solid ${color.hairline}`, borderRadius: radii.lg, overflow: "hidden" }}>
          {(Object.keys(BRAND_LABELS) as BrandStem[]).map((stem, index) => {
            const info = BRAND_LABELS[stem];
            const asset = assets.assets[stem];
            if (!asset) return null; // an older API without this slot
            const shown = asset.uploaded;
            return (
              <Box key={stem} sx={{ display: "grid", gridTemplateColumns: { xs: "96px minmax(0, 1fr)", sm: "112px minmax(0, 1fr) auto" }, gap: { xs: 1.5, sm: 2 }, alignItems: "center", px: 1.5, py: 1.25, borderTop: index ? `1px solid ${color.hairline}` : 0 }}>
                {/* Fixed light/dark plates on purpose: they show the logo on the background it is made for. */}
                <Box sx={{ height: 48, borderRadius: radii.md, border: `1px solid ${color.hairline}`, bgcolor: info.dark ? "#111111" : "#FFFFFF", display: "grid", placeItems: "center", px: 1, overflow: "hidden" }}>
                  {shown ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={`/api/workspace/brand/${stem}?v=${version}-${asset.updated_at}`} alt="" style={{ maxWidth: "100%", maxHeight: 30, objectFit: "contain" }} />
                  ) : (
                    <Typography sx={{ fontSize: font.size.label, fontWeight: font.weight.semibold, color: info.dark ? "#FFFFFF" : "#111111" }}>Aa</Typography>
                  )}
                </Box>
                <Box sx={{ minWidth: 0 }}>
                  <Typography sx={{ fontSize: font.size.body, fontWeight: font.weight.semibold, color: color.text }}>{info.title}</Typography>
                  <Typography sx={{ fontSize: font.size.label, color: color.muted, lineHeight: 1.45 }}>
                    {sourceLabel(stem, asset.in_use, asset.uploaded)} · {info.hint}
                  </Typography>
                </Box>
                {canEdit ? (
                  <Box sx={{ display: "flex", gap: 0.5, justifyContent: "flex-end", gridColumn: { xs: "1 / -1", sm: "auto" } }}>
                    <input ref={(el) => { inputs.current[stem] = el; }} type="file" hidden accept={asset.accepts.join(",")} onChange={(e) => void upload(stem, e.target.files?.[0])} />
                    {asset.uploaded ? (
                      <PillButton size="small" variant="text" disabled={busy === stem} onClick={() => void remove(stem)} sx={{ color: color.muted }}>
                        Remove
                      </PillButton>
                    ) : null}
                    <PillButton size="small" variant="gray" startIcon={<CloudUploadOutlinedIcon />} disabled={busy === stem} onClick={() => inputs.current[stem]?.click()}>
                      {busy === stem ? "Uploading…" : asset.uploaded ? "Replace" : "Upload"}
                    </PillButton>
                  </Box>
                ) : null}
              </Box>
            );
          })}
        </Box>
      )}
      {assets && !canEdit ? <Typography sx={{ fontSize: font.size.label, color: color.muted }}>Only owners, admins and Launches managers change the logos.</Typography> : null}
    </SettingsCard>
  );
}
