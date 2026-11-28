/**
 * fx type animations (effects 21-38): words that type, swap, roll, scatter, gather, burst and wrap around 3D surfaces.
 * Every effect takes `{text (or words), t, env, ...}` plus optional `size`, `color`, `weight` and a placement
 * (`x`, `y`, `align`: the anchor point, default the frame's centre) and returns one Node tree for that moment. Lines are
 * laid out by the browser (flex rows of inline-block glyphs); sizes shrink to fit the frame by a per-character estimate.
 * See core.ts for the contract.
 */
import {
  type Brand, type EffectSpec, type Env, type Node, type Style,
  box, clamp, darkGround, ease, emphasis, hashString, image, isFlat, labelCase, layer, lerp, luminance, media, mixColor, noise, onFill,
  panelShadow, progress, px, rgba, rng, spring, stagger, tf, typeStyle,
} from './core';
import {dur, ms, settle} from './tokens';

// ------------------------------------------------------------------ shared helpers

/** Where a line sits: its anchor point and which side of the line the point is (default the frame's centre). */
export type TypePlace = {x?: number; y?: number; align?: 'left' | 'center' | 'right'};
/** Options every type effect takes. */
export type TypeBase = TypePlace & {t: number; env: Env; size?: number; color?: string; weight?: number; maxWidth?: number;
  /** The colour behind the text (default the brand background): accent text is darkened or lightened to stay readable on it. */
  ground?: string};

const chars = (s: string) => Array.from(s);

/** `tf` for joining after other transforms: empty instead of 'none' (which would void the whole list). */
const tfj = (p: Parameters<typeof tf>[0]) => {
  const v = tf(p);
  return v === 'none' ? '' : v;
};

/** Advances (share of the font size) of a geometric sans display face at weight 700; other faces land within ~8%. */
const LOWER = [0.533, 0.596, 0.546, 0.595, 0.554, 0.393, 0.601, 0.57, 0.262, 0.291, 0.538, 0.246, 0.872, 0.568, 0.581, 0.601, 0.592, 0.379, 0.466, 0.402, 0.568, 0.556, 0.835, 0.536, 0.576, 0.477];
const UPPER = [0.714, 0.612, 0.725, 0.7, 0.589, 0.554, 0.743, 0.75, 0.289, 0.552, 0.666, 0.537, 0.857, 0.773, 0.787, 0.603, 0.789, 0.645, 0.607, 0.584, 0.704, 0.722, 0.985, 0.679, 0.647, 0.632];
const DIGIT = [0.648, 0.422, 0.579, 0.556, 0.633, 0.581, 0.58, 0.556, 0.612, 0.58];
const PUNCT: {[ch: string]: number} = {' ': 0.238, '.': 0.248, ',': 0.257, ':': 0.301, ';': 0.305, '!': 0.312, '?': 0.513, "'": 0.245, '-': 0.408, '(': 0.382, ')': 0.382, '\u00b7': 0.26, '|': 0.256};

/** Average advance of a character as a share of the font size (a little generous, so estimates rarely fall short). */
function advance(ch: string): number {
  const c = ch.charCodeAt(0);
  const base = c >= 97 && c <= 122 ? LOWER[c - 97] : c >= 65 && c <= 90 ? UPPER[c - 65] : c >= 48 && c <= 57 ? DIGIT[c - 48] : PUNCT[ch] ?? 0.6;
  return base * 1.03;
}

/** Estimated width in px of `s` at font size `size` (deterministic: no DOM measuring). */
export const textWidth = (s: string, size: number) => chars(s).reduce((sum, ch) => sum + advance(ch), 0) * size;

/** The largest size up to `size` at which `s` fits `maxWidth` (never under 32 px). */
export const fitSize = (s: string, size: number, maxWidth: number) => Math.max(32, Math.min(size, maxWidth / Math.max(0.01, textWidth(s, 1))));

function placeX(env: Env, o: TypePlace): number {
  const align = o.align || 'center';
  return o.x ?? (align === 'left' ? env.w * 0.1 : align === 'right' ? env.w * 0.9 : env.w / 2);
}

/** Absolute placement of a line at its anchor (the element shrinks to its content). `extra` adds transforms. */
function anchor(env: Env, o: TypePlace, extra = ''): Style {
  const align = o.align || 'center';
  const tx = align === 'left' ? '0%' : align === 'right' ? '-100%' : '-50%';
  return {position: 'absolute', left: px(placeX(env, o)), top: px(o.y ?? env.h / 2), width: 'max-content',
    transform: `translate(${tx}, -50%)${extra ? ` ${extra}` : ''}`, transformOrigin: align === 'left' ? '0% 50%' : align === 'right' ? '100% 50%' : '50% 50%'};
}

/** The size for a line: the asked size, shrunk to fit the room at its anchor. */
function sizeFor(text: string, o: TypeBase, fallback: number): number {
  const align = o.align || 'center';
  const x = placeX(o.env, o);
  const room = align === 'center' ? Math.min(x, o.env.w - x) * 2 : align === 'left' ? o.env.w - x : x;
  return fitSize(text, o.size ?? fallback, o.maxWidth ?? Math.min(room - o.env.w * 0.06, o.env.w * 0.88));
}

/** One glyph (or word) laid out by the browser inline, free to transform. */
const glyph = (key: string, ch: string, style: Style = {}): Node => ({key, tag: 'span', text: ch, style: {position: 'relative', display: 'inline-block', whiteSpace: 'pre', ...style}});
/** A flex row on the text baseline (absolute unless the style says otherwise). */
const row = (key: string, children: Node[], style: Style = {}): Node => ({key, style: {display: 'flex', alignItems: 'baseline', whiteSpace: 'pre', ...style}, children});

/** A full-frame ground for demos (and effects that own the frame). */
function ground(key: string, env: Env, tone: 'light' | 'dark' | 'soft', children: Node[]): Node {
  const b = env.brand;
  const bg = tone === 'dark' ? darkGround(b) : tone === 'soft' ? (b.soft || mixColor(b.primary, b.background, 0.92)) : b.background;
  return layer(key, children, {background: bg, overflow: 'hidden'});
}

/** The readable ink on a demo ground. */
const inkOn = (b: Brand, tone: 'light' | 'dark' | 'soft') => (tone === 'dark' ? b.surface : b.ink);

