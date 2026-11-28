"use client";

/**
 * The brand book (Settings → Design system): a living reference of the workspace's brand, foundations, components and
 * patterns, shown for the saved book and for a Create-with-AI draft before it is saved. Entries are edited inline
 * (source becomes "edited"); a section can be regenerated with instructions. Every change stays a draft until the
 * page's Save (PUT /api/design-system with `brand_book`).
 *
 * Colours drawn from the book (swatches, specimens, shadows) are data, so they are inline values; every label,
 * surface and border around them uses the app's tokens. Values from the model are checked before they reach CSS.
 */
import AutorenewRoundedIcon from "@mui/icons-material/AutorenewRounded";
import CheckRoundedIcon from "@mui/icons-material/CheckRounded";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { keyframes } from "@mui/material/styles";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AppDialog, Banner, PillButton, StatusChip, type StatusTone } from "@/app/ui";
import { relativeTime } from "@/app/ui/platform";
import { color, font, radii, typography } from "@/app/ui/tokens";
import {
  designSystemApi,
  sameJson,
  type BrandBook,
  type BrandEntry,
  type BrandFoundations,
  type BrandInput,
  type BrandSection,
  type BrandSectionId,
  type BrandSource,
  type DesignSystem,
} from "@/lib/design-system";

/* ── Safe CSS from data ─────────────────────────────────────────────────────────────────────── */

