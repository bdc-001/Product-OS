"use client";

/**
 * Settings → Content design: how the marketing collaterals look (one-pagers, articles, release-note PDFs, carousels,
 * launch films). It never styles the Loop app; the app's own tokens are shown at /design (Loop UI reference).
 *
 * Two ways to start: Create with AI (any mix of a brand guide PDF, images, a website and notes builds the fields and a
 * full brand book; nothing saved until Save) or the Loop default. The brand book (brand-book.tsx) is shown for the saved
 * book and for a draft; its edits and regenerated sections are saved with the same Save.
 * API: lib/design-system.ts → backend/app/api/routers/design_system.py.
 */
import AddRoundedIcon from "@mui/icons-material/AddRounded";
import AutoAwesomeOutlinedIcon from "@mui/icons-material/AutoAwesomeOutlined";
import CloseRoundedIcon from "@mui/icons-material/CloseRounded";
import DownloadRoundedIcon from "@mui/icons-material/DownloadRounded";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import RestartAltRoundedIcon from "@mui/icons-material/RestartAltRounded";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import MoreHorizRoundedIcon from "@mui/icons-material/MoreHorizRounded";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Skeleton from "@mui/material/Skeleton";
import Slider from "@mui/material/Slider";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { BrandBookView } from "@/app/workspace/[workspace]/settings/design/brand-book";
import { CreateWithAi } from "@/app/workspace/[workspace]/settings/design/create-with-ai";
import { BrandLogos } from "@/app/workspace/[workspace]/settings/design/logos";
import { BrandReferenceImages, CustomGuides } from "@/app/workspace/[workspace]/settings/design/references";
import { SettingsCard } from "@/app/workspace/[workspace]/settings/shared";
import { AppDialog, Banner, InfoPanel, LoadingBlock, PageBody, PageHeader, PillButton, Segmented, StatusChip, useConfirm, useToast, type StatusTone } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, shadow, typography } from "@/app/ui/tokens";
import { useWsHref } from "@/lib/paths";
import { DEFAULT_EFFECTS,
  COLOR_FIELDS,
  designSystemApi,
  isHex,
  normalizeHex,
  type ButtonStyle,
  type CardStyle,
  sameJson as same,
  stableJson as stable,
  type BrandBook,
  type BrandInput,
  type ColorField,
  type Density,
  type DesignDraft,
  type DesignFont,
  type DesignSystem,
  type DesignSystemView,
  type DesignVersion,
  type PreviewKind,
  type ExportFormat,
} from "@/lib/design-system";

const COLOR_LABELS: Record<ColorField, string> = {
  primary: "Primary",
  deep: "Deep",
  accent: "Accent",
  ink: "Body text",
  muted: "Muted text",
  surface: "Surface",
  background: "Background",
  success: "Success",
  warning: "Warning",
  danger: "Danger",
};
const COLOR_GROUPS: { title: string; fields: ColorField[] }[] = [
  { title: "Brand", fields: ["primary", "deep", "accent"] },
  { title: "Text", fields: ["ink", "muted"] },
  { title: "Surfaces", fields: ["surface", "background"] },
  { title: "Status", fields: ["success", "warning", "danger"] },
];
const WEIGHTS = [400, 500, 600, 700, 800, 900];
const TRACKING = [
  { value: -0.05, label: "Very tight (-0.05em)" }, { value: -0.03, label: "Tight (-0.03em)" }, { value: -0.02, label: "Slightly tight (-0.02em)" },
  { value: -0.01, label: "A touch tight (-0.01em)" }, { value: 0, label: "Normal (0)" }, { value: 0.02, label: "Open (+0.02em)" },
];
const MAX_LINES = 8;
const MAX_NOTES = 1500;
const MAX_TONE = 400;
/** The sample one-pager is an A4 page at 96 dpi. */
const PAGE = { width: 794, height: 1123 };
/** Two columns (fields | sticky preview) once the page itself is this wide; the settings nav takes the rest. */
const TWO_COLUMNS = "@container designsystem (min-width: 860px)";

/* ── Helpers ──────────────────────────────────────────────────────────────────────────────── */

function clone(system: DesignSystem): DesignSystem {
  return JSON.parse(JSON.stringify(system)) as DesignSystem;
}

function colorsDiffer(a: DesignSystem, b: DesignSystem) {
  return COLOR_FIELDS.some((field) => a.colors[field].trim().toUpperCase() !== b.colors[field].trim().toUpperCase());
}