/** A text fill: a brand gradient (primary into accent) when the brand allows gradients, else the solid colour. */
function fillStyle(brand: Brand, color: string, gradient: boolean, angle = 100, shift = 0, end = brand.accent || brand.primary): Style {
  if (!gradient || isFlat(brand)) return {color};
  return {backgroundImage: `linear-gradient(${angle}deg, ${brand.primary} ${-20 + shift * 40}%, ${end} ${60 + shift * 40}%, ${brand.primary} ${140 + shift * 40}%)`,
    WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent', WebkitTextFillColor: 'transparent'};
}

/** An outline-only text style (hard-edged on any brand). */
const outline = (color: string, size: number, alpha = 1): Style => ({color: 'transparent', WebkitTextFillColor: 'transparent',
  WebkitTextStroke: `${Math.max(1.5, size / 48).toFixed(1)}px ${rgba(color, alpha)}`});

/** WCAG contrast ratio of two colours. */
const contrast = (a: string, c: string) => {
  const [hi, lo] = [luminance(a), luminance(c)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/** `color` when it stands out from `ground` (3:1), else the fallback. */
const visibleOn = (color: string, ground: string, fallback: string) => (contrast(color, ground) >= 3 ? color : fallback);

/** `color` moved toward the brand's ink (or surface on dark grounds) until it reads on `ground` at 3:1 or better. */
function readable(b: Brand, color: string, ground: string): string {
  const toward = luminance(ground) > 0.3 ? b.ink : b.surface;
  let c = color;
  for (let i = 1; i <= 10 && contrast(c, ground) < 3; i++) c = mixColor(color, toward, i * 0.1);
  return c;
}

/** The emphasis colour as readable text on the effect's ground. */
const accentText = (o: {env: Env; ground?: string}, brandMoment = false) => readable(o.env.brand, emphasis(o.env.brand, brandMoment), o.ground ?? o.env.brand.background);

/** A selection or band colour: the primary blended into the ground (solid, no transparency). */
const tint = (b: Brand, amount = 0.78) => mixColor(b.primary, b.background, amount);

// ------------------------------------------------------------------ 21. Typing with a caret

/**
 * The second each character of `text` appears when typed (uneven keystrokes, pauses after punctuation, hesitation
 * between words; seeded). Use it to place keystroke sounds: `typingTimes(text, {start, cps, seed})[i]`.
 */
export function typingTimes(text: string, {start = 0, cps = 15, seed = 21}: {start?: number; cps?: number; seed?: number} = {}): number[] {
  const cs = chars(text);
  const r = rng(seed * 31 + hashString(text));
  const out: number[] = [];
  let at = start;
  cs.forEach((ch, i) => {
    if (i > 0) {
      const prev = cs[i - 1];
      let gap = (1 / cps) * (0.55 + r() * 0.9);
      if (/[.,;:!?]/.test(prev)) gap += 0.2 + r() * 0.2;
      else if (prev === ' ' && r() < 0.3) gap += 0.05 + r() * 0.12;
      at += gap;
    }
    out.push(at);
  });
  return out;
}

/** A caret bar that sits on the baseline without taking room (solid while typing, then blinking). */
function caretNode(key: string, t: number, lastKey: number, color: string, size: number, visible = true, hold = Infinity): Node {
  const since = t - lastKey;
  const gone = Number.isFinite(hold) ? 1 - ease.emphasizedAccelerate(progress(since, hold, dur('short4'))) : 1;
  const phase = Math.max(0, since - 0.45) % 1;
  const on = since < 0.45 ? 1 : phase < 0.5 ? 1 - progress(phase, 0.42, 0.08) : progress(phase, 0.92, 0.08);
  return {key, tag: 'span', style: {position: 'relative', display: 'inline-block', width: '0px', height: '0px'}, children: [
    box('bar', {left: px(size * 0.035), bottom: px(-size * 0.17), width: px(Math.max(3, size * 0.06)), height: px(size * 1.02),
      background: color, borderRadius: px(Math.max(1, size * 0.02)), opacity: visible ? on * gone : 0}),
  ]};
}

/** A typed glyph's entrance (a short rise and fade, so keystrokes read as crisp, never a linear fade). */
function typedStyle(t: number, at: number, size: number): Style {
  if (t < at) return {opacity: 0};
  const k = ease.emphasizedDecelerate(progress(t, at, 0.09));
  return {opacity: k, transform: k < 1 ? tf({y: (1 - k) * size * 0.08}) : undefined};
}

/** Letters appear one by one behind a blinking caret, with uneven keystroke timing and pauses after punctuation. The
 *  line keeps its final layout from the start (nothing shifts as it types). `cps` = characters per second. */
export function typeCaret(o: TypeBase & {text: string; start?: number; cps?: number; seed?: number; caret?: boolean; caretColor?: string; caretHold?: number; body?: boolean}): Node {
  const {text: value, t, env, start = 0, cps = 15, seed = 21, caret = true, caretHold = Infinity} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 110);
  const times = typingTimes(value, {start, cps, seed});
  const typed = times.filter((at) => at <= t).length;
  const last = typed ? times[typed - 1] : start;
  const kids: Node[] = [];
  chars(value).forEach((ch, i) => {
    if (caret && i === typed) kids.push(caretNode('caret', t, last, o.caretColor ?? b.primary, size, true, typed >= times.length ? caretHold : Infinity));
    kids.push(glyph(`g${i}`, ch, typedStyle(t, times[i], size)));
  });
  if (caret && typed >= times.length) kids.push(caretNode('caret', t, last, o.caretColor ?? b.primary, size, true, caretHold));
  return row('type-caret', kids, {...typeStyle(b, size, {weight: o.weight ?? 650, color: o.color ?? b.ink, body: o.body}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 22. Delete and retype

/** A word is backspaced and replaced, like a live edit: `from` is deleted from its end (key-repeat speed) and `to` typed
 *  in its place; `prefix` / `suffix` stay. `mode: 'select'` selects the word and types over it instead. The final line
 *  is centred on its anchor; the replacement takes the emphasis colour unless `highlight` is false. */
export function retype(o: TypeBase & {from: string; to: string; prefix?: string; suffix?: string; start?: number; cps?: number; seed?: number;
  mode?: 'backspace' | 'select'; highlight?: boolean; caretHold?: number}): Node {
  const {from, to, prefix = '', suffix = '', t, env, start = 0.6, cps = 13, seed = 22, mode = 'backspace', highlight = true, caretHold = 0.9} = o;
  const b = env.brand;
  const size = sizeFor(prefix + (from.length > to.length ? from : to) + suffix, o, 110);
  const r = rng(seed);
  const fromCs = chars(from);
  const del: number[] = [];
  let at = start;
  let typeStart: number;
  if (mode === 'backspace') {
    fromCs.forEach((_, j) => {
      del.push(at);
      at += j === 0 ? 0.16 : 0.045 + r() * 0.025;
    });
    typeStart = at + 0.14;
  } else typeStart = start + 0.55;
  const times = typingTimes(to, {start: typeStart, cps, seed});
  const typed = times.filter((x) => x <= t).length;
  const kept = mode === 'backspace' ? fromCs.length - del.filter((x) => x <= t).length : t < typeStart ? fromCs.length : 0;
  const last = typed ? times[typed - 1] : mode === 'backspace' ? (del.filter((x) => x <= t).pop() ?? 0) : start;
  const ink = o.color ?? b.ink;
  const word = highlight ? accentText(o) : ink;
  const kids: Node[] = chars(prefix).map((ch, i) => glyph(`p${i}`, ch));
  const fromGlyphs = fromCs.slice(0, kept).map((ch, i) => glyph(`f${i}`, ch));
  const selK = mode === 'select' ? ease.outCubic(progress(t, start, 0.28)) : 0;
  if (mode === 'select' && kept && selK > 0) {
    kids.push({key: 'sel', tag: 'span', style: {position: 'relative', display: 'inline-flex', alignItems: 'baseline'}, children: [
      box('band', {right: '0px', top: px(size * 0.02), height: px(size * 1.08), width: `${(selK * 100).toFixed(1)}%`, background: tint(b, 0.72), borderRadius: px(size * 0.06)}),
      ...fromGlyphs,
    ]});
  } else kids.push(...fromGlyphs);
  chars(to).slice(0, typed).forEach((ch, i) => kids.push(glyph(`t${i}`, ch, {...typedStyle(t, times[i], size), color: word})));
  kids.push(caretNode('caret', t, last, b.primary, size, !(mode === 'select' && selK > 0 && t < typeStart), typed >= times.length ? caretHold : Infinity));
  chars(suffix).forEach((ch, i) => kids.push(glyph(`s${i}`, ch)));
  const ghost = glyph('ghost', prefix + to + suffix, {visibility: 'hidden', gridArea: '1 / 1'});
  const line = row('line', kids, {position: 'relative', gridArea: '1 / 1', justifySelf: 'start'});
  return {key: 'retype', style: {display: 'grid', alignItems: 'baseline', ...typeStyle(b, size, {weight: o.weight ?? 650, color: ink}), ...anchor(env, o)}, children: [ghost, line]};
}

// ------------------------------------------------------------------ 23. One-word swap

/** One word of the line cycles every `interval` seconds (0.3-0.5) through `words` while the rest stays; each new word
 *  rolls up into a clipped slot whose width eases to the word, so the line re-centres smoothly. Ends on the last word
 *  (or keeps cycling with `loop`). `position: 'end'` puts the swapping word after `rest`. */
export function wordSwap(o: TypeBase & {words: string[]; rest?: string; start?: number; interval?: number; position?: 'start' | 'end'; loop?: boolean; wordColor?: string}): Node {
  const {words, rest = '', t, env, start = 0, interval = 0.42, position = 'start', loop = false} = o;
  const b = env.brand;
  const longest = words.reduce((a, w) => (textWidth(w, 1) > textWidth(a, 1) ? w : a), '');
  const size = sizeFor(position === 'start' ? `${longest} ${rest}` : `${rest} ${longest}`, o, 120);
  const n = Math.max(1, words.length);
  const dur = Math.min(0.32, interval * 0.8);
  const raw = Math.floor((t - start) / interval);
  const step = t < start ? -1 : loop ? raw : Math.min(n - 1, raw);
  const at = start + Math.max(0, step) * interval;
  const k = ease.outExpo(progress(t, at, dur));
  const kw = ease.inOutCubic(progress(t, at, dur));
  const cur = words[((step % n) + n) % n] ?? '';
  const prev = step > 0 ? words[(((step - 1) % n) + n) % n] : '';
  const lift = size * 1.08;
  const width = lerp(step > 0 ? textWidth(prev, size) : textWidth(cur, size), textWidth(cur, size), kw);
  const colour = o.wordColor ?? accentText(o);
  const side: Style = position === 'start' ? {right: '0px'} : {left: '0px'};
  const slotKids: Node[] = [glyph('base', 'H', {width: '0px', visibility: 'hidden'})];
  if (step > 0 && k < 1) slotKids.push(glyph(`w${step - 1}`, prev, {position: 'absolute', top: '0px', ...side, transform: tf({y: -k * lift}), color: colour}));
  if (step >= 0) slotKids.push(glyph(`w${step}`, cur, {position: 'absolute', top: '0px', ...side, transform: tf({y: (1 - k) * lift}), color: colour}));
  const slot: Node = {key: 'slot', style: {position: 'relative', display: 'inline-block', width: px(width), clipPath: `inset(-${px(size * 0.02)} -2000px -${px(size * 0.2)} -2000px)`}, children: slotKids};
  const enter = ease.outCubic(progress(t, start, 0.4));
  const restNode = glyph('rest', rest, {opacity: enter, transform: tf({y: (1 - enter) * size * 0.2})});
  const gap = glyph('gap', ' ');
  return row('word-swap', position === 'start' ? [slot, gap, restNode] : [restNode, gap, slot],
    {...typeStyle(b, size, {weight: o.weight ?? 700, color: o.color ?? b.ink}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 24. Vertical scrolling list

/** Items roll through a highlighted centre line, one step every `step` seconds; neighbours shrink and fade with distance.
 *  An optional `prefix` stays to the left ("Ask about" + the list). The band behind the centre item eases to its width. */
export function scrollList(o: TypeBase & {items: string[]; prefix?: string; start?: number; step?: number; move?: number; visible?: number; loop?: boolean;
  band?: boolean; activeColor?: string}): Node {
  const {items, prefix, t, env, start = 0, step = 0.62, move = 0.42, visible = 2, loop = true, band = true} = o;
  const b = env.brand;
  const n = Math.max(1, items.length);
  const longest = items.reduce((a, w) => (textWidth(w, 1) > textWidth(a, 1) ? w : a), '');
  const size = sizeFor(`${prefix ? `${prefix} ` : ''}${longest}`, o, 96);
  const moves = t < start + step ? 0 : Math.floor((t - start) / step);
  const k = moves ? ease.inOutCubic(progress(t, start + moves * step, move)) : 0;
  let pos = moves ? moves - 1 + k : 0;
  if (!loop) pos = Math.min(n - 1, pos);
  const rowH = size * 1.32;
  const ink = o.color ?? b.ink;
  const hi = o.activeColor ?? readable(b, emphasis(b), band ? tint(b, 0.86) : (o.ground ?? b.background));
  const colW = textWidth(longest, size);
  const kids: Node[] = [];
  const curI = Math.floor(pos);
  const frac = pos - curI;
  const wrap = (i: number) => ((i % n) + n) % n;
  if (band) {
    const bw = lerp(textWidth(items[wrap(curI)], size), textWidth(items[wrap(curI + 1)], size), frac) + size * 0.6;
    kids.push(box('band', {left: px(prefix ? -size * 0.3 : colW / 2 - bw / 2), top: '0px', width: px(bw), height: px(rowH), background: tint(b, 0.86), borderRadius: px(Math.min(rowH / 2, b.radius * 1.5))}));
  }
  for (let i = 0; i < n; i++) {
    let d = i - pos;
    if (loop) d = ((d + n / 2) % n + n) % n - n / 2;
    const a = Math.abs(d);
    if (a > visible + 0.7) continue;
    const near = clamp(1 - a);
    const sc = 1 - Math.min(a, 3) * 0.09;
    kids.push(glyph(`i${i}`, items[i], {position: 'absolute', left: prefix ? '0px' : '50%', top: px(d * rowH), height: px(rowH), lineHeight: px(rowH),
      opacity: clamp(1 - a * 0.36) * clamp(visible + 0.7 - a), transform: prefix ? tf({s: sc}) : `translateX(-50%) scale(${sc.toFixed(4)})`, transformOrigin: prefix ? '0% 50%' : '50% 50%',
      color: mixColor(ink, hi, near), fontWeight: a < 0.5 ? (o.weight ?? 700) : 600}));
  }
  const list: Node = {key: 'list', style: {position: 'relative', display: 'inline-block', width: px(colW), height: px(rowH)}, children: kids};
  const parts: Node[] = prefix ? [glyph('prefix', prefix + ' ', {lineHeight: px(rowH), marginRight: px(size * 0.22)}), list] : [list];
  return row('scroll-list', parts, {...typeStyle(b, size, {weight: o.weight ?? 700, color: ink}), alignItems: 'center', ...anchor(env, o)});
}

// ------------------------------------------------------------------ 25. Scrolling question wall

/** Lines of questions scroll up the frame as chat-like pills, each with a tiny round avatar (env.footage / footage2,
 *  cropped differently per row; initials when there is none) and inline dots (a typing indicator on some rows). Rows
 *  pop in at the bottom and fade near the edges; `speed` in px per second. Owns the full frame. */
export function questionWall(o: {lines: string[]; t: number; env: Env; speed?: number; size?: number; seed?: number; tone?: 'light' | 'dark' | 'soft'}): Node {
  const {lines, t, env, speed = 120, seed = 25, tone = 'soft'} = o;
  const b = env.brand;
  const size = Math.max(36, o.size ?? 50);
  const rowH = size * 2.5;
  const offset = t * speed;
  const first = Math.floor(offset / rowH) - 1;
  const count = Math.ceil(env.h / rowH) + 3;
  const pics = [env.footage, env.footage2].filter(Boolean) as string[];
  const kids: Node[] = [];
  const dark = tone === 'dark';
  for (let k = first; k < first + count; k++) {
    const r = rng(hashString(`wall:${seed}:${k}`));
    const line = lines[((k % lines.length) + lines.length) % lines.length];
    const y = env.h * 0.1 + k * rowH - offset;
    const mid = y + rowH / 2;
    const fromCentre = Math.abs(mid - env.h / 2) / (env.h / 2);
    const enter = clamp((env.h - mid) / (rowH * 1.4));
    const pop = ease.outBack(clamp(enter), 1.6);
    const opacity = clamp(1.25 - fromCentre * 0.95) * clamp(enter * 1.5);
    if (opacity <= 0.01) continue;
    const cx = env.w / 2 + (r() * 2 - 1) * env.w * 0.16;
    const avatar = pics.length
      ? image('av', pics[((k % pics.length) + pics.length) % pics.length], {position: 'relative', width: px(size * 1.6), height: px(size * 1.6), borderRadius: '50%',
          objectPosition: `${Math.round(30 + r() * 50)}% ${Math.round(25 + r() * 50)}%`, flexShrink: 0})
      : {key: 'av', style: {position: 'relative', width: px(size * 1.6), height: px(size * 1.6), borderRadius: '50%', background: tint(b, 0.7), flexShrink: 0}} as Node;
    const typing = r() < 0.34;
    const dots: Node[] = typing
      ? [0, 1, 2].map((i) => box(`d${i}`, {position: 'relative', width: px(size * 0.28), height: px(size * 0.28), borderRadius: '50%',
          background: dark ? b.surface : b.muted, opacity: 0.35 + 0.65 * clamp(0.5 + 0.5 * Math.sin(t * 7 - i * 0.9))}))
      : [box('d0', {position: 'relative', width: px(size * 0.3), height: px(size * 0.3), borderRadius: '50%', background: [b.primary, b.success || b.primary, b.accent || b.primary][Math.floor(r() * 3)]})];
    kids.push({key: `q${k}`, style: {position: 'absolute', left: px(cx), top: px(y + rowH * 0.12), height: px(rowH * 0.76), width: 'max-content',
      transform: `translateX(-50%) ${tfj({s: 0.86 + 0.14 * pop})}`, opacity,
      display: 'flex', alignItems: 'center', gap: px(size * 0.5), padding: `0px ${px(size * 0.9)} 0px ${px(size * 0.3)}`,
      background: dark ? mixColor(darkGround(b), b.surface, 0.1) : b.surface, border: `2px solid ${dark ? mixColor(darkGround(b), b.surface, 0.2) : (b.line || b.soft2 || b.muted)}`,
      borderRadius: px(rowH), boxShadow: panelShadow(b)}, children: [
      avatar,
      glyph('q', line, {...typeStyle(b, size, {weight: 550, color: dark ? b.surface : b.ink, body: true})}),
      {key: 'dots', style: {position: 'relative', display: 'flex', gap: px(size * 0.16), alignItems: 'center'}, children: dots},
    ]});
  }
  return ground('question-wall', env, tone, kids);
}

// ------------------------------------------------------------------ 26. Scattered words that gather

/** Words pop up one by one at scattered spots (sizes and tilts vary, drifting gently), then collect into one line on a
 *  spring. `accent` = index of a word shown in the emphasis colour. `gatherAt` = second the words start to collect. */
export function gatherWords(o: TypeBase & {words: string[]; start?: number; popSpan?: number; gatherAt?: number; seed?: number; accent?: number}): Node {
  const {words, t, env, start = 0, seed = 26} = o;
  const b = env.brand;
  const n = Math.max(1, words.length);
  const popSpan = o.popSpan ?? Math.min(1, 0.22 * n);
  const gatherAt = o.gatherAt ?? start + popSpan + 0.55;
  const size = sizeFor(words.join(' '), o, 120);
  const gapW = size * 0.28;
  const widths = words.map((w) => textWidth(w, size));
  const total = widths.reduce((s, w) => s + w, 0) + gapW * (n - 1);
  const r = rng(seed);
  const cx0 = placeX(env, o) - env.w / 2;
  let cum = -total / 2;
  const kids = words.map((word, i) => {
    const slot = cx0 + cum + widths[i] / 2;
    cum += widths[i] + gapW;
    const col = n === 1 ? 0 : -0.34 + (0.68 * i) / (n - 1);
    const sx = (col + (r() * 2 - 1) * 0.05) * env.w;
    const sy = ((i % 2 ? 1 : -1) * (0.16 + r() * 0.14) + (r() * 2 - 1) * 0.04) * env.h;
    const sc = 0.7 + r() * 0.55;
    const rot = (r() * 2 - 1) * 12;
    const popK = progress(t, start + stagger(i, n, popSpan), 0.45);
    const pop = popK <= 0 ? 0 : ease.outBack(popK, 1.7);
    const g = clamp(spring(t - gatherAt - i * 0.05, {frequency: 1.7, damping: 0.8}), 0, 1.08);
    const drift = (1 - clamp(g)) * size * 0.08;
    const dx = (sx - slot) * (1 - g) + noise(t * 0.8, seed + i) * drift;
    const dy = sy * (1 - g) + noise(t * 0.8 + 9, seed + i) * drift;
    const colour = i === o.accent ? accentText(o) : (o.color ?? b.ink);
    return glyph(`w${i}`, word, {color: colour, opacity: clamp(popK * 3), transform: tf({x: dx, y: dy, r: rot * (1 - g), s: lerp(sc, 1, clamp(g)) * pop}),
      marginRight: i < n - 1 ? px(gapW) : undefined});
  });
  return row('gather', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: o.color ?? b.ink}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 27. Blur-to-focus type

/** Huge blurred letters sharpen and shrink into the line, one after another (spread apart while large so they never
 *  smear together). On a flat brand there is no blur: each huge letter arrives as an outline and fills solid as it lands. */
export function blurFocus(o: TypeBase & {text: string; start?: number; span?: number; dur?: number; from?: number}): Node {
  const {text: value, t, env, start = 0, dur = 0.9, from = 3.4} = o;
  const b = env.brand;
  const flat = isFlat(b);
  const size = sizeFor(value, o, 150);
  const cs = chars(value);
  const n = cs.length;
  const span = o.span ?? Math.min(1.1, n * 0.07);
  const colour = o.color ?? b.ink;
  const kids = cs.map((ch, i) => {
    const at = start + stagger(i, n, span);
    const p = progress(t, at, dur);
    const k = ease.outExpo(p);
    const op = ease.outCubic(progress(t, at, dur * 0.4));
    const spread = (i - (n - 1) / 2) * size * 0.45 * (1 - k);
    const style: Style = {opacity: op, transform: tf({x: spread, y: -(1 - k) * size * 0.15, s: lerp(from, 1, k)})};
    if (flat) {
      const fill = clamp((k - 0.55) / 0.4);
      return glyph(`g${i}`, ch, {...style, ...outline(b.primary, size * Math.max(1, lerp(from, 1, k)) * 0.6, 1 - fill), color: undefined,
        WebkitTextFillColor: fill > 0 ? rgba(colour, fill) : 'transparent'});
    }
    const blur = (1 - k) * size * 0.2;
    return glyph(`g${i}`, ch, {...style, color: colour, filter: blur > 0.3 ? `blur(${blur.toFixed(1)}px)` : undefined});
  });
  return row('blur-focus', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: colour}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 28. Letter scatter

/** Letters fly in from scattered positions (spinning, scaling) and land in the line (`mode: 'in'`), or fly apart from it
 *  (`'out'`). `direction`: 'random' (anywhere), 'explode' (outward from the word's centre), 'up', 'down', 'left', 'right'. */
export function letterScatter(o: TypeBase & {text: string; mode?: 'in' | 'out'; direction?: 'random' | 'explode' | 'up' | 'down' | 'left' | 'right';
  start?: number; dur?: number; seed?: number}): Node {
  const {text: value, t, env, mode = 'in', direction = 'random', start = 0, dur = 1.1, seed = 28} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 140);
  const cs = chars(value);
  const n = cs.length;
  const r = rng(seed);
  const kids = cs.map((ch, i) => {
    const rx = r(), ry = r(), rr = r(), rs = r(), rd = r();
    const c = n > 1 ? (i - (n - 1) / 2) / ((n - 1) / 2) : 0;
    let dx = 0, dy = 0;
    if (direction === 'random') { dx = (rx * 2 - 1) * env.w * 0.42; dy = (ry * 2 - 1) * env.h * 0.42; }
    else if (direction === 'explode') { dx = c * env.w * (0.35 + rx * 0.3); dy = (ry * 2 - 1) * env.h * 0.45; }
    else if (direction === 'up' || direction === 'down') { dx = (rx * 2 - 1) * size * 0.8; dy = (direction === 'up' ? -1 : 1) * env.h * (0.45 + ry * 0.3); }
    else { dx = (direction === 'left' ? -1 : 1) * env.w * (0.4 + rx * 0.4); dy = (ry * 2 - 1) * size * 1.2; }
    const rot = (rr * 2 - 1) * 220;
    const sc = 0.35 + rs * 1.4;
    const delay = rd * 0.3;
    const p = progress(t, start + delay, dur);
    const away = mode === 'in' ? 1 - ease.outExpo(p) : ease.inCubic(p);
    const op = mode === 'in' ? ease.outCubic(clamp(p * 3)) : 1 - ease.inCubic(clamp((p - 0.4) / 0.6));
    return glyph(`g${i}`, ch, {opacity: op, transform: tf({x: dx * away, y: dy * away, r: rot * away, s: lerp(1, sc, away)})});
  });
  return row('letter-scatter', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: o.color ?? b.ink}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 29. Type bursts into objects

/** A big word filled with footage (env.footage through the letters) bursts into many small tiles that fly apart in CSS
 *  3D, spinning and rounding into small cards in the brand's colours. `burstAt` = the second of the burst. On a flat brand
 *  the letters are solid primary and the tiles hard-edged. */
export function typeBurst(o: TypeBase & {text: string; start?: number; burstAt?: number; seed?: number; footage?: string}): Node {
  const {text: value, t, env, start = 0, seed = 29} = o;
  const b = env.brand;
  const flat = isFlat(b);
  const src = o.footage ?? env.footage;
  const burstAt = o.burstAt ?? start + 1.2;
  const size = sizeFor(value, o, 280);
  const lineH = size * 1.1;
  const cy = o.y ?? env.h / 2;
  const top = cy - lineH / 2;
  const fill: Style = !flat && src
    ? {backgroundImage: `linear-gradient(${rgba(b.deep, 0.3)}, ${rgba(b.deep, 0.3)}), url("${src}")`, backgroundSize: 'cover', backgroundPosition: '50% 45%', WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent', WebkitTextFillColor: 'transparent'}
    : {color: o.color ?? b.primary};
  const base: Style = {...typeStyle(b, size, {weight: o.weight ?? 800}), position: 'absolute', left: '0px', top: px(top), width: px(env.w), height: px(lineH), textAlign: 'center', ...fill};
  const enter = ease.outCubic(progress(t, start, 0.5));
  if (t < burstAt) {
    const s = lerp(1.08, 1, enter) * (1 + 0.025 * ease.inCubic(progress(t, burstAt - 0.35, 0.35)));
    return layer('type-burst', [{key: 'word', tag: 'span', text: value, style: {...base, opacity: enter, transform: tf({s}), transformOrigin: `50% 50%`}}]);
  }
  const wordW = Math.min(env.w * 0.96, textWidth(value, size));
  const tile = size * 0.24;
  const rows = 4;
  const y0 = size * 0.08;
  const cols = Math.ceil(wordW / tile);
  const x0 = env.w / 2 - (cols * tile) / 2;
  const r = rng(seed);
  const colours = [b.primary, b.accent || b.primary, b.deep, b.soft2 || b.primary, b.primary];
  const kids: Node[] = [];
  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < cols; i++) {
      const tx = x0 + i * tile;
      const ty = y0 + j * tile;
      const cxr = tx + tile / 2 - env.w / 2;
      const cyr = ty + tile / 2 - lineH / 2;
      const dist = Math.hypot(cxr / (wordW / 2), cyr / (lineH / 2));
      const ang = Math.atan2(cyr * 2.2 + (r() * 2 - 1) * tile * 2, cxr) + (r() * 2 - 1) * 0.35;
      const reach = env.w * (0.12 + r() * 0.4) * (0.6 + 0.4 * clamp(dist));
      const delay = dist * 0.07 + r() * 0.05;
      const p = progress(t, burstAt + delay, 1.4);
      const k = ease.outCubic(p);
      const z = (r() * 2 - 1.2) * 450;
      const rxv = (r() * 2 - 1) * 200, ryv = (r() * 2 - 1) * 200, rzv = (r() * 2 - 1) * 90;
      const colour = colours[Math.floor(r() * colours.length)];
      const card = clamp((p - 0.1) / 0.25);
      const fade = 1 - ease.inCubic(progress(t, burstAt + 1.0 + delay, 0.5));
      if (fade <= 0) continue;
      kids.push({key: `t${j}-${i}`, style: {position: 'absolute', left: px(tx), top: px(top + ty), width: px(tile), height: px(tile), overflow: 'hidden',
        borderRadius: px(lerp(0, tile * 0.28, k)), opacity: fade, transformOrigin: '50% 50%',
        transform: `translate3d(${px(Math.cos(ang) * reach * k)}, ${px(Math.sin(ang) * reach * 0.8 * k)}, ${px(z * k)}) rotateX(${(rxv * k).toFixed(1)}deg) rotateY(${(ryv * k).toFixed(1)}deg) rotate(${(rzv * k).toFixed(1)}deg) scale(${(1 - 0.2 * k).toFixed(3)})`},
        children: [
          box('card', {left: '0px', top: '0px', width: '100%', height: '100%', background: colour, opacity: card}),
          {key: 'w', tag: 'span', text: value, style: {...base, left: px(-tx), top: px(-ty), ...(flat || !src ? {opacity: 1 - card * 0.8} : {})}},
        ]});
    }
  }
  return layer('type-burst', [{key: 'tiles', style: {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', perspective: '1600px', transformStyle: 'preserve-3d'}, children: kids}]);
}

// ------------------------------------------------------------------ 30. Text multiplies into a table

/** Typed text in one row duplicates into spreadsheet rows (row numbers, grid lines, a status column filling in), then the
 *  whole table tilts back into perspective (CSS 3D). `rows` = how many rows; `cells` = optional text per row (default the
 *  typed text); `status` = the last column's value. */
export function textTable(o: {text: string; t: number; env: Env; rows?: number; start?: number; dupAt?: number; tiltAt?: number; cells?: string[];
  status?: string; header?: [string, string, string]; size?: number}): Node {
  const {text: value, t, env, rows = 7, start = 0, cells, status = 'Done'} = o;
  const b = env.brand;
  const size = Math.max(34, o.size ?? 44);
  const times = typingTimes(value, {start, cps: 16, seed: 30});
  const typedEnd = times[times.length - 1] ?? start;
  const dupAt = o.dupAt ?? typedEnd + 0.35;
  const tiltAt = o.tiltAt ?? dupAt + rows * 0.1 + 0.6;
  const rowH = size * 2.0;
  const numW = size * 2.2;
  const textW = Math.max(textWidth(value, size), ...(cells || []).map((c) => textWidth(c, size))) + size * 1.4;
  const statusW = Math.max(textWidth(status, size) + size * 2.2, size * 5);
  const tableW = numW + textW + statusW;
  const header = o.header ?? ['#', labelCase(b, 'Prompt'), labelCase(b, 'Status')];
  const line = b.line || b.soft2 || b.muted;
  const tilt = ease.inOutCubic(progress(t, tiltAt, 1.1));
  const body = typeStyle(b, size, {weight: 500, body: true});
  const cell = (key: string, w: number, kids: Node[], style: Style = {}): Node => ({key, style: {position: 'relative', flexShrink: 0, width: px(w), height: px(rowH), display: 'flex', alignItems: 'center',
    padding: `0px ${px(size * 0.55)}`, boxSizing: 'border-box', borderRight: `2px solid ${line}`, ...style}, children: kids});
  // Each row unfolds (its height grows) so the table extends downward, staying centred on the frame.
  const grow = (at: number) => ease.inOutCubic(progress(t, at, 0.32));
  const headK = grow(dupAt);
  const rowK = Array.from({length: rows}, (_, i) => (i === 0 ? 1 : grow(dupAt + 0.08 + i * 0.1)));
  const height = rowH * (headK + rowK.reduce((sum, k) => sum + k, 0));
  const fold = (key: string, k: number, inner: Node, bg: string): Node => ({key, style: {position: 'relative', height: px(rowH * k), overflow: 'hidden', background: bg, flexShrink: 0}, children: [
    {...inner, style: {...inner.style, position: 'absolute', left: '0px', bottom: '0px', borderBottom: `2px solid ${line}`, boxSizing: 'border-box', width: px(tableW)}}]});
  const rowNodes: Node[] = [];
  if (headK > 0) rowNodes.push(fold('head', headK, {key: 'in', style: {display: 'flex', height: px(rowH)}, children: [
    cell('n', numW, [glyph('v', header[0], {...body, color: b.muted, fontWeight: 600})]),
    cell('t', textW, [glyph('v', header[1], {...body, color: b.muted, fontWeight: 600})]),
    cell('s', statusW, [glyph('v', header[2], {...body, color: b.muted, fontWeight: 600})], {borderRight: 'none'}),
  ]}, b.soft || tint(b, 0.92)));
  for (let i = 0; i < rows; i++) {
    const k = rowK[i];
    if (k <= 0) continue;
    const content = i === 0 ? chars(value).map((ch, c) => glyph(`g${c}`, ch, typedStyle(t, times[c], size))) : [glyph('v', cells?.[i] ?? value)];
    if (i === 0 && t < dupAt + 0.25) content.push(caretNode('caret', t, typedEnd, b.primary, size, t >= start));
    const doneK = progress(t, dupAt + 0.45 + i * 0.12, 0.35);
    const chip: Node = {key: 'chip', style: {position: 'relative', display: 'flex', alignItems: 'center', gap: px(size * 0.3), opacity: clamp(doneK * 2.5),
      transform: tf({s: doneK <= 0 ? 0.6 : lerp(0.6, 1, ease.outBack(doneK, 1.8))}), transformOrigin: '0% 50%'}, children: [
      box('dot', {position: 'relative', width: px(size * 0.4), height: px(size * 0.4), borderRadius: '50%', background: b.success || b.primary}),
      glyph('v', status, {...body, fontWeight: 600, color: b.success || b.primary}),
    ]};
    rowNodes.push(fold(`r${i}`, k, {key: 'in', style: {display: 'flex', height: px(rowH)}, children: [
      cell('n', numW, [glyph('v', String(i + 1), {...body, color: b.muted})]),
      cell('t', textW, [row('line', content, {position: 'relative', ...body})]),
      cell('s', statusW, [chip], {borderRight: 'none'}),
    ]}, b.surface));
  }
  const table: Node = {key: 'table', style: {position: 'absolute', left: px(env.w / 2 - tableW / 2), top: px(env.h / 2 - height / 2), width: px(tableW), display: 'flex', flexDirection: 'column',
    background: b.surface, border: `2px solid ${line}`, borderRadius: px(b.radius), overflow: 'hidden', boxShadow: panelShadow(b),
    transformOrigin: '50% 50%', transform: `perspective(2200px) ${tfj({rx: 46 * tilt, r: -24 * tilt, s: 1 + 0.06 * tilt})}`}, children: rowNodes};
  return layer('text-table', [table]);
}

// ------------------------------------------------------------------ 31. Repeated echo stack

/** The same word repeated in stacked lines: one solid copy in the middle, outline copies sliding out above and below
 *  (each fainter), with a gentle sideways wave. `copies` per side; `dir`: 'both', 'up' or 'down'; `skew` offsets each
 *  copy sideways for a diagonal stack. */
export function echoStack(o: TypeBase & {text: string; copies?: number; dir?: 'both' | 'up' | 'down'; start?: number; skew?: number; outlineColor?: string}): Node {
  const {text: value, t, env, copies = 3, dir = 'both', start = 0, skew = 0} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 170);
  const colour = o.color ?? b.ink;
  const lineC = o.outlineColor ?? colour;
  const gap = size * 0.92;
  const enter = ease.outCubic(progress(t, start, 0.45));
  const kids: Node[] = [];
  const sides = dir === 'both' ? [-1, 1] : dir === 'up' ? [-1] : [1];
  for (const side of sides) {
    for (let j = copies; j >= 1; j--) {
      const k = clamp(spring(t - start - 0.3 - j * 0.07, {frequency: 1.6, damping: 0.75}), 0, 1.1);
      const wave = Math.sin(t * 2.4 - j * 0.7) * size * 0.06 * clamp(k);
      kids.push(glyph(`e${side}${j}`, value, {gridArea: '1 / 1', ...outline(lineC, size, 1 - j / (copies + 1.2)),
        transform: tf({x: (skew * j * side * size + wave * side) * clamp(k), y: side * j * gap * k}), opacity: clamp(k * 2)}));
    }
  }
  kids.push(glyph('solid', value, {gridArea: '1 / 1', color: colour, opacity: enter, transform: tf({s: lerp(0.92, 1, enter)})}));
  return {key: 'echo-stack', style: {display: 'grid', justifyItems: 'center', ...typeStyle(b, size, {weight: o.weight ?? 800, color: colour}), ...anchor(env, o)}, children: kids};
}

// ------------------------------------------------------------------ 32. Outline to filled type

/** Rows of the word repeated as outlines glide sideways in alternate directions, slow down and line up; the other rows
 *  fold into the middle and fade, and the centre word fills solid with a wipe. `resolveAt` = the second it resolves. */
export function outlineToFill(o: TypeBase & {text: string; rows?: number; start?: number; resolveAt?: number; fillColor?: string}): Node {
  const {text: value, t, env, rows = 5, start = 0} = o;
  const b = env.brand;
  const resolveAt = o.resolveAt ?? start + 1.4;
  const size = Math.max(32, Math.min(o.size ?? 150, (env.w * 0.86) / Math.max(0.01, textWidth(value, 1))));
  const colour = o.color ?? b.ink;
  const fillC = o.fillColor ?? colour;
  const inst = textWidth(value, size) + size * 0.6;
  const reps = 2 * Math.ceil(env.w / inst / 2) + 3;
  const mid = Math.floor(reps / 2);
  const glide = 1 - ease.outCubic(progress(t, start, resolveAt - start + 0.2));
  const fold = ease.inOutCubic(progress(t, resolveAt, 0.6));
  const wipe = ease.inOutCubic(progress(t, resolveAt + 0.25, 0.55));
  const settle = ease.outCubic(progress(t, resolveAt + 0.6, 0.6));
  const centre = Math.floor(rows / 2);
  const gap = size * 1.08;
  const kids: Node[] = [];
  for (let j = 0; j < rows; j++) {
    const d = j - centre;
    const dirn = j % 2 ? -1 : 1;
    const x = dirn * inst * 1.5 * glide;
    const y = d * gap * (1 - fold);
    const rowOp = d === 0 ? 1 : (1 - fold) * clamp(1 - Math.abs(d) * 0.18);
    if (rowOp <= 0.01) continue;
    const items: Node[] = [];
    for (let i = 0; i < reps; i++) {
      const isMid = d === 0 && i === mid;
      const op = d === 0 && !isMid ? 1 - fold : 1;
      const kidsI: Node[] = isMid ? [glyph('fill', value, {position: 'absolute', left: '0px', top: '0px', color: fillC, clipPath: `inset(0px ${((1 - wipe) * 100).toFixed(2)}% 0px 0px)`})] : [];
      items.push({key: `i${i}`, style: {position: 'relative', display: 'inline-block', marginRight: i < reps - 1 ? px(size * 0.6) : undefined, opacity: op}, children: [
        glyph('o', value, outline(colour, size, isMid ? 1 - wipe : 0.85)), ...kidsI]});
    }
    kids.push({key: `row${j}`, style: {position: 'absolute', left: px(env.w / 2), top: px(env.h / 2 + y), width: 'max-content', display: 'flex', opacity: rowOp,
      transform: `translate(-50%, -50%) ${tfj({x, s: d === 0 ? 1 + 0.06 * settle : 1})}`}, children: items});
  }
  return layer('outline-to-fill', kids, {...typeStyle(b, size, {weight: o.weight ?? 800, color: colour}), overflow: 'hidden'});
}

// ------------------------------------------------------------------ 33. Random letter reveal

/** Letters pop in one at a time in a seeded random order (a small scale pop, a flash of the emphasis colour that settles
 *  to the text colour). `style: 'fade'` drops the pop for a quieter reveal. */
export function randomReveal(o: TypeBase & {text: string; start?: number; span?: number; seed?: number; style?: 'pop' | 'fade'; flash?: boolean}): Node {
  const {text: value, t, env, start = 0, seed = 33, style = 'pop', flash = true} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 130);
  const cs = chars(value);
  const idx = cs.map((_, i) => i).filter((i) => cs[i] !== ' ');
  const r = rng(seed);
  for (let i = idx.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [idx[i], idx[j]] = [idx[j], idx[i]];
  }
  const span = o.span ?? Math.min(1.4, idx.length * 0.06);
  const when = new Map<number, number>(idx.map((ci, rank) => [ci, start + stagger(rank, idx.length, span)]));
  const colour = o.color ?? b.ink;
  const hi = accentText(o);
  const kids = cs.map((ch, i) => {
    const at = when.get(i);
    if (at === undefined) return glyph(`g${i}`, ch);
    const k = progress(t, at, 0.4);
    const c = flash ? mixColor(hi, colour, ease.outCubic(progress(t, at + 0.12, 0.45))) : colour;
    if (style === 'fade') return glyph(`g${i}`, ch, {opacity: ease.outCubic(k), color: c});
    return glyph(`g${i}`, ch, {opacity: ease.outCubic(clamp(k * 2.5)), color: c, transform: tf({s: k <= 0 ? 0.3 : lerp(0.3, 1, ease.outBack(k, 2)), y: (1 - ease.outCubic(k)) * size * 0.12})});
  });
  return row('random-reveal', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: colour}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 70. Masked line reveal

/** The masked line reveal, the main headline move: each line rises from behind a mask (a clipped slot; the line travels up
 *  from fully below it) on the emphasized decelerate easing over `riseDur` (about dur('long2')), one line after another
 *  (`stagger`, default 120 ms stretched). With `out` (a second), the lines rise out of their slots again on emphasized
 *  accelerate, in the same order. Lines of 6 words or fewer read best. Every line takes the size of the longest that fits. */
export function lineReveal(o: TypeBase & {lines: string[]; start?: number; stagger?: number; riseDur?: number; out?: number; outDur?: number; body?: boolean}): Node {
  const {lines, t, env, start = 0, stagger: step = ms(120), riseDur = dur('long2'), out, outDur = dur('medium4')} = o;
  const b = env.brand;
  const align = o.align || 'center';
  const longest = lines.reduce((m, l) => (textWidth(l, 1) > textWidth(m, 1) ? l : m), '');
  const size = sizeFor(longest || ' ', o, 120);
  const padTop = size * 0.08;
  const padBottom = size * 0.16;
  const slot = size * 1.1 + padTop + padBottom;
  const kids = lines.map((line, i) => {
    const kIn = ease.emphasizedDecelerate(progress(t, start + i * step, riseDur));
    const kOut = out === undefined ? 0 : ease.emphasizedAccelerate(progress(t, out + i * step, outDur));
    const y = (1 - kIn) * slot - kOut * slot;
    const shown = kIn > 0 && kOut < 1;
    return {key: `l${i}`, style: {position: 'relative', display: 'block', overflow: 'hidden', paddingTop: px(padTop), paddingBottom: px(padBottom),
      marginTop: i ? px(-size * 0.12) : undefined, textAlign: align},
    children: [glyph('t', line, {transform: tf({y}), visibility: shown ? undefined : 'hidden'})]} as Node;
  });
  return {key: 'line-reveal', style: {...typeStyle(b, size, {weight: o.weight ?? 700, color: o.color ?? b.ink, body: o.body, tracking: -0.01}), ...anchor(env, o),
    display: 'flex', flexDirection: 'column', alignItems: align === 'left' ? 'flex-start' : align === 'right' ? 'flex-end' : 'center'}, children: kids};
}

// ------------------------------------------------------------------ 34. Accent word

/** The sentence's words rise into place behind a mask; one word (`accent`: its index or the word) arrives last in a
 *  different colour, a brand gradient that slides across it, with a small pop and an underline that draws in. On a flat
 *  brand the accent word is the solid emphasis colour. `brandMoment` allows the accent colour on brand-only brands. */
export function accentWord(o: TypeBase & {text: string; accent: number | string; start?: number; brandMoment?: boolean; underline?: boolean}): Node {
  const {text: value, t, env, start = 0, brandMoment = false, underline = true} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 110);
  const words = value.split(' ');
  const ai = typeof o.accent === 'number' ? o.accent : Math.max(0, words.findIndex((w) => w.replace(/[^\p{L}\p{N}-]/gu, '') === o.accent || w === o.accent));
  const colour = o.color ?? b.ink;
  const acc = accentText(o, brandMoment);
  const n = words.length;
  const kids = words.map((word, i) => {
    const isA = i === ai;
    const at = isA ? start + stagger(n - 1, n, 0.08 * n) + 0.18 : start + stagger(i, n, 0.08 * n);
    const k = ease.emphasizedDecelerate(progress(t, at, dur('long2')));
    const inner: Node[] = [];
    const sheen = ease.standard(progress(t, at + 0.1, 1.4));
    inner.push(glyph('w', word, {transform: tf({y: (1 - k) * size * 1.15, s: isA ? 1 + 0.03 * Math.sin(Math.PI * clamp(progress(t, at + 0.25, 0.45))) : 1}),
      ...(isA ? fillStyle(b, acc, true, 100, 1 - sheen, readable(b, b.accent || b.primary, o.ground ?? b.background)) : {color: colour})}));
    if (isA && underline) {
      const u = ease.standard(progress(t, at + 0.35, dur('medium4')));
      inner.push(box('u', {left: '0px', bottom: px(size * 0.02), height: px(Math.max(6, size * 0.07)), width: '100%', background: acc, borderRadius: px(size * 0.04),
        transform: `scaleX(${u.toFixed(3)})`, transformOrigin: '0% 50%'}));
    }
    return {key: `w${i}`, style: {position: 'relative', display: 'inline-block', paddingBottom: px(size * 0.14), clipPath: `inset(-${px(size * 0.1)} -${px(size * 0.4)} 0px -${px(size * 0.4)})`,
      marginRight: i < n - 1 ? px(size * 0.26) : undefined}, children: inner} as Node;
  });
  return row('accent-word', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: colour}), ...anchor(env, o)});
}

// ------------------------------------------------------------------ 35. Highlight band sweep

/** A colour band slides in under one phrase of the sentence (left to right) and the phrase's text turns to the band's
 *  readable colour exactly where the band has passed. `style: 'marker'` draws a lower highlighter stroke and keeps the
 *  text colour. Hard-edged on every brand. */
export function highlightBand(o: TypeBase & {text: string; highlight: string; start?: number; dur?: number; style?: 'block' | 'marker'; bandColor?: string; brandMoment?: boolean}): Node {
  const {text: value, highlight, t, env, start = 0.3, dur = 0.55, style = 'block', brandMoment = false} = o;
  const b = env.brand;
  const size = sizeFor(value, o, 100);
  const at = Math.max(0, value.indexOf(highlight));
  const before = value.slice(0, at);
  const phrase = value.indexOf(highlight) >= 0 ? highlight : '';
  const after = value.slice(at + phrase.length);
  const colour = o.color ?? b.ink;
  const band = o.bandColor ?? (style === 'marker' ? tint(b, 0.72) : emphasis(b, brandMoment));
  const k = ease.standard(progress(t, start, dur));
  const pad = size * 0.14;
  const enter = ease.emphasizedDecelerate(progress(t, 0, 0.35));
  const kids: Node[] = [];
  if (before) kids.push(glyph('a', before));
  if (phrase) {
    const bandBox: Style = style === 'marker'
      ? {left: px(-pad * 0.5), right: px(-pad * 0.5), top: px(size * 0.58), height: px(size * 0.42)}
      : {left: px(-pad), right: px(-pad), top: px(size * 0.0), height: px(size * 1.18)};
    const inner: Node[] = [
      box('band', {...bandBox, background: band, borderRadius: px(Math.min(b.radius, size * 0.12)), transform: `scaleX(${k.toFixed(4)})`, transformOrigin: '0% 50%'}),
      glyph('base', phrase),
    ];
    if (style === 'block') {
      inner.push(glyph('on', phrase, {position: 'absolute', left: px(-pad), top: '0px', paddingLeft: px(pad), paddingRight: px(pad), color: onFill(b, band),
        clipPath: `inset(-20px ${((1 - k) * 100).toFixed(3)}% -20px 0px)`}));
    }
    kids.push({key: 'hl', tag: 'span', style: {position: 'relative', display: 'inline-block', marginLeft: before ? px(pad * 0.9) : undefined, marginRight: after ? px(pad * 0.9) : undefined}, children: inner});
  }
  if (after) kids.push(glyph('c', after));
  return row('highlight-band', kids, {...typeStyle(b, size, {weight: o.weight ?? 700, color: colour}), opacity: enter, ...anchor(env, o, tfj({y: (1 - enter) * size * 0.2}))});
}

// ------------------------------------------------------------------ 36. Big numbered chapters

/** A huge chapter numeral ("01.") rolls up digit by digit like an odometer, a rule draws in and the chapter title rises
 *  beside it under a small label. Calling it with `from` (the previous number) and `fromTitle` rolls the numeral on from
 *  that chapter and swaps the title. Gradient numerals when the brand allows, else the solid primary. */
export function chapter(o: {n: number; title: string; t: number; env: Env; start?: number; from?: number; fromTitle?: string; kicker?: string;
  size?: number; x?: number; y?: number; tone?: 'light' | 'dark'}): Node {
  const {n, title, t, env, start = 0, from, fromTitle, tone = 'light'} = o;
  const b = env.brand;
  const size = o.size ?? Math.min(env.h * 0.5, env.w * 0.28);
  const ink = tone === 'dark' ? b.surface : b.ink;
  const digits = String(n).padStart(2, '0');
  const prevDigits = from !== undefined ? String(from).padStart(2, '0') : undefined;
  const numeralFill = fillStyle(b, b.primary, true, 180, 0, readable(b, b.accent || b.primary, tone === 'dark' ? darkGround(b) : b.background));
  const cols: Node[] = chars(digits).map((dch, i) => {
    const target = Number(dch);
    const origin = prevDigits ? Number(prevDigits[i]) : -1.1;
    const k = ease.emphasizedDecelerate(progress(t, start + i * 0.09, 0.9));
    const pos = lerp(origin, target, k);
    const items = Array.from({length: 10}, (_, v) => ({key: `v${v}`, tag: 'span', text: String(v), style: {position: 'relative', display: 'block', height: '1em', lineHeight: 1, ...numeralFill}} as Node));
    return {key: `c${i}`, style: {position: 'relative', display: 'inline-block', height: '1em', overflow: 'hidden', fontVariantNumeric: 'tabular-nums'}, children: [
      {key: 'col', style: {position: 'relative', transform: `translateY(${(-pos).toFixed(4)}em)`}, children: items}]};
  });
  const dotK = settle(t - start - 0.35);
  const groundC = tone === 'dark' ? darkGround(b) : b.background;
  cols.push(glyph('dot', '.', {lineHeight: 1, height: '1em', color: visibleOn(emphasis(b, true), groundC, tone === 'dark' ? b.surface : b.ink), transform: tf({s: from !== undefined ? 1 : dotK}), transformOrigin: '50% 85%'}));
  const numeral = row('numeral', cols, {position: 'relative', alignItems: 'flex-start', ...typeStyle(b, size, {weight: 800}), lineHeight: 1, letterSpacing: '-0.04em'});
  const titleSize = Math.max(56, Math.min(size * 0.22, (env.w * 0.5) / Math.max(0.01, textWidth(title, 1))));
  const tk = ease.emphasizedDecelerate(progress(t, start + 0.35, 0.8));
  const oldK = fromTitle ? ease.emphasizedAccelerate(progress(t, start, 0.3)) : 1;
  const rule = ease.standard(progress(t, start + (from !== undefined ? 0 : 0.2), 0.6));
  const kick = ease.emphasizedDecelerate(progress(t, start + 0.25, 0.5));
  const label = o.kicker ?? `${labelCase(b, 'Chapter')} ${digits}`;
  const titleKids: Node[] = [];
  if (fromTitle && oldK < 1) titleKids.push(glyph('old', fromTitle, {gridArea: '1 / 1', transform: tf({y: -oldK * titleSize * 1.2})}));
  titleKids.push(glyph(`new${n}`, title, {gridArea: '1 / 1', transform: tf({y: (1 - tk) * titleSize * 1.2})}));
  const textCol: Node = {key: 'text', style: {position: 'relative', display: 'flex', flexDirection: 'column', gap: px(titleSize * 0.3), paddingTop: px(size * 0.1)}, children: [
    glyph('kicker', label, {...typeStyle(b, 40, {weight: 600, color: tone === 'dark' ? mixColor(b.surface, darkGround(b), 0.3) : b.muted, body: true}), opacity: kick, transform: tf({y: (1 - kick) * 20})}),
    box('rule', {position: 'relative', width: px(Math.max(220, titleSize * 4)), height: px(Math.max(4, titleSize * 0.06)), background: b.primary, transform: `scaleX(${rule.toFixed(3)})`, transformOrigin: '0% 50%'}),
    {key: 'title', style: {position: 'relative', display: 'grid', clipPath: `inset(-${px(titleSize * 0.1)} -2000px -${px(titleSize * 0.25)} -10px)`, ...typeStyle(b, titleSize, {weight: 700, color: ink})}, children: titleKids},
  ]};
  return row('chapter', [numeral, textCol], {alignItems: 'center', gap: px(size * 0.14), position: 'absolute', left: px(o.x ?? env.w * 0.1), top: px(o.y ?? env.h / 2),
    transform: 'translateY(-50%)', width: 'max-content'});
}

// ------------------------------------------------------------------ 37. Labels over footage

/** One tracked label: its words and where it is pinned, as one point or keyframes `{t, x, y}` in footage pixels
 *  (frame coordinates before the camera move), plus where the label stands from its pin and when it appears. */
export type TrackedLabel = {text: string; at?: {x: number; y: number}; keys?: {t: number; x: number; y: number}[]; side?: 'up' | 'down' | 'left' | 'right'; start?: number; strong?: boolean};

function trackAt(l: TrackedLabel, t: number): {x: number; y: number} {
  const keys = l.keys && l.keys.length ? l.keys : [{t: 0, ...(l.at ?? {x: 0, y: 0})}];
  if (t <= keys[0].t) return keys[0];
  for (let i = 1; i < keys.length; i++) {
    if (t <= keys[i].t) {
      const k = ease.inOutCubic(progress(t, keys[i - 1].t, keys[i].t - keys[i - 1].t));
      return {x: lerp(keys[i - 1].x, keys[i].x, k), y: lerp(keys[i - 1].y, keys[i].y, k)};
    }
  }
  return keys[keys.length - 1];
}

/** Footage fills the frame with a slow push-in, and bold labels stay pinned to people or objects in it: a ringed dot on
 *  the pin, a stem that grows out, and a pill that pops in. Pins follow their keyframes and the camera move, so they
 *  track. `push` = how far the camera pushes in (0.08 = 8%), about `focus`. */
export function trackedLabels(o: {labels: TrackedLabel[]; t: number; env: Env; footage?: string; time?: number; push?: number; focus?: {x: number; y: number}; seconds?: number; size?: number; dim?: number}): Node {
  const {labels, t, env, push = 0.08, seconds = 4} = o;
  const b = env.brand;
  const src = o.footage ?? env.footage;
  const size = Math.max(36, o.size ?? 52);
  const fx = o.focus?.x ?? env.w / 2;
  const fy = o.focus?.y ?? env.h / 2;
  const s = 1 + push * ease.inOutCubic(clamp(t / seconds));
  const map = (p: {x: number; y: number}) => ({x: fx + (p.x - fx) * s, y: fy + (p.y - fy) * s});
  const kids: Node[] = [];
  if (src) kids.push(media('footage', src, o.time ?? t, {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%', transformOrigin: `${px(fx)} ${px(fy)}`, transform: tf({s})}));
  else kids.push(box('footage', {left: '0px', top: '0px', width: '100%', height: '100%', background: darkGround(b)}));
  if (o.dim) kids.push(box('dim', {left: '0px', top: '0px', width: '100%', height: '100%', background: rgba(darkGround(b), o.dim)}));
  labels.forEach((l, i) => {
    const at = l.start ?? 0.3 + i * 0.35;
    const p = map(trackAt(l, t));
    const dotK = ease.outBack(progress(t, at, 0.35), 2);
    const stemK = ease.outCubic(progress(t, at + 0.12, 0.35));
    const pillK = progress(t, at + 0.3, 0.45);
    if (dotK <= 0) return;
    const side = l.side ?? 'up';
    const stem = size * 2.6;
    const dir = side === 'up' ? {x: 0, y: -1} : side === 'down' ? {x: 0, y: 1} : side === 'left' ? {x: -1, y: 0} : {x: 1, y: 0};
    const fill = l.strong ? b.primary : b.surface;
    const ink = onFill(b, fill);
    const ring = size * 0.6;
    const pulse = (t - at) % 1.6;
    const pulseK = ease.outCubic(clamp(pulse / 1.2));
    const pill: Style = {position: 'absolute', width: 'max-content', ...typeStyle(b, size, {weight: 700, color: ink}),
      padding: `${px(size * 0.32)} ${px(size * 0.6)}`, background: fill, borderRadius: px(Math.max(b.radius, size * 0.25)), boxShadow: panelShadow(b, 'dialog'),
      opacity: ease.outCubic(clamp(pillK * 2.5)), transformOrigin: side === 'up' ? '50% 100%' : side === 'down' ? '50% 0%' : side === 'left' ? '100% 50%' : '0% 50%'};
    const end = {x: p.x + dir.x * stem, y: p.y + dir.y * stem};
    const sc = pillK <= 0 ? 0.6 : lerp(0.6, 1, ease.outBack(pillK, 1.8));
    const place = side === 'up' ? `translate(-50%, -100%) scale(${sc.toFixed(3)})` : side === 'down' ? `translate(-50%, 0%) scale(${sc.toFixed(3)})`
      : side === 'left' ? `translate(-100%, -50%) scale(${sc.toFixed(3)})` : `translate(0%, -50%) scale(${sc.toFixed(3)})`;
    kids.push({key: `l${i}`, style: {position: 'absolute', left: '0px', top: '0px', width: '100%', height: '100%'}, children: [
      box('pulse', {left: px(p.x - ring * (1 + pulseK)), top: px(p.y - ring * (1 + pulseK)), width: px(ring * 2 * (1 + pulseK)), height: px(ring * 2 * (1 + pulseK)), borderRadius: '50%',
        border: `3px solid ${b.surface}`, boxSizing: 'border-box', opacity: (1 - pulseK) * 0.9}),
      box('stem', {left: px(Math.min(p.x, end.x) - (dir.x ? 0 : 2)), top: px(Math.min(p.y, end.y) - (dir.y ? 0 : 2)), width: px(dir.x ? stem : 4), height: px(dir.y ? stem : 4),
        background: b.surface, transformOrigin: side === 'up' ? '50% 100%' : side === 'down' ? '50% 0%' : side === 'left' ? '100% 50%' : '0% 50%',
        transform: dir.x ? `scaleX(${stemK.toFixed(3)})` : `scaleY(${stemK.toFixed(3)})`}),
      box('dot', {left: px(p.x - ring / 2), top: px(p.y - ring / 2), width: px(ring), height: px(ring), borderRadius: '50%', background: b.primary,
        border: `${px(ring * 0.18)} solid ${b.surface}`, boxSizing: 'border-box', transform: tf({s: dotK})}),
      {key: 'pill', tag: 'span', text: l.text, style: {...pill, left: px(end.x), top: px(end.y), transform: place}},
    ]});
  });
  return layer('tracked-labels', kids, {overflow: 'hidden', background: darkGround(b)});
}

// ------------------------------------------------------------------ 38. Text on a 3D surface

/** Text flows around a turning 3D ribbon (CSS 3D, per-glyph rotateY + translateZ): `shape: 'cylinder'` wraps the text
 *  (repeated with a separator to close the loop) around a band that spins, its faces shaded by angle and its inside in
 *  the deep colour; `shape: 'wave'` runs the text along a ribbon that rolls in depth. `spin` in degrees per second. */
export function ribbon3d(o: TypeBase & {text: string; shape?: 'cylinder' | 'wave'; radius?: number; spin?: number; tilt?: number; separator?: string; band?: boolean; start?: number}): Node {
  const {text: value, t, env, shape = 'cylinder', spin = 32, tilt = -14, separator = '  ·  ', band = true, start = 0} = o;
  const b = env.brand;
  const size = Math.max(40, o.size ?? 72);
  const bandC = b.primary;
  const ink = o.color ?? onFill(b, bandC);
  const bandH = size * 1.55;
  const enter = ease.outCubic(progress(t, start, 0.6));
  const kids: Node[] = [];
  const glyphStyle = (w: number): Style => ({...typeStyle(b, size, {weight: o.weight ?? 700, color: ink}), position: 'absolute', left: '0px', top: '0px', width: px(w), height: px(bandH),
    lineHeight: px(bandH), textAlign: 'center', backfaceVisibility: 'hidden', WebkitBackfaceVisibility: 'hidden'});
  if (shape === 'cylinder') {
    const R = o.radius ?? Math.min(env.w * 0.3, 560);
    const circ = 2 * Math.PI * R;
    const unit = value + separator;
    const reps = Math.max(1, Math.round(circ / textWidth(unit, size)));
    const all = chars(unit.repeat(reps));
    const widths = all.map((ch) => advance(ch) * size);
    const stretch = circ / widths.reduce((s, w) => s + w, 0);
    const rot = -spin * t + lerp(60, 0, enter);
    if (band) {
      const N = Math.max(24, Math.ceil(circ / 44));
      const segW = circ / N;
      for (let i = 0; i < N; i++) {
        const a = (i / N) * 360 + rot;
        const facing = Math.cos((a * Math.PI) / 180);
        kids.push(box(`f${i}`, {left: px(-segW / 2 - 0.75), top: px(-bandH / 2), width: px(segW + 1.5), height: px(bandH), background: isFlat(b) ? mixColor(bandC, b.deep, clamp(0.38 - facing * 0.38)) : mixColor(mixColor(bandC, b.deep, clamp(0.38 - facing * 0.38)), b.surface, Math.pow(Math.max(0, Math.cos(((a + 25) * Math.PI) / 180)), 14) * 0.35),
          backfaceVisibility: 'hidden', WebkitBackfaceVisibility: 'hidden', transform: `rotateY(${a.toFixed(2)}deg) translateZ(${px(R)})`}));
        kids.push(box(`b${i}`, {left: px(-segW / 2 - 0.75), top: px(-bandH / 2), width: px(segW + 1.5), height: px(bandH), background: mixColor(b.deep, darkGround(b), 0.4),
          backfaceVisibility: 'hidden', WebkitBackfaceVisibility: 'hidden', transform: `rotateY(${(a + 180).toFixed(2)}deg) translateZ(${px(-R)})`}));
      }
    }
    let cum = 0;
    all.forEach((ch, i) => {
      const w = widths[i] * stretch;
      const a = ((cum + w / 2) / R) * (180 / Math.PI) + rot;
      cum += w;
      if (ch === ' ') return;
      kids.push({key: `g${i}`, tag: 'span', text: ch, style: {...glyphStyle(w), left: px(-w / 2), top: px(-bandH / 2), transform: `rotateY(${a.toFixed(2)}deg) translateZ(${px(R + 2)})`}});
    });
  } else {
    const unit = chars(value + separator);
    const unitW = unit.reduce((sum, ch) => sum + advance(ch) * size, 0);
    const amp = size * 1.9;
    const kx = (2 * Math.PI) / (env.w * 0.6);
    const om = (spin / 360) * 2 * Math.PI * 2;
    const zAt = (x: number) => amp * Math.sin(kx * x - om * t);
    const slopeRad = (x: number) => Math.atan(amp * kx * Math.cos(kx * x - om * t));
    const half = env.w * 0.85;
    if (band) {
      const segW = 36;
      const N = Math.ceil((2 * half) / segW);
      for (let i = 0; i < N; i++) {
        const x = -half + i * segW + segW / 2;
        const sl = slopeRad(x);
        kids.push(box(`f${i}`, {left: px(x - segW / Math.cos(sl) / 2 - 0.75), top: px(-bandH / 2), width: px(segW / Math.cos(sl) + 1.5), height: px(bandH),
          background: mixColor(bandC, b.deep, clamp(Math.abs(sl) / 1.6)), transform: `translateZ(${px(zAt(x))}) rotateY(${((-sl * 180) / Math.PI).toFixed(2)}deg)`}));
      }
    }
    // Glyphs advance along the ribbon (each glyph's width projected by the ribbon's slope), scrolling one unit per loop.
    const scroll = ((t * size * 1.6) % unitW + unitW) % unitW;
    let x = -half - unitW + scroll;
    let i = 0;
    while (x < half) {
      const ch = unit[i % unit.length];
      const w = advance(ch) * size;
      const step = w * Math.cos(slopeRad(x + w / 2));
      const cx = x + step / 2;
      x += step;
      i += 1;
      if (ch === ' ' || cx < -half) continue;
      const sl = slopeRad(cx);
      kids.push({key: `g${i - 1}`, tag: 'span', text: ch, style: {...glyphStyle(w), left: px(cx - w / 2), top: px(-bandH / 2), transform: `translateZ(${px(zAt(cx) + 2)}) rotateY(${((-sl * 180) / Math.PI).toFixed(2)}deg)`}});
    }
  }
  const stage: Node = {key: 'stage', style: {position: 'absolute', left: px(placeX(env, o)), top: px(o.y ?? env.h / 2), width: '0px', height: '0px', transformStyle: 'preserve-3d',
    transform: `rotateX(${tilt}deg) ${shape === 'cylinder' ? 'rotate(-6deg)' : 'rotateY(-24deg)'} scale(${lerp(0.85, 1, enter).toFixed(3)})`}, children: kids};
  return layer('ribbon-3d', [stage], {perspective: '1800px', opacity: enter});
}

// ------------------------------------------------------------------ catalogue

const QUESTIONS = ['How do I reset my plan?', 'Can I export last month?', 'Where is the latest invoice?', 'Who joined the call?', 'What changed this week?', 'Is this deal at risk?', 'Why did usage drop?'];

export const typeEffects: EffectSpec[] = [
  {id: 'type-caret', n: 21, name: 'Typing with a caret', group: 'type',
    what: 'Letters appear one by one behind a blinking caret, with uneven keystroke timing and short pauses after punctuation. The line keeps its final layout, so nothing shifts while it types. `typingTimes` gives each keystroke\'s second for sound sync.',
    call: 'typeCaret({text, t, env, start?: 0, cps?: 15, seed?, caret?: true, caretColor?, size?, color?, weight?, x?, y?, align?}); typingTimes(text, {start, cps, seed}) -> seconds[]',
    flat: 'Same: solid caret bar, crisp letter entrances (emphasized decelerate; the caret leaves on emphasized accelerate).',
    seconds: 3.2, demo: (t, env) => ground('bg', env, 'light', [typeCaret({text: 'Ask anything. Get answers.', t, env, start: 0.2, size: 112})])},
  {id: 'retype', n: 22, name: 'Delete and retype', group: 'type',
    what: 'A word is backspaced letter by letter at key-repeat speed and a new word is typed in its place, like a live edit; the rest of the line stays. `mode: "select"` selects the word and types over it.',
    call: 'retype({from, to, t, env, prefix?, suffix?, start?: 0.6, cps?: 13, mode?: "backspace" | "select", highlight?: true, size?, x?, y?, align?})',
    flat: 'Same: solid caret and a solid selection tint.',
    seconds: 3, demo: (t, env) => ground('bg', env, 'light', [retype({prefix: 'Build ', from: 'slower', to: 'faster', suffix: ' together.', t, env, start: 0.6, size: 120})])},
  {id: 'word-swap', n: 23, name: 'One-word swap', group: 'type',
    what: 'One word cycles every 0.3-0.5 s, each new word rolling up into a clipped slot whose width eases to fit, while the rest of the line stays and re-centres smoothly.',
    call: 'wordSwap({words, rest?, t, env, start?: 0, interval?: 0.42, position?: "start" | "end", loop?: false, wordColor?, size?, x?, y?, align?})',
    flat: 'Same: solid emphasis colour for the changing word.',
    seconds: 2.4, demo: (t, env) => ground('bg', env, 'light', [wordSwap({words: ['Search', 'Sort', 'Share', 'Ask'], rest: 'your data.', t, env, start: 0.15, interval: 0.45, size: 140})])},
  {id: 'scroll-list', n: 24, name: 'Vertical scrolling list', group: 'type',
    what: 'A list rolls through a highlighted centre line one item at a time; neighbours shrink and fade with distance, and an optional fixed prefix completes the sentence.',
    call: 'scrollList({items, t, env, prefix?, start?: 0, step?: 0.62, move?: 0.42, visible?: 2, loop?: true, band?: true, size?, x?, y?, align?})',
    flat: 'Same: a solid tinted band behind the centre item.',
    seconds: 3.2, demo: (t, env) => ground('bg', env, 'light', [scrollList({prefix: 'Ask about', items: ['pricing', 'renewals', 'objections', 'next steps', 'churn risk', 'follow-ups'], t, env, step: 0.6, size: 96})])},
  {id: 'question-wall', n: 25, name: 'Scrolling question wall', group: 'type', footage: true,
    what: 'Chat-like questions scroll up the frame in staggered pills, each with a tiny round avatar cut from the footage and inline dots (a typing indicator on some rows); rows pop in at the bottom and fade near the edges.',
    call: 'questionWall({lines, t, env, speed?: 120, size?: 50, seed?, tone?: "soft" | "light" | "dark"})',
    flat: 'Same: solid pills and dots (card shadows only when the brand allows them).',
    seconds: 4, demo: (t, env) => questionWall({lines: QUESTIONS, t, env})},
  {id: 'gather-words', n: 26, name: 'Scattered words that gather', group: 'type',
    what: 'Words pop up one by one at scattered spots, tilted and sized differently and drifting, then spring together into one line.',
    call: 'gatherWords({words, t, env, start?: 0, popSpan?, gatherAt?, accent?: index, seed?, size?, x?, y?, align?})',
    flat: 'Same (solid colours only).',
    seconds: 2.8, demo: (t, env) => ground('bg', env, 'light', [gatherWords({words: ['Every', 'answer', 'in', 'one', 'place.'], accent: 1, t, env, start: 0.1, size: 120})])},
  {id: 'blur-focus', n: 27, name: 'Blur-to-focus type', group: 'type',
    what: 'Huge blurred letters sharpen and shrink into the line one after another, spread apart while large so they never smear together.',
    call: 'blurFocus({text, t, env, start?: 0, span?, dur?: 0.9, from?: 3.4, size?, color?, x?, y?, align?})',
    flat: 'No blur: each huge letter arrives as a primary outline and fills solid as it lands.',
    seconds: 2.4, demo: (t, env) => ground('bg', env, 'dark', [blurFocus({text: 'Built for focus.', t, env, start: 0.1, color: env.brand.surface, size: 160})])},
  {id: 'letter-scatter', n: 28, name: 'Letter scatter', group: 'type',
    what: 'Letters fly in from scattered positions, spinning and scaling, and land in the line; or fly apart from it. Directions: random, explode, up, down, left, right.',
    call: 'letterScatter({text, t, env, mode?: "in" | "out", direction?: "random" | "explode" | "up" | "down" | "left" | "right", start?, dur?: 1.1, seed?, size?, x?, y?, align?})',
    flat: 'Same (solid letters).',
    seconds: 3, demo: (t, env) => ground('bg', env, 'light', [t < 1.9
      ? letterScatter({text: 'Build faster', t, env, mode: 'in', start: 0.05, size: 170})
      : letterScatter({text: 'Build faster', t, env, mode: 'out', direction: 'explode', start: 1.9, size: 170})])},
  {id: 'type-burst', n: 29, name: 'Type bursts into objects', group: 'type', footage: true,
    what: 'A big word filled with footage bursts into many small tiles that fly apart in 3D, spinning and rounding into little cards in the brand\'s colours.',
    call: 'typeBurst({text, t, env, start?: 0, burstAt?: start + 1.2, footage?, seed?, size?, y?})',
    flat: 'Letters in solid primary instead of footage; tiles stay hard-edged solid pieces in primary, accent and deep.',
    seconds: 3, demo: (t, env) => ground('bg', env, 'light', [typeBurst({text: 'Break it down', t, env, start: 0.1, burstAt: 1.3})])},
  {id: 'text-table', n: 30, name: 'Text multiplies into a table', group: 'type',
    what: 'Typed text in one row duplicates down into spreadsheet rows (row numbers, grid lines, status chips filling in), then the table tilts back into perspective.',
    call: 'textTable({text, t, env, rows?: 7, start?: 0, dupAt?, tiltAt?, cells?: string[], status?: "Done", header?: [a, b, c], size?: 44})',
    flat: 'Same: solid grid and chips (dialog shadow only when the brand allows it).',
    seconds: 4.2, demo: (t, env) => ground('bg', env, 'soft', [textTable({text: 'Summarise this call', t, env, start: 0.15, rows: 6, size: 54})])},
  {id: 'echo-stack', n: 31, name: 'Repeated echo stack', group: 'type',
    what: 'The same word repeated in stacked lines: one solid copy in the middle, outline copies sliding out above and below, each fainter, with a gentle wave.',
    call: 'echoStack({text, t, env, copies?: 3, dir?: "both" | "up" | "down", skew?: 0, start?, outlineColor?, size?, color?, x?, y?, align?})',
    flat: 'Same: outlines are hard strokes.',
    seconds: 2.6, demo: (t, env) => ground('bg', env, 'dark', [echoStack({text: 'Ship faster', t, env, start: 0.1, color: env.brand.surface, outlineColor: env.brand.surface, size: 170})])},
  {id: 'outline-to-fill', n: 32, name: 'Outline to filled type', group: 'type',
    what: 'Rows of the word repeated as outlines glide sideways in alternate directions and line up; the other rows fold into the middle and the centre word fills solid with a wipe.',
    call: 'outlineToFill({text, t, env, rows?: 5, start?: 0, resolveAt?: start + 1.4, fillColor?, size?, color?})',
    flat: 'Same: hard outlines and a solid fill wipe.',
    seconds: 3, demo: (t, env) => ground('bg', env, 'light', [outlineToFill({text: 'Build faster', t, env, resolveAt: 1.3, fillColor: env.brand.primary, size: 150})])},
  {id: 'random-reveal', n: 33, name: 'Random letter reveal', group: 'type',
    what: 'Letters pop in one at a time in a seeded random order, each with a small scale pop and a flash of the emphasis colour that settles to the text colour.',
    call: 'randomReveal({text, t, env, start?: 0, span?, seed?, style?: "pop" | "fade", flash?: true, size?, x?, y?, align?})',
    flat: 'Same (solid colours).',
    seconds: 2.4, demo: (t, env) => ground('bg', env, 'light', [randomReveal({text: 'Your data, answered.', t, env, start: 0.1, size: 130})])},
  {id: 'accent-word', n: 34, name: 'Accent word', group: 'type',
    what: 'The words rise into place behind a mask (emphasized decelerate); one word arrives last in a different colour (a brand gradient sliding across it), with a very small pop and an underline drawing in on the standard easing.',
    call: 'accentWord({text, accent: index | word, t, env, start?: 0, brandMoment?: false, underline?: true, size?, x?, y?, align?})',
    flat: 'The accent word is the solid emphasis colour (no gradient); the underline stays a solid bar.',
    seconds: 2.6, demo: (t, env) => ground('bg', env, 'light', [accentWord({text: 'Answers in seconds, not days.', accent: 'seconds', t, env, start: 0.1, size: 112})])},
  {id: 'highlight-band', n: 35, name: 'Highlight band sweep', group: 'type',
    what: 'A colour band slides in under a phrase (standard easing) and the phrase turns to the band\'s readable colour exactly where the band has passed; `style: "marker"` draws a lower highlighter stroke instead.',
    call: 'highlightBand({text, highlight, t, env, start?: 0.3, dur?: 0.55, style?: "block" | "marker", bandColor?, brandMoment?, size?, x?, y?, align?})',
    flat: 'Same: a hard-edged solid band.',
    seconds: 2.2, demo: (t, env) => ground('bg', env, 'light', [highlightBand({text: 'Know what every customer needs.', highlight: 'every customer', t, env, start: 0.5, size: 100})])},
  {id: 'chapter', n: 36, name: 'Big numbered chapters', group: 'type',
    what: 'A huge numeral ("01.") rolls up digit by digit like an odometer (emphasized decelerate), its dot settles in without a bounce, a rule draws in and the chapter title rises beside it; the next chapter rolls the digits on and swaps the title. Only for films with 3 or more proof points.',
    call: 'chapter({n, title, t, env, start?: 0, from?, fromTitle?, kicker?, size?, x?, y?, tone?: "light" | "dark"})',
    flat: 'Numerals in solid primary instead of a gradient.',
    seconds: 3.4, demo: (t, env) => ground('bg', env, 'light', [t < 1.9
      ? chapter({n: 1, title: 'The problem', t, env, start: 0.1})
      : chapter({n: 2, from: 1, title: 'The fix', fromTitle: 'The problem', t, env, start: 1.9})])},
  {id: 'tracked-labels', n: 37, name: 'Labels over footage', group: 'type', footage: true,
    what: 'Footage with a slow push-in and bold labels pinned to people or objects in it: a ringed dot, a stem growing out and a pill popping in; pins follow keyframes and the camera move.',
    call: 'trackedLabels({labels: [{text, at?: {x, y}, keys?: [{t, x, y}], side?: "up" | "down" | "left" | "right", start?, strong?}], t, env, footage?, time?, push?: 0.08, focus?, seconds?: 4, size?: 52, dim?})',
    flat: 'Same: solid dots, stems and pills; the pulse is a hard ring.',
    seconds: 3.6, demo: (t, env) => trackedLabels({t, env, seconds: 3.6, focus: {x: env.w * 0.6, y: env.h * 0.55}, labels: [
      {text: 'On a live call', at: {x: env.w * 0.6, y: env.h * 0.62}, side: 'right', strong: true, start: 0.3},
      {text: 'Customer history', at: {x: env.w * 0.24, y: env.h * 0.3}, side: 'down', start: 0.8},
    ]})},
  {id: 'ribbon-3d', n: 38, name: 'Text on a 3D surface', group: 'type',
    what: 'Text runs around a turning 3D ribbon: each glyph rotated and pushed out onto a spinning cylinder (shaded faces, a darker inside), or along a ribbon that rolls in depth (`shape: "wave"`).',
    call: 'ribbon3d({text, t, env, shape?: "cylinder" | "wave", radius?, spin?: 32, tilt?: -14, separator?: "  ·  ", band?: true, start?, size?: 72, color?, x?, y?})',
    flat: 'Same: the band\'s faces are solid shades (hard facets), no gloss.',
    seconds: 4, demo: (t, env) => ground('bg', env, 'light', [ribbon3d({text: 'Build faster', t, env, size: 72})])},
  {id: 'line-reveal', n: 70, name: 'Masked line reveal', group: 'type',
    what: 'The main headline move: each line rises from behind a mask, one after another (emphasized decelerate, about 120 ms apart), and can rise out again the same way. Lines of 6 words or fewer read best.',
    call: 'lineReveal({lines: string[], t, env, start?: 0, stagger?: ms(120), riseDur?: dur("long2"), out?: seconds, outDur?: dur("medium4"), size?, color?, weight?: 700, body?, x?, y?, align?})',
    flat: 'Same: solid type in the brand\'s display font, a hard mask edge.',
    seconds: 3.2, demo: (t, env) => ground('bg', env, 'light', [lineReveal({lines: ['Every call reviewed.', 'Every answer found.', 'In one place.'], t, env, start: 0.15, out: 2.4, size: 112})])},
];
