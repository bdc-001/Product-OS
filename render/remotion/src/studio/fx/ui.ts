/**
 * fx product UI animations (effects 39-55): product screens built as styled boxes in the brand (surface panels, brand
 * radius, line-colour borders, the brand's own shadows) that type, stream, build, press, count, draw and move in 3D.
 * Every effect takes the content from its caller (texts, rows, numbers, positions) and never invents product content.
 * Every effect is a pure function of time `t` (seconds) returning a Node tree. See core.ts.
 */
import {
  type Brand,
  type EffectSpec,
  type Env,
  type Node,
  type Style,
  box,
  clamp,
  darkGround,
  ease,
  emphasis,
  hashString,
  groundOf,
  image,
  isFlat,
  labelCase,
  layer,
  lerp,
  media,
  mixColor,
  noise,
  onFill,
  panelShadow,
  progress,
  px,
  rgba,
  rng,
  spring,
  svg,
  text,
  tf,
  typeStyle,
} from './core';
import {dur as tokenDur, settle, staggerStep} from './tokens';

// ------------------------------------------------------------------ shared helpers

type Rect = {x: number; y: number; w: number; h: number};

const lineColour = (b: Brand) => b.line || b.soft2 || mixColor(b.muted, b.surface, 0.7);
const softColour = (b: Brand) => b.soft || mixColor(b.primary, b.surface, 0.92);
const soft2Colour = (b: Brand) => b.soft2 || mixColor(b.primary, b.surface, 0.8);
const successColour = (b: Brand) => b.success || b.primary;
const dangerColour = (b: Brand) => b.danger || b.primary;
const panelRadius = (b: Brand, m = 2) => px(b.radius * m);

/** A rough width of a single line of text (no measuring in a pure function). */
const textWidth = (s: string, size: number) => s.length * size * 0.54;

const rel = (style: Style = {}): Style => ({position: 'relative', ...style});
const hstack = (key: string, children: Node[], style: Style = {}): Node =>
  box(key, {position: 'relative', display: 'flex', flexDirection: 'row', alignItems: 'center', ...style}, children);
const vstack = (key: string, children: Node[], style: Style = {}): Node =>
  box(key, {position: 'relative', display: 'flex', flexDirection: 'column', ...style}, children);
const words = (key: string, b: Brand, value: string, size: number, opts: Parameters<typeof typeStyle>[2] = {}, style: Style = {}): Node =>
  text(key, value, {...typeStyle(b, size, opts), position: 'relative', ...style});

/** A raised surface panel in the brand. */
function panel(key: string, b: Brand, style: Style, children: Node[] = [], level: 'card' | 'dialog' = 'card'): Node {
  return box(key, {background: b.surface, border: `2px solid ${lineColour(b)}`, borderRadius: panelRadius(b), boxShadow: panelShadow(b, level),
    boxSizing: 'border-box', overflow: 'hidden', ...style}, children);
}

/** A springy entrance at `start`: k overshoots slightly then settles at 1; o is a quick fade-in. */
function appear(t: number, start: number, frequency = 2.3, damping = 0.62) {
  return {k: spring(t - start, {frequency, damping}), o: clamp((t - start) / 0.18), on: t >= start};
}

/** A launch piece's entrance at `start` with the motion tokens: k rises on the settle spring (no overshoot), o fades in on
 *  emphasized decelerate over dur('short4'). */
function arrive(t: number, start: number) {
  return {k: settle(t - start), o: ease.emphasizedDecelerate(progress(t, start, tokenDur('short4'))), on: t >= start};
}

const svgId = (...parts: (string | number)[]) => `fx${hashString(parts.join(':')).toString(36)}`;

/** Simple stroked glyphs on a 24-unit grid (generic tool icons: no brand or product marks). */
const GLYPHS: Record<string, string> = {
  chat: '<path d="M4 5h16v11H10l-5 4v-4H4z"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 6.5 12 13l8.5-6.5"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  chart: '<path d="M5 20V11M12 20V5M19 20v-7"/>',
  doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
  video: '<rect x="3" y="7" width="12" height="10" rx="2"/><path d="m15 11 6-3v8l-6-3"/>',
  bell: '<path d="M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
  folder: '<path d="M3 6h6l2 2h10v11H3z"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  users: '<circle cx="9" cy="9" r="3.5"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="10" r="2.5"/><path d="M16 15.5a4.5 4.5 0 0 1 5 4.5"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m16 16 5 5"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
  grid: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
  send: '<path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/>',
  sparkle: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 16v4M17 18h4"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  home: '<path d="M4 11 12 4l8 7v9H4z"/><path d="M10 20v-5h4v5"/>',
  inbox: '<path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
};
export type GlyphName = keyof typeof GLYPHS | string;

function glyphMarkup(name: GlyphName, colour: string, width = 2): string {
  const body = GLYPHS[name] || GLYPHS.grid;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="100%" height="100%" fill="none" stroke="${colour}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" style="display:block">${body}</svg>`;
}
const glyph = (key: string, name: GlyphName, colour: string, size: number, style: Style = {}): Node =>
  svg(key, glyphMarkup(name, colour), {position: 'relative', width: px(size), height: px(size), flexShrink: 0, ...style});

/** A check mark that draws itself as `k` goes 0..1. */
function checkMark(key: string, colour: string, size: number, k: number, style: Style = {}): Node {
  const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="100%" height="100%" fill="none" style="display:block"><path d="M5 12.5 10 17.5 19 7" pathLength="1" stroke="${colour}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="1 1" stroke-dashoffset="${(1 - clamp(k)).toFixed(3)}"/></svg>`;
  return svg(key, markup, {position: 'relative', width: px(size), height: px(size), flexShrink: 0, ...style});
}

/** Number formatting for count-ups (no locale is assumed: pass the separators the market uses). */
export type NumberFormat = {decimals?: number; prefix?: string; suffix?: string; separator?: string; point?: string};
export function formatNumber(v: number, {decimals = 0, prefix = '', suffix = '', separator = ',', point = '.'}: NumberFormat = {}): string {
  const neg = v < 0;
  const [whole, frac] = Math.abs(v).toFixed(decimals).split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, separator);
  return `${neg ? '-' : ''}${prefix}${grouped}${frac ? point + frac : ''}${suffix}`;
}

// ------------------------------------------------------------------ cursor motion (shared by 42, 43, 49, 50)

/** A cursor keyframe: arrive at (x, y) at time t; `click` presses there (the cursor waits for the press). */
export type CursorKey = {t: number; x: number; y: number; click?: boolean};
export type CursorState = {x: number; y: number; press: number; ripple: number; rippleAt: {x: number; y: number}; vx: number; vy: number};

/** Where a cursor is at `t` on curved (arced) paths between keyframes, how far it is pressed and its ripple (-1 = none). */
export function cursorAt(path: CursorKey[], t: number, hold = 0.26): CursorState {
  const out: CursorState = {x: 0, y: 0, press: 0, ripple: -1, rippleAt: {x: 0, y: 0}, vx: 0, vy: 0};
  if (!path.length) return out;
  const pos = (time: number): [number, number] => {
    if (time <= path[0].t) return [path[0].x, path[0].y];
    const last = path[path.length - 1];
    if (time >= last.t) return [last.x, last.y];
    for (let i = 0; i < path.length - 1; i++) {
      const a = path[i];
      const b = path[i + 1];
      if (time < a.t || time >= b.t) continue;
      const h = a.click ? Math.min(hold, (b.t - a.t) * 0.4) : 0;
      const k = ease.standard(progress(time, a.t + h, b.t - a.t - h));
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const side = i % 2 ? -1 : 1;
      const cx = (a.x + b.x) / 2 - dy * 0.22 * side;
      const cy = (a.y + b.y) / 2 + dx * 0.22 * side;
      const u = 1 - k;
      return [u * u * a.x + 2 * u * k * cx + k * k * b.x, u * u * a.y + 2 * u * k * cy + k * k * b.y];
    }
    return [last.x, last.y];
  };
  const [x, y] = pos(t);
  const [x0, y0] = pos(t - 1 / 30);
  out.x = x;
  out.y = y;
  out.vx = (x - x0) * 30;
  out.vy = (y - y0) * 30;
  for (const c of path) {
    if (!c.click || t < c.t) continue;
    if (t < c.t + 0.26) out.press = Math.sin(Math.PI * progress(t, c.t, 0.22));
    if (t < c.t + 0.6) {
      out.ripple = progress(t, c.t, 0.6);
      out.rippleAt = {x: c.x, y: c.y};
    }
  }
  return out;
}

/** The time of the latest click at or before `t` on a path (or -1). */
const lastClick = (path: CursorKey[], t: number) => path.filter((c) => c.click && c.t <= t).reduce((m, c) => Math.max(m, c.t), -1);

/** The classic arrow cursor (ink with a surface outline), its tip at (x, y). */
function arrowCursor(key: string, b: Brand, x: number, y: number, press: number, size = 64): Node {
  const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 32" width="100%" height="100%" style="display:block;overflow:visible"><path d="M2 2v24l6.4-6.2 4.4 10.2 4.2-1.8-4.4-10H21z" fill="${b.ink}" stroke="${b.surface}" stroke-width="2" stroke-linejoin="round"/></svg>`;
  const s = size / 32;
  return svg(key, markup, {left: px(x - 2 * s), top: px(y - 2 * s), width: px(size * 0.75), height: px(size), zIndex: 50,
    transform: tf({s: 1 - 0.16 * press}), transformOrigin: `${px(2 * s)} ${px(2 * s)}`});
}

/** A click ripple: a filled ring on glossy brands, a hard solid ring on flat ones. */
function clickRipple(key: string, b: Brand, x: number, y: number, p: number, colour = b.primary, max = 90): Node | null {
  if (p < 0 || p >= 1) return null;
  const r = lerp(14, max, ease.standard(p));
  const flat = isFlat(b);
  return box(key, {left: px(x - r), top: px(y - r), width: px(2 * r), height: px(2 * r), borderRadius: '50%', boxSizing: 'border-box', zIndex: 49,
    border: `${flat ? 5 : 4}px solid ${flat ? colour : rgba(colour, 0.7)}`, background: flat ? undefined : rgba(colour, 0.18 * (1 - p)), opacity: 1 - p});
}

/** A demo built at 1920x1080 placed on any frame (scaled to fit and centred). */
function fitDemo(env: Env, node: Node): Node {
  if (env.w === 1920 && env.h === 1080) return node;
  const s = Math.min(env.w / 1920, env.h / 1080);
  return layer('fit', [box('stage', {left: px((env.w - 1920 * s) / 2), top: px((env.h - 1080 * s) / 2), width: '1920px', height: '1080px',
    transform: `scale(${s})`, transformOrigin: '0px 0px', overflow: 'hidden'}, [node])], {background: env.brand.background, overflow: 'hidden'});
}
const demoEnv = (env: Env): Env => ({...env, w: 1920, h: 1080});

/** Expands a rect by `m` px on every side. */
const grow = (r: Rect, m: number): Rect => ({x: r.x - m, y: r.y - m, w: r.w + 2 * m, h: r.h + 2 * m});

// ------------------------------------------------------------------ 39. Chat typing and streaming

/** A chat window: the question is typed into the input, sent (the send button dips), lands as the user's bubble, three
 *  dots think, then the answer streams in word by word with a caret. `history` messages are shown above, already sent.
 *  Times: typing starts at `start`, `cps` characters a second, `wps` answer words a second. */
export function chatStream({t, env, question, answer, history = [], title, placeholder = 'Ask anything', start = 0.3, cps = 24, wps = 7,
  x, y, w, h}: {t: number; env: Env; question: string; answer: string; history?: {from: 'user' | 'assistant'; text: string}[]; title?: string;
  placeholder?: string; start?: number; cps?: number; wps?: number; x?: number; y?: number; w?: number; h?: number}): Node {
  const b = env.brand;
  const W = w ?? Math.min(env.w * 0.7, 1340);
  const H = h ?? Math.min(env.h * 0.86, 940);
  const X = x ?? (env.w - W) / 2;
  const Y = y ?? (env.h - H) / 2;
  const typedEnd = start + question.length / cps;
  const sendAt = typedEnd + 0.25;
  const sentAt = sendAt + 0.12;
  const answerAt = sentAt + 0.95;
  const typed = t < sentAt ? question.slice(0, Math.floor(clamp((t - start) * cps, 0, question.length))) : '';
  const answerWords = answer.split(/\s+/).filter(Boolean);
  const shown = Math.max(0, (t - answerAt) * wps);
  const n = Math.min(answerWords.length, Math.floor(shown));
  const streaming = t >= answerAt && n < answerWords.length;
  const userFill = b.primary;
  const bubble = (key: string, from: 'user' | 'assistant', children: Node[], a: {k: number; o: number}): Node =>
    box(key, {position: 'relative', alignSelf: from === 'user' ? 'flex-end' : 'flex-start', maxWidth: '80%', padding: '22px 32px',
      background: from === 'user' ? userFill : softColour(b), color: from === 'user' ? onFill(b, userFill) : b.ink,
      borderRadius: from === 'user' ? `${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${px(b.radius * 0.5)} ${panelRadius(b, 2.2)}` : `${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${px(b.radius * 0.5)}`,
      opacity: a.o, transform: tf({y: (1 - a.k) * 40, s: 0.9 + 0.1 * a.k}), transformOrigin: from === 'user' ? '100% 100%' : '0% 100%',
      ...typeStyle(b, 40, {body: true, weight: 500, color: from === 'user' ? onFill(b, userFill) : b.ink}), lineHeight: 1.32, whiteSpace: 'normal'}, children);
  const inline = (key: string, value: string, style: Style = {}): Node => text(key, value, {position: 'relative', whiteSpace: 'normal', ...style});
  const messages: Node[] = history.map((m, i) => bubble(`h${i}`, m.from, [inline('t', m.text)], {k: 1, o: 1}));
  if (t >= sentAt) messages.push(bubble('q', 'user', [inline('t', question)], arrive(t, sentAt)));
  if (t >= sentAt + 0.3 && t < answerAt + 0.05) {
    const dots = [0, 1, 2].map((i) => {
      const bounce = Math.max(0, Math.sin((t * 2.4 - i * 0.18) * Math.PI * 2));
      return box(`d${i}`, {position: 'relative', width: '16px', height: '16px', borderRadius: '50%', background: b.muted, margin: '0 6px',
        transform: tf({y: -bounce * 10}), opacity: 0.5 + 0.5 * bounce});
    });
    messages.push(box('think', {position: 'relative', alignSelf: 'flex-start', display: 'flex', alignItems: 'center', padding: '30px 30px',
      background: softColour(b), borderRadius: panelRadius(b, 2.2), opacity: arrive(t, sentAt + 0.3).o}, dots));
  }
  if (t >= answerAt) {
    const partial = shown - n;
    const kids: Node[] = [inline('done', answerWords.slice(0, n).join(' ') + (n && n < answerWords.length ? ' ' : ''))];
    if (n < answerWords.length) kids.push(inline('next', answerWords[n], {opacity: clamp(partial * 1.4)}));
    if (streaming) kids.push(box('caret', {position: 'relative', display: 'inline-block', width: '14px', height: '38px', marginLeft: '8px',
      verticalAlign: '-4px', background: b.primary, borderRadius: '3px'}));
    messages.push(bubble('a', 'assistant', kids, arrive(t, answerAt)));
  }
  const caretOn = t < sentAt && (t < typedEnd ? true : Math.floor(t * 2.2) % 2 === 0);
  const press = Math.sin(Math.PI * progress(t, sendAt, 0.2));
  const ready = typed.length > 0;
  const header = hstack('head', [
    box('mark', {position: 'relative', width: '56px', height: '56px', borderRadius: panelRadius(b, 1), background: b.primary, display: 'flex',
      alignItems: 'center', justifyContent: 'center'}, [glyph('g', 'sparkle', onFill(b, b.primary), 34)]),
    ...(title ? [words('title', b, title, 38, {weight: 600}, {marginLeft: '22px'})] : []),
  ], {height: '108px', padding: '0 36px', borderBottom: `2px solid ${lineColour(b)}`, flexShrink: 0});
  const input = hstack('input', [
    box('field', {position: 'relative', flex: 1, display: 'flex', alignItems: 'center', overflow: 'hidden'}, [
      words('txt', b, typed || placeholder, 40, {body: true, weight: 500, color: typed ? b.ink : b.muted}),
      ...(caretOn ? [box('caret', {position: 'relative', width: '4px', height: '48px', marginLeft: typed ? '4px' : '0px', background: b.primary,
        order: typed ? 0 : -1, marginRight: typed ? '0px' : '6px'})] : []),
    ]),
    box('send', {position: 'relative', width: '84px', height: '84px', borderRadius: '50%', background: ready ? b.primary : soft2Colour(b),
      display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, transform: tf({s: 1 - 0.12 * press})},
    [glyph('g', 'send', ready ? onFill(b, b.primary) : b.surface, 44)]),
  ], {margin: '0 32px 32px', height: '120px', padding: '0 18px 0 36px', border: `2px solid ${ready ? b.primary : lineColour(b)}`,
    borderRadius: px(Math.min(60, b.radius * 3)), flexShrink: 0, background: b.surface, boxSizing: 'border-box'});
  const area = vstack('msgs', messages, {flex: 1, justifyContent: 'flex-end', gap: '24px', padding: '32px 40px', overflow: 'hidden'});
  const a = arrive(t, 0);
  return layer('chat', [
    panel('window', b, {left: px(X), top: px(Y), width: px(W), height: px(H), display: 'flex', flexDirection: 'column', opacity: a.o,
      transform: tf({y: (1 - a.k) * 60, s: 0.96 + 0.04 * a.k})}, [header, area, input], 'dialog'),
  ]);
}

