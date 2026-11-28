# Loop design system

Loop turns what a team ships into launch-ready marketing. The design system makes every screen of that product feel like one calm, precise tool that marketing teams can set up on their own.

| Document | What it covers |
|---|---|
| [brand.md](brand.md) | Positioning, personality, voice, the logo system and its usage rules |
| [foundations.md](foundations.md) | Colour, typography, space, radius, borders, depth, motion, breakpoints and layout tokens, with values |
| [components.md](components.md) | Every shared component: when to use it, variants, states and accessibility |
| [patterns.md](patterns.md) | Page layout, iconography, illustration, motion, responsive rules, content states and the accessibility checklist |

## Where the system lives in code

| Layer | File | Role |
|---|---|---|
| Tokens | `frontend/app/ui/tokens.ts` | The only place values are defined: palettes (light and dark), `color`, `font` (Figtree), `typography`, `space`, `radius`/`radii`, `shadow`, `motion`, `zIndex`, `breakpoint`, `container`, `chrome` |
| Theme | `frontend/app/theme.ts` | Maps the tokens onto every MUI component, so raw MUI inherits Loop |
| Components | `frontend/app/ui/kit.tsx`, `feedback.tsx`, `logo.tsx`, `platform.tsx` | The shared component library, exported from `@/app/ui` |
| Global CSS | `frontend/app/globals.css` | Plain-CSS layouts (Roadmap) and shared keyframes only |
| Assets | `frontend/public/brand/`, `frontend/app/icon.svg` | Logo files and the app icon |
| Living reference | Settings → Design system (`/workspace/<slug>/design`) | Every token and component rendered live, in light and dark |

## Five rules

1. **No raw values in components.** Colours, sizes, weights, radii and easing come from `@/app/ui/tokens`. If a value is missing, add a semantic token; don't write a hex code or a `13.5`.
2. **Use the kit before MUI, MUI before custom.** `PillButton`, `FrostCard`, `StatusChip`, `EmptyState`, `Banner`, `AppDialog`, `useConfirm` and `useToast` cover most needs.
3. **One primary action per task.** Everything else is `gray` or `text`.
4. **Ember is a signal, not a paint.** It marks the brand, focus, live activity and the current place. It is never body text, never a large fill and never an error.
5. **Check the living reference in both schemes** after changing a token or a shared component.