const HEX_ANY = /^#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i;
const SHADOW_OK = /^[\w\s#.,()%-]{1,300}$/;
const CURVE_OK = /^(?:linear|ease|ease-in|ease-out|ease-in-out|cubic-bezier\(\s*-?\d*\.?\d+\s*,\s*-?\d*\.?\d+\s*,\s*-?\d*\.?\d+\s*,\s*-?\d*\.?\d+\s*\)|steps\(\s*\d+\s*(?:,\s*[a-z-]+)?\s*\))$/i;

/** A colour from the book, or transparent when it is not a hex colour. */
export function swatch(value: string | undefined): string {
  return value && HEX_ANY.test(value.trim()) ? value.trim() : "transparent";
}

function safeShadow(value: string | undefined) {
  return value && SHADOW_OK.test(value.trim()) ? value.trim() : "none";
}

function safeCurve(value: string | undefined) {
  return value && CURVE_OK.test(value.trim()) ? value.trim() : "ease";
}

function safeFont(value: string | undefined) {
  const clean = (value || "").replace(/[;{}<>\\]/g, "").slice(0, 200).trim();
  return clean || "inherit";
}

const num = (value: unknown, fallback = 0) => (typeof value === "number" && Number.isFinite(value) ? value : fallback);

/* ── Sources ────────────────────────────────────────────────────────────────────────────────── */

const SOURCE: Record<BrandSource, { label: string; tone: StatusTone; hint: string; short: string }> = {
  guide: { label: "From your guide", tone: "success", hint: "Stated in what you gave AI", short: "stated in your inputs" },
  inferred: { label: "Suggested", tone: "info", hint: "Your inputs don't say; AI suggested it. Check it.", short: "AI filled a gap" },
  computed: { label: "Calculated", tone: "default", hint: "Worked out from your colours and type", short: "worked out from your colours and type" },
  edited: { label: "Edited", tone: "brand", hint: "Changed by a person", short: "changed by a person" },
};

export function SourceBadge({ source }: { source: BrandSource | undefined }) {
  const s = SOURCE[source && source in SOURCE ? source : "inferred"];
  return (
    <Tooltip title={s.hint}>
      <Box component="span" sx={{ display: "inline-flex", flexShrink: 0 }}>
        <StatusChip label={s.label} tone={s.tone} />
      </Box>
    </Tooltip>
  );
}

const INPUT_LABEL: Record<BrandInput["kind"], string> = { pdf: "brand guide", image: "image", url: "website", notes: "notes" };

/* ── Brand book ─────────────────────────────────────────────────────────────────────────────── */

const ORDER = ["brand", "foundations", "components", "patterns"];
const REGENERABLE: BrandSectionId[] = ["brand", "foundations", "components", "patterns"];

type BookTab = { id: string; title: string };

export function BrandBookView({
  book,
  saved,
  inputs,
  generatedAt,
  isDraft,
  canEdit,
  disabled,
  system,
  onChange,
  exports,
}: {
  book: BrandBook;
  /** The saved book, to mark sections that changed. */
  saved: BrandBook | null;
  inputs: BrandInput[];
  generatedAt?: string;
  /** Not saved yet (a Create-with-AI result, edits or regenerated sections). */
  isDraft: boolean;
  canEdit: boolean;
  disabled: boolean;
  /** The compact system the book goes with (sent to Regenerate). */
  system: DesignSystem;
  onChange: (next: BrandBook) => void;
  exports?: ReactNode;
}) {
  const sections = Array.isArray(book.sections) ? book.sections : [];
  const tabs: BookTab[] = [];
  for (const id of ORDER) {
    if (id === "foundations") {
      if (book.foundations) tabs.push({ id, title: "Foundations" });
    } else {
      const section = sections.find((s) => s.id === id);
      if (section) tabs.push({ id, title: section.title || id });
    }
  }
  for (const section of sections) if (!ORDER.includes(section.id)) tabs.push({ id: section.id, title: section.title || section.id });

  const [tab, setTab] = useState(tabs[0]?.id || "brand");
  const [regenerate, setRegenerate] = useState<BookTab | null>(null);
  const current = tabs.find((t) => t.id === tab) || tabs[0];

  const sectionChanged = (id: string) => {
    if (!saved) return false;
    if (id === "foundations") return !sameJson(book.foundations, saved.foundations);
    return !sameJson(sections.find((s) => s.id === id), (saved.sections || []).find((s) => s.id === id));
  };

  function replaceSection(next: BrandSection) {
    const exists = sections.some((s) => s.id === next.id);
    onChange({ ...book, sections: exists ? sections.map((s) => (s.id === next.id ? next : s)) : [...sections, next] });
  }

  const inputText = inputs.length
    ? inputs.map((input) => (input.kind === "notes" ? "your notes" : input.name || INPUT_LABEL[input.kind])).join(", ")
    : "";

  return (
    <Box component="section" aria-label="Brand book" sx={{ containerType: "inline-size", containerName: "brandbook", display: "grid", gap: 2, p: { xs: 2, md: 2.5 }, borderRadius: radii.xl, border: `1px solid ${isDraft ? color.brandLine : color.hairline}`, bgcolor: color.raised, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, flexWrap: "wrap" }}>
        <Box sx={{ flex: "1 1 280px", minWidth: 0 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
            <Typography component="h2" sx={{ fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, letterSpacing: "-0.01em", color: color.text }}>Brand book</Typography>
            {isDraft ? <StatusChip label="Draft · not saved" tone="warning" dot /> : null}
          </Box>
          <Typography sx={{ ...typography.caption, color: color.muted, mt: 0.5, maxWidth: 680 }}>
            The full reference for your marketing content: brand, foundations, components and patterns.
            {inputText ? ` Built with AI from ${inputText}${generatedAt ? `, ${relativeTime(generatedAt)}` : ""}.` : ""}
          </Typography>
        </Box>
        {exports ? <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>{exports}</Box> : null}
      </Box>

      <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", alignItems: "center" }}>
        {(Object.keys(SOURCE) as BrandSource[]).map((key) => (
          <Box key={key} sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
            <SourceBadge source={key} />
            <Typography sx={{ ...typography.caption, color: color.muted, mr: 1 }}>{SOURCE[key].short}</Typography>
          </Box>
        ))}
      </Box>

      {tabs.length > 1 ? (
        <Tabs
          value={current?.id || false}
          onChange={(_, value: string) => setTab(value)}
          aria-label="Brand book sections"
          variant="scrollable"
          allowScrollButtonsMobile
          sx={{ borderBottom: `1px solid ${color.hairline}`, minWidth: 0 }}
        >
          {tabs.map((t) => (
            <Tab key={t.id} value={t.id} label={t.title} id={`brand-book-tab-${t.id}`} aria-controls="brand-book-panel" />
          ))}
        </Tabs>
      ) : null}

      {current ? (
        <Box role="tabpanel" id="brand-book-panel" aria-labelledby={tabs.length > 1 ? `brand-book-tab-${current.id}` : undefined} aria-label={tabs.length > 1 ? undefined : current.title} sx={{ display: "grid", gap: 2, minWidth: 0 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
            <Typography component="h3" sx={{ ...typography.heading, color: color.text, flex: "1 1 auto" }}>{current.title}</Typography>
            {sectionChanged(current.id) ? <StatusChip label="Changed · not saved" tone="warning" /> : null}
            {canEdit && REGENERABLE.includes(current.id as BrandSectionId) ? (
              <PillButton size="small" variant="gray" startIcon={<AutorenewRoundedIcon />} disabled={disabled} onClick={() => setRegenerate(current)}>
                Regenerate
              </PillButton>
            ) : null}
          </Box>
          {current.id === "foundations" ? (
            <FoundationsView foundations={book.foundations} />
          ) : (
            <SectionView
              section={sections.find((s) => s.id === current.id)}
              canEdit={canEdit && !disabled}
              onChange={replaceSection}
            />
          )}
        </Box>
      ) : (
        <Typography sx={{ ...typography.caption, color: color.muted }}>This brand book has no sections yet.</Typography>
      )}

      <RegenerateDialog
        target={regenerate}
        book={book}
        system={system}
        onClose={() => setRegenerate(null)}
        onDone={(result) => {
          if (result.foundations) onChange({ ...book, foundations: result.foundations });
          else if (result.section) replaceSection(result.section);
          setRegenerate(null);
        }}
      />
    </Box>
  );
}

/* ── Sections (brand, components, patterns) ─────────────────────────────────────────────────── */

function SectionView({ section, canEdit, onChange }: { section: BrandSection | undefined; canEdit: boolean; onChange: (next: BrandSection) => void }) {
  const groups = section && Array.isArray(section.groups) ? section.groups : [];
  if (!section || !groups.length) return <Typography sx={{ ...typography.caption, color: color.muted }}>Nothing in this section yet. Regenerate it to fill it in.</Typography>;
  return (
    <Box sx={{ display: "grid", gap: 2.5, minWidth: 0 }}>
      {groups.map((group, g) => (
        <Box key={group.id || g} component="section" aria-label={group.title} sx={{ display: "grid", gap: 0, minWidth: 0, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, overflow: "hidden" }}>
          <Typography component="h4" sx={{ ...typography.overline, color: color.muted, px: 2, py: 1.25, bgcolor: color.nav, borderBottom: `1px solid ${color.hairline}` }}>
            {group.title}
          </Typography>
          {(Array.isArray(group.entries) ? group.entries : []).map((entry, e) => (
            <EntryRow
              key={`${group.id}-${e}`}
              entry={entry}
              canEdit={canEdit}
              last={e === group.entries.length - 1}
              onChange={(next) =>
                onChange({ ...section, groups: groups.map((x, gi) => (gi === g ? { ...x, entries: x.entries.map((y, ei) => (ei === e ? next : y)) } : x)) })
              }
            />
          ))}
        </Box>
      ))}
    </Box>
  );
}

function EntryRow({ entry, canEdit, last, onChange }: { entry: BrandEntry; canEdit: boolean; last: boolean; onChange: (next: BrandEntry) => void }) {
  const isList = Array.isArray(entry.value);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const list = isList ? (entry.value as string[]) : [];
  const value = isList ? "" : String(entry.value ?? "");

  function start() {
    setText(isList ? list.join("\n") : value);
    setEditing(true);
  }
  function commit() {
    const next = isList ? text.split("\n").map((line) => line.trim()).filter(Boolean) : text.trim();
    if (!sameJson(next, entry.value)) onChange({ ...entry, value: next, source: "edited" });
    setEditing(false);
  }

  return (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr)",
        gap: 0.75,
        px: 2,
        py: 1.5,
        borderBottom: last ? 0 : `1px solid ${color.hairline}`,
        minWidth: 0,
        "@container brandbook (min-width: 640px)": { gridTemplateColumns: "minmax(140px, 220px) minmax(0, 1fr)", gap: 2 },
      }}
    >
      <Box sx={{ minWidth: 0 }}>
        <Typography sx={{ ...typography.label, color: color.text, overflowWrap: "anywhere" }}>{entry.label}</Typography>
        <Box sx={{ mt: 0.5 }}>
          <SourceBadge source={entry.source} />
        </Box>
      </Box>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1, minWidth: 0 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {editing ? (
            <Box sx={{ display: "grid", gap: 1 }}>
              <TextField
                size="small"
                fullWidth
                multiline
                minRows={isList ? 3 : 1}
                autoFocus
                value={text}
                onChange={(event) => setText(event.target.value.slice(0, 4000))}
                onKeyDown={(event) => {
                  if (event.key === "Escape") {
                    event.preventDefault();
                    setEditing(false);
                  }
                }}
                helperText={isList ? "One item per line." : undefined}
                slotProps={{ htmlInput: { "aria-label": entry.label } }}
              />
              <Box sx={{ display: "flex", gap: 1 }}>
                <PillButton size="small" startIcon={<CheckRoundedIcon />} onClick={commit}>Done</PillButton>
                <PillButton size="small" variant="text" onClick={() => setEditing(false)} sx={{ color: color.muted }}>Cancel</PillButton>
              </Box>
            </Box>
          ) : isList ? (
            list.length ? (
              <Box component="ul" sx={{ m: 0, pl: 2.25, display: "grid", gap: 0.5 }}>
                {list.map((item, i) => (
                  <Typography component="li" key={i} sx={{ ...typography.body, color: color.text, overflowWrap: "anywhere" }}>
                    <ValueText text={item} />
                  </Typography>
                ))}
              </Box>
            ) : (
              <Typography sx={{ ...typography.caption, color: color.muted }}>Empty</Typography>
            )
          ) : value ? (
            <Typography sx={{ ...typography.body, color: color.text, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              <ValueText text={value} />
            </Typography>
          ) : (
            <Typography sx={{ ...typography.caption, color: color.muted }}>Empty</Typography>
          )}
        </Box>
        {canEdit && !editing ? (
          <IconButton size="small" aria-label={`Edit ${entry.label}`} onClick={start} sx={{ mt: -0.5 }}>
            <EditOutlinedIcon fontSize="small" />
          </IconButton>
        ) : null}
      </Box>
    </Box>
  );
}

/** A value that is just a colour shows its swatch. */
function ValueText({ text }: { text: string }) {
  const hex = HEX_ANY.test(text.trim());
  if (!hex) return <>{text}</>;
  return (
    <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.75 }}>
      <Box component="span" aria-hidden sx={{ width: 14, height: 14, borderRadius: radii.xs, bgcolor: swatch(text), border: `1px solid ${color.hairlineHover}` }} />
      <Box component="span" sx={{ fontFamily: font.family.mono }}>{text.trim().toUpperCase()}</Box>
    </Box>
  );
}

/* ── Foundations ────────────────────────────────────────────────────────────────────────────── */

function Foundation({ title, source, description, children }: { title: string; source?: BrandSource; description?: string; children: ReactNode }) {
  return (
    <Box component="section" aria-label={title} sx={{ display: "grid", gap: 1.25, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        <Typography component="h4" sx={{ ...typography.subheading, color: color.text }}>{title}</Typography>
        {source ? <SourceBadge source={source} /> : null}
      </Box>
      {description ? <Typography sx={{ ...typography.caption, color: color.muted, mt: -0.75 }}>{description}</Typography> : null}
      {children}
    </Box>
  );
}

function Hex({ value }: { value: string }) {
  return <Typography component="span" sx={{ fontFamily: font.family.mono, fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{(value || "").toUpperCase()}</Typography>;
}

export function FoundationsView({ foundations }: { foundations: BrandFoundations | undefined }) {
  if (!foundations) return <Typography sx={{ ...typography.caption, color: color.muted }}>No foundations yet. Regenerate them to fill them in.</Typography>;
  const f = foundations;
  const src = (key: string) => f.source?.[key];
  const palettes = Object.entries(f.palettes || {});
  const light = f.semantic?.light || {};
  const dark = f.semantic?.dark || {};
  const categorical = f.dataviz?.categorical || [];
  const sequential = f.dataviz?.sequential || [];
  const contrast = Array.isArray(f.contrast) ? f.contrast : [];
  const typeScale = Array.isArray(f.type_scale) ? f.type_scale : [];
  const spaceScale = Array.isArray(f.space) ? f.space : [];
  const radiusScale = Array.isArray(f.radius) ? f.radius : [];
  const elevation = Array.isArray(f.elevation) ? f.elevation : [];
  const durations = f.motion?.durations || [];
  const easings = f.motion?.easings || [];
  const principles = f.motion?.principles || [];

  return (
    <Box sx={{ display: "grid", gap: 3.5, minWidth: 0 }}>
      {palettes.length ? (
        <Foundation title="Colour palettes" source={src("palettes")} description="Each brand colour from lightest (50) to darkest (900).">
          <Box sx={{ display: "grid", gap: 2 }}>
            {palettes.map(([name, steps]) => (
              <PaletteRow key={name} name={name} steps={steps || {}} />
            ))}
          </Box>
        </Foundation>
      ) : null}

      {Object.keys(light).length || Object.keys(dark).length ? (
        <Foundation title="Colour roles" source={src("semantic")} description="What each colour is for, in the light and the dark theme.">
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "minmax(0, 1fr)", "@container brandbook (min-width: 560px)": { gridTemplateColumns: "repeat(2, minmax(0, 1fr))" } }}>
            <RoleList title="Light theme" roles={light} />
            <RoleList title="Dark theme" roles={dark} />
          </Box>
        </Foundation>
      ) : null}

      {categorical.length || sequential.length ? (
        <Foundation title="Chart colours" source={src("dataviz")} description="Categorical colours tell series apart; the sequential ramp shows amounts from low to high.">
          {categorical.length ? (
            <Box sx={{ display: "grid", gap: 0.75 }}>
              <Typography sx={{ ...typography.label, color: color.muted }}>Categorical</Typography>
              <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1.25 }}>
                {categorical.map((hex, i) => (
                  <Box key={`${hex}-${i}`} sx={{ display: "grid", gap: 0.5, justifyItems: "start" }}>
                    <Box aria-hidden sx={{ width: 40, height: 40, borderRadius: radii.round, bgcolor: swatch(hex), border: `1px solid ${color.hairline}` }} />
                    <Typography sx={{ fontSize: font.size.micro, color: color.muted }}>{i + 1}</Typography>
                    <Hex value={hex} />
                  </Box>
                ))}
              </Box>
            </Box>
          ) : null}
          {sequential.length ? (
            <Box sx={{ display: "grid", gap: 0.75 }}>
              <Typography sx={{ ...typography.label, color: color.muted }}>Sequential</Typography>
              <Box role="img" aria-label={`Sequential ramp: ${sequential.join(", ")}`} sx={{ display: "flex", borderRadius: radii.sm, overflow: "hidden", border: `1px solid ${color.hairline}` }}>
                {sequential.map((hex, i) => <Box key={`${hex}-${i}`} title={hex} sx={{ flex: 1, height: 28, bgcolor: swatch(hex) }} />)}
              </Box>
              <Box sx={{ display: "flex", justifyContent: "space-between", gap: 1 }}>
                <Hex value={sequential[0]} />
                <Hex value={sequential[sequential.length - 1]} />
              </Box>
            </Box>
          ) : null}
        </Foundation>
      ) : null}

      {contrast.length ? (
        <Foundation title="Contrast" source={src("contrast") || "computed"} description="Text needs 4.5:1 against its background (3:1 for large text).">
          <ContrastTable rows={contrast} light={light} dark={dark} />
        </Foundation>
      ) : null}

      {typeScale.length ? (
        <Foundation title="Type scale" source={src("type_scale")} description="Each text style at its real size, scaled down to fit when the page is narrow. The values are the real ones.">
          <TypeScale rows={typeScale} />
        </Foundation>
      ) : null}

      {spaceScale.length ? (
        <Foundation title="Spacing" source={src("space")}>
          <Box sx={{ display: "grid", gap: 0.75 }}>
            {spaceScale.map((step, i) => (
              <Box key={`${step.name}-${i}`} sx={{ display: "grid", gridTemplateColumns: "minmax(64px, 120px) 56px minmax(0, 1fr)", gap: 1.5, alignItems: "center" }}>
                <Typography sx={{ ...typography.label, color: color.text, overflowWrap: "anywhere" }}>{step.name}</Typography>
                <Typography sx={{ ...typography.caption, color: color.muted, fontVariantNumeric: "tabular-nums", textAlign: "right" }}>{num(step.px)} px</Typography>
                <Box sx={{ minWidth: 0 }}>
                  <Box aria-hidden sx={{ width: `${Math.max(1, num(step.px))}px`, maxWidth: "100%", height: 12, borderRadius: radii.xs, bgcolor: color.brand }} />
                </Box>
              </Box>
            ))}
          </Box>
        </Foundation>
      ) : null}

      {radiusScale.length ? (
        <Foundation title="Corner radius" source={src("radius")}>
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 2 }}>
            {radiusScale.map((step, i) => (
              <Box key={`${step.name}-${i}`} sx={{ display: "grid", gap: 0.5, justifyItems: "center", width: 80 }}>
                <Box aria-hidden sx={{ width: 64, height: 64, borderRadius: `${Math.min(32, Math.max(0, num(step.px)))}px`, border: `1.5px solid ${color.text}`, bgcolor: color.nav }} />
                <Typography sx={{ ...typography.label, color: color.text, textAlign: "center", overflowWrap: "anywhere" }}>{step.name}</Typography>
                <Typography sx={{ ...typography.caption, color: color.muted }}>{num(step.px)} px</Typography>
              </Box>
            ))}
          </Box>
        </Foundation>
      ) : null}

      {elevation.length ? (
        <Foundation title="Elevation" source={src("elevation")} description="Shadows for raised surfaces, lowest first.">
          <Box sx={{ display: "grid", gap: 2.5, gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", p: 1 }}>
            {elevation.map((level, i) => (
              <Box key={`${level.name}-${i}`} sx={{ display: "grid", gap: 0.5, alignContent: "start", minWidth: 0, p: 1.5, minHeight: 88, borderRadius: radii.lg, bgcolor: color.raised, border: `1px solid ${color.hairline}`, boxShadow: safeShadow(level.shadow) }}>
                <Typography sx={{ ...typography.label, color: color.text }}>{level.name}</Typography>
                <Typography sx={{ fontFamily: font.family.mono, fontSize: font.size.micro, color: color.muted, overflowWrap: "anywhere" }}>{level.shadow}</Typography>
              </Box>
            ))}
          </Box>
        </Foundation>
      ) : null}

      {durations.length || easings.length || principles.length ? (
        <Foundation title="Motion" source={src("motion")}>
          <MotionView durations={durations} easings={easings} principles={principles} />
        </Foundation>
      ) : null}
    </Box>
  );
}

function PaletteRow({ name, steps }: { name: string; steps: Record<string, string> }) {
  const sorted = Object.entries(steps).sort(([a], [b]) => Number(a) - Number(b));
  return (
    <Box sx={{ display: "grid", gap: 0.75, minWidth: 0 }}>
      <Typography sx={{ ...typography.label, color: color.text, textTransform: "capitalize" }}>{name}</Typography>
      <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: "repeat(auto-fill, minmax(60px, 1fr))" }}>
        {sorted.map(([step, hex]) => (
          <Box key={step} sx={{ display: "grid", gap: 0.5, minWidth: 0 }}>
            <Box title={`${name} ${step} ${hex}`} sx={{ position: "relative", height: 48, borderRadius: radii.md, bgcolor: swatch(hex), border: `1px solid ${color.hairline}` }}>
              <Box component="span" sx={{ position: "absolute", left: 4, bottom: 4, px: 0.5, borderRadius: radii.xs, bgcolor: color.raised, color: color.text, fontSize: font.size.micro, fontWeight: font.weight.semibold, lineHeight: 1.5, fontVariantNumeric: "tabular-nums" }}>
                {step}
              </Box>
            </Box>
            <Hex value={hex} />
          </Box>
        ))}
      </Box>
    </Box>
  );
}

