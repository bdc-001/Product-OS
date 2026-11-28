/**
 * Loop design tokens: the single source of truth for colour, type, space, shape, depth and motion.
 * Guidelines live in docs/design-system/ (start with README.md).
 *
 * Colour: components read `color` and `accent`, which resolve through CSS variables, so one value
 * follows the active light or dark scheme. The MUI theme (which must parse colours) reads the raw
 * palettes. Never write a hex value in a component: add a semantic token here instead.
 */

/* ── Colour ─────────────────────────────────────────────────────────────────────────────────── */

export const lightPalette = {
  // Surfaces
  page: "#ffffff",
  raised: "#ffffff",
  nav: "#f7f5f2",
  wash: "rgba(27, 26, 31, 0.06)",
  hoverFill: "#f3f1ed",
  selFill: "rgba(27, 26, 31, 0.05)",
  overlay: "rgba(19, 18, 22, 0.44)",
  // Text
  text: "#1b1a1f",
  muted: "#67625b",
  subtle: "#8e8981",
  // Lines
  hairline: "#e6e2db",
  hairlineHover: "#d2ccc3",
  control: "#948f87",
  // Ink: primary actions and checked controls
  ink: "#1b1a1f",
  inkHover: "#000000",
  onInk: "#ffffff",
  // Ember: the brand signature (marks, focus, live and active indicators; never body text)
  brand: "#f05a28",
  brandHover: "#d9481a",
  brandText: "#c2410c",
  brandFill: "#fdeee7",
  brandLine: "#f6c7b3",
  focus: "#f05a28",
  // Status
  success: "#1e7a4c",
  successFill: "#e9f5ee",
  successLine: "#bfe0cc",
  warning: "#8f5600",
  warningFill: "#fff4df",
  warningLine: "#f0d49b",
  danger: "#c4352b",
  dangerFill: "#fdeeec",
  dangerLine: "#f2c2bc",
  info: "#2f5bd0",
  infoFill: "#edf1fc",
  infoLine: "#c7d3f5",
  // Depth
  shadow: "0 1px 2px rgba(27, 26, 31, 0.04)",
  shadowHover: "0 2px 6px rgba(27, 26, 31, 0.06), 0 8px 24px rgba(27, 26, 31, 0.06)",
  shadowRaised: "0 4px 12px rgba(27, 26, 31, 0.08), 0 16px 40px rgba(27, 26, 31, 0.10)",
  focusRing: "0 0 0 3px rgba(240, 90, 40, 0.22)",
  // Module accents (navigation dots, pipeline icons, run progress)
  accentSystem: "#5c6470",
  accentSystemFill: "#f0f1f3",
  accentProduct: "#4c5bd4",
  accentProductFill: "#eef0fc",
  accentMarketing: "#e0501f",
  accentMarketingFill: "#fdeee7",
  accentKnowledge: "#0f7f74",
  accentKnowledgeFill: "#e6f4f2",
  accentSales: "#6d4bc4",
  accentSalesFill: "#f2eefb",
} as const;

export type PaletteKey = keyof typeof lightPalette;

