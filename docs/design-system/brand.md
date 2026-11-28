# Brand

## The product, in one breath

Loop watches what a software team ships, finds the buyer-facing features in each release, drafts the marketing for them (release notes, one-pagers, posts and films) grounded in the actual code, and files the approved work in the team's own Drive and sheet. It is a self-serve tool for enterprise marketing teams: a team can create a workspace, connect a repository and Google Drive, and start without anyone's help.

## Positioning

| | |
|---|---|
| **For** | Product marketers, PMMs and marketing leads at software companies |
| **Who struggle with** | Shipped features that never get announced, or get announced late, vaguely or inaccurately because marketing learns about them second-hand |
| **Loop is** | The bridge between the repository and the market |
| **That** | Turns every release into reviewed, on-brand launch content and puts it where the team already works |
| **Unlike** | Blank-page AI writers and generic content tools |
| **Loop** | Starts from evidence in the code, keeps a human approval step and never publishes on its own |

**Promise:** Every release, launched.

**Name:** *Loop* closes the loop between what engineering ships and what customers hear. Product name: Loop.

## Personality

| Attribute | Means | Does not mean |
|---|---|---|
| Precise | Exact language, aligned layouts, numbers that add up | Cold or dense |
| Calm | Quiet surfaces, restrained colour, no alarm unless something is wrong | Dull or hidden |
| Warm | Warm stone neutrals, human copy, friendly Figtree forms | Cute or casual |
| Confident | One clear action, plain verbs, honest status | Loud, hyped or "magic" |

**Emotional goal:** relief and momentum. Nothing shipped goes unsaid, and the team stays in control.

## Voice

- Plain verbs on buttons: *Start campaign*, *Approve*, *Connect Google Drive*. Never *Submit* or *OK*.
- Say what happened and what to do next: *"The Google Sheet returned 403. Share it with the service account as Editor, then sync again."*
- No AI theatre: no sparkles copy, no "magic", no exclamation marks.
- Sentence case everywhere, including buttons and headings.
- Confirmations name the consequence: title *"Remove Acme Analytics?"*, body *"The mirror and checkouts are deleted…"*, button *"Remove repository"*.

## Logo system

The symbol is a **closed ring with an ember node** breaking into it: the loop between shipping and telling, with a release entering it. The wordmark builds "loop" from the same 6-unit stroke, and its first "o" is the symbol, so the two can never drift apart.

| Asset | File | Use |
|---|---|---|
| Wordmark, ink | `public/brand/loop-wordmark.svg` | Default on light surfaces |
| Wordmark, light | `public/brand/loop-wordmark-light.svg` | On ink and dark surfaces |
| Wordmark, mono | `loop-wordmark-mono.svg`, `loop-wordmark-mono-light.svg` | Single-colour print, embossing, partner co-branding |
| Symbol | `loop-mark.svg`, `loop-mark-light.svg`, `loop-mark-mono.svg` | Favicon, collapsed navigation, social avatars |
| App icon | `public/brand/loop-app-icon.svg`, `app/icon.svg` | The symbol on an ink tile (15/64 corner radius) |
| In code | `<Logo variant="lockup" | "mark" tone="brand" | "mono" height={…} />` | Inherits `currentColor`, so it follows the theme |

**Clear space:** at least the height of the wordmark's "o" (the ring's outer diameter) on every side.
**Minimum size:** symbol 16px; wordmark 64px wide (about 31px tall); app icon 16px.
**Don't:** recolour the ring, put the node in any colour other than Ember or the ring colour, rotate or reflow the node, outline the logo, set "loop" in a typeface, place the ink wordmark on mid-tone or busy imagery, or add effects (glows, gradients, shadows).

## Colour identity (summary)

Ink (`#1B1A1F`) for actions and text, warm stone neutrals for surfaces, and **Ember** (`#F05A28`, `#FF6A3D` in dark) as the single signature. Full scale, semantics and contrast are in [foundations.md](foundations.md#colour).

## Typography (summary)

**Figtree** is the one typeface of the product, from the 44px sign-in promise to 11px overlines: geometric, open and friendly at small sizes. Big moments (the sign-in promise, onboarding and greeting headlines) use Figtree semibold or bold with tight tracking, sometimes with an italic ember word. Code (editors, SQL, cron, paths) uses the system monospace, which is not a brand face.

## Illustration and imagery

The only brand illustration is the loop motif: an oversized, low-contrast ring with its ember node, used once per surface (for example, the sign-in panel). The sign-in panel also shows the *loop story*: an orbiting node lighting four product-neutral stops (release shipped, features found, content drafted, filed in Drive) around a generic feature card built only from design-system chips and cards on the ink palette; it is decorative and hidden from assistive technology. No stock photography, 3D blobs, gradient meshes or AI-art. Product screenshots and real generated artifacts are the imagery.
