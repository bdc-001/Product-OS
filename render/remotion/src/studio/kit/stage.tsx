/** The stage: scene wrapper, camera rig, parallax, safe frame, wipes and grading. */
import React, {createContext, useContext, useRef} from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {checkAttr, useMeasure} from './check';
import {clamp, glide, OnSurface, rush, settle, usePalette} from './core';

/** Safe margins: 6% of each side of the frame. */
export function useSafe() {
  const {width, height} = useVideoConfig();
  return {mx: Math.round(width * 0.06), my: Math.round(height * 0.06), width, height};
}

/**
 * An optional scene wrapper: a background and a transition. Defaults are neutral (a flat background in the design
 * system's colour and a hard cut); transition 'fade' or 'slide' (a push up) when a cut needs to breathe.
 */
export const Shot: React.FC<{frames: number; tone?: 'light' | 'dark' | 'surface'; transition?: 'none' | 'fade' | 'slide'; backdrop?: 'plain' | 'none'; children: React.ReactNode}> = ({frames, tone = 'light', transition = 'none', backdrop = 'plain', children}) => {
  const p = usePalette();
  const f = useCurrentFrame();
  const enter = transition === 'none' ? 1 : interpolate(f, [0, 10], [0, 1], {...clamp, easing: settle});
  const leave = transition === 'none' ? 0 : interpolate(f, [frames - 8, frames], [0, 1], clamp);
  const style: React.CSSProperties = transition === 'slide'
    ? {opacity: Math.min(1, enter * 1.5) * (1 - leave), transform: `translateY(${(1 - enter) * 60 - leave * 60}px)`}
    : {opacity: enter * (1 - leave)};
  const bg = tone === 'dark' ? p.deep : tone === 'surface' ? p.surface : p.background;
  return (
    <AbsoluteFill>
      {backdrop === 'plain' ? <AbsoluteFill style={{background: bg}} /> : null}
      <AbsoluteFill style={style}><OnSurface fill={bg}>{children}</OnSurface></AbsoluteFill>
    </AbsoluteFill>
  );
};

/** Reveals its children with a moving mask (a wipe), from `from` side, starting at `at`. */
export const MaskWipe: React.FC<{at?: number; frames?: number; from?: 'left' | 'right' | 'top' | 'bottom'; children: React.ReactNode; style?: React.CSSProperties}> = ({at = 0, frames = 18, from = 'left', children, style}) => {
  const f = useCurrentFrame();
  const k = interpolate(f - at, [0, frames], [0, 100], {...clamp, easing: settle});
  const inset = {left: `0 ${100 - k}% 0 0`, right: `0 0 0 ${100 - k}%`, top: `0 0 ${100 - k}% 0`, bottom: `${100 - k}% 0 0 0`}[from];
  return <div style={{clipPath: `inset(${inset})`, ...style}}>{children}</div>;
};

export type CamKey = {f: number; x?: number; y?: number; s?: number; r?: number; ry?: number};

function cameraAt(keys: CamKey[], f: number, jolts: number[]) {
  const frames = keys.map((k) => k.f);
  const v = (name: keyof CamKey, d: number) => (keys.length < 2 ? Number(keys[0]?.[name] ?? d)
    : interpolate(f, frames, keys.map((k) => Number(k[name] ?? d)), {...clamp, easing: glide}));
  let jx = 0, jy = 0;
  for (const j of jolts) {
    const t = f - j;
    if (t >= 0 && t < 14) { const a = 12 * Math.exp(-t / 4); jx += a * Math.sin(t * 2.3); jy += a * Math.cos(t * 1.7) * 0.6; }
  }
  return {x: v('x', 0), y: v('y', 0), s: v('s', 1), r: v('r', 0), ry: v('ry', 0), jx, jy};
}

/**
 * The camera rig: keyframes (frames of the current Sequence) of pan x/y (px), scale s, roll r and yaw ry (deg),
 * glided between, plus jolts (a short decaying shake on impact frames). Give at least two keys so held shots stay
 * alive. Unclamped: it can show past the edge of its content. Text that must stay readable goes in SafeFrame's HUD.
 */