/** Relative luminance and contrast, the same rules as the server's warnings (services/collateral_design.py). */
function luminance(hex: string) {
  const channel = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

function contrast(a: string, b: string) {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
}

function draftWarnings(system: DesignSystem): string[] {
  const c = system.colors;
  if (!COLOR_FIELDS.every((field) => isHex(c[field]))) return [];
  // The same pairs the server checks (collateral_design.contrast_warnings).
  const checks: [string, string, number, string][] = [
    [c.ink, c.background, 4.5, "Body text (ink) on the page background"],
    [c.ink, c.surface, 4.5, "Body text (ink) on light panels (surface)"],
    [c.muted, c.background, 4.5, "Secondary text (muted) on the page background"],
    ["#FFFFFF", c.deep, 4.5, "White text on the deep colour (heroes, footers)"],
    ["#FFFFFF", c.primary, 3, "White text on the primary colour (buttons, pills)"],
    [c.primary, c.background, 3, "Primary-coloured links and numbers on the page background"],
  ];
  return checks.filter(([a, b, need]) => contrast(a, b) < need).map(([a, b, need, label]) => `${label} is ${contrast(a, b).toFixed(1)}:1, below ${need}:1.`);
}

function sourceChip(view: DesignSystemView): { label: string; tone: StatusTone } {
  if (view.source === "ai") return { label: view.file_name ? `Created with AI from ${view.file_name}` : "Created with AI", tone: "info" };
  if (view.source === "custom") return { label: "Custom", tone: "ink" };
  return { label: "Loop default", tone: "default" };
}

function errorText(err: unknown) {
  return err instanceof Error ? err.message : String(err);
}

function inputsText(inputs: BrandInput[]) {
  return inputs.map((input) => (input.kind === "notes" ? "your notes" : input.name)).filter(Boolean).join(", ");
}

/* ── Page ─────────────────────────────────────────────────────────────────────────────────── */

export default function DesignSystemSettings() {
  const toast = useToast();
  const confirm = useConfirm();
  const wsHref = useWsHref();
  const [view, setView] = useState<DesignSystemView | null>(null);
  const [loadError, setLoadError] = useState("");
  const [draft, setDraft] = useState<DesignSystem | null>(null);
  /** The brand book being reviewed: the saved one, a Create-with-AI draft, or one with edits and regenerated sections. */
  const [book, setBook] = useState<BrandBook | null>(null);
  /** The last Create-with-AI result, while its draft is in the editor. */
  const [imported, setImported] = useState<DesignDraft | null>(null);
  /** Changed by hand after the import (saved as "custom" then). */
  const [handEdited, setHandEdited] = useState(false);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [showStart, setShowStart] = useState(false);
  const [creating, setCreating] = useState(false);

  const apply = useCallback((next: DesignSystemView) => {
    setView(next);
    setDraft(clone(next.system));
    setBook(next.brand_book ? (JSON.parse(JSON.stringify(next.brand_book)) as BrandBook) : null);
    setImported(null);
    setHandEdited(false);
  }, []);

  const load = useCallback(() => {
    setLoadError("");
    designSystemApi.get().then(apply).catch((err) => setLoadError(errorText(err)));
  }, [apply]);
  useEffect(() => {
    load();
  }, [load]);

  // Development only: `?brandbook=sample` loads a sample brand book as an unsaved draft, to check the renderer.
  const sampleLoaded = useRef(false);
  useEffect(() => {
    if (process.env.NODE_ENV === "production" || !view || sampleLoaded.current) return;
    if (new URLSearchParams(window.location.search).get("brandbook") !== "sample") return;
    sampleLoaded.current = true;
    void import("@/app/workspace/[workspace]/settings/design/brand-book-sample").then((m) => setBook(m.SAMPLE_BRAND_BOOK));
  }, [view]);

  const canEdit = Boolean(view?.can_edit);
  // A font added or removed in the library: refresh the pickers' list without touching the unsaved draft.
  const refreshFonts = useCallback(() => {
    designSystemApi.get().then((next) => setView((current) => (current ? { ...current, fonts: next.fonts } : next))).catch(() => undefined);
  }, []);
  const overridesReplaced = Boolean(view && draft && Object.keys(draft.overrides || {}).length && colorsDiffer(draft, view.system));

  /** What Save sends: colours upper-cased, blank list lines dropped, hand-tuned shades cleared once a colour changed. */
  const effective = useMemo<DesignSystem | null>(() => {
    if (!draft) return null;
    const secondary = (draft.colors.secondary || "").trim();
    const colors = {
      ...Object.fromEntries(COLOR_FIELDS.map((field) => [field, isHex(draft.colors[field]) ? draft.colors[field].trim().toUpperCase() : draft.colors[field]])),
      secondary: isHex(secondary) ? secondary.toUpperCase() : secondary,
    } as DesignSystem["colors"];
    const lines = (list: string[]) => list.map((line) => line.trim()).filter(Boolean);
    return {
      ...draft,
      name: draft.name.trim(),
      colors,
      voice: { ...draft.voice, do: lines(draft.voice.do), dont: lines(draft.voice.dont), keywords: lines(draft.voice.keywords || []) },
      overrides: overridesReplaced ? {} : draft.overrides,
    };
  }, [draft, overridesReplaced]);

  const systemDirty = Boolean(view && effective && !same(effective, view.system));
  const bookDirty = Boolean(view && !same(book, view.brand_book ?? null));
  const dirty = systemDirty || bookDirty;
  const badColors = draft ? [...COLOR_FIELDS.filter((field) => !isHex(draft.colors[field])), ...(draft.colors.secondary && !isHex(draft.colors.secondary) ? ["secondary"] : [])] : [];
  const invalid = !effective || badColors.length > 0 || !effective.name || effective.notes.length > MAX_NOTES || effective.voice.tone.length > MAX_TONE;

  // Don't lose an unsaved draft (an AI import takes a minute) to a reload or a closed tab.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const edit = (fn: (current: DesignSystem) => DesignSystem) => {
    setDraft((current) => (current ? fn(current) : current));
    setHandEdited(true);
  };

  function discard() {
    if (!view) return;
    apply(view);
  }

  async function save() {
    if (!view || !effective || invalid) return;
    setSaving(true);
    try {
      // The brand book goes along only when it changed (undefined leaves the saved one; null removes it).
      const bookToSave = bookDirty ? book : undefined;
      // Back to exactly the default without a brand book: reset, so the page keeps following it (and says "Loop default").
      const next = same(effective, view.default) && !book
        ? await designSystemApi.reset()
        : imported && !handEdited
          ? await designSystemApi.save(effective, "ai", imported.file_name, bookToSave)
          : !systemDirty && view.source === "ai"
            ? await designSystemApi.save(effective, "ai", view.file_name, bookToSave) // only the brand book changed
            : await designSystemApi.save(effective, "custom", "", bookToSave);
      apply(next);
      setShowStart(false);
      toast("Content design saved. New content uses it; earlier files keep their look.", { tone: "success" });
    } catch (err) {
      toast(errorText(err), { tone: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function reset() {
    if (!view) return;
    const target = "the Loop default";
    const ok = await confirm({
      title: "Reset the design system?",
      body: `New content goes back to ${target}. Your saved fields are replaced; content already made keeps its look.`,
      confirmLabel: "Reset",
      destructive: true,
    });
    if (!ok) return;
    setResetting(true);
    try {
      apply(await designSystemApi.reset());
      toast(`Content design reset to ${target}.`, { tone: "success" });
    } catch (err) {
      toast(errorText(err), { tone: "error" });
    } finally {
      setResetting(false);
    }
  }

  function takeImported(result: DesignDraft) {
    setDraft({ ...clone(result.system), overrides: {} });
    if (result.brand_book) setBook(result.brand_book);
    setImported(result);
    setHandEdited(false);
  }

  /** Closing the dialog cancels a build in progress (it takes minutes), so ask first. */
  async function closeCreate() {
    if (creating) {
      const stop = await confirm({ title: "Stop building?", body: "The design system is still being built. Closing cancels it, and you would start again.", confirmLabel: "Stop", cancelLabel: "Keep building", destructive: true });
      if (!stop) return;
    }
    setShowStart(false);
    setCreating(false);
  }

  /** The Loop default has no brand book: a saved one is removed on Save. */
  function takeLoopDefault() {
    if (!view) return;
    setDraft({ ...clone(view.loop_default), overrides: {} });
    setBook(null);
    setImported(null);
    setHandEdited(true);
  }

  const warnings = effective ? (dirty ? draftWarnings(effective) : view?.warnings || []) : [];

  return (
    <PageBody>
      <PageHeader
        title="Content design"
        subtitle="How your marketing content looks: one-pagers, articles, release-note PDFs, carousels and launch films. The Loop app itself is not affected."
      />
      {loadError ? (
        <Banner severity="error" action={<PillButton size="small" variant="text" onClick={load}>Retry</PillButton>}>
          {loadError}
        </Banner>
      ) : null}
      {!view || !draft || !effective ? (
        loadError ? null : <LoadingBlock rows={3} height={140} label="Loading the design system" />
      ) : (
        <Box sx={{ containerType: "inline-size", containerName: "designsystem", display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 2.5, minWidth: 0 }}>
          <CurrentBanner
            view={view}
            canEdit={canEdit}
            busy={saving || resetting}
            loopLoaded={same({ ...draft, overrides: {} }, { ...view.loop_default, overrides: {} })}
            dropsBook={Boolean(view.brand_book) && !book}
            onCreate={() => setShowStart(true)}
            onLoopDefault={takeLoopDefault}
            onReset={() => void reset()}
          />

          <VersionHistory current={view.version || 0} canEdit={canEdit && !saving} dirty={dirty} onRestored={apply} />

          {!canEdit ? (
            <InfoPanel icon={LockOutlinedIcon}>Only owners, admins and Launches managers can change the design system.</InfoPanel>
          ) : null}

          {imported && dirty ? <ImportedNotice imported={imported} draft={draft} fonts={view.fonts} /> : null}

          <AppDialog
            open={showStart}
            onClose={() => void closeCreate()}
            title={creating ? "Building your design system…" : "Create with AI"}
            titleId="design-import-title"
          >
            <CreateWithAi
              onBusyChange={setCreating}
              onImported={(result) => {
                takeImported(result);
                setShowStart(false);
                setCreating(false);
              }}
            />
          </AppDialog>

          <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: "minmax(0, 1fr)", alignItems: "start", [TWO_COLUMNS]: { gridTemplateColumns: "minmax(0, 1fr) minmax(300px, 400px)" } }}>
            <Box sx={{ display: "grid", gap: 2.5, minWidth: 0 }}>
              <Editor view={view} draft={draft} edit={edit} disabled={!canEdit || saving} overridesReplaced={overridesReplaced} warnings={warnings} onFontsChanged={refreshFonts} />
            </Box>
            <Box sx={{ minWidth: 0, [TWO_COLUMNS]: { position: "sticky", top: 16 } }}>
              <LivePreview system={effective} valid={!invalid} />
            </Box>
          </Box>

          {book ? (
            <BrandBookView
              book={book}
              saved={view.brand_book ?? null}
              inputs={imported && bookDirty ? imported.inputs : view.brand_book_meta?.inputs || []}
              generatedAt={imported && bookDirty ? undefined : view.brand_book_meta?.generated_at}
              isDraft={bookDirty}
              canEdit={canEdit}
              disabled={saving || resetting}
              system={effective}
              onChange={setBook}
              exports={view.brand_book ? <ExportButtons hasBook draft={bookDirty || systemDirty} /> : null}
            />
          ) : (
            <SettingsCard
              title="Brand book"
              description={
                view.brand_book && !book
                  ? "The brand book will be removed when you save, because the Loop default has none."
                  : "No brand book yet. Create with AI builds one from a brand guide, images, your website or notes: brand, foundations, components and patterns."
              }
            >
              {canEdit && !view.brand_book ? (
                <Box>
                  <PillButton size="small" variant="gray" startIcon={<AutoAwesomeOutlinedIcon />} disabled={saving || resetting} onClick={() => setShowStart(true)}>
                    Create with AI
                  </PillButton>
                </Box>
              ) : null}
            </SettingsCard>
          )}

          <Typography sx={{ ...typography.caption, color: color.muted }}>
            Looking for the Loop app&apos;s own colours and components?{" "}
            <Link component={NextLink} href={wsHref("/design")} sx={{ color: color.text, textDecorationColor: color.hairlineHover }}>
              Loop UI reference
            </Link>
          </Typography>

          {canEdit && dirty ? (
            <Box
              role="region"
              aria-label="Unsaved changes"
              sx={{ position: "sticky", bottom: 12, zIndex: 3, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap", px: 2, py: 1.25, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, bgcolor: color.raised, boxShadow: shadow.raised }}
            >
              <Typography sx={{ ...typography.label, color: color.text, flex: "1 1 auto" }}>
                Unsaved changes{badColors.length ? ` · fix ${badColors.map((field) => (field === "secondary" ? "Secondary" : COLOR_LABELS[field as ColorField])).join(", ")} (use #RRGGBB)` : ""}
              </Typography>
              <PillButton size="small" variant="text" disabled={saving} onClick={discard} sx={{ color: color.muted }}>
                Discard
              </PillButton>
              <PillButton size="small" disabled={saving || invalid} onClick={() => void save()}>
                {saving ? "Saving…" : "Save"}
              </PillButton>
            </Box>
          ) : null}
        </Box>
      )}
    </PageBody>
  );
}

/* ── Start options ────────────────────────────────────────────────────────────────────────── */

/** What the collaterals use right now, where it came from, and the ways to change it. Loop is always named as the default. */
function CurrentBanner({ view, canEdit, busy, loopLoaded, dropsBook, onCreate, onLoopDefault, onReset }: {
  view: DesignSystemView; canEdit: boolean; busy: boolean; loopLoaded: boolean; dropsBook: boolean;
  onCreate: () => void; onLoopDefault: () => void; onReset: () => void;
}) {
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const chip = sourceChip(view);
  const updated = view.updated_at ? `Updated ${relativeTime(view.updated_at)}${view.updated_by ? ` by ${view.updated_by}` : ""}.` : "";
  const text: Record<string, string> = {
    "loop-default": "Every workspace starts with Loop's design system: warm ink and stone with an ember highlight, set in Figtree. Create your own with AI from a brand guide, images, your website or notes to replace it.",
    ai: `Created with AI from ${(view.brand_book_meta?.inputs.length ? inputsText(view.brand_book_meta.inputs) : "") || view.file_name || "your brand inputs"}. ${updated} The default is Loop's design system.`,
    custom: `Edited by hand. ${updated} The default is Loop's design system.`,
  };
  const title = view.source === "loop-default" ? "Loop default" : view.system.name;
  // What is in use (saved), not the unsaved draft below.
  const inUse = view.system.colors;
  const swatches = [inUse.deep, inUse.primary, inUse.accent, inUse.surface];
  return (
    <Box component="section" aria-label="Content design in use" sx={{ display: "grid", gap: 1.5, p: { xs: 2, md: 2.5 }, borderRadius: radii.xl, border: `1px solid ${color.hairline}`, bgcolor: color.raised }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 2, flexWrap: "wrap" }}>
        <Box aria-hidden sx={{ display: "flex", flexShrink: 0, pt: 0.5 }}>
          {swatches.map((hex, i) => (
            <Box key={i} sx={{ width: 28, height: 28, borderRadius: radii.round, bgcolor: hex, border: `2px solid ${color.raised}`, ml: i ? -1 : 0, boxShadow: `0 0 0 1px ${color.hairline}` }} />
          ))}
        </Box>
        <Box sx={{ flex: "1 1 280px", minWidth: 0 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
            <Typography sx={{ ...typography.overline, color: color.muted }}>In use</Typography>
            <Typography component="h2" sx={{ ...typography.subheading, color: color.text }}>{title}</Typography>
            <StatusChip label={chip.label} tone={chip.tone} dot />
          </Box>
          <Typography sx={{ ...typography.caption, color: color.muted, mt: 0.5, maxWidth: 720 }}>{text[view.source] || ""}</Typography>
        </Box>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
          {canEdit ? (
            <PillButton size="small" startIcon={<AutoAwesomeOutlinedIcon />} disabled={busy} onClick={onCreate}>
              Create with AI
            </PillButton>
          ) : null}
          {canEdit && view.source !== "loop-default" && !loopLoaded ? (
            <PillButton size="small" variant="gray" disabled={busy} onClick={onLoopDefault}>
              Use Loop default
            </PillButton>
          ) : null}
          <IconButton size="small" aria-label="More design system actions" onClick={(event) => setMenu(event.currentTarget)} sx={{ border: `1px solid ${color.hairline}`, borderRadius: radii.md }}>
            <MoreHorizRoundedIcon fontSize="small" />
          </IconButton>
          <Menu anchorEl={menu} open={Boolean(menu)} onClose={() => setMenu(null)}>
            {EXPORTS.filter((item) => item.format !== "markdown" || view.brand_book).map((item) => (
              <MenuItem key={item.format} component="a" href={designSystemApi.exportHref(item.format)} download={item.file} onClick={() => setMenu(null)}>
                <DownloadRoundedIcon fontSize="small" sx={{ mr: 1, color: color.muted }} />Export {item.label}
              </MenuItem>
            ))}
            {canEdit && (view.source === "ai" || view.source === "custom") ? (
              <MenuItem onClick={() => { setMenu(null); onReset(); }}>
                <RestartAltRoundedIcon fontSize="small" sx={{ mr: 1, color: color.muted }} />Reset to the Loop default
              </MenuItem>
            ) : null}
          </Menu>
        </Box>
      </Box>
      {loopLoaded && view.source !== "loop-default" ? (
        <Typography sx={{ ...typography.caption, color: color.text }}>
          The Loop default is loaded below.{dropsBook ? " Saving also removes the brand book." : ""} Save to use it.
        </Typography>
      ) : null}
      <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", alignItems: "center" }}>
        <Typography sx={{ ...typography.caption, color: color.muted }}>Applies to</Typography>
        {view.applies_to.map((name) => <StatusChip key={name} label={name} />)}
        <Typography sx={{ ...typography.caption, color: color.muted }}>· not the Loop app</Typography>
      </Box>
    </Box>
  );
}

const EXPORTS: { format: ExportFormat; label: string; file: string }[] = [
  { format: "markdown", label: "brand book (Markdown, .zip)", file: "brand-book.zip" },
  { format: "json", label: "tokens (JSON)", file: "design-tokens.json" },
  { format: "css", label: "tokens (CSS)", file: "design-tokens.css" },
];

/** Downloads of the saved design system and brand book. */
function ExportButtons({ hasBook, draft }: { hasBook: boolean; draft: boolean }) {
  return (
    <Box sx={{ display: "grid", gap: 0.5, justifyItems: "end" }}>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "flex-end" }}>
        {EXPORTS.filter((item) => item.format !== "markdown" || hasBook).map((item) => (
          <PillButton key={item.format} size="small" variant="gray" startIcon={<DownloadRoundedIcon />} href={designSystemApi.exportHref(item.format)} download={item.file}>
            {item.label.charAt(0).toUpperCase() + item.label.slice(1)}
          </PillButton>
        ))}
      </Box>
      {draft ? <Typography sx={{ ...typography.caption, color: color.muted }}>Downloads are of the saved version.</Typography> : null}
    </Box>
  );
}

function ImportedNotice({ imported, draft, fonts }: { imported: DesignDraft; draft: DesignSystem; fonts: DesignSystemView["fonts"] }) {
  const label = (id: string) => fonts.find((f) => f.id === id)?.label || id;
  const chosen = [label(draft.typography.display), label(draft.typography.body)];
  const plain = (text: string) => text.toLowerCase().replace(/\(system\)/, "").trim();
  const differs = imported.fonts_named.some((name) => !chosen.some((font) => plain(font).includes(plain(name)) || plain(name).includes(plain(font))));
  return (
    <Box sx={{ display: "grid", gap: 1.5 }}>
      <Banner severity="success">
        Built from {inputsText(imported.inputs) || imported.file_name || "your inputs"}. Review the fields and the brand book below
        (anything marked &quot;Suggested&quot; was filled in by AI), then Save.
      </Banner>
      {differs ? (
        <InfoPanel icon={InfoOutlinedIcon}>
          Your inputs name {imported.fonts_named.join(", ")}; the closest available fonts are selected ({chosen[0]}, {chosen[1]}).
        </InfoPanel>
      ) : null}
      {imported.colors_found.length ? (
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
          <Typography sx={{ ...typography.caption, color: color.muted }}>Colours found in your inputs:</Typography>
          {imported.colors_found.map((hex) => (
            <Box key={hex} title={hex} sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
              <Box sx={{ width: 16, height: 16, borderRadius: radii.xs, bgcolor: hex, border: `1px solid ${color.hairlineHover}` }} />
              <Typography component="span" sx={{ fontSize: font.size.label, fontFamily: font.family.mono, color: color.muted }}>{hex}</Typography>
            </Box>
          ))}
        </Box>
      ) : null}
    </Box>
  );
}

/* ── Editor ───────────────────────────────────────────────────────────────────────────────── */

type Edit = (fn: (current: DesignSystem) => DesignSystem) => void;

function titleCase(id: string) {
  return id.charAt(0).toUpperCase() + id.slice(1);
}

function Editor({ view, draft, edit, disabled, overridesReplaced, warnings, onFontsChanged }: { view: DesignSystemView; draft: DesignSystem; edit: Edit; disabled: boolean; overridesReplaced: boolean; warnings: string[]; onFontsChanged: () => void }) {
  const savedPrimary = draft.colors.primary.trim().toUpperCase() === view.system.colors.primary.toUpperCase();
  const scale = Object.entries(view.scale).sort(([a], [b]) => Number(a) - Number(b));
  const fontHelp = (id: string) => (view.fonts.find((f) => f.id === id)?.embedded === false ? "System font, not embedded: PDFs and films fall back to a similar font." : " ");
  const fontLabel = (f: DesignSystemView["fonts"][number]) => `${f.label}${f.own ? (f.source === "google" ? " · your font (Google Fonts)" : " · your font") : f.embedded ? "" : " · system font, not embedded"}`;
  const ratios = view.scale_ratios || [];
  const baseSize = draft.typography.base_size ?? 13.5;
  const ratio = draft.typography.scale ?? 1.25;
  const steps = [["4xl", 5], ["2xl", 3], ["lg", 1], ["base", 0], ["sm", -1]] as const;

  return (
    <>
      <BrandLogos>
        <TextField
          label="Name of this design"
          value={draft.name}
          disabled={disabled}
          onChange={(event) => edit((d) => ({ ...d, name: event.target.value }))}
          error={!draft.name.trim()}
          helperText={!draft.name.trim() ? "Give it a name." : undefined}
          slotProps={{ htmlInput: { maxLength: 60 } }}
          sx={{ maxWidth: 420 }}
        />
      </BrandLogos>

      <SettingsCard title="Colours" description="Every collateral is built from these. Shades and tints are derived from them.">
        {overridesReplaced ? (
          <InfoPanel icon={InfoOutlinedIcon}>This palette has hand-tuned shades. Editing colours here replaces them with shades derived from your colours.</InfoPanel>
        ) : null}
        {warnings.length ? (
          <Banner severity="warning">
            {warnings.map((warning) => (
              <Box key={warning}>{warning}</Box>
            ))}
          </Banner>
        ) : null}
        <Box sx={{ display: "grid", gap: 2.5 }}>
          {COLOR_GROUPS.map((group) => (
            <Box key={group.title} sx={{ display: "grid", gap: 1.25 }}>
              <Typography component="h3" sx={{ ...typography.overline, color: color.muted }}>{group.title}</Typography>
          {group.title === "Brand" ? (
            <ColorRow field="secondary" value={draft.colors.secondary || ""} help={view.color_help.secondary || "Optional. Empty: a mix of primary and accent."} optional disabled={disabled}
              onChange={(value) => edit((d) => ({ ...d, colors: { ...d.colors, secondary: value } }))} />
          ) : null}
          {group.fields.map((field) => (
            <Box key={field} sx={{ display: "grid", gap: 1 }}>
              <ColorRow field={field} value={draft.colors[field]} help={view.color_help[field] || ""} disabled={disabled} onChange={(value) => edit((d) => ({ ...d, colors: { ...d.colors, [field]: value } }))} />
              {field === "primary" ? (
                <Box sx={{ pl: { xs: 0, sm: "52px" } }}>
                  {savedPrimary && scale.length ? (
                    <>
                      <Box role="img" aria-label="Derived primary shades, 50 to 900" sx={{ display: "flex", borderRadius: radii.sm, overflow: "hidden", border: `1px solid ${color.hairline}` }}>
                        {scale.map(([step, hex]) => (
                          <Box key={step} title={`${step} ${hex}`} sx={{ flex: 1, height: 22, bgcolor: hex }} />
                        ))}
                      </Box>
                      <Box sx={{ display: "flex", justifyContent: "space-between", mt: 0.25 }}>
                        <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>{scale[0]?.[0]}</Typography>
                        <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>Derived shades</Typography>
                        <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>{scale[scale.length - 1]?.[0]}</Typography>
                      </Box>
                    </>
                  ) : (
                    <Typography sx={{ ...typography.caption, color: color.muted }}>The derived shades show here after you save; the preview already uses them.</Typography>
                  )}
                </Box>
              ) : null}
            </Box>
          ))}
            </Box>
          ))}
        </Box>
      </SettingsCard>

      <SettingsCard title="Typography" description="Embedded fonts travel inside every PDF, slide and film.">
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))" } }}>
          <TextField select label="Display font" value={draft.typography.display} disabled={disabled} helperText={fontHelp(draft.typography.display)} onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, display: event.target.value } }))}>
            {view.fonts.map((f) => (
              <MenuItem key={f.id} value={f.id}>
                {fontLabel(f)}
              </MenuItem>
            ))}
          </TextField>
          <TextField select label="Body font" value={draft.typography.body} disabled={disabled} helperText={fontHelp(draft.typography.body)} onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, body: event.target.value } }))}>
            {view.fonts.map((f) => (
              <MenuItem key={f.id} value={f.id}>
                {fontLabel(f)}
              </MenuItem>
            ))}
          </TextField>
          <TextField select label="Heading weight" value={draft.typography.heading_weight} disabled={disabled} onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, heading_weight: Number(event.target.value) } }))}>
            {WEIGHTS.map((weight) => (
              <MenuItem key={weight} value={weight}>
                {weight}
                {weight === 400 ? " · regular" : weight === 700 ? " · bold" : weight === 900 ? " · black" : ""}
              </MenuItem>
            ))}
          </TextField>
          <TextField select label="Headline letter-spacing" value={draft.typography.display_tracking ?? -0.02} disabled={disabled}
            onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, display_tracking: Number(event.target.value) } }))}>
            {TRACKING.map((item) => <MenuItem key={item.value} value={item.value}>{item.label}</MenuItem>)}
          </TextField>
          <TextField label="Display typeface in your guide" value={draft.typography.display_family || ""} disabled={disabled}
            helperText="Used first where it is installed; the font above is the fallback."
            onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, display_family: event.target.value.slice(0, 60) } }))} />
          <TextField label="Body typeface in your guide" value={draft.typography.body_family || ""} disabled={disabled}
            helperText="Used first where it is installed; the font above is the fallback."
            onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, body_family: event.target.value.slice(0, 60) } }))} />
          <TextField type="number" label="Body size (px)" value={baseSize} disabled={disabled}
            helperText="Document body text; every other size follows the scale."
            slotProps={{ htmlInput: { min: 11, max: 20, step: 0.5 } }}
            onChange={(event) => {
              const next = Number(event.target.value);
              if (Number.isFinite(next)) edit((d) => ({ ...d, typography: { ...d.typography, base_size: Math.min(20, Math.max(11, next)) } }));
            }} />
          <TextField select label="Size scale" value={ratio} disabled={disabled} helperText="How much bigger each heading step is."
            onChange={(event) => edit((d) => ({ ...d, typography: { ...d.typography, scale: Number(event.target.value) } }))}>
            {ratios.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
          </TextField>
        </Box>
        <Box aria-label="Type scale sample" sx={{ display: "grid", gap: 0.5, p: 2, borderRadius: radii.md, border: `1px solid ${color.hairline}`, overflow: "hidden" }}>
          {steps.map(([name, step]) => {
            const size = Math.round(baseSize * ratio ** step * 2) / 2;
            return (
              <Box key={name} sx={{ display: "flex", alignItems: "baseline", gap: 1.5, minWidth: 0 }}>
                <Typography sx={{ ...typography.caption, color: color.muted, width: 64, flexShrink: 0, fontVariantNumeric: "tabular-nums" }}>{name} · {size}px</Typography>
                <Typography sx={{ fontSize: `${Math.min(size, 44)}px`, lineHeight: 1.2, color: color.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>Plain words people trust</Typography>
              </Box>
            );
          })}
        </Box>
      </SettingsCard>

      <FontLibrary disabled={disabled} onChanged={onFontsChanged} />

      <SettingsCard title="Shape and components" description="Corner radius, spacing and the look of buttons and cards. A4 documents use about half the radius.">
        <Box sx={{ display: "flex", alignItems: "center", gap: 2, maxWidth: 480 }}>
          <Typography id="radius-label" sx={{ ...typography.label, color: color.text, flexShrink: 0 }}>Corner radius</Typography>
          <Slider
            aria-labelledby="radius-label"
            min={0}
            max={40}
            step={1}
            value={draft.shape.radius}
            disabled={disabled}
            valueLabelDisplay="auto"
            getAriaValueText={(value) => `${value} pixels`}
            onChange={(_, value) => edit((d) => ({ ...d, shape: { ...d.shape, radius: Array.isArray(value) ? value[0] : value } }))}
            sx={{ flex: 1, minWidth: 0 }}
          />
          <Typography sx={{ ...typography.label, color: color.muted, width: 44, textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{draft.shape.radius} px</Typography>
          <Box aria-hidden sx={{ width: 36, height: 36, flexShrink: 0, borderRadius: `${draft.shape.radius}px`, border: `1.5px solid ${color.text}` }} />
        </Box>
        <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(3, minmax(0, 1fr))" } }}>
          <TextField select label="Spacing" value={draft.shape.density || "regular"} disabled={disabled} helperText="Room around blocks, cards and table cells."
            onChange={(event) => edit((d) => ({ ...d, shape: { ...d.shape, density: event.target.value as Density } }))}>
            {(view.densities || ["compact", "regular", "comfortable"]).map((id) => <MenuItem key={id} value={id}>{titleCase(id)}</MenuItem>)}
          </TextField>
          <TextField select label="Buttons and pills" value={draft.shape.button || "pill"} disabled={disabled} helperText="Calls to action, tags and product pills."
            onChange={(event) => edit((d) => ({ ...d, shape: { ...d.shape, button: event.target.value as ButtonStyle } }))}>
            {(view.button_styles || ["pill", "rounded", "square"]).map((id) => <MenuItem key={id} value={id}>{titleCase(id)}</MenuItem>)}
          </TextField>
          <TextField select label="Cards" value={draft.shape.card || "outline"} disabled={disabled} helperText="Panels, steps and stat cards."
            onChange={(event) => edit((d) => ({ ...d, shape: { ...d.shape, card: event.target.value as CardStyle } }))}>
            {(view.card_styles || ["outline", "shadow", "filled"]).map((id) => <MenuItem key={id} value={id}>{titleCase(id)}</MenuItem>)}
          </TextField>
        </Box>
      </SettingsCard>

      <SettingsCard title="Effects" description="What the brand allows on screen. Documents and launch films follow these rules, whatever their style.">
        <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))" } }}>
          {([
            ["gradients", "Gradients and glows", [["yes", "Allowed"], ["no", "Not allowed: flat colours only"]]],
            ["shadows", "Shadows", [["none", "None"], ["dialogs", "Only menus and dialogs"], ["soft", "Soft"], ["rich", "Rich"]]],
            ["label_case", "Labels and tags", [["upper", "Uppercase allowed"], ["sentence", "Sentence case only"]]],
            ["accent", "Accent colour", [["any", "Anywhere"], ["brand-only", "Logo and brand fields only"]]],
          ] as const).map(([key, label, options]) => {
            const fx = { ...DEFAULT_EFFECTS, ...(draft.effects || {}) };
            const value = key === "gradients" ? (fx.gradients ? "yes" : "no") : String(fx[key]);
            return (
              <TextField key={key} select label={label} value={value} disabled={disabled}
                onChange={(event) => edit((d) => {
                  const next = { ...DEFAULT_EFFECTS, ...(d.effects || {}) };
                  const v = event.target.value;
                  return { ...d, effects: key === "gradients" ? { ...next, gradients: v === "yes" } : { ...next, [key]: v } as typeof next };
                })}>
                {options.map(([v, text]) => <MenuItem key={v} value={v}>{text}</MenuItem>)}
              </TextField>
            );
          })}
          <TextField
            label="Dark ground for films"
            placeholder="#050B1F"
            value={draft.effects?.dark_ground || ""}
            disabled={disabled}
            error={!!draft.effects?.dark_ground && !isHex(draft.effects.dark_ground)}
            helperText={draft.effects?.dark_ground && !isHex(draft.effects.dark_ground)
              ? "Use #RRGGBB, or leave empty"
              : "The dark surface the brand stands on in dark film styles. Empty: a near-black of the primary colour (never the text colour)."}
            onChange={(event) => edit((d) => ({ ...d, effects: { ...DEFAULT_EFFECTS, ...(d.effects || {}), dark_ground: event.target.value.trim().toUpperCase() } }))}
          />
        </Box>
      </SettingsCard>

      <SettingsCard title="Voice" description="How the copy in every collateral sounds. AI writers follow it.">
        <TextField
          label="Tone"
          multiline
          minRows={2}
          value={draft.voice.tone}
          disabled={disabled}
          onChange={(event) => edit((d) => ({ ...d, voice: { ...d.voice, tone: event.target.value } }))}
          helperText={`${draft.voice.tone.length} / ${MAX_TONE}`}
          slotProps={{ htmlInput: { maxLength: MAX_TONE } }}
        />
        <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))" } }}>
          <LineList label="Do" lines={draft.voice.do} disabled={disabled} onChange={(lines) => edit((d) => ({ ...d, voice: { ...d.voice, do: lines } }))} />
          <LineList label="Don't" lines={draft.voice.dont} disabled={disabled} onChange={(lines) => edit((d) => ({ ...d, voice: { ...d.voice, dont: lines } }))} />
        </Box>
        <LineList label="Brand language" lines={draft.voice.keywords || []} disabled={disabled} onChange={(lines) => edit((d) => ({ ...d, voice: { ...d.voice, keywords: lines } }))} />
      </SettingsCard>

      <SettingsCard title="Notes" description="Anything else designers and writers should know: layouts to avoid, imagery, legal lines.">
        <TextField
          label="Notes"
          multiline
          minRows={3}
          value={draft.notes}
          disabled={disabled}
          onChange={(event) => edit((d) => ({ ...d, notes: event.target.value }))}
          error={draft.notes.length > MAX_NOTES}
          helperText={`${draft.notes.length} / ${MAX_NOTES}`}
          slotProps={{ htmlInput: { maxLength: MAX_NOTES } }}
        />
      </SettingsCard>

      <BrandReferenceImages />
      <CustomGuides />
    </>
  );
}