// ------------------------------------------------------------------ 40. Thinking states

/** Status lines appear one after another; the working line shimmers (a moving highlight through its letters) beside a
 *  spinner, then turns into a check as the next begins. Flat brands: a solid hard-edged sweep band, no gradient. */
export function thinkingSteps({t, env, steps, start = 0.2, each = 0.9, title, x, y, w}: {t: number; env: Env; steps: string[]; start?: number;
  each?: number; title?: string; x?: number; y?: number; w?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const W = w ?? Math.min(env.w * 0.6, 1160);
  const rowH = 104;
  const H = steps.length * rowH + 80 + (title ? 90 : 0);
  const X = x ?? (env.w - W) / 2;
  const Y = y ?? (env.h - H) / 2;
  const rows: Node[] = [];
  steps.forEach((s, i) => {
    const at = start + i * each;
    if (t < at) return;
    const doneAt = at + each;
    const done = t >= doneAt && (i < steps.length - 1 || t >= doneAt);
    const a = arrive(t, at);
    const icon = done
      ? box('ok', {position: 'relative', width: '56px', height: '56px', borderRadius: '50%', background: successColour(b), display: 'flex',
        alignItems: 'center', justifyContent: 'center', flexShrink: 0, transform: tf({s: 0.6 + 0.4 * settle(t - doneAt)})},
      [checkMark('c', onFill(b, successColour(b)), 38, ease.standard(progress(t, doneAt + 0.05, tokenDur('medium2'))))])
      : svg('spin', `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 56 56" width="100%" height="100%" style="display:block"><circle cx="28" cy="28" r="22" fill="none" stroke="${soft2Colour(b)}" stroke-width="6"/><circle cx="28" cy="28" r="22" fill="none" stroke="${b.primary}" stroke-width="6" stroke-linecap="round" stroke-dasharray="40 200"/></svg>`,
        {position: 'relative', width: '56px', height: '56px', flexShrink: 0, transform: `rotate(${((t - at) * 400) % 360}deg)`});
    const ts = typeStyle(b, 40, {body: true, weight: 500, color: done ? b.ink : b.muted});
    let label: Node;
    if (done) label = words('l', b, s, 40, {body: true, weight: 500, color: b.ink});
    else if (flat) {
      const c = ((t - at) / 1.1) % 1;
      const lo = clamp(c * 1.4 - 0.3, 0, 1) * 100;
      const hi = clamp(c * 1.4, 0, 1) * 100;
      label = box('l', {position: 'relative'}, [
        text('base', s, {...ts, position: 'relative'}),
        text('band', s, {...ts, color: b.primary, position: 'absolute', left: '0px', top: '0px', clipPath: `inset(-10% ${(100 - hi).toFixed(1)}% -10% ${lo.toFixed(1)}%)`}),
      ]);
    } else {
      const pos = 100 - (((t - at) / 1.1) % 1) * 100;
      label = text('l', s, {...ts, position: 'relative', color: 'transparent',
        backgroundImage: `linear-gradient(100deg, ${b.muted} 0%, ${b.muted} 38%, ${b.primary} 50%, ${b.muted} 62%, ${b.muted} 100%)`,
        backgroundSize: '260% 100%', backgroundPosition: `${pos.toFixed(1)}% 0%`, WebkitBackgroundClip: 'text', backgroundClip: 'text'});
    }
    rows.push(hstack(`r${i}`, [icon, box('gap', {position: 'relative', width: '30px', flexShrink: 0}), label],
      {height: px(rowH), opacity: a.o, transform: tf({y: (1 - a.k) * 30})}));
  });
  const head = title ? [hstack('title', [glyph('g', 'sparkle', b.primary, 44), words('t', b, title, 40, {weight: 600}, {marginLeft: '18px'})],
    {height: '90px'})] : [];
  const shownRows = steps.reduce((m, _s, i) => m + settle(t - (start + i * each)) * (t >= start + i * each ? 1 : 0), 0);
  const Hnow = 80 + (title ? 90 : 0) + Math.max(0.6, shownRows) * rowH;
  return layer('thinking', [
    panel('card', b, {left: px(X), top: px(Y), width: px(W), height: px(Hnow), padding: '40px 48px', display: 'flex', flexDirection: 'column'},
      [...head, ...rows]),
  ]);
}

// ------------------------------------------------------------------ 41. Cards build in with stagger

export type CardItem = {title: string; detail?: string; value?: string; icon?: GlyphName};

/** List items or cards build in one after another (rise and fade on the settle spring, almost no overshoot), in a list or
 *  a grid of `columns`. Items start `staggerStep()` apart (40 ms stretched) unless `span` spreads them over that many
 *  seconds. */
export function cardsBuild({t, env, items, start = 0.2, span, columns = 1, x, y, w, cardH = 150, gap = 24}: {t: number; env: Env; items: CardItem[];
  start?: number; span?: number; columns?: number; x?: number; y?: number; w?: number; cardH?: number; gap?: number}): Node {
  const b = env.brand;
  const W = w ?? Math.min(env.w * (columns > 1 ? 0.8 : 0.6), columns > 1 ? 1500 : 1160);
  const rowsN = Math.ceil(items.length / columns);
  const H = rowsN * cardH + (rowsN - 1) * gap;
  const X = x ?? (env.w - W) / 2;
  const Y = y ?? (env.h - H) / 2;
  const cw = (W - (columns - 1) * gap) / columns;
  const cards = items.map((it, i) => {
    const at = start + (span === undefined ? i * staggerStep() : items.length <= 1 ? 0 : (span * i) / (items.length - 1));
    const a = arrive(t, at);
    const col = i % columns;
    const row = Math.floor(i / columns);
    const iconFill = i % 3 === 1 ? b.primary : softColour(b);
    return panel(`c${i}`, b, {left: px(col * (cw + gap)), top: px(row * (cardH + gap)), width: px(cw), height: px(cardH), display: 'flex',
      flexDirection: 'row', alignItems: 'center', padding: '0 36px', gap: '28px', opacity: a.o, transform: tf({y: (1 - a.k) * 56, s: 0.96 + 0.04 * a.k}),
      transformOrigin: '50% 100%'}, [
      box('icon', {position: 'relative', width: px(cardH * 0.56), height: px(cardH * 0.56), borderRadius: panelRadius(b, 1.4), background: iconFill,
        display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0}, [glyph('g', it.icon || 'doc', iconFill === b.primary ? onFill(b, b.primary) : b.primary, cardH * 0.3)]),
      vstack('txt', [
        words('t', b, it.title, 40, {weight: 600}, {overflow: 'hidden', textOverflow: 'ellipsis'}),
        ...(it.detail ? [words('d', b, it.detail, 32, {body: true, weight: 500, color: b.muted}, {marginTop: '8px', overflow: 'hidden', textOverflow: 'ellipsis'})] : []),
      ], {flex: 1, minWidth: '0px'}),
      ...(it.value ? [words('v', b, it.value, 44, {weight: 700, color: b.primary}, {flexShrink: 0})] : []),
    ]);
  });
  return layer('cards', [box('grid', {left: px(X), top: px(Y), width: px(W), height: px(H)}, cards)]);
}

// ------------------------------------------------------------------ 42. List collapses into an action

/** The button's two faces: `label` slides up and out while a check draws and `done` slides in (s = 0..1). */
function buttonFaces(b: Brand, label: string, done: string, s: number, size: number, colour: string): Node[] {
  const k = ease.standard(clamp(s));
  return [
    hstack('f1', [words('l', b, label, size, {weight: 600, color: colour})], {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%',
      justifyContent: 'center', opacity: 1 - k, transform: tf({y: -40 * k})}),
    hstack('f2', [checkMark('c', colour, size * 1.05, progress(s, 0.25, 0.6)), words('l', b, done, size, {weight: 600, color: colour}, {marginLeft: '14px'})],
      {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', justifyContent: 'center', opacity: k, transform: tf({y: 40 * (1 - k)})}),
  ];
}

/** A list of items collapses into one button (the panel shrinks, the rows fold into it, it fills with the primary
 *  colour and shows `action`); the cursor presses it and it turns into "✓ done" in the success colour. */
export function listCollapse({t, env, items, action, done, start = 0.2, collapseAt, pressAt, cursor = true, x, y, w}: {t: number; env: Env;
  items: string[]; action: string; done: string; start?: number; collapseAt?: number; pressAt?: number; cursor?: boolean; x?: number; y?: number; w?: number}): Node {
  const b = env.brand;
  const cx = x ?? env.w / 2;
  const cy = y ?? env.h / 2;
  const W0 = w ?? Math.min(env.w * 0.6, 1100);
  const rowH = 112;
  const pad = 24;
  const H0 = items.length * rowH + pad * 2;
  const cAt = collapseAt ?? start + items.length * 0.12 + 1.0;
  const pAt = pressAt ?? cAt + 1.3;
  const H1 = 124;
  const W1 = textWidth(action, 44) + 140;
  const W2 = textWidth(done, 44) + 200;
  const kc = ease.inOutCubic(progress(t, cAt, 0.55));
  const ks = clamp(spring(t - cAt, {frequency: 1.7, damping: 0.68}), 0, 1.08);
  const doneAt = pAt + 0.12;
  const kd = spring(t - doneAt, {frequency: 1.9, damping: 0.66});
  const W = t < doneAt ? lerp(W0, W1, ks) : lerp(W1, W2, kd);
  const H = lerp(H0, H1, Math.min(1, ks));
  const press = Math.sin(Math.PI * progress(t, pAt, 0.22));
  const fill = t < doneAt ? mixColor(b.surface, b.primary, clamp(kc * 1.3)) : mixColor(b.primary, successColour(b), progress(t, doneAt, 0.3));
  const radius = lerp(b.radius * 2, Math.min(H1 / 2, b.radius * 2.5), kc);
  const rows = items.map((it, i) => {
    const a = appear(t, start + i * 0.12);
    const top = lerp(pad + i * rowH, (H - rowH) / 2, kc);
    return hstack(`r${i}`, [
      box('box', {position: 'relative', width: '48px', height: '48px', borderRadius: px(Math.max(6, b.radius * 0.6)), border: `4px solid ${b.primary}`,
        boxSizing: 'border-box', flexShrink: 0}),
      words('t', b, it, 40, {body: true, weight: 500}, {marginLeft: '28px', overflow: 'hidden', textOverflow: 'ellipsis'}),
    ], {position: 'absolute', left: px((W - (W0 - pad * 2)) / 2 + 24), top: px(top), width: px(W0 - pad * 2 - 48), height: px(rowH),
      borderBottom: i < items.length - 1 ? `2px solid ${rgba(lineColour(b), 1 - kc)}` : undefined, boxSizing: 'border-box',
      opacity: a.o * (1 - clamp(kc * 1.8)), transform: tf({y: (1 - a.k) * 40, s: 1 - 0.2 * kc})});
  });
  const faces = kc > 0.4 ? [box('faces', {left: '0px', top: '0px', width: '100%', height: '100%', opacity: clamp((kc - 0.5) * 2.5)},
    buttonFaces(b, action, done, progress(t, doneAt, 0.4), 44, onFill(b, t < doneAt ? b.primary : successColour(b))))] : [];
  const root: Node[] = [
    box('btn', {left: px(cx - W / 2), top: px(cy - H / 2), width: px(W), height: px(H), background: fill, borderRadius: px(radius), overflow: 'hidden',
      border: `2px solid ${mixColor(lineColour(b), fill, kc)}`, boxSizing: 'border-box', boxShadow: panelShadow(b),
      transform: tf({s: 1 - 0.06 * press})}, [...rows, ...faces]),
  ];
  if (cursor) {
    const path: CursorKey[] = [{t: cAt + 0.4, x: cx + W0 * 0.45, y: cy + H0 * 0.5 + 80}, {t: pAt, x: cx + 20, y: cy + 16, click: true}, {t: pAt + 1.2, x: cx + 60, y: cy + 90}];
    const c = cursorAt(path, t);
    const r = clickRipple('rip', b, c.rippleAt.x, c.rippleAt.y, c.ripple, b.surface);
    if (r) root.push(r);
    if (t >= cAt + 0.3) root.push({...arrowCursor('cursor', b, c.x, c.y, c.press), style: {...arrowCursor('cursor', b, c.x, c.y, c.press).style, opacity: progress(t, cAt + 0.3, 0.2)}});
  }
  return layer('collapse', root);
}

// ------------------------------------------------------------------ 43. Button press and state change

/** The cursor glides to a button and presses it (a scale dip and a ripple inside), and the button changes state: its
 *  fill turns to the success colour (or `doneColour`), `label` slides out and "✓ doneLabel" slides in. */
export function buttonPress({t, env, label, doneLabel, at = 1.0, x, y, size = 44, cursor = true, from, doneColour}: {t: number; env: Env; label: string;
  doneLabel: string; at?: number; x?: number; y?: number; size?: number; cursor?: boolean; from?: {x: number; y: number}; doneColour?: string}): Node {
  const b = env.brand;
  const cx = x ?? env.w / 2;
  const cy = y ?? env.h / 2;
  const H = size * 2.7;
  const W1 = textWidth(label, size) + size * 3.2;
  const W2 = textWidth(doneLabel, size) + size * 4.4;
  const doneAt = at + 0.14;
  const kd = settle(t - doneAt);
  const W = t < doneAt ? W1 : lerp(W1, W2, kd);
  const target = doneColour || successColour(b);
  const fill = mixColor(b.primary, target, progress(t, doneAt, 0.3));
  const press = Math.sin(Math.PI * progress(t, at, 0.22));
  const flat = isFlat(b);
  const hover = cursor ? clamp((t - (at - 0.25)) / 0.25) * (1 - progress(t, at, 0.1)) : 0;
  const kids: Node[] = buttonFaces(b, label, doneLabel, progress(t, doneAt, 0.42), size, onFill(b, t < doneAt ? b.primary : target));
  const rp = progress(t, at, 0.55);
  if (t >= at && rp < 1) {
    const r = lerp(10, W * 0.8, ease.standard(rp));
    kids.unshift(box('ripple', {left: px(W / 2 - r), top: px(H / 2 - r), width: px(2 * r), height: px(2 * r), borderRadius: '50%',
      background: flat ? mixColor(b.primary, b.surface, 0.18) : rgba(b.surface, 0.3), opacity: 1 - rp}));
  }
  const root: Node[] = [
    box('btn', {left: px(cx - W / 2), top: px(cy - H / 2), width: px(W), height: px(H), background: hover > 0 && t < at ? mixColor(fill, b.deep, 0.12 * hover) : fill,
      borderRadius: px(Math.min(H / 2, b.radius * 2)), overflow: 'hidden', boxShadow: panelShadow(b), transform: tf({s: 1 - 0.07 * press})}, kids),
  ];
  if (cursor) {
    const s0 = from ?? {x: cx + W1 * 0.9, y: cy + H * 2.2};
    const c = cursorAt([{t: Math.max(0, at - 0.9), x: s0.x, y: s0.y}, {t: at, x: cx + W1 * 0.18, y: cy + H * 0.12, click: true},
      {t: at + 1.3, x: cx + W1 * 0.4, y: cy + H * 1.1}], t);
    root.push(arrowCursor('cursor', b, c.x, c.y, c.press));
  }
  return layer('button', root);
}

// ------------------------------------------------------------------ 44. Gauge and number count-up

/** A number that counts up from `from` to `value` over [start, start + dur] (fast, then settling; tabular figures). */
export function countUp({key = 'count', t, env, value, from = 0, start = 0.2, dur = 1.6, format = {}, size = 120, label, x, y, align = 'center', colour}: {t: number; env: Env;
  value: number; from?: number; start?: number; dur?: number; format?: NumberFormat; size?: number; label?: string; x?: number; y?: number;
  align?: 'left' | 'center'; colour?: string; key?: string}): Node {
  const b = env.brand;
  const k = ease.emphasizedDecelerate(progress(t, start, dur));
  const v = lerp(from, value, k);
  const a = arrive(t, start - 0.15);
  return vstack(key, [
    words('n', b, formatNumber(v, format), size, {weight: 700, color: colour ?? b.ink}, {fontVariantNumeric: 'tabular-nums', lineHeight: 1}),
    ...(label ? [words('l', b, labelCase(b, label), 34, {body: true, weight: 500, color: b.muted}, {marginTop: '14px'})] : []),
  ], {position: 'absolute', left: px(x ?? env.w / 2), top: px(y ?? env.h / 2), alignItems: align === 'center' ? 'center' : 'flex-start',
    transform: `${align === 'center' ? 'translate(-50%, -50%) ' : 'translateY(-50%) '}${tf({y: (1 - a.k) * 30})}`, opacity: a.o});
}

/** A dial: a 240° arc sweeps from empty to `value / max` (ticks light up as it passes) while the number in its middle
 *  counts up. Glossy brands stroke the arc with a primary-to-accent gradient; flat brands use the solid primary. */
export function gauge({key = 'gauge', t, env, value, max = 100, start = 0.2, dur = 1.6, format = {}, label, x, y, size = 560}: {t: number; env: Env; value: number;
  max?: number; start?: number; dur?: number; format?: NumberFormat; label?: string; x?: number; y?: number; size?: number; key?: string}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = x ?? env.w / 2;
  const cy = y ?? env.h / 2;
  const k = ease.emphasizedDecelerate(progress(t, start, dur));
  const frac = clamp(value / max) * k;
  const S = size;
  const r = S * 0.4;
  const sw = S * 0.075;
  const a0 = 150;
  const sweep = 240;
  const pt = (deg: number, rad: number) => {
    const a = (deg * Math.PI) / 180;
    return [S / 2 + rad * Math.cos(a), S / 2 + rad * Math.sin(a)];
  };
  const [sx, sy] = pt(a0, r);
  const [ex, ey] = pt(a0 + sweep, r);
  const arc = `M${sx.toFixed(1)} ${sy.toFixed(1)} A${r} ${r} 0 1 1 ${ex.toFixed(1)} ${ey.toFixed(1)}`;
  const gid = svgId('gauge', b.primary, S);
  const strokeV = flat ? b.primary : `url(#${gid})`;
  const ticks: string[] = [];
  const nT = 25;
  for (let i = 0; i < nT; i++) {
    const f = i / (nT - 1);
    const [x1, y1] = pt(a0 + sweep * f, r + sw * 0.95);
    const [x2, y2] = pt(a0 + sweep * f, r + sw * (i % 4 === 0 ? 1.6 : 1.35));
    ticks.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${f <= frac + 1e-6 && frac > 0 ? b.primary : lineColour(b)}" stroke-width="${S * 0.008}" stroke-linecap="round"/>`);
  }
  const [hx, hy] = pt(a0 + sweep * frac, r);
  const head = frac > 0.003
    ? (flat ? '' : `<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="${sw * 0.95}" fill="${rgba(emphasis(b), 0.22)}"/>`) +
      `<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="${sw * 0.36}" fill="${b.surface}" stroke="${flat ? b.primary : emphasis(b)}" stroke-width="${sw * 0.14}"/>`
    : '';
  const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${S} ${S}" width="100%" height="100%" style="display:block;overflow:visible">` +
    (flat ? '' : `<defs><linearGradient id="${gid}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${b.primary}"/><stop offset="1" stop-color="${emphasis(b)}"/></linearGradient></defs>`) +
    `<path d="${arc}" fill="none" stroke="${soft2Colour(b)}" stroke-width="${sw}" stroke-linecap="round"/>` +
    (frac > 0.003 ? `<path d="${arc}" pathLength="1" fill="none" stroke="${strokeV}" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${frac.toFixed(4)} 2"/>` : '') +
    ticks.join('') + head + '</svg>';
  const a = arrive(t, 0);
  return layer(key, [
    box('dial', {left: px(cx - S / 2), top: px(cy - S / 2), width: px(S), height: px(S), opacity: a.o, transform: tf({s: 0.9 + 0.1 * a.k})}, [
      svg('arc', markup, {left: '0px', top: '0px', width: '100%', height: '100%'}),
      vstack('mid', [
        words('n', b, formatNumber(lerp(0, value, k), format), S * 0.22, {weight: 700}, {fontVariantNumeric: 'tabular-nums', lineHeight: 1}),
        ...(label ? [words('l', b, labelCase(b, label), Math.max(32, S * 0.06), {body: true, weight: 500, color: b.muted}, {marginTop: px(S * 0.03)})] : []),
      ], {left: '0px', top: '0px', width: '100%', height: '100%', alignItems: 'center', justifyContent: 'center', position: 'absolute'}),
    ]),
  ]);
}

// ------------------------------------------------------------------ 45. Charts drawing on

export type ChartSeries = {values: number[]; label?: string; colour?: string};

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}

/** Catmull-Rom samples through points (x evenly spaced keeps it monotone in x). */
function smoothSamples(pts: [number, number][], steps = 20): [number, number][] {
  if (pts.length < 2) return pts.slice();
  const out: [number, number][] = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] || pts[i];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[i + 2] || p2;
    for (let s = 0; s < steps; s++) {
      const u = s / steps;
      const u2 = u * u;
      const u3 = u2 * u;
      const f = (a: number, b0: number, c: number, d: number) => 0.5 * (2 * b0 + (-a + c) * u + (2 * a - 5 * b0 + 4 * c - d) * u2 + (-a + 3 * b0 - 3 * c + d) * u3);
      out.push([f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])]);
    }
  }
  out.push(pts[pts.length - 1]);
  return out;
}