export const Camera: React.FC<{keys: CamKey[]; origin?: string; jolts?: number[]; children: React.ReactNode}> = ({keys, origin = '50% 50%', jolts = [], children}) => {
  const f = useCurrentFrame();
  const c = cameraAt(keys, f, jolts);
  return (
    <AbsoluteFill style={{perspective: 2400}}>
      <AbsoluteFill style={{transformOrigin: origin, transform: `translate(${c.x + c.jx}px, ${c.y + c.jy}px) scale(${c.s}) rotate(${c.r}deg) rotateY(${c.ry}deg)`}}>
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * A camera that can never show past its content, with a HUD that never moves. The content (children) is a
 * full-frame layer under a Camera whose moves are clamped: scale 1..maxScale (default 1.15), roll at most ±3° and
 * only as much as the scale covers, no yaw, and pan (jolts included) limited so the scaled content always covers
 * the frame. `hud` sits outside the camera inside the 6% safe margins: put headlines, captions and labels there so
 * camera moves never push text off screen.
 */
export const SafeFrame: React.FC<{keys: CamKey[]; jolts?: number[]; maxScale?: number; hud?: React.ReactNode; background?: string; children: React.ReactNode}> = ({keys, jolts = [], maxScale = 1.15, hud, background, children}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const {width: W, height: H} = useVideoConfig();
  const c = cameraAt(keys, f, jolts);
  const s = Math.min(Math.max(c.s, 1), Math.max(1, maxScale));
  const k = Math.max(W / H, H / W);
  const need = (deg: number) => Math.cos((Math.abs(deg) * Math.PI) / 180) + k * Math.sin((Math.abs(deg) * Math.PI) / 180);
  let r = Math.max(-3, Math.min(3, c.r));
  while (Math.abs(r) > 0.01 && need(r) > s) r *= 0.8;
  if (need(r) > s) r = 0;
  const spare = Math.max(0, s - need(r));
  const lx = (spare * W) / 2;
  const ly = (spare * H) / 2;
  const x = Math.max(-lx, Math.min(lx, c.x + c.jx));
  const y = Math.max(-ly, Math.min(ly, c.y + c.jy));
  return (
    <AbsoluteFill style={{background: background || p.background, overflow: 'hidden'}}>
      <OnSurface fill={background || p.background}>
        <AbsoluteFill style={{transformOrigin: '50% 50%', transform: `translate(${x}px, ${y}px) scale(${s}) rotate(${r}deg)`}}>{children}</AbsoluteFill>
        {hud ? <SafeArea>{hud}</SafeArea> : null}
      </OnSurface>
    </AbsoluteFill>
  );
};

const InsetContext = createContext(false);
/** True inside a SafeArea (the margins are already applied). */
export function useInSafeArea(): boolean {
  return useContext(InsetContext);
}

/** A full-frame box inset by the 6% safe margins: position text inside it. */
export const SafeArea: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => {
  const {mx, my} = useSafe();
  return <InsetContext.Provider value={true}><div style={{position: 'absolute', left: mx, right: mx, top: my, bottom: my, ...style}}>{children}</div></InsetContext.Provider>;
};

/** A parallax layer: shifts by `travel` × `depth` (near layers > 1 move more than far ones < 1). */
export const Layer: React.FC<{travel: number; depth: number; axis?: 'x' | 'y'; children: React.ReactNode; style?: React.CSSProperties}> = ({travel, depth, axis = 'x', children, style}) => (
  <AbsoluteFill style={{transform: axis === 'x' ? `translateX(${travel * depth}px)` : `translateY(${travel * depth}px)`, ...style}}>{children}</AbsoluteFill>
);

export type Rect = {x: number; y: number; w: number; h: number};

/**
 * A wipe that grows out of an element's box (`rect`, frame px) until it covers the frame: 'circle' grows a disc from
 * the box's centre, 'rect' grows the box itself (its corners open from the design system's radius to square).
 * `color` fills it (default primary); children are revealed inside it (the next shot). Pair with a whoosh on `at`.
 */
export const WipeFrom: React.FC<{rect: Rect; at: number; frames?: number; color?: string; shape?: 'circle' | 'rect'; children?: React.ReactNode}> = ({rect, at, frames = 18, color, shape = 'circle', children}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const {width: W, height: H} = useVideoConfig();
  const ref = useRef<HTMLDivElement>(null);
  const k = interpolate(f, [at, at + Math.max(1, frames)], [0, 1], {...clamp, easing: rush});
  const on = f >= at;
  const fill = color || p.primary;
  let box: Rect;
  let radius: number | string;
  let clipPath: string;
  if (shape === 'circle') {
    const cx = rect.x + rect.w / 2;
    const cy = rect.y + rect.h / 2;
    const r0 = Math.min(rect.w, rect.h) / 2;
    const far = Math.max(Math.hypot(cx, cy), Math.hypot(W - cx, cy), Math.hypot(cx, H - cy), Math.hypot(W - cx, H - cy));
    const r = r0 + (far - r0) * k;
    box = {x: cx - r, y: cy - r, w: 2 * r, h: 2 * r};
    radius = '50%';
    clipPath = `circle(${r}px at ${cx}px ${cy}px)`;
  } else {
    box = {x: rect.x * (1 - k), y: rect.y * (1 - k), w: rect.w + (W - rect.w) * k, h: rect.h + (H - rect.h) * k};
    radius = p.radius * (1 - k);
    clipPath = `inset(${box.y}px ${W - box.x - box.w}px ${H - box.y - box.h}px ${box.x}px round ${radius}px)`;
  }
  useMeasure(ref, 'opaque', 'WipeFrom', '', on);
  if (!on) return null;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div ref={ref} {...checkAttr} style={{position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, borderRadius: radius, background: fill}} />
      {children ? <AbsoluteFill style={{clipPath}}>{children}</AbsoluteFill> : null}
    </AbsoluteFill>
  );
};

/**
 * Desaturates and dims its children: the grade of a problem act. `amount` 0..1; give `to`, `at` and `frames` to move
 * the grade (e.g. colour returning when the product arrives).
 */
export const Grade: React.FC<{amount: number; to?: number; at?: number; frames?: number; children: React.ReactNode}> = ({amount, to, at = 0, frames = 20, children}) => {
  const f = useCurrentFrame();
  const a = to === undefined ? amount : interpolate(f, [at, at + Math.max(1, frames)], [amount, to], {...clamp, easing: glide});
  const g = Math.max(0, Math.min(1, a));
  return (
    <AbsoluteFill style={{filter: g > 0.001 ? `grayscale(${0.85 * g}) brightness(${1 - 0.22 * g}) contrast(${1 - 0.08 * g})` : undefined}}>{children}</AbsoluteFill>
  );
};