function ColorRow({ field, value, help, disabled, onChange, optional = false }: { field: ColorField | "secondary"; value: string; help: string; disabled: boolean; onChange: (value: string) => void; optional?: boolean }) {
  const label = field === "secondary" ? "Secondary" : COLOR_LABELS[field];
  const valid = (optional && !value.trim()) || isHex(value);
  const id = `color-${field}`;
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: "40px minmax(0, 1fr) 128px", gap: 1.5, alignItems: "center" }}>
      <Box
        component="input"
        type="color"
        aria-label={`${label} colour picker`}
        disabled={disabled}
        value={isHex(value) ? value.trim().toLowerCase() : "#000000"}
        onChange={(event: ChangeEvent<HTMLInputElement>) => onChange(event.target.value.toUpperCase())}
        sx={{
          width: 40,
          height: 40,
          p: 0,
          border: `1px solid ${color.hairlineHover}`,
          borderRadius: radii.md,
          bgcolor: "transparent",
          cursor: disabled ? "default" : "pointer",
          "&::-webkit-color-swatch-wrapper": { p: "3px" },
          "&::-webkit-color-swatch": { border: 0, borderRadius: radii.sm },
          "&::-moz-color-swatch": { border: 0, borderRadius: radii.sm },
          "&:focus-visible": { outline: "none", boxShadow: shadow.focus },
        }}
      />
      <Box sx={{ minWidth: 0 }}>
        <Typography component="label" htmlFor={id} sx={{ ...typography.label, color: color.text, display: "block" }}>{label}</Typography>
        {help ? <Typography sx={{ ...typography.caption, color: color.muted, lineHeight: 1.35 }}>{help}</Typography> : null}
      </Box>
      <TextField
        id={id}
        size="small"
        value={value}
        disabled={disabled}
        error={!valid}
        onChange={(event) => onChange(event.target.value)}
        onBlur={() => {
          const tidy = normalizeHex(value);
          if (tidy !== value) onChange(tidy);
        }}
        placeholder={optional ? "Derived" : undefined}
        helperText={valid ? undefined : "Use #RRGGBB"}
        slotProps={{ htmlInput: { maxLength: 7, spellCheck: false, autoComplete: "off", style: { fontFamily: font.family.mono } } }}
      />
    </Box>
  );
}