export const darkPalette: Record<PaletteKey, string> = {
  page: "#131216",
  raised: "#1b1a1f",
  nav: "#0f0e12",
  wash: "rgba(255, 255, 255, 0.07)",
  hoverFill: "#222127",
  selFill: "rgba(255, 255, 255, 0.06)",
  overlay: "rgba(0, 0, 0, 0.6)",
  text: "#f2f0ec",
  muted: "#a6a19a",
  subtle: "#7d7871",
  hairline: "#2c2b31",
  hairlineHover: "#3c3b42",
  control: "#6e6a75",
  ink: "#f2f0ec",
  inkHover: "#ffffff",
  onInk: "#131216",
  brand: "#ff6a3d",
  brandHover: "#ff8a63",
  brandText: "#ff8a63",
  brandFill: "rgba(255, 106, 61, 0.14)",
  brandLine: "rgba(255, 106, 61, 0.4)",
  focus: "#ff6a3d",
  success: "#4cc38a",
  successFill: "rgba(76, 195, 138, 0.12)",
  successLine: "rgba(76, 195, 138, 0.34)",
  warning: "#f0b357",
  warningFill: "rgba(240, 179, 87, 0.12)",
  warningLine: "rgba(240, 179, 87, 0.34)",
  danger: "#ff7b72",
  dangerFill: "rgba(255, 123, 114, 0.12)",
  dangerLine: "rgba(255, 123, 114, 0.36)",
  info: "#8aa8ff",
  infoFill: "rgba(138, 168, 255, 0.12)",
  infoLine: "rgba(138, 168, 255, 0.34)",
  shadow: "0 1px 2px rgba(0, 0, 0, 0.4)",
  shadowHover: "0 2px 6px rgba(0, 0, 0, 0.35), 0 8px 24px rgba(0, 0, 0, 0.35)",
  shadowRaised: "0 4px 12px rgba(0, 0, 0, 0.45), 0 16px 40px rgba(0, 0, 0, 0.5)",
  focusRing: "0 0 0 3px rgba(255, 106, 61, 0.3)",
  accentSystem: "#a3abb8",
  accentSystemFill: "rgba(163, 171, 184, 0.14)",
  accentProduct: "#98a3ff",
  accentProductFill: "rgba(152, 163, 255, 0.14)",
  accentMarketing: "#ff7d52",
  accentMarketingFill: "rgba(255, 125, 82, 0.14)",
  accentKnowledge: "#4fc7b8",
  accentKnowledgeFill: "rgba(79, 199, 184, 0.14)",
  accentSales: "#b39cf5",
  accentSalesFill: "rgba(179, 156, 245, 0.14)",
};

const varName = (key: string) => `--${key.replace(/[A-Z]/g, (char) => `-${char.toLowerCase()}`)}`;
const ref = (key: PaletteKey) => `var(${varName(key)})`;

/** `{"--page": "#fff", …}` for one palette; the theme writes these for `:root` and `:root.dark`. */
export function paletteVars(palette: Record<PaletteKey, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(palette).map(([key, value]) => [varName(key), value]));
}

/** Semantic colours. Each resolves to a CSS variable, so it follows the colour scheme. */
export const color = Object.fromEntries(
  (Object.keys(lightPalette) as PaletteKey[]).map((key) => [key, ref(key)]),
) as { readonly [K in PaletteKey]: string };

export type Category = "system" | "product" | "marketing" | "sales" | "knowledge";

/** One accent per module category: navigation dots, pipeline icons, run progress. */
export const accent: Record<Category, { main: string; fill: string; label: string }> = {
  system: { main: ref("accentSystem"), fill: ref("accentSystemFill"), label: "Platform" },
  product: { main: ref("accentProduct"), fill: ref("accentProductFill"), label: "Product" },
  marketing: { main: ref("accentMarketing"), fill: ref("accentMarketingFill"), label: "Marketing" },
  sales: { main: ref("accentSales"), fill: ref("accentSalesFill"), label: "Sales" },
  knowledge: { main: ref("accentKnowledge"), fill: ref("accentKnowledgeFill"), label: "Knowledge" },
};

export function categoryAccent(category?: string) {
  return accent[(category as Category) in accent ? (category as Category) : "system"];
}

/* ── Typography ─────────────────────────────────────────────────────────────────────────────── */

const stack = (name: string, fallback: string) => `var(${name}), ${fallback}`;

export const font = {
  family: {
    /** Figtree: the one typeface of the product. */
    sans: stack("--font-sans", 'Figtree, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'),
    /** Code only (editors, SQL, cron, paths): the system monospace, not a brand face. */
    mono: 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace',
  },
  /** The only font sizes in the product (px). */
  size: {
    micro: 11,
    label: 12,
    caption: 13,
    body: 14,
    bodyLg: 15,
    heading: 17,
    title: 20,
    metric: 24,
    headline: 30,
    display: 44,
  },
  weight: { regular: 400, medium: 500, semibold: 600, bold: 700 },
  leading: { tight: 1.12, snug: 1.3, normal: 1.45, relaxed: 1.6 },
  tracking: { display: "-0.03em", headline: "-0.022em", tight: "-0.01em", normal: "0", overline: "0.06em" },
} as const;

