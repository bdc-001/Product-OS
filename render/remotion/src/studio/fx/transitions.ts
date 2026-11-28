/**
 * fx transitions (effects 1-20): how one shot hands over to the next. Every transition takes {from, to, p, env} (two
 * Node trees and progress 0..1 through the hand-over) and returns one Node tree for that moment. See core.ts.
 *
 * Launch pieces ease with the motion tokens (tokens.ts): standard for most movement, emphasized decelerate for what
 * enters, emphasized accelerate for what leaves, the emphasized path for container transforms.
 *
 * Helpers exported here besides the transitions: `demoPair` (stand-in scenes for demos), `shotOnBeat` / `beatPunch`
 * (hard cuts on music beats) and `cameraAt` / `continuousCamera` (one large canvas, no cuts).
 */
import {
  type Brand, type EffectSpec, type Env, type Node, type Style, type TransitionArgs,
  box, canvas, clamp, darkGround, demoScene, ease, emphasis, frame, groundOf, isFlat, isHex, layer, lerp, media, mixColor, noise,
  panelShadow, progress, px, remap, rgb, rgba, rng, svg, text, tf, typeStyle, withoutGround,
} from './core';
import {dur} from './tokens';

/** A demo's two stand-in scenes and the hand-over's progress at local time t (hold `start` s, hand over in `dur`, hold). */
export function demoPair(t: number, env: Env, dur = 0.8, start = 0.4): {from: Node; to: Node; p: number} {
  return {from: demoScene('from', env, 'Before', 'light'), to: demoScene('to', env, 'After', 'brand'), p: progress(t, start, dur)};
}

// ------------------------------------------------------------------ local helpers (not exported: other groups share the namespace)

type Rect = {x: number; y: number; w: number; h: number};
type Pt = {x: number; y: number};
type ShapeName = 'star4' | 'star5' | 'starburst' | 'circle' | 'square' | 'tile';

const inOutQuart = (k: number) => (k < 0.5 ? 8 * k * k * k * k : 1 - Math.pow(-2 * k + 2, 4) / 2);
const inOutQuint = (k: number) => (k < 0.5 ? 16 * Math.pow(k, 5) : 1 - Math.pow(-2 * k + 2, 5) / 2);
const outQuart = (k: number) => 1 - Math.pow(1 - k, 4);
/** Normalised speed (0..1) of an easing at k (for motion blur that follows the move). */
function speedOf(fn: (k: number) => number, k: number, peak: number): number {
  const e = 0.004;
  return clamp((fn(clamp(k + e)) - fn(clamp(k - e))) / (2 * e) / peak);
}

const rectStyle = (r: Rect): Style => ({position: 'absolute', left: px(r.x), top: px(r.y), width: px(r.w), height: px(r.h)});
const lerpRect = (a: Rect, b: Rect, k: number): Rect => ({x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), w: lerp(a.w, b.w, k), h: lerp(a.h, b.h, k)});
const fullRect = (env: Env): Rect => ({x: 0, y: 0, w: env.w, h: env.h});
const halfDiag = (env: Env, cx: number, cy: number) => Math.hypot(Math.max(cx, env.w - cx), Math.max(cy, env.h - cy));
const o3 = (v: number) => Math.round(clamp(v) * 1000) / 1000;
const n2 = (v: number) => (Math.round(v * 10) / 10).toString();

/** A scene shown inside `r` (rounded, clipped), scaled to cover it and centred: a full frame shrunk into a tile. */
function fitInto(key: string, scene: Node, r: Rect, env: Env, radius = 0, style: Style = {}): Node {
  const s = Math.max(r.w / env.w, r.h / env.h);
  const ox = (r.w - env.w * s) / 2;
  const oy = (r.h - env.h * s) / 2;
  return box(key, {...rectStyle(r), overflow: 'hidden', borderRadius: px(radius), ...style}, [
    box('fit', {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h),
      transform: `translate(${px(ox)}, ${px(oy)}) scale(${s.toFixed(4)})`, transformOrigin: '0 0'}, [scene]),
  ]);
}

/** A scene kept still in frame coordinates while its window `r` moves (a hole in the frame through which it shows). */
function windowOn(key: string, scene: Node, r: Rect, env: Env, radius: string | number = 0, style: Style = {}): Node {
  return box(key, {...rectStyle(r), overflow: 'hidden', borderRadius: typeof radius === 'number' ? px(radius) : radius, ...style}, [
    box('still', {position: 'absolute', left: px(-r.x), top: px(-r.y), width: px(env.w), height: px(env.h)}, [scene]),
  ]);
}