function LineList({ label, lines, disabled, onChange }: { label: string; lines: string[]; disabled: boolean; onChange: (lines: string[]) => void }) {
  const inputs = useRef<(HTMLInputElement | null)[]>([]);
  const [focusLast, setFocusLast] = useState(false);
  useEffect(() => {
    if (!focusLast) return;
    inputs.current[lines.length - 1]?.focus();
    setFocusLast(false);
  }, [focusLast, lines.length]);
  return (
    <Box role="group" aria-label={`${label} lines`} sx={{ display: "grid", gap: 1, alignContent: "start", minWidth: 0 }}>
      <Typography sx={{ ...typography.label, color: color.text }}>{label}</Typography>
      {lines.length ? null : <Typography sx={{ ...typography.caption, color: color.muted }}>No lines yet.</Typography>}
      {lines.map((line, index) => (
        <Box key={index} sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
          <TextField
            size="small"
            fullWidth
            value={line}
            disabled={disabled}
            inputRef={(el: HTMLInputElement | null) => {
              inputs.current[index] = el;
            }}
            onChange={(event) => onChange(lines.map((l, i) => (i === index ? event.target.value : l)))}
            onKeyDown={(event) => {
              if (event.key === "Enter" && lines.length < MAX_LINES) {
                event.preventDefault();
                onChange([...lines, ""]);
                setFocusLast(true);
              }
            }}
            slotProps={{ htmlInput: { maxLength: 160, "aria-label": `${label} line ${index + 1}` } }}
          />
          {disabled ? null : (
            <IconButton size="small" aria-label={`Remove ${label} line ${index + 1}`} onClick={() => onChange(lines.filter((_, i) => i !== index))}>
              <CloseRoundedIcon fontSize="small" />
            </IconButton>
          )}
        </Box>
      ))}
      {disabled ? null : (
        <Box>
          <PillButton
            size="small"
            variant="text"
            startIcon={<AddRoundedIcon />}
            disabled={lines.length >= MAX_LINES}
            onClick={() => {
              onChange([...lines, ""]);
              setFocusLast(true);
            }}
          >
            {lines.length >= MAX_LINES ? `Up to ${MAX_LINES} lines` : `Add a "${label}" line`}
          </PillButton>
        </Box>
      )}
    </Box>
  );
}