/** The first fraction k of a sampled line (interpolated end point). */
function partialLine(samples: [number, number][], k: number): [number, number][] {
  if (k <= 0) return [samples[0]];
  const idx = clamp(k) * (samples.length - 1);
  const i = Math.floor(idx);
  const out = samples.slice(0, i + 1);
  if (i < samples.length - 1) {
    const f = idx - i;
    out.push([lerp(samples[i][0], samples[i + 1][0], f), lerp(samples[i][1], samples[i + 1][1], f)]);
  }
  return out;
}
const pathOf = (pts: [number, number][]) => pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('');

/** A chart panel whose lines draw on left to right (the first series as a filled area when `kind` is 'area', with a dot
 *  and a value tag riding its head). Glossy brands fade the area fill downward; flat brands fill it with a solid tint. */
export function chartDraw({t, env, series, labels = [], kind = 'area', start = 0.2, dur = 1.8, title, format = {}, x, y, w, h, min, max, panelStyle = {}}: {
  t: number; env: Env; series: ChartSeries[]; labels?: string[]; kind?: 'line' | 'area'; start?: number; dur?: number; title?: string; format?: NumberFormat;
  x?: number; y?: number; w?: number; h?: number; min?: number; max?: number; panelStyle?: Style}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const W = w ?? Math.min(env.w * 0.72, 1400);
  const H = h ?? Math.min(env.h * 0.74, 800);
  const X = x ?? (env.w - W) / 2;
  const Y = y ?? (env.h - H) / 2;
  const all = series.flatMap((s) => s.values);
  const lo = min ?? Math.min(0, ...all);
  const hi = max ?? niceMax(Math.max(...all));
  const padX = 44;
  const headH = title || series.some((s) => s.label) ? 96 : 30;
  const yLabelW = 40 + Math.max(...[hi, (hi + lo) / 2, lo].map((v) => textWidth(formatNumber(v, {...format, decimals: 0}), 32)));
  const plot: Rect = {x: padX + yLabelW, y: headH + 24, w: W - padX * 2 - yLabelW, h: H - headH - 24 - 40 - 64};
  const colours = [b.primary, b.deep === b.ink ? mixColor(b.muted, b.surface, 0.25) : b.deep, emphasis(b)];
  const kids: Node[] = [];
  if (title || series.some((s) => s.label)) {
    kids.push(hstack('head', [
      ...(title ? [words('title', b, title, 40, {weight: 600}, {flex: 1})] : [box('sp', {position: 'relative', flex: 1})]),
      ...series.filter((s) => s.label).flatMap((s, i) => [
        box(`dot${i}`, {position: 'relative', width: '22px', height: '22px', borderRadius: '50%', background: s.colour || colours[i % colours.length], marginLeft: i ? '30px' : '0px'}),
        words(`lg${i}`, b, s.label!, 32, {body: true, weight: 500, color: b.muted}, {marginLeft: '12px'}),
      ]),
    ], {position: 'absolute', left: px(padX), top: '34px', width: px(W - padX * 2)}));
  }
  const grid: string[] = [];
  const yVals = [lo, (lo + hi) / 2, hi];
  for (let i = 0; i <= 4; i++) {
    const gy = plot.h * (1 - i / 4);
    grid.push(`<line x1="0" y1="${gy.toFixed(1)}" x2="${plot.w}" y2="${gy.toFixed(1)}" stroke="${i === 0 ? lineColour(b) : softColour(b)}" stroke-width="${i === 0 ? 3 : 2}"/>`);
  }
  yVals.forEach((v, i) => kids.push(words(`y${i}`, b, formatNumber(v, {...format, decimals: 0}), 32, {body: true, weight: 500, color: b.muted},
    {position: 'absolute', left: px(padX), top: px(plot.y + plot.h * (1 - (v - lo) / (hi - lo || 1)) - 18), width: px(yLabelW - 24), textAlign: 'right'})));
  const n = Math.max(...series.map((s) => s.values.length));
  const xAt = (i: number) => (n <= 1 ? plot.w / 2 : (plot.w * i) / (n - 1));
  const yAt = (v: number) => plot.h * (1 - (v - lo) / (hi - lo || 1));
  const maxLabels = Math.max(2, Math.floor(plot.w / (Math.max(...labels.map((l) => textWidth(l, 32)), 40) + 30)));
  const every = Math.max(1, Math.ceil(labels.length / maxLabels));
  labels.forEach((l, i) => {
    if (i % every) return;
    kids.push(words(`x${i}`, b, l, 32, {body: true, weight: 500, color: b.muted}, {position: 'absolute', left: px(plot.x + xAt(i) - 100), top: px(plot.y + plot.h + 20),
      width: '200px', textAlign: 'center'}));
  });
  const body: string[] = [];
  const gid = svgId('area', b.primary, W, H);
  let headPt: [number, number] | null = null;
  let headVal = 0;
  series.forEach((s, si) => {
    const pts = s.values.map((v, i) => [xAt(i), yAt(v)] as [number, number]);
    const samples = smoothSamples(pts);
    const k = ease.standard(progress(t, start + si * 0.25, dur));
    if (k <= 0) return;
    const part = partialLine(samples, k);
    const col = s.colour || colours[si % colours.length];
    if (si === 0 && kind === 'area' && part.length > 1) {
      const last = part[part.length - 1];
      body.push(`<path d="${pathOf(part)}L${last[0].toFixed(1)} ${plot.h}L${part[0][0].toFixed(1)} ${plot.h}Z" fill="${flat ? mixColor(col, b.surface, 0.86) : `url(#${gid})`}"/>`);
    }
    body.push(`<path d="${pathOf(part)}" fill="none" stroke="${col}" stroke-width="${si === 0 ? 7 : 5}" stroke-linecap="round" stroke-linejoin="round"${si > 0 ? ' stroke-dasharray="2 14"' : ''}/>`);
    if (si === 0) {
      headPt = part[part.length - 1];
      const fi = clamp(headPt[0] / plot.w) * (s.values.length - 1);
      const i0 = Math.floor(fi);
      headVal = lerp(s.values[i0], s.values[Math.min(s.values.length - 1, i0 + 1)], fi - i0);
    }
  });
  if (headPt) {
    const [hx, hy] = headPt as [number, number];
    if (!flat) body.push(`<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="22" fill="${rgba(b.primary, 0.18)}"/>`);
    body.push(`<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="12" fill="${b.surface}" stroke="${b.primary}" stroke-width="6"/>`);
  }
  const defs = flat ? '' : `<defs><linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${rgba(b.primary, 0.32)}"/><stop offset="1" stop-color="${rgba(b.primary, 0)}"/></linearGradient></defs>`;
  kids.push(svg('plot', `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${plot.w.toFixed(1)} ${plot.h.toFixed(1)}" width="100%" height="100%" style="display:block;overflow:visible">${defs}${grid.join('')}${body.join('')}</svg>`,
    {left: px(plot.x), top: px(plot.y), width: px(plot.w), height: px(plot.h), overflow: 'visible'}));
  if (headPt) {
    const [hx, hy] = headPt as [number, number];
    const tag = formatNumber(headVal, format);
    const tw = textWidth(tag, 34) + 44;
    const tagX = clamp(plot.x + hx - tw / 2, 10, W - tw - 10);
    const above = plot.y + hy - 104;
    kids.push(box('tag', {left: px(tagX), top: px(above < headH - 10 ? plot.y + hy + 36 : above), height: '66px', padding: '0 22px', boxSizing: 'border-box', minWidth: px(tw),
      background: b.deep, borderRadius: panelRadius(b, 1), display: 'flex', alignItems: 'center', justifyContent: 'center',
      opacity: ease.emphasizedDecelerate(progress(t, start, tokenDur('short4')))}, [words('v', b, tag, 34, {weight: 600, color: onFill(b, b.deep)}, {fontVariantNumeric: 'tabular-nums'})]));
  }
  return panel('chart', b, {left: px(X), top: px(Y), width: px(W), height: px(H), overflow: 'visible', ...panelStyle}, kids);
}

// ------------------------------------------------------------------ 46-47. Camera moves on a scene (macro zoom, pull back)

/** The transform that frames `rect` (filling `fill` of the frame) at zoom progress k (0 = the whole scene). */
function viewTransform(env: Env, rect: Rect, fill: number, k: number): {transform: string; s: number; tx: number; ty: number} {
  const sT = Math.max(1, Math.min((env.w * fill) / rect.w, (env.h * fill) / rect.h));
  const s = Math.pow(sT, clamp(k, -0.2, 1.2));
  const wgt = sT === 1 ? k : (s - 1) / (sT - 1);
  const fx = lerp(env.w / 2, rect.x + rect.w / 2, wgt);
  const fy = lerp(env.h / 2, rect.y + rect.h / 2, wgt);
  const tx = env.w / 2 - fx * s;
  const ty = env.h / 2 - fy * s;
  return {transform: `translate(${px(tx)}, ${px(ty)}) scale(${s.toFixed(4)})`, s, tx, ty};
}

/** A focus ring around a rect inside a zoomed layer (its width kept constant on screen). */
function focusRing(key: string, b: Brand, r: Rect, s: number, k: number): Node {
  const width = 6 / s;
  const m = 14 / s;
  return box(key, {left: px(r.x - m), top: px(r.y - m), width: px(r.w + 2 * m), height: px(r.h + 2 * m), boxSizing: 'border-box',
    border: `${width.toFixed(2)}px solid ${b.primary}`, borderRadius: px(b.radius * 2 + m), opacity: clamp(k * 2),
    transform: tf({s: lerp(1.12, 1, ease.emphasizedDecelerate(clamp(k)))})});
}

/** The camera pushes into one control (`rect`, in the scene's pixels) until it fills `fill` of the frame, then a
 *  focus ring settles around it. Wraps any scene Node (a built screen, a screenshot). */
export function macroZoom({t, env, scene, rect, start = 0.3, dur = 1.4, fill = 0.62, ring = true}: {t: number; env: Env; scene: Node; rect: Rect;
  start?: number; dur?: number; fill?: number; ring?: boolean}): Node {
  const k = ease.emphasized(progress(t, start, dur));
  const drift = 0.03 * progress(t, start + dur, 3);
  const v = viewTransform(env, rect, fill, k + drift);
  const inner: Node[] = [scene];
  if (ring) inner.push(focusRing('ring', env.brand, rect, v.s, progress(t, start + dur * 0.85, 0.4)));
  return layer('macro', [box('cam', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), transformOrigin: '0px 0px', transform: v.transform}, inner)],
    {overflow: 'hidden', background: env.brand.background});
}

