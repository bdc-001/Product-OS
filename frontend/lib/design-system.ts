import { apiFetch, httpJson } from "@/lib/http";

/**
 * Settings → Content design: the marketing collaterals' design system (one-pagers, articles, release-note PDFs,
 * carousels, launch films). Backend: backend/app/api/routers/design_system.py, services/collateral_design.py.
 * It never styles the Loop app itself.
 */

export const COLOR_FIELDS = ["primary", "deep", "accent", "ink", "muted", "surface", "background", "success", "warning", "danger"] as const;
export type ColorField = (typeof COLOR_FIELDS)[number];

export type DesignEffects = { gradients: boolean; shadows: "none" | "dialogs" | "soft" | "rich"; label_case: "upper" | "sentence"; accent: "any" | "brand-only"; dark_ground?: string };
export const DEFAULT_EFFECTS: DesignEffects = { gradients: true, shadows: "soft", label_case: "upper", accent: "any", dark_ground: "" };

export type DesignSystem = {
  name: string;
  /** secondary (AC-4629) is optional: empty = derived from primary and accent. */
  colors: Record<ColorField, string> & { secondary?: string };
  /** display_family / body_family: the guide's own typeface names, tried first where installed; display_tracking in em.
   *  base_size (px) and scale (ratio): the size scale (AC-4629). A font id is built-in or the workspace's own (`ws-…`). */
  typography: { display: string; body: string; heading_weight: number; display_tracking?: number; display_family?: string; body_family?: string; base_size?: number; scale?: number };
  /** Card corner radius at slide scale; A4 documents use about half. density, button and card styles (AC-4629). */
  shape: { radius: number; density?: Density; button?: ButtonStyle; card?: CardStyle };
  /** keywords: the brand language, the ideas content should evoke. */
  voice: { tone: string; do: string[]; dont: string[]; keywords?: string[] };
  /** What the brand allows on screen; every renderer (documents, films) follows it. Missing = everything allowed. */
  effects?: DesignEffects;
  notes: string;
  /** Exact CSS token values that win over the derived ones (a hand-tuned palette). Sent back as received. */
  overrides: Record<string, string>;
};

/** Where the design system in use came from. */
export type DesignSource = "loop-default" | "ai" | "custom";

export type Density = "compact" | "regular" | "comfortable";
export type ButtonStyle = "pill" | "rounded" | "square";
export type CardStyle = "outline" | "shadow" | "filled";

/** own: the workspace's font (uploaded or from Google Fonts). */
export type DesignFont = { id: string; label: string; embedded: boolean; own?: boolean; source?: "upload" | "google"; weights?: string[] };
export type DesignVersion = { version: number; source: string; file_name: string; created_by: string; created_at: string | null; default: boolean };
export type PreviewKind = "onepager" | "post" | "slide";

export type DesignSystemView = {
  system: DesignSystem;
  source: DesignSource;
  file_name: string;
  updated_at: string;
  updated_by: string;
  /** What Reset returns to: Loop's default design system. */
  default: DesignSystem;
  loop_default: DesignSystem;
  /** The derived primary scale of the saved system, "50" … "900". */
  scale: Record<string, string>;
  fonts: DesignFont[];
  color_help: Partial<Record<ColorField | "secondary", string>>;
  /** Contrast warnings for the saved system. */
  warnings: string[];
  applies_to: string[];
  can_edit: boolean;
  /** AC-4629: the current version (0 = Loop's default, never saved) and the editor's choices. */
  version?: number;
  scale_ratios?: { value: number; label: string }[];
  densities?: Density[];
  button_styles?: ButtonStyle[];
  card_styles?: CardStyle[];
  /** The saved system's type scale: xs … 4xl in px. */
  type_scale?: Record<string, string>;
  /** The full brand book (brand, foundations, components, patterns), or null before one is created. */
  brand_book?: BrandBook | null;
  brand_book_meta?: BrandBookMeta | null;
};

/* ── Brand book ─────────────────────────────────────────────────────────────────────────────── */

/** guide: stated by the inputs; inferred: suggested by AI; computed: calculated (shades, contrast); edited: changed by a person. */
export type BrandSource = "guide" | "inferred" | "computed" | "edited";