/* ── Live preview ─────────────────────────────────────────────────────────────────────────── */

const PREVIEWS: { id: PreviewKind; label: string }[] = [
  { id: "onepager", label: "One-pager" },
  { id: "post", label: "Social post" },
  { id: "slide", label: "Slide" },
];

function LivePreview({ system, valid }: { system: DesignSystem; valid: boolean }) {
  const [kind, setKind] = useState<PreviewKind>("onepager");
  const [size, setSize] = useState({ width: PAGE.width, height: PAGE.height });
  const [html, setHtml] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const key = stable(system);
  const first = useRef(true);

  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    const delay = first.current ? 0 : 600;
    first.current = false;
    const timer = window.setTimeout(async () => {
      setBusy(true);
      try {
        const out = await designSystemApi.preview(JSON.parse(key) as DesignSystem, controller.signal, kind);
        setHtml(out.html);
        setSize({ width: out.width, height: out.height });
        setError("");
      } catch (err) {
        if (!controller.signal.aborted) setError(errorText(err));
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }, delay);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
      setBusy(false);
    };
  }, [key, valid, kind]);

  return (
    <Box component="section" aria-label="Live preview" sx={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 1, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 1 }}>
        <Typography component="h2" sx={{ ...typography.overline, color: color.muted }}>Live preview</Typography>
        {!valid ? <Typography sx={{ ...typography.caption, color: color.warning }}>Fix the fields to refresh</Typography> : null}
      </Box>
      <Segmented value={kind} onChange={(id) => { setHtml(""); setKind(id as PreviewKind); }} options={PREVIEWS} />
      <Box sx={{ height: 3 }}>{busy ? <LinearProgress aria-label="Refreshing the preview" sx={{ height: 3, borderRadius: radii.pill }} /> : null}</Box>
      {error ? <Banner severity="warning">{html ? `The preview could not refresh: ${error}` : error}</Banner> : null}
      {html ? <ScaledPage html={html} width={size.width} height={size.height} title={`Sample ${PREVIEWS.find((p) => p.id === kind)?.label.toLowerCase()} in this design system`} />
        : error ? null : <Skeleton variant="rounded" sx={{ width: "100%", height: "auto", aspectRatio: kind === "post" ? "1080 / 1350" : kind === "slide" ? "1600 / 900" : `${PAGE.width} / ${PAGE.height}` }} />}
    </Box>
  );
}