function RoleList({ title, roles }: { title: string; roles: Record<string, string> }) {
  const rows = Object.entries(roles);
  return (
    <Box sx={{ display: "grid", alignContent: "start", gap: 0, minWidth: 0, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, overflow: "hidden" }}>
      <Typography component="h5" sx={{ ...typography.overline, color: color.muted, px: 1.5, py: 1, bgcolor: color.nav, borderBottom: `1px solid ${color.hairline}` }}>{title}</Typography>
      {rows.length ? (
        rows.map(([role, hex], i) => (
          <Box key={role} sx={{ display: "grid", gridTemplateColumns: "24px minmax(0, 1fr) auto", gap: 1.25, alignItems: "center", px: 1.5, py: 0.75, borderBottom: i === rows.length - 1 ? 0 : `1px solid ${color.hairline}` }}>
            <Box aria-hidden sx={{ width: 24, height: 24, borderRadius: radii.sm, bgcolor: swatch(hex), border: `1px solid ${color.hairlineHover}` }} />
            <Typography sx={{ ...typography.caption, color: color.text, overflowWrap: "anywhere" }}>{role}</Typography>
            <Hex value={hex} />
          </Box>
        ))
      ) : (
        <Typography sx={{ ...typography.caption, color: color.muted, px: 1.5, py: 1 }}>Not set</Typography>
      )}
    </Box>
  );
}