/** Text roles: use these (or the MUI variants mapped to them) rather than ad-hoc sizes. */
export const typography = {
  display: { fontSize: font.size.display, fontWeight: font.weight.bold, lineHeight: 1.05, letterSpacing: font.tracking.display },
  headline: { fontSize: font.size.headline, fontWeight: font.weight.semibold, lineHeight: font.leading.tight, letterSpacing: font.tracking.headline },
  title: { fontSize: font.size.title, fontWeight: font.weight.semibold, lineHeight: font.leading.snug, letterSpacing: font.tracking.tight },
  heading: { fontSize: font.size.heading, fontWeight: font.weight.semibold, lineHeight: font.leading.snug, letterSpacing: font.tracking.tight },
  subheading: { fontSize: font.size.bodyLg, fontWeight: font.weight.semibold, lineHeight: font.leading.snug },
  bodyLg: { fontSize: font.size.bodyLg, fontWeight: font.weight.regular, lineHeight: font.leading.relaxed },
  body: { fontSize: font.size.body, fontWeight: font.weight.regular, lineHeight: font.leading.normal },
  caption: { fontSize: font.size.caption, fontWeight: font.weight.regular, lineHeight: font.leading.normal },
  label: { fontSize: font.size.label, fontWeight: font.weight.medium, lineHeight: font.leading.snug },
  overline: { fontSize: font.size.micro, fontWeight: font.weight.semibold, lineHeight: font.leading.snug, letterSpacing: font.tracking.overline, textTransform: "uppercase" as const },
  metric: { fontSize: font.size.metric, fontWeight: font.weight.semibold, lineHeight: font.leading.tight, letterSpacing: font.tracking.tight, fontVariantNumeric: "tabular-nums" },
  code: { fontFamily: font.family.mono, fontSize: font.size.caption, lineHeight: font.leading.normal },
} as const;

/* ── Space, shape, depth ────────────────────────────────────────────────────────────────────── */

/** 4px grid. MUI `sx` spacing numbers use the same 8px unit (p: 2 = 16px). */
export const space = {
  0: 0,
  1: 4,
  2: 8,
  3: 12,
  4: 16,
  5: 20,
  6: 24,
  8: 32,
  10: 40,
  12: 48,
  16: 64,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
} as const;

/** Corner radius scale (px): controls 8, cards 12, dialogs 16. */
export const radius = { none: 0, xs: 4, sm: 6, md: 8, lg: 12, xl: 16, pill: 999 } as const;

/** The same scale as CSS lengths, for `sx` (a bare number in `sx.borderRadius` is multiplied by the theme). */
export const radii = {
  none: "0px",
  xs: `${radius.xs}px`,
  sm: `${radius.sm}px`,
  md: `${radius.md}px`,
  lg: `${radius.lg}px`,
  xl: `${radius.xl}px`,
  pill: `${radius.pill}px`,
  round: "50%",
} as const;

export const borderWidth = { hairline: 1, strong: 1.5, focus: 2 } as const;

export const shadow = {
  none: "none",
  rest: ref("shadow"),
  hover: ref("shadowHover"),
  raised: ref("shadowRaised"),
  focus: ref("focusRing"),
  switch: "0 1px 3px rgba(0, 0, 0, 0.22)",
} as const;

export const opacity = { disabled: 0.45, muted: 0.72, hover: 0.06 } as const;

/** Stacking order. Aligns with MUI (drawer 1200, modal 1300, snackbar 1400, tooltip 1500). */
export const zIndex = { base: 0, raised: 1, sticky: 8, header: 10, dock: 1150, drawer: 1200, modal: 1300, toast: 1400, tooltip: 1500 } as const;

/* ── Motion ─────────────────────────────────────────────────────────────────────────────────── */

export const motion = {
  duration: { instant: 80, fast: 140, base: 200, slow: 320 },
  /** Standard easing for state changes; no overshoot (motion must never bounce or shift content). */
  ease: "cubic-bezier(0.2, 0, 0, 1)",
  enter: "cubic-bezier(0, 0, 0, 1)",
  exit: "cubic-bezier(0.3, 0, 1, 1)",
} as const;

/** `transition: transition("color", "background-color")` with the standard duration and easing. */
export function transition(...properties: string[]): string {
  return properties.map((property) => `${property} ${motion.duration.base}ms ${motion.ease}`).join(", ");
}

/* ── Layout ─────────────────────────────────────────────────────────────────────────────────── */

export const breakpoint = { xs: 0, sm: 600, md: 900, lg: 1200, xl: 1536 } as const;

/** Max content widths (px). */
export const container = { form: 560, reading: 720, content: 1200, wide: 1600 } as const;

/** App chrome dimensions (px). */
export const chrome = { rail: 248, railCollapsed: 68, header: 56, control: 36, controlLg: 44 } as const;