/** The sample page at its own size (A4, post or slide), scaled down to its column (like the run view's ScaledPage). */
function ScaledPage({ html, width, height, title }: { html: string; width: number; height: number; title: string }) {
  const frame = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.5);
  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setScale(Math.min(1, entry.contentRect.width / width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, [width]);
  return (
    <Box ref={frame} sx={{ width: "100%", maxWidth: width, minWidth: 0, mx: "auto" }}>
      <Box sx={{ height: height * scale, width: "100%", overflow: "hidden", borderRadius: radii.md, border: `1px solid ${color.hairline}`, boxShadow: shadow.raised, bgcolor: "#fff" /* preview of a printed page */ }}>
        {/* Empty sandbox: no scripts, no same-origin. */}
        <Box component="iframe" srcDoc={html} title={title} sandbox="" sx={{ display: "block", width, height, border: 0, transform: `scale(${scale})`, transformOrigin: "0 0", bgcolor: "#fff" }} />
      </Box>
    </Box>
  );
}

/* ── Versions (AC-4629) ─────────────────────────────────────────────────────────────────── */

function versionSource(v: DesignVersion) {
  if (v.default) return "Loop default (reset)";
  if (v.source.startsWith("restored-v")) return `Restored from v${v.source.slice("restored-v".length)}`;
  return v.source === "ai" ? `Created with AI${v.file_name ? ` from ${v.file_name}` : ""}` : v.source === "seed" ? "Workspace seed" : "Edited by hand";
}