export type BrandEntry = { label: string; value: string | string[]; source: BrandSource };
export type BrandGroup = { id: string; title: string; entries: BrandEntry[] };
/** id: "brand" | "components" | "patterns" (any other id is shown as its own tab). */
export type BrandSection = { id: string; title: string; groups: BrandGroup[] };

export type BrandFoundations = {
  /** e.g. primary, accent, neutral → "50" … "900" → hex. */
  palettes: Record<string, Record<string, string>>;
  semantic: { light: Record<string, string>; dark: Record<string, string> };
  dataviz: { categorical: string[]; sequential: string[] };
  /** fg / bg are role names from `semantic`. */
  contrast: { fg: string; bg: string; ratio: number; pass: boolean }[];
  /** font: a CSS family; size in px; tracking in em; line_height a ratio (or px when above 4). */
  type_scale: { role: string; font: string; size: number; line_height: number; weight: number; tracking: number }[];
  space: { name: string; px: number }[];
  radius: { name: string; px: number }[];
  /** shadow: a CSS box-shadow. */
  elevation: { name: string; shadow: string }[];
  motion: { durations: { name: string; ms: number }[]; easings: { name: string; curve: string }[]; principles: string[] };
  /** Where each foundation key came from. */
  source: Partial<Record<string, Exclude<BrandSource, "edited">>>;
};

export type BrandBook = { version: number; sections: BrandSection[]; foundations: BrandFoundations };

export type BrandInputKind = "pdf" | "image" | "url" | "notes";
export type BrandInput = { kind: BrandInputKind; name: string };
export type BrandBookMeta = { generated_at: string; inputs: BrandInput[] };

/** The sections Regenerate accepts. */
export type BrandSectionId = "brand" | "foundations" | "components" | "patterns";

/** Create with AI's result: a draft of the compact system and the full brand book. Not saved. */
export type DesignDraft = {
  system: DesignSystem;
  brand_book: BrandBook | null;
  inputs: BrandInput[];
  fonts_named: string[];
  colors_found: string[];
  file_name: string;
};

export type DesignSources = { files: File[]; url: string; notes: string };

export type ExportFormat = "markdown" | "json" | "css";

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });
const live: RequestInit = { cache: "no-store" };

