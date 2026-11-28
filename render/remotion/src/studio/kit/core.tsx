/**
 * Shared foundations of the kit: the design system's palette, the type scale, eases, the frame clock and the
 * anime.js timeline hook. Every component takes its colours and fonts from the workspace's design system
 * (useBrand), so a building block never carries a look of its own.
 */
import React, {createContext, useContext, useMemo} from 'react';
import {Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {createTimeline, type Timeline} from 'animejs';
import {useBrand, useHasScene, useSceneInfo, useStudio} from '../runtime';

/** Eases: `settle` for arrivals, `glide` for camera moves, `rush` for exits that accelerate away. */
export const settle = Easing.bezier(0.16, 1, 0.3, 1);
export const glide = Easing.bezier(0.65, 0, 0.35, 1);
export const rush = Easing.bezier(0.7, 0, 0.84, 0);
/** Older names of the same eases. */
export const easeOut = settle;
export const easeInOut = glide;
/** Clamp both ends of an interpolation. */
export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 0→1 over `frames` starting at `at`, eased (clamped). */
export function progress(frame: number, at: number, frames = 16, easing = settle): number {
  return interpolate(frame - at, [0, Math.max(1, frames)], [0, 1], {...clamp, easing});
}

/** 0→1 between two frames with an ease (clamped). */
export function ramp(frame: number, a: number, b: number, ease = settle): number {
  return interpolate(frame, [a, Math.max(a + 1, b)], [0, 1], {...clamp, easing: ease});
}

/** A spring 0→1 from `at` (overshoots a little: things land with weight). */
export function pop(frame: number, fps: number, at: number, stiffness = 260, damping = 18): number {
  return spring({frame: frame - at, fps, config: {stiffness, damping, mass: 0.7}});
}

/** The same spring as a hook (current frame). */
export function useSpring(at: number, stiffness = 260, damping = 18): number {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return pop(f, fps, at, stiffness, damping);
}

/**
 * Apple-style springs: described by `response` (seconds to settle, roughly) and `damping` (1 = critically damped, no
 * bounce; 0.85 = a hint of settle). 0→1 from `at`. Use SPRINGS presets: `ui` for interface pieces, `hero` for big
 * product and type moves, `snap` for quick beats.
 */
export type SpringFeel = {response: number; damping: number};
export const SPRINGS = {
  ui: {response: 0.45, damping: 0.9},
  hero: {response: 0.8, damping: 0.95},
  snap: {response: 0.28, damping: 0.86},
  soft: {response: 1.1, damping: 1},
} satisfies Record<string, SpringFeel>;
export function appleSpring(frame: number, fps: number, at: number, feel: SpringFeel = SPRINGS.ui): number {
  const omega = (2 * Math.PI) / Math.max(0.05, feel.response);
  return spring({frame: frame - at, fps, config: {mass: 1, stiffness: omega * omega, damping: 2 * Math.max(0.1, feel.damping) * omega, overshootClamping: feel.damping >= 1}});
}
/** appleSpring as a hook (current frame). */
export function useAppleSpring(at: number, feel: SpringFeel = SPRINGS.ui): number {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return appleSpring(f, fps, at, feel);
}
/** Expo-out: a fast start and a long, quiet tail (big camera and hero moves). */
export const expoOut = Easing.bezier(0.16, 1, 0.3, 1);

/** Seconds → frames at the film's fps. */
export function useSec(): (seconds: number) => number {
  const {fps} = useVideoConfig();
  return (s: number) => Math.round(s * fps);
}

/** `#rgb` / `#rrggbb` with alpha (other colour strings are returned unchanged). */
export function hexA(hex: string, alpha: number): string {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(hex || '').trim());
  if (!m) return hex;
  const h = m[1].length === 3 ? m[1].split('').map((c) => c + c).join('') : m[1];
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

function luminance(hex: string): number | null {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(hex || '').trim());
  if (!m) return null;
  const h = m[1].length === 3 ? m[1].split('').map((c) => c + c).join('') : m[1];
  const n = parseInt(h, 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

/** WCAG contrast ratio of two hex colours (1 when either is not hex). */
export function contrast(a: string, b: string): number {
  const la = luminance(a);
  const lb = luminance(b);
  if (la === null || lb === null) return 1;
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** Text colour for a filled shape: the design system's ink or white, whichever reads better on `fill`. */
export function onFill(fill: string, ink = '#111111'): string {
  return contrast(fill, '#FFFFFF') >= contrast(fill, ink) ? '#FFFFFF' : ink;
}

/** Tones of status-coloured elements. */
export type Tone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'problem' | 'product';

/** The design system's palette with neutral fallbacks, plus font stacks and the corner radius. */
export function usePalette() {
  const b = useBrand() || {};
  const primary = b.primary || '#3A5BD9';
  const deep = b.deep || '#16192B';
  const ink = b.ink || deep;
  const surface = b.surface || '#F4F5F8';
  const background = b.background || '#FFFFFF';
  const accent = b.accent || primary;
  const muted = b.muted || '#5F6470';
  const soft = b.soft || b.primary_soft || hexA(primary, 0.1);
  const soft2 = b.soft2 || hexA(primary, 0.2);
  const line = b.line || hexA(ink, 0.14);
  const success = b.success || '#1E9E5A';
  const warning = b.warning || '#E8A317';
  const danger = b.danger || '#D93636';
  // A brand family is always followed by a sans-serif stack, so a missing font never falls back to a serif.
  const stack = (family?: string) => (family ? `"${String(family).replace(/"/g, '')}", Inter, "Helvetica Neue", Arial, sans-serif` : 'Inter, "Helvetica Neue", Arial, sans-serif');
  const tone = (t: Tone | string = 'primary'): string => ({neutral: muted, primary, product: primary, success, warning, danger, problem: danger} as Record<string, string>)[t] || primary;
  // The brand's effect rules (design system `effects`): what may appear on screen. Defaults allow everything.
  const e = b.effects || {};
  const fx = {gradients: e.gradients !== false, shadows: String(e.shadows || 'soft') as 'none' | 'dialogs' | 'soft' | 'rich',
    upper: (e.label_case || 'upper') !== 'sentence', accentUi: (e.accent || 'any') !== 'brand-only'};
  return {primary, deep, ink, surface, background, accent, muted, soft, soft2, line, success, warning, danger, tone, fx,
    display: stack(b.display_family || b.display), body: stack(b.body_family || b.body), mono: 'ui-monospace, "SF Mono", Menlo, monospace',
    radius: Number(b.radius ?? 18)};
}
export type Palette = ReturnType<typeof usePalette>;

/**
 * The type scale at 1080p (the short side of the frame, landscape or portrait). Nothing on screen is smaller than
 * `min` (32 px); captions are 44-56 px; headlines 96-140 px. Every kit text component uses these roles.
 */
export const TYPE = {
  display: {size: 140, weight: 800, lineHeight: 1.0, tracking: '-0.045em', face: 'display'},
  headline: {size: 108, weight: 800, lineHeight: 1.02, tracking: '-0.04em', face: 'display'},
  title: {size: 72, weight: 700, lineHeight: 1.08, tracking: '-0.025em', face: 'display'},
  lead: {size: 56, weight: 600, lineHeight: 1.15, tracking: '-0.015em', face: 'body'},
  caption: {size: 48, weight: 600, lineHeight: 1.2, tracking: '-0.005em', face: 'body'},
  body: {size: 40, weight: 500, lineHeight: 1.3, tracking: '0em', face: 'body'},
  label: {size: 34, weight: 600, lineHeight: 1.2, tracking: '0em', face: 'body'},
  small: {size: 32, weight: 500, lineHeight: 1.25, tracking: '0.01em', face: 'body'},
  min: 32,
} as const;
export type TypeRole = Exclude<keyof typeof TYPE, 'min'>;

/** A drop shadow only when the brand allows shadows on this kind of element ('surface' panels, or 'dialog'). */
export function dropShadow(p: {fx: {shadows: string}}, css: string, kind: 'surface' | 'dialog' = 'surface'): string | undefined {
  const s = p.fx.shadows;
  if (s === 'none') return undefined;
  if (s === 'dialogs' && kind !== 'dialog') return undefined;
  return css;
}

/** CSS for a type role in the design system's fonts (size may be raised, never lowered below TYPE.min). */
export function typeStyle(p: Palette, role: TypeRole | string, size?: number): React.CSSProperties {
  const t = TYPE[(role in TYPE && role !== 'min' ? role : 'body') as TypeRole];
  return {fontFamily: t.face === 'display' ? p.display : p.body, fontSize: Math.max(TYPE.min, size ?? t.size), fontWeight: t.weight,
    lineHeight: t.lineHeight, letterSpacing: t.tracking};
}

/**
 * The frame clock. `local` = useCurrentFrame() (frames of the innermost Sequence), `abs` = the composition frame,
 * `offset` = abs - local (add it to a local frame to get an absolute one), `scene` = the scene id, `sceneFrame` =
 * frames since the scene's start (from the SceneProvider; the local frame without one).
 */
export function useClock() {
  const local = useCurrentFrame();
  const studio = useStudio();
  const info = useSceneInfo();
  const hasScene = useHasScene();
  const offset = studio.frame - local;
  return {local, abs: studio.frame, offset, check: studio.check, scene: info.id, sceneFrom: hasScene ? info.from : offset,
    sceneFrame: hasScene ? studio.frame - info.from : local};
}

/**
 * An anime.js timeline driven by Remotion's frame: created PAUSED once (rebuilt when `deps` change) and seeked to
 * (frame / fps) × 1000 ms on every render, so every frame renders the same way in any order. `build` adds tweens
 * on plain objects it creates and returns; read the returned values in styles. Times are in ms on the timeline.
 *   const v = useTimeline((tl) => { const o = {x: 0, s: 0.8}; tl.add(o, {x: 400, s: 1, duration: 600, ease: 'outExpo'}); return o; }, []);
 */
export function useTimeline<T>(build: (tl: Timeline) => T, deps: React.DependencyList = []): T {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const made = useMemo(() => {
    const tl = createTimeline({autoplay: false});
    const values = build(tl);
    return {tl, values};
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  made.tl.seek(Math.max(0, (f / fps) * 1000));
  return made.values;
}

const InkContext = createContext<{ink: string; muted: string} | null>(null);
/**
 * Declares the fill that the children sit on: kit text inside picks a readable ink for it (Shot, Window, Card and
 * the caption plate do this themselves). Use it around your own coloured panels.
 */
export const OnSurface: React.FC<{fill: string; children?: React.ReactNode}> = ({fill, children}) => {
  const p = usePalette();
  const ink = contrast(fill, p.ink) >= 4.5 ? p.ink : onFill(fill, p.ink);
  const muted = ink === p.ink ? (contrast(fill, p.muted) >= 4.5 ? p.muted : p.ink) : hexA(ink, 0.78);
  return <InkContext.Provider value={{ink, muted}}>{children}</InkContext.Provider>;
};
/** The readable text colours (ink, muted) for the surface the component sits on (design system ink by default). */
export function useInk(): {ink: string; muted: string} {
  const p = usePalette();
  return useContext(InkContext) || {ink: p.ink, muted: p.muted};
}

/** A full-frame absolute layer. */
export const Fill: React.FC<{style?: React.CSSProperties; children?: React.ReactNode}> = ({style, children}) => (
  <div style={{position: 'absolute', inset: 0, ...style}}>{children}</div>
);

/** A stable slug of a text, for check ids. */
export function slug(text: string): string {
  return String(text || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 32);
}