function VersionHistory({ current, canEdit, dirty, onRestored }: { current: number; canEdit: boolean; dirty: boolean; onRestored: (next: DesignSystemView) => void }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState<DesignVersion[] | null>(null);
  const [busy, setBusy] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setRows(null);
    designSystemApi.versions().then((out) => setRows(out.versions)).catch((err) => setError(errorText(err)));
  }, [open, current]);

  async function restore(version: number) {
    const ok = await confirm({
      title: `Restore version ${version}?`,
      body: `New content uses version ${version} again (saved as version ${current + 1}). Content already made keeps its look.${dirty ? " Your unsaved changes are discarded." : ""}`,
      confirmLabel: "Restore",
    });
    if (!ok) return;
    setBusy(version);
    try {
      onRestored(await designSystemApi.restore(version));
      toast(`Version ${version} restored.`, { tone: "success" });
      setOpen(false);
    } catch (err) {
      toast(errorText(err), { tone: "error" });
    } finally {
      setBusy(0);
    }
  }

  return (
    <>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        <Typography sx={{ ...typography.caption, color: color.muted }}>
          {current ? `Version ${current}. New content records the version it was made with.` : "Not saved yet: content uses Loop's default."}
        </Typography>
        {current ? <PillButton size="small" variant="text" onClick={() => setOpen(true)}>Version history</PillButton> : null}
      </Box>
      <AppDialog open={open} onClose={() => setOpen(false)} title="Version history" titleId="design-versions-title">
        {error ? <Banner severity="error">{error}</Banner> : null}
        {!rows && !error ? <LoadingBlock rows={3} height={44} /> : null}
        <Box sx={{ display: "grid", gap: 1 }}>
          {(rows || []).map((v) => (
            <Box key={v.version} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1, borderBottom: `1px solid ${color.hairline}` }}>
              <Typography sx={{ ...typography.label, color: color.text, width: 40, flexShrink: 0 }}>v{v.version}</Typography>
              <Box sx={{ minWidth: 0, flex: 1 }}>
                <Typography sx={{ ...typography.label, color: color.text }}>{versionSource(v)}</Typography>
                <Typography sx={{ ...typography.caption, color: color.muted }}>{[v.created_by, v.created_at ? relativeTime(v.created_at) : ""].filter(Boolean).join(" · ")}</Typography>
              </Box>
              {v.version === current ? <StatusChip tone="success" label="In use" /> : canEdit ? (
                <PillButton size="small" variant="gray" disabled={Boolean(busy)} onClick={() => void restore(v.version)}>{busy === v.version ? "Restoring…" : "Restore"}</PillButton>
              ) : null}
            </Box>
          ))}
        </Box>
      </AppDialog>
    </>
  );
}

