# The motion effects library (`fx.js`)

Every effect is a pure function of time that returns a `Node` tree: `{key, tag?, style, text?, svg?, src?, time?, draw?, children?}`.
Draw it with `StudioFx.render(stage, node)` on every frame, then `await StudioFx.ready(stage)` before capturing.
Every effect takes `env = {w, h, brand, footage?, screen?, logo?}`: `brand` is `film-brand.json` from the design system. On a flat brand
(no gradients) effects draw their hard-edged variants. Transitions take `{from, to, p, env}` (two Node trees and progress 0..1).
The library is a set of capabilities, never a checklist: use what serves the shot, combine, or build your own.

## Transitions between shots

### 1. Hard cut on the beat (`cut-on-beat`)

Plain hard cuts that land on the music's beats, with no punch-in by default (the next point within an act). `shotOnBeat(beats, t)` says which shot shows; `punch` (or `beatPunch(since)`) adds an optional short punch-in.

- Call: `cutOnBeat({from, to, p, env, at?: 0.5, punch?: 0, span?: 0.12}); shotOnBeat(beats, t) -> {index, since, beat}; beatPunch(since, amount?: 0.06) -> scale`
- Flat brand: Same (a cut has no style).
- Example (the demo, 1.8 s):

```js
(t, env) => {
      const shots = [demoScene("s0", env, "Before", "light"), footOr(env, 1, demoScene("s1", env, "Now", "dark")), demoScene("s2", env, "After", "brand"), footOr(env, 2, demoScene("s3", env, "Next", "dark"))];
      const { index } = shotOnBeat([0.4, 0.8, 1.2], t);
      return layer("cutdemo", [frame(`shot${index}`, shots[index])]);
    }
```

### 2. Glitch / RGB split (`glitch-slices`)

The frame tears into horizontal slices that jump sideways with colour fringes; slices of the next shot flicker through, then it snaps clean onto the next shot.

- Call: `glitchSlices({from, to, p, env, seed?: 7, intensity?: 1})`
- Flat brand: Same: the fringes are offset copies tinted in the brand's primary and light tone, and the digital blocks are hard-edged; no scanline glow.
- Example (the demo, 1.4 s):

```js
(t, env) => glitchSlices({ ...demoPair(t, env, 0.9, 0.25), env })
```

### 3. TV static flash (`static-flash`)

Static fills the frame, flashes to a solid white (or the brand colour), and the next shot lands under the flash.

- Call: `staticFlash({from, to, p, env, flash?: "white" | "brand", seed?: 3})`
- Flat brand: The static is hard square blocks in the brand's colours (no fine grain); the flash is a solid colour.
- Example (the demo, 1.4 s):

```js
(t, env) => staticFlash({ ...demoPair(t, env, 1, 0.2), from: footOr(env, 1, demoScene("from", env, "Before", "light")), env })
```

### 4. Whip with motion blur (`whip-pan`)

Both shots on one strip whip past with a directional motion-blur trail at full speed and land sharp on the next shot.

- Call: `whipPan({from, to, p, env, direction?: "left" | "right" | "up" | "down"})`
- Flat brand: Same (motion blur is motion, not decoration).
- Example (the demo, 1.2 s):

```js
(t, env) => whipPan({ ...demoPair(t, env, 0.7, 0.25), env, direction: "left" })
```

### 5. Zoom blur dissolve (`zoom-blur`)

The outgoing scene's cards rush toward the viewer in a stagger with a zoom blur, the scene clears, and the next one comes in from behind, sharpening. Old out, then new in.

- Call: `zoomBlur({from, to, p, env, pieces?: [{x, y, w, h}]})`
- Flat brand: Same (blur is motion).
- Example (the demo, 1.4 s):

```js
(t, env) => {
      const c = cardsScene("from", env, "Before");
      return zoomBlur({ from: c.node, to: demoScene("to", env, "After", "brand"), p: progress(t, 0.2, 1), env, pieces: c.rects });
    }
```

### 6. Zoom-through into an object (`zoom-through`)

A brand-coloured object (a sparkle star by default) pops into the shot with a window in it; the camera flies into it and comes out in the next scene.

- Call: `zoomThrough({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "tile" | "circle", at?: {x, y}, size?, color?})`
- Flat brand: Same: a solid, hard-edged object.
- Example (the demo, 1.5 s):

```js
(t, env) => zoomThrough({ ...demoPair(t, env, 1.2, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env, shape: "star4" })
```

### 7. Shape mask reveal (`shape-reveal`)

The next shot appears through a growing, turning shape (4-point star by default), a brand-coloured band of the same shape leading its edge; grows on the standard easing. For a launch reveal use `shape: "circle"`.

- Call: `shapeReveal({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "circle" | "square" | "tile", at?: {x, y}, turn?: 45, color?})`
- Flat brand: Same: hard edges and a solid band.
- Example (the demo, 1.3 s):

```js
(t, env) => shapeReveal({ ...demoPair(t, env, 1, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env })
```

### 8. Binocular / circle mask (`binocular`)

Footage seen through two circles over a wall of big repeated type; the circles open and drift, then grow until the footage fills the frame.

- Call: `binocular({p, env, src?, to?, word?: "Focus", circles?: 2, time?})`
- Flat brand: Same: solid and outlined type, hard circles with a solid ring.
- Needs footage or stills (`env.footage`).
- Example (the demo, 2.4 s):

```js
(t, env) => binocular({ p: progress(t, 0, 2.4), env, word: "Focus" })
```

### 9. Iris / circle expand (`iris`)

A circle grows from a point until it fills the frame and opens the next scene, a brand-coloured ring leading its edge (standard easing: quick open, soft landing at the corners).

- Call: `iris({from, to, p, env, at?: {x, y}, ring?: true})`
- Flat brand: Same: a hard-edged circle and a solid ring (no glow).
- Example (the demo, 1.6 s):

```js
(t, env) => iris({ ...demoPair(t, env), env, at: { x: env.w * 0.5, y: env.h * 0.5 } })
```

### 10. Colour bloom wipe (`color-bloom`)

A blob of brand colour blooms from a point until it fills the frame (standard easing), then the next scene's content rises onto it (emphasized decelerate).

- Call: `colorBloom({from, to, p, env, at?: {x, y}, color?, seed?})`
- Flat brand: A hard-edged organic blob in a solid colour (no blur or glowing core).
- Example (the demo, 1.5 s):

```js
(t, env) => colorBloom({ ...demoPair(t, env, 1.2, 0.15), env })
```

### 11. Curved-shape sweep (`curve-sweep`)

Large curved bands sweep across (a light brand tint, then the primary) on the standard easing, and the last carries the next scene in behind its curved edge.

- Call: `curveSweep({from, to, p, env, direction?: "right" | "left" | "up" | "down", bulge?: 0.22})`
- Flat brand: Same: solid, hard-edged bands.
- Example (the demo, 1.4 s):

```js
(t, env) => curveSweep({ ...demoPair(t, env, 1.1, 0.15), env })
```

### 12. Push / slide (`push-slide`)