/** Starts close on a detail (`rect` filling `fill` of the frame, drifting in slightly), holds, then pulls back to the
 *  full screen with an eased move that settles. Wraps any scene Node. */
export function zoomPullBack({t, env, scene, rect, start = 0, hold = 0.9, dur = 1.3, fill = 0.7}: {t: number; env: Env; scene: Node; rect: Rect;
  start?: number; hold?: number; dur?: number; fill?: number}): Node {
  const out = ease.standard(progress(t, start + hold, dur));
  const push = 0.06 * ease.standard(progress(t, start, hold + dur * 0.3));
  const k = (1 + push) * (1 - out);
  const v = viewTransform(env, rect, fill, k);
  return layer('pullback', [box('cam', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), transformOrigin: '0px 0px', transform: v.transform}, [scene])],
    {overflow: 'hidden', background: env.brand.background});
}

// ------------------------------------------------------------------ 48. Panel tilted in 3D

/** A UI panel (any Node built at w x h) turns in perspective from a tilted pose to a gentle near-face-on pose while the
 *  camera dollies in, then keeps drifting. Glossy brands add a faint floor reflection; flat brands none. */
export function panelTilt({t, env, panel: content, w, h, start = 0, dur = 2.2, from = {rx: 30, ry: -38, r: 6}, to = {rx: 8, ry: 12, r: -1}, dolly = 380, x, y}: {
  t: number; env: Env; panel: Node; w: number; h: number; start?: number; dur?: number; from?: {rx: number; ry: number; r?: number};
  to?: {rx: number; ry: number; r?: number}; dolly?: number; x?: number; y?: number}): Node {
  const b = env.brand;
  const k = ease.inOutCubic(progress(t, start, dur));
  const sp = spring(t - start, {frequency: 0.55, damping: 0.8});
  const kk = clamp(lerp(k, sp, 0.4), 0, 1.05);
  const rx = lerp(from.rx, to.rx, kk) + noise(t * 0.4, 3) * 1.5;
  const ry = lerp(from.ry, to.ry, kk) + noise(t * 0.35, 7) * 2;
  const rz = lerp(from.r ?? 0, to.r ?? 0, kk);
  const z = lerp(-dolly, 0, ease.outCubic(progress(t, start, dur * 1.2))) + 40 * progress(t, start + dur, 4);
  const cx = x ?? env.w / 2;
  const cy = y ?? env.h / 2;
  const tilt = (key: string, extra = '') => `translate3d(0px, 0px, ${px(z)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) rotate(${rz.toFixed(2)}deg)${extra}`;
  const kids: Node[] = [];
  if (!isFlat(b)) {
    kids.push(box('reflect', {left: px(cx - w / 2), top: px(cy + h / 2 + 24), width: px(w), height: px(h), transformOrigin: `50% ${px(-h / 2 - 24)}`,
      transform: tilt('r', ' scaleY(-1)'), opacity: 0.18, maskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0) 55%)',
      WebkitMaskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0) 55%)', pointerEvents: 'none'}, [content]));
  }
  kids.push(box('panel', {left: px(cx - w / 2), top: px(cy - h / 2), width: px(w), height: px(h), transformOrigin: '50% 50%', transform: tilt('p'),
    opacity: progress(t, start, 0.3)}, [content]));
  return layer('tilt', [box('persp', {left: '0px', top: '0px', width: '100%', height: '100%', perspective: '2200px', perspectiveOrigin: '50% 45%'}, kids)],
    {overflow: 'hidden'});
}

// ------------------------------------------------------------------ 49. Camera follows the cursor

/** A cursor travels the scene on curved paths and clicks; the camera pushes in to `zoom` and follows it (eased and
 *  slightly behind), never leaving the scene. `scene` may be a function of time (so a clicked card can change state). */
export function cameraFollow({t, env, scene, path, zoom = 1.7, lag = 0.3}: {t: number; env: Env; scene: Node | ((t: number) => Node); path: CursorKey[];
  zoom?: number; lag?: number}): Node {
  const b = env.brand;
  const c = cursorAt(path, t);
  let fx = 0;
  let fy = 0;
  const N = 8;
  for (let i = 0; i < N; i++) {
    const p = cursorAt(path, t - (lag * i) / (N - 1));
    fx += p.x / N;
    fy += p.y / N;
  }
  const t0 = path.length ? path[0].t : 0;
  const t1 = path.length ? path[path.length - 1].t : 1;
  const kz = ease.standard(progress(t, t0 - 0.2, Math.max(0.6, (t1 - t0) * 0.55)));
  const s = lerp(1, zoom, kz);
  const wgt = zoom === 1 ? 0 : (s - 1) / (zoom - 1);
  const vx = lerp(env.w / 2, fx, wgt);
  const vy = lerp(env.h / 2, fy, wgt);
  const tx = clamp(env.w / 2 - vx * s, env.w - env.w * s, 0);
  const ty = clamp(env.h / 2 - vy * s, env.h - env.h * s, 0);
  const node = typeof scene === 'function' ? scene(t) : scene;
  const kids: Node[] = [box('cam', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), transformOrigin: '0px 0px',
    transform: `translate(${px(tx)}, ${px(ty)}) scale(${s.toFixed(4)})`}, [node])];
  const r = clickRipple('rip', b, tx + c.rippleAt.x * s, ty + c.rippleAt.y * s, c.ripple);
  if (r) kids.push(r);
  kids.push(arrowCursor('cursor', b, tx + c.x * s, ty + c.y * s, c.press, 64));
  return layer('follow', kids, {overflow: 'hidden', background: b.background});
}

// ------------------------------------------------------------------ 50. Custom pointer

/** A brand-coloured rounded-triangle pointer glides between targets on curves (leaning into its motion), presses at
 *  clicks (a dip and a hard ring) and may carry a name `label`. Transparent layer: put it over any scene. */
export function pointer({t, env, path, label, size = 64, colour}: {t: number; env: Env; path: CursorKey[]; label?: string; size?: number; colour?: string}): Node {
  const b = env.brand;
  const fill = colour ?? b.primary;
  const c = cursorAt(path, t);
  const lean = clamp(c.vx / 1600, -1, 1) * 14;
  const s = size / 32;
  const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="100%" height="100%" style="display:block;overflow:visible"><path d="M4 3.5 28.5 13.2c1.2.5 1.1 2.2-.1 2.6l-10 3.1-3.2 9.9c-.4 1.2-2.1 1.3-2.6.1L3 4.6c-.3-.7.3-1.4 1-1.1z" fill="${fill}" stroke="${b.surface}" stroke-width="2.4" stroke-linejoin="round"/></svg>`;
  const kids: Node[] = [];
  const r = clickRipple('rip', b, c.rippleAt.x, c.rippleAt.y, c.ripple, fill, 70);
  if (r) kids.push(r);
  kids.push(box('ptr', {left: px(c.x - 4 * s), top: px(c.y - 3.5 * s), width: px(size), height: px(size), transformOrigin: `${px(4 * s)} ${px(3.5 * s)}`,
    transform: tf({r: lean, s: 1 - 0.18 * c.press}), zIndex: 50}, [
    svg('shape', markup, {left: '0px', top: '0px', width: '100%', height: '100%'}),
    ...(label ? [box('tag', {left: px(size * 0.7), top: px(size * 0.82), height: '58px', padding: '0 22px', background: fill, borderRadius: px(Math.min(29, b.radius * 1.5)),
      display: 'flex', alignItems: 'center', boxSizing: 'border-box', transform: tf({r: -lean})}, [words('l', b, label, 32, {weight: 600, color: onFill(b, fill)})])] : []),
  ]));
  return layer('pointer', kids);
}

// ------------------------------------------------------------------ 51. Connector lines drawing

export type FlowNode = {id: string; x: number; y: number; label: string; icon?: GlyphName; initials?: string};

/** Name tags or workflow nodes pop in at their positions, then curved connector lines draw between them one after
 *  another, a small pulse travelling each finished line. Lines run under the tags, centre to centre. */
export function connectors({t, env, nodes, links, start = 0.2, nodeSpan = 0.6, linkDur = 0.55, linkGap = 0.25, vertical = false}: {t: number; env: Env;
  nodes: FlowNode[]; links: {from: string; to: string}[]; start?: number; nodeSpan?: number; linkDur?: number; linkGap?: number; vertical?: boolean}): Node {
  const b = env.brand;
  const at = new Map(nodes.map((n, i) => [n.id, start + (nodes.length <= 1 ? 0 : (nodeSpan * i) / (nodes.length - 1))]));
  const pos = new Map(nodes.map((n) => [n.id, n]));
  const linksStart = start + nodeSpan + 0.3;
  const paths: string[] = [];
  links.forEach((l, i) => {
    const a = pos.get(l.from);
    const c = pos.get(l.to);
    if (!a || !c) return;
    const s0 = Math.max(linksStart + i * linkGap, (at.get(l.to) ?? 0) + 0.2);
    const k = ease.inOutCubic(progress(t, s0, linkDur));
    if (k <= 0) return;
    const horiz = vertical ? false : Math.abs(c.x - a.x) >= Math.abs(c.y - a.y) * 0.6;
    const c1 = horiz ? [a.x + (c.x - a.x) * 0.5, a.y] : [a.x, a.y + (c.y - a.y) * 0.5];
    const c2 = horiz ? [c.x - (c.x - a.x) * 0.5, c.y] : [c.x, c.y - (c.y - a.y) * 0.5];
    const d = `M${a.x} ${a.y}C${c1[0]} ${c1[1]} ${c2[0]} ${c2[1]} ${c.x} ${c.y}`;
    paths.push(`<path d="${d}" pathLength="1" fill="none" stroke="${b.primary}" stroke-width="6" stroke-linecap="round" stroke-dasharray="1 1" stroke-dashoffset="${(1 - k).toFixed(4)}"/>`);
    if (k >= 1) {
      const u = ((t - s0 - linkDur) * 0.7 + i * 0.13) % 1;
      const bez = (p0: number, p1: number, p2: number, p3: number) => {
        const v = 1 - u;
        return v * v * v * p0 + 3 * v * v * u * p1 + 3 * v * u * u * p2 + u * u * u * p3;
      };
      const px0 = bez(a.x, c1[0], c2[0], c.x);
      const py0 = bez(a.y, c1[1], c2[1], c.y);
      paths.push(`<circle cx="${px0.toFixed(1)}" cy="${py0.toFixed(1)}" r="11" fill="${b.surface}" stroke="${b.primary}" stroke-width="5"/>`);
    }
  });
  const tags = nodes.map((n, i) => {
    const a = appear(t, at.get(n.id) ?? 0, 2.4, 0.58);
    const tone = [b.primary, b.deep, emphasis(b)][i % 3];
    const lead = n.icon || !n.initials
      ? box('lead', {position: 'relative', width: '72px', height: '72px', borderRadius: panelRadius(b, 1.2), background: softColour(b), display: 'flex',
        alignItems: 'center', justifyContent: 'center', flexShrink: 0}, [glyph('g', n.icon || 'grid', b.primary, 38)])
      : box('lead', {position: 'relative', width: '72px', height: '72px', borderRadius: '50%', background: tone, display: 'flex', alignItems: 'center',
        justifyContent: 'center', flexShrink: 0}, [words('i', b, n.initials.slice(0, 2), 32, {weight: 700, color: onFill(b, tone)})]);
    return box(`n${i}`, {left: px(n.x), top: px(n.y), display: 'flex', flexDirection: 'row', alignItems: 'center', gap: '20px', padding: '18px 32px 18px 18px',
      background: b.surface, border: `2px solid ${lineColour(b)}`, borderRadius: panelRadius(b, 2), boxShadow: panelShadow(b), whiteSpace: 'nowrap',
      transform: `translate(-50%, -50%) ${tf({s: 0.6 + 0.4 * a.k})}`, opacity: a.o}, [lead, words('l', b, n.label, 38, {weight: 600})]);
  });
  return layer('connectors', [
    svg('lines', `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${env.w} ${env.h}" width="100%" height="100%" style="display:block">${paths.join('')}</svg>`,
      {left: '0px', top: '0px', width: '100%', height: '100%'}),
    ...tags,
  ]);
}