/* ── Fonts (AC-4629) ────────────────────────────────────────────────────────────────────── */

const FONT_WEIGHTS = ["400", "500", "600", "700", "800"];

function FontLibrary({ disabled, onChanged }: { disabled: boolean; onChanged: () => void }) {
  const toast = useToast();
  const [fonts, setFonts] = useState<DesignFont[] | null>(null);
  const [max, setMax] = useState(6);
  const [error, setError] = useState("");
  const [google, setGoogle] = useState("");
  const [family, setFamily] = useState("");
  const [weight, setWeight] = useState("400");
  const [italic, setItalic] = useState(false);
  const [busy, setBusy] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    designSystemApi.fonts().then((out) => { setFonts(out.fonts); setMax(out.max); }).catch((err) => setError(errorText(err)));
  }, []);

  async function run(label: string, action: () => Promise<{ fonts: DesignFont[] }>, done: string) {
    setBusy(label);
    try {
      const out = await action();
      setFonts(out.fonts);
      onChanged();
      toast(done, { tone: "success" });
      return true;
    } catch (err) {
      toast(errorText(err), { tone: "error" });
      return false;
    } finally {
      setBusy("");
    }
  }

  const full = fonts ? fonts.length >= max : false;
  return (
    <SettingsCard title="Your fonts" description="Add your brand fonts: any Google Font by name, or your own font files (WOFF2, WOFF, TTF or OTF). They are embedded in every page, PDF and film. Then pick them as the display or body font above.">
      {error ? <Banner severity="error">{error}</Banner> : null}
      {!fonts && !error ? <LoadingBlock rows={1} height={40} /> : null}
      {fonts && fonts.length ? (
        <Box sx={{ display: "grid", gap: 0.75 }}>
          {fonts.map((f) => (
            <Box key={f.id} sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
              <Typography sx={{ ...typography.label, color: color.text, flex: 1, minWidth: 0 }}>
                {f.label} <Box component="span" sx={{ color: color.muted }}>· {f.source === "google" ? "Google Fonts" : "uploaded"} · {(f.weights || []).join(", ")}</Box>
              </Typography>
              <PillButton size="small" variant="text" disabled={disabled || Boolean(busy)}
                onClick={() => void run(f.id, () => designSystemApi.removeFont(f.id), `${f.label} removed.`)}>Remove</PillButton>
            </Box>
          ))}
        </Box>
      ) : fonts ? <Typography sx={{ ...typography.caption, color: color.muted }}>No fonts of your own yet.</Typography> : null}
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "minmax(0, 1fr) auto" }, alignItems: "start" }}>
        <TextField size="small" label="Google Font name" placeholder="e.g. Lato" value={google} disabled={disabled || full} onChange={(e) => setGoogle(e.target.value.slice(0, 60))}
          helperText={full ? `Keep at most ${max} fonts. Remove one first.` : "The exact name from fonts.google.com. Regular and bold are added."} />
        <PillButton size="small" disabled={disabled || full || !google.trim() || Boolean(busy)}
          onClick={async () => { if (await run("google", () => designSystemApi.addGoogleFont(google.trim()), `${google.trim()} added.`)) setGoogle(""); }}>
          {busy === "google" ? "Adding…" : "Add Google Font"}
        </PillButton>
      </Box>
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "minmax(0, 1fr) 110px 110px auto" }, alignItems: "start" }}>
        <TextField size="small" label="Family name of the file" value={family} disabled={disabled || full} onChange={(e) => setFamily(e.target.value.slice(0, 60))}
          helperText="Upload each weight with the same family name." />
        <TextField select size="small" label="Weight" value={weight} disabled={disabled || full} onChange={(e) => setWeight(e.target.value)}>
          {FONT_WEIGHTS.map((w) => <MenuItem key={w} value={w}>{w}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Style" value={italic ? "italic" : "normal"} disabled={disabled || full} onChange={(e) => setItalic(e.target.value === "italic")}>
          <MenuItem value="normal">Normal</MenuItem>
          <MenuItem value="italic">Italic</MenuItem>
        </TextField>
        <PillButton size="small" variant="gray" disabled={disabled || full || !family.trim() || Boolean(busy)} onClick={() => input.current?.click()}>
          {busy === "upload" ? "Uploading…" : "Upload font file"}
        </PillButton>
        <input ref={input} type="file" hidden accept=".woff2,.woff,.ttf,.otf,font/woff2,font/woff,font/ttf,font/otf"
          onChange={async (event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) await run("upload", () => designSystemApi.uploadFont(file, family.trim(), weight, italic ? "italic" : "normal"), `${family.trim()} ${weight} added.`);
          }} />
      </Box>
    </SettingsCard>
  );
}
