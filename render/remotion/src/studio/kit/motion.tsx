/**
 * Motion pieces in the manner of Apple keynotes and product films: springs, continuous camera, big type revealed line
 * by line, shared-element morphs, zoom-through, exploded UI and device turns. Capabilities, never a house style: use,
 * blend or ignore them per shot. All motion comes from the frame; nothing blurs unless the design system allows it.
 */
import React, {createContext, useContext, useRef} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {appleSpring, clamp, expoOut, glide, rush, SPRINGS, typeStyle, usePalette, type SpringFeel, type TypeRole} from './core';
import {checkAttr, useMeasure} from './check';
import {interpolate} from 'remotion';

export type Box = {x: number; y: number; w: number; h: number};

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40);

/**
 * A floor of movement under a shot (0.5-1%), never the shot's motion: launch films move with punch-ins on beats
 * (PunchIn). `push` = scale gained over `frames` (0.01 = 1%), `x`/`y`
 * = px travelled over `frames`; `origin` = where the camera aims (composition px). Wrap a shot's content in it.
 */
export const Drift: React.FC<{push?: number; x?: number; y?: number; frames?: number; from?: number; origin?: [number, number]; children: React.ReactNode;
  style?: React.CSSProperties}> = ({push = 0.01, x = 0, y = 0, frames = 150, from = 0, origin = [960, 540], children, style}) => {
  const f = useCurrentFrame();
  // ease in-out sine over the shot, then keeps going gently (never stops dead at the end of the range)
  const t = Math.max(0, f - from) / Math.max(1, frames);
  const k = t <= 1 ? 0.5 - Math.cos(Math.PI * t) / 2 : 1 + (t - 1) * 0.5;
  return (
    <div style={{position: 'absolute', inset: 0, transformOrigin: `${origin[0]}px ${origin[1]}px`,
      transform: `translate(${x * k}px, ${y * k}px) scale(${1 + push * k})`, ...style}}>{children}</div>
  );
};

/**
 * Big type, one idea: each line rises through its own mask, scaling from 1.04 to 1 on a hero spring, lines staggered.
 * `lines` = an array (or text split on '\n'); `accent` words take the brand colour.
 */
