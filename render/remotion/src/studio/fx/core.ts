/**
 * The motion effects library (`fx`): framework-free, every effect a pure function of time.
 *
 * An effect returns a `Node` tree (styled boxes, text, media, trusted SVG, canvas drawings) for one moment. The same tree
 * is drawn by `fx/dom.ts` (plain HTML: /brag runs, previews) and by the kit's `<FxNode>` (Remotion films), so both make
 * identical frames. Nothing here reads a clock, the network or global state: same arguments, same frame.
 *
 * Coordinates are pixels on the film's frame (1920x1080 landscape, 1080x1920 portrait). Lengths in styles are strings
 * with units ('120px', '50%'); unitless values (opacity, zIndex, fontWeight, lineHeight) are numbers.
 *
 * Brand rules: colours and fonts come from the brand (the design system's film palette). When the brand is flat
 * (`effects.gradients === false`), effects never draw gradients, glows, flares or soft blobs: each has a hard-edged
 * variant. The accent colour is for brand moments only when `effects.accent === 'brand-only'`. Text a viewer reads is
 * never under 32 px.
 */

import {easing} from './tokens';

// ------------------------------------------------------------------ types

export type Brand = {
  primary: string;
  deep: string;
  accent: string;
  ink: string;
  muted: string;
  surface: string;
  background: string;
  soft?: string;
  soft2?: string;
  line?: string;
  success?: string;
  warning?: string;
  danger?: string;
  display: string;
  body: string;
  radius: number;
  dark_ground?: string | null;
  effects?: {
    gradients?: boolean;
    shadows?: 'none' | 'dialogs' | 'soft' | 'rich' | string;
    label_case?: 'upper' | 'sentence' | string;
    accent?: 'any' | 'brand-only' | string;
    dark_ground?: string | null;
  };
};

export type Style = {[property: string]: string | number | undefined};

export type Node = {
  /** Stable within its parent: renderers reuse the element with the same key from frame to frame. */
  key: string;
  tag?: 'div' | 'span' | 'img' | 'video' | 'canvas' | 'svg';
  style?: Style;
  text?: string;
  /** Trusted SVG markup built by this library only (never text from a model or a user). */
  svg?: string;
  /** Media for img / video (a still or a clip); `time` is the second of the clip to show (videos are seeked, never played). */
  src?: string;
  time?: number;
  /** Canvas drawing, called every frame with the canvas's own pixel size. Must be pure. */
  draw?: (ctx: CanvasRenderingContext2D, width: number, height: number) => void;
  children?: Node[];
};

/** What every effect and demo receives besides its own options. */
export type Env = {
  w: number;
  h: number;
  brand: Brand;
  /** Sample media for demos and footage effects: a still or clip path, a product screen, the logo (SVG or PNG path). */
  footage?: string;
  footage2?: string;
  screen?: string;
  logo?: string;
};

export type EffectSpec = {
  /** Kebab-case id, unique across the library. */
  id: string;
  /** The number in the effect list (1-71). */
  n: number;
  name: string;
  group: 'transition' | 'type' | 'ui' | 'shape';
  /** What the viewer sees, in one or two sentences. */
  what: string;
  /** The exported function and its signature, as a reader would call it. */
  call: string;
  /** What the effect does on a flat brand (no gradients, glows or flares). */
  flat: string;
  /** Needs footage or stills to show (`env.footage`). */
  footage?: boolean;
  /** Seconds the demo runs. */
  seconds: number;
  /** The demo: the effect in use at local time `t` (0..seconds) on the full frame. */
  demo: (t: number, env: Env) => Node;
};

// ------------------------------------------------------------------ numbers

export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
/** 0..1 progress of `t` through [start, start + duration], clamped. */
export const progress = (t: number, start: number, duration: number) => (duration <= 0 ? (t >= start ? 1 : 0) : clamp((t - start) / duration));
/** Maps v from [a, b] to [c, d], clamped. */
export const remap = (v: number, a: number, b: number, c: number, d: number) => lerp(c, d, clamp((v - a) / (b - a || 1)));