Shared axis X/Y: the whole layout slides out as the next slides in on the standard easing (a sequence of steps or proof points). The outgoing scene clears the edge (102%) so no sliver lingers; whole-pixel positions; the last frame is the next scene alone. No blur by default; `blur: true` adds a light motion blur at full speed.

- Call: `pushSlide({from, to, p, env, direction?: "left" | "right" | "up" | "down", blur?: false})  // about dur("long2")`
- Flat brand: Same (no blur by default on any brand).
- Example (the demo, 1.2 s):

```js
(t, env) => pushSlide({ ...demoPair(t, env, dur("long2"), 0.15), env, direction: "left" })
```

### 13. Corner panel expand (`corner-expand`)

A brand-coloured panel with a big rounded leading corner grows from one corner to cover the frame; the next scene follows it out of the same corner.

- Call: `cornerExpand({from, to, p, env, corner?: "bl" | "br" | "tl" | "tr", color?})`
- Flat brand: Same: a solid panel.
- Example (the demo, 1.4 s):

```js
(t, env) => cornerExpand({ ...demoPair(t, env, 1.1, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env, corner: "bl" })
```

### 14. Split screen / colour blocks (`split-blocks`)

The frame divides into a footage panel and brand-colour blocks that slide in, rearrange once, and the next scene grows out of the last block.

- Call: `splitBlocks({from, to, p, env, src?, time?})`
- Flat brand: Same: solid blocks.
- Needs footage or stills (`env.footage`).
- Example (the demo, 2.4 s):

```js
(t, env) => splitBlocks({ ...demoPair(t, env, 2.1, 0.15), env })
```

### 15. Grid collage (`grid-collage`)

The outgoing shot shrinks into one tile of a grid of footage tiles, the rows slide past each other, and the next scene grows out of a tile.

- Call: `gridCollage({from, to, p, env, sources?: [src, ...], time?, seed?})`
- Flat brand: Same: solid tile gaps on the brand's dark ground.
- Needs footage or stills (`env.footage`).
- Example (the demo, 2.6 s):

```js
(t, env) => gridCollage({ ...demoPair(t, env, 2.3, 0.15), env })
```

### 16. Match cut on position (`match-cut`)

Container transform: the outgoing shot's main shape stays in place while the scenes swap around it (standard easing), morphing to the next shot's shape, size and colour on the emphasized path; the plain-cut swap has no punch-in.

- Call: `matchCut({from, to, p, env, rect: {x, y, w, h}, toRect?, color?, toColor?, radius?, toRadius?, swap?: "push" | "cut"})`
- Flat brand: Same: solid shape (a shadow only where the brand allows dialog shadows).
- Example (the demo, 1.5 s):

```js
(t, env) => {
      const s = env.h * 0.34;
      const rect = { x: env.w * 0.27 - s / 2, y: env.h / 2 - s / 2, w: s, h: s };
      const s2 = env.h * 0.42;
      return matchCut({
        from: besideScene("from", env, "Before", "light"),
        to: besideScene("to", env, "After", "dark"),
        p: progress(t, 0.15, 1.2),
        env,
        rect,
        toRect: { x: env.w * 0.27 - s2 / 2, y: env.h / 2 - s2 / 2, w: s2, h: s2 },
        toRadius: env.brand.radius * 3,
        toColor: emphasis(env.brand, true)
      });
    }
```

### 17. Light flash / flare (`light-flash`)

The outgoing shot overexposes into a white bloom crossed by an anamorphic flare, and the next shot comes out of the light.

- Call: `lightFlash({from, to, p, env, flare?: true, color?: "white" | "brand", at?: {x, y}})`
- Flat brand: A solid white (or brand) flash covers the cut: no flare, bloom or overexposure.
- Example (the demo, 1.3 s):

```js
(t, env) => lightFlash({ ...demoPair(t, env, 0.9, 0.2), from: footOr(env, 1, demoScene("from", env, "Before", "light")), env })
```

### 18. Radial streak tunnel (`radial-tunnel`)

The outgoing shot rushes into the centre as speed lines radiate outward, and the next shot bursts out of the vanishing point.

- Call: `radialTunnel({from, to, p, env, at?: {x, y}, count?: 170, seed?})`
- Flat brand: Solid hard lines on the brand's dark ground, no fading tails or centre glow.
- Example (the demo, 1.4 s):

```js
(t, env) => radialTunnel({ ...demoPair(t, env, 1.1, 0.15), env })
```

### 19. UI element becomes the frame (`ui-to-frame`)

Container transform: a UI element (here a search field) lifts, grows to fill the frame on the emphasized easing and becomes the next scene.

- Call: `uiToFrame({from, to, p, env, rect: {x, y, w, h}, radius?, color?, label?})`
- Flat brand: Same (the lift shadow only where the brand allows dialog shadows).
- Example (the demo, 1.5 s):

```js
(t, env) => {
      const s = searchScene("from", env, "Ask anything");
      return uiToFrame({ from: s.node, to: demoScene("to", env, "After", "brand"), p: progress(t, 0.15, 1.2), env, rect: s.rect, label: "Ask anything" });
    }
```

### 20. No cut: continuous camera (`continuous-camera`)

One large canvas filmed by a camera that glides between stops (standard easing, zooming out mid-move), with no cuts.

- Call: `continuousCamera({scene, size: {w, h}, waypoints: [{t, x, y, scale, dip?}], t, env}); cameraAt(waypoints, t, env) -> {x, y, scale, transform}`
- Flat brand: Same.
- Example (the demo, 3 s):

```js
(t, env) => {
      const c = cameraCanvas(env);
      const [a, b2, c3] = c.centres;
      return continuousCamera({ scene: c.node, size: c.size, env, t, waypoints: [
        { t: 0, ...a, scale: 1 },
        { t: 0.3, ...a, scale: 1 },
        { t: 1.3, ...b2, scale: 1, dip: 0.35 },
        { t: 1.7, ...b2, scale: 1 },
        { t: 2.7, ...c3, scale: 1, dip: 0.35 }
      ] });
    }
```

### 68. Shared axis Z (deeper / back out) (`shared-axis-z`)