export const designSystemApi = {
  get: () => httpJson<DesignSystemView>("/api/design-system", live),
  /** `brandBook` undefined: the saved brand book is left as is; null clears it. */
  save: (system: DesignSystem, source: "ai" | "custom", fileName = "", brandBook?: BrandBook | null) =>
    httpJson<DesignSystemView>("/api/design-system", {
      method: "PUT",
      ...json({ system, source, file_name: fileName, ...(brandBook === undefined ? {} : { brand_book: brandBook }) }),
    }),
  reset: () => httpJson<DesignSystemView>("/api/design-system/reset", { method: "POST" }),
  /**
   * Create with AI: a full design system and brand book from any mix of a brand guide PDF, images, a website and notes.
   * Not saved. Takes one to three minutes.
   */
  importSources: ({ files, url, notes }: DesignSources, signal?: AbortSignal) => {
    const body = new FormData();
    for (const file of files) body.append("files", file);
    if (url.trim()) body.append("url", url.trim());
    if (notes.trim()) body.append("notes", notes.trim());
    return httpJson<DesignDraft>("/api/design-system/import", { method: "POST", body, signal });
  },
  /** A new version of one brand book section, from the current (draft or saved) book. Not saved. */
  regenerate: (body: { section: BrandSectionId; instructions: string; brand_book: BrandBook; system: DesignSystem }, signal?: AbortSignal) =>
    httpJson<{ section?: BrandSection; foundations?: BrandFoundations }>("/api/design-system/brand-book/regenerate", { method: "POST", ...json(body), signal }),
  /** A sample one-pager (794×1123), social post (1080×1350) or slide (1600×900) in the given draft, or the saved system. */
  // Straight through apiFetch: a preview changes nothing, so it must not clear the shared GET cache on every edit.
  preview: async (system?: DesignSystem, signal?: AbortSignal, kind: PreviewKind = "onepager"): Promise<{ html: string; width: number; height: number }> => {
    const response = await apiFetch("/api/design-system/preview", { method: "POST", headers: { "Content-Type": "application/json" }, ...json(system ? { system, kind } : { kind }), signal });
    const text = await response.text();
    let data: { html?: string; detail?: unknown; width?: number; height?: number } = {};
    try {
      data = JSON.parse(text);
    } catch {
      /* not JSON: handled below */
    }
    if (!response.ok || typeof data.html !== "string") {
      throw new Error(typeof data.detail === "string" ? data.detail : "The preview could not be made. Please retry.");
    }
    return { html: data.html, width: data.width || 794, height: data.height || 1123 };
  },
  /** AC-4629: numbered versions; restoring saves an earlier one again as a new version. */
  versions: () => httpJson<{ current: number; versions: DesignVersion[] }>("/api/design-system/versions", live),
  restore: (version: number) => httpJson<DesignSystemView>(`/api/design-system/versions/${version}/restore`, { method: "POST" }),
  /** AC-4629: the workspace's own fonts. */
  fonts: () => httpJson<{ fonts: DesignFont[]; max: number; max_bytes: number }>("/api/design-system/fonts", live),
  uploadFont: (file: File, family: string, weight: string, style: string) => {
    const body = new FormData();
    body.append("file", file);
    body.append("family", family);
    body.append("weight", weight);
    body.append("style", style);
    return httpJson<{ fonts: DesignFont[]; added: string }>("/api/design-system/fonts/upload", { method: "POST", body });
  },
  addGoogleFont: (family: string) => httpJson<{ fonts: DesignFont[]; added: string }>("/api/design-system/fonts/google", { method: "POST", ...json({ family }) }),
  removeFont: (id: string) => httpJson<{ fonts: DesignFont[] }>(`/api/design-system/fonts/${encodeURIComponent(id)}`, { method: "DELETE" }),
  /** Downloads of the saved design system: markdown is a .zip (brand book + tokens). */
  exportHref: (format: ExportFormat) => `/api/design-system/export?format=${format}`,
  /** AC-4640: the workspace's example pages (optional images the AI follows for the craft of documents). */
  references: () => httpJson<BrandReferences>("/api/design-system/references", live),
  addReference: (kind: ReferenceKind, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return httpJson<BrandReferences>(`/api/design-system/references/${kind}`, { method: "POST", body });
  },
  removeReference: (id: number) => httpJson<BrandReferences>(`/api/design-system/references/${id}`, { method: "DELETE" }),
  referenceHref: (id: number) => `/api/design-system/references/file/${id}`,
  /** The workspace's own design guides (empty text = Loop's built-in again). */
  guides: () => httpJson<{ files: BrandGuide[] }>("/api/design-system/guides", live),
  saveGuide: (name: string, text: string) => httpJson<{ files: BrandGuide[] }>(`/api/design-system/guides/${encodeURIComponent(name)}`, { method: "PUT", ...json({ text }) }),
};

export type ReferenceKind = "reference-brief" | "template-cover" | "template-page";
export type BrandReference = { id: number; kind: ReferenceKind; name: string; size: number; mime: string; uploaded_at: string | null };
export type BrandReferences = { max: number; max_bytes: number } & Record<ReferenceKind, BrandReference[]>;
export type BrandGuide = { name: string; label: string; custom: boolean; text: string };

export const MAX_GUIDE_BYTES = 25 * 1024 * 1024;
/** Per image (an assumption on the client; the server has the final say). */
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
/** Files per Create with AI, the PDF included. */
export const MAX_SOURCE_FILES = 8;
export const MAX_SOURCE_NOTES = 2000;

const HEX6 = /^#[0-9a-fA-F]{6}$/;

/** `#RRGGBB` only (what the API stores). */
export function isHex(value: string): boolean {
  return HEX6.test(value.trim());
}

/** Tidy a typed colour on blur: `abc` / `#abc` → `#AABBCC`, `3366cc` → `#3366CC`; anything else is left as typed. */
export function normalizeHex(value: string): string {
  const raw = value.trim().replace(/^#/, "");
  if (/^[0-9a-fA-F]{3}$/.test(raw)) return `#${raw.split("").map((ch) => ch + ch).join("")}`.toUpperCase();
  if (/^[0-9a-fA-F]{6}$/.test(raw)) return `#${raw}`.toUpperCase();
  return value;
}

/** JSON with sorted keys: Postgres JSONB does not keep key order, so compare values, not text. */
export function stableJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${stableJson(record[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

export function sameJson(a: unknown, b: unknown): boolean {
  return stableJson(a) === stableJson(b);
}