export const LineReveal: React.FC<{lines: string[] | string; at: number; stagger?: number; role?: TypeRole; size?: number; color?: string; accent?: string[];
  accentColor?: string; align?: 'left' | 'center' | 'right'; feel?: SpringFeel; exitAt?: number; style?: React.CSSProperties}> = (
  {lines, at, stagger = 4, role = 'display', size, color, accent = [], accentColor, align = 'center', feel = SPRINGS.hero, exitAt, style}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const list = Array.isArray(lines) ? lines : String(lines).split('\n');
  const text = list.join(' ');
  const hot = new Set(accent.map((w) => w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')));
  const gone = exitAt !== undefined ? appleSpring(f, fps, exitAt, SPRINGS.snap) : 0;
  useMeasure(ref, 'text', `LineReveal:${slug(text)}`, text, f >= at && gone < 0.5);
  const t = typeStyle(p, role, size);
  return (
    <div ref={ref} {...checkAttr} style={{...t, display: 'flex', flexDirection: 'column', alignItems: align === 'center' ? 'center' : align === 'right' ? 'flex-end' : 'flex-start', ...style}}>
      {list.map((line, i) => {
        const k = appleSpring(f, fps, at + i * stagger, feel);
        const out = gone;
        return (
          <div key={i} style={{overflow: 'hidden', paddingBottom: '0.08em', marginBottom: '-0.04em'}}>
            <div style={{...t, color: color || p.ink, textAlign: align, whiteSpace: 'pre', transformOrigin: '50% 100%',
              transform: `translateY(${(1 - k) * 105 - out * 105}%) scale(${lerp(1.04, 1, k)})`, opacity: Math.min(1, k * 1.6) * (1 - out)}}>
              {line.split(/(\s+)/).map((w, j) => hot.has(w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ''))
                ? <span key={j} style={{color: accentColor || p.primary}}>{w}</span> : <span key={j}>{w}</span>)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

/**
 * Words replacing one another in the same spot on the beat: each rises in through a mask while the one before leaves
 * upward. `words` = [{text, at}] in order.
 */
export const WordSwap: React.FC<{words: {text: string; at: number}[]; role?: TypeRole; size?: number; color?: string; align?: 'left' | 'center' | 'right';
  style?: React.CSSProperties}> = ({words, role = 'display', size, color, align = 'center', style}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const t = typeStyle(p, role, size);
  const current = words.filter((w) => w.at <= f).pop();
  useMeasure(ref, 'text', `WordSwap:${slug(current?.text || '')}`, current?.text || ' ', !!current);
  return (
    <div ref={ref} {...checkAttr} style={{position: 'relative', overflow: 'hidden', ...t, color: color || p.ink, textAlign: align, ...style}}>
      <span style={{visibility: 'hidden', whiteSpace: 'pre'}}>{words.reduce((a, w) => (w.text.length > a.length ? w.text : a), '')}</span>
      {words.map((w, i) => {
        const inK = appleSpring(f, fps, w.at, SPRINGS.snap);
        const next = words[i + 1];
        const outK = next ? appleSpring(f, fps, next.at, SPRINGS.snap) : 0;
        if (f < w.at || outK >= 1) return null;
        return (
          <span key={i} style={{position: 'absolute', left: 0, right: 0, top: 0, whiteSpace: 'pre',
            transform: `translateY(${(1 - inK) * 100 - outK * 100}%)`, opacity: Math.min(1, inK * 1.5) * (1 - outK)}}>{w.text}</span>
        );
      })}
    </div>
  );
};

/**
 * Shared-element morph: content laid out at `to` is revealed through a rounded rectangle that grows from the `from` box
 * (the element the last shot ended on) to `to` on a hero spring, corner radius easing from `radiusFrom` to `radiusTo`.
 * `fill` = the element's own colour, shown while the shape travels and faded as the content arrives.
 */
export const HeroMorph: React.FC<{from: Box; to: Box; at?: number; feel?: SpringFeel; radiusFrom?: number; radiusTo?: number; fill?: string;
  children?: React.ReactNode}> = ({from, to, at = 0, feel = SPRINGS.hero, radiusFrom, radiusTo = 0, fill, children}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = usePalette();
  const k = appleSpring(f, fps, at, feel);
  const x = lerp(from.x, to.x, k), y = lerp(from.y, to.y, k), w = lerp(from.w, to.w, k), h = lerp(from.h, to.h, k);
  const r = lerp(radiusFrom ?? p.radius, radiusTo, k);
  const inset = `inset(${y - to.y}px ${to.x + to.w - (x + w)}px ${to.y + to.h - (y + h)}px ${x - to.x}px round ${r}px)`;
  const contentIn = interpolate(k, [0.35, 0.8], [0, 1], clamp);
  return (
    <div style={{position: 'absolute', left: to.x, top: to.y, width: to.w, height: to.h, clipPath: inset}}>
      {fill ? <div style={{position: 'absolute', inset: 0, background: fill, opacity: 1 - contentIn}} /> : null}
      <div style={{position: 'absolute', inset: 0, opacity: fill ? contentIn : 1}}>{children}</div>
    </div>
  );
};

/**
 * Zoom-through: `mode="in"` dives the camera into `point` (scale up to `depth`, accelerating, fading at the very end) –
 * use it at the end of a shot; `mode="out"` arrives from it (starts `depth`× smaller-looking: scale 1.25→1 out of the
 * point) at the start of the next.
 */
export const ZoomThrough: React.FC<{mode?: 'in' | 'out'; point?: [number, number]; at: number; frames?: number; depth?: number; children: React.ReactNode}> = (
  {mode = 'in', point = [960, 540], at, frames = 12, depth = 6, children}) => {
  const f = useCurrentFrame();
  const t = interpolate(f - at, [0, Math.max(1, frames)], [0, 1], clamp);
  const s = mode === 'in' ? lerp(1, depth, rush(t)) : lerp(1.25, 1, expoOut(t));
  const o = mode === 'in' ? interpolate(t, [0.7, 1], [1, 0], clamp) : interpolate(t, [0, 0.35], [0, 1], clamp);
  return (
    <div style={{position: 'absolute', inset: 0, transformOrigin: `${point[0]}px ${point[1]}px`, transform: `scale(${s})`, opacity: o}}>{children}</div>
  );
};

/**
 * Exploded UI: a rebuilt screen's layers separate in depth (each layer `gap` px nearer), the stack turns a few degrees
 * (rx, ry), holds, then reassembles flat. `layers` render absolutely inside a `width`×`height` box at (x, y); the
 * first layer is the back. Shows what is inside a feature without a walkthrough.
 */
export const ExplodedUI: React.FC<{layers: React.ReactNode[]; x: number; y: number; width: number; height: number; at: number; hold?: number; gap?: number;
  rx?: number; ry?: number; perspective?: number}> = ({layers, x, y, width, height, at, hold = 45, gap = 140, rx = 18, ry = -22, perspective = 2400}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = usePalette();
  const k = appleSpring(f, fps, at, SPRINGS.hero) - appleSpring(f, fps, at + hold, SPRINGS.hero);
  return (
    <div style={{position: 'absolute', left: x, top: y, width, height, perspective, perspectiveOrigin: '50% 40%'}}>
      <div style={{position: 'absolute', inset: 0, transformStyle: 'preserve-3d', transform: `rotateX(${rx * k}deg) rotateY(${ry * k}deg)`}}>
        {layers.map((layer, i) => (
          <div key={i} style={{position: 'absolute', inset: 0, transformStyle: 'preserve-3d', transform: `translateZ(${i * gap * k}px)`,
            outline: k > 0.02 && i > 0 ? `1px solid ${p.line}` : undefined}}>{layer}</div>
        ))}
      </div>
    </div>
  );
};

/**
 * Device turn: the product arrives tilted in perspective and settles flat as the camera lands (a hero spring from `at`).
 * `from` = the starting turn (degrees), lift (z px) and scale.
 */
export const DeviceTurn: React.FC<{at?: number; from?: {rx?: number; ry?: number; rz?: number; z?: number; scale?: number}; feel?: SpringFeel; perspective?: number;
  origin?: [number, number]; children: React.ReactNode}> = ({at = 0, from = {rx: 24, ry: -18, rz: 4, z: -300, scale: 0.92}, feel = SPRINGS.hero, perspective = 2200,
  origin = [960, 540], children}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const k = appleSpring(f, fps, at, feel);
  const m = 1 - k;
  return (
    <div style={{position: 'absolute', inset: 0, perspective, perspectiveOrigin: `${origin[0]}px ${origin[1]}px`}}>
      <div style={{position: 'absolute', inset: 0, transformOrigin: `${origin[0]}px ${origin[1]}px`,
        transform: `translateZ(${(from.z ?? 0) * m}px) rotateX(${(from.rx ?? 0) * m}deg) rotateY(${(from.ry ?? 0) * m}deg) rotateZ(${(from.rz ?? 0) * m}deg) scale(${lerp(from.scale ?? 1, 1, k)})`,
        opacity: Math.min(1, k * 2.5)}}>{children}</div>
    </div>
  );
};


/** The camera state after a series of moves: each eases in and out over `frames` to its target, then holds. */
export function punchState(f: number, at: number[], frames: number, targets: {s: number; x: number; y: number}[]): {s: number; x: number; y: number} {
  let cur = {s: 1, x: 0, y: 0};
  for (let i = 0; i < at.length; i++) {
    if (f < at[i]) break;
    const t = interpolate(f - at[i], [0, Math.max(1, frames)], [0, 1], clamp);
    const k = glide(t);
    const goal = targets[i % targets.length];
    const next = {s: lerp(cur.s, goal.s, k), x: lerp(cur.x, goal.x, k), y: lerp(cur.y, goal.y, k)};
    if (t < 1) return next;
    cur = goal;
  }
  return cur;
}

/** Camera moves a shot keeps: each starts after the one before has finished, plus `minHoldSeconds` of hold when the
 *  caller wants one (none by default: pacing is the film's own). */
export function spacedMoves(at: number[], frames: number, fps = 30, minHoldSeconds = 0): number[] {
  const out: number[] = [];
  for (const f of [...at].sort((a, b) => a - b)) {
    if (!out.length || f - out[out.length - 1] >= frames + Math.round(minHoldSeconds * fps)) out.push(f);
  }
  return out;
}

const ReframeContext = createContext<{s: number; ox: number; oy: number} | null>(null);
/** The shell's reframe on this frame (Caption reads it to stay where it is). */
export function useReframe() {
  return useContext(ReframeContext);
}

/** Progressive framings: each move goes tighter or to a new region, never back out (no in-and-out bouncing). */
function progressive(count: number, scale: number, origins: [number, number][]): {s: number; x: number; y: number}[] {
  return Array.from({length: count}, (_, i) => {
    const s = 1 + (scale - 1) * Math.min(1, (i + 1) / Math.max(1, Math.min(count, 2)));
    const o = origins[i % origins.length];
    return {s, x: (960 - o[0]) * (s - 1), y: (540 - o[1]) * (s - 1)};
  });
}

/**
 * Punch-in camera: on the given beat frames, a move eased in and out (`frames`, 12-18) to a tighter framing or a new
 * region, then held. Moves closer than the move plus 1.5 s are dropped, so the camera never jitters on every beat.
 */
export const PunchIn: React.FC<{at: number[]; scale?: number; frames?: number; origins?: [number, number][]; minHold?: number; children: React.ReactNode}> = (
  {at, scale = 1.12, frames = 14, origins = [[960, 540]], minHold = 0, children}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const moves = spacedMoves(at, Math.max(12, frames), fps, minHold);
  const c = punchState(f, moves, Math.max(12, frames), progressive(moves.length, scale, origins));
  return <div style={{position: 'absolute', inset: 0, transformOrigin: '960px 540px', transform: `translate(${c.x}px, ${c.y}px) scale(${c.s})`}}>{children}</div>;
};

/**
 * A progressive reframe of a shot at the frames given (a scene may use it; the pipeline adds none), eased in and out
 * over 16 frames, always tighter or to a new region, then held. Captions stay put (they read the context).
 */
export const Reframe: React.FC<{frames?: number[]; children: React.ReactNode}> = ({frames = [], children}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const moves = spacedMoves(frames, 16, fps);
  if (!moves.length) return <>{children}</>;
  const c = punchState(f, moves, 16, progressive(moves.length, 1.08, [[920, 520], [1000, 540], [960, 500]]));
  // translate(x,y) scale(s) about the centre = scale(s) about the point O where O - centre = -(x, y)/(s - 1)
  const ox = c.s !== 1 ? 960 - c.x / (c.s - 1) : 960;
  const oy = c.s !== 1 ? 540 - c.y / (c.s - 1) : 540;
  return (
    <ReframeContext.Provider value={{s: c.s, ox, oy}}>
      <div style={{position: 'absolute', inset: 0, transformOrigin: '960px 540px', transform: `translate(${c.x}px, ${c.y}px) scale(${c.s})`}}>{children}</div>
    </ReframeContext.Provider>
  );
};
