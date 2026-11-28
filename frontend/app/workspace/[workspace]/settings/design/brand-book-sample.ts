/**
 * Development only: a realistic brand book to check the renderer (Settings → Design system with `?brandbook=sample`
 * in `next dev`). Loaded as an unsaved draft; never imported in production builds.
 */
import type { BrandBook } from "@/lib/design-system";

export const SAMPLE_BRAND_BOOK: BrandBook = {
  version: 1,
  sections: [
    {
      id: "brand",
      title: "Brand",
      groups: [
        {
          id: "positioning",
          title: "Positioning",
          entries: [
            { label: "Mission", value: "Help every operations team act on what is really happening, not on samples.", source: "guide" },
            { label: "Audience", value: ["Heads of operations at mid-size and enterprise companies", "Team leads and managers", "Analysts who report to them"], source: "guide" },
            { label: "Promise", value: "Every number explained, every team improving, every week.", source: "inferred" },
          ],
        },
        {
          id: "voice",
          title: "Voice and tone",
          entries: [
            { label: "Tone", value: "Confident, plain and specific. We show the result before the feature.", source: "guide" },
            { label: "Do", value: ["Lead with the outcome for the customer", "Use numbers people can check", "Write short sentences"], source: "guide" },
            { label: "Don't", value: ["Say \"revolutionary\" or \"AI-powered\" as a claim", "Stack adjectives", "Use exclamation marks"], source: "inferred" },
            { label: "Brand language", value: ["coaching", "clarity", "every conversation"], source: "edited" },
          ],
        },
        {
          id: "logo",
          title: "Logo",
          entries: [
            { label: "Clear space", value: "At least the height of the mark on every side.", source: "guide" },
            { label: "Minimum size", value: "24 px tall on screen, 8 mm in print.", source: "inferred" },
            { label: "Primary colour", value: "#0F7C74", source: "guide" },
          ],
        },
      ],
    },
    {
      id: "components",
      title: "Components",
      groups: [
        {
          id: "buttons",
          title: "Buttons",
          entries: [
            { label: "Primary", value: "Filled primary 600, white label, radius md, 44 px tall. One per view.", source: "inferred" },
            { label: "Secondary", value: "1 px neutral 300 border, ink label, same size as primary.", source: "inferred" },
            { label: "States", value: ["Hover: primary 700", "Focus: 3 px ring in primary 200", "Disabled: neutral 200 fill, neutral 500 label"], source: "computed" },
          ],
        },
        {
          id: "cards",
          title: "Cards",
          entries: [
            { label: "Surface", value: "Surface colour, radius lg, elevation 1, 24 px padding.", source: "inferred" },
            { label: "Stat card", value: "A large number in display weight, a one-line caption under it, a source line in muted text.", source: "guide" },
          ],
        },
      ],
    },
    {
      id: "patterns",
      title: "Patterns",
      groups: [
        {
          id: "one-pager",
          title: "One-pager",
          entries: [
            { label: "Structure", value: ["Hero with the outcome as the headline", "Three benefits with a stat each", "Screenshot of the feature", "Call to action and contact"], source: "inferred" },
            { label: "Imagery", value: "Real product screenshots on a soft primary 50 background; no stock photos of headsets.", source: "guide" },
          ],
        },
        {
          id: "release-notes",
          title: "Release notes",
          entries: [
            { label: "Order", value: "What changed, who it helps, how to turn it on.", source: "inferred" },
          ],
        },
      ],
    },
  ],
  foundations: {
    palettes: {
      primary: { "50": "#ECFAF8", "100": "#D0F2EE", "200": "#A3E4DC", "300": "#6FD0C5", "400": "#38B3A6", "500": "#15958A", "600": "#0F7C74", "700": "#0C635D", "800": "#0A4D48", "900": "#073834" },
      accent: { "50": "#FFF6EC", "100": "#FFE7CC", "200": "#FFCC94", "300": "#FFAD5C", "400": "#FF9433", "500": "#F57C10", "600": "#D2650A", "700": "#A84F09", "800": "#7F3C0A", "900": "#5C2C09" },
      neutral: { "50": "#F8F9FB", "100": "#EEF0F4", "200": "#DDE1E8", "300": "#C3C9D4", "400": "#9AA3B2", "500": "#727C8D", "600": "#555E6E", "700": "#3F4654", "800": "#2A303B", "900": "#171B22" },
    },
    semantic: {
      light: { background: "#FFFFFF", surface: "#F8F9FB", ink: "#171B22", muted: "#555E6E", primary: "#0F7C74", "on-primary": "#FFFFFF", border: "#DDE1E8", success: "#1F7A4D", warning: "#8F5600", danger: "#C4352B" },
      dark: { background: "#0F1218", surface: "#171B22", ink: "#EEF0F4", muted: "#9AA3B2", primary: "#6FD0C5", "on-primary": "#073834", border: "#2A303B", success: "#4CC38A", warning: "#F0B357", danger: "#FF7B72" },
    },
    dataviz: {
      categorical: ["#0F7C74", "#F57C10", "#1F9E89", "#B5468F", "#6E59D9", "#8A9A1C"],
      sequential: ["#ECFAF8", "#A3E4DC", "#6FD0C5", "#38B3A6", "#0F7C74", "#0C635D", "#073834"],
    },
    contrast: [
      { fg: "ink", bg: "background", ratio: 17.4, pass: true },
      { fg: "muted", bg: "background", ratio: 6.6, pass: true },
      { fg: "on-primary", bg: "primary", ratio: 5.1, pass: true },
      { fg: "primary", bg: "surface", ratio: 4.8, pass: true },
      { fg: "warning", bg: "surface", ratio: 4.2, pass: false },
    ],
    type_scale: [
      { role: "Display", font: "\"Instrument Serif\", Georgia, serif", size: 72, line_height: 1.05, weight: 400, tracking: -0.02 },
      { role: "Headline", font: "Figtree, sans-serif", size: 44, line_height: 1.1, weight: 700, tracking: -0.02 },
      { role: "Heading", font: "Figtree, sans-serif", size: 28, line_height: 1.25, weight: 600, tracking: -0.01 },
      { role: "Body", font: "Inter, sans-serif", size: 16, line_height: 1.55, weight: 400, tracking: 0 },
      { role: "Caption", font: "Inter, sans-serif", size: 13, line_height: 18, weight: 500, tracking: 0.01 },
    ],
    space: [
      { name: "2xs", px: 4 }, { name: "xs", px: 8 }, { name: "sm", px: 12 }, { name: "md", px: 16 },
      { name: "lg", px: 24 }, { name: "xl", px: 32 }, { name: "2xl", px: 48 }, { name: "3xl", px: 64 }, { name: "4xl", px: 96 },
    ],
    radius: [{ name: "none", px: 0 }, { name: "sm", px: 4 }, { name: "md", px: 8 }, { name: "lg", px: 16 }, { name: "pill", px: 999 }],
    elevation: [
      { name: "Flat", shadow: "none" },
      { name: "Raised", shadow: "0 1px 2px rgba(23, 27, 34, 0.06), 0 1px 3px rgba(23, 27, 34, 0.1)" },
      { name: "Floating", shadow: "0 4px 12px rgba(23, 27, 34, 0.08), 0 16px 32px rgba(23, 27, 34, 0.12)" },
      { name: "Overlay", shadow: "0 24px 64px rgba(23, 27, 34, 0.24)" },
    ],
    motion: {
      durations: [{ name: "instant", ms: 100 }, { name: "quick", ms: 200 }, { name: "standard", ms: 320 }, { name: "slow", ms: 600 }],
      easings: [
        { name: "standard", curve: "cubic-bezier(0.2, 0, 0, 1)" },
        { name: "enter", curve: "cubic-bezier(0, 0, 0.2, 1)" },
        { name: "exit", curve: "cubic-bezier(0.4, 0, 1, 1)" },
      ],
      principles: ["Motion explains a change; it never decorates.", "Things enter faster than they leave.", "Films cut on the voice, not on the beat."],
    },
    source: { palettes: "computed", semantic: "inferred", dataviz: "inferred", contrast: "computed", type_scale: "guide", space: "inferred", radius: "inferred", elevation: "inferred", motion: "inferred" },
  },
};