function ContrastTable({ rows, light, dark }: { rows: BrandFoundations["contrast"]; light: Record<string, string>; dark: Record<string, string> }) {
  const resolve = (role: string) => (HEX_ANY.test((role || "").trim()) ? role : light[role] || dark[role] || "");
  const cell = { px: 1.5, py: 1, borderBottom: `1px solid ${color.hairline}`, textAlign: "left" as const, verticalAlign: "middle" as const };
  return (
    // The table scrolls inside its own frame on a narrow screen, never the page.
    <Box sx={{ overflowX: "auto", borderRadius: radii.lg, border: `1px solid ${color.hairline}`, maxWidth: "100%" }}>
      <Box component="table" sx={{ width: "100%", minWidth: 480, borderCollapse: "collapse", "& tr:last-of-type td": { borderBottom: 0 } }}>
        <Box component="thead" sx={{ bgcolor: color.nav }}>
          <Box component="tr">
            {["Sample", "Text", "On", "Ratio", "Result"].map((head) => (
              <Box component="th" key={head} scope="col" sx={{ ...cell, ...typography.overline, color: color.muted }}>{head}</Box>
            ))}
          </Box>
        </Box>
        <Box component="tbody">
          {rows.map((row, i) => {
            const fg = resolve(row.fg);
            const bg = resolve(row.bg);
            return (
              <Box component="tr" key={`${row.fg}-${row.bg}-${i}`}>
                <Box component="td" sx={cell}>
                  <Box aria-hidden sx={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 44, height: 28, borderRadius: radii.sm, bgcolor: swatch(bg), color: swatch(fg), border: `1px solid ${color.hairline}`, fontWeight: font.weight.semibold, fontSize: font.size.body }}>
                    Aa
                  </Box>
                </Box>
                <Box component="td" sx={{ ...cell, ...typography.caption, color: color.text }}>{row.fg}</Box>
                <Box component="td" sx={{ ...cell, ...typography.caption, color: color.text }}>{row.bg}</Box>
                <Box component="td" sx={{ ...cell, ...typography.caption, color: color.text, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}>{num(row.ratio).toFixed(2)}:1</Box>
                <Box component="td" sx={cell}>
                  <StatusChip label={row.pass ? "Pass" : "Fail"} tone={row.pass ? "success" : "danger"} />
                </Box>
              </Box>
            );
          })}
        </Box>
      </Box>
    </Box>
  );
}