export const ease = {
  linear: (k: number) => k,
  inCubic: (k: number) => k * k * k,
  outCubic: (k: number) => 1 - Math.pow(1 - k, 3),
  inOutCubic: (k: number) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
  outExpo: (k: number) => (k >= 1 ? 1 : 1 - Math.pow(2, -10 * k)),
  inExpo: (k: number) => (k <= 0 ? 0 : Math.pow(2, 10 * k - 10)),
  inOutExpo: (k: number) => (k <= 0 ? 0 : k >= 1 ? 1 : k < 0.5 ? Math.pow(2, 20 * k - 10) / 2 : (2 - Math.pow(2, -20 * k + 10)) / 2),
  /** Slight overshoot, then settle (an entrance with life). */
  outBack: (k: number, s = 1.4) => 1 + (s + 1) * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2),
  /** Motion tokens (tokens.ts): cubic-bezier(0.2, 0, 0, 1), most movement. */
  standard: easing.standard,
  /** Motion tokens: cubic-bezier(0.05, 0.7, 0.1, 1), things entering (hero cards, the reveal). */
  emphasizedDecelerate: easing.emphasizedDecelerate,
  /** Motion tokens: cubic-bezier(0.3, 0, 0.8, 0.15), things leaving. */
  emphasizedAccelerate: easing.emphasizedAccelerate,
  /** Motion tokens: Material's emphasized path, container transforms (a card or screen growing to fill the frame). */
  emphasized: easing.emphasized,
};

/** A damped spring from 0 to 1 over time `t` seconds (closed form, so any frame can be computed alone). */
export function spring(t: number, {frequency = 2.2, damping = 0.72}: {frequency?: number; damping?: number} = {}): number {
  if (t <= 0) return 0;
  const w = 2 * Math.PI * frequency;
  if (damping >= 1) return 1 - (1 + w * t) * Math.exp(-w * t);
  const wd = w * Math.sqrt(1 - damping * damping);
  return 1 - Math.exp(-damping * w * t) * (Math.cos(wd * t) + ((damping * w) / wd) * Math.sin(wd * t));
}

/** The start time of item `i` of `n` when they stagger across `span` seconds after `start`. */
export const stagger = (i: number, n: number, span: number, start = 0) => start + (n <= 1 ? 0 : (span * i) / (n - 1));

