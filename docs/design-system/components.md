# Components

Import from `@/app/ui` unless noted. Every component is shown live in Settings → Design system.

## Layout

| Component | Use | Notes |
|---|---|---|
| `PageBody` | The content column of every page | `wide` drops the max width (canvases); `narrow` caps at reading width (forms, documents) |
| `PageHeader` | Page introduction: optional title, subtitle, `actions`, `tabs` | The shell header owns the h1; the title only renders when it differs from the page name |
| `Section` | A titled block with optional `count`, `description`, `actions` | h2 at `heading`; 32px apart |
| `SubSection` | A labelled group inside a section | Overline label |
| `Breadcrumbs` | Trail above a detail view | Last crumb is the current page (`aria-current`) |
| `KnowledgeSplit` / `KnowledgeList` | List + detail layouts | Stacks below 900px |
| `CountBadge` | Neutral count next to a heading or tab | Tabular figures |
| `navItemSx({ on, collapsed })` / `EdgeToggle` (`@/app/ui/section-nav`) | The one navigation-item look (main sidebar and sub-bars) and the round collapse control on a bar's edge | 40px rows, 20px icons, 15px labels; current item is a tinted Ember pill (`brandFill` + `brandText`) |
| `SectionLayout` | The standard sub-bar for a section's views beside its content: a floating rounded card (no section title; dividers between groups, labels only when groups are different kinds of choice) | `label`, `groups` (`{ label, items: { id, label, href, icon, count } }`), `active` (one id, or one per group for independent filters), `fill` for full-height canvases. Collapses to a 56px icon rail (one remembered preference for every section); a horizontal strip below 1200px |
| `useSectionView(views, param?)` / `viewHref(path, views, view)` | Keep a section's current view in the URL (`?view=campaigns`) | The first view is the bare path; unknown values fall back to it. Wrap the page in `Suspense` |

## Actions

**`PillButton`**: the product button.

| Variant | Use | Look |
|---|---|---|
| `filled` (default) | The one primary action of a task | Ink fill, on-ink text |
| `gray` | Secondary actions | White, hairline border |
| `text` | Tertiary actions, Cancel | No border |
| `danger` | Confirming a destructive action (inside a confirm dialog) | Red fill |

Sizes `small` (30px), default (36px), `large` (44px: auth and onboarding). `href` makes it a link and keeps in-app links inside the workspace. States: hover (darker fill or tinted surface), focus (2px ember outline), disabled (45% opacity, no pointer), loading (change the label to "Saving…" and disable). Icons go in `startIcon`/`endIcon` at 18px.

**`IconButton`** (MUI, themed): always pass `aria-label`; wrap in `Tooltip` when the icon isn't self-explanatory. **`RemoveButton`**: close/remove with a tooltip.

**Segmented controls**: `Segmented` for two to five mutually exclusive views (arrow keys move, Home/End jump). MUI `ToggleButtonGroup` is themed to match, for icon toggles.

## Inputs and forms

MUI inputs are fully themed. Default size is small (36px). Rules:

- Always a visible `label`; put guidance in `helperText` (12px muted). Errors set `error` and replace the helper text with the fix.
- Borders use `color.control` (3:1); hover darkens to text; focus is an ember border plus a 3px halo.
- `select` text fields for single choice, `Autocomplete` for search-and-pick and multi-select (chips inside), `Checkbox` / `Radio` / `Switch` for booleans and small sets (checked = ink), `Slider` for ranges.
- Disabled fields get a `hoverFill` background, not just grey text.
- Date pickers use the native `type="date"` field inside the themed `TextField`.

## Content

| Component | Use | Variants / notes |
|---|---|---|
| `FrostCard` | The standard surface | `interactive` adds hover border and shadow for clickable cards |
| `InfoPanel` | Explanations and tips next to a task | `title`, `icon`, `action` |
| `ListRow` | Selectable rows | `selected` (ink ring + check), `current` (ember marker), `disabled` |
| `MarkdownBlock` | Pre-formatted generated text | Reading type |
| MUI `Table` | Tabular data | Wrap in `TableContainer` (bordered, 12px). Headers use `nav` fill and label type; use `hover` rows when rows open something; right-align numbers with tabular figures |
| `StatTile` (`@/app/ui/platform`) | A key metric | `label`, `value` (metric type), `hint`, optional category `accent` dot |
| `PipelineIcon` (`@/app/ui/platform`) | A pipeline's icon on its category tint | The only place module accents fill |
| MUI `Avatar` | People | Initials on `hoverFill`; the signed-in user uses ink |
| `WorkspaceMark` (`@/app/workspace-switcher`) | A workspace's avatar | Flat tile from eight curated tones; white initials pass 4.5:1 |
| MUI `Tooltip` | Short, non-essential hints | Ink, 12px, 300ms delay. Never hide required information in a tooltip |

## Status

| Component | Use | Tones |
|---|---|---|
| `StatusChip` | A record's state | `default`, `success`, `warning`, `danger`, `info`, `brand`, `ink`; `dot` adds a leading dot |
| `ToneChip` (`@/app/ui/platform`) | Pipeline and run states | Live states pulse their dot |
| `QuietDot`, `ConnectionDots` | Inline indicators | Green on / red off / hairline unknown |
| MUI `LinearProgress` / `CircularProgress` | Determinate or indeterminate work | Ember bar on a wash track |

## Feedback

| Component | Use | Notes |
|---|---|---|
| `Banner` | Page- or section-level messages | `severity` success/info/warning/error, optional `title` and `action`. Tinted fill, text in `text`, icon in the tone |
| `useToast()` | Brief confirmation after an action | `toast("Saved", { tone, action: { label, onClick } })`. Ink card, bottom-left, 5s (9s for errors) |
| `ToastCard` (`@/app/ui/feedback`) | The toast surface | Used by `useToast` and pipeline notifications |
| `useConfirm()` | Before destructive or irreversible actions | `await confirm({ title, body, confirmLabel, destructive })`. Title asks the question, body states the consequence, button names the action |
| `AppDialog` | Focused tasks | Title + close, content, actions (Cancel as `text`, primary as `filled`) |
| `SideDrawer` | Detail and edit flows beside a list | 480px; full width on mobile |
| `EmptyState` | Nothing to show yet | `title` (what will appear), body (why it's empty), `action` (how to fill it), optional `icon`; plain children for filter-empty states |
| `LoadingBlock` / MUI `Skeleton` | Loading | Match the shape of what is coming; wave animation (off with reduced motion) |

## Brand

`Logo` (`variant` lockup/mark, `tone` brand/mono, `height`). See [brand.md](brand.md#logo-system).

## Exceptions

- **Prototype studio** previews the customer's own product (`sense-preview.css`); never restyle that preview to Loop.
- **Generated artifacts** (PDFs, one-pagers, films) use the customer's brand kit, not Loop's.
- **PRD editor** keeps the native `window.confirm` for its leave-page guard, because the decision must be synchronous during a link click (like `beforeunload`).