/** The width the specimens are designed for; narrower frames scale every specimen by the same factor. */
const SPECIMEN_WIDTH = 720;

function specimenText(role: string) {
  const r = role.toLowerCase();
  if (/display|hero|headline|h1|title/.test(r)) return "Launch day, made simple";
  if (/h\d|heading|subhead/.test(r)) return "Every release, explained clearly";
  if (/caption|label|micro|overline|small|eyebrow/.test(r)) return "Updated 3 March · Release notes";
  return "Your team ships every week. Tell customers what changed and why it matters, in words they use.";
}

function TypeScale({ rows }: { rows: BrandFoundations["type_scale"] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setScale(Math.min(1, entry.contentRect.width / SPECIMEN_WIDTH)));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return (
    <Box ref={frame} sx={{ display: "grid", gap: 0, minWidth: 0, borderRadius: radii.lg, border: `1px solid ${color.hairline}`, overflow: "hidden" }}>
      {rows.map((row, i) => {
        const size = Math.max(1, num(row.size, 16));
        const lh = num(row.line_height, 1.3);
        const px = lh > 4;
        const tracking = num(row.tracking);
        const weight = Math.min(1000, Math.max(100, num(row.weight, 400)));
        return (
          <Box key={`${row.role}-${i}`} sx={{ display: "grid", gap: 0.75, px: 2, py: 1.5, borderBottom: i === rows.length - 1 ? 0 : `1px solid ${color.hairline}`, minWidth: 0 }}>
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "baseline" }}>
              <Typography sx={{ ...typography.label, color: color.text }}>{row.role}</Typography>
              <Typography sx={{ ...typography.caption, color: color.muted, fontVariantNumeric: "tabular-nums", overflowWrap: "anywhere" }}>
                {size} px / {px ? `${lh} px` : lh} · {weight} · {tracking ? `${tracking > 0 ? "+" : ""}${tracking}em` : "0 tracking"} · {safeFont(row.font).split(",")[0].replace(/["']/g, "")}
              </Typography>
            </Box>
            <Typography
              sx={{
                fontFamily: safeFont(row.font),
                fontSize: `${(size * scale).toFixed(2)}px`,
                lineHeight: px ? `${(lh * scale).toFixed(2)}px` : lh,
                fontWeight: weight,
                letterSpacing: `${tracking}em`,
                color: color.text,
                overflowWrap: "anywhere",
              }}
            >
              {specimenText(row.role)}
            </Typography>
          </Box>
        );
      })}
    </Box>
  );
}

const glide = keyframes`from { left: 0; } to { left: calc(100% - 12px); }`;

function MotionView({ durations, easings, principles }: { durations: { name: string; ms: number }[]; easings: { name: string; curve: string }[]; principles: string[] }) {
  const longest = Math.max(1, ...durations.map((d) => num(d.ms)));
  return (
    <Box sx={{ display: "grid", gap: 2, minWidth: 0 }}>
      {durations.length ? (
        <Box sx={{ display: "grid", gap: 0.75 }}>
          <Typography sx={{ ...typography.label, color: color.muted }}>Durations</Typography>
          {durations.map((d, i) => (
            <Box key={`${d.name}-${i}`} sx={{ display: "grid", gridTemplateColumns: "minmax(64px, 120px) 64px minmax(0, 1fr)", gap: 1.5, alignItems: "center" }}>
              <Typography sx={{ ...typography.label, color: color.text, overflowWrap: "anywhere" }}>{d.name}</Typography>
              <Typography sx={{ ...typography.caption, color: color.muted, fontVariantNumeric: "tabular-nums", textAlign: "right" }}>{num(d.ms)} ms</Typography>
              <Box aria-hidden sx={{ height: 8, borderRadius: radii.pill, bgcolor: color.hoverFill, overflow: "hidden" }}>
                <Box sx={{ width: `${(num(d.ms) / longest) * 100}%`, height: "100%", bgcolor: color.text }} />
              </Box>
            </Box>
          ))}
        </Box>
      ) : null}
      {easings.length ? (
        <Box sx={{ display: "grid", gap: 1 }}>
          <Typography sx={{ ...typography.label, color: color.muted }}>Easing</Typography>
          {easings.map((e, i) => (
            <Box key={`${e.name}-${i}`} sx={{ display: "grid", gap: 0.5, minWidth: 0 }}>
              <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "baseline" }}>
                <Typography sx={{ ...typography.label, color: color.text }}>{e.name}</Typography>
                <Typography sx={{ fontFamily: font.family.mono, fontSize: font.size.label, color: color.muted, overflowWrap: "anywhere" }}>{e.curve}</Typography>
              </Box>
              <Box aria-hidden sx={{ position: "relative", height: 12, borderRadius: radii.pill, bgcolor: color.hoverFill }}>
                <Box
                  sx={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: 12,
                    height: 12,
                    borderRadius: radii.round,
                    bgcolor: color.brand,
                    animation: `${glide} 1.6s ${safeCurve(e.curve)} infinite alternate`,
                    "@media (prefers-reduced-motion: reduce)": { animation: "none" },
                  }}
                />
              </Box>
            </Box>
          ))}
        </Box>
      ) : null}
      {principles.length ? (
        <Box sx={{ display: "grid", gap: 0.5 }}>
          <Typography sx={{ ...typography.label, color: color.muted }}>Principles</Typography>
          <Box component="ul" sx={{ m: 0, pl: 2.25, display: "grid", gap: 0.5 }}>
            {principles.map((p, i) => <Typography component="li" key={i} sx={{ ...typography.body, color: color.text }}>{p}</Typography>)}
          </Box>
        </Box>
      ) : null}
    </Box>
  );
}