// ------------------------------------------------------------------ 52. Avatar network

export type Person = {src?: string; initials?: string; crop?: {x: number; y: number; zoom: number}; online?: boolean};

/** A dot-grid field, a central logo card, and people (photos cropped round, or initials circles) popping in around it
 *  and drifting on slow orbits, joined to the centre by dashed lines that draw in. Glossy brands pulse soft rings around
 *  the centre; flat brands use hard concentric rings. */
export function avatarNetwork({t, env, people, logo, start = 0.2, span = 1.0, seed = 7}: {t: number; env: Env; people: Person[]; logo?: string;
  start?: number; span?: number; seed?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = env.w / 2;
  const cy = env.h / 2;
  const R = rng(seed);
  const pid = svgId('dots', env.w, env.h, b.primary);
  const pan = (t * 12) % 48;
  const kids: Node[] = [
    svg('grid', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" style="display:block"><defs><pattern id="${pid}" width="48" height="48" patternUnits="userSpaceOnUse" x="${pan.toFixed(1)}" y="${(pan * 0.5).toFixed(1)}"><circle cx="24" cy="24" r="3" fill="${lineColour(b)}"/></pattern></defs><rect width="100%" height="100%" fill="url(#${pid})"/></svg>`,
      {left: '0px', top: '0px', width: '100%', height: '100%'}),
  ];
  const rings: string[] = [];
  if (flat) {
    [260, 400, 540].forEach((r, i) => rings.push(`<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${lineColour(b)}" stroke-width="3" stroke-dasharray="${i === 1 ? '14 14' : 'none'}" transform="rotate(${(t * 8 * (i % 2 ? -1 : 1)).toFixed(2)} ${cx} ${cy})"/>`));
  } else {
    for (let i = 0; i < 3; i++) {
      const p = ((t * 0.45 + i / 3) % 1);
      rings.push(`<circle cx="${cx}" cy="${cy}" r="${(220 + p * 420).toFixed(1)}" fill="${rgba(b.primary, 0.05 * (1 - p))}" stroke="${rgba(b.primary, 0.35 * (1 - p))}" stroke-width="3"/>`);
    }
  }
  const spots = people.map((p, i) => {
    const ang = (i / people.length) * Math.PI * 2 + (R() - 0.5) * 0.22 - Math.PI / 2 + t * 0.05;
    const rr = (i % 2 ? 0.8 : 1) + (R() - 0.5) * 0.08;
    const size = 140 + R() * 60;
    const x = cx + Math.cos(ang) * env.w * 0.33 * rr + noise(t * 0.5 + i * 3.1, seed + i) * 22;
    const y = cy + Math.sin(ang) * env.h * 0.36 * rr + noise(t * 0.5 + i * 5.3, seed + i + 50) * 22;
    return {p, x, y, size, at: start + (people.length <= 1 ? 0 : (span * i) / (people.length - 1)), cropX: 0.3 + R() * 0.4, cropY: 0.3 + R() * 0.4, zoom: 1.1 + R() * 0.4};
  });
  const lines = spots.map((s, i) => {
    const k = ease.outCubic(progress(t, s.at + 0.15, 0.5));
    if (k <= 0) return '';
    const ex = lerp(cx, s.x, k);
    const ey = lerp(cy, s.y, k);
    return `<line x1="${cx}" y1="${cy}" x2="${ex.toFixed(1)}" y2="${ey.toFixed(1)}" stroke="${mixColor(b.primary, b.surface, 0.55)}" stroke-width="4" stroke-dasharray="4 14" stroke-linecap="round" stroke-dashoffset="${(-t * 30 - i * 7).toFixed(1)}"/>`;
  });
  kids.push(svg('net', `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${env.w} ${env.h}" width="100%" height="100%" style="display:block">${rings.join('')}${lines.join('')}</svg>`,
    {left: '0px', top: '0px', width: '100%', height: '100%'}));
  spots.forEach((s, i) => {
    const a = appear(t, s.at, 2.2, 0.55);
    if (!a.on) return;
    const tone = [b.primary, b.deep, emphasis(b)][i % 3];
    const crop = s.p.crop ?? {x: s.cropX, y: s.cropY, zoom: s.zoom};
    const iw = s.size * crop.zoom * (16 / 9);
    const ih = s.size * crop.zoom;
    const inner: Node = s.p.src
      ? image('img', s.p.src, {left: px(-(iw - s.size) * crop.x), top: px(-(ih - s.size) * crop.y), width: px(iw), height: px(ih)})
      : box('ini', {left: '0px', top: '0px', width: '100%', height: '100%', background: tone, display: 'flex', alignItems: 'center', justifyContent: 'center'},
        [words('t', b, (s.p.initials || '?').slice(0, 2), s.size * 0.36, {weight: 700, color: onFill(b, tone)})]);
    const avatar: Node[] = [box('clip', {left: '0px', top: '0px', width: '100%', height: '100%', borderRadius: '50%', overflow: 'hidden',
      border: `6px solid ${b.surface}`, boxSizing: 'border-box', background: softColour(b), boxShadow: panelShadow(b)}, [inner])];
    if (s.p.online) avatar.push(box('on', {right: '4px', bottom: '4px', width: px(s.size * 0.22), height: px(s.size * 0.22), borderRadius: '50%',
      background: successColour(b), border: `5px solid ${b.surface}`, boxSizing: 'border-box'}));
    kids.push(box(`p${i}`, {left: px(s.x - s.size / 2), top: px(s.y - s.size / 2), width: px(s.size), height: px(s.size), opacity: a.o,
      transform: tf({s: a.k})}, avatar));
  });
  const la = appear(t, start - 0.1, 2, 0.6);
  const lw = logo ? 560 : 220;
  kids.push(panel('logo', b, {left: px(cx - lw / 2), top: px(cy - 110), width: px(lw), height: '220px', borderRadius: logo ? panelRadius(b, 2.5) : '50%',
    display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '0 56px', opacity: la.o, transform: tf({s: 0.8 + 0.2 * la.k}),
    boxShadow: panelShadow(b, 'dialog')}, logo ? [image('img', logo, {position: 'relative', width: '100%', height: '120px', objectFit: 'contain'})]
    : [glyph('g', 'users', b.primary, 110)], 'dialog'));
  return layer('network', kids, {background: b.background, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 53. Floating app icons

/** Generic tool icons (rounded tiles with simple glyphs) fly in from depth and tumble into a floating cluster in CSS 3D,
 *  each bobbing and turning on its own. Glossy tiles carry a sheen and soft shadow; flat tiles are solid with a hard
 *  extruded edge. */
export function floatingIcons({t, env, icons, start = 0.1, x, y, spread, seed = 11}: {t: number; env: Env; icons: GlyphName[]; start?: number;
  x?: number; y?: number; spread?: number; seed?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const cx = x ?? env.w / 2;
  const cy = y ?? env.h / 2;
  const R = spread ?? Math.min(env.w, env.h) * 0.34;
  const rnd = rng(seed);
  const fills = [b.primary, b.surface, b.deep, softColour(b), emphasis(b)];
  const placed: {x: number; y: number}[] = [];
  const tiles = icons.map((name, i) => {
    let best = {x: 0, y: 0};
    let bestD = -1;
    for (let c = 0; c < 40; c++) {
      const a = rnd() * Math.PI * 2;
      const rr = R * Math.sqrt(rnd());
      const cand = {x: Math.cos(a) * rr * 1.75, y: Math.sin(a) * rr * 0.9};
      const d = placed.length ? Math.min(...placed.map((p) => Math.hypot((p.x - cand.x) / 1.2, p.y - cand.y))) : 1e9 - Math.hypot(cand.x, cand.y);
      if (d > bestD) {
        bestD = d;
        best = cand;
      }
    }
    placed.push(best);
    const z = (rnd() - 0.5) * 420;
    const size = 170 + rnd() * 60;
    return {name, i, x: best.x, y: best.y, z, size, fill: fills[i % fills.length], ph: rnd() * 10, at: start + i * 0.07};
  }).sort((a, c) => a.z - c.z);
  const nodes = tiles.map((tile) => {
    const k = spring(t - tile.at, {frequency: 1.1, damping: 0.62});
    const o = clamp((t - tile.at) / 0.25);
    const bob = Math.sin((t + tile.ph) * 1.6) * 18;
    const rx = noise(t * 0.5 + tile.ph, seed + tile.i) * 18 + (1 - k) * 70;
    const ry = noise(t * 0.45 + tile.ph * 2, seed + tile.i + 9) * 22 + (1 - k) * -90;
    const rz = noise(t * 0.3 + tile.ph * 3, seed + tile.i + 19) * 10;
    const zz = lerp(-1400, tile.z, k);
    const glyphColour = tile.fill === b.surface || tile.fill === softColour(b) ? b.primary : onFill(b, tile.fill);
    const radius = px(tile.size * 0.24);
    const face: Node[] = [];
    if (flat) {
      face.push(box('edge', {left: '0px', top: '0px', width: '100%', height: '100%', borderRadius: radius, background: mixColor(tile.fill === b.surface ? lineColour(b) : tile.fill, b.ink, 0.28),
        transform: 'translate3d(0px, 0px, -18px)'}));
    }
    face.push(box('face', {left: '0px', top: '0px', width: '100%', height: '100%', borderRadius: radius, background: tile.fill, display: 'flex', alignItems: 'center',
      justifyContent: 'center', overflow: 'hidden', border: tile.fill === b.surface ? `2px solid ${lineColour(b)}` : undefined, boxSizing: 'border-box',
      boxShadow: flat || !panelShadow(b) ? undefined : `0 14px 26px ${rgba(b.deep || b.ink, 0.2)}`}, [
      ...(flat ? [] : [box('sheen', {left: '0px', top: '0px', width: '100%', height: '100%', background: `linear-gradient(150deg, ${rgba('#ffffff', 0.34)} 0%, ${rgba('#ffffff', 0)} 55%)`})]),
      glyph('g', tile.name, glyphColour, tile.size * 0.46),
    ]));
    return box(`i${tile.i}`, {left: px(cx + tile.x - tile.size / 2), top: px(cy + tile.y - tile.size / 2), width: px(tile.size), height: px(tile.size),
      transformStyle: 'preserve-3d', opacity: o, transform: `translate3d(0px, ${px(bob)}, ${px(zz)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) rotate(${rz.toFixed(2)}deg)`}, face);
  });
  return layer('icons', [box('persp', {left: '0px', top: '0px', width: '100%', height: '100%', perspective: '1600px', transformStyle: 'preserve-3d'},
    [box('world', {left: '0px', top: '0px', width: '100%', height: '100%', transformStyle: 'preserve-3d',
      transform: `rotateY(${(noise(t * 0.2, seed) * 8).toFixed(2)}deg) rotateX(${(noise(t * 0.18, seed + 3) * 5).toFixed(2)}deg)`}, nodes)])]);
}

// ------------------------------------------------------------------ 54. Video-call tile in the UI

/** A product screen with a live video tile (env.footage or `src`, the clip's own time) with a name tag and moving audio
 *  bars, a live badge and a running timer, while notes build line by line beside it (each typed in, then ticked). */
export function videoCallTile({t, env, src, name, title, notes, notesTitle = 'Notes', start = 0.3, each = 1.0, clockStart = 754, x, y, w, h}: {t: number; env: Env;
  src?: string; name: string; title?: string; notes: string[]; notesTitle?: string; start?: number; each?: number; clockStart?: number; x?: number; y?: number; w?: number; h?: number}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const W = w ?? Math.min(env.w * 0.9, 1760);
  const H = h ?? Math.min(env.h * 0.86, 940);
  const X = x ?? (env.w - W) / 2;
  const Y = y ?? (env.h - H) / 2;
  const clip = src ?? env.footage;
  const secs = Math.floor(clockStart + t);
  const clock = `${String(Math.floor(secs / 60)).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`;
  const live = flat ? (Math.floor(t * 1.6) % 2 === 0 ? 1 : 0.35) : 0.55 + 0.45 * Math.cos(t * Math.PI * 1.6);
  const header = hstack('head', [
    ...(title ? [words('title', b, title, 38, {weight: 600}, {flex: 1})] : [box('sp', {position: 'relative', flex: 1})]),
    hstack('live', [box('dot', {position: 'relative', width: '18px', height: '18px', borderRadius: '50%', background: dangerColour(b), opacity: live}),
      words('l', b, labelCase(b, 'Live'), 32, {weight: 600, color: dangerColour(b)}, {marginLeft: '12px'})],
    {padding: '0 22px', height: '60px', borderRadius: '30px', background: mixColor(dangerColour(b), b.surface, 0.9)}),
    words('clock', b, clock, 34, {weight: 600, color: b.muted}, {marginLeft: '24px', fontVariantNumeric: 'tabular-nums'}),
  ], {height: '104px', padding: '0 40px', borderBottom: `2px solid ${lineColour(b)}`, flexShrink: 0});
  const bars = [0, 1, 2, 3].map((i) => box(`b${i}`, {position: 'relative', width: '8px', marginLeft: i ? '6px' : '0px', borderRadius: '4px', background: successColour(b),
    height: px(10 + 26 * Math.abs(noise(t * 6 + i * 1.7, 31 + i)))}));
  const videoKids: Node[] = [
    clip ? media('clip', clip, t, {left: '0px', top: '0px', width: '100%', height: '100%'})
      : box('empty', {left: '0px', top: '0px', width: '100%', height: '100%', background: darkGround(b)}),
    hstack('tag', [glyph('mic', 'mic', b.surface, 36), words('n', b, name, 34, {weight: 600, color: b.surface}, {margin: '0 18px 0 12px'}),
      hstack('bars', bars, {height: '40px', alignItems: 'center'})],
    {position: 'absolute', left: '28px', bottom: '28px', height: '72px', padding: '0 26px', borderRadius: panelRadius(b, 1.5),
      background: flat ? b.deep : rgba(b.deep, 0.72)}),
  ];
  const noteRows = notes.map((n, i) => {
    const at = start + 0.5 + i * each;
    if (t < at) return null;
    const typed = n.slice(0, Math.floor(clamp((t - at) * 40, 0, n.length)));
    const done = typed.length === n.length;
    const a = appear(t, at, 2.4, 0.65);
    const tick = done ? progress(t, at + n.length / 40, 0.3) : 0;
    return hstack(`n${i}`, [
      box('mark', {position: 'relative', width: '44px', height: '44px', borderRadius: '50%', flexShrink: 0, alignSelf: 'flex-start', marginTop: '2px',
        background: tick > 0 ? b.primary : softColour(b), display: 'flex', alignItems: 'center', justifyContent: 'center'},
      [checkMark('c', onFill(b, b.primary), 30, tick)]),
      text('t', typed + (!done ? '' : ''), {...typeStyle(b, 34, {body: true, weight: 500}), position: 'relative', whiteSpace: 'normal', lineHeight: 1.3,
        marginLeft: '20px', flex: 1}),
    ], {alignItems: 'flex-start', opacity: a.o, transform: tf({y: (1 - a.k) * 24}), marginBottom: '28px'});
  }).filter(Boolean) as Node[];
  const a = appear(t, 0, 2, 0.75);
  const body = hstack('body', [
    box('video', {position: 'relative', flex: '0 0 60%', alignSelf: 'stretch', borderRadius: panelRadius(b, 1.6), overflow: 'hidden', background: darkGround(b)}, videoKids),
    vstack('notes', [
      hstack('nh', [glyph('g', 'sparkle', b.primary, 40), words('t', b, notesTitle, 38, {weight: 600}, {marginLeft: '14px'})], {marginBottom: '30px'}),
      ...noteRows,
    ], {flex: 1, alignSelf: 'stretch', marginLeft: '36px', padding: '30px 34px', background: softColour(b), borderRadius: panelRadius(b, 1.6), overflow: 'hidden'}),
  ], {flex: 1, alignItems: 'stretch', padding: '32px 36px 36px', minHeight: '0px'});
  return layer('call', [panel('screen', b, {left: px(X), top: px(Y), width: px(W), height: px(H), display: 'flex', flexDirection: 'column', opacity: a.o,
    transform: tf({y: (1 - a.k) * 50, s: 0.97 + 0.03 * a.k})}, [header, body], 'dialog')]);
}

// ------------------------------------------------------------------ 55. UI floating in a 3D scene

/** A window frame (a slim title bar with three dots) around a screenshot or a built panel. */
function windowFrame(key: string, b: Brand, content: string | Node, w: number, h: number, i: number): Node {
  const bar = 48;
  const inner: Node = typeof content === 'string'
    ? image('img', content, {left: '0px', top: px(bar), width: px(w), height: px(h - bar), objectFit: 'cover', objectPosition: '50% 0%'})
    : box('node', {left: '0px', top: px(bar), width: px(w), height: px(h - bar), overflow: 'hidden', background: b.background}, [content]);
  return box(key, {left: '0px', top: '0px', width: px(w), height: px(h), background: b.surface, borderRadius: panelRadius(b, 1.5), overflow: 'hidden',
    border: `2px solid ${lineColour(b)}`, boxSizing: 'border-box', boxShadow: panelShadow(b, 'dialog')}, [
    box('bar', {left: '0px', top: '0px', width: '100%', height: px(bar), borderBottom: `2px solid ${lineColour(b)}`, background: b.surface}, [0, 1, 2].map((d) =>
      box(`d${d}`, {left: px(22 + d * 28), top: px(bar / 2 - 8), width: '16px', height: '16px', borderRadius: '50%', background: d === i % 3 ? soft2Colour(b) : lineColour(b)}))),
    inner,
  ]);
}

/** Product windows (screenshots as paths, or built panels) hover on a curved ribbon (a carousel arc receding to the sides,
 *  or with `wrap` an arc wrapping round the viewer) in a CSS-3D room,
 *  each rising into place and bobbing, while the camera slowly pans and dollies. A dark ground: glossy brands get a soft
 *  light behind and a fading floor grid; flat brands a hard-lined floor grid. Built panels are laid out at `ww` x `wh`. */
export function uiRoom({t, env, windows, start = 0.1, ww = 900, wh = 580, step = 34, radius = 1900, pan = 9, wrap = false}: {t: number; env: Env; windows: (string | Node)[];
  start?: number; ww?: number; wh?: number; step?: number; radius?: number; pan?: number; wrap?: boolean}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const ground = darkGround(b);
  const mid = (windows.length - 1) / 2;
  const cam = ease.inOutCubic(progress(t, 0, 6));
  const rotY = lerp(pan, -pan, cam);
  const dolly = wrap ? lerp(-900, -560, ease.outCubic(progress(t, 0, 5))) : lerp(-620, -240, ease.outCubic(progress(t, 0, 5)));
  const pivot = wrap ? radius : -radius;
  const gid = svgId('floor', b.primary, flat ? 1 : 0);
  const gridLine = flat ? rgba(b.surface, 0.14) : rgba(b.primary, 0.5);
  const floor = box('floor', {left: px(-3000), top: px(wh / 2 + 140 - 3000), width: '6000px', height: '6000px', transform: 'rotateX(90deg)',
    ...(flat ? {} : {maskImage: 'radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0) 45%)', WebkitMaskImage: 'radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0) 45%)'})}, [
    svg('lines', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" style="display:block"><defs><pattern id="${gid}" width="160" height="160" patternUnits="userSpaceOnUse"><path d="M160 0H0V160" fill="none" stroke="${gridLine}" stroke-width="3"/></pattern></defs><rect width="100%" height="100%" fill="url(#${gid})"/></svg>`,
      {left: '0px', top: '0px', width: '100%', height: '100%'}),
  ]);
  const wins = windows.map((content, i) => {
    const a = spring(t - (start + Math.abs(i - mid) * 0.18), {frequency: 1.2, damping: 0.7});
    const o = clamp((t - (start + Math.abs(i - mid) * 0.18)) / 0.3);
    const theta = (i - mid) * step;
    const bob = Math.sin(t * 1.1 + i * 1.3) * 14;
    return box(`w${i}`, {left: px(-ww / 2), top: px(-wh / 2), width: px(ww), height: px(wh), transformStyle: 'preserve-3d', opacity: o,
      transform: `translateZ(${px(pivot)}) rotateY(${(wrap ? -theta : theta).toFixed(2)}deg) translateZ(${px(-pivot)}) translate3d(0px, ${px(bob + (1 - a) * 260)}, 0px) rotateX(${((1 - a) * -20).toFixed(2)}deg)`},
    [windowFrame('frame', b, content, ww, wh, i)]);
  });
  const kids: Node[] = [];
  if (!flat) kids.push(box('light', {left: '0px', top: '0px', width: '100%', height: '100%', background: `radial-gradient(ellipse 60% 55% at 50% 42%, ${rgba(b.primary, 0.35)} 0%, ${rgba(b.primary, 0)} 70%)`}));
  kids.push(box('persp', {left: '0px', top: '0px', width: '100%', height: '100%', perspective: '1500px', perspectiveOrigin: '50% 40%'}, [
    box('world', {left: px(env.w / 2), top: px(env.h / 2), width: '0px', height: '0px', transformStyle: 'preserve-3d',
      transform: `translateZ(${px(dolly)}) rotateX(-4deg) rotateY(${rotY.toFixed(2)}deg)`}, [floor, ...wins]),
  ]));
  return layer('room', kids, {background: ground, overflow: 'hidden'});
}

// ------------------------------------------------------------------ 71. Device frame (a device whose screen becomes the frame)

/** A rect of aspect `aspect` (w / h) around `r`'s centre, covering it, shrunk to fit inside `bounds` and moved inside it. */
function aspectRect(r: Rect, aspect: number, bounds: Rect): Rect {
  let w = r.w;
  let h = r.h;
  if (w / h > aspect) h = w / aspect;
  else w = h * aspect;
  const fit = Math.min(1, bounds.w / w, bounds.h / h);
  w *= fit;
  h *= fit;
  const x = clamp(r.x + r.w / 2 - w / 2, bounds.x, bounds.x + bounds.w - w);
  const y = clamp(r.y + r.h / 2 - h / 2, bounds.y, bounds.y + bounds.h - h);
  return {x, y, w, h};
}

/** A rect of size (w, h) fitted inside `r` (uniform scale, centred): the scale and the placed rect. */
function fitIn(w: number, h: number, r: Rect): {s: number; rect: Rect} {
  const s = Math.min(r.w / w, r.h / h);
  return {s, rect: {x: r.x + (r.w - w * s) / 2, y: r.y + (r.h - h * s) / 2, w: w * s, h: h * s}};
}

/** What a device's screen shows: a builder that lays the UI out at the size it is given, a Node built at a fixed size, or
 *  an image path. */
export type DeviceScreen = Node | string | ((size: {w: number; h: number}) => Node);

/**
 * A device rises into place (emphasized decelerate over `enterDur`) showing `screen`, drifting very slightly while it
 * holds. At `becomeAt` the camera pushes in on the emphasized path (`becomeDur`, about dur('long4')) until the screen's
 * content exactly fills the frame and the device has left it: from then on the content is the shot.
 *
 * The device follows the frame (`device: 'auto'`): landscape frames get a laptop (a 16:10 screen), portrait frames a
 * phone when the screen has a mobile layout, else a frameless rounded screen card, square frames the card.
 *
 * `screen`:
 * - a builder `(size) => Node` (rebuilt UI: the best choice): called with the screen's own size in frame pixels when it
 *   fills the frame (the frame's size for the laptop and the card; the phone screen's size for the phone), so the UI lays
 *   out natively at that width and wraps its text: nothing is cut.
 * - an image path (a screenshot) or a Node built at `screenSize` (default: the frame's size for its layout; desktop is
 *   landscape, mobile portrait). `crop` (shares of it) is the region the shot is about; it is shown whole with `cropPad`
 *   of the screen's ground around it (default 2% of its longer side, in its pixels), scaled to fit the screen (contain),
 *   never cut further and never widened into neighbouring content. Without `crop`, the whole screenshot is shown the same
 *   way. Snapping the region to whole elements (a full row, a whole field) is the caller's job. `fill` is the screen's
 *   ground around it (default the brand's surface; pass the screenshot's page colour to hide the region's edge).
 * `layout` 'mobile' is inferred when `screenSize` is taller than wide, else 'desktop'. Nothing is ever stretched: every
 * scale is uniform, and the content is a scaled Node (pixel-sharp, never a bitmap of itself). Flat brands get solid tones
 * and hard edges; a soft shadow only where the brand's shadows allow it.
 */
export function deviceFrame({t, env, screen, start = 0, enterDur = tokenDur('long4'), becomeAt, becomeDur = tokenDur('long4'), x, y, w, ground,
  device = 'auto', layout, crop, cropPad, screenSize, fill}: {
  t: number; env: Env; screen: DeviceScreen; start?: number; enterDur?: number; becomeAt?: number; becomeDur?: number; x?: number; y?: number; w?: number;
  ground?: string; device?: 'auto' | 'laptop' | 'phone' | 'card'; layout?: 'desktop' | 'mobile'; crop?: Rect; cropPad?: number; screenSize?: {w: number; h: number}; fill?: string}): Node {
  const b = env.brand;
  const flat = isFlat(b);
  const bg = ground ?? b.background;
  const aspect = env.w / env.h;
  const lay = layout ?? (screenSize && screenSize.h > screenSize.w ? 'mobile' : 'desktop');
  const long = Math.max(env.w, env.h);
  const short = Math.min(env.w, env.h);
  const kind = device !== 'auto' ? device : aspect > 1.05 ? 'laptop' : aspect < 0.95 && lay === 'mobile' ? 'phone' : 'card';
  // The phone's screen: the frame's shape when the frame is phone-shaped, else a modern 9:19.5 (or 9:16) screen.
  const phoneAspect = clamp(aspect, 9 / 19.5, 9 / 16);
  // The canvas: the screen's content at the size it has when it fills the frame (frame pixels).
  const canvas = kind === 'phone' ? {w: env.w, h: env.w / phoneAspect} : {w: env.w, h: env.h};
  let content: Node;
  let screenGround: string;
  if (typeof screen === 'function') {
    content = screen({w: canvas.w, h: canvas.h});
    screenGround = groundOf(content) ?? b.surface;
  } else {
    // A screenshot or a fixed-size Node: its padded region of interest, whole, contained in the canvas.
    const natural = screenSize ?? (lay === 'mobile'
      ? (env.h > env.w ? {w: env.w, h: env.h} : {w: short, h: short * 16 / 9})
      : (env.w > env.h ? {w: env.w, h: env.h} : {w: long, h: long * 9 / 16}));
    const src: Node = typeof screen === 'string'
      ? image('img', screen, {position: 'absolute', left: '0px', top: '0px', width: px(natural.w), height: px(natural.h), objectFit: 'contain', objectPosition: '50% 0%'})
      : screen;
    screenGround = fill ?? (typeof screen === 'string' ? undefined : groundOf(screen)) ?? b.surface;
    // Only the region itself shows; the padding is the screen's ground, so no half line from outside the region creeps in.
    const R: Rect = crop ? (() => {
      const x0 = clamp(crop.x * natural.w, 0, natural.w);
      const y0 = clamp(crop.y * natural.h, 0, natural.h);
      const x1 = clamp((crop.x + crop.w) * natural.w, 0, natural.w);
      const y1 = clamp((crop.y + crop.h) * natural.h, 0, natural.h);
      return {x: x0, y: y0, w: Math.max(1, x1 - x0), h: Math.max(1, y1 - y0)};
    })() : {x: 0, y: 0, w: natural.w, h: natural.h};
    const pad = crop ? (cropPad ?? Math.max(natural.w, natural.h) * 0.02) : 0;
    const fit = fitIn(R.w + 2 * pad, R.h + 2 * pad, {x: 0, y: 0, w: canvas.w, h: canvas.h});
    const shown: Rect = {x: fit.rect.x + pad * fit.s, y: fit.rect.y + pad * fit.s, w: R.w * fit.s, h: R.h * fit.s};
    content = box('content', {left: '0px', top: '0px', width: px(canvas.w), height: px(canvas.h), overflow: 'hidden', background: screenGround}, [
      box('region', {left: px(shown.x), top: px(shown.y), width: px(shown.w), height: px(shown.h), overflow: 'hidden'}, [
        box('src', {left: px(-R.x * fit.s), top: px(-R.y * fit.s), width: px(natural.w), height: px(natural.h), transformOrigin: '0px 0px',
          transform: `scale(${fit.s.toFixed(5)})`}, [src]),
      ]),
    ]);
  }
  // The part of the canvas that becomes the frame: all of it, unless the phone's screen is not the frame's shape.
  const whole: Rect = {x: 0, y: 0, w: canvas.w, h: canvas.h};
  const region = aspectRect(whole, aspect, whole);
  const endScale = env.w / region.w;
  const kb = becomeAt === undefined ? 0 : ease.emphasized(progress(t, becomeAt, becomeDur));
  if (kb >= 1) {
    return layer('device', [box('end', {left: '0px', top: '0px', width: px(canvas.w), height: px(canvas.h), transformOrigin: '0px 0px',
      transform: `translate(${px(-region.x * endScale)}, ${px(-region.y * endScale)}) scale(${endScale.toFixed(5)})`}, [content])], {background: screenGround, overflow: 'hidden'});
  }
  if (t < start) return layer('device', [], {background: bg});
  const enter = ease.emphasizedDecelerate(progress(t, start, enterDur));
  const drift = 1 + 0.02 * ease.standard(progress(t, start + enterDur, 4));
  const cx = x ?? env.w / 2;
  const cy = (y ?? env.h * (kind === 'laptop' ? 0.52 : 0.5)) + (1 - enter) * env.h * 0.42;
  const deep = b.deep || b.ink;
  const bezel = mixColor(deep, '#000000', 0.15);
  const rim = mixColor(deep, b.surface, 0.22);
  const rimW = Math.max(2, short * 0.002);
  const softShadow = panelShadow(b, 'card');
  const parts: Node[] = [];
  let screenRect: Rect;
  let screenR: number;
  let place: {s: number; rect: Rect};
  if (kind === 'laptop') {
    const W = (w ?? env.w * (aspect > 1.05 ? 0.6 : 0.9)) * drift;
    const side = W * 0.02;
    const top = W * 0.026;
    const bottom = W * 0.03;
    const sw = W - 2 * side;
    const sh = (sw * 10) / 16;
    const lidH = top + sh + bottom;
    const baseW = W * 1.14;
    const baseH = Math.max(10, W * 0.024);
    const lid: Rect = {x: cx - W / 2, y: cy - (lidH + baseH) / 2, w: W, h: lidH};
    screenRect = {x: lid.x + side, y: lid.y + top, w: sw, h: sh};
    screenR = W * 0.004;
    place = fitIn(canvas.w, canvas.h, screenRect);
    const baseTop = mixColor(deep, b.surface, 0.78);
    const baseLip = mixColor(deep, b.surface, 0.58);
    const lidR = W * 0.022;
    parts.push(box('lid', {left: px(lid.x), top: px(lid.y), width: px(lid.w), height: px(lid.h), background: bezel, borderRadius: `${px(lidR)} ${px(lidR)} 0px 0px`,
      boxShadow: [`inset 0 0 0 ${px(rimW)} ${rim}`, flat ? undefined : softShadow].filter(Boolean).join(', ')}, [
      box('cam', {left: px(W / 2 - W * 0.004), top: px(top / 2 - W * 0.004), width: px(W * 0.008), height: px(W * 0.008), borderRadius: '50%', background: rim}),
    ]));
    parts.push(box('base', {left: px(cx - baseW / 2), top: px(lid.y + lidH), width: px(baseW), height: px(baseH), borderRadius: `0px 0px ${px(baseH * 0.9)} ${px(baseH * 0.9)}`,
      background: flat ? baseTop : `linear-gradient(180deg, ${baseTop} 0%, ${baseTop} 45%, ${baseLip} 100%)`,
      boxShadow: flat ? `inset 0 ${px(-baseH * 0.35)} 0 ${baseLip}` : softShadow}, [
      box('notch', {left: px(baseW / 2 - W * 0.075), top: '0px', width: px(W * 0.15), height: px(baseH * 0.42), background: mixColor(deep, b.surface, 0.5),
        borderRadius: `0px 0px ${px(baseH * 0.4)} ${px(baseH * 0.4)}`}),
    ]));
  } else if (kind === 'phone') {
    const screenAspect = phoneAspect;
    const sh0 = env.h * 0.76;
    const W = (w ?? (sh0 * screenAspect) * 1.09) * drift;
    const sw = W / 1.09;
    const sh = sw / screenAspect;
    const bez = (W - sw) / 2;
    const body: Rect = {x: cx - W / 2, y: cy - (sh + 2 * bez) / 2, w: W, h: sh + 2 * bez};
    screenRect = {x: body.x + bez, y: body.y + bez, w: sw, h: sh};
    const bodyR = W * 0.14;
    screenR = bodyR - bez;
    place = fitIn(canvas.w, canvas.h, screenRect);
    const btn = (key: string, left: number, top: number, h: number): Node => box(key, {left: px(left), top: px(top), width: px(bez * 0.55), height: px(h),
      background: rim, borderRadius: px(bez * 0.2)});
    parts.push(btn('vol1', body.x - bez * 0.45, body.y + body.h * 0.2, body.h * 0.07), btn('vol2', body.x - bez * 0.45, body.y + body.h * 0.29, body.h * 0.07),
      btn('power', body.x + body.w - bez * 0.1, body.y + body.h * 0.25, body.h * 0.11));
    parts.push(box('body', {left: px(body.x), top: px(body.y), width: px(body.w), height: px(body.h), background: bezel, borderRadius: px(bodyR),
      boxShadow: [`inset 0 0 0 ${px(rimW)} ${rim}`, flat ? undefined : softShadow].filter(Boolean).join(', ')}));
  } else {
    // A frameless screen card in the frame's shape, showing the region.
    const W = (w ?? env.w * (aspect < 0.95 ? 0.8 : 0.66)) * drift;
    screenRect = {x: cx - W / 2, y: cy - W / aspect / 2, w: W, h: W / aspect};
    screenR = Math.max(b.radius * 2, W * 0.04);
    place = fitIn(canvas.w, canvas.h, screenRect);
    const edge = Math.max(2, W * 0.003);
    parts.push(box('edge', {left: px(screenRect.x - edge), top: px(screenRect.y - edge), width: px(screenRect.w + 2 * edge), height: px(screenRect.h + 2 * edge),
      borderRadius: px(screenR + edge), background: lineColour(b), boxShadow: softShadow}));
  }
  const r = screenR * (1 - kb);
  const screenKids: Node[] = [
    box('fit', {left: px(place.rect.x - screenRect.x), top: px(place.rect.y - screenRect.y), width: px(canvas.w), height: px(canvas.h), transformOrigin: '0px 0px',
      transform: `scale(${place.s.toFixed(5)})`}, [content]),
  ];
  if (kind === 'phone') {
    const island = 1 - ease.standard(progress(kb, 0, 0.5));
    if (island > 0) screenKids.push(box('island', {left: px(screenRect.w * 0.35), top: px(screenRect.w * 0.035), width: px(screenRect.w * 0.3), height: px(screenRect.w * 0.085),
      borderRadius: px(screenRect.w * 0.05), background: bezel, opacity: Math.round(island * 1000) / 1000}));
  }
  parts.push(box('screen', {left: px(screenRect.x), top: px(screenRect.y), width: px(screenRect.w), height: px(screenRect.h), overflow: 'hidden', borderRadius: px(r),
    background: screenGround}, screenKids));
  // The camera: scale toward the region in log space, its centre travelling to the frame's centre; at the end the region
  // (frame-shaped) fills the frame exactly.
  const target: Rect = {x: place.rect.x + region.x * place.s, y: place.rect.y + region.y * place.s, w: region.w * place.s, h: region.h * place.s};
  const sEnd = env.w / target.w;
  const S = Math.pow(sEnd, kb);
  const wgt = Math.abs(sEnd - 1) < 1e-6 ? kb : (S - 1) / (sEnd - 1);
  const fx = lerp(env.w / 2, target.x + target.w / 2, wgt);
  const fy = lerp(env.h / 2, target.y + target.h / 2, wgt);
  return layer('device', [
    box('cam', {left: '0px', top: '0px', width: px(env.w), height: px(env.h), transformOrigin: '0px 0px',
      transform: kb > 0 ? `translate(${px(env.w / 2 - fx * S)}, ${px(env.h / 2 - fy * S)}) scale(${S.toFixed(5)})` : undefined,
      opacity: Math.round(ease.emphasizedDecelerate(progress(t, start, enterDur * 0.4)) * 1000) / 1000}, parts),
  ], {overflow: 'hidden', background: bg});
}

// ------------------------------------------------------------------ demo scenes

/** A built stand-in product screen at 1920x1080 (sidebar, header button, three stat cards, a chart and a list) and the
 *  rects of its parts, for the camera demos. `selected` outlines one stat card. */
function demoDashboard(env: Env, t = 99, selected = -1): {node: Node; button: Rect; cards: Rect[]; rows: Rect[]} {
  const b = env.brand;
  const button: Rect = {x: 1500, y: 54, w: 360, h: 100};
  const cards: Rect[] = [0, 1, 2].map((i) => ({x: 440 + i * 483, y: 196, w: 453, h: 214}));
  const rows: Rect[] = [0, 1, 2, 3].map((i) => ({x: 1374, y: 560 + i * 104, w: 462, h: 90}));
  const nav = ['Overview', 'Reports', 'Team', 'Inbox'];
  const icons = ['home', 'chart', 'users', 'inbox'];
  const stats = [['Revenue', '$48.2k', '+12%'], ['Orders', '1,284', '+8%'], ['Growth', '18%', '+3%']];
  const region = [['North', '42%'], ['South', '31%'], ['East', '18%'], ['West', '9%']];
  const kids: Node[] = [
    box('side', {left: '0px', top: '0px', width: '380px', height: '1080px', background: b.surface, borderRight: `2px solid ${lineColour(b)}`, boxSizing: 'border-box'}, [
      box('mark', {left: '48px', top: '52px', width: '64px', height: '64px', borderRadius: panelRadius(b, 1.2), background: b.primary}),
      ...nav.map((n, i) => hstack(`n${i}`, [glyph('g', icons[i], i === 0 ? b.primary : b.muted, 40), words('t', b, n, 34, {body: true, weight: i === 0 ? 600 : 500,
        color: i === 0 ? b.primary : b.muted}, {marginLeft: '22px'})], {position: 'absolute', left: '28px', top: px(172 + i * 100), width: '324px', height: '80px',
        padding: '0 22px', boxSizing: 'border-box', borderRadius: panelRadius(b, 1.2), background: i === 0 ? softColour(b) : undefined})),
    ]),
    words('title', b, 'Overview', 64, {weight: 700}, {position: 'absolute', left: '440px', top: '66px'}),
    hstack('btn', [glyph('g', 'plus', onFill(b, b.primary), 40), words('t', b, 'New report', 36, {weight: 600, color: onFill(b, b.primary)}, {marginLeft: '14px'})],
      {position: 'absolute', left: px(button.x), top: px(button.y), width: px(button.w), height: px(button.h), justifyContent: 'center',
        background: b.primary, borderRadius: px(Math.min(50, b.radius * 2)), boxShadow: panelShadow(b)}),
    ...cards.map((r, i) => panel(`s${i}`, b, {left: px(r.x), top: px(r.y), width: px(r.w), height: px(r.h), padding: '34px 38px',
      border: selected === i ? `4px solid ${b.primary}` : `2px solid ${lineColour(b)}`}, [
      words('l', b, stats[i][0], 34, {body: true, weight: 500, color: b.muted}),
      hstack('v', [words('n', b, stats[i][1], 68, {weight: 700}), words('d', b, stats[i][2], 32, {weight: 600, color: successColour(b)}, {marginLeft: '20px'})],
        {marginTop: '24px', alignItems: 'baseline'}),
    ])),
    chartDraw({t, env, series: [{values: [18, 24, 21, 30, 34, 31, 42, 48]}], labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug'], title: 'Revenue by month',
      format: {prefix: '$', suffix: 'k'}, x: 440, y: 440, w: 880, h: 600, start: 0, dur: 0.01}),
    panel('list', b, {left: '1350px', top: '440px', width: '510px', height: '600px', padding: '34px 24px'}, [
      words('t', b, 'Top regions', 40, {weight: 600}, {marginLeft: '14px'}),
    ]),
    ...rows.map((r, i) => hstack(`r${i}`, [words('n', b, region[i][0], 36, {body: true, weight: 500}, {flex: 1}),
      box('bar', {position: 'relative', width: px(180 * parseFloat(region[i][1]) / 42), height: '16px', borderRadius: '8px', background: i === 0 ? b.primary : soft2Colour(b), marginRight: '24px'}),
      words('v', b, region[i][1], 36, {weight: 600})], {position: 'absolute', left: px(r.x), top: px(r.y), width: px(r.w), height: px(r.h), padding: '0 18px', boxSizing: 'border-box',
      borderRadius: panelRadius(b, 1), background: selected === 10 + i ? softColour(b) : undefined})),
  ];
  return {node: layer('dash', kids, {background: b.background}), button, cards, rows};
}

const DEMO_SERIES: ChartSeries[] = [{values: [12, 18, 15, 24, 29, 26, 38, 44], label: 'This year'}, {values: [10, 13, 14, 16, 19, 21, 22, 25], label: 'Last year'}];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug'];

function demoBackdrop(env: Env, kids: Node[]): Node {
  return layer('demo', kids, {background: env.brand.background, overflow: 'hidden'});
}

// ------------------------------------------------------------------ catalogue

export const uiEffects: EffectSpec[] = [
  {id: 'chat-stream', n: 39, name: 'Chat typing and streaming', group: 'ui',
    what: 'A chat window: the question is typed into the input with a caret, sent with a button dip, lands as a bubble, three dots think, then the answer streams in word by word.',
    call: 'chatStream({t, env, question, answer, history?: [{from, text}], title?, placeholder?, start?: 0.3, cps?: 24, wps?: 7, x?, y?, w?, h?})',
    flat: 'Same: solid bubbles and a solid caret; no glows. Bubbles and the window settle in without a bounce.', seconds: 6,
    demo: (t, env) => demoBackdrop(env, [chatStream({t, env, title: 'Assistant', question: 'Which region grew fastest last month?',
      answer: 'North grew fastest: revenue rose 18% on more repeat orders, while South held steady.', start: 0.4})])},
  {id: 'thinking-steps', n: 40, name: 'Thinking states', group: 'ui',
    what: 'Status lines appear one after another (settle spring, no bounce); the working line shimmers beside a spinner and turns into a check as the next begins.',
    call: 'thinkingSteps({t, env, steps: string[], start?: 0.2, each?: 0.9, title?, x?, y?, w?})',
    flat: 'The shimmer is a hard-edged band of the primary colour sweeping through the letters (clip, no gradient).', seconds: 4.4,
    demo: (t, env) => demoBackdrop(env, [thinkingSteps({t, env, title: 'Working on it', steps: ['Reading the question', 'Gathering information', 'Comparing results', 'Writing the answer']})])},
  {id: 'cards-build', n: 41, name: 'Cards build in with stagger', group: 'ui',
    what: 'List items or cards build in one after another with a small stagger (40 ms stretched, from the motion tokens): they rise and fade in on the settle spring, almost no overshoot, in a list or a grid.',
    call: 'cardsBuild({t, env, items: [{title, detail?, value?, icon?}], start?: 0.2, span?: seconds over which to spread them (default: staggerStep() apart), columns?: 1, x?, y?, w?, cardH?: 150, gap?: 24})',
    flat: 'Same: solid cards; shadows only where the brand allows.', seconds: 2.4,
    demo: (t, env) => demoBackdrop(env, [cardsBuild({t, env, items: [
      {title: 'North', detail: '12 new leads', value: '+18%', icon: 'chart'}, {title: 'South', detail: '9 new leads', value: '+11%', icon: 'users'},
      {title: 'East', detail: '7 new leads', value: '+6%', icon: 'mail'}, {title: 'West', detail: '4 new leads', value: '+2%', icon: 'calendar'}]})])},
  {id: 'list-collapse', n: 42, name: 'List collapses into an action', group: 'ui',
    what: 'A list of items folds into one button showing the action; the cursor presses it and it turns into a check with the done label.',
    call: 'listCollapse({t, env, items: string[], action, done, start?: 0.2, collapseAt?, pressAt?, cursor?: true, x?, y?, w?})',
    flat: 'Same: solid fills, a hard ripple ring.', seconds: 4.4,
    demo: (t, env) => demoBackdrop(env, [listCollapse({t, env, items: ['Follow up with North', 'Send pricing to South', 'Book a review with East'],
      action: 'Create 3 tasks', done: '3 tasks created'})])},
  {id: 'button-press', n: 43, name: 'Button press and state change', group: 'ui',
    what: 'The cursor glides in (standard easing) and presses a button (scale dip, ripple inside); the button turns to the success colour and widens on the settle spring as its label changes to a check and the new state.',
    call: 'buttonPress({t, env, label, doneLabel, at?: 1.0, x?, y?, size?: 44, cursor?: true, from?: {x, y}, doneColour?})',
    flat: 'The ripple is a solid tint circle; no glow.', seconds: 2.8,
    demo: (t, env) => {
      const b = env.brand;
      return demoBackdrop(env, [
        panel('card', b, {left: px(env.w / 2 - 520), top: px(env.h / 2 - 260), width: '1040px', height: '520px', padding: '60px 64px', display: 'flex', flexDirection: 'column'}, [
          words('t', b, 'Weekly summary', 56, {weight: 700}),
          words('d', b, 'Ready to send to the team', 36, {body: true, weight: 500, color: b.muted}, {marginTop: '18px'}),
        ]),
        buttonPress({t, env, label: 'Send', doneLabel: 'Sent', at: 1.1, x: env.w / 2, y: env.h / 2 + 110}),
      ]);
    }},
  {id: 'gauge-count', n: 44, name: 'Gauge and number count-up', group: 'ui',
    what: 'A dial sweeps round while the number in its middle counts up (emphasized decelerate: fast, then a long settle); plain count-up figures (prefix, suffix, decimals, separators) for stat rows.',
    call: 'gauge({t, env, value, max?: 100, start?, dur?: 1.6, format?: {prefix, suffix, decimals, separator, point}, label?, x?, y?, size?: 560}); countUp({t, env, value, key?, from?, start?, dur?, format?, size?, label?, x?, y?, align?})',
    flat: 'The arc is solid primary with a hard head dot (no gradient, no halo).', seconds: 2.6,
    demo: (t, env) => demoBackdrop(env, [
      gauge({t, env, value: 87, label: 'Quality score', x: env.w * 0.33, y: env.h * 0.5, size: 600}),
      countUp({key: 'calls', t, env, value: 1284, label: 'Calls reviewed', x: env.w * 0.6, y: env.h * 0.36, align: 'left', start: 0.35}),
      countUp({key: 'revenue', t, env, value: 48.2, format: {prefix: '$', suffix: 'k', decimals: 1}, label: 'Revenue', x: env.w * 0.6, y: env.h * 0.64, align: 'left', start: 0.5, colour: env.brand.primary}),
    ])},
  {id: 'chart-draw', n: 45, name: 'Charts drawing on', group: 'ui',
    what: 'A chart panel whose lines draw left to right on the standard easing, the main series as a filled area with a dot and a value tag riding its head.',
    call: "chartDraw({t, env, series: [{values, label?, colour?}], labels?, kind?: 'area'|'line', start?, dur?: 1.8, title?, format?, x?, y?, w?, h?, min?, max?})",
    flat: 'The area is a solid tint (no fade), the head dot has no halo.', seconds: 2.8,
    demo: (t, env) => demoBackdrop(env, [chartDraw({t, env, series: DEMO_SERIES, labels: MONTHS, title: 'Revenue by month', format: {prefix: '$', suffix: 'k'}})])},
  {id: 'macro-zoom', n: 46, name: 'Macro zoom on one control', group: 'ui',
    what: 'The camera pushes into one control of a screen on the emphasized path until it fills the frame, and a focus ring settles around it without a bounce.',
    call: 'macroZoom({t, env, scene: Node, rect: {x, y, w, h}, start?: 0.3, dur?: 1.4, fill?: 0.62, ring?: true})',
    flat: 'Same: a solid ring.', seconds: 2.8,
    demo: (t, env) => {
      const d = demoDashboard(demoEnv(env));
      return fitDemo(env, macroZoom({t, env: demoEnv(env), scene: d.node, rect: d.button}));
    }},
  {id: 'zoom-pull-back', n: 47, name: 'Zoom in, then pull back', group: 'ui',
    what: 'Starts close on a detail, drifting in, then pulls back on the standard easing to reveal the whole screen.',
    call: 'zoomPullBack({t, env, scene: Node, rect: {x, y, w, h}, start?: 0, hold?: 0.9, dur?: 1.3, fill?: 0.7})',
    flat: 'Same (a camera move only).', seconds: 2.8,
    demo: (t, env) => {
      const d = demoDashboard(demoEnv(env));
      return fitDemo(env, zoomPullBack({t, env: demoEnv(env), scene: d.node, rect: d.cards[0]}));
    }},
  {id: 'panel-tilt', n: 48, name: 'Panel tilted in 3D', group: 'ui',
    what: 'A UI panel turns in perspective from a steep tilt toward the viewer while the camera dollies in, then keeps drifting.',
    call: 'panelTilt({t, env, panel: Node, w, h, start?: 0, dur?: 2.2, from?: {rx, ry, r}, to?: {rx, ry, r}, dolly?: 380, x?, y?})',
    flat: 'No floor reflection; the panel is solid.', seconds: 3,
    demo: (t, env) => demoBackdrop(env, [panelTilt({t, env, w: 1240, h: 720,
      panel: chartDraw({t, env, series: DEMO_SERIES, labels: MONTHS, title: 'Revenue by month', format: {prefix: '$', suffix: 'k'}, x: 0, y: 0, w: 1240, h: 720, start: 0.5})})])},
  {id: 'camera-follow', n: 49, name: 'Camera follows the cursor', group: 'ui',
    what: 'The cursor glides across a screen and clicks a card while the camera pushes in and follows it (standard easing); the card changes state.',
    call: 'cameraFollow({t, env, scene: Node | (t) => Node, path: [{t, x, y, click?}], zoom?: 1.7, lag?: 0.3})',
    flat: 'Same: a hard ripple ring.', seconds: 3.6,
    demo: (t, env) => {
      const e = demoEnv(env);
      const d = demoDashboard(e);
      const c = d.cards[1];
      const r = d.rows[1];
      const path: CursorKey[] = [{t: 0.3, x: 1500, y: 960}, {t: 1.4, x: c.x + c.w * 0.5, y: c.y + c.h * 0.55, click: true}, {t: 2.6, x: r.x + r.w * 0.3, y: r.y + r.h * 0.5, click: true}, {t: 3.4, x: r.x + r.w * 0.45, y: r.y + r.h * 1.1}];
      return fitDemo(env, cameraFollow({t, env: e, path, zoom: 1.65, scene: (tt) => demoDashboard(e, 99, tt >= 2.6 ? 11 : tt >= 1.4 ? 1 : -1).node}));
    }},
  {id: 'custom-pointer', n: 50, name: 'Custom pointer', group: 'ui',
    what: 'A brand-coloured rounded-triangle pointer with a name tag glides to targets along curves, leaning into its motion, and presses each one.',
    call: 'pointer({t, env, path: [{t, x, y, click?}], label?, size?: 64, colour?})',
    flat: 'Same: a solid pointer and a hard ring.', seconds: 3.6,
    demo: (t, env) => {
      const b = env.brand;
      const opts = ['Draft', 'Review', 'Publish'];
      const xs = [env.w * 0.25, env.w * 0.5, env.w * 0.75];
      const path: CursorKey[] = [{t: 0.2, x: env.w * 0.15, y: env.h * 0.85}, {t: 0.9, x: xs[0] + 40, y: env.h * 0.5 + 20, click: true},
        {t: 1.9, x: xs[1] + 40, y: env.h * 0.5 + 20, click: true}, {t: 2.9, x: xs[2] + 40, y: env.h * 0.5 + 20, click: true}];
      const hit = path.filter((p) => p.click && t >= p.t).length;
      return demoBackdrop(env, [
        ...opts.map((o, i) => panel(`o${i}`, b, {left: px(xs[i] - 230), top: px(env.h / 2 - 110), width: '460px', height: '220px', display: 'flex', alignItems: 'center',
          justifyContent: 'center', background: i < hit ? softColour(b) : b.surface, border: `${i < hit ? 4 : 2}px solid ${i < hit ? b.primary : lineColour(b)}`},
        [words('t', b, o, 44, {weight: 600, color: i < hit ? b.primary : b.ink})])),
        pointer({t, env, path, label: 'Ana'}),
      ]);
    }},
  {id: 'connector-lines', n: 51, name: 'Connector lines drawing', group: 'ui',
    what: 'Workflow nodes or name tags pop in, then curved lines draw between them one after another, a pulse travelling each finished line.',
    call: 'connectors({t, env, nodes: [{id, x, y, label, icon?, initials?}], links: [{from, to}], start?, nodeSpan?: 0.6, linkDur?: 0.55, linkGap?: 0.25, vertical?})',
    flat: 'Same: solid lines and a hard pulse dot.', seconds: 3.6,
    demo: (t, env) => {
      const W = env.w;
      const H = env.h;
      return demoBackdrop(env, [connectors({t, env, nodes: [
        {id: 'a', x: W * 0.16, y: H * 0.5, label: 'New lead', icon: 'inbox'},
        {id: 'b', x: W * 0.43, y: H * 0.5, label: 'Qualify', icon: 'search'},
        {id: 'c', x: W * 0.72, y: H * 0.26, label: 'Book a call', icon: 'calendar'},
        {id: 'd', x: W * 0.72, y: H * 0.74, label: 'Send email', icon: 'mail'},
        {id: 'e', x: W * 0.43, y: H * 0.18, label: 'Ana', initials: 'AN'},
      ], links: [{from: 'a', to: 'b'}, {from: 'b', to: 'c'}, {from: 'b', to: 'd'}, {from: 'e', to: 'b'}]})]);
    }},
  {id: 'avatar-network', n: 52, name: 'Avatar network', group: 'ui',
    what: 'People (photos cropped round, or initials) pop in and drift around a central logo on a dot grid, joined to it by dashed lines.',
    call: 'avatarNetwork({t, env, people: [{src?, initials?, crop?: {x, y, zoom}, online?}], logo?, start?, span?, seed?})',
    flat: 'Hard concentric rings (one dashed) turn slowly instead of soft pulsing rings.', footage: true, seconds: 3.6,
    demo: (t, env) => {
      const srcs = [env.footage, env.footage2];
      const people: Person[] = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => (i % 3 === 2 || !srcs[i % 2]
        ? {initials: ['AN', 'BK', 'CJ', 'DM', 'EL', 'FR', 'GS', 'HT'][i], online: i % 2 === 0}
        : {src: srcs[i % 2], online: i % 4 === 1}));
      return avatarNetwork({t, env, people, logo: env.logo});
    }},
  {id: 'floating-icons', n: 53, name: 'Floating app icons', group: 'ui',
    what: 'Generic tool icons fly in from depth and tumble into a floating cluster in 3D, each bobbing and turning on its own.',
    call: 'floatingIcons({t, env, icons: GlyphName[], start?, x?, y?, spread?, seed?})  // glyphs: chat, mail, calendar, chart, doc, video, bell, folder, check, users, search, star, link, lock, phone, grid, sparkle, mic, home, inbox',
    flat: 'Solid tiles with a hard extruded edge behind each (no sheen, no soft shadow).', seconds: 3.4,
    demo: (t, env) => demoBackdrop(env, [floatingIcons({t, env, icons: ['chat', 'mail', 'calendar', 'chart', 'doc', 'video', 'bell', 'folder', 'users', 'search', 'link']})])},
  {id: 'video-call-tile', n: 54, name: 'Video-call tile in the UI', group: 'ui',
    what: 'A product screen with a live video tile (name tag, moving audio bars, live badge, running timer) while notes are typed in and ticked beside it.',
    call: "videoCallTile({t, env, src?: env.footage, name, title?, notes: string[], notesTitle?: 'Notes', start?, each?: 1.0, clockStart?, x?, y?, w?, h?})",
    flat: 'The live dot blinks instead of glowing; the name tag is a solid panel.', footage: true, seconds: 4.4,
    demo: (t, env) => demoBackdrop(env, [videoCallTile({t, env, name: 'Ana', title: 'Weekly check-in',
      notes: ['Wants a monthly report', 'Asked about pricing for teams', 'Follow up on Friday']})])},
  {id: 'ui-room', n: 55, name: 'UI floating in a 3D scene', group: 'ui',
    what: 'Product windows hover on a curved ribbon in a 3D room, rising into place and bobbing, while the camera slowly pans.',
    call: 'uiRoom({t, env, windows: (imagePath | Node)[], start?, ww?: 900, wh?: 580, step?: 34, radius?: 1900, pan?: 9, wrap?: false})',
    flat: 'A hard-lined floor grid on the dark ground; no light pool or fading mask.', seconds: 4,
    demo: (t, env) => {
      const ww = 900;
      const wh = 580;
      const chart = chartDraw({t: t + 2, env, series: DEMO_SERIES, labels: MONTHS, title: 'Revenue by month', format: {prefix: '$', suffix: 'k'}, x: 0, y: 0, w: ww, h: wh - 48,
        panelStyle: {border: 'none', borderRadius: '0px', boxShadow: undefined}});
      const list = cardsBuild({t: 9, env, items: [{title: 'North', value: '+18%', icon: 'chart'}, {title: 'South', value: '+11%', icon: 'users'}, {title: 'East', value: '+6%', icon: 'mail'}],
        x: 30, y: 30, w: ww - 60, cardH: 140, gap: 20});
      const centre = env.screen || chartDraw({t: 9, env, series: DEMO_SERIES.slice(0, 1), labels: MONTHS, kind: 'line', x: 0, y: 0, w: ww, h: wh - 48});
      return uiRoom({t, env, windows: [list, centre, chart], ww, wh});
    }},
  {id: 'device-frame', n: 71, name: 'Device whose screen becomes the frame', group: 'ui',
    what: 'The classic product shot: a device rises into place showing the product screen, then the camera pushes in until the screen\'s content exactly fills the frame and the device leaves it, so the screen becomes the next shot. The device follows the frame: a laptop (16:10 screen) in landscape, a phone in portrait for a mobile layout, else a frameless rounded screen card (portrait and square). Rebuilt UI passed as a builder lays out natively at the screen\'s own size, so its text wraps and nothing is cut; a screenshot shows the whole `crop` region (the caller snaps it to whole elements) with a little ground around it, scaled to fit, never cut further. Never stretched; pixel-sharp.',
    call: 'deviceFrame({t, env, screen: ((size: {w, h}) => Node) | image path | Node, start?: 0, enterDur?: dur("long4"), becomeAt?: seconds, becomeDur?: dur("long4"), device?: "auto" | "laptop" | "phone" | "card", layout?: "desktop" | "mobile", crop?: {x, y, w, h} (shares of the screenshot: the region the shot is about, snapped to whole elements by the caller), cropPad?: image px of ground around the region (default 2% of its longer side), fill?: the ground colour around it, screenSize?: {w, h} (the screenshot\'s or Node\'s natural size), x?, y?, w?, ground?})  // a builder is called with the frame\'s size (laptop, card) or the phone screen\'s size',
    flat: 'Solid deep-tone bezel or phone body with a hard rim (the card: a hard line edge), a solid base and notch; no gloss, gradient or soft shadow (a soft shadow only where the brand allows card shadows). The screen\'s ground around contained content is a solid colour.',
    seconds: 3.4, demo: (t, env) => {
      const b = env.brand;
      if (env.w > env.h * 1.05) {
        const screen = env.screen || ((size: {w: number; h: number}) => fitDemo({...env, w: size.w, h: size.h}, demoDashboard(demoEnv(env)).node));
        return deviceFrame({t, env, screen, start: 0.1, becomeAt: 1.8});
      }
      // Portrait and square: rebuilt UI laid out at the card's own size, so the answer wraps inside it.
      const chat = (size: {w: number; h: number}) => layer('chat-screen', [chatStream({t: t + 2.6, env: {...env, w: size.w, h: size.h}, title: 'Assistant',
        question: 'Which region grew fastest last month?', answer: 'North grew fastest: revenue rose 18% on more repeat orders, while South held steady.',
        start: 0.2, x: size.w * 0.06, y: size.h * 0.05, w: size.w * 0.88, h: size.h * 0.9})], {background: b.background});
      return deviceFrame({t, env, screen: chat, start: 0.1, becomeAt: 1.8});
    }},
];
