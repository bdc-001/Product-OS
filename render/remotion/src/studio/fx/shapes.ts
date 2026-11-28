/**
 * fx shapes, backgrounds and logos (effects 56-67): line icons that draw on and change state, type and buttons that
 * morph into product UI, background layers (drifting blobs, dot fields), footage annotations (HUD rings, corner
 * brackets), logo reveals and CSS-3D objects. Every effect is a pure function of time returning a Node tree; see core.ts.
 *
 * Logos are always the real logo image (`env.logo`), never redrawn or recoloured: reveals animate masks, scales and
 * shapes around it. On a flat brand (no gradients) nothing here draws a gradient, glow, blur blob or sheen.
 */
import {
  type Brand, type EffectSpec, type Env, type Node, type Style,
  box, canvas, clamp, darkGround, demoScene, ease, emphasis, image, isFlat, layer, lerp, media, mixColor, noise, onFill,
  panelShadow, progress, px, rgba, rng, spring, svg, text, tf, typeStyle,
} from './core';
import {settle} from './tokens';

// ------------------------------------------------------------------ local helpers

/** A number for SVG markup (2 decimals). */
const f2 = (v: number) => String(Math.round(v * 100) / 100);
/** A colour or other value safe inside an SVG attribute (brand values only, still stripped of quotes and brackets). */
const attr = (s: string) => String(s).replace(/[^#a-zA-Z0-9(),.\s%-]/g, '');
/** SVG markup filling its holder, in the given coordinate box. */
const svgDoc = (vw: number, vh: number, body: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 ${f2(vw)} ${f2(vh)}" overflow="visible">${body}</svg>`;
/** A full-frame SVG node. */
const svgFull = (key: string, env: Env, body: string, style: Style = {}): Node =>
  svg(key, svgDoc(env.w, env.h, body), {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h), ...style});
/** Dash attributes that draw a path on from 0 to 1 (paths carry pathLength="1"). */
const dash = (k: number) => `pathLength="1" stroke-dasharray="1 1" stroke-dashoffset="${f2(1 - clamp(k))}"`;

/** A point of a subject's track on footage (frame px at second t). */
export type TrackPoint = {t: number; x: number; y: number};

/** The tracked subject's position at time t (eased between keyframes). */
export function trackAt(track: TrackPoint[], t: number): {x: number; y: number} {
  if (!track.length) return {x: 0, y: 0};
  if (t <= track[0].t) return {x: track[0].x, y: track[0].y};
  for (let i = 1; i < track.length; i++) {
    const a = track[i - 1];
    const b = track[i];
    if (t <= b.t) {
      const k = ease.inOutCubic(progress(t, a.t, b.t - a.t));
      return {x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k)};
    }
  }
  const last = track[track.length - 1];
  return {x: last.x, y: last.y};
}

/** The brand's logo as an image (never recoloured); without a logo a plain brand-coloured mark stands in. */
function logoNode(key: string, env: Env, style: Style): Node {
  if (env.logo) return image(key, env.logo, {objectFit: 'contain', ...style});
  const w = parseFloat(String(style.width)) || 200;
  const h = parseFloat(String(style.height)) || 200;
  const s = Math.min(w, h) * 0.8;
  return box(key, {...style}, [box('mark', {left: px((w - s) / 2), top: px((h - s) / 2), width: px(s), height: px(s), background: env.brand.primary, borderRadius: px(env.brand.radius * 1.5)})]);
}

/** Footage filling the frame with a slow push (scale about the centre); `mapPoint` maps a source point into the frame. */
function pushFootage(key: string, env: Env, src: string | undefined, t: number, scale: number): Node {
  if (!src) return box(key, {left: '0px', top: '0px', width: px(env.w), height: px(env.h), background: darkGround(env.brand)});
  return media(key, src, t, {left: '0px', top: '0px', width: px(env.w), height: px(env.h), transform: tf({s: scale}), transformOrigin: '50% 50%'});
}
const mapPoint = (env: Env, p: {x: number; y: number}, scale: number) => ({x: env.w / 2 + (p.x - env.w / 2) * scale, y: env.h / 2 + (p.y - env.h / 2) * scale});

/** A word that swaps for the next one (old slides up and out, new rises in) at each change time. */
function wordSwap(key: string, words: {at: number; word: string}[], t: number, style: Style, x: number, y: number, size: number, width: number): Node {
  const shown = words.filter((w, i) => i === 0 || w.word !== words[i - 1].word);
  let idx = 0;
  shown.forEach((w, i) => { if (t >= w.at) idx = i; });
  const p = ease.emphasizedDecelerate(progress(t, shown[idx]?.at ?? 0, 0.42));
  const hgt = size * 1.35;
  const kids: Node[] = [];
  if (idx > 0 && p < 1) kids.push(text(`w${idx - 1}`, shown[idx - 1].word, {...style, left: '0px', top: '0px', transform: tf({y: -hgt * p}), opacity: 1 - p}));
  if (shown[idx]) {
    const enter = idx === 0 ? ease.emphasizedDecelerate(progress(t, shown[0].at, 0.5)) : p;
    kids.push(text(`w${idx}`, shown[idx].word, {...style, left: '0px', top: '0px', transform: tf({y: hgt * (1 - enter)}), opacity: enter}));
  }
  return box(key, {left: px(x), top: px(y - hgt / 2), width: px(width), height: px(hgt), overflow: 'hidden'}, kids);
}

// ------------------------------------------------------------------ 56. Line icon drawn on, then morphs

export type LineIcon = 'lock' | 'check' | 'bolt' | 'chat';
export const LINE_ICONS: LineIcon[] = ['lock', 'check', 'bolt', 'chat'];

function iconPaths(icon: LineIcon, open: number): string[] {
  switch (icon) {
    case 'lock': {
      const o = clamp(open, -0.05, 1.25);
      const top = 34 - 10 * o;
      return ['M30 48 H70 Q78 48 78 56 V82 Q78 90 70 90 H30 Q22 90 22 82 V56 Q22 48 30 48 Z',
        `M34 48 V${f2(top)} A16 16 0 0 1 66 ${f2(top)} V${f2(48 - 16 * o)}`, 'M50 64 V74'];
    }
    case 'check':
      return ['M50 12 A38 38 0 1 1 50 88 A38 38 0 1 1 50 12', 'M32 51 L45 64 L69 38'];
    case 'bolt':
      return ['M56 10 L24 56 H48 L42 90 L76 42 H52 Z'];
    case 'chat':
      return ['M24 20 H76 Q88 20 88 32 V60 Q88 72 76 72 H48 L30 86 V72 H24 Q12 72 12 60 V32 Q12 20 24 20 Z', 'M33 46 H35', 'M49 46 H51', 'M65 46 H67'];
  }
}

/** One line icon as SVG markup (100x100 box), drawn on by stroke: `draw` 0..1 draws its strokes in order; `open` 0..1
 *  lifts the lock's shackle. */
export function lineIconSvg(icon: LineIcon, {draw = 1, open = 0, color = '#000000', width = 6}: {draw?: number; open?: number; color?: string; width?: number} = {}): string {
  const paths = iconPaths(icon, open);
  const n = paths.length;
  const gap = n > 1 ? Math.min(0.22, 0.6 / (n - 1)) : 0;
  const span = 1 - gap * (n - 1);
  const body = paths.map((d, i) => {
    const k = ease.inOutCubic(clamp((draw - gap * i) / span));
    return k <= 0.002 ? '' : `<path d="${d}" ${dash(k)}/>`;
  }).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100" overflow="visible"><g fill="none" stroke="${attr(color)}" stroke-width="${f2(width)}" stroke-linecap="round" stroke-linejoin="round">${body}</g></svg>`;
}

/** A state of the icon: from second `at` show `icon` (a lock `open` or shut) beside `word`. */
export type IconStep = {at: number; icon: LineIcon; open?: boolean; word?: string};

/** A line icon on a tile that draws on by stroke, then changes with the words beside it: a lock's shackle springs open
 *  and shut, and a new icon undraws the old one and draws itself. `steps` is the state over time. */
export function lineIconMorph(t: number, env: Env, {steps, x = env.w / 2, y = env.h / 2, size = 280, color, width = 6.5, wordSize = 132, drawDur = 0.75}: {
  steps: IconStep[]; x?: number; y?: number; size?: number; color?: string; width?: number; wordSize?: number; drawDur?: number;
}): Node {
  const b = env.brand;
  const stroke = color ?? b.primary;
  const segs: {icon: LineIcon; start: number; end: number; from: number}[] = [];
  steps.forEach((s, i) => {
    const last = segs[segs.length - 1];
    if (!last || last.icon !== s.icon) {
      if (last) last.end = s.at;
      segs.push({icon: s.icon, start: s.at, end: Infinity, from: i});
    }
  });
  const tileSize = size * 1.3;
  const longest = Math.max(1, ...steps.map((s) => (s.word || '').length));
  const wordW = longest * wordSize * 0.58;
  const gap = wordSize * 0.55;
  const left = x - (tileSize + gap + wordW) / 2;
  const tileIn = settle(t - (steps[0]?.at ?? 0));
  const kids: Node[] = [];
  // a hard ring pulses out of the tile at every change of state
  steps.forEach((s, i) => {
    if (i === 0) return;
    const p = progress(t, s.at, 0.55);
    if (p <= 0 || p >= 1) return;
    const k = ease.standard(p);
    const d = tileSize * (1 + 0.28 * k);
    kids.push(box(`pulse${i}`, {left: px(left + tileSize / 2 - d / 2), top: px(y - d / 2), width: px(d), height: px(d), borderRadius: px(b.radius * 2.4 * (d / tileSize)),
      border: `4px solid ${stroke}`, boxSizing: 'border-box', opacity: 1 - p}));
  });
  const icons: Node[] = segs.map((s, j) => {
    const drawIn = ease.standard(progress(t, s.start + (j > 0 ? 0.22 : 0.1), drawDur));
    const drawOut = ease.emphasizedAccelerate(progress(t, s.end, 0.32));
    let open = 0;
    if (s.icon === 'lock') {
      open = steps[s.from].open ? 1 : 0;
      for (let i = s.from + 1; i < steps.length && steps[i].icon === 'lock'; i++) {
        open += ((steps[i].open ? 1 : 0) - (steps[i - 1].open ? 1 : 0)) * settle(t - steps[i].at, {frequency: 2.4});
      }
    }
    const draw = clamp(drawIn - drawOut);
    return svg(`icon${j}`, lineIconSvg(s.icon, {draw, open, color: stroke, width}),
      {left: px((tileSize - size) / 2), top: px((tileSize - size) / 2 - (s.icon === 'lock' ? size * 0.04 : 0)), width: px(size), height: px(size)});
  }).filter((_, j) => progress(t, segs[j].start, 0.01) > 0 && progress(t, segs[j].end, 0.35) < 1);
  kids.push(box('tile', {left: px(left), top: px(y - tileSize / 2), width: px(tileSize), height: px(tileSize), background: b.surface,
    border: `2px solid ${b.line || b.soft2 || b.muted}`, boxSizing: 'border-box', borderRadius: px(b.radius * 2.4), boxShadow: panelShadow(b),
    transform: tf({s: lerp(0.85, 1, tileIn)}), opacity: clamp(tileIn * 2)}, icons));
  const words = steps.filter((s) => s.word).map((s) => ({at: s.at + 0.05, word: s.word as string}));
  if (words.length) kids.push(wordSwap('word', words, t, typeStyle(b, wordSize, {weight: 700, tracking: -0.02}), left + tileSize + gap, y, wordSize, wordW + wordSize));
  return layer('line-icon', kids);
}

// ------------------------------------------------------------------ 57. Type morphs into UI

/** Letters (e.g. "AI") melt into a pill-shaped control (a prompt field with a send button), which then reshapes into a
 *  chat greeting bubble that types its line. `at` is the start second. */
export function typeToUi(t: number, env: Env, {word = 'AI', placeholder = 'Ask anything', greeting = 'Hi! What can I find for you?', x = env.w / 2, y = env.h / 2, at = 0}: {
  word?: string; placeholder?: string; greeting?: string; x?: number; y?: number; at?: number;
} = {}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const T = t - at;
  const k1 = ease.emphasized(progress(T, 0.85, 0.6));
  const k2 = ease.emphasized(progress(T, 2.35, 0.6));
  const line = b.line || b.soft2 || b.muted;
  const kids: Node[] = [];
  // the control: a blob that becomes a pill, then a bubble
  const blobIn = ease.emphasizedDecelerate(progress(T, 0.8, 0.45));
  const pw = 900, ph = 132, bw = 1020, bh = 236;
  const w0 = 220;
  const w = lerp(lerp(w0, pw, k1), bw, k2);
  const h = lerp(lerp(w0, ph, k1), bh, k2);
  const rPill = h / 2;
  const rTop = lerp(rPill, 52, k2);
  const rTail = lerp(rPill, 14, k2);
  const cx = x + lerp(0, 80, k2);
  const fillK = ease.standard(progress(T, 1.15, 0.4));
  const fill = mixColor(b.primary, b.surface, fillK);
  const content: Node[] = [];
  const phOpacity = progress(T, 1.45, 0.3) * (1 - progress(T, 2.3, 0.2));
  if (phOpacity > 0) {
    const caretOn = Math.floor(T * 2.4) % 2 === 0 ? 1 : 0.15;
    content.push(box('caret', {left: '60px', top: px(h / 2 - 28), width: '5px', height: '56px', background: b.primary, opacity: phOpacity * caretOn}));
    content.push(text('placeholder', placeholder, {...typeStyle(b, 48, {body: true, weight: 500, color: b.muted}), left: '84px', top: px(h / 2 - 28), opacity: phOpacity}));
  }
  const btn = ease.emphasizedDecelerate(progress(T, 1.3, 0.45)) * (1 - ease.emphasizedAccelerate(progress(T, 2.3, 0.25)));
  if (btn > 0) {
    const d = 96;
    content.push(box('send', {left: px(w - d - 18), top: px(h / 2 - d / 2), width: px(d), height: px(d), borderRadius: '50%', background: b.primary, transform: tf({s: btn})}, [
      svg('arrow', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="M50 70 V32 M34 46 L50 30 L66 46" fill="none" stroke="${attr(onFill(b, b.primary))}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
        {left: '18px', top: '18px', width: '60px', height: '60px'}),
    ]));
  }
  const typed = Math.floor(progress(T, 2.95, 0.95) * greeting.length);
  if (k2 > 0.6) {
    content.push(text('greeting', greeting.slice(0, typed), {...typeStyle(b, 58, {body: true, weight: 600}), left: '60px', top: px(h / 2 - 32), opacity: progress(T, 2.8, 0.2)}));
    if (typed < greeting.length && T > 2.85) {
      const est = 60 + greeting.slice(0, typed).length * 58 * 0.5;
      content.push(box('tcaret', {left: px(est + 6), top: px(h / 2 - 30), width: '5px', height: '60px', background: b.primary, opacity: Math.floor(T * 3) % 2 ? 0.2 : 1}));
    }
  }
  if (T >= 0.8) {
    kids.push(box('control', {left: px(cx - w / 2), top: px(y - h / 2), width: px(w), height: px(h), background: fill, boxSizing: 'border-box',
      border: `3px solid ${mixColor(b.primary, line, k2)}`, borderRadius: `${px(rTop)} ${px(rTop)} ${px(rTop)} ${px(rTail)}`,
      boxShadow: fillK > 0.5 ? panelShadow(b) : undefined, overflow: 'hidden', transform: tf({s: blobIn}), opacity: clamp(blobIn * 3)}, content));
  }
  // the letters: rise in, then melt into the blob
  const letters = word.split('');
  const ls = 300;
  const gone = progress(T, 0.95, 0.35);
  if (gone < 1) {
    kids.push(box('word', {left: '0px', top: px(y - ls * 0.62), width: px(env.w), height: px(ls * 1.25), display: 'flex', justifyContent: 'center', alignItems: 'center',
      transform: flat ? tf({sx: lerp(1, 0.12, k1), sy: lerp(1, 0.45, k1)}) : tf({s: lerp(1, 0.35, k1)}), opacity: 1 - gone,
      filter: flat ? undefined : `blur(${f2(28 * k1)}px)`}, letters.map((ch, i) => {
      const e = ease.emphasizedDecelerate(progress(T, 0.05 + i * 0.09, 0.55));
      return text(`l${i}`, ch, {...typeStyle(b, ls, {weight: 800, tracking: -0.03, color: k1 > 0 ? mixColor(b.ink, b.primary, k1) : b.ink}), position: 'relative', display: 'inline-block',
        transform: tf({y: (1 - e) * 120}), opacity: clamp(e * 1.5)});
    })));
  }
  // the assistant's avatar pops in beside the bubble
  const av = settle(T - 2.75);
  if (av > 0) {
    const d = 128;
    kids.push(box('avatar', {left: px(cx - bw / 2 - d - 36), top: px(y + bh / 2 - d), width: px(d), height: px(d), borderRadius: '50%', background: b.primary, transform: tf({s: av})}, [
      svg('spark', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="M50 16 Q54 46 84 50 Q54 54 50 84 Q46 54 16 50 Q46 46 50 16 Z" fill="${attr(onFill(b, b.primary))}"/></svg>`,
        {left: px(d * 0.22), top: px(d * 0.22), width: px(d * 0.56), height: px(d * 0.56)}),
    ]));
    kids.push(text('who', 'Assistant', {...typeStyle(b, 36, {body: true, weight: 600, color: b.muted}), left: px(cx - bw / 2 + 8), top: px(y - bh / 2 - 62), opacity: clamp(av)}));
  }
  return layer('type-to-ui', kids);
}

// ------------------------------------------------------------------ 58. Button morphs into an orb

/** A "+ New" button is pressed and melts into an orb that breathes (flat: a solid circle with hard rings pulsing out),
 *  then the orb opens into a video-call tile playing `env.footage`. `at` is the start second. */
export function buttonToOrb(t: number, env: Env, {label = '+ New', live = 'Live', name = 'Your team', x = env.w / 2, y = env.h / 2, at = 0}: {
  label?: string; live?: string; name?: string; x?: number; y?: number; at?: number;
} = {}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const T = t - at;
  const glow = emphasis(b);
  const pop = spring(T, {frequency: 2, damping: 0.62});
  const press = T > 0.62 && T < 0.9 ? Math.sin(((T - 0.62) / 0.28) * Math.PI) : 0;
  const k1 = ease.inOutCubic(progress(T, 0.9, 0.55));
  const k2 = ease.inOutExpo(progress(T, 2.4, 0.75));
  const D = 300;
  const TW = 1120, TH = 630;
  const w = lerp(lerp(380, D, k1), TW, k2);
  const h = lerp(lerp(124, D, k1), TH, k2);
  const r = lerp(lerp(Math.min(62, b.radius * 1.6), D / 2, k1), b.radius * 2, k2);
  const breathe = k1 >= 1 && k2 <= 0 ? 1 + 0.035 * Math.sin((T - 1.45) * Math.PI * 2 * 1.1) : 1;
  const scale = lerp(0.6, 1, pop) * (1 - 0.06 * press) * breathe;
  const kids: Node[] = [];
  const orbOn = k1 * (1 - k2);
  // around the orb: a soft glow, or hard rings pulsing out on a flat brand
  if (orbOn > 0.01) {
    if (flat) {
      for (let i = 0; i < 3; i++) {
        const p = ((T - 1.3 - i * 0.33) % 1.0 + 1.0) % 1.0;
        if (T < 1.3 + i * 0.33) continue;
        const d = D * (1 + 0.85 * ease.outCubic(p));
        kids.push(box(`ring${i}`, {left: px(x - d / 2), top: px(y - d / 2), width: px(d), height: px(d), borderRadius: '50%', border: `6px solid ${b.primary}`,
          boxSizing: 'border-box', opacity: (1 - p) * orbOn}));
      }
    } else {
      const d = D * 2.4 * (1 + 0.06 * Math.sin(T * Math.PI * 2 * 1.1));
      kids.push(box('glow', {left: px(x - d / 2), top: px(y - d / 2), width: px(d), height: px(d), borderRadius: '50%',
        background: `radial-gradient(circle, ${rgba(glow, 0.55)} 0%, ${rgba(b.primary, 0.25)} 35%, ${rgba(b.primary, 0)} 68%)`, opacity: orbOn}));
    }
  }
  const inside: Node[] = [];
  const labelGone = progress(T, 0.9, 0.3);
  if (labelGone < 1) {
    inside.push(text('label', label, {...typeStyle(b, 54, {weight: 700, color: onFill(b, b.primary)}), left: '0px', top: px(h / 2 - 31), width: px(w), textAlign: 'center',
      opacity: 1 - labelGone, filter: flat ? undefined : `blur(${f2(14 * labelGone)}px)`, transform: tf({s: lerp(1, flat ? 0.4 : 0.8, labelGone)})}));
  }
  if (orbOn > 0.01) {
    if (flat) {
      const d = w * 0.62;
      inside.push(box('core', {left: px(w / 2 - d / 2), top: px(h / 2 - d / 2), width: px(d), height: px(d), borderRadius: '50%', border: `8px solid ${mixColor(b.primary, b.surface, 0.55)}`,
        boxSizing: 'border-box', opacity: orbOn}));
      const d2 = w * 0.26;
      inside.push(box('dot', {left: px(w / 2 - d2 / 2), top: px(h / 2 - d2 / 2), width: px(d2), height: px(d2), borderRadius: '50%', background: b.surface, opacity: orbOn,
        transform: tf({s: 1 + 0.12 * Math.sin(T * Math.PI * 2 * 1.1)})}));
    } else {
      inside.push(box('sphere', {left: '0px', top: '0px', width: px(w), height: px(h), opacity: orbOn,
        background: `radial-gradient(circle at 34% 30%, ${mixColor(b.primary, '#ffffff', 0.6)} 0%, ${b.primary} 42%, ${mixColor(b.primary, b.deep, 0.6)} 100%)`}));
      inside.push(box('sheen', {left: px(w * 0.2), top: px(h * 0.1), width: px(w * 0.36), height: px(h * 0.22), borderRadius: '50%', opacity: orbOn * 0.7,
        background: `radial-gradient(ellipse, ${rgba('#ffffff', 0.85)} 0%, ${rgba('#ffffff', 0)} 70%)`, transform: tf({r: -24})}));
    }
  }
  // the video tile
  if (k2 > 0) {
    const fw = TW, fh = TH;
    const reveal = progress(T, 2.45, 0.5);
    inside.push(env.footage
      ? media('footage', env.footage, Math.max(0, T - 2.4), {left: px((w - fw) / 2), top: px((h - fh) / 2), width: px(fw), height: px(fh), opacity: reveal, transform: tf({s: lerp(1.12, 1, ease.outCubic(progress(T, 2.4, 1.6)))})})
      : box('footage', {left: '0px', top: '0px', width: px(w), height: px(h), background: darkGround(b), opacity: reveal}));
    const ui = progress(T, 3.05, 0.4);
    if (ui > 0) {
      const chipBg = rgba(darkGround(b), 0.72);
      inside.push(box('live', {left: px(32), top: px(32), height: px(64), paddingLeft: '64px', paddingRight: '26px', borderRadius: '32px', background: chipBg, opacity: ui,
        transform: tf({y: (1 - ease.outCubic(ui)) * -20})}, [
        box('dot', {left: '24px', top: '22px', width: '20px', height: '20px', borderRadius: '50%', background: b.danger || b.primary, opacity: Math.floor(T * 1.6) % 2 ? 0.45 : 1}),
        text('t', live, {...typeStyle(b, 34, {body: true, weight: 600, color: b.surface}), position: 'relative', top: '10px'}),
      ]));
      inside.push(box('name', {left: px(32), top: px(h - 96), height: px(64), paddingLeft: '26px', paddingRight: '26px', borderRadius: px(b.radius), background: chipBg, opacity: ui,
        transform: tf({y: (1 - ease.outCubic(ui)) * 20})}, [
        text('t', name, {...typeStyle(b, 34, {body: true, weight: 600, color: b.surface}), position: 'relative', top: '10px'}),
      ]));
      const glyphs = ['M50 22 V54 M38 40 V54 Q38 66 50 66 Q62 66 62 54 V40 M50 66 V78', 'M26 36 H62 V64 H26 Z M62 46 L78 38 V62 L62 54', 'M24 56 Q50 34 76 56 L70 66 L58 60 V52 Q50 48 42 52 V60 L30 66 Z'];
      glyphs.forEach((d, i) => {
        const e = ease.outBack(progress(T, 3.1 + i * 0.07, 0.4));
        const s = 84;
        const bx = w / 2 + (i - 1) * 112 - s / 2;
        const fillC = i === 2 ? (b.danger || b.primary) : rgba(darkGround(b), 0.72);
        const filled = i === 2;
        inside.push(box(`ctl${i}`, {left: px(bx), top: px(h - s - 28), width: px(s), height: px(s), borderRadius: '50%', background: fillC, transform: tf({s: e})}, [
          svg('g', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="${d}" fill="${filled ? attr(b.surface) : 'none'}" stroke="${attr(b.surface)}" stroke-width="${filled ? 0 : 6}" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
            {left: '16px', top: '16px', width: '52px', height: '52px'}),
        ]));
      });
    }
  }
  kids.push(box('morph', {left: px(x - w / 2), top: px(y - h / 2), width: px(w), height: px(h), borderRadius: px(r), background: b.primary, overflow: 'hidden',
    boxShadow: k2 > 0.5 ? panelShadow(b, 'dialog') : undefined, transform: tf({s: scale}), opacity: clamp(pop * 2)}, inside));
  return layer('button-orb', kids);
}

// ------------------------------------------------------------------ 59. Drifting gradient blobs

const BLOB_ANCHORS: [number, number][] = [[0.16, 0.24], [0.8, 0.18], [0.64, 0.8], [0.22, 0.82], [0.5, 0.46], [0.94, 0.6], [0.04, 0.52], [0.38, 0.1]];

/** A background layer: large soft blobs in the brand's colours drift slowly behind everything. On a flat brand they are
 *  hard-edged flat shapes (circles, rounded squares, pills, rings) in brand tints, drifting and turning. */
export function gradientBlobs(t: number, env: Env, {colors, count = 5, seed = 7, speed = 1, ground, strength = 1}: {
  colors?: string[]; count?: number; seed?: number; speed?: number; ground?: string; strength?: number;
} = {}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const g = ground ?? b.background;
  const r = rng(seed);
  const palette = colors ?? (flat
    ? [mixColor(b.primary, g, 0.82), b.soft2 || mixColor(b.primary, g, 0.86), mixColor(b.primary, g, 0.7), mixColor(b.deep, g, 0.9), mixColor(b.primary, g, 0.72)]
    : [b.primary, emphasis(b), b.soft2 || mixColor(b.primary, g, 0.6), mixColor(b.primary, b.deep, 0.25), emphasis(b)]);
  const big = Math.max(env.w, env.h);
  const kids: Node[] = [];
  for (let i = 0; i < count; i++) {
    const [ax, ay] = BLOB_ANCHORS[i % BLOB_ANCHORS.length];
    const s = big * (flat ? 0.2 + 0.16 * r() : 0.42 + 0.22 * r());
    const jx = (r() - 0.5) * 0.08, jy = (r() - 0.5) * 0.08;
    const px0 = (ax + jx) * env.w + noise(t * 0.16 * speed + i * 9.1, seed + i) * env.w * 0.14;
    const py0 = (ay + jy) * env.h + noise(t * 0.13 * speed + i * 4.7, seed + 31 + i) * env.h * 0.16;
    const c = palette[i % palette.length];
    const intro = ease.outCubic(progress(t, i * 0.08, 0.9));
    if (flat) {
      const kind = i % 4;
      const ww = kind === 2 ? s * 1.5 : s;
      const hh = kind === 2 ? s * 0.5 : s;
      const rot = (r() - 0.5) * 40 + t * 7 * speed * (i % 2 ? 1 : -1);
      const shape: Style = kind === 3
        ? {border: `${px(s * 0.1)} solid ${c}`, boxSizing: 'border-box', borderRadius: '50%'}
        : {background: c, borderRadius: kind === 0 ? '50%' : kind === 1 ? px(s * 0.22) : px(hh)};
      kids.push(box(`b${i}`, {left: px(px0 - ww / 2), top: px(py0 - hh / 2), width: px(ww), height: px(hh), ...shape, opacity: intro * strength, transform: tf({r: rot, s: lerp(0.8, 1, intro)})}));
    } else {
      kids.push(box(`b${i}`, {left: px(px0 - s / 2), top: px(py0 - s / 2), width: px(s), height: px(s), borderRadius: '50%',
        background: `radial-gradient(circle, ${rgba(c, 0.7)} 0%, ${rgba(c, 0.32)} 38%, ${rgba(c, 0)} 70%)`, filter: 'blur(40px)', opacity: intro * strength * 0.9,
        transform: tf({s: 1 + 0.08 * noise(t * 0.3 * speed + i, seed + 77)})}));
    }
  }
  return layer('blobs', kids, {background: g, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 60. Dot-grid / particle field

/** A background layer: a grid of dots drawn on a canvas. `mode` 'wave' sends rings of larger, brighter dots out from
 *  `origin`; 'pulse' breathes the whole field; 'static' holds. The field fills in from the origin at the start. */
export function dotField(t: number, env: Env, {spacing = 34, size = 3.4, mode = 'wave', origin, speed = 560, wavelength = 300, ground, color, crest, intro = true}: {
  spacing?: number; size?: number; mode?: 'wave' | 'pulse' | 'static'; origin?: {x: number; y: number}; speed?: number; wavelength?: number;
  ground?: string; color?: string; crest?: string; intro?: boolean;
} = {}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const g = ground ?? darkGround(b);
  const darkBg = (() => { const c = g.replace('#', ''); const n = parseInt(c.length === 3 ? c.split('').map((x) => x + x).join('') : c, 16); return ((n >> 16) & 255) * 0.3 + ((n >> 8) & 255) * 0.59 + (n & 255) * 0.11 < 128; })();
  const dot = color ?? (darkBg ? mixColor(g, b.surface, 0.24) : mixColor(g, b.muted, 0.35));
  const top = crest ?? (darkBg ? mixColor(emphasis(b), b.surface, flat ? 0.2 : 0) : b.primary);
  const L = 10;
  const cols = Array.from({length: L}, (_, i) => mixColor(dot, top, i / (L - 1)));
  const o = origin ?? {x: env.w / 2, y: env.h / 2};
  const draw = (ctx: CanvasRenderingContext2D, W: number, H: number) => {
    const sx = W / env.w;
    const sy = H / env.h;
    const buckets: number[][] = Array.from({length: L}, () => []);
    const reach = intro ? t * speed * 1.8 : Infinity;
    const offX = ((env.w % spacing) + spacing) / 2;
    const offY = ((env.h % spacing) + spacing) / 2;
    for (let yy = offY; yy < env.h; yy += spacing) {
      for (let xx = offX; xx < env.w; xx += spacing) {
        const d = Math.hypot(xx - o.x, yy - o.y);
        if (d > reach) continue;
        const appear = intro ? clamp((reach - d) / 220) : 1;
        let f = 0;
        if (mode === 'wave') f = Math.pow(Math.max(0, Math.cos((2 * Math.PI * (d - t * speed)) / wavelength)), 4) * (0.35 + 0.65 * clamp(1 - d / (Math.max(env.w, env.h) * 0.9)));
        else if (mode === 'pulse') f = 0.5 + 0.5 * Math.sin(t * Math.PI * 2 * 0.7 - d / wavelength);
        if (intro && appear < 1) f = Math.max(f, (1 - appear) * 0.8);
        const lvl = Math.round(clamp(f) * (L - 1));
        buckets[lvl].push(xx * sx, yy * sy, size * (1 + 1.4 * clamp(f)) * appear * sx);
      }
    }
    buckets.forEach((list, lvl) => {
      if (!list.length) return;
      ctx.fillStyle = cols[lvl];
      if (!flat && lvl >= L - 3) { ctx.shadowColor = top; ctx.shadowBlur = 14 * sx; } else ctx.shadowBlur = 0;
      ctx.beginPath();
      for (let i = 0; i < list.length; i += 3) {
        ctx.moveTo(list[i] + list[i + 2], list[i + 1]);
        ctx.arc(list[i], list[i + 1], Math.max(0.2, list[i + 2]), 0, Math.PI * 2);
      }
      ctx.fill();
    });
    ctx.shadowBlur = 0;
    void sy;
  };
  return layer('dot-field', [canvas('dots', draw, {position: 'absolute', left: '0px', top: '0px', width: px(env.w), height: px(env.h)})], {background: g, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 61. HUD rings over footage

/** Footage with a HUD that locks onto a subject: contour lines, concentric rings, rotating arcs, ticks and a repeating
 *  scan circle follow the subject's track, with a readout on a leader line. `track` points are in source-frame px; the
 *  footage pushes in slowly (`push` per `span` seconds) and the HUD follows. */
export function hudRings(t: number, env: Env, {footage = env.footage, track, radius = 170, label, push = 0.05, span = 4}: {
  footage?: string; track: TrackPoint[]; radius?: number; label?: string; push?: number; span?: number;
}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const scale = 1 + push * ease.inOutCubic(clamp(t / span));
  const c = mapPoint(env, trackAt(track, t), scale);
  const R = radius * scale;
  const ink = b.surface;
  const hot = mixColor(emphasis(b), b.surface, flat ? 0.2 : 0);
  const k0 = ease.outExpo(progress(t, 0, 0.7));
  const Rr = R * lerp(1.6, 1, k0);
  const parts: string[] = [];
  // contour lines (closed, gently shifting)
  for (let i = 0; i < 4; i++) {
    const base = R * (1.42 + 0.34 * i);
    const pts: string[] = [];
    for (let a = 0; a <= 96; a++) {
      const th = (a / 96) * Math.PI * 2;
      const rr = base * (1 + 0.06 * Math.sin(3 * th + i * 1.7 + t * 0.6) + 0.04 * Math.sin(5 * th - i * 0.9 - t * 0.45));
      pts.push(`${a ? 'L' : 'M'}${f2(c.x + rr * Math.cos(th))} ${f2(c.y + rr * Math.sin(th))}`);
    }
    const kd = ease.inOutCubic(progress(t, 0.15 + i * 0.12, 0.9));
    if (kd > 0) parts.push(`<path d="${pts.join(' ')}Z" fill="none" stroke="${attr(ink)}" stroke-opacity="${f2(0.55 - i * 0.1)}" stroke-width="2" ${dash(kd)}/>`);
  }
  // main ring, dashed inner ring, rotating arcs, ticks, crosshair
  parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(Rr)}" fill="none" stroke="${attr(ink)}" stroke-width="3" opacity="${f2(k0)}"/>`);
  parts.push(`<g transform="rotate(${f2(t * 40)} ${f2(c.x)} ${f2(c.y)})"><circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(Rr * 0.78)}" fill="none" stroke="${attr(ink)}" stroke-width="3" stroke-dasharray="4 14" opacity="${f2(0.8 * k0)}"/></g>`);
  const arcR = Rr * 1.15;
  const arcs: string[] = [];
  for (let i = 0; i < 3; i++) {
    const a0 = (i * 120 - t * 55) * (Math.PI / 180);
    const a1 = a0 + 70 * (Math.PI / 180) * ease.outCubic(progress(t, 0.3 + i * 0.08, 0.6));
    arcs.push(`<path d="M${f2(c.x + arcR * Math.cos(a0))} ${f2(c.y + arcR * Math.sin(a0))} A${f2(arcR)} ${f2(arcR)} 0 0 1 ${f2(c.x + arcR * Math.cos(a1))} ${f2(c.y + arcR * Math.sin(a1))}"/>`);
  }
  parts.push(`<g fill="none" stroke="${attr(hot)}" stroke-width="7" stroke-linecap="round">${arcs.join('')}</g>`);
  const ticks: string[] = [];
  const tk = progress(t, 0.4, 0.6);
  for (let i = 0; i < 72 * tk; i++) {
    const th = (i / 72) * Math.PI * 2 + t * 0.12;
    const r1 = Rr * 1.3, r2 = Rr * (i % 6 === 0 ? 1.4 : 1.34);
    ticks.push(`M${f2(c.x + r1 * Math.cos(th))} ${f2(c.y + r1 * Math.sin(th))} L${f2(c.x + r2 * Math.cos(th))} ${f2(c.y + r2 * Math.sin(th))}`);
  }
  if (ticks.length) parts.push(`<path d="${ticks.join(' ')}" stroke="${attr(ink)}" stroke-width="2" opacity="0.6"/>`);
  const cross = [0, 90, 180, 270].map((deg) => {
    const th = (deg * Math.PI) / 180;
    return `M${f2(c.x + Rr * 0.86 * Math.cos(th))} ${f2(c.y + Rr * 0.86 * Math.sin(th))} L${f2(c.x + Rr * 1.08 * Math.cos(th))} ${f2(c.y + Rr * 1.08 * Math.sin(th))}`;
  }).join(' ');
  parts.push(`<path d="${cross}" stroke="${attr(hot)}" stroke-width="4" stroke-linecap="round" opacity="${f2(k0)}"/>`);
  parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="7" fill="${attr(hot)}" opacity="${f2(k0)}"/>`);
  // scan circle, repeating
  if (t > 0.5) {
    const ph = ((t - 0.5) % 1.5) / 1.5;
    parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(R * lerp(0.3, 2.8, ease.outCubic(ph)))}" fill="none" stroke="${attr(hot)}" stroke-width="3" opacity="${f2((1 - ph) * 0.9)}"/>`);
  }
  // leader line to the readout
  const lk = ease.inOutCubic(progress(t, 0.8, 0.45));
  const chipW = label ? 72 + label.length * 40 * 0.56 : 0;
  const side = c.x + R * 1.75 + 98 + chipW > env.w - 48 ? -1 : 1; // the readout goes where it fits
  const th = ((side > 0 ? -38 : -142) * Math.PI) / 180;
  const p0 = {x: c.x + Rr * 1.15 * Math.cos(th), y: c.y + Rr * 1.15 * Math.sin(th)};
  const p1 = {x: c.x + side * R * 1.75, y: c.y - R * 1.45};
  const p2 = {x: p1.x + side * 90, y: p1.y};
  if (label && lk > 0) parts.push(`<path d="M${f2(p0.x)} ${f2(p0.y)} L${f2(p1.x)} ${f2(p1.y)} L${f2(p2.x)} ${f2(p2.y)}" fill="none" stroke="${attr(ink)}" stroke-width="3" ${dash(lk)}/>`);
  const kids: Node[] = [
    pushFootage('footage', env, footage, t, scale),
    box('tint', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), background: rgba(darkGround(b), 0.3)}),
    svgFull('hud', env, parts.join(''), flat ? {} : {filter: `drop-shadow(0 0 6px ${rgba(hot, 0.85)})`}),
  ];
  if (label) {
    const lp = ease.outCubic(progress(t, 1.1, 0.4));
    const edge = side > 0 ? {left: px(p2.x + 8), borderLeft: `8px solid ${hot}`, borderRadius: `0 ${px(b.radius)} ${px(b.radius)} 0`, clipPath: `inset(0 ${f2((1 - lp) * 100)}% 0 0)`}
      : {right: px(env.w - p2.x + 8), borderRight: `8px solid ${hot}`, borderRadius: `${px(b.radius)} 0 0 ${px(b.radius)}`, clipPath: `inset(0 0 0 ${f2((1 - lp) * 100)}%)`};
    kids.push(box('readout', {...edge, top: px(p2.y - 40), height: '80px', paddingLeft: '28px', paddingRight: '28px', whiteSpace: 'nowrap',
      background: rgba(darkGround(b), 0.75), overflow: 'hidden'}, [
      text('t', labelCaseSafe(b, label), {...typeStyle(b, 40, {body: true, weight: 600, color: b.surface}), position: 'relative', top: '18px'}),
    ]));
  }
  return layer('hud-rings', kids, {overflow: 'hidden'});
}
const labelCaseSafe = (b: Brand, s: string) => (b.effects?.label_case === 'upper' ? s.toUpperCase() : s);

// ------------------------------------------------------------------ 62. Corner brackets and arrows

/** Footage with an annotation: four L-shaped brackets draw on from their corners and snap onto a subject, diagonal
 *  arrow lines draw in toward it, and a label tab slides out. `rect` is the subject in frame px. */
export function cornerBrackets(t: number, env: Env, {footage = env.footage, rect, label, at = 0, arrows = true, push = 0.04, span = 4}: {
  footage?: string; rect: {x: number; y: number; w: number; h: number}; label?: string; at?: number; arrows?: boolean; push?: number; span?: number;
}): Node {
  const b = env.brand;
  const T = t - at;
  const scale = 1 + push * ease.inOutCubic(clamp(t / span));
  const tl = mapPoint(env, {x: rect.x, y: rect.y}, scale);
  const br = mapPoint(env, {x: rect.x + rect.w, y: rect.y + rect.h}, scale);
  const snap = spring(T - 0.1, {frequency: 1.9, damping: 0.62});
  const pad = lerp(110, 18, snap);
  const x0 = tl.x - pad, y0 = tl.y - pad, x1 = br.x + pad, y1 = br.y + pad;
  const arm = Math.min(x1 - x0, y1 - y0) * 0.26;
  const col = emphasis(b);
  const ink = b.surface;
  const kd = ease.outCubic(progress(T, 0.05, 0.55));
  const corners: [number, number, number, number][] = [[x0, y0, 1, 1], [x1, y0, -1, 1], [x1, y1, -1, -1], [x0, y1, 1, -1]];
  const parts: string[] = [];
  corners.forEach(([cx, cy, dx, dy]) => {
    parts.push(`<path d="M${f2(cx)} ${f2(cy)} H${f2(cx + dx * arm)}" ${dash(kd)}/>`);
    parts.push(`<path d="M${f2(cx)} ${f2(cy)} V${f2(cy + dy * arm)}" ${dash(kd)}/>`);
  });
  const body = [`<g fill="none" stroke="${attr(col)}" stroke-width="12" stroke-linecap="square">${parts.join('')}</g>`];
  if (arrows) {
    const ar: string[] = [];
    const defs: [number, number, number, number, number][] = [
      [x1 + 36, y0 - 36, x1 + 250, y0 - 220, 0.5],
      [x0 - 36, y1 + 36, x0 - 250, y1 + 220, 0.62],
    ];
    defs.forEach(([tx, ty, sx, sy, start]) => {
      const k = ease.inOutCubic(progress(T, start, 0.5));
      if (k <= 0) return;
      const ex = lerp(sx, tx, k), ey = lerp(sy, ty, k);
      ar.push(`<path d="M${f2(sx)} ${f2(sy)} L${f2(ex)} ${f2(ey)}"/>`);
      const hk = ease.outBack(progress(T, start + 0.4, 0.3));
      if (hk > 0) {
        const ang = Math.atan2(ty - sy, tx - sx);
        const L = 38 * hk;
        const a1 = ang + Math.PI * 0.8, a2 = ang - Math.PI * 0.8;
        ar.push(`<path d="M${f2(tx + L * Math.cos(a1))} ${f2(ty + L * Math.sin(a1))} L${f2(tx)} ${f2(ty)} L${f2(tx + L * Math.cos(a2))} ${f2(ty + L * Math.sin(a2))}"/>`);
      }
    });
    body.push(`<g fill="none" stroke="${attr(ink)}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">${ar.join('')}</g>`);
  }
  const kids: Node[] = [
    pushFootage('footage', env, footage, t, scale),
    box('tint', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), background: rgba(darkGround(b), 0.18)}),
    svgFull('brackets', env, body.join('')),
  ];
  if (label) {
    const lp = ease.outCubic(progress(T, 0.55, 0.45));
    const fg = onFill(b, col);
    kids.push(box('tab', {left: px(x0 - 6), top: px(y0 - 98), height: '78px', paddingLeft: '28px', paddingRight: '28px', background: col, borderRadius: px(b.radius),
      clipPath: `inset(0 ${f2((1 - lp) * 100)}% 0 0)`, transform: tf({y: (1 - lp) * 12})}, [
      text('t', labelCaseSafe(b, label), {...typeStyle(b, 40, {body: true, weight: 700, color: fg}), position: 'relative', top: '16px'}),
    ]));
  }
  return layer('corner-brackets', kids, {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 63. Pattern converges into the logo

/** A geometric line pattern (radial rays and broken concentric arcs) turns and collapses inward onto the logo's
 *  outline; as it converges the logo opens from the centre and the pattern's last ring snaps out. `converge` is the
 *  second the pattern lands. */
export function patternToLogo(t: number, env: Env, {converge = 1.9, logoW = 760, logoH = 200, ground, rays = 40, rings = 6}: {
  converge?: number; logoW?: number; logoH?: number; ground?: string; rays?: number; rings?: number;
} = {}): Node {
  const b = env.brand;
  const cx = env.w / 2, cy = env.h / 2;
  const g = ground ?? b.background;
  const kIn = lerp(0.3, 1, ease.outCubic(progress(t, 0, 0.7)));
  const kC = ease.inExpo(progress(t, converge - 1.1, 1.1));
  const rot = 18 * ease.outCubic(progress(t, 0, converge)) + 40 * kC;
  const ex = logoW / 2 + 40, ey = logoH / 2 + 40; // the ellipse the pattern lands on
  const parts: string[] = [];
  const lineCol = mixColor(b.primary, g, 0.35);
  if (kC < 1) {
    const rayPaths: string[] = [];
    for (let i = 0; i < rays; i++) {
      const th = (i / rays) * Math.PI * 2 + (rot * Math.PI) / 180;
      const land = 1 / Math.sqrt(Math.pow(Math.cos(th) / ex, 2) + Math.pow(Math.sin(th) / ey, 2));
      const r1 = lerp(lerp(land, 330, kIn), land, kC);
      const r2 = lerp(lerp(land, 1250 - (i % 3) * 180, kIn), land + 4, kC);
      rayPaths.push(`M${f2(cx + r1 * Math.cos(th))} ${f2(cy + r1 * Math.sin(th))} L${f2(cx + r2 * Math.cos(th))} ${f2(cy + r2 * Math.sin(th))}`);
    }
    parts.push(`<path d="${rayPaths.join(' ')}" stroke="${attr(lineCol)}" stroke-width="3" stroke-linecap="round" fill="none" opacity="${f2(1 - kC * 0.4)}"/>`);
    for (let j = 0; j < rings; j++) {
      const s = lerp(1, 0, kC);
      const rx = lerp(ex, 200 + j * 150, kIn) * s + ex * (1 - s);
      const ry = lerp(ey, 200 + j * 150, kIn) * s + ey * (1 - s);
      const dir = j % 2 ? 1 : -1;
      const segs: string[] = [];
      for (let q = 0; q < 3; q++) {
        const a0 = ((q * 120 + dir * rot * (1 + j * 0.3)) * Math.PI) / 180;
        const a1 = a0 + ((70 + 10 * (j % 3)) * Math.PI) / 180 * ease.inOutCubic(progress(t, 0.1 + j * 0.06, 0.7));
        segs.push(`M${f2(cx + rx * Math.cos(a0))} ${f2(cy + ry * Math.sin(a0))} A${f2(rx)} ${f2(ry)} 0 0 1 ${f2(cx + rx * Math.cos(a1))} ${f2(cy + ry * Math.sin(a1))}`);
      }
      parts.push(`<path d="${segs.join(' ')}" stroke="${attr(j % 2 ? b.primary : mixColor(b.primary, b.deep, 0.4))}" stroke-width="${j % 2 ? 5 : 3}" stroke-linecap="round" fill="none"/>`);
    }
  }
  // the landing: one hard ring snaps outward from the logo's outline
  const shock = progress(t, converge, 0.6);
  if (shock > 0 && shock < 1) {
    const k = ease.outCubic(shock);
    parts.push(`<ellipse cx="${f2(cx)}" cy="${f2(cy)}" rx="${f2(ex * (1 + 0.6 * k))}" ry="${f2(ey * (1 + 1.6 * k))}" fill="none" stroke="${attr(b.primary)}" stroke-width="${f2(6 * (1 - k) + 1)}" opacity="${f2(1 - shock)}"/>`);
  }
  const lk = ease.outCubic(progress(t, converge - 0.12, 0.55));
  const kids: Node[] = [svgFull('pattern', env, parts.join(''), {opacity: clamp(t / 0.25)})];
  if (lk > 0) {
    kids.push(logoNode('logo', env, {left: px(cx - logoW / 2), top: px(cy - logoH / 2), width: px(logoW), height: px(logoH),
      clipPath: `inset(0 ${f2((1 - lk) * 50)}% 0 ${f2((1 - lk) * 50)}%)`, transform: tf({s: lerp(0.86, 1, spring(t - converge + 0.12, {frequency: 1.8, damping: 0.65}))})}));
  }
  return layer('pattern-logo', kids, {background: g, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 64. Logo built from a dot

/** A dot pops in, grows into a ring, and the ring steps aside while the logo slides out from behind it through a mask,
 *  ending as a ring-and-logo lockup. */
export function logoFromDot(t: number, env: Env, {color, ring = 190, logoW = 660, logoH = 170, gap = 52, ground, at = 0}: {
  color?: string; ring?: number; logoW?: number; logoH?: number; gap?: number; ground?: string; at?: number;
} = {}): Node {
  const b = env.brand;
  const T = t - at;
  const col = color ?? b.primary;
  const cx = env.w / 2, cy = env.h / 2;
  const dot = settle(T, {frequency: 2.4});
  const grow = ease.standard(progress(T, 0.35, 0.55));
  const open = ease.emphasizedDecelerate(progress(T, 0.55, 0.45));
  const slide = ease.standard(progress(T, 1.05, 0.8));
  const D = lerp(46 * dot, ring, grow);
  const bw = lerp(D / 2, ring * 0.12, open);
  const total = ring + gap + logoW;
  const ringCx = lerp(cx, cx - total / 2 + ring / 2, slide);
  const kids: Node[] = [];
  if (slide > 0) {
    const maskLeft = ringCx + ring / 2 - bw / 2;
    const finalLeft = cx - total / 2 + ring + gap;
    const logoLeft = lerp(ringCx - logoW, finalLeft, slide);
    kids.push(box('mask', {left: px(maskLeft), top: px(cy - logoH / 2), width: px(Math.max(0, env.w - maskLeft)), height: px(logoH), overflow: 'hidden'}, [
      logoNode('logo', env, {left: px(logoLeft - maskLeft), top: '0px', width: px(logoW), height: px(logoH)}),
    ]));
  }
  kids.push(box('ring', {left: px(ringCx - D / 2), top: px(cy - D / 2), width: px(D), height: px(D), borderRadius: '50%', border: `${px(bw)} solid ${col}`, boxSizing: 'border-box',
    transform: tf({s: 1 + 0.03 * Math.sin(progress(T, 1.85, 0.4) * Math.PI)})}));
  return layer('logo-dot', kids, {background: ground ?? b.background, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 65. Logo in a glowing circle

/** The logo sits on a disc inside a pulsing circle (a soft glow; flat: a solid ring and hard rings pulsing out), then
 *  the camera zooms through the circle into `next` (a Node tree, default a stand-in scene). */
export function logoCircle(t: number, env: Env, {next, zoomAt = 2.4, zoomDur = 0.9, disc = 540, logoW = 400, logoH = 150, ground}: {
  next?: Node; zoomAt?: number; zoomDur?: number; disc?: number; logoW?: number; logoH?: number; ground?: string;
} = {}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = env.w / 2, cy = env.h / 2;
  const g = ground ?? darkGround(b);
  const ring = emphasis(b, true);
  const ringCol = flat ? b.primary : ring;
  const pop = spring(t, {frequency: 1.7, damping: 0.68});
  const kz = progress(t, zoomAt, zoomDur);
  const zoom = Math.exp(Math.log(26) * ease.inCubic(kz));
  const beat = Math.pow(Math.max(0, Math.sin(Math.max(0, t - 0.5) * Math.PI * 1.25)), 4);
  const kids: Node[] = [];
  const R = (disc / 2) * zoom * lerp(0.7, 1, pop);
  if (kz > 0.2 || t >= zoomAt + zoomDur) {
    kids.push(box('next-wrap', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), overflow: 'hidden',
      clipPath: `circle(${f2(R)}px at ${f2(cx)}px ${f2(cy)}px)`}, [next ?? demoScene('next', env, 'Your data, answered', 'light')]));
  }
  const group: Node[] = [];
  if (flat) {
    for (let i = 0; i < 2; i++) {
      const p = ((t - 0.6 - i * 0.4) % 0.8 + 0.8) % 0.8 / 0.8;
      if (t < 0.6 + i * 0.4 || kz > 0) continue;
      const d = disc * (1.16 + 0.5 * ease.outCubic(p));
      group.push(box(`out${i}`, {left: px(-d / 2), top: px(-d / 2), width: px(d), height: px(d), borderRadius: '50%', border: `5px solid ${ringCol}`, boxSizing: 'border-box', opacity: 1 - p}));
    }
  } else {
    const d = disc * 2.1 * (1 + 0.08 * beat);
    group.push(box('glow', {left: px(-d / 2), top: px(-d / 2), width: px(d), height: px(d), borderRadius: '50%', opacity: (1 - kz) * clamp(pop),
      background: `radial-gradient(circle, ${rgba(ring, 0.6)} 0%, ${rgba(b.primary, 0.3)} 34%, ${rgba(b.primary, 0)} 66%)`}));
  }
  const ringD = disc * 1.12 * (1 + 0.035 * beat);
  group.push(box('ring', {left: px(-ringD / 2), top: px(-ringD / 2), width: px(ringD), height: px(ringD), borderRadius: '50%', border: `${flat ? 12 : 6}px solid ${ringCol}`, boxSizing: 'border-box'}));
  const discOpacity = 1 - progress(kz, 0.15, 0.25);
  group.push(box('disc', {left: px(-disc / 2), top: px(-disc / 2), width: px(disc), height: px(disc), borderRadius: '50%', background: b.surface, opacity: discOpacity}, [
    logoNode('logo', env, {left: px((disc - logoW) / 2), top: px((disc - logoH) / 2), width: px(logoW), height: px(logoH), opacity: clamp(progress(t, 0.25, 0.4)) * (1 - progress(kz, 0, 0.18)),
      transform: tf({s: lerp(0.9, 1, ease.outCubic(progress(t, 0.25, 0.6)))})}),
  ]));
  kids.unshift(box('ground', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), background: g}));
  kids.push(box('group', {left: px(cx), top: px(cy), width: '0px', height: '0px', transform: tf({s: zoom * lerp(0.7, 1, pop)}), opacity: clamp(pop * 3)}, group));
  if (kz > 0.2) kids.push(kids.splice(1, 1)[0]); // the next scene above the ground and the scaled ring
  return layer('logo-circle', kids, {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 66. Bars and cylinders rising

export type Column = {value: number; shape?: 'bar' | 'cylinder'; color?: string};

/** CSS-3D columns rise from a floor grid one after another and then bounce to a beat. Faces are shaded by mixing the
 *  brand's colours (front, side, top); `shape` per column is a square bar or a faceted cylinder. `beat` is seconds per
 *  beat (0 = no bounce). */
export function risingBars(t: number, env: Env, {columns, height = 560, width = 130, spacing = 230, beat = 0.5, start = 0.15, x = env.w / 2, y = env.h * 0.74, tilt = -20, turn = -30}: {
  columns: Column[]; height?: number; width?: number; spacing?: number; beat?: number; start?: number; x?: number; y?: number; tilt?: number; turn?: number;
}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const n = columns.length;
  const max = Math.max(1e-6, ...columns.map((c) => c.value));
  const kids: Node[] = [];
  const floorW = spacing * (n + 1.4), floorD = width * 5;
  const floorIn = ease.outCubic(progress(t, 0, 0.6));
  const gridLines: string[] = [];
  const step = 70;
  for (let gx = 0; gx <= floorW; gx += step) gridLines.push(`M${f2(gx)} 0 V${f2(floorD)}`);
  for (let gz = 0; gz <= floorD; gz += step) gridLines.push(`M0 ${f2(gz)} H${f2(floorW)}`);
  const floorCol = mixColor(b.primary, b.background, 0.9);
  kids.push(box('floor', {left: px(-floorW / 2), top: px(-floorD / 2), width: px(floorW), height: px(floorD), background: floorCol, transform: 'rotateX(90deg)', opacity: floorIn,
    borderRadius: px(b.radius * 2)}, [
    svg('grid', svgDoc(floorW, floorD, `<path d="${gridLines.join(' ')}" stroke="${attr(mixColor(b.primary, b.background, 0.7))}" stroke-width="2" fill="none"/>`), {left: '0px', top: '0px', width: px(floorW), height: px(floorD)}),
  ]));
  columns.forEach((col, i) => {
    const t0 = start + i * 0.13;
    const rise = spring(t - t0, {frequency: 1.5, damping: 0.66});
    let bounce = 0;
    if (beat > 0 && t > t0 + 1) {
      const sinceBeat = ((t - (start + n * 0.13 + 0.8) - i * 0.05) % beat + beat) % beat;
      bounce = 0.05 * Math.exp(-sinceBeat * 7) * Math.sin(sinceBeat * 20 + Math.PI / 2) * (t > start + n * 0.13 + 0.8 ? 1 : 0);
    }
    if (rise < 0.015) return;
    const h = Math.max(0.5, height * (col.value / max) * rise * (1 + bounce));
    const c = col.color ?? b.primary;
    const front = c;
    const side = mixColor(c, b.deep, 0.3);
    const topC = mixColor(c, b.surface, 0.32);
    const faces: Node[] = [];
    const cxp = (i - (n - 1) / 2) * spacing;
    if ((col.shape ?? 'bar') === 'bar') {
      const w = width, d = width;
      faces.push(box('front', {left: px(-w / 2), top: px(-h), width: px(w), height: px(h), transform: `translateZ(${px(d / 2)})`,
        background: flat ? front : `linear-gradient(180deg, ${mixColor(front, b.surface, 0.18)} 0%, ${front} 55%, ${mixColor(front, b.deep, 0.12)} 100%)`}));
      faces.push(box('right', {left: px(-d / 2), top: px(-h), width: px(d), height: px(h), transform: `rotateY(90deg) translateZ(${px(w / 2)})`,
        background: flat ? side : `linear-gradient(180deg, ${mixColor(side, b.surface, 0.1)} 0%, ${side} 100%)`}));
      faces.push(box('left', {left: px(-d / 2), top: px(-h), width: px(d), height: px(h), transform: `rotateY(-90deg) translateZ(${px(w / 2)})`, background: side}));
      faces.push(box('top', {left: px(-w / 2), top: px(-d / 2), width: px(w), height: px(d), transform: `translateY(${px(-h)}) rotateX(90deg)`, background: topC}));
    } else {
      const r = width / 2;
      const N = 20;
      const fw = 2 * r * Math.tan(Math.PI / N) + 1.2;
      for (let j = 0; j < N; j++) {
        const deg = (j * 360) / N;
        const light = 0.5 + 0.5 * Math.cos(((deg - (turn + 60)) * Math.PI) / 180);
        const shade = flat ? mixColor(c, b.deep, 0.34 * (1 - Math.round(light * 4) / 4)) : mixColor(c, b.deep, 0.34 * (1 - light));
        faces.push(box(`f${j}`, {left: px(-fw / 2), top: px(-h), width: px(fw), height: px(h), transform: `rotateY(${f2(deg)}deg) translateZ(${px(r * Math.cos(Math.PI / N) - 0.3)})`,
          background: shade, backfaceVisibility: 'hidden'}));
      }
      faces.push(box('top', {left: px(-r), top: px(-r), width: px(2 * r), height: px(2 * r), borderRadius: '50%', transform: `translateY(${px(-h)}) rotateX(90deg)`, background: topC}));
    }
    kids.push(box(`col${i}`, {left: '0px', top: '0px', width: '0px', height: '0px', transformStyle: 'preserve-3d', transform: `translate3d(${px(cxp)}, 0px, 0px)`}, faces));
  });
  const world = box('world', {left: px(x), top: px(y), width: '0px', height: '0px', transformStyle: 'preserve-3d', transform: `rotateX(${tilt}deg) rotateY(${turn}deg)`}, kids);
  return layer('rising-bars', [world], {perspective: '2400px', perspectiveOrigin: `${f2(x)}px ${f2(env.h * 0.3)}px`});
}

// ------------------------------------------------------------------ 67. Stylised 3D product objects

export type ProductTile = {x: number; y: number; z?: number; size: number; icon: LineIcon; tone?: 'primary' | 'surface' | 'deep' | 'soft'};

/** CSS-3D app-icon tiles (extruded rounded squares with a line icon on the face) float and turn, with a twisting
 *  ribbon flowing behind them. Glossy faces with a passing sheen when the brand allows gradients; solid extruded faces
 *  in brand colours and a ribbon of hard-shaded facets when flat. */
export function productObjects(t: number, env: Env, {tiles, ribbon = true, depth = 40, ground}: {
  tiles: ProductTile[]; ribbon?: boolean; depth?: number; ground?: string;
}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const g = ground ?? b.background;
  const kids: Node[] = [];
  if (ribbon) kids.push(ribbonNode(t, env, flat));
  tiles.forEach((tile, i) => {
    const tone = tile.tone ?? 'primary';
    const c = tone === 'surface' ? b.surface : tone === 'deep' ? (b.deep || b.ink) : tone === 'soft' ? mixColor(b.primary, b.surface, 0.55) : b.primary;
    const iconCol = tone === 'surface' ? b.primary : onFill(b, c);
    const sideC = tone === 'surface' ? mixColor(b.surface, b.primary, 0.22) : mixColor(c, b.deep, 0.35);
    const pop = spring(t - 0.15 - i * 0.14, {frequency: 1.6, damping: 0.62});
    const ry = lerp(-90, 0, pop) + 26 * Math.sin(t * 0.9 + i * 1.7);
    const rx = 14 * Math.cos(t * 0.7 + i * 2.3) - 6;
    const bob = 16 * Math.sin(t * 1.3 + i * 1.1);
    const s = tile.size;
    const rad = s * 0.24;
    const layers: Node[] = [];
    const L = Math.max(6, Math.round(depth / 3));
    for (let j = L; j >= 1; j--) {
      layers.push(box(`d${j}`, {left: '0px', top: '0px', width: px(s), height: px(s), borderRadius: px(rad), background: j === L ? mixColor(sideC, b.deep, 0.15) : sideC,
        transform: `translateZ(${px(-(j * depth) / L)})`}));
    }
    const faceKids: Node[] = [svg('icon', lineIconSvg(tile.icon, {color: iconCol, width: 7}), {left: px(s * 0.22), top: px(s * 0.22), width: px(s * 0.56), height: px(s * 0.56)})];
    if (!flat) {
      const sweep = ((t * 0.45 + i * 0.37) % 1.6) - 0.3;
      faceKids.unshift(box('sheen', {left: px(-s), top: px(-s * 0.5), width: px(s * 0.7), height: px(s * 2), transform: tf({x: sweep * s * 2.4, r: 24}),
        background: `linear-gradient(90deg, ${rgba('#ffffff', 0)} 0%, ${rgba('#ffffff', 0.38)} 50%, ${rgba('#ffffff', 0)} 100%)`}));
    }
    layers.push(box('face', {left: '0px', top: '0px', width: px(s), height: px(s), borderRadius: px(rad), overflow: 'hidden', boxSizing: 'border-box',
      border: tone === 'surface' ? `3px solid ${b.line || b.soft2 || b.muted}` : flat ? `4px solid ${mixColor(c, b.surface, 0.22)}` : undefined,
      background: flat ? c : `linear-gradient(150deg, ${mixColor(c, '#ffffff', 0.28)} 0%, ${c} 55%, ${mixColor(c, b.deep, 0.18)} 100%)`}, faceKids));
    kids.push(box(`tile${i}`, {left: px(tile.x - s / 2), top: px(tile.y - s / 2 + bob), width: px(s), height: px(s), transformStyle: 'preserve-3d',
      transform: `translateZ(${px(tile.z ?? 0)}) rotateX(${f2(rx)}deg) rotateY(${f2(ry)}deg) scale(${f2(lerp(0.4, 1, pop))})`, opacity: clamp(pop * 3)}, layers));
  });
  return layer('product-objects', kids, {background: g, perspective: '1800px', overflow: 'hidden'});
}

/** A twisting ribbon across the frame: a 3D strip projected in code and drawn as SVG facets sorted back to front. */
function ribbonNode(t: number, env: Env, flat: boolean): Node {
  const b = env.brand;
  const N = flat ? 90 : 160;
  const cx = env.w / 2, cy = env.h / 2;
  const fpx = 1600;
  const half = env.h * 0.075;
  const reveal = ease.inOutCubic(progress(t, 0, 1.4));
  const pts: {top: [number, number]; bot: [number, number]; z: number; face: number}[] = [];
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const x3 = lerp(-env.w * 0.15, env.w * 1.15, u);
    const y3 = cy + env.h * 0.16 * Math.sin(u * Math.PI * 2.2 + t * 0.7) + env.h * 0.08;
    const z3 = 260 * Math.cos(u * Math.PI * 1.6 + t * 0.5);
    const tw = u * Math.PI * 3 + t * 1.1;
    const ny = Math.cos(tw), nz = Math.sin(tw);
    const proj = (x: number, y: number, z: number): [number, number] => {
      const k = fpx / (fpx + z);
      return [cx + (x - cx) * k, cy + (y - cy) * k];
    };
    pts.push({top: proj(x3, y3 - half * ny, z3 - half * nz), bot: proj(x3, y3 + half * ny, z3 + half * nz), z: z3, face: Math.sin(tw)});
  }
  const quads: {z: number; d: string; c: string}[] = [];
  const front = b.primary;
  const back = mixColor(b.primary, b.deep, 0.45);
  for (let i = 0; i < N; i++) {
    if ((i + 1) / N > reveal) break;
    const a = pts[i], c = pts[i + 1];
    let facing = (a.face + c.face) / 2; // -1..1: how much the strip faces the camera
    if (flat) facing = Math.round(facing * 2) / 2;
    const col = facing >= 0 ? mixColor(front, b.surface, flat ? 0.25 * facing : 0.4 * Math.pow(facing, 3)) : mixColor(back, b.deep, 0.3 * -facing);
    quads.push({z: (a.z + c.z) / 2,
      d: `M${f2(a.top[0])} ${f2(a.top[1])} L${f2(c.top[0])} ${f2(c.top[1])} L${f2(c.bot[0])} ${f2(c.bot[1])} L${f2(a.bot[0])} ${f2(a.bot[1])} Z`, c: col});
  }
  quads.sort((p, q) => q.z - p.z);
  const body = quads.map((q) => `<path d="${q.d}" fill="${attr(q.c)}" stroke="${attr(q.c)}" stroke-width="1.5" stroke-linejoin="round"/>`).join('');
  return svgFull('ribbon', env, body);
}

// ------------------------------------------------------------------ catalogue

const HUD_TRACK: TrackPoint[] = [{t: 0, x: 1140, y: 630}, {t: 1.6, x: 1175, y: 660}, {t: 3.2, x: 1155, y: 645}, {t: 4.5, x: 1168, y: 655}];

export const shapeEffects: EffectSpec[] = [
  {id: 'line-icon-morph', n: 56, name: 'Line icon drawn on, then morphs', group: 'shape',
    what: 'A line icon on a tile draws itself by stroke; as the words beside it change, a lock\'s shackle opens and shuts (settle spring, no bounce) and new icons (check, bolt, chat) undraw the old one and draw on.',
    call: 'lineIconMorph(t, env, {steps: [{at, icon: "lock"|"check"|"bolt"|"chat", open?, word?}], x?, y?, size?, color?}); lineIconSvg(icon, {draw, open, color, width})',
    flat: 'Same: hard strokes on a flat tile; the state change rings are solid outlines.',
    seconds: 5, demo: (t, env) => layer('demo', [lineIconMorph(t, env, {steps: [
      {at: 0, icon: 'lock', open: false, word: 'Private'}, {at: 1.0, icon: 'lock', open: true, word: 'Shared'}, {at: 1.7, icon: 'lock', open: false, word: 'Secure'},
      {at: 2.5, icon: 'check', word: 'Verified'}, {at: 3.3, icon: 'bolt', word: 'Instant'}, {at: 4.1, icon: 'chat', word: 'Answered'}]})], {background: env.brand.background})},
  {id: 'type-to-ui', n: 57, name: 'Type morphs into UI', group: 'shape',
    what: 'Big letters ("AI") melt into a pill-shaped prompt field with a send button (emphasized path, no overshoot), which reshapes into a chat greeting bubble that types its line beside an assistant avatar.',
    call: 'typeToUi(t, env, {word?, placeholder?, greeting?, x?, y?, at?})',
    flat: 'The letters squeeze into the pill without blur; every shape is a solid fill with a hard border.',
    seconds: 4.2, demo: (t, env) => layer('demo', [typeToUi(t, env, {word: 'AI'})], {background: env.brand.background})},
  {id: 'button-to-orb', n: 58, name: 'Button morphs into an orb', group: 'shape', footage: true,
    what: 'A "+ New" button is pressed and melts into a breathing orb, which opens into a live video-call tile playing the footage with its chips and call controls.',
    call: 'buttonToOrb(t, env, {label?, live?, name?, x?, y?, at?})  // env.footage plays in the tile',
    flat: 'The orb is a solid circle with an inner ring and dot, and hard rings pulse out of it (no gradient sphere, sheen or glow).',
    seconds: 4.2, demo: (t, env) => layer('demo', [buttonToOrb(t, env)], {background: env.brand.background})},
  {id: 'gradient-blobs', n: 59, name: 'Drifting gradient blobs', group: 'shape',
    what: 'A background layer of large soft blobs in the brand colours drifting slowly behind the content.',
    call: 'gradientBlobs(t, env, {colors?, count?: 5, seed?, speed?, ground?, strength?})  // a full-frame layer: put content above it',
    flat: 'Hard-edged flat shapes (circles, rounded squares, pills, rings) in brand tints drift and turn slowly; no blur or gradient.',
    seconds: 5, demo: (t, env) => layer('demo', [gradientBlobs(t, env, {}),
      text('h', 'Your data, answered', {...typeStyle(env.brand, 120, {weight: 700, tracking: -0.02}), left: '0px', width: px(env.w), top: px(env.h * 0.44), textAlign: 'center',
        opacity: ease.outCubic(progress(t, 0.4, 0.6))})])},
  {id: 'dot-field', n: 60, name: 'Dot-grid / particle field', group: 'shape',
    what: 'A background grid of dots on a canvas that fills in from a point, then sends rings of larger, brighter dots outward (or breathes as a whole).',
    call: 'dotField(t, env, {mode?: "wave"|"pulse"|"static", origin?, spacing?, size?, speed?, wavelength?, ground?, color?, crest?})',
    flat: 'Same dots and waves as hard circles in brand colours; no glow on the crests.',
    seconds: 4, demo: (t, env) => layer('demo', [dotField(t, env, {}),
      text('h', 'Every signal, in one place', {...typeStyle(env.brand, 96, {weight: 700, color: env.brand.surface}), left: '0px', width: px(env.w), top: px(env.h * 0.45), textAlign: 'center',
        opacity: ease.outCubic(progress(t, 0.8, 0.6))})])},
  {id: 'hud-rings', n: 61, name: 'HUD rings over footage', group: 'shape', footage: true,
    what: 'Contour lines, concentric rings, rotating arcs, ticks and a repeating scan circle lock onto a subject in the footage and follow it, with a readout on a leader line.',
    call: 'hudRings(t, env, {track: [{t, x, y}], radius?, label?, footage?, push?})',
    flat: 'Same lines without the glow: hard white and brand-coloured strokes.',
    seconds: 4.5, demo: (t, env) => hudRings(t, env, {track: HUD_TRACK, radius: 170, label: 'Voice detected'})},
  {id: 'corner-brackets', n: 62, name: 'Corner brackets and arrows', group: 'shape', footage: true,
    what: 'Four L-shaped brackets draw on from their corners and snap onto a subject in the footage, diagonal arrows draw in toward it, and a label tab slides out.',
    call: 'cornerBrackets(t, env, {rect: {x, y, w, h}, label?, at?, arrows?, footage?})',
    flat: 'Same: solid brand-coloured brackets, white arrows and a solid label tab.',
    seconds: 3.6, demo: (t, env) => cornerBrackets(t, env, {footage: env.footage2 || env.footage, rect: {x: 720, y: 440, w: 520, h: 280}, label: 'Every message, read'})},
  {id: 'pattern-to-logo', n: 63, name: 'Pattern converges into the logo', group: 'shape',
    what: 'Radial rays and broken concentric arcs turn and collapse inward onto the logo\'s outline; as they land the logo opens from the centre and one ring snaps outward.',
    call: 'patternToLogo(t, env, {converge?: 1.9, logoW?, logoH?, ground?, rays?, rings?})  // env.logo',
    flat: 'Same: hard lines and a solid ring, no glow.',
    seconds: 3.6, demo: (t, env) => patternToLogo(t, env, {})},
  {id: 'logo-from-dot', n: 64, name: 'Logo built from a dot', group: 'shape',
    what: 'A dot settles in and grows into a ring; the ring steps aside while the logo slides out from behind it through a mask (standard easing), ending as a ring-and-logo lockup.',
    call: 'logoFromDot(t, env, {color?, ring?, logoW?, logoH?, gap?, ground?, at?})  // env.logo',
    flat: 'Same: a solid dot and ring.',
    seconds: 3, demo: (t, env) => logoFromDot(t, env, {})},
  {id: 'logo-circle', n: 65, name: 'Logo in a glowing circle', group: 'shape',
    what: 'The logo sits on a disc inside a pulsing glowing ring, then the camera zooms through the circle into the next scene.',
    call: 'logoCircle(t, env, {next?: Node, zoomAt?: 2.4, zoomDur?, disc?, logoW?, logoH?, ground?})  // env.logo',
    flat: 'No glow: a thick solid ring that pulses and hard rings that ripple outward.',
    seconds: 3.8, demo: (t, env) => logoCircle(t, env, {})},
  {id: 'rising-bars', n: 66, name: 'Bars and cylinders rising', group: 'shape',
    what: 'CSS-3D columns rise from a floor grid one after another, the tallest in the brand colour, then bounce to the beat.',
    call: 'risingBars(t, env, {columns: [{value, shape?: "bar"|"cylinder", color?}], height?, width?, spacing?, beat?: 0.5, x?, y?})',
    flat: 'Faces are solid mixes of the brand colours (front, darker side, lighter top); cylinder facets shade in hard steps.',
    seconds: 4, demo: (t, env) => {
      const b = env.brand;
      const values = [0.28, 0.4, 0.52, 0.66, 0.8, 1];
      return layer('demo', [
        risingBars(t, env, {columns: values.map((v, i) => ({value: v, shape: i % 2 ? 'cylinder' : 'bar', color: mixColor(b.primary, b.surface, 0.62 * (1 - i / (values.length - 1)))})), y: env.h * 0.8}),
        text('h', 'Answers, up every week', {...typeStyle(b, 80, {weight: 700, tracking: -0.02}), left: '0px', width: px(env.w), top: px(env.h * 0.08), textAlign: 'center',
          opacity: ease.outCubic(progress(t, 0.3, 0.5))}),
      ], {background: b.background});
    }},
  {id: 'product-objects', n: 67, name: 'Stylised 3D product objects', group: 'shape',
    what: 'Extruded 3D app-icon tiles with line icons float and turn in space, a twisting ribbon flowing behind them.',
    call: 'productObjects(t, env, {tiles: [{x, y, z?, size, icon, tone?: "primary"|"surface"|"deep"|"soft"}], ribbon?: true, depth?, ground?})',
    flat: 'Solid extruded faces in brand colours with a hard rim, no sheen; the ribbon is shaded in hard facets.',
    seconds: 5, demo: (t, env) => productObjects(t, env, {tiles: [
      {x: env.w * 0.3, y: env.h * 0.42, z: 80, size: 260, icon: 'chat', tone: 'primary'},
      {x: env.w * 0.6, y: env.h * 0.3, z: -60, size: 210, icon: 'bolt', tone: 'surface'},
      {x: env.w * 0.74, y: env.h * 0.64, z: 40, size: 230, icon: 'check', tone: 'deep'},
      {x: env.w * 0.44, y: env.h * 0.72, z: -20, size: 180, icon: 'lock', tone: 'soft'}]})},
];