/* ── Regenerate ─────────────────────────────────────────────────────────────────────────────── */

const MAX_INSTRUCTIONS = 1000;

function RegenerateDialog({
  target,
  book,
  system,
  onClose,
  onDone,
}: {
  target: BookTab | null;
  book: BrandBook;
  system: DesignSystem;
  onClose: () => void;
  onDone: (result: { section?: BrandSection; foundations?: BrandFoundations }) => void;
}) {
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!target) return;
    setInstructions("");
    setError("");
  }, [target]);
  useEffect(() => () => abort.current?.abort(), []);

  function close() {
    abort.current?.abort();
    onClose();
  }

  async function run() {
    if (!target || busy) return;
    setError("");
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true);
    try {
      const result = await designSystemApi.regenerate({ section: target.id as BrandSectionId, instructions: instructions.trim(), brand_book: book, system }, controller.signal);
      const ok = target.id === "foundations" ? Boolean(result.foundations && typeof result.foundations === "object") : Boolean(result.section && Array.isArray(result.section.groups));
      if (!ok) throw new Error("The new version came back incomplete. Please retry.");
      onDone(target.id === "foundations" ? { foundations: result.foundations } : { section: { ...result.section!, id: target.id } });
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (abort.current === controller) abort.current = null;
      setBusy(false);
    }
  }

  return (
    <AppDialog
      open={Boolean(target)}
      onClose={close}
      title={`Regenerate ${target?.title || "section"}`}
      titleId="brand-book-regenerate-title"
      actions={
        <>
          <PillButton size="small" variant="text" onClick={close} sx={{ color: color.muted }}>Cancel</PillButton>
          <PillButton size="small" startIcon={<AutorenewRoundedIcon />} disabled={busy} onClick={() => void run()}>
            {busy ? "Regenerating…" : "Regenerate"}
          </PillButton>
        </>
      }
    >
      <Box sx={{ display: "grid", gap: 1.5, pt: 0.5 }}>
        <Typography sx={{ ...typography.caption, color: color.muted }}>
          AI writes a new version of this section from the rest of the brand book. It replaces the section here as a draft;
          nothing is saved until you click Save. Edits you made in this section are replaced too.
        </Typography>
        <TextField
          label="Instructions"
          multiline
          minRows={3}
          disabled={busy}
          placeholder="Optional. For example: warmer neutrals, a calmer motion style, add a pricing table pattern"
          value={instructions}
          onChange={(event) => setInstructions(event.target.value.slice(0, MAX_INSTRUCTIONS))}
          helperText={`${instructions.length} / ${MAX_INSTRUCTIONS}`}
          slotProps={{ htmlInput: { maxLength: MAX_INSTRUCTIONS } }}
        />
        {busy ? (
          <Box role="status" aria-live="polite" sx={{ display: "grid", gap: 0.75 }}>
            <Typography sx={{ ...typography.caption, color: color.text }}>Writing the new version… this can take a minute.</Typography>
            <LinearProgress aria-label="Regenerating the section" />
          </Box>
        ) : null}
        {error ? <Banner severity="error">{error}</Banner> : null}
      </Box>
    </AppDialog>
  );
}
