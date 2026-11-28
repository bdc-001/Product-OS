# Foundations

All values live in `frontend/app/ui/tokens.ts`. Import them from `@/app/ui/tokens` (also re-exported from `@/app/ui` and `@/app/theme`).

## Colour

Components read `color.<token>`, which resolves to a CSS variable (`--<kebab-token>`), so one value serves light and dark. Values below are light · dark.

### Brand and ink

| Token | Light | Dark | Use |
|---|---|---|---|
| `brand` | `#F05A28` | `#FF6A3D` | The logo node, focus rings, live/running dots, active-navigation marker, tab indicator, progress bars. UI-only (3.4:1 on white) |
| `brandHover` | `#D9481A` | `#FF8A63` | Hover for brand marks |
| `brandText` | `#C2410C` | `#FF8A63` | Brand-coloured text and links where a brand tint is needed (5.2:1) |
| `brandFill` / `brandLine` | `#FDEEE7` / `#F6C7B3` | 14% / 40% ember | "New" chips, brand highlights |
| `focus` | `#F05A28` | `#FF6A3D` | 2px focus outline, 2px offset |
| `ink` / `inkHover` / `onInk` | `#1B1A1F` / `#000` / `#FFF` | `#F2F0EC` / `#FFF` / `#131216` | Primary buttons, checked controls, tooltips, toasts |

### Surfaces, text and lines

| Token | Light | Dark | Use |
|---|---|---|---|
| `page` | `#FFFFFF` | `#131216` | Main content background |
| `raised` | `#FFFFFF` | `#1B1A1F` | Cards, inputs, menus, dialogs |
| `nav` | `#F7F5F2` | `#0F0E12` | Sidebar, table headers, quiet panels, empty states |
| `hoverFill` | `#F3F1ED` | `#222127` | Row hover, neutral chip fill |
| `selFill` / `wash` | 5% / 6% ink | 6% / 7% white | Hover on transparent controls / segmented track |
| `overlay` | 44% ink | 60% black | Modal scrim |
| `text` | `#1B1A1F` | `#F2F0EC` | Primary text (17:1 · 16:1) |
| `muted` | `#67625B` | `#A6A19A` | Secondary text (6.0:1 · 7.3:1) |
| `subtle` | `#8E8981` | `#7D7871` | Placeholders, disabled text, overlines in the rail |
| `hairline` / `hairlineHover` | `#E6E2DB` / `#D2CCC3` | `#2C2B31` / `#3C3B42` | Borders and dividers |
| `control` | `#948F87` | `#6E6A75` | Input, checkbox and radio borders (3:1, WCAG 1.4.11) |

### Status

| Tone | Text/icon | Fill | Line | On fill |
|---|---|---|---|---|
| `success` | `#1E7A4C` | `#E9F5EE` | `#BFE0CC` | 4.8:1 |
| `warning` | `#8F5600` | `#FFF4DF` | `#F0D49B` | 5.5:1 |
| `danger` | `#C4352B` | `#FDEEEC` | `#F2C2BC` | 4.8:1 |
| `info` | `#2F5BD0` | `#EDF1FC` | `#C7D3F5` | 5.3:1 |

Dark mode uses lighter tones (`#4CC38A`, `#F0B357`, `#FF7B72`, `#8AA8FF`) on 12% fills, all above 7:1 on the page.

### Module accents

`accent.system` (slate), `accent.product` (indigo), `accent.marketing` (ember), `accent.knowledge` (teal). Use them only for pipeline icons, category dots and run progress, never for chrome or buttons.

### Rules

- Colour never carries meaning alone: status chips always have a label, and failures have an icon and text.
- Never put text on `brand` (white on Ember is 3.4:1). Use ink buttons; use `brandText` for brand-coloured words.
- Third-party marks keep their own colours; those are identity, not theme. Integration logos are the real product marks (Simple Icons, CC0) in `frontend/public/brand/providers/`, shown on a white tile.

## Typography

