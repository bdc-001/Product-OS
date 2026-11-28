# Patterns

## Page anatomy

```
┌ rail 248 ─────────┬ header 56: page title (h1) · sync status · search · refresh ┐
│ Loop wordmark     ├ sub-bar 224 ─┬──────────────────────────────────────────────┤
│ OVERLINE group    │╭──────────╮‹ │ PageBody (gutter 16 / 32, max 1600)         │
│ ▣ Item (pill)     ││▣ View 12 │  │                                              │
│ search ⌘K         │   PageHeader: subtitle · actions · tabs                     │
│ OVERLINE group    │   Section (heading + description + actions)                 │
│   nav item ▍      │     content: cards, tables, lists                           │
│ …                 │   Section …                                                 │
│ Settings, account │                                                             │
│ user menu         │                                                             │
└───────────────────┴─────────────────────────────────────────────────────────────┘
```

- One h1 per page, in the shell header. Sections are h2. Card titles are `subheading`.
- **Sub-bar:** every section with more than one view uses `SectionLayout`: a vertical bar of its views (with icons and counts) between the rail and the content, collapsible to an icon rail. Views live in the URL so links, bookmarks and Back work. Don't use tabs or a segmented control for a section's top-level views; keep those for views inside a card, dialog or drawer. Sections with a single view (Home, Codebase, Prototypes, PRDs, Roadmap, Avatar videos) have no sub-bar.
- Current sub-bars: Settings (sections), Features (Features, Campaigns, How this works), Releases (status), Market watch (feeds), Library (type and reading status), Notes (note type), Cliq (inbox categories), Jira (boards), This week (work views).
- Navigation items (sidebar and sub-bars) share one look: 40px rows, 20px muted icons, 15px labels; the current item is a tinted Ember pill. Collapse controls are round buttons on the bar's edge.
- The sidebar header (logo) is the same height as the page header, so one hairline runs across both. Search lives in the header and on ⌘K; the workspace and account live at the bottom of the sidebar.
- Primary actions sit with the content they affect (the page header or the section header), not in the shell.
- Settings has its own section navigation; it becomes horizontal on narrow screens.

## Information density

Default to comfortable: 36px controls, 14px body, 12px between related items, 24–32px between groups. Use tables for more than about eight comparable records, and cards for fewer, richer records. Never shrink controls below 30px to make a layout fit; wrap instead.

## Grid

Content uses CSS grid with `minmax(0, 1fr)` columns: one column on mobile, two from `md` for card collections, three or four for metrics. Every flex or grid child that holds text gets `minWidth: 0` so long names and paths wrap instead of overflowing.

## Iconography

- **Set:** Material Symbols via `@mui/icons-material`, **Outlined** for navigation and objects, **Rounded** for actions and UI glyphs (chevrons, close, add, search). Don't mix Filled except for status icons inside alerts and toasts.
- **Sizes:** 18px in navigation, buttons and inputs; 16px inline with caption text; 20px in panels and empty states.
- **Colour:** icons take the text colour of their context (`muted` at rest, `text` on hover and active). Only status icons are coloured.
- **Meaning:** an icon-only button always has `aria-label` and usually a tooltip. Decorative icons are `aria-hidden`.

## Illustration

Loop doesn't use spot illustrations. Empty states use a single outlined icon in a 40px neutral tile. The loop motif (a large low-contrast ring with its ember node) appears at most once per surface, on brand moments such as sign-in.

## Interaction states

| State | Treatment |
|---|---|
| Hover | Transparent controls: `selFill`; surfaces: `hoverFill` or a darker hairline; links: underline darkens to text |
| Focus | 2px `focus` (ember) outline, 2px offset, on every interactive element; inputs add a 3px ember halo |
| Active / selected | Ink for checked controls and selected filters; raised surface + ember marker for the current place; ember tab indicator |
| Pressed | No scale or shift; colour change only |
| Disabled | 45% opacity, `not-allowed` cursor, tooltip explaining why when it isn't obvious |
| Loading | Disable the trigger and change its label ("Saving…"); skeletons in place of content; ember progress for long work |
| Live / running | Ember dot with a slow opacity pulse |

## Motion

State changes animate colour, border and shadow over 200ms with the standard ease. Pages fade in over 200ms. The sidebar width animates when collapsing. Nothing bounces, scales on press or slides content. Reduced motion disables all of it.

## Responsive behaviour

| Width | Behaviour |
|---|---|
| < 900 (xs–sm) | The rail becomes a left drawer opened from a sticky top bar (menu, Loop mark, workspace name, search). Gutters 16px. Grids collapse to one column; filters stack full width; tables scroll horizontally inside their container. Dialogs and drawers go full width |
| 900–1199 (md) | Rail visible (collapsible to 68px). Two-column card grids |
| ≥ 1200 (lg+) | Full layouts; content max width 1600 |

Touch targets are at least 36px (44px for auth and onboarding actions). Check long names, file paths, dialogs and table overflow at 390px after any shared change.

## Content states

Every list or panel defines all five: **loading** (skeleton in the shape of the content), **empty** (EmptyState: what will appear, why it's empty, the action that fills it), **partial / filtered-empty** (a one-line EmptyState with a reset action), **error** (Banner with the cause and a retry where the failure happened), **success** (a toast for actions; inline status for long-running work).

## Onboarding

Onboarding uses the Figtree headline role, a step rail with numbered steps (ink when current, green check when done), one primary action per step and an always-available "Skip for now". Optional connections (Jira, Cliq, email) are labelled optional, never shown as errors.

## Accessibility checklist

- Text contrast at least 4.5:1 (3:1 for 18px+ or 14px+ semibold); UI boundaries and focus indicators at least 3:1. The tokens are built to these numbers; don't override them.
- Every interactive element is reachable by keyboard, in a logical order, with a visible focus ring. The skip link jumps to content.
- Use semantic elements: real `button`s and links, headings in order, lists for lists, `nav` landmarks, `aria-current` for the current page and step.
- Status is never colour-only. Live regions (`role="status"` / `"alert"`) announce toasts, notices and form errors.
- Respect `prefers-reduced-motion` and `prefers-color-scheme` (Appearance: light, dark, system).