/** A seeded random generator (mulberry32): `rng(seed)()` gives the same sequence every frame. */
export function rng(seed: number): () => number {
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A seeded generator from several parts (an id and an index, say), well mixed: `rngFor(seed, i)` for item i. Prefer it
 *  to `rng(seed + i)`, whose first values are correlated for consecutive seeds. */
export const rngFor = (...parts: (number | string)[]) => rng(hashString(parts.join('|')));

/** Smooth 1D value noise in [-1, 1] (for drift and flicker that never repeats visibly). */
export function noise(x: number, seed = 1): number {
  const i = Math.floor(x);
  const f = x - i;
  const hash = (n: number) => {
    const r = rng(n * 7919 + seed * 104729);
    return r() * 2 - 1;
  };
  const u = f * f * (3 - 2 * f);
  return lerp(hash(i), hash(i + 1), u);
}

/** A string's stable number (for seeds from ids). */
export function hashString(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}

// ------------------------------------------------------------------ colour and brand

export function rgb(hex: string): [number, number, number] {
  let h = hex.replace('#', '').trim();
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const n = parseInt(h.slice(0, 6), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export const rgba = (hex: string, alpha: number) => {
  const [r, g, b] = rgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${clamp(alpha)})`;
};

export function mixColor(a: string, b: string, k: number): string {
  const [r1, g1, b1] = rgb(a);
  const [r2, g2, b2] = rgb(b);
  const c = (x: number, y: number) => Math.round(lerp(x, y, clamp(k))).toString(16).padStart(2, '0');
  return `#${c(r1, r2)}${c(g1, g2)}${c(b1, b2)}`;
}

export function luminance(hex: string): number {
  const ch = rgb(hex).map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

/** The brand's readable text colour on a fill (its ink or its surface). */
export const onFill = (brand: Brand, fill: string) => (luminance(fill) > 0.4 ? brand.ink : brand.surface);

/** True when the brand forbids gradients, glows and flares: effects use their hard-edged variants. */
export const isFlat = (brand: Brand) => brand.effects?.gradients === false;

/** The colour for emphasis: the accent when the brand allows it here, else the primary. */
export const emphasis = (brand: Brand, brandMoment = false) =>
  brand.effects?.accent === 'brand-only' && !brandMoment ? brand.primary : brand.accent || brand.primary;

/** The brand's dark ground for dark scenes (never its ink colour). */
export const darkGround = (brand: Brand) => brand.effects?.dark_ground || brand.dark_ground || mixColor(brand.deep || brand.primary, '#000000', 0.55);

/** Labels in the brand's case. */
export const labelCase = (brand: Brand, s: string) => (brand.effects?.label_case === 'upper' ? s.toUpperCase() : s);

/** A shadow the brand allows for a raised panel (none on flat brands without dialog shadows). */
export function panelShadow(brand: Brand, level: 'card' | 'dialog' = 'card'): string | undefined {
  const s = brand.effects?.shadows || 'soft';
  if (s === 'none' || (s === 'dialogs' && level !== 'dialog')) return undefined;
  const a = s === 'rich' ? 0.28 : 0.16;
  return `0 24px 60px ${rgba(brand.deep || brand.ink, a)}`;
}

// ------------------------------------------------------------------ node builders

export const FULL: Style = {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%'};

export const px = (v: number) => `${Math.round(v * 100) / 100}px`;

/** A CSS transform from named parts (translate in px, scale, rotations in degrees, z in px). */
export function tf(p: {x?: number; y?: number; z?: number; s?: number; sx?: number; sy?: number; r?: number; rx?: number; ry?: number; skewX?: number; perspective?: number}): string {
  const out: string[] = [];
  if (p.perspective) out.push(`perspective(${px(p.perspective)})`);
  if (p.x || p.y || p.z) out.push(`translate3d(${px(p.x || 0)}, ${px(p.y || 0)}, ${px(p.z || 0)})`);
  if (p.rx) out.push(`rotateX(${p.rx}deg)`);
  if (p.ry) out.push(`rotateY(${p.ry}deg)`);
  if (p.r) out.push(`rotate(${p.r}deg)`);
  if (p.skewX) out.push(`skewX(${p.skewX}deg)`);
  const sx = (p.s ?? 1) * (p.sx ?? 1);
  const sy = (p.s ?? 1) * (p.sy ?? 1);
  if (sx !== 1 || sy !== 1) out.push(`scale(${sx}, ${sy})`);
  return out.join(' '); // '' for no transform, so it composes: `translate(-50%, 0) ${tf(...)}`
}

export const box = (key: string, style: Style, children?: Node[]): Node => ({key, style, children});
export const text = (key: string, value: string, style: Style): Node => ({key, tag: 'span', text: value, style});
export const layer = (key: string, children: Node[], style: Style = {}): Node => ({key, style: {...FULL, ...style}, children});
export const image = (key: string, src: string, style: Style): Node => ({key, tag: 'img', src, style: {objectFit: 'cover', ...style}});
export const video = (key: string, src: string, time: number, style: Style): Node => ({key, tag: 'video', src, time, style: {objectFit: 'cover', ...style}});
export const canvas = (key: string, draw: Node['draw'], style: Style = FULL): Node => ({key, tag: 'canvas', draw, style});
export const svg = (key: string, markup: string, style: Style): Node => ({key, tag: 'svg', svg: markup, style});

/** Media for a path: a video node when it looks like a clip, else an image. */
export const media = (key: string, src: string, time: number, style: Style): Node =>
  /\.(mp4|webm|mov)$/i.test(src) ? video(key, src, time, style) : image(key, src, style);

/** Type in the brand's display or body font. */
export function typeStyle(brand: Brand, size: number, opts: {weight?: number; color?: string; body?: boolean; tracking?: number} = {}): Style {
  return {
    fontFamily: `${opts.body ? brand.body : brand.display}, system-ui, sans-serif`,
    fontSize: px(Math.max(32, size)),
    fontWeight: opts.weight ?? 600,
    color: opts.color ?? brand.ink,
    lineHeight: 1.1,
    letterSpacing: opts.tracking ? `${opts.tracking}em` : undefined,
    whiteSpace: 'pre',
  };
}

/** A plain demo panel in the brand (a stand-in scene for transitions to move between). */
export function demoScene(key: string, env: Env, label: string, tone: 'light' | 'dark' | 'brand' = 'light'): Node {
  const b = env.brand;
  const bg = tone === 'dark' ? darkGround(b) : tone === 'brand' ? b.primary : b.background;
  const fg = tone === 'light' ? b.ink : b.surface;
  return layer(key, [
    box('card', {position: 'absolute', left: px(env.w * 0.18), top: px(env.h * 0.26), width: px(env.w * 0.64), height: px(env.h * 0.48),
      background: tone === 'light' ? b.surface : 'transparent', border: `2px solid ${tone === 'light' ? (b.line || b.soft2 || b.muted) : rgba(fg, 0.4)}`,
      borderRadius: px(b.radius * 2), boxShadow: tone === 'light' ? panelShadow(b) : undefined}),
    text('label', label, {...typeStyle(b, 96, {color: fg}), position: 'absolute', left: '0px', width: '100%', top: px(env.h * 0.44), textAlign: 'center'}),
  ], {background: bg, overflow: 'hidden'});
}

/** Places a node full-frame inside a positioned wrapper (for transitions that move whole scenes). */
export const frame = (key: string, child: Node, style: Style = {}): Node => ({key, style: {...FULL, overflow: 'hidden', ...style}, children: [child]});

/** A scene's ground: its root node's `background` (or `backgroundColor`) when it has one. Transitions that scale a scene
 *  keep this ground full-frame and scale only the content above it. */
export function groundOf(scene: Node): string | undefined {
  const v = scene.style?.background ?? scene.style?.backgroundColor;
  return typeof v === 'string' && v.trim() ? v : undefined;
}

/** The scene without its root background (its content only), for drawing over a full-frame ground. */
export const withoutGround = (scene: Node): Node => ({...scene, style: {...(scene.style || {}), background: undefined, backgroundColor: undefined}});

/** True for a plain hex colour (#rgb or #rrggbb), the colours `mixColor` can blend. */
export const isHex = (v: string | undefined): v is string => !!v && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v.trim());

/** A transition's call: the outgoing and incoming scenes and progress 0..1. */
export type TransitionArgs = {from: Node; to: Node; p: number; env: Env};

/**
 * The frame of an image sequence at time `t` (footage in HTML pages: headless browsers often cannot decode H.264, so a
 * clip is extracted to numbered PNG or JPEG frames once and shown frame by frame). `pattern` holds `%05d` for the number
 * (1-based), e.g. `work/broll/team/f%05d.png`; the sequence loops when `loop` is set, else holds its last frame.
 */
export function sequenceFrame(pattern: string, fps: number, count: number, t: number, loop = false): string {
  const raw = Math.floor(Math.max(0, t) * fps);
  const n = (loop ? raw % Math.max(1, count) : Math.min(count - 1, raw)) + 1;
  return pattern.replace(/%0(\d)d/, (_, d) => String(n).padStart(Number(d), '0'));
}
