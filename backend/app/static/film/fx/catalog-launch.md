# The feature-launch motion library (`fx.js` in this pack)

Every effect is a pure function of time that returns a `Node` tree: `{key, tag?, style, text?, svg?, src?, time?, draw?, children?}`.
Draw it with `StudioFx.render(stage, node)` on every frame, then `await StudioFx.ready(stage)` before capturing.
Every effect takes `env = {w, h, brand, footage?, screen?, logo?}`: `brand` is `film-brand.json` from the design system. On a flat brand
(no gradients) effects draw their hard-edged variants. Transitions take `{from, to, p, env}` (two Node trees and progress 0..1).
This pack's library holds the 29 effects of the feature-launch grammar (pack README, the grammar section): only these exist here.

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

### 7. Shape mask reveal (`shape-reveal`)

The next shot appears through a growing, turning shape (4-point star by default), a brand-coloured band of the same shape leading its edge; grows on the standard easing. For a launch reveal use `shape: "circle"`.

- Call: `shapeReveal({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "circle" | "square" | "tile", at?: {x, y}, turn?: 45, color?})`
- Flat brand: Same: hard edges and a solid band.
- Example (the demo, 1.3 s):

```js
(t, env) => shapeReveal({ ...demoPair(t, env, 1, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env })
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

### 64. Logo built from a dot (`logo-from-dot`)

A dot settles in and grows into a ring; the ring steps aside while the logo slides out from behind it through a mask (standard easing), ending as a ring-and-logo lockup.

- Call: `logoFromDot(t, env, {color?, ring?, logoW?, logoH?, gap?, ground?, at?})  // env.logo`
- Flat brand: Same: a solid dot and ring.
- Example (the demo, 3 s):

```js
(t, env) => logoFromDot(t, env, {})
```