/** A full-frame still or clip (footage in demos). */
const footageScene = (key: string, src: string, time = 0, style: Style = {}): Node =>
  layer(key, [media('m', src, time, {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', ...style})], {overflow: 'hidden'});

/** A shape's outline at radius 1 around (0, 0), rotated by `rot` degrees. */
function unitShape(shape: ShapeName, rot = 0): Pt[] {
  const pts: Pt[] = [];
  const a0 = (rot * Math.PI) / 180;
  const polar = (a: number, r: number) => pts.push({x: Math.cos(a + a0) * r, y: Math.sin(a + a0) * r});
  if (shape === 'star4') {
    // A sparkle: four sharp tips joined by concave curves (quadratic, control near the centre).
    const tips = [0, 1, 2, 3].map((i) => (i * Math.PI) / 2 - Math.PI / 2);
    for (let i = 0; i < 4; i++) {
      const a = tips[i];
      const b = tips[(i + 1) % 4] + (i === 3 ? 2 * Math.PI : 0);
      const A = {x: Math.cos(a), y: Math.sin(a)};
      const B = {x: Math.cos(b), y: Math.sin(b)};
      const m = (a + b) / 2;
      const C = {x: Math.cos(m) * 0.2, y: Math.sin(m) * 0.2};
      for (let j = 0; j < 14; j++) {
        const t = j / 14;
        const x = (1 - t) * (1 - t) * A.x + 2 * (1 - t) * t * C.x + t * t * B.x;
        const y = (1 - t) * (1 - t) * A.y + 2 * (1 - t) * t * C.y + t * t * B.y;
        polar(Math.atan2(y, x), Math.hypot(x, y));
      }
    }
  } else if (shape === 'star5' || shape === 'starburst') {
    const n = shape === 'star5' ? 5 : 14;
    const inner = shape === 'star5' ? 0.46 : 0.8;
    for (let i = 0; i < n * 2; i++) polar((i * Math.PI) / n - Math.PI / 2, i % 2 ? inner : 1);
  } else if (shape === 'square') {
    for (let i = 0; i < 4; i++) polar((i * Math.PI) / 2 + Math.PI / 4, 1);
  } else if (shape === 'tile') {
    // A rounded square (superellipse n = 5).
    for (let i = 0; i < 72; i++) {
      const a = (i / 72) * 2 * Math.PI;
      const c = Math.cos(a);
      const s = Math.sin(a);
      const r = Math.pow(Math.pow(Math.abs(c), 5) + Math.pow(Math.abs(s), 5), -1 / 5) * 0.78;
      polar(a, r);
    }
  } else {
    for (let i = 0; i < 72; i++) polar((i / 72) * 2 * Math.PI, 1);
  }
  return pts;
}

/** The shape's inscribed radius at radius 1 (how far it must grow to cover a circle). */
const innerRadius = (shape: ShapeName) => Math.min(...unitShape(shape).map((q) => Math.hypot(q.x, q.y))) * (shape === 'square' ? 0.7072 / 1 : 1);

const placed = (pts: Pt[], cx: number, cy: number, r: number) => pts.map((q) => ({x: cx + q.x * r, y: cy + q.y * r}));
const polygonClip = (pts: Pt[]) => `polygon(${pts.map((q) => `${n2(q.x)}px ${n2(q.y)}px`).join(', ')})`;
const pathOf = (pts: Pt[]) => `M${pts.map((q) => `${n2(q.x)} ${n2(q.y)}`).join(' L')} Z`;
const svgDoc = (env: Env, body: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${env.w}" height="${env.h}" viewBox="0 0 ${env.w} ${env.h}" style="position:absolute;left:0;top:0;overflow:visible">${body}</svg>`;
/** A colour for SVG attributes, rebuilt from numbers (never raw text). */
const svgColour = (hex: string) => {
  const [r, g, b] = rgb(hex);
  return `rgb(${r},${g},${b})`;
};

/** A smooth closed curve through points (Catmull-Rom as cubic Béziers). */
function smoothPath(pts: Pt[]): string {
  const n = pts.length;
  let d = `M${n2(pts[0].x)} ${n2(pts[0].y)}`;
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n];
    const p1 = pts[i];
    const p2 = pts[(i + 1) % n];
    const p3 = pts[(i + 2) % n];
    const c1 = {x: p1.x + (p2.x - p0.x) / 6, y: p1.y + (p2.y - p0.y) / 6};
    const c2 = {x: p2.x - (p3.x - p1.x) / 6, y: p2.y - (p3.y - p1.y) / 6};
    d += ` C${n2(c1.x)} ${n2(c1.y)} ${n2(c2.x)} ${n2(c2.y)} ${n2(p2.x)} ${n2(p2.y)}`;
  }
  return d + ' Z';
}

/** A light accent colour from the brand for second bands and fringes (its soft tint, else a mix toward the surface). */
const lightTone = (b: Brand) => b.soft2 || b.line || mixColor(b.primary, b.surface, 0.6);

// ------------------------------------------------------------------ 1. Hard cut on the beat

/** Which shot shows at time `t` when shots change on `beats` (seconds): `index` 0 before the first beat, `since` the
 *  seconds since the last cut (for a punch-in), `beat` that cut's time (null before the first). */
export function shotOnBeat(beats: number[], t: number): {index: number; since: number; beat: number | null} {
  const sorted = [...beats].sort((a, b) => a - b);
  let index = 0;
  let beat: number | null = null;
  for (const b of sorted) {
    if (b <= t + 1e-6) {
      index += 1;
      beat = b;
    }
  }
  return {index, since: beat === null ? t : t - beat, beat};
}

/** The scale of a shot `since` seconds after its cut: punched in by `amount` for `hold` seconds (2 frames at 30 fps),
 *  then settling back over `settle` seconds. */
export function beatPunch(since: number, amount = 0.06, hold = 2 / 30, settle = 0.12): number {
  if (since < 0) return 1;
  if (since <= hold) return 1 + amount;
  return 1 + amount * (1 - ease.outCubic(progress(since, hold, settle)));
}

/** A plain cut at `at` (0.5): the outgoing shot, then the incoming one. No punch-in by default; `punch` (a scale, e.g.
 *  0.06) lands the new shot with a short punch-in settling over `span` of the hand-over's progress. */
export function cutOnBeat({from, to, p, at = 0.5, punch = 0, span = 0.12}: TransitionArgs & {at?: number; punch?: number; span?: number}): Node {
  if (p < at) return layer('cut', [frame('from', from)]);
  const k = progress(p, at, span);
  const s = punch ? 1 + punch * (1 - ease.standard(k)) : 1;
  return layer('cut', [frame('to', to, {transform: tf({s}), transformOrigin: '50% 50%'})]);
}

// ------------------------------------------------------------------ 2. Glitch / RGB split

/** The frame tears into horizontal slices that jump sideways with coloured fringes (offset copies tinted in the brand's
 *  colours), slices of the next shot flicker through, then it snaps clean onto the next shot. */
export function glitchSlices({from, to, p, env, seed = 7, intensity = 1}: TransitionArgs & {seed?: number; intensity?: number}): Node {
  const b = env.brand;
  if (p <= 0.1) return layer('glitch', [frame('base', from)]);
  if (p >= 0.9) return layer('glitch', [frame('base', to)]);
  const env1 = Math.sin(Math.PI * remap(p, 0.1, 0.9, 0, 1));
  const amp = clamp(env1 * 1.3) * intensity;
  const tick = Math.floor(p * 28);
  const r = rng(seed * 1009 + tick * 7);
  const mixK = remap(p, 0.3, 0.7, 0, 1);
  const flicker = Math.abs(p - 0.5) < 0.14 && r() < 0.45;
  const baseIsTo = (p >= 0.5) !== flicker;
  const base = baseIsTo ? to : from;
  const c1 = b.primary;
  const c2 = emphasis(b) !== b.primary ? emphasis(b) : lightTone(b);
  const jitter = (r() * 2 - 1) * 24 * amp;
  const children: Node[] = [frame('base', base, {transform: tf({x: jitter})})];
  // Bands: a random partition of the height; at most six tear at once (each tear draws its scene three times).
  let y = 0;
  let torn = 0;
  let i = 0;
  while (y < env.h) {
    const bh = Math.min(env.h - y, env.h * (0.03 + r() * 0.13));
    const tear = torn < 6 && r() < 0.25 + 0.5 * amp;
    if (tear) {
      torn += 1;
      const scene = r() < mixK ? to : from;
      const dx = (r() < 0.5 ? -1 : 1) * env.w * (0.02 + r() * 0.12) * amp;
      const f = (8 + 26 * r()) * amp;
      // Fringes colour only the edges: a copy multiplied by a tint and blended with `lighten` changes a pixel only where the
      // shifted copy is brighter than the slice (one side of every edge); a copy screened with a tint and blended with
      // `darken` only where it is darker (the other side). Flat areas stay exactly as they were.
      const copy = (key: string, x: number, tint?: string, mode?: 'multiply' | 'screen'): Node =>
        box(key, {position: 'absolute', left: px(x), top: px(-y), width: px(env.w), height: px(env.h),
          ...(tint ? {mixBlendMode: mode === 'multiply' ? 'lighten' : 'darken', isolation: 'isolate'} : {})},
          tint ? [scene, box('tint', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: tint, mixBlendMode: mode})] : [scene]);
      children.push(box(`band${i}`, {position: 'absolute', left: '0px', top: px(y), width: px(env.w), height: px(bh), overflow: 'hidden', isolation: 'isolate'}, [
        copy('main', dx),
        copy('fringeA', dx + f, c2, 'multiply'),
        copy('fringeB', dx - f, c1, 'screen'),
      ]));
    }
    y += bh;
    i += 1;
  }
  // A few hard digital blocks in the brand's colours at the peak.
  if (amp > 0.55) {
    const n = 2 + Math.floor(r() * 3);
    for (let j = 0; j < n; j++) {
      const bw = env.w * (0.04 + r() * 0.18);
      const bh = env.h * (0.008 + r() * 0.03);
      children.push(box(`block${j}`, {position: 'absolute', left: px(r() * (env.w - bw)), top: px(r() * (env.h - bh)), width: px(bw), height: px(bh),
        background: j % 2 ? c2 : c1}));
    }
  }
  return layer('glitch', children, {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 3. TV static flash

/** Static fills the frame (a seeded canvas), flashes to a solid colour (the brand's white or primary), and the next shot
 *  lands under the flash. On a flat brand the static is hard square blocks in the brand's colours (no grain). */
export function staticFlash({from, to, p, env, flash = 'white', seed = 3}: TransitionArgs & {flash?: 'white' | 'brand'; seed?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const noiseIn = ease.outCubic(progress(p, 0.04, 0.3));
  const flashK = p < 0.5 ? 0 : p < 0.6 ? 1 : 1 - ease.outCubic(progress(p, 0.6, 0.3));
  const tick = Math.floor(p * 30);
  const inkC = rgb(b.ink);
  const surfC = rgb(b.surface);
  const primC = rgb(b.primary);
  const draw = (ctx: CanvasRenderingContext2D, w: number, h: number) => {
    const r = rng(seed * 7919 + tick * 31);
    if (flat) {
      const cell = Math.round(w / 64);
      const palette = [b.ink, b.deep, b.muted, b.surface, b.primary, lightTone(b)];
      for (let y = 0; y < h; y += cell) {
        for (let x = 0; x < w; x += cell) {
          const v = r();
          ctx.fillStyle = palette[v < 0.3 ? 0 : v < 0.45 ? 1 : v < 0.6 ? 2 : v < 0.85 ? 3 : v < 0.95 ? 4 : 5];
          ctx.fillRect(x, y, cell, cell);
        }
      }
      return;
    }
    const img = ctx.createImageData(w, h);
    const d = img.data;
    const roll = (tick * 97) % h;
    for (let y = 0; y < h; y += 2) {
      const band = Math.abs(y - roll) < h * 0.06 ? 0.25 : 0;
      for (let x = 0; x < w; x += 2) {
        const v = clamp(r() * 1.1 - 0.05 + band);
        const tint = r() < 0.04 ? 0.6 : 0;
        const cr = lerp(lerp(inkC[0], surfC[0], v), primC[0], tint);
        const cg = lerp(lerp(inkC[1], surfC[1], v), primC[1], tint);
        const cb = lerp(lerp(inkC[2], surfC[2], v), primC[2], tint);
        for (let yy = 0; yy < 2 && y + yy < h; yy++) {
          for (let xx = 0; xx < 2 && x + xx < w; xx++) {
            const o = ((y + yy) * w + (x + xx)) * 4;
            d[o] = cr;
            d[o + 1] = cg;
            d[o + 2] = cb;
            d[o + 3] = 255;
          }
        }
      }
    }
    ctx.putImageData(img, 0, 0);
  };
  const toScale = 1 + 0.05 * (1 - ease.outCubic(progress(p, 0.5, 0.4)));
  return layer('static', [
    p < 0.5
      ? frame('from', from, {transform: tf({y: noiseIn > 0.5 ? (((tick * 37) % 9) - 4) * 3 : 0})})
      : frame('to', to, {transform: tf({s: toScale})}),
    ...(p < 0.5 && noiseIn > 0 ? [canvas('noise', draw, {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h), opacity: noiseIn})] : []),
    ...(flashK > 0 ? [box('flash', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', opacity: flashK,
      background: flash === 'brand' ? b.primary : b.surface})] : []),
  ], {overflow: 'hidden', background: b.ink});
}

// ------------------------------------------------------------------ 4. Whip with motion blur

type Direction = 'left' | 'right' | 'up' | 'down';
const axis = (d: Direction, env: Env) => {
  const horizontal = d === 'left' || d === 'right';
  const sign = d === 'left' || d === 'up' ? -1 : 1;
  return {horizontal, sign, D: horizontal ? env.w : env.h};
};

/** A whip pan: both shots on one strip that whips past (`direction` the content moves) with a directional motion-blur
 *  trail at full speed, landing sharp on the next shot. */
export function whipPan({from, to, p, env, direction = 'left'}: TransitionArgs & {direction?: Direction}): Node {
  const {horizontal, sign, D} = axis(direction, env);
  const k = inOutQuint(clamp(p));
  const v = speedOf(inOutQuint, clamp(p), 5);
  const off = sign * k * D;
  const at = (o: number) => (horizontal ? {x: o} : {y: o});
  const strip = (key: string, o: number, style: Style = {}): Node =>
    box(key, {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h), transform: tf(at(o)), ...style}, [
      frame('a', from),
      frame('b', to, {transform: tf(at(-sign * D))}),
    ]);
  const children: Node[] = [strip('main', off, {filter: v > 0.02 ? `blur(${(v * 14).toFixed(1)}px)` : undefined})];
  if (v > 0.08) {
    for (let i = 1; i <= 4; i++) children.push(strip(`ghost${i}`, off - sign * v * D * 0.045 * i, {opacity: o3((0.42 / i) * v), filter: `blur(${(v * 18).toFixed(1)}px)`}));
  }
  return layer('whip', children, {overflow: 'hidden', background: env.brand.ink});
}

// ------------------------------------------------------------------ 5. Zoom blur dissolve

/** The outgoing scene rushes toward the viewer with a zoom blur (its `pieces`, e.g. UI cards, lead in a stagger), clears,
 *  and the next scene comes in from behind, sharpening. Old out, then new in: never a muddy cross-fade. */
export function zoomBlur({from, to, p, env, pieces = []}: TransitionArgs & {pieces?: Rect[]}): Node {
  const out = ease.inCubic(progress(p, 0.06, 0.48));
  const inn = ease.outCubic(progress(p, 0.48, 0.5));
  const children: Node[] = [];
  if (out < 1) {
    children.push(frame('from', from, {transform: tf({s: 1 + 0.45 * out}), filter: out > 0.01 ? `blur(${(22 * out).toFixed(1)}px)` : undefined,
      opacity: o3(1 - ease.inCubic(progress(p, 0.2, 0.32)))}));
    pieces.forEach((r, i) => {
      const k = ease.inCubic(progress(p, 0.02 + i * 0.05, 0.36));
      if (k >= 1) return;
      const cx = r.x + r.w / 2;
      const cy = r.y + r.h / 2;
      const drift = {x: (cx - env.w / 2) * 0.9 * k, y: (cy - env.h / 2) * 0.9 * k};
      children.push(frame(`piece${i}`, from, {clipPath: `inset(${px(r.y)} ${px(env.w - r.x - r.w)} ${px(env.h - r.y - r.h)} ${px(r.x)} round ${px(env.brand.radius * 2)})`,
        transform: `translate(${px(drift.x)}, ${px(drift.y)}) scale(${(1 + 1.5 * k).toFixed(3)})`, transformOrigin: `${px(cx)} ${px(cy)}`,
        filter: k > 0.01 ? `blur(${(18 * k).toFixed(1)}px)` : undefined, opacity: o3(1 - k * k)}));
    });
  }
  if (inn > 0) {
    children.push(frame('to', to, {transform: tf({s: 1.12 - 0.12 * inn}), filter: inn < 0.99 ? `blur(${(16 * (1 - inn)).toFixed(1)}px)` : undefined,
      opacity: o3(inn)}));
  }
  return layer('zoomblur', children, {overflow: 'hidden', background: env.brand.background});
}

// ------------------------------------------------------------------ 6. Zoom-through into an object

/** An object (a 4-point star, 5-point star, starburst, rounded tile or circle in the brand's primary) pops into the
 *  outgoing shot with a window cut in it; the camera flies into it, through the window, and comes out in the next shot. */
export function zoomThrough({from, to, p, env, shape = 'star4', at, size, color}: TransitionArgs & {shape?: ShapeName; at?: Pt; size?: number; color?: string}): Node {
  const b = env.brand;
  const cx = at?.x ?? env.w / 2;
  const cy = at?.y ?? env.h / 2;
  const R0 = size ?? env.h * 0.3;
  const hole = shape === 'circle' || shape === 'tile' ? 0.74 : 0.62;
  const appear = ease.outBack(progress(p, 0, 0.22), 1.6);
  const k = ease.inCubic(progress(p, 0.1, 0.7));
  const cover = halfDiag(env, cx, cy) / (R0 * hole * innerRadius(shape)) * 1.12;
  const S = Math.exp(Math.log(cover) * k);
  const rot = (shape === 'circle' ? 0 : 18) * k + (1 - appear) * -30;
  const unit = unitShape(shape, rot);
  const R = R0 * S * appear;
  const outer = placed(unit, cx, cy, R);
  const inner = placed(unit, cx, cy, R * hole);
  const window = placed(unit, cx, cy, R * hole * 1.03); // a little wider than the hole: no hairline of the old shot at its edge
  const v = speedOf((q) => Math.exp(Math.log(cover) * ease.inCubic(progress(q, 0.1, 0.7))) / cover, p, 1);
  const fill = svgColour(color || b.primary);
  const done = k >= 1;
  const toScale = 1.35 - 0.35 * ease.outCubic(progress(p, 0.1, 0.9)); // never under 1: the window never shows the next shot's edge
  return layer('zoomthrough', done ? [frame('to', to, {transform: tf({s: toScale})})] : [
    frame('from', from, {transform: tf({s: S}), transformOrigin: `${px(cx)} ${px(cy)}`, filter: v > 0.02 ? `blur(${Math.min(16, v * 40).toFixed(1)}px)` : undefined}),
    ...(appear > 0 ? [
      frame('to', to, {clipPath: polygonClip(window), transform: tf({s: toScale}), transformOrigin: `${px(cx)} ${px(cy)}`}),
      svg('object', svgDoc(env, `<path d="${pathOf(outer)} ${pathOf([...inner].reverse())}" fill="${fill}" fill-rule="evenodd"/>`
        + `<path d="${pathOf(inner)}" fill="none" stroke="${svgColour(b.surface)}" stroke-width="${n2(Math.max(3, R * 0.025))}" stroke-linejoin="round"/>`),
        {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h)}),
    ] : []),
  ], {overflow: 'hidden', background: b.background});
}

// ------------------------------------------------------------------ 7. Shape mask reveal

/** The next shot appears through a growing shape (4-point star by default; also a 5-point star, starburst, circle,
 *  square or tile) that turns as it grows, a brand-coloured band of the same shape leading its edge. */
export function shapeReveal({from, to, p, env, shape = 'star4', at, turn = 45, color}: TransitionArgs & {shape?: ShapeName; at?: Pt; turn?: number; color?: string}): Node {
  const cx = at?.x ?? env.w / 2;
  const cy = at?.y ?? env.h / 2;
  const cover = (halfDiag(env, cx, cy) / innerRadius(shape)) * 1.04;
  const kLead = ease.standard(progress(p, 0, 0.86));
  const kTo = ease.standard(progress(p, 0.1, 0.9));
  const unitLead = unitShape(shape, turn * kLead);
  const unitTo = unitShape(shape, turn * kTo);
  return layer('shapereveal', [
    frame('from', from),
    ...(kLead > 0 ? [box('lead', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: color || env.brand.primary,
      clipPath: polygonClip(placed(unitLead, cx, cy, cover * kLead))})] : []),
    ...(kTo > 0 ? [frame('to', to, {clipPath: polygonClip(placed(unitTo, cx, cy, cover * kTo))})] : []),
  ], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 8. Binocular / circle mask

/** Footage seen through two (or more) circles over a wall of big repeated type in the brand; the circles open, drift,
 *  then grow until the footage (or `to`) fills the frame. `p` runs 0..1 over the whole shot. */
export function binocular({p, env, src, to, word = 'Focus', circles = 2, time = 0}: {p: number; env: Env; src?: string; to?: Node; word?: string; circles?: number; time?: number}): Node {
  const b = env.brand;
  const ground = darkGround(b);
  const size = Math.round(env.h * 0.27);
  const rows: Node[] = [];
  for (let r = 0; r < 4; r++) {
    const dir = r % 2 ? 1 : -1;
    const x = -env.w * 0.4 + dir * p * env.w * 0.12 - (r % 2) * size * 0.9;
    const outline = r % 2 === 1;
    rows.push(text(`row${r}`, `${word}   ${word}   ${word}   ${word}   ${word}`, {
      ...typeStyle(b, size, {weight: 800, color: outline ? 'transparent' : b.primary, tracking: -0.02}),
      position: 'absolute', left: px(x), top: px(r * size * 0.98 - size * 0.12), lineHeight: 1,
      WebkitTextStroke: outline ? `3px ${b.primary}` : undefined,
    }));
  }
  const content = to ?? (src || env.footage ? footageScene('footage', (src || env.footage) as string, time, {transform: tf({s: 1.12 - 0.08 * p})}) : demoScene('footage', env, 'After', 'brand'));
  const n = Math.max(1, Math.round(circles));
  const grow = ease.inOutCubic(progress(p, 0.72, 0.28));
  const holes: Node[] = [];
  for (let i = 0; i < n; i++) {
    const open = ease.outBack(progress(p, 0.04 + i * 0.06, 0.32), 1.3);
    const cx = (env.w * (i + 1)) / (n + 1) + noise(p * 2 + i * 3, 11) * env.w * 0.015;
    const cy = env.h / 2 + noise(p * 2 + i * 5, 17) * env.h * 0.03;
    const rr = Math.max(0, env.h * (n > 2 ? 0.22 : 0.3) * open + grow * env.w * 0.75);
    holes.push(frame(`hole${i}`, content, {clipPath: `circle(${px(rr)} at ${px(cx)} ${px(cy)})`}));
    if (grow < 0.98 && open > 0.05) {
      holes.push(box(`ring${i}`, {position: 'absolute', left: px(cx - rr - 10), top: px(cy - rr - 10), width: px(2 * rr + 20), height: px(2 * rr + 20),
        borderRadius: '50%', border: `4px solid ${b.surface}`, boxSizing: 'border-box', opacity: Math.round((1 - grow) * 1000) / 1000}));
    }
  }
  return layer('binocular', [layer('type', rows, {background: ground, overflow: 'hidden'}), ...holes], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 9. Iris / circle expand

/** A circle grows from a point (default the centre) until it fills the frame and opens the next scene; on a ring
 *  variant a brand-coloured ring leads the edge. `at` is the point in px; `ring` draws the leading ring. */
export function iris({from, to, p, env, at, ring = true}: TransitionArgs & {at?: {x: number; y: number}; ring?: boolean}): Node {
  const k = ease.standard(clamp(p));
  const cx = at?.x ?? env.w / 2;
  const cy = at?.y ?? env.h / 2;
  const far = Math.hypot(Math.max(cx, env.w - cx), Math.max(cy, env.h - cy));
  const r = far * k;
  const width = Math.max(6, env.h * 0.012);
  return layer('iris', [
    frame('from', from),
    frame('to', to, {clipPath: `circle(${r.toFixed(1)}px at ${cx}px ${cy}px)`}),
    ...(ring && p > 0 && p < 1
      ? [{key: 'ring', style: {position: 'absolute', left: `${cx - r}px`, top: `${cy - r}px`, width: `${2 * r}px`, height: `${2 * r}px`,
          borderRadius: '50%', border: `${width}px solid ${env.brand.primary}`, boxSizing: 'border-box', opacity: isFlat(env.brand) ? 1 : 0.9}} as Node]
      : []),
  ]);
}

// ------------------------------------------------------------------ 10. Colour bloom wipe

/** A blob of colour (the brand's primary by default) blooms from a point until it fills the frame, then the next
 *  scene's content rises onto it. Glossy brands get a soft, glowing bloom; flat brands a hard-edged organic blob. */
export function colorBloom({from, to, p, env, at, color, seed = 5}: TransitionArgs & {at?: Pt; color?: string; seed?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = at?.x ?? env.w * 0.5;
  const cy = at?.y ?? env.h * 0.55;
  const fill = color || b.primary;
  const k = ease.standard(progress(p, 0, 0.62));
  const R = (halfDiag(env, cx, cy) / 0.82) * 1.06 * k;
  const blob = (r: number, wobble: number, phase: number) => {
    const pts: Pt[] = [];
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * 2 * Math.PI + phase;
      const rr = r * (1 + wobble * noise(i * 1.7 + p * 3, seed));
      pts.push({x: cx + Math.cos(a) * rr * 1.08, y: cy + Math.sin(a) * rr});
    }
    return smoothPath(pts);
  };
  const children: Node[] = [frame('from', from)];
  if (k > 0 && k < 1) {
    if (flat) {
      children.push(svg('blob', svgDoc(env, `<path d="${blob(R * 0.82, 0.16, p)}" fill="${svgColour(fill)}"/>`),
        {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h)}));
    } else {
      const soft = Math.min(60, 12 + R * 0.06);
      children.push(svg('blob', svgDoc(env, `<path d="${blob(R * 0.86, 0.16, p)}" fill="${svgColour(fill)}"/>`),
        {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h), filter: `blur(${soft.toFixed(1)}px)`}));
      children.push(svg('core', svgDoc(env, `<path d="${blob(R * 0.5, 0.22, p + 1)}" fill="${svgColour(mixColor(fill, b.surface, 0.28))}"/>`),
        {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h), filter: `blur(${(soft * 1.6).toFixed(1)}px)`, opacity: Math.round((1 - k) * 900) / 1000}));
    }
  }
  if (k >= 1) children.push(box('fill', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: fill}));
  const rise = ease.emphasizedDecelerate(progress(p, 0.56, 0.44));
  if (rise > 0) children.push(frame('to', to, {opacity: Math.round(rise * 1000) / 1000, transform: tf({y: (1 - rise) * 48, s: 1 + 0.03 * (1 - rise)})}));
  return layer('bloom', children, {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 11. Curved-shape sweep

/** Large curved bands sweep across the frame (a light brand tint, then the primary) and the last one carries the next
 *  scene in behind its curved edge, so the colour becomes its background. `direction` is where the sweep travels. */
export function curveSweep({from, to, p, env, direction = 'right', bulge = 0.22}: TransitionArgs & {direction?: Direction; bulge?: number}): Node {
  const b = env.brand;
  const horizontal = direction === 'left' || direction === 'right';
  const L = horizontal ? env.h : env.w;
  const D = horizontal ? env.w : env.h;
  const B = D * bulge;
  const region = (lead: number): Pt[] => {
    const pts: Pt[] = [];
    const back = -D * 2;
    const steps = 28;
    for (let i = 0; i <= steps; i++) {
      const v = (i / steps) * L * 1.1 - L * 0.05;
      const q = (v / L) * 2 - 1;
      pts.push({x: lead + B * (1 - q * q) - B * 0.15 * q, y: v});
    }
    pts.push({x: back, y: L * 1.05}, {x: back, y: -L * 0.05});
    return pts.map((q) => {
      const u = direction === 'left' || direction === 'up' ? D - q.x : q.x;
      return horizontal ? {x: u, y: q.y} : {x: q.y, y: u};
    });
  };
  const leadAt = (start: number) => lerp(-B * 1.2, D + B * 0.7, ease.standard(progress(p, start, 0.72)));
  const band = (key: string, start: number, fill: string): Node =>
    box(key, {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: fill, clipPath: polygonClip(region(leadAt(start)))});
  return layer('curvesweep', [
    frame('from', from),
    band('band1', 0, lightTone(b)),
    band('band2', 0.1, b.primary),
    p >= 1 ? frame('to', to) : frame('to', to, {clipPath: polygonClip(region(leadAt(0.2)))}),
  ], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 12. Push / slide

/** The whole layout slides out as the next slides in (`direction` the content moves): shared axis X/Y on the standard
 *  easing. The outgoing scene travels a little past the edge (102% of the frame) so no sliver of it lingers, positions
 *  are whole pixels, p <= 0 draws only `from` and p >= 1 only `to`. No blur by default; `blur: true` adds a light motion
 *  blur at full speed. */
export function pushSlide({from, to, p, env, direction = 'left', blur: withBlur = false}: TransitionArgs & {direction?: Direction; blur?: boolean}): Node {
  if (!(p > 0)) return layer('push', [frame('from', from)], {overflow: 'hidden'});
  if (p >= 1) return layer('push', [frame('to', to)], {overflow: 'hidden'});
  const {horizontal, sign, D} = axis(direction, env);
  const k = ease.standard(p);
  const v = withBlur ? speedOf(ease.standard, p, 4) : 0;
  const at = (o: number) => (horizontal ? {x: o} : {y: o});
  const blur = v > 0.05 ? `blur(${(v * 6).toFixed(1)}px)` : undefined;
  const outAt = Math.round(k * D * 1.02);
  const inAt = Math.round((k - 1) * D);
  const kids: Node[] = [];
  if (outAt < D) kids.push(frame('from', from, {transform: tf(at(sign * outAt)), filter: blur}));
  kids.push(frame('to', to, {transform: tf(at(sign * inAt)), filter: blur}));
  // The thin gap the faster outgoing scene opens shows the incoming scene's ground.
  return layer('push', kids, {overflow: 'hidden', background: groundOf(to) ?? env.brand.background});
}

// ------------------------------------------------------------------ 68. Shared axis Z

/** Shared axis Z: going deeper into something (`direction: 'in'`) or coming back out (`'out'`). Each scene's ground (its
 *  root node's background, else `ground` or the brand's background) stays full-frame and only its content scales, so
 *  nothing looks like a card; when the grounds differ, the colour crossfades at full size underneath. The outgoing
 *  content fades out over the first 35% (emphasized accelerate) and the incoming content fades in over the rest
 *  (emphasized decelerate): never both at once. 'in': the old content grows 1 -> 1.06, the new grows 0.92 -> 1; 'out':
 *  the old shrinks 1 -> 0.92, the new settles 1.06 -> 1. */
export function sharedAxisZ({from, to, p, env, direction = 'in', ground}: TransitionArgs & {direction?: 'in' | 'out'; ground?: string}): Node {
  const k = clamp(p);
  const split = 0.35;
  const kOut = ease.emphasizedAccelerate(progress(k, 0, split));
  const kIn = ease.emphasizedDecelerate(progress(k, split, 1 - split));
  const oFrom = k < split ? 1 - kOut : 0;
  const oTo = k > split ? kIn : 0;
  if (oFrom > 0 && oTo > 0) throw new Error('sharedAxisZ: both scenes visible at once');
  const fallback = ground ?? env.brand.background;
  const g0 = groundOf(from) ?? fallback;
  const g1 = groundOf(to) ?? fallback;
  const gk = ease.standard(k);
  const grounds: Node[] = g0 === g1 || gk <= 0 ? [box('g0', {...FULL_BOX, background: g0})]
    : gk >= 1 ? [box('g1', {...FULL_BOX, background: g1})]
    : isHex(g0) && isHex(g1) ? [box('g0', {...FULL_BOX, background: mixColor(g0, g1, gk)})]
    : [box('g0', {...FULL_BOX, background: g0}), box('g1', {...FULL_BOX, background: g1, opacity: o3(gk)})];
  const sFrom = direction === 'in' ? lerp(1, 1.06, kOut) : lerp(1, 0.92, kOut);
  const sTo = direction === 'in' ? lerp(0.92, 1, kIn) : lerp(1.06, 1, kIn);
  const kids: Node[] = [...grounds];
  if (oFrom > 0) kids.push(frame('from', withoutGround(from), {opacity: o3(oFrom), transform: tf({s: sFrom}), transformOrigin: '50% 50%', overflow: 'visible'}));
  if (oTo > 0) kids.push(frame('to', withoutGround(to), {opacity: o3(oTo), transform: tf({s: sTo}), transformOrigin: '50% 50%', overflow: 'visible'}));
  return layer('sharedz', kids, {overflow: 'hidden', background: fallback});
}

const FULL_BOX: Style = {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%'};

// ------------------------------------------------------------------ 69. Fade through

/** Fade through: changing topic with no shared element. The old scene fades out fully by p 0.4 (emphasized accelerate),
 *  then the new one fades in while growing 0.92 -> 1 (p 0.4 -> 1, emphasized decelerate), over the brand's ground (or
 *  `ground`). The two are never on screen together. */
export function fadeThrough({from, to, p, env, ground}: TransitionArgs & {ground?: string}): Node {
  const k = clamp(p);
  const split = 0.4;
  const kOut = ease.emphasizedAccelerate(progress(k, 0, split));
  const kIn = ease.emphasizedDecelerate(progress(k, split, 1 - split));
  const oFrom = k < split ? 1 - kOut : 0;
  const oTo = k > split ? kIn : 0;
  if (oFrom > 0 && oTo > 0) throw new Error('fadeThrough: both scenes visible at once');
  const kids: Node[] = [];
  if (oFrom > 0) kids.push(frame('from', from, {opacity: o3(oFrom)}));
  if (oTo > 0) kids.push(frame('to', to, {opacity: o3(oTo), transform: tf({s: lerp(0.92, 1, kIn)}), transformOrigin: '50% 50%'}));
  return layer('fadethrough', kids, {overflow: 'hidden', background: ground ?? env.brand.background});
}

// ------------------------------------------------------------------ 13. Corner panel expand

/** A brand-coloured panel grows from one corner (`corner`) with a big rounded leading corner until it covers the frame;
 *  the next scene follows it out of the same corner. */
export function cornerExpand({from, to, p, env, corner = 'bl', color}: TransitionArgs & {corner?: 'tl' | 'tr' | 'bl' | 'br'; color?: string}): Node {
  const b = env.brand;
  const right = corner === 'tr' || corner === 'br';
  const bottom = corner === 'bl' || corner === 'br';
  const panel = (k: number): {r: Rect; radius: string} => {
    const W = env.w * 1.3 * k;
    const H = env.h * 1.3 * k;
    const R = px(Math.min(W, H) * 0.42);
    const radius = corner === 'tl' ? `0 0 ${R} 0` : corner === 'tr' ? `0 0 0 ${R}` : corner === 'bl' ? `0 ${R} 0 0` : `${R} 0 0 0`;
    return {r: {x: right ? env.w - W : 0, y: bottom ? env.h - H : 0, w: W, h: H}, radius};
  };
  const k1 = inOutQuart(progress(p, 0, 0.62));
  const k2 = inOutQuart(progress(p, 0.3, 0.7));
  const a = panel(k1);
  const c = panel(k2);
  return layer('corner', [
    frame('from', from, {transform: tf({s: 1 - 0.04 * k1}), transformOrigin: `${right ? '0%' : '100%'} ${bottom ? '0%' : '100%'}`}),
    ...(k1 > 0 && k2 < 1 ? [box('panel', {...rectStyle(a.r), background: color || b.primary, borderRadius: a.radius})] : []),
    ...(k2 > 0 ? [windowOn('to', to, c.r, env, c.radius)] : []),
  ], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 14. Split screen / colour blocks

/** The frame divides into a footage panel and brand-colour blocks that slide in over the outgoing shot, rearrange once,
 *  and the next scene grows out of the last block. Needs `src` (or env.footage). */
export function splitBlocks({from, to, p, env, src, time = 0}: TransitionArgs & {src?: string; time?: number}): Node {
  const b = env.brand;
  const g = 10;
  const R = (x: number, y: number, w: number, h: number): Rect => ({x: x * env.w + g, y: y * env.h + g, w: w * env.w - 2 * g, h: h * env.h - 2 * g});
  const keys = [0, 0.32, 0.62, 1];
  const tracks: Record<string, Rect[]> = {
    foot: [R(-0.55, 0, 0.5, 1), R(0, 0, 0.5, 1), R(0.4, 0, 0.6, 0.62), R(0.4, 0, 0.6, 0.62)],
    b1: [R(1.05, 0, 0.5, 0.56), R(0.5, 0, 0.5, 0.56), R(0, 0, 0.4, 1), R(0, 0, 0.4, 1)],
    b2: [R(1.05, 0.56, 0.5, 0.44), R(0.5, 0.56, 0.5, 0.44), R(0.4, 0.62, 0.6, 0.38), R(0.4, 0.62, 0.6, 0.38)],
  };
  const at = (track: Rect[], delay: number): Rect => {
    const q = clamp(p - delay);
    for (let i = 0; i < keys.length - 1; i++) {
      if (q <= keys[i + 1]) return lerpRect(track[i], track[i + 1], inOutQuart(progress(q, keys[i], keys[i + 1] - keys[i])));
    }
    return track[track.length - 1];
  };
  const radius = b.radius * 1.5;
  const footSrc = src || env.footage;
  const foot = at(tracks.foot, 0);
  const b1 = at(tracks.b1, 0.03);
  const b2 = at(tracks.b2, 0.06);
  const grow = inOutQuart(progress(p, 0.66, 0.34));
  const children: Node[] = [
    frame('from', from, {transform: tf({s: 1 - 0.06 * ease.outCubic(progress(p, 0, 0.32))})}),
    box('b1', {...rectStyle(b1), background: b.primary, borderRadius: px(radius)}),
    footSrc
      ? box('foot', {...rectStyle(foot), overflow: 'hidden', borderRadius: px(radius)}, [media('m', footSrc, time, {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%'})])
      : box('foot', {...rectStyle(foot), background: b.deep, borderRadius: px(radius)}),
    box('b2', {...rectStyle(b2), background: darkGround(b), borderRadius: px(radius)}),
  ];
  if (grow > 0) children.push(fitInto('to', to, lerpRect(b2, fullRect(env), grow), env, radius * (1 - grow)));
  return layer('split', children, {overflow: 'hidden', background: b.background});
}

// ------------------------------------------------------------------ 15. Grid collage

/** The outgoing shot shrinks into one tile of a grid of footage tiles (the given stills or clips, cropped differently),
 *  the rows slide past each other, and the next scene grows out of a tile to fill the frame. */
export function gridCollage({from, to, p, env, sources, time = 0, seed = 2}: TransitionArgs & {sources?: string[]; time?: number; seed?: number}): Node {
  const b = env.brand;
  const srcs = (sources && sources.length ? sources : [env.footage, env.footage2].filter(Boolean)) as string[];
  const g = 14;
  const cols = 4;
  const rowsN = 3;
  const pitchX = (env.w - g) / cols;
  const pitchY = (env.h - g) / rowsN;
  const tw = pitchX - g;
  const th = pitchY - g;
  const radius = b.radius;
  const gather = inOutQuart(progress(p, 0, 0.34));
  const slideK = (row: number) => inOutQuart(progress(p, 0.34 + row * 0.04, 0.3));
  const shift = [0.5, -1, 0.5];
  const cell = (row: number, i: number): Rect => ({x: g + (i + shift[row] * slideK(row)) * pitchX, y: g + row * pitchY, w: tw, h: th});
  const children: Node[] = [];
  const r = rng(seed * 101);
  const crops = Array.from({length: rowsN * 7}, () => ({x: Math.round(r() * 100), y: Math.round(r() * 100), s: 1.15 + r() * 0.7}));
  for (let row = 0; row < rowsN; row++) {
    for (let i = -2; i <= cols; i++) {
      if (row === 1 && i === 1) continue;
      const idx = row * 7 + i + 2;
      const c = crops[idx];
      const pop = ease.outBack(progress(p, 0.06 + Math.hypot(i - 1, row - 1) * 0.035, 0.22), 1.2);
      if (pop <= 0) continue;
      const rect = cell(row, i);
      const src = srcs.length ? srcs[(idx + row) % srcs.length] : undefined;
      children.push(box(`t${row}_${i}`, {...rectStyle(rect), overflow: 'hidden', borderRadius: px(radius), transform: tf({s: 0.6 + 0.4 * pop}),
        opacity: Math.round(clamp(pop * 1.6) * 1000) / 1000, background: idx % 3 ? b.primary : lightTone(b)}, src ? [
        media('m', src, time, {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', objectPosition: `${c.x}% ${c.y}%`,
          transform: `scale(${c.s.toFixed(3)})`, transformOrigin: `${c.x}% ${c.y}%`}),
      ] : []));
    }
  }
  children.push(fitInto('from', from, lerpRect(fullRect(env), cell(1, 1), gather), env, radius * gather));
  const grow = inOutQuart(progress(p, 0.68, 0.32));
  if (grow > 0) children.push(fitInto('to', to, lerpRect(cell(1, 2), fullRect(env), grow), env, radius * (1 - grow)));
  return layer('grid', children, {overflow: 'hidden', background: darkGround(b)});
}

// ------------------------------------------------------------------ 16. Match cut on position

/** A match cut: the shared shape (`rect`, the outgoing shot's main shape) stays in place while the scenes swap around
 *  it (a quick vertical push, or a plain cut), morphing to `toRect`'s size, colour and corner radius. */
export function matchCut({from, to, p, env, rect, toRect, color, toColor, radius, toRadius, swap = 'push'}: TransitionArgs & {
  rect: Rect; toRect?: Rect; color?: string; toColor?: string; radius?: number; toRadius?: number; swap?: 'push' | 'cut';
}): Node {
  const b = env.brand;
  const target = toRect ?? rect;
  const m = ease.emphasized(progress(p, 0.25, 0.55));
  const pulse = 1 + 0.03 * Math.sin(Math.PI * progress(p, 0.25, 0.55));
  const r = lerpRect(rect, target, m);
  const c0 = color || b.primary;
  const c1 = toColor || emphasis(b);
  const rad = lerp(radius ?? Math.min(rect.w, rect.h) / 2, toRadius ?? b.radius * 2, m);
  const k = ease.standard(progress(p, 0.3, 0.4));
  const scenes = swap === 'cut'
    ? [p < 0.5 ? frame('from', from) : frame('to', to)]
    : [frame('from', from, {transform: tf({y: -k * env.h})}), frame('to', to, {transform: tf({y: (1 - k) * env.h})})];
  return layer('matchcut', [
    ...scenes,
    box('shape', {...rectStyle(r), background: mixColor(c0, c1, m), borderRadius: px(rad), transform: tf({s: pulse}), boxShadow: panelShadow(b, 'dialog')}),
  ], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 17. Light flash / flare

/** A flash of light covers the cut: the outgoing shot overexposes into a white bloom crossed by an anamorphic flare and
 *  the next shot comes out of it. On a flat brand: a solid white (or brand) flash, no flare or bloom. */
export function lightFlash({from, to, p, env, flare = true, color = 'white', at}: TransitionArgs & {flare?: boolean; color?: 'white' | 'brand'; at?: Pt}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const fill = color === 'brand' ? b.primary : b.surface;
  const f = p < 0.44 ? ease.inCubic(progress(p, 0.1, 0.34)) : p < 0.56 ? 1 : 1 - ease.outCubic(progress(p, 0.56, 0.4));
  const scene = p < 0.5 ? frame('from', from, flat ? {} : {filter: `brightness(${(1 + 1.6 * f).toFixed(3)}) saturate(${(1 - 0.4 * f).toFixed(3)})`})
    : frame('to', to, {filter: flat ? undefined : `brightness(${(1 + 1.6 * f).toFixed(3)})`, transform: tf({s: 1 + 0.04 * f})});
  if (flat) {
    return layer('flash', [scene, box('solid', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: fill,
      opacity: Math.round(clamp(f * 1.15) * 1000) / 1000})], {overflow: 'hidden'});
  }
  const cx = at?.x ?? lerp(env.w * 0.35, env.w * 0.62, p);
  const cy = at?.y ?? env.h * 0.42;
  const tint = mixColor(b.primary, b.surface, 0.45);
  const children: Node[] = [scene,
    box('bloom', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', opacity: Math.round(f * 1000) / 1000,
      background: `radial-gradient(circle at ${px(cx)} ${px(cy)}, ${rgba(fill, 1)} 0%, ${rgba(fill, 0.95)} ${Math.round(20 + 40 * f)}%, ${rgba(fill, 0)} ${Math.round(55 + 60 * f)}%)`}),
    box('solid', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: fill, opacity: Math.round(Math.pow(f, 3) * 1000) / 1000}),
  ];
  if (flare && f > 0.02) {
    const sw = env.w * (0.6 + 1.2 * f);
    children.push(box('streak', {position: 'absolute', left: px(cx - sw / 2), top: px(cy - env.h * 0.012), width: px(sw), height: px(env.h * 0.024), borderRadius: '50%',
      background: `linear-gradient(90deg, ${rgba(tint, 0)}, ${rgba(tint, 0.85)} 30%, ${rgba(b.surface, 1)} 50%, ${rgba(tint, 0.85)} 70%, ${rgba(tint, 0)})`,
      filter: 'blur(3px)', opacity: Math.round(clamp(f * 1.4) * 1000) / 1000}));
    [0.5, 1.25, 1.7].forEach((d, i) => {
      const gx = lerp(cx, env.w - cx, d);
      const gy = lerp(cy, env.h - cy, d);
      const gr = env.h * [0.05, 0.11, 0.035][i];
      children.push(box(`ghost${i}`, {position: 'absolute', left: px(gx - gr), top: px(gy - gr), width: px(2 * gr), height: px(2 * gr), borderRadius: '50%',
        background: `radial-gradient(circle, ${rgba(tint, 0.0)} 30%, ${rgba(tint, 0.35)} 70%, ${rgba(tint, 0)} 100%)`, opacity: o3(4.4 * f * (1 - f))}));
    });
  }
  return layer('flash', children, {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 18. Radial streak tunnel

/** The outgoing shot rushes into the centre as speed lines radiate outward (a seeded canvas), and the next shot bursts
 *  out of the vanishing point. Glossy: lines with fading tails over a soft centre glow; flat: solid hard lines. */
export function radialTunnel({from, to, p, env, at, count = 170, seed = 9}: TransitionArgs & {at?: Pt; count?: number; seed?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = at?.x ?? env.w / 2;
  const cy = at?.y ?? env.h / 2;
  const ground = darkGround(b);
  const ein = ease.inCubic(progress(p, 0, 0.5));
  const eout = ease.outExpo(progress(p, 0.46, 0.54));
  const dens = Math.sin(Math.PI * remap(p, 0.04, 0.92, 0, 1));
  const lineC = b.surface;
  const accC = emphasis(b) !== b.primary ? emphasis(b) : lightTone(b);
  const draw = (ctx: CanvasRenderingContext2D, w: number, h: number) => {
    const r = rng(seed * 4093);
    const sx = w / env.w;
    const ox = cx * sx;
    const oy = cy * (h / env.h);
    const far = Math.hypot(w, h) * 0.6;
    ctx.lineCap = flat ? 'butt' : 'round';
    for (let i = 0; i < count; i++) {
      const a = r() * Math.PI * 2;
      const z0 = r();
      const sp = 0.8 + r() * 1.4;
      const accent = r() < 0.18;
      const z = (z0 + p * sp * 2.2) % 1;
      const rad = 30 * sx + far * z * z;
      const len = (40 + 520 * z) * sx * dens;
      if (len < 2) continue;
      const x1 = ox + Math.cos(a) * rad;
      const y1 = oy + Math.sin(a) * rad;
      const x2 = ox + Math.cos(a) * (rad + len);
      const y2 = oy + Math.sin(a) * (rad + len);
      const alpha = clamp(dens * (0.25 + z));
      const colour = accent ? accC : lineC;
      ctx.lineWidth = (1.5 + 5 * z) * sx;
      if (flat) {
        ctx.strokeStyle = colour;
        ctx.globalAlpha = alpha > 0.3 ? 1 : 0;
      } else {
        const grad = ctx.createLinearGradient(x1, y1, x2, y2);
        grad.addColorStop(0, rgba(colour, 0));
        grad.addColorStop(1, rgba(colour, alpha));
        ctx.strokeStyle = grad;
        ctx.globalAlpha = 1;
      }
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  };
  const children: Node[] = [];
  if (!flat) {
    children.push(box('glow', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', opacity: Math.round(dens * 1000) / 1000,
      background: `radial-gradient(circle at ${px(cx)} ${px(cy)}, ${rgba(b.primary, 0.75)} 0%, ${rgba(b.primary, 0.2)} 30%, ${rgba(ground, 0)} 60%)`}));
  }
  if (ein < 1) {
    children.push(frame('from', from, {transform: tf({s: 1 + 2.6 * ein}), transformOrigin: `${px(cx)} ${px(cy)}`,
      filter: ein > 0.01 ? `blur(${(14 * ein).toFixed(1)}px) brightness(${(1 - 0.75 * ease.outCubic(progress(p, 0.08, 0.3))).toFixed(3)})` : undefined,
      opacity: o3(1 - ease.inCubic(progress(p, 0.22, 0.24)))}));
  }
  if (dens > 0.01) children.push(canvas('lines', draw, {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h)}));
  if (eout > 0) {
    const s = 0.08 + 0.92 * eout;
    children.push(frame('to', to, {transform: tf({s}), transformOrigin: `${px(cx)} ${px(cy)}`, borderRadius: px(60 * (1 - eout)),
      filter: eout < 0.99 ? `blur(${(10 * (1 - eout)).toFixed(1)}px)` : undefined}));
  }
  return layer('tunnel', children, {overflow: 'hidden', background: ground});
}

// ------------------------------------------------------------------ 19. UI element becomes the frame

/** A UI element (`rect`, e.g. a search field) lifts, then grows to fill the frame and becomes the next scene: its own
 *  surface and `label` give way to the next scene's content as it lands. */
export function uiToFrame({from, to, p, env, rect, radius, color, label}: TransitionArgs & {rect: Rect; radius?: number; color?: string; label?: string}): Node {
  const b = env.brand;
  const lift = ease.emphasizedDecelerate(progress(p, 0, 0.16)) * (1 - ease.emphasizedAccelerate(progress(p, 0.14, 0.1)));
  const k = ease.emphasized(progress(p, 0.12, 0.62));
  const r = lerpRect(rect, fullRect(env), k);
  const rad = lerp(radius ?? rect.h / 2, 0, k);
  const surface = color || b.surface;
  const cover = 1 - ease.standard(progress(p, 0.4, 0.3));
  const labelK = 1 - ease.emphasizedAccelerate(progress(p, 0.2, 0.2));
  const s = 1 + 0.035 * lift;
  const content: Node[] = [
    box('still', {position: 'absolute', left: px(-r.x), top: px(-r.y), width: px(env.w), height: px(env.h)}, [to]),
    ...(cover > 0 ? [box('surface', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: surface, opacity: Math.round(cover * 1000) / 1000})] : []),
    ...(label && labelK > 0 ? [text('label', label, {...typeStyle(b, Math.max(32, rect.h * 0.34), {weight: 500, color: b.muted, body: true}),
      position: 'absolute', left: px(rect.h * 0.42), top: px(rect.h / 2), transform: 'translateY(-50%)', opacity: Math.round(labelK * 1000) / 1000})] : []),
  ];
  return layer('uiframe', [
    frame('from', from, {transform: tf({s: 1 - 0.05 * k}), transformOrigin: `${px(rect.x + rect.w / 2)} ${px(rect.y + rect.h / 2)}`}),
    box('dim', {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', background: b.deep, opacity: o3(0.22 * k)}),
    box('element', {...rectStyle(r), overflow: 'hidden', borderRadius: px(rad), transform: tf({s}), boxShadow: k < 0.95 ? panelShadow(b, 'dialog') : undefined,
      border: k < 0.3 ? `2px solid ${b.line || b.soft2 || b.muted}` : undefined, boxSizing: 'border-box'}, content),
  ], {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 20. No cut: continuous camera

/** A camera stop on a large canvas: at time `t` look at canvas point (x, y) with `scale`; `dip` (0..1) zooms out by
 *  that fraction mid-move on the way into this stop (an arc that shows where the camera is going). */
export type CameraStop = {t: number; x: number; y: number; scale: number; dip?: number};

/** The camera at time `t` between waypoints (the standard easing between stops, scale in log space): the point looked at,
 *  the scale, and the CSS `transform` (origin 0 0) that puts the canvas in the frame. */
export function cameraAt(waypoints: CameraStop[], t: number, env: Env): {x: number; y: number; scale: number; transform: string; speed: number} {
  const w = [...waypoints].sort((a, c) => a.t - c.t);
  let x = w[0].x;
  let y = w[0].y;
  let scale = w[0].scale;
  let speed = 0;
  if (t >= w[w.length - 1].t) {
    const last = w[w.length - 1];
    x = last.x;
    y = last.y;
    scale = last.scale;
  } else if (t > w[0].t) {
    for (let i = 0; i < w.length - 1; i++) {
      const a = w[i];
      const c = w[i + 1];
      if (t >= a.t && t <= c.t) {
        const q = progress(t, a.t, c.t - a.t);
        const k = ease.standard(q);
        x = lerp(a.x, c.x, k);
        y = lerp(a.y, c.y, k);
        scale = Math.exp(lerp(Math.log(a.scale), Math.log(c.scale), k)) * (1 - (c.dip ?? 0) * Math.sin(Math.PI * k));
        speed = speedOf(ease.standard, q, 4) * (Math.hypot(c.x - a.x, c.y - a.y) > 1 ? 1 : 0);
        break;
      }
    }
  }
  return {x, y, scale, speed, transform: `translate(${px(env.w / 2)}, ${px(env.h / 2)}) scale(${scale.toFixed(4)}) translate(${px(-x)}, ${px(-y)})`};
}

/** One large canvas (`scene`, a Node laid out in canvas pixels, `size` its width and height) filmed by a moving camera
 *  with no cuts, with a slight motion blur while it travels. */
export function continuousCamera({scene, size, waypoints, t, env, blur = true}: {scene: Node; size: {w: number; h: number}; waypoints: CameraStop[]; t: number; env: Env; blur?: boolean}): Node {
  const cam = cameraAt(waypoints, t, env);
  return layer('camera', [
    box('canvas', {position: 'absolute', left: '0px', top: '0px', width: px(size.w), height: px(size.h), transformOrigin: '0 0', transform: cam.transform,
      filter: blur && cam.speed > 0.15 ? `blur(${(cam.speed * 3).toFixed(1)}px)` : undefined}, [scene]),
  ], {overflow: 'hidden', background: env.brand.background});
}

// ------------------------------------------------------------------ demo scenes (stand-ins for real shots)

/** A light scene with a title and three UI cards; returns the cards' rects (the pieces a zoom can lift). */
function cardsScene(key: string, env: Env, title: string): {node: Node; rects: Rect[]} {
  const b = env.brand;
  const cw = env.w * 0.24;
  const ch = env.h * 0.42;
  const gap = env.w * 0.04;
  const x0 = (env.w - 3 * cw - 2 * gap) / 2;
  const rects = [0, 1, 2].map((i) => ({x: x0 + i * (cw + gap), y: env.h * 0.4, w: cw, h: ch}));
  const cards = rects.map((r, i) => box(`card${i}`, {...rectStyle(r), background: b.surface, borderRadius: px(b.radius * 2),
    border: `2px solid ${b.line || b.soft2 || b.muted}`, boxSizing: 'border-box', boxShadow: panelShadow(b)}, [
    box('dot', {position: 'absolute', left: px(r.w * 0.1), top: px(r.w * 0.1), width: px(r.w * 0.18), height: px(r.w * 0.18), borderRadius: '50%',
      background: i === 1 ? b.primary : (b.soft2 || b.soft || b.line || b.muted)}),
    box('bar1', {position: 'absolute', left: px(r.w * 0.1), top: px(r.h * 0.5), width: px(r.w * 0.8), height: px(r.h * 0.07), borderRadius: px(r.h * 0.035), background: b.soft || b.background}),
    box('bar2', {position: 'absolute', left: px(r.w * 0.1), top: px(r.h * 0.66), width: px(r.w * 0.55), height: px(r.h * 0.07), borderRadius: px(r.h * 0.035), background: b.soft || b.background}),
    box('bar3', {position: 'absolute', left: px(r.w * 0.1), top: px(r.h * 0.82), width: px(r.w * (0.3 + 0.15 * i)), height: px(r.h * 0.07), borderRadius: px(r.h * 0.035),
      background: i === 1 ? b.primary : (b.soft2 || b.line || b.muted)}),
  ]));
  return {node: layer(key, [
    text('title', title, {...typeStyle(b, 88, {weight: 700}), position: 'absolute', left: '0px', width: '100%', top: px(env.h * 0.17), textAlign: 'center'}),
    ...cards,
  ], {background: b.background, overflow: 'hidden'}), rects};
}

/** A light scene with a search field; returns the field's rect. */
function searchScene(key: string, env: Env, placeholder: string): {node: Node; rect: Rect} {
  const b = env.brand;
  const rect = {x: env.w * 0.24, y: env.h * 0.47, w: env.w * 0.52, h: env.h * 0.12};
  return {node: layer(key, [
    text('title', 'Find it fast', {...typeStyle(b, 88, {weight: 700}), position: 'absolute', left: '0px', width: '100%', top: px(env.h * 0.27), textAlign: 'center'}),
    box('field', {...rectStyle(rect), background: b.surface, borderRadius: px(rect.h / 2), border: `2px solid ${b.line || b.soft2 || b.muted}`, boxSizing: 'border-box'}, [
      text('ph', placeholder, {...typeStyle(b, Math.max(32, rect.h * 0.34), {weight: 500, color: b.muted, body: true}), position: 'absolute', left: px(rect.h * 0.42),
        top: px(rect.h / 2 - 2), transform: 'translateY(-50%)'}),
      box('go', {position: 'absolute', right: px(rect.h * 0.16), top: px(rect.h * 0.16), width: px(rect.h * 0.68 - 4), height: px(rect.h * 0.68 - 4), borderRadius: '50%', background: b.primary}),
    ]),
  ], {background: b.background, overflow: 'hidden'}), rect};
}

/** A scene with a title beside the match cut's shared shape (the shape itself is drawn by the transition). */
function besideScene(key: string, env: Env, title: string, tone: 'light' | 'dark'): Node {
  const b = env.brand;
  const fg = tone === 'light' ? b.ink : b.surface;
  return layer(key, [
    text('title', title, {...typeStyle(b, 120, {weight: 700, color: fg}), position: 'absolute', left: px(env.w * 0.47), top: px(env.h * 0.42)}),
    box('line', {position: 'absolute', left: px(env.w * 0.47), top: px(env.h * 0.6), width: px(env.w * 0.3), height: px(14), borderRadius: px(7), background: rgba(fg, 0.18)}),
  ], {background: tone === 'light' ? b.background : darkGround(b), overflow: 'hidden'});
}

const footOr = (env: Env, which: 1 | 2, fallback: Node): Node => {
  const src = which === 2 ? env.footage2 || env.footage : env.footage;
  return src ? footageScene(which === 2 ? 'foot2' : 'foot', src) : fallback;
};

/** The three panels of the continuous-camera demo, side by side on one canvas. */
function cameraCanvas(env: Env): {node: Node; size: {w: number; h: number}; centres: Pt[]} {
  const b = env.brand;
  const step = env.w * 1.1;
  const size = {w: step * 2 + env.w, h: env.h};
  const words = ['Plan', 'Build', 'Ship'];
  const centres = words.map((_, i) => ({x: i * step + env.w / 2, y: env.h / 2}));
  const panels: Node[] = words.map((word, i) => {
    const tone = i === 1 ? b.primary : b.surface;
    const fg = i === 1 ? b.surface : b.ink;
    return box(`panel${i}`, {position: 'absolute', left: px(i * step + env.w * 0.12), top: px(env.h * 0.16), width: px(env.w * 0.76), height: px(env.h * 0.68),
      background: tone, borderRadius: px(b.radius * 3), border: i === 1 ? undefined : `2px solid ${b.line || b.soft2 || b.muted}`, boxSizing: 'border-box', boxShadow: panelShadow(b)}, [
      text('n', `0${i + 1}`, {...typeStyle(b, 44, {weight: 600, color: i === 1 ? rgba(b.surface, 0.75) : b.muted, body: true}), position: 'absolute', left: px(env.w * 0.06), top: px(env.h * 0.08)}),
      text('w', word, {...typeStyle(b, 160, {weight: 800, color: fg, tracking: -0.02}), position: 'absolute', left: px(env.w * 0.06), top: px(env.h * 0.26)}),
      box('bar', {position: 'absolute', left: px(env.w * 0.06), top: px(env.h * 0.52), width: px(env.w * (0.22 + i * 0.12)), height: px(18), borderRadius: px(9),
        background: i === 1 ? rgba(b.surface, 0.5) : b.primary}),
    ]);
  });
  const links: Node[] = [0, 1].map((i) => box(`link${i}`, {position: 'absolute', left: px(i * step + env.w * 0.88), top: px(env.h / 2 - 4), width: px(step - env.w * 0.76),
    height: px(8), borderRadius: px(4), background: b.line || b.soft2 || b.muted}));
  return {node: box('canvas', {position: 'absolute', left: '0px', top: '0px', width: px(size.w), height: px(size.h)}, [...links, ...panels]), size, centres};
}

// ------------------------------------------------------------------ catalogue

export const transitionEffects: EffectSpec[] = [
  {id: 'cut-on-beat', n: 1, name: 'Hard cut on the beat', group: 'transition',
    what: 'Plain hard cuts that land on the music\'s beats, with no punch-in by default (the next point within an act). `shotOnBeat(beats, t)` says which shot shows; `punch` (or `beatPunch(since)`) adds an optional short punch-in.',
    call: 'cutOnBeat({from, to, p, env, at?: 0.5, punch?: 0, span?: 0.12}); shotOnBeat(beats, t) -> {index, since, beat}; beatPunch(since, amount?: 0.06) -> scale',
    flat: 'Same (a cut has no style).',
    seconds: 1.8, demo: (t, env) => {
      const shots = [demoScene('s0', env, 'Before', 'light'), footOr(env, 1, demoScene('s1', env, 'Now', 'dark')), demoScene('s2', env, 'After', 'brand'), footOr(env, 2, demoScene('s3', env, 'Next', 'dark'))];
      const {index} = shotOnBeat([0.4, 0.8, 1.2], t);
      return layer('cutdemo', [frame(`shot${index}`, shots[index])]);
    }},
  {id: 'glitch-slices', n: 2, name: 'Glitch / RGB split', group: 'transition',
    what: 'The frame tears into horizontal slices that jump sideways with colour fringes; slices of the next shot flicker through, then it snaps clean onto the next shot.',
    call: 'glitchSlices({from, to, p, env, seed?: 7, intensity?: 1})',
    flat: 'Same: the fringes are offset copies tinted in the brand\'s primary and light tone, and the digital blocks are hard-edged; no scanline glow.',
    seconds: 1.4, demo: (t, env) => glitchSlices({...demoPair(t, env, 0.9, 0.25), env})},
  {id: 'static-flash', n: 3, name: 'TV static flash', group: 'transition',
    what: 'Static fills the frame, flashes to a solid white (or the brand colour), and the next shot lands under the flash.',
    call: 'staticFlash({from, to, p, env, flash?: "white" | "brand", seed?: 3})',
    flat: 'The static is hard square blocks in the brand\'s colours (no fine grain); the flash is a solid colour.',
    seconds: 1.4, demo: (t, env) => staticFlash({...demoPair(t, env, 1.0, 0.2), from: footOr(env, 1, demoScene('from', env, 'Before', 'light')), env})},
  {id: 'whip-pan', n: 4, name: 'Whip with motion blur', group: 'transition',
    what: 'Both shots on one strip whip past with a directional motion-blur trail at full speed and land sharp on the next shot.',
    call: 'whipPan({from, to, p, env, direction?: "left" | "right" | "up" | "down"})',
    flat: 'Same (motion blur is motion, not decoration).',
    seconds: 1.2, demo: (t, env) => whipPan({...demoPair(t, env, 0.7, 0.25), env, direction: 'left'})},
  {id: 'zoom-blur', n: 5, name: 'Zoom blur dissolve', group: 'transition',
    what: 'The outgoing scene\'s cards rush toward the viewer in a stagger with a zoom blur, the scene clears, and the next one comes in from behind, sharpening. Old out, then new in.',
    call: 'zoomBlur({from, to, p, env, pieces?: [{x, y, w, h}]})',
    flat: 'Same (blur is motion).',
    seconds: 1.4, demo: (t, env) => {
      const c = cardsScene('from', env, 'Before');
      return zoomBlur({from: c.node, to: demoScene('to', env, 'After', 'brand'), p: progress(t, 0.2, 1.0), env, pieces: c.rects});
    }},
  {id: 'zoom-through', n: 6, name: 'Zoom-through into an object', group: 'transition',
    what: 'A brand-coloured object (a sparkle star by default) pops into the shot with a window in it; the camera flies into it and comes out in the next scene.',
    call: 'zoomThrough({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "tile" | "circle", at?: {x, y}, size?, color?})',
    flat: 'Same: a solid, hard-edged object.',
    seconds: 1.5, demo: (t, env) => zoomThrough({...demoPair(t, env, 1.2, 0.15), to: footOr(env, 2, demoScene('to', env, 'After', 'brand')), env, shape: 'star4'})},
  {id: 'shape-reveal', n: 7, name: 'Shape mask reveal', group: 'transition',
    what: 'The next shot appears through a growing, turning shape (4-point star by default), a brand-coloured band of the same shape leading its edge; grows on the standard easing. For a launch reveal use `shape: "circle"`.',
    call: 'shapeReveal({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "circle" | "square" | "tile", at?: {x, y}, turn?: 45, color?})',
    flat: 'Same: hard edges and a solid band.',
    seconds: 1.3, demo: (t, env) => shapeReveal({...demoPair(t, env, 1.0, 0.15), to: footOr(env, 2, demoScene('to', env, 'After', 'brand')), env})},
  {id: 'binocular', n: 8, name: 'Binocular / circle mask', group: 'transition', footage: true,
    what: 'Footage seen through two circles over a wall of big repeated type; the circles open and drift, then grow until the footage fills the frame.',
    call: 'binocular({p, env, src?, to?, word?: "Focus", circles?: 2, time?})',
    flat: 'Same: solid and outlined type, hard circles with a solid ring.',
    seconds: 2.4, demo: (t, env) => binocular({p: progress(t, 0, 2.4), env, word: 'Focus'})},
  {id: 'iris', n: 9, name: 'Iris / circle expand', group: 'transition',
    what: 'A circle grows from a point until it fills the frame and opens the next scene, a brand-coloured ring leading its edge (standard easing: quick open, soft landing at the corners).',
    call: 'iris({from, to, p, env, at?: {x, y}, ring?: true})',
    flat: 'Same: a hard-edged circle and a solid ring (no glow).',
    seconds: 1.6, demo: (t, env) => iris({...demoPair(t, env), env, at: {x: env.w * 0.5, y: env.h * 0.5}})},
  {id: 'color-bloom', n: 10, name: 'Colour bloom wipe', group: 'transition',
    what: 'A blob of brand colour blooms from a point until it fills the frame (standard easing), then the next scene\'s content rises onto it (emphasized decelerate).',
    call: 'colorBloom({from, to, p, env, at?: {x, y}, color?, seed?})',
    flat: 'A hard-edged organic blob in a solid colour (no blur or glowing core).',
    seconds: 1.5, demo: (t, env) => colorBloom({...demoPair(t, env, 1.2, 0.15), env})},
  {id: 'curve-sweep', n: 11, name: 'Curved-shape sweep', group: 'transition',
    what: 'Large curved bands sweep across (a light brand tint, then the primary) on the standard easing, and the last carries the next scene in behind its curved edge.',
    call: 'curveSweep({from, to, p, env, direction?: "right" | "left" | "up" | "down", bulge?: 0.22})',
    flat: 'Same: solid, hard-edged bands.',
    seconds: 1.4, demo: (t, env) => curveSweep({...demoPair(t, env, 1.1, 0.15), env})},
  {id: 'push-slide', n: 12, name: 'Push / slide', group: 'transition',
    what: 'Shared axis X/Y: the whole layout slides out as the next slides in on the standard easing (a sequence of steps or proof points). The outgoing scene clears the edge (102%) so no sliver lingers; whole-pixel positions; the last frame is the next scene alone. No blur by default; `blur: true` adds a light motion blur at full speed.',
    call: 'pushSlide({from, to, p, env, direction?: "left" | "right" | "up" | "down", blur?: false})  // about dur("long2")',
    flat: 'Same (no blur by default on any brand).',
    seconds: 1.2, demo: (t, env) => pushSlide({...demoPair(t, env, dur('long2'), 0.15), env, direction: 'left'})},
  {id: 'corner-expand', n: 13, name: 'Corner panel expand', group: 'transition',
    what: 'A brand-coloured panel with a big rounded leading corner grows from one corner to cover the frame; the next scene follows it out of the same corner.',
    call: 'cornerExpand({from, to, p, env, corner?: "bl" | "br" | "tl" | "tr", color?})',
    flat: 'Same: a solid panel.',
    seconds: 1.4, demo: (t, env) => cornerExpand({...demoPair(t, env, 1.1, 0.15), to: footOr(env, 2, demoScene('to', env, 'After', 'brand')), env, corner: 'bl'})},
  {id: 'split-blocks', n: 14, name: 'Split screen / colour blocks', group: 'transition', footage: true,
    what: 'The frame divides into a footage panel and brand-colour blocks that slide in, rearrange once, and the next scene grows out of the last block.',
    call: 'splitBlocks({from, to, p, env, src?, time?})',
    flat: 'Same: solid blocks.',
    seconds: 2.4, demo: (t, env) => splitBlocks({...demoPair(t, env, 2.1, 0.15), env})},
  {id: 'grid-collage', n: 15, name: 'Grid collage', group: 'transition', footage: true,
    what: 'The outgoing shot shrinks into one tile of a grid of footage tiles, the rows slide past each other, and the next scene grows out of a tile.',
    call: 'gridCollage({from, to, p, env, sources?: [src, ...], time?, seed?})',
    flat: 'Same: solid tile gaps on the brand\'s dark ground.',
    seconds: 2.6, demo: (t, env) => gridCollage({...demoPair(t, env, 2.3, 0.15), env})},
  {id: 'match-cut', n: 16, name: 'Match cut on position', group: 'transition',
    what: 'Container transform: the outgoing shot\'s main shape stays in place while the scenes swap around it (standard easing), morphing to the next shot\'s shape, size and colour on the emphasized path; the plain-cut swap has no punch-in.',
    call: 'matchCut({from, to, p, env, rect: {x, y, w, h}, toRect?, color?, toColor?, radius?, toRadius?, swap?: "push" | "cut"})',
    flat: 'Same: solid shape (a shadow only where the brand allows dialog shadows).',
    seconds: 1.5, demo: (t, env) => {
      const s = env.h * 0.34;
      const rect = {x: env.w * 0.27 - s / 2, y: env.h / 2 - s / 2, w: s, h: s};
      const s2 = env.h * 0.42;
      return matchCut({from: besideScene('from', env, 'Before', 'light'), to: besideScene('to', env, 'After', 'dark'), p: progress(t, 0.15, 1.2), env,
        rect, toRect: {x: env.w * 0.27 - s2 / 2, y: env.h / 2 - s2 / 2, w: s2, h: s2}, toRadius: env.brand.radius * 3, toColor: emphasis(env.brand, true)});
    }},
  {id: 'light-flash', n: 17, name: 'Light flash / flare', group: 'transition',
    what: 'The outgoing shot overexposes into a white bloom crossed by an anamorphic flare, and the next shot comes out of the light.',
    call: 'lightFlash({from, to, p, env, flare?: true, color?: "white" | "brand", at?: {x, y}})',
    flat: 'A solid white (or brand) flash covers the cut: no flare, bloom or overexposure.',
    seconds: 1.3, demo: (t, env) => lightFlash({...demoPair(t, env, 0.9, 0.2), from: footOr(env, 1, demoScene('from', env, 'Before', 'light')), env})},
  {id: 'radial-tunnel', n: 18, name: 'Radial streak tunnel', group: 'transition',
    what: 'The outgoing shot rushes into the centre as speed lines radiate outward, and the next shot bursts out of the vanishing point.',
    call: 'radialTunnel({from, to, p, env, at?: {x, y}, count?: 170, seed?})',
    flat: 'Solid hard lines on the brand\'s dark ground, no fading tails or centre glow.',
    seconds: 1.4, demo: (t, env) => radialTunnel({...demoPair(t, env, 1.1, 0.15), env})},
  {id: 'ui-to-frame', n: 19, name: 'UI element becomes the frame', group: 'transition',
    what: 'Container transform: a UI element (here a search field) lifts, grows to fill the frame on the emphasized easing and becomes the next scene.',
    call: 'uiToFrame({from, to, p, env, rect: {x, y, w, h}, radius?, color?, label?})',
    flat: 'Same (the lift shadow only where the brand allows dialog shadows).',
    seconds: 1.5, demo: (t, env) => {
      const s = searchScene('from', env, 'Ask anything');
      return uiToFrame({from: s.node, to: demoScene('to', env, 'After', 'brand'), p: progress(t, 0.15, 1.2), env, rect: s.rect, label: 'Ask anything'});
    }},
  {id: 'continuous-camera', n: 20, name: 'No cut: continuous camera', group: 'transition',
    what: 'One large canvas filmed by a camera that glides between stops (standard easing, zooming out mid-move), with no cuts.',
    call: 'continuousCamera({scene, size: {w, h}, waypoints: [{t, x, y, scale, dip?}], t, env}); cameraAt(waypoints, t, env) -> {x, y, scale, transform}',
    flat: 'Same.',
    seconds: 3, demo: (t, env) => {
      const c = cameraCanvas(env);
      const [a, b2, c3] = c.centres;
      return continuousCamera({scene: c.node, size: c.size, env, t, waypoints: [
        {t: 0, ...a, scale: 1}, {t: 0.3, ...a, scale: 1}, {t: 1.3, ...b2, scale: 1, dip: 0.35}, {t: 1.7, ...b2, scale: 1}, {t: 2.7, ...c3, scale: 1, dip: 0.35}]});
    }},
  {id: 'shared-axis-z', n: 68, name: 'Shared axis Z (deeper / back out)', group: 'transition',
    what: 'Going deeper into something or coming back out: scale and fade together. A scene\'s ground comes from its root node\'s background (else the brand\'s): it stays full-frame (crossfading when the two differ) and only the content scales, so nothing reads as a card. "in": the old content grows to 1.06 as it fades out over the first 35%, the new content grows from 0.92 as it fades in; "out" mirrors it. The two scenes\' contents are never on screen together.',
    call: 'sharedAxisZ({from, to, p, env, direction?: "in" | "out", ground?})  // about dur("long2") to dur("long4")',
    flat: 'Same: a plain fade and scale over the brand\'s solid ground (no blur, no glow).',
    seconds: 2.6, demo: (t, env) => {
      const deep = demoScene('deep', env, 'Details', 'brand');
      const top = demoScene('top', env, 'Overview', 'light');
      return t < 1.3
        ? sharedAxisZ({from: top, to: deep, p: progress(t, 0.25, dur('long4')), env, direction: 'in'})
        : sharedAxisZ({from: deep, to: top, p: progress(t, 1.55, dur('long4')), env, direction: 'out'});
    }},
  {id: 'fade-through', n: 69, name: 'Fade through', group: 'transition',
    what: 'Changing topic with no shared element: the old scene fades out fully (emphasized accelerate, gone by 40%), then the new one fades in while growing from 0.92 to full size (emphasized decelerate). No ghosting: the two never overlap.',
    call: 'fadeThrough({from, to, p, env, ground?})  // about dur("long2")',
    flat: 'Same: a plain fade over the brand\'s solid ground.',
    seconds: 1.5, demo: (t, env) => fadeThrough({...demoPair(t, env, dur('long4'), 0.3), env})},
];