| Role (`typography.*`) | Family | Size / line-height | Weight | Use |
|---|---|---|---|---|
| `display` | Figtree | 44 / 1.05, −0.03em | 700 | Sign-in promise only |
| `headline` | Figtree | 30 / 1.12, −0.022em | 600 | Auth titles, onboarding and greeting headlines |
| `title` | Sans | 20 / 1.3, −0.01em | 600 | Page-level sub-titles, detail record names |
| `heading` | Sans | 17 / 1.3, −0.01em | 600 | Shell page title (h1), section headings (h2), dialog titles |
| `subheading` | Sans | 15 / 1.3 | 600 | Card and list-item titles |
| `bodyLg` | Sans | 15 / 1.6 | 400 | Reading: drafts, release notes, generated copy |
| `body` | Sans | 14 / 1.45 | 400 | Default interface text |
| `caption` | Sans | 13 / 1.45 | 400 | Supporting text, hints, metadata |
| `label` | Sans | 12 / 1.3 | 500 | Field labels, chips, table headers, buttons-small |
| `overline` | Sans | 11 / 1.3, +0.06em, uppercase | 600 | Navigation groups, sub-section labels |
| `metric` | Sans | 24 / 1.12, tabular | 600 | Key numbers in stat tiles |
| `code` | System mono | 13 / 1.45 | 400 | Code editors, SQL, cron, paths |

Spread a role into `sx` (`sx={{ ...typography.caption, color: color.muted }}`) or use the MUI variants (`h2` = heading, `body1` = body, `caption` = caption). Ad-hoc sizes use `font.size.*` (11, 12, 13, 14, 15, 17, 20, 24, 30, 44) and `font.weight.*` (400, 500, 600; 700 only for `display`). There is no 650, 12.5 or 13.5.

**Typeface:** Figtree (Google Fonts, loaded with `next/font` as `--font-sans`, weights 400–700 plus italic) everywhere. All other `Sans` rows above are Figtree too.

Numbers that line up (tables, metrics, counts) use `fontVariantNumeric: "tabular-nums"`.

## Space

A 4px grid: `space[1..16]` = 4, 8, 12, 16, 20, 24, 32, 40, 48, 64 (aliases `xs` 4, `sm` 8, `md` 12, `lg` 16, `xl` 24, `xxl` 32). MUI `sx` spacing numbers use the 8px unit (`p: 2` = 16px). Page gutters are 16px on mobile and 32px from `md`. Sections are 32px apart; cards pad 16px (mobile) and 20px.

## Radius and borders

| Token | Value | Use |
|---|---|---|
| `radii.xs` | 4px | Keyboard hints, tiny swatches |
| `radii.sm` | 6px | Chips, menu items, segmented thumb, tooltips |
| `radii.md` | 8px | Buttons, inputs, nav items, icon buttons |
| `radii.lg` | 12px | Cards, panels, alerts, tables, menus, toasts |
| `radii.xl` | 16px | Dialogs, the sign-in card |
| `radii.pill` / `round` | 999px / 50% | Progress tracks, switches / dots, avatars |

Use `radii.*` (CSS strings) in `sx`; a bare number in `sx.borderRadius` is multiplied by the theme. Borders are 1px hairlines; 1.5px for selection rings; 2px for focus.

## Depth

Hairlines first, shadows second. `shadow.rest` (barely there, the selected nav item and segmented thumb), `shadow.hover` (interactive cards, the sign-in card), `shadow.raised` (menus, popovers, dialogs, toasts), `shadow.focus` (3px ember halo on focused inputs). Cards don't carry shadows at rest.

## Motion

| Token | Value | Use |
|---|---|---|
| `motion.duration.instant` | 80ms | Press feedback |
| `motion.duration.fast` | 140ms | Exits, menus closing |
| `motion.duration.base` | 200ms | Colour, border and shadow changes; page fade |
| `motion.duration.slow` | 320ms | Large surfaces (drawers) |
| `motion.ease` | `cubic-bezier(0.2, 0, 0, 1)` | Everything by default |
| `motion.enter` / `exit` | decelerate / accelerate | Elements arriving / leaving |

`transition("color", "background-color")` builds a standard transition. Motion never overshoots, bounces, scales on press or shifts layout. `prefers-reduced-motion` turns animation off globally (the theme and `globals.css` both enforce it). Live states pulse opacity only.

## Breakpoints, containers and chrome

| | Values |
|---|---|
| `breakpoint` | xs 0, sm 600, md 900, lg 1200, xl 1536 |
| `container` | form 560, reading 720, content 1200, wide 1600 |
| `chrome` | rail 248 (collapsed 68), header 56, control 36, large control 44 |
| `zIndex` | sticky 8, header 10, dock 1150, drawer 1200, modal 1300, toast 1400, tooltip 1500 |