Going deeper into something or coming back out: scale and fade together. A scene's ground comes from its root node's background (else the brand's): it stays full-frame (crossfading when the two differ) and only the content scales, so nothing reads as a card. "in": the old content grows to 1.06 as it fades out over the first 35%, the new content grows from 0.92 as it fades in; "out" mirrors it. The two scenes' contents are never on screen together.

- Call: `sharedAxisZ({from, to, p, env, direction?: "in" | "out", ground?})  // about dur("long2") to dur("long4")`
- Flat brand: Same: a plain fade and scale over the brand's solid ground (no blur, no glow).
- Example (the demo, 2.6 s):

```js
(t, env) => {
      const deep = demoScene("deep", env, "Details", "brand");
      const top = demoScene("top", env, "Overview", "light");
      return t < 1.3 ? sharedAxisZ({ from: top, to: deep, p: progress(t, 0.25, dur("long4")), env, direction: "in" }) : sharedAxisZ({ from: deep, to: top, p: progress(t, 1.55, dur("long4")), env, direction: "out" });
    }
```

### 69. Fade through (`fade-through`)

Changing topic with no shared element: the old scene fades out fully (emphasized accelerate, gone by 40%), then the new one fades in while growing from 0.92 to full size (emphasized decelerate). No ghosting: the two never overlap.

- Call: `fadeThrough({from, to, p, env, ground?})  // about dur("long2")`
- Flat brand: Same: a plain fade over the brand's solid ground.
- Example (the demo, 1.5 s):

```js
(t, env) => fadeThrough({ ...demoPair(t, env, dur("long4"), 0.3), env })
```

## Type animations

### 21. Typing with a caret (`type-caret`)

Letters appear one by one behind a blinking caret, with uneven keystroke timing and short pauses after punctuation. The line keeps its final layout, so nothing shifts while it types. `typingTimes` gives each keystroke's second for sound sync.

- Call: `typeCaret({text, t, env, start?: 0, cps?: 15, seed?, caret?: true, caretColor?, size?, color?, weight?, x?, y?, align?}); typingTimes(text, {start, cps, seed}) -> seconds[]`
- Flat brand: Same: solid caret bar, crisp letter entrances (emphasized decelerate; the caret leaves on emphasized accelerate).
- Example (the demo, 3.2 s):

```js
(t, env) => ground("bg", env, "light", [typeCaret({ text: "Ask anything. Get answers.", t, env, start: 0.2, size: 112 })])
```

### 22. Delete and retype (`retype`)

A word is backspaced letter by letter at key-repeat speed and a new word is typed in its place, like a live edit; the rest of the line stays. `mode: "select"` selects the word and types over it.

- Call: `retype({from, to, t, env, prefix?, suffix?, start?: 0.6, cps?: 13, mode?: "backspace" | "select", highlight?: true, size?, x?, y?, align?})`
- Flat brand: Same: solid caret and a solid selection tint.
- Example (the demo, 3 s):

```js
(t, env) => ground("bg", env, "light", [retype({ prefix: "Build ", from: "slower", to: "faster", suffix: " together.", t, env, start: 0.6, size: 120 })])
```

### 23. One-word swap (`word-swap`)

One word cycles every 0.3-0.5 s, each new word rolling up into a clipped slot whose width eases to fit, while the rest of the line stays and re-centres smoothly.

- Call: `wordSwap({words, rest?, t, env, start?: 0, interval?: 0.42, position?: "start" | "end", loop?: false, wordColor?, size?, x?, y?, align?})`
- Flat brand: Same: solid emphasis colour for the changing word.
- Example (the demo, 2.4 s):

```js
(t, env) => ground("bg", env, "light", [wordSwap({ words: ["Search", "Sort", "Share", "Ask"], rest: "your data.", t, env, start: 0.15, interval: 0.45, size: 140 })])
```

### 24. Vertical scrolling list (`scroll-list`)

A list rolls through a highlighted centre line one item at a time; neighbours shrink and fade with distance, and an optional fixed prefix completes the sentence.

- Call: `scrollList({items, t, env, prefix?, start?: 0, step?: 0.62, move?: 0.42, visible?: 2, loop?: true, band?: true, size?, x?, y?, align?})`
- Flat brand: Same: a solid tinted band behind the centre item.
- Example (the demo, 3.2 s):

```js
(t, env) => ground("bg", env, "light", [scrollList({ prefix: "Ask about", items: ["pricing", "renewals", "objections", "next steps", "churn risk", "follow-ups"], t, env, step: 0.6, size: 96 })])
```

### 25. Scrolling question wall (`question-wall`)

Chat-like questions scroll up the frame in staggered pills, each with a tiny round avatar cut from the footage and inline dots (a typing indicator on some rows); rows pop in at the bottom and fade near the edges.

- Call: `questionWall({lines, t, env, speed?: 120, size?: 50, seed?, tone?: "soft" | "light" | "dark"})`
- Flat brand: Same: solid pills and dots (card shadows only when the brand allows them).
- Needs footage or stills (`env.footage`).
- Example (the demo, 4 s):

```js
(t, env) => questionWall({ lines: QUESTIONS, t, env })
```

### 26. Scattered words that gather (`gather-words`)

Words pop up one by one at scattered spots, tilted and sized differently and drifting, then spring together into one line.

- Call: `gatherWords({words, t, env, start?: 0, popSpan?, gatherAt?, accent?: index, seed?, size?, x?, y?, align?})`
- Flat brand: Same (solid colours only).
- Example (the demo, 2.8 s):

```js
(t, env) => ground("bg", env, "light", [gatherWords({ words: ["Every", "answer", "in", "one", "place."], accent: 1, t, env, start: 0.1, size: 120 })])
```

### 27. Blur-to-focus type (`blur-focus`)

Huge blurred letters sharpen and shrink into the line one after another, spread apart while large so they never smear together.

- Call: `blurFocus({text, t, env, start?: 0, span?, dur?: 0.9, from?: 3.4, size?, color?, x?, y?, align?})`
- Flat brand: No blur: each huge letter arrives as a primary outline and fills solid as it lands.
- Example (the demo, 2.4 s):

```js
(t, env) => ground("bg", env, "dark", [blurFocus({ text: "Built for focus.", t, env, start: 0.1, color: env.brand.surface, size: 160 })])
```

### 28. Letter scatter (`letter-scatter`)

Letters fly in from scattered positions, spinning and scaling, and land in the line; or fly apart from it. Directions: random, explode, up, down, left, right.

- Call: `letterScatter({text, t, env, mode?: "in" | "out", direction?: "random" | "explode" | "up" | "down" | "left" | "right", start?, dur?: 1.1, seed?, size?, x?, y?, align?})`
- Flat brand: Same (solid letters).
- Example (the demo, 3 s):

```js
(t, env) => ground("bg", env, "light", [t < 1.9 ? letterScatter({ text: "Build faster", t, env, mode: "in", start: 0.05, size: 170 }) : letterScatter({ text: "Build faster", t, env, mode: "out", direction: "explode", start: 1.9, size: 170 })])
```

### 29. Type bursts into objects (`type-burst`)

A big word filled with footage bursts into many small tiles that fly apart in 3D, spinning and rounding into little cards in the brand's colours.

- Call: `typeBurst({text, t, env, start?: 0, burstAt?: start + 1.2, footage?, seed?, size?, y?})`
- Flat brand: Letters in solid primary instead of footage; tiles stay hard-edged solid pieces in primary, accent and deep.
- Needs footage or stills (`env.footage`).
- Example (the demo, 3 s):

```js
(t, env) => ground("bg", env, "light", [typeBurst({ text: "Break it down", t, env, start: 0.1, burstAt: 1.3 })])
```

### 30. Text multiplies into a table (`text-table`)

Typed text in one row duplicates down into spreadsheet rows (row numbers, grid lines, status chips filling in), then the table tilts back into perspective.

- Call: `textTable({text, t, env, rows?: 7, start?: 0, dupAt?, tiltAt?, cells?: string[], status?: "Done", header?: [a, b, c], size?: 44})`
- Flat brand: Same: solid grid and chips (dialog shadow only when the brand allows it).
- Example (the demo, 4.2 s):

```js
(t, env) => ground("bg", env, "soft", [textTable({ text: "Summarise this call", t, env, start: 0.15, rows: 6, size: 54 })])
```

### 31. Repeated echo stack (`echo-stack`)

The same word repeated in stacked lines: one solid copy in the middle, outline copies sliding out above and below, each fainter, with a gentle wave.

- Call: `echoStack({text, t, env, copies?: 3, dir?: "both" | "up" | "down", skew?: 0, start?, outlineColor?, size?, color?, x?, y?, align?})`
- Flat brand: Same: outlines are hard strokes.
- Example (the demo, 2.6 s):

```js
(t, env) => ground("bg", env, "dark", [echoStack({ text: "Ship faster", t, env, start: 0.1, color: env.brand.surface, outlineColor: env.brand.surface, size: 170 })])
```

### 32. Outline to filled type (`outline-to-fill`)

Rows of the word repeated as outlines glide sideways in alternate directions and line up; the other rows fold into the middle and the centre word fills solid with a wipe.

- Call: `outlineToFill({text, t, env, rows?: 5, start?: 0, resolveAt?: start + 1.4, fillColor?, size?, color?})`
- Flat brand: Same: hard outlines and a solid fill wipe.
- Example (the demo, 3 s):

```js
(t, env) => ground("bg", env, "light", [outlineToFill({ text: "Build faster", t, env, resolveAt: 1.3, fillColor: env.brand.primary, size: 150 })])
```

### 33. Random letter reveal (`random-reveal`)

Letters pop in one at a time in a seeded random order, each with a small scale pop and a flash of the emphasis colour that settles to the text colour.

- Call: `randomReveal({text, t, env, start?: 0, span?, seed?, style?: "pop" | "fade", flash?: true, size?, x?, y?, align?})`
- Flat brand: Same (solid colours).
- Example (the demo, 2.4 s):

```js
(t, env) => ground("bg", env, "light", [randomReveal({ text: "Your data, answered.", t, env, start: 0.1, size: 130 })])
```

### 34. Accent word (`accent-word`)

The words rise into place behind a mask (emphasized decelerate); one word arrives last in a different colour (a brand gradient sliding across it), with a very small pop and an underline drawing in on the standard easing.

- Call: `accentWord({text, accent: index | word, t, env, start?: 0, brandMoment?: false, underline?: true, size?, x?, y?, align?})`
- Flat brand: The accent word is the solid emphasis colour (no gradient); the underline stays a solid bar.
- Example (the demo, 2.6 s):

```js
(t, env) => ground("bg", env, "light", [accentWord({ text: "Answers in seconds, not days.", accent: "seconds", t, env, start: 0.1, size: 112 })])
```

### 35. Highlight band sweep (`highlight-band`)

A colour band slides in under a phrase (standard easing) and the phrase turns to the band's readable colour exactly where the band has passed; `style: "marker"` draws a lower highlighter stroke instead.

- Call: `highlightBand({text, highlight, t, env, start?: 0.3, dur?: 0.55, style?: "block" | "marker", bandColor?, brandMoment?, size?, x?, y?, align?})`
- Flat brand: Same: a hard-edged solid band.
- Example (the demo, 2.2 s):

```js
(t, env) => ground("bg", env, "light", [highlightBand({ text: "Know what every customer needs.", highlight: "every customer", t, env, start: 0.5, size: 100 })])
```

### 36. Big numbered chapters (`chapter`)

A huge numeral ("01.") rolls up digit by digit like an odometer (emphasized decelerate), its dot settles in without a bounce, a rule draws in and the chapter title rises beside it; the next chapter rolls the digits on and swaps the title. Only for films with 3 or more proof points.

- Call: `chapter({n, title, t, env, start?: 0, from?, fromTitle?, kicker?, size?, x?, y?, tone?: "light" | "dark"})`
- Flat brand: Numerals in solid primary instead of a gradient.
- Example (the demo, 3.4 s):

```js
(t, env) => ground("bg", env, "light", [t < 1.9 ? chapter({ n: 1, title: "The problem", t, env, start: 0.1 }) : chapter({ n: 2, from: 1, title: "The fix", fromTitle: "The problem", t, env, start: 1.9 })])
```

### 37. Labels over footage (`tracked-labels`)

Footage with a slow push-in and bold labels pinned to people or objects in it: a ringed dot, a stem growing out and a pill popping in; pins follow keyframes and the camera move.

- Call: `trackedLabels({labels: [{text, at?: {x, y}, keys?: [{t, x, y}], side?: "up" | "down" | "left" | "right", start?, strong?}], t, env, footage?, time?, push?: 0.08, focus?, seconds?: 4, size?: 52, dim?})`
- Flat brand: Same: solid dots, stems and pills; the pulse is a hard ring.
- Needs footage or stills (`env.footage`).
- Example (the demo, 3.6 s):

```js
(t, env) => trackedLabels({ t, env, seconds: 3.6, focus: { x: env.w * 0.6, y: env.h * 0.55 }, labels: [
      { text: "On a live call", at: { x: env.w * 0.6, y: env.h * 0.62 }, side: "right", strong: true, start: 0.3 },
      { text: "Customer history", at: { x: env.w * 0.24, y: env.h * 0.3 }, side: "down", start: 0.8 }
    ] })
```

### 38. Text on a 3D surface (`ribbon-3d`)

Text runs around a turning 3D ribbon: each glyph rotated and pushed out onto a spinning cylinder (shaded faces, a darker inside), or along a ribbon that rolls in depth (`shape: "wave"`).

- Call: `ribbon3d({text, t, env, shape?: "cylinder" | "wave", radius?, spin?: 32, tilt?: -14, separator?: "  ·  ", band?: true, start?, size?: 72, color?, x?, y?})`
- Flat brand: Same: the band's faces are solid shades (hard facets), no gloss.
- Example (the demo, 4 s):

```js
(t, env) => ground("bg", env, "light", [ribbon3d({ text: "Build faster", t, env, size: 72 })])
```

### 70. Masked line reveal (`line-reveal`)

The main headline move: each line rises from behind a mask, one after another (emphasized decelerate, about 120 ms apart), and can rise out again the same way. Lines of 6 words or fewer read best.

- Call: `lineReveal({lines: string[], t, env, start?: 0, stagger?: ms(120), riseDur?: dur("long2"), out?: seconds, outDur?: dur("medium4"), size?, color?, weight?: 700, body?, x?, y?, align?})`
- Flat brand: Same: solid type in the brand's display font, a hard mask edge.
- Example (the demo, 3.2 s):

```js
(t, env) => ground("bg", env, "light", [lineReveal({ lines: ["Every call reviewed.", "Every answer found.", "In one place."], t, env, start: 0.15, out: 2.4, size: 112 })])
```

## Product UI animations

### 39. Chat typing and streaming (`chat-stream`)

A chat window: the question is typed into the input with a caret, sent with a button dip, lands as a bubble, three dots think, then the answer streams in word by word.

- Call: `chatStream({t, env, question, answer, history?: [{from, text}], title?, placeholder?, start?: 0.3, cps?: 24, wps?: 7, x?, y?, w?, h?})`
- Flat brand: Same: solid bubbles and a solid caret; no glows. Bubbles and the window settle in without a bounce.
- Example (the demo, 6 s):

```js
(t, env) => demoBackdrop(env, [chatStream({
      t,
      env,
      title: "Assistant",
      question: "Which region grew fastest last month?",
      answer: "North grew fastest: revenue rose 18% on more repeat orders, while South held steady.",
      start: 0.4
    })])
```

### 40. Thinking states (`thinking-steps`)

Status lines appear one after another (settle spring, no bounce); the working line shimmers beside a spinner and turns into a check as the next begins.

- Call: `thinkingSteps({t, env, steps: string[], start?: 0.2, each?: 0.9, title?, x?, y?, w?})`
- Flat brand: The shimmer is a hard-edged band of the primary colour sweeping through the letters (clip, no gradient).
- Example (the demo, 4.4 s):

```js
(t, env) => demoBackdrop(env, [thinkingSteps({ t, env, title: "Working on it", steps: ["Reading the question", "Gathering information", "Comparing results", "Writing the answer"] })])
```

### 41. Cards build in with stagger (`cards-build`)

List items or cards build in one after another with a small stagger (40 ms stretched, from the motion tokens): they rise and fade in on the settle spring, almost no overshoot, in a list or a grid.

- Call: `cardsBuild({t, env, items: [{title, detail?, value?, icon?}], start?: 0.2, span?: seconds over which to spread them (default: staggerStep() apart), columns?: 1, x?, y?, w?, cardH?: 150, gap?: 24})`
- Flat brand: Same: solid cards; shadows only where the brand allows.
- Example (the demo, 2.4 s):

```js
(t, env) => demoBackdrop(env, [cardsBuild({ t, env, items: [
      { title: "North", detail: "12 new leads", value: "+18%", icon: "chart" },
      { title: "South", detail: "9 new leads", value: "+11%", icon: "users" },
      { title: "East", detail: "7 new leads", value: "+6%", icon: "mail" },
      { title: "West", detail: "4 new leads", value: "+2%", icon: "calendar" }
    ] })])
```

### 42. List collapses into an action (`list-collapse`)

A list of items folds into one button showing the action; the cursor presses it and it turns into a check with the done label.

- Call: `listCollapse({t, env, items: string[], action, done, start?: 0.2, collapseAt?, pressAt?, cursor?: true, x?, y?, w?})`
- Flat brand: Same: solid fills, a hard ripple ring.
- Example (the demo, 4.4 s):

```js
(t, env) => demoBackdrop(env, [listCollapse({
      t,
      env,
      items: ["Follow up with North", "Send pricing to South", "Book a review with East"],
      action: "Create 3 tasks",
      done: "3 tasks created"
    })])
```

### 43. Button press and state change (`button-press`)

The cursor glides in (standard easing) and presses a button (scale dip, ripple inside); the button turns to the success colour and widens on the settle spring as its label changes to a check and the new state.

- Call: `buttonPress({t, env, label, doneLabel, at?: 1.0, x?, y?, size?: 44, cursor?: true, from?: {x, y}, doneColour?})`
- Flat brand: The ripple is a solid tint circle; no glow.
- Example (the demo, 2.8 s):

```js
(t, env) => {
      const b = env.brand;
      return demoBackdrop(env, [
        panel("card", b, { left: px(env.w / 2 - 520), top: px(env.h / 2 - 260), width: "1040px", height: "520px", padding: "60px 64px", display: "flex", flexDirection: "column" }, [
          words("t", b, "Weekly summary", 56, { weight: 700 }),
          words("d", b, "Ready to send to the team", 36, { body: true, weight: 500, color: b.muted }, { marginTop: "18px" })
        ]),
        buttonPress({ t, env, label: "Send", doneLabel: "Sent", at: 1.1, x: env.w / 2, y: env.h / 2 + 110 })
      ]);
    }
```

### 44. Gauge and number count-up (`gauge-count`)

A dial sweeps round while the number in its middle counts up (emphasized decelerate: fast, then a long settle); plain count-up figures (prefix, suffix, decimals, separators) for stat rows.

- Call: `gauge({t, env, value, max?: 100, start?, dur?: 1.6, format?: {prefix, suffix, decimals, separator, point}, label?, x?, y?, size?: 560}); countUp({t, env, value, key?, from?, start?, dur?, format?, size?, label?, x?, y?, align?})`
- Flat brand: The arc is solid primary with a hard head dot (no gradient, no halo).
- Example (the demo, 2.6 s):

```js
(t, env) => demoBackdrop(env, [
      gauge({ t, env, value: 87, label: "Quality score", x: env.w * 0.33, y: env.h * 0.5, size: 600 }),
      countUp({ key: "calls", t, env, value: 1284, label: "Calls reviewed", x: env.w * 0.6, y: env.h * 0.36, align: "left", start: 0.35 }),
      countUp({ key: "revenue", t, env, value: 48.2, format: { prefix: "$", suffix: "k", decimals: 1 }, label: "Revenue", x: env.w * 0.6, y: env.h * 0.64, align: "left", start: 0.5, colour: env.brand.primary })
    ])
```

### 45. Charts drawing on (`chart-draw`)

A chart panel whose lines draw left to right on the standard easing, the main series as a filled area with a dot and a value tag riding its head.

- Call: `chartDraw({t, env, series: [{values, label?, colour?}], labels?, kind?: 'area'|'line', start?, dur?: 1.8, title?, format?, x?, y?, w?, h?, min?, max?})`
- Flat brand: The area is a solid tint (no fade), the head dot has no halo.
- Example (the demo, 2.8 s):

```js
(t, env) => demoBackdrop(env, [chartDraw({ t, env, series: DEMO_SERIES, labels: MONTHS, title: "Revenue by month", format: { prefix: "$", suffix: "k" } })])
```

### 46. Macro zoom on one control (`macro-zoom`)

The camera pushes into one control of a screen on the emphasized path until it fills the frame, and a focus ring settles around it without a bounce.

- Call: `macroZoom({t, env, scene: Node, rect: {x, y, w, h}, start?: 0.3, dur?: 1.4, fill?: 0.62, ring?: true})`
- Flat brand: Same: a solid ring.
- Example (the demo, 2.8 s):

```js
(t, env) => {
      const d = demoDashboard(demoEnv(env));
      return fitDemo(env, macroZoom({ t, env: demoEnv(env), scene: d.node, rect: d.button }));
    }
```

### 47. Zoom in, then pull back (`zoom-pull-back`)

Starts close on a detail, drifting in, then pulls back on the standard easing to reveal the whole screen.

- Call: `zoomPullBack({t, env, scene: Node, rect: {x, y, w, h}, start?: 0, hold?: 0.9, dur?: 1.3, fill?: 0.7})`
- Flat brand: Same (a camera move only).
- Example (the demo, 2.8 s):

```js
(t, env) => {
      const d = demoDashboard(demoEnv(env));
      return fitDemo(env, zoomPullBack({ t, env: demoEnv(env), scene: d.node, rect: d.cards[0] }));
    }
```

### 48. Panel tilted in 3D (`panel-tilt`)

A UI panel turns in perspective from a steep tilt toward the viewer while the camera dollies in, then keeps drifting.

- Call: `panelTilt({t, env, panel: Node, w, h, start?: 0, dur?: 2.2, from?: {rx, ry, r}, to?: {rx, ry, r}, dolly?: 380, x?, y?})`
- Flat brand: No floor reflection; the panel is solid.
- Example (the demo, 3 s):

```js
(t, env) => demoBackdrop(env, [panelTilt({
      t,
      env,
      w: 1240,
      h: 720,
      panel: chartDraw({ t, env, series: DEMO_SERIES, labels: MONTHS, title: "Revenue by month", format: { prefix: "$", suffix: "k" }, x: 0, y: 0, w: 1240, h: 720, start: 0.5 })
    })])
```

### 49. Camera follows the cursor (`camera-follow`)

The cursor glides across a screen and clicks a card while the camera pushes in and follows it (standard easing); the card changes state.

- Call: `cameraFollow({t, env, scene: Node | (t) => Node, path: [{t, x, y, click?}], zoom?: 1.7, lag?: 0.3})`
- Flat brand: Same: a hard ripple ring.
- Example (the demo, 3.6 s):

```js
(t, env) => {
      const e = demoEnv(env);
      const d = demoDashboard(e);
      const c = d.cards[1];
      const r = d.rows[1];
      const path = [{ t: 0.3, x: 1500, y: 960 }, { t: 1.4, x: c.x + c.w * 0.5, y: c.y + c.h * 0.55, click: true }, { t: 2.6, x: r.x + r.w * 0.3, y: r.y + r.h * 0.5, click: true }, { t: 3.4, x: r.x + r.w * 0.45, y: r.y + r.h * 1.1 }];
      return fitDemo(env, cameraFollow({ t, env: e, path, zoom: 1.65, scene: (tt) => demoDashboard(e, 99, tt >= 2.6 ? 11 : tt >= 1.4 ? 1 : -1).node }));
    }
```

### 50. Custom pointer (`custom-pointer`)

A brand-coloured rounded-triangle pointer with a name tag glides to targets along curves, leaning into its motion, and presses each one.

- Call: `pointer({t, env, path: [{t, x, y, click?}], label?, size?: 64, colour?})`
- Flat brand: Same: a solid pointer and a hard ring.
- Example (the demo, 3.6 s):

```js
(t, env) => {
      const b = env.brand;
      const opts = ["Draft", "Review", "Publish"];
      const xs = [env.w * 0.25, env.w * 0.5, env.w * 0.75];
      const path = [
        { t: 0.2, x: env.w * 0.15, y: env.h * 0.85 },
        { t: 0.9, x: xs[0] + 40, y: env.h * 0.5 + 20, click: true },
        { t: 1.9, x: xs[1] + 40, y: env.h * 0.5 + 20, click: true },
        { t: 2.9, x: xs[2] + 40, y: env.h * 0.5 + 20, click: true }
      ];
      const hit = path.filter((p) => p.click && t >= p.t).length;
      return demoBackdrop(env, [
        ...opts.map((o, i) => panel(
          `o${i}`,
          b,
          {
            left: px(xs[i] - 230),
            top: px(env.h / 2 - 110),
            width: "460px",
            height: "220px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            background: i < hit ? softColour(b) : b.surface,
            border: `${i < hit ? 4 : 2}px solid ${i < hit ? b.primary : lineColour(b)}`
          },
          [words("t", b, o, 44, { weight: 600, color: i < hit ? b.primary : b.ink })]
        )),
        pointer({ t, env, path, label: "Ana" })
      ]);
    }
```

### 51. Connector lines drawing (`connector-lines`)

Workflow nodes or name tags pop in, then curved lines draw between them one after another, a pulse travelling each finished line.

- Call: `connectors({t, env, nodes: [{id, x, y, label, icon?, initials?}], links: [{from, to}], start?, nodeSpan?: 0.6, linkDur?: 0.55, linkGap?: 0.25, vertical?})`
- Flat brand: Same: solid lines and a hard pulse dot.
- Example (the demo, 3.6 s):

```js
(t, env) => {
      const W = env.w;
      const H = env.h;
      return demoBackdrop(env, [connectors({ t, env, nodes: [
        { id: "a", x: W * 0.16, y: H * 0.5, label: "New lead", icon: "inbox" },
        { id: "b", x: W * 0.43, y: H * 0.5, label: "Qualify", icon: "search" },
        { id: "c", x: W * 0.72, y: H * 0.26, label: "Book a call", icon: "calendar" },
        { id: "d", x: W * 0.72, y: H * 0.74, label: "Send email", icon: "mail" },
        { id: "e", x: W * 0.43, y: H * 0.18, label: "Ana", initials: "AN" }
      ], links: [{ from: "a", to: "b" }, { from: "b", to: "c" }, { from: "b", to: "d" }, { from: "e", to: "b" }] })]);
    }
```

### 52. Avatar network (`avatar-network`)

People (photos cropped round, or initials) pop in and drift around a central logo on a dot grid, joined to it by dashed lines.

- Call: `avatarNetwork({t, env, people: [{src?, initials?, crop?: {x, y, zoom}, online?}], logo?, start?, span?, seed?})`
- Flat brand: Hard concentric rings (one dashed) turn slowly instead of soft pulsing rings.
- Needs footage or stills (`env.footage`).
- Example (the demo, 3.6 s):

```js
(t, env) => {
      const srcs = [env.footage, env.footage2];
      const people = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => i % 3 === 2 || !srcs[i % 2] ? { initials: ["AN", "BK", "CJ", "DM", "EL", "FR", "GS", "HT"][i], online: i % 2 === 0 } : { src: srcs[i % 2], online: i % 4 === 1 });
      return avatarNetwork({ t, env, people, logo: env.logo });
    }
```

### 53. Floating app icons (`floating-icons`)

Generic tool icons fly in from depth and tumble into a floating cluster in 3D, each bobbing and turning on its own.

- Call: `floatingIcons({t, env, icons: GlyphName[], start?, x?, y?, spread?, seed?})  // glyphs: chat, mail, calendar, chart, doc, video, bell, folder, check, users, search, star, link, lock, phone, grid, sparkle, mic, home, inbox`
- Flat brand: Solid tiles with a hard extruded edge behind each (no sheen, no soft shadow).
- Example (the demo, 3.4 s):

```js
(t, env) => demoBackdrop(env, [floatingIcons({ t, env, icons: ["chat", "mail", "calendar", "chart", "doc", "video", "bell", "folder", "users", "search", "link"] })])
```

### 54. Video-call tile in the UI (`video-call-tile`)

A product screen with a live video tile (name tag, moving audio bars, live badge, running timer) while notes are typed in and ticked beside it.

- Call: `videoCallTile({t, env, src?: env.footage, name, title?, notes: string[], notesTitle?: 'Notes', start?, each?: 1.0, clockStart?, x?, y?, w?, h?})`
- Flat brand: The live dot blinks instead of glowing; the name tag is a solid panel.
- Needs footage or stills (`env.footage`).
- Example (the demo, 4.4 s):

```js
(t, env) => demoBackdrop(env, [videoCallTile({
      t,
      env,
      name: "Ana",
      title: "Weekly check-in",
      notes: ["Wants a monthly report", "Asked about pricing for teams", "Follow up on Friday"]
    })])
```

### 55. UI floating in a 3D scene (`ui-room`)

Product windows hover on a curved ribbon in a 3D room, rising into place and bobbing, while the camera slowly pans.

- Call: `uiRoom({t, env, windows: (imagePath | Node)[], start?, ww?: 900, wh?: 580, step?: 34, radius?: 1900, pan?: 9, wrap?: false})`
- Flat brand: A hard-lined floor grid on the dark ground; no light pool or fading mask.
- Example (the demo, 4 s):

```js
(t, env) => {
      const ww = 900;
      const wh = 580;
      const chart = chartDraw({
        t: t + 2,
        env,
        series: DEMO_SERIES,
        labels: MONTHS,
        title: "Revenue by month",
        format: { prefix: "$", suffix: "k" },
        x: 0,
        y: 0,
        w: ww,
        h: wh - 48,
        panelStyle: { border: "none", borderRadius: "0px", boxShadow: void 0 }
      });
      const list = cardsBuild({
        t: 9,
        env,
        items: [{ title: "North", value: "+18%", icon: "chart" }, { title: "South", value: "+11%", icon: "users" }, { title: "East", value: "+6%", icon: "mail" }],
        x: 30,
        y: 30,
        w: ww - 60,
        cardH: 140,
        gap: 20
      });
      const centre = env.screen || chartDraw({ t: 9, env, series: DEMO_SERIES.slice(0, 1), labels: MONTHS, kind: "line", x: 0, y: 0, w: ww, h: wh - 48 });
      return uiRoom({ t, env, windows: [list, centre, chart], ww, wh });
    }
```

### 71. Device whose screen becomes the frame (`device-frame`)

The classic product shot: a device rises into place showing the product screen, then the camera pushes in until the screen's content exactly fills the frame and the device leaves it, so the screen becomes the next shot. The device follows the frame: a laptop (16:10 screen) in landscape, a phone in portrait for a mobile layout, else a frameless rounded screen card (portrait and square). Rebuilt UI passed as a builder lays out natively at the screen's own size, so its text wraps and nothing is cut; a screenshot shows the whole `crop` region (the caller snaps it to whole elements) with a little ground around it, scaled to fit, never cut further. Never stretched; pixel-sharp.

- Call: `deviceFrame({t, env, screen: ((size: {w, h}) => Node) | image path | Node, start?: 0, enterDur?: dur("long4"), becomeAt?: seconds, becomeDur?: dur("long4"), device?: "auto" | "laptop" | "phone" | "card", layout?: "desktop" | "mobile", crop?: {x, y, w, h} (shares of the screenshot: the region the shot is about, snapped to whole elements by the caller), cropPad?: image px of ground around the region (default 2% of its longer side), fill?: the ground colour around it, screenSize?: {w, h} (the screenshot's or Node's natural size), x?, y?, w?, ground?})  // a builder is called with the frame's size (laptop, card) or the phone screen's size`
- Flat brand: Solid deep-tone bezel or phone body with a hard rim (the card: a hard line edge), a solid base and notch; no gloss, gradient or soft shadow (a soft shadow only where the brand allows card shadows). The screen's ground around contained content is a solid colour.
- Example (the demo, 3.4 s):

```js
(t, env) => {
      const b = env.brand;
      if (env.w > env.h * 1.05) {
        const screen = env.screen || ((size) => fitDemo({ ...env, w: size.w, h: size.h }, demoDashboard(demoEnv(env)).node));
        return deviceFrame({ t, env, screen, start: 0.1, becomeAt: 1.8 });
      }
      const chat = (size) => layer("chat-screen", [chatStream({
        t: t + 2.6,
        env: { ...env, w: size.w, h: size.h },
        title: "Assistant",
        question: "Which region grew fastest last month?",
        answer: "North grew fastest: revenue rose 18% on more repeat orders, while South held steady.",
        start: 0.2,
        x: size.w * 0.06,
        y: size.h * 0.05,
        w: size.w * 0.88,
        h: size.h * 0.9
      })], { background: b.background });
      return deviceFrame({ t, env, screen: chat, start: 0.1, becomeAt: 1.8 });
    }
```

## Shapes, backgrounds and logos

### 56. Line icon drawn on, then morphs (`line-icon-morph`)

A line icon on a tile draws itself by stroke; as the words beside it change, a lock's shackle opens and shuts (settle spring, no bounce) and new icons (check, bolt, chat) undraw the old one and draw on.

- Call: `lineIconMorph(t, env, {steps: [{at, icon: "lock"|"check"|"bolt"|"chat", open?, word?}], x?, y?, size?, color?}); lineIconSvg(icon, {draw, open, color, width})`
- Flat brand: Same: hard strokes on a flat tile; the state change rings are solid outlines.
- Example (the demo, 5 s):

```js
(t, env) => layer("demo", [lineIconMorph(t, env, { steps: [
      { at: 0, icon: "lock", open: false, word: "Private" },
      { at: 1, icon: "lock", open: true, word: "Shared" },
      { at: 1.7, icon: "lock", open: false, word: "Secure" },
      { at: 2.5, icon: "check", word: "Verified" },
      { at: 3.3, icon: "bolt", word: "Instant" },
      { at: 4.1, icon: "chat", word: "Answered" }
    ] })], { background: env.brand.background })
```

### 57. Type morphs into UI (`type-to-ui`)

Big letters ("AI") melt into a pill-shaped prompt field with a send button (emphasized path, no overshoot), which reshapes into a chat greeting bubble that types its line beside an assistant avatar.

- Call: `typeToUi(t, env, {word?, placeholder?, greeting?, x?, y?, at?})`
- Flat brand: The letters squeeze into the pill without blur; every shape is a solid fill with a hard border.
- Example (the demo, 4.2 s):

```js
(t, env) => layer("demo", [typeToUi(t, env, { word: "AI" })], { background: env.brand.background })
```

### 58. Button morphs into an orb (`button-to-orb`)

A "+ New" button is pressed and melts into a breathing orb, which opens into a live video-call tile playing the footage with its chips and call controls.

- Call: `buttonToOrb(t, env, {label?, live?, name?, x?, y?, at?})  // env.footage plays in the tile`
- Flat brand: The orb is a solid circle with an inner ring and dot, and hard rings pulse out of it (no gradient sphere, sheen or glow).
- Needs footage or stills (`env.footage`).
- Example (the demo, 4.2 s):

```js
(t, env) => layer("demo", [buttonToOrb(t, env)], { background: env.brand.background })
```

### 59. Drifting gradient blobs (`gradient-blobs`)

A background layer of large soft blobs in the brand colours drifting slowly behind the content.

- Call: `gradientBlobs(t, env, {colors?, count?: 5, seed?, speed?, ground?, strength?})  // a full-frame layer: put content above it`
- Flat brand: Hard-edged flat shapes (circles, rounded squares, pills, rings) in brand tints drift and turn slowly; no blur or gradient.
- Example (the demo, 5 s):

```js
(t, env) => layer("demo", [
      gradientBlobs(t, env, {}),
      text("h", "Your data, answered", {
        ...typeStyle(env.brand, 120, { weight: 700, tracking: -0.02 }),
        left: "0px",
        width: px(env.w),
        top: px(env.h * 0.44),
        textAlign: "center",
        opacity: ease.outCubic(progress(t, 0.4, 0.6))
      })
    ])
```

### 60. Dot-grid / particle field (`dot-field`)

A background grid of dots on a canvas that fills in from a point, then sends rings of larger, brighter dots outward (or breathes as a whole).

- Call: `dotField(t, env, {mode?: "wave"|"pulse"|"static", origin?, spacing?, size?, speed?, wavelength?, ground?, color?, crest?})`
- Flat brand: Same dots and waves as hard circles in brand colours; no glow on the crests.
- Example (the demo, 4 s):

```js
(t, env) => layer("demo", [
      dotField(t, env, {}),
      text("h", "Every signal, in one place", {
        ...typeStyle(env.brand, 96, { weight: 700, color: env.brand.surface }),
        left: "0px",
        width: px(env.w),
        top: px(env.h * 0.45),
        textAlign: "center",
        opacity: ease.outCubic(progress(t, 0.8, 0.6))
      })
    ])
```

### 61. HUD rings over footage (`hud-rings`)

Contour lines, concentric rings, rotating arcs, ticks and a repeating scan circle lock onto a subject in the footage and follow it, with a readout on a leader line.

- Call: `hudRings(t, env, {track: [{t, x, y}], radius?, label?, footage?, push?})`
- Flat brand: Same lines without the glow: hard white and brand-coloured strokes.
- Needs footage or stills (`env.footage`).
- Example (the demo, 4.5 s):

```js
(t, env) => hudRings(t, env, { track: HUD_TRACK, radius: 170, label: "Voice detected" })
```

### 62. Corner brackets and arrows (`corner-brackets`)

Four L-shaped brackets draw on from their corners and snap onto a subject in the footage, diagonal arrows draw in toward it, and a label tab slides out.

- Call: `cornerBrackets(t, env, {rect: {x, y, w, h}, label?, at?, arrows?, footage?})`
- Flat brand: Same: solid brand-coloured brackets, white arrows and a solid label tab.
- Needs footage or stills (`env.footage`).
- Example (the demo, 3.6 s):

```js
(t, env) => cornerBrackets(t, env, { footage: env.footage2 || env.footage, rect: { x: 720, y: 440, w: 520, h: 280 }, label: "Every message, read" })
```

### 63. Pattern converges into the logo (`pattern-to-logo`)

Radial rays and broken concentric arcs turn and collapse inward onto the logo's outline; as they land the logo opens from the centre and one ring snaps outward.

- Call: `patternToLogo(t, env, {converge?: 1.9, logoW?, logoH?, ground?, rays?, rings?})  // env.logo`
- Flat brand: Same: hard lines and a solid ring, no glow.
- Example (the demo, 3.6 s):

```js
(t, env) => patternToLogo(t, env, {})
```

### 64. Logo built from a dot (`logo-from-dot`)

A dot settles in and grows into a ring; the ring steps aside while the logo slides out from behind it through a mask (standard easing), ending as a ring-and-logo lockup.

- Call: `logoFromDot(t, env, {color?, ring?, logoW?, logoH?, gap?, ground?, at?})  // env.logo`
- Flat brand: Same: a solid dot and ring.
- Example (the demo, 3 s):

```js
(t, env) => logoFromDot(t, env, {})
```

### 65. Logo in a glowing circle (`logo-circle`)

The logo sits on a disc inside a pulsing glowing ring, then the camera zooms through the circle into the next scene.

- Call: `logoCircle(t, env, {next?: Node, zoomAt?: 2.4, zoomDur?, disc?, logoW?, logoH?, ground?})  // env.logo`
- Flat brand: No glow: a thick solid ring that pulses and hard rings that ripple outward.
- Example (the demo, 3.8 s):

```js
(t, env) => logoCircle(t, env, {})
```

### 66. Bars and cylinders rising (`rising-bars`)

CSS-3D columns rise from a floor grid one after another, the tallest in the brand colour, then bounce to the beat.

- Call: `risingBars(t, env, {columns: [{value, shape?: "bar"|"cylinder", color?}], height?, width?, spacing?, beat?: 0.5, x?, y?})`
- Flat brand: Faces are solid mixes of the brand colours (front, darker side, lighter top); cylinder facets shade in hard steps.
- Example (the demo, 4 s):

```js
(t, env) => {
      const b = env.brand;
      const values = [0.28, 0.4, 0.52, 0.66, 0.8, 1];
      return layer("demo", [
        risingBars(t, env, { columns: values.map((v, i) => ({ value: v, shape: i % 2 ? "cylinder" : "bar", color: mixColor(b.primary, b.surface, 0.62 * (1 - i / (values.length - 1))) })), y: env.h * 0.8 }),
        text("h", "Answers, up every week", {
          ...typeStyle(b, 80, { weight: 700, tracking: -0.02 }),
          left: "0px",
          width: px(env.w),
          top: px(env.h * 0.08),
          textAlign: "center",
          opacity: ease.outCubic(progress(t, 0.3, 0.5))
        })
      ], { background: b.background });
    }
```

### 67. Stylised 3D product objects (`product-objects`)

Extruded 3D app-icon tiles with line icons float and turn in space, a twisting ribbon flowing behind them.

- Call: `productObjects(t, env, {tiles: [{x, y, z?, size, icon, tone?: "primary"|"surface"|"deep"|"soft"}], ribbon?: true, depth?, ground?})`
- Flat brand: Solid extruded faces in brand colours with a hard rim, no sheen; the ribbon is shaded in hard facets.
- Example (the demo, 5 s):

```js
(t, env) => productObjects(t, env, { tiles: [
      { x: env.w * 0.3, y: env.h * 0.42, z: 80, size: 260, icon: "chat", tone: "primary" },
      { x: env.w * 0.6, y: env.h * 0.3, z: -60, size: 210, icon: "bolt", tone: "surface" },
      { x: env.w * 0.74, y: env.h * 0.64, z: 40, size: 230, icon: "check", tone: "deep" },
      { x: env.w * 0.44, y: env.h * 0.72, z: -20, size: 180, icon: "lock", tone: "soft" }
    ] })
```
