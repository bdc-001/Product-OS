/**
 * fx motion tokens: the easings, durations, stagger and settle spring every launch piece moves with (Material 3 motion,
 * stretched for film). Pure numbers and functions, no imports, so core.ts and Remotion scenes can both read them
 * (`fx.easing.standard`, `motionTokens.dur('long2')`).
 *
 * Film is watched at a distance, never touched: durations take `FILM_STRETCH` (1.3x) so UI-scale timings read on a big
 * screen while keeping their relative lengths.
 */

// ------------------------------------------------------------------ easing

/** One cubic Bézier segment from (x0, y0) to (x3, y3) as a function of x (x must rise along it): x -> y. Exact: Newton's
 *  method on x(t), falling back to bisection where the slope is too flat. */
function segment(x0: number, y0: number, x1: number, y1: number, x2: number, y2: number, x3: number, y3: number): (x: number) => number {
  const cx = 3 * (x1 - x0);
  const bx = 3 * (x2 - x1) - cx;
  const ax = x3 - x0 - cx - bx;
  const cy = 3 * (y1 - y0);
  const by = 3 * (y2 - y1) - cy;
  const ay = y3 - y0 - cy - by;
  const sx = (t: number) => x0 + ((ax * t + bx) * t + cx) * t;
  const sy = (t: number) => y0 + ((ay * t + by) * t + cy) * t;
  const dx = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
  const span = x3 - x0 || 1;
  return (x: number) => {
    let t = (x - x0) / span;
    for (let i = 0; i < 8; i++) {
      const err = sx(t) - x;
      if (Math.abs(err) < 1e-7) return sy(t);
      const d = dx(t);
      if (Math.abs(d) < 1e-6) break;
      t -= err / d;
      if (t < 0 || t > 1) break;
    }
    let lo = 0;
    let hi = 1;
    t = Math.min(1, Math.max(0, (x - x0) / span));
    for (let i = 0; i < 48; i++) {
      const v = sx(t);
      if (Math.abs(v - x) < 1e-7) break;
      if (v < x) lo = t;
      else hi = t;
      t = (lo + hi) / 2;
    }
    return sy(t);
  };
}

/** A cubic-bezier(x1, y1, x2, y2) timing function as CSS defines it: k (0..1 time) -> eased progress (0 and 1 exact). */
export function cubicBezier(x1: number, y1: number, x2: number, y2: number): (k: number) => number {
  const f = segment(0, 0, x1, y1, x2, y2, 1, 1);
  return (k: number) => (!(k > 0) ? 0 : k >= 1 ? 1 : f(k));
}

/** The control points of the three motion easings (x1, y1, x2, y2), as in CSS `cubic-bezier(...)`. */
export const BEZIER = {
  /** Most movement on screen (things that start and end on screen). */
  standard: [0.2, 0, 0, 1] as const,
  /** Things entering: hero cards, headlines, the reveal (fast start, long soft landing). */
  emphasizedDecelerate: [0.05, 0.7, 0.1, 1] as const,
  /** Things leaving (gathers speed, exits at full speed). */
  emphasizedAccelerate: [0.3, 0, 0.8, 0.15] as const,
};

/** Material's emphasized easing (a two-segment path: slow start, quick middle, long soft landing), for container
 *  transforms that start and end on screen: a card or a screen growing to fill the frame. */
export const EMPHASIZED_PATH = [[0, 0, 0.05, 0, 0.133333, 0.06, 0.166666, 0.4], [0.166666, 0.4, 0.208333, 0.82, 0.25, 1, 1, 1]] as const;
const emphasizedA = segment(...EMPHASIZED_PATH[0]);
const emphasizedB = segment(...EMPHASIZED_PATH[1]);

/** The motion easings as functions (k 0..1 -> progress 0..1); also on core's `ease`. */
export const easing = {
  /** cubic-bezier(0.2, 0, 0, 1): most movement. */
  standard: cubicBezier(...BEZIER.standard),
  /** cubic-bezier(0.05, 0.7, 0.1, 1): entering. */
  emphasizedDecelerate: cubicBezier(...BEZIER.emphasizedDecelerate),
  /** cubic-bezier(0.3, 0, 0.8, 0.15): leaving. */
  emphasizedAccelerate: cubicBezier(...BEZIER.emphasizedAccelerate),
  /** Material's emphasized path: container transforms (a card, field or screen becoming the frame). */
  emphasized: (k: number) => (!(k > 0) ? 0 : k >= 1 ? 1 : k < EMPHASIZED_PATH[1][0] ? emphasizedA(k) : emphasizedB(k)),
};

// ------------------------------------------------------------------ durations

/** Material's duration scale in milliseconds (before the film stretch). */
export const DURATION = {
  /** 50 ms: a colour or opacity flick. */
  short1: 50,
  /** 100 ms: a tiny state change. */
  short2: 100,
  /** 150 ms: a press. */
  short3: 150,
  /** 200 ms: a small fade. */
  short4: 200,
  /** 250 ms: a small UI move. */
  medium1: 250,
  /** 300 ms: small UI (a chip, a check, a card's rise): the default for UI pieces. */
  medium2: 300,
  /** 350 ms: a larger UI move. */
  medium3: 350,
  /** 400 ms: a panel or list change. */
  medium4: 400,
  /** 450 ms: a scene-level move. */
  long1: 450,
  /** 500 ms: container transforms, a headline line rising. */
  long2: 500,
  /** 550 ms: container transforms. */
  long3: 550,
  /** 600 ms: the reveal, a container filling the frame (650 ms with emphasized easing is the high-emphasis example). */
  long4: 600,
  /** 700 ms: a long camera move. */
  extraLong1: 700,
  /** 800 ms: a long camera move. */
  extraLong2: 800,
  /** 900 ms: a slow, deliberate move. */
  extraLong3: 900,
  /** 1000 ms: the slowest move. */
  extraLong4: 1000,
};
export type DurationName = keyof typeof DURATION;

/** How much longer motion runs on film than on a touch screen (allowed 1.2-1.5). */
export const FILM_STRETCH = 1.3;
/** The allowed range of the film stretch (values outside it are clamped). */
export const FILM_STRETCH_RANGE = [1.2, 1.5] as const;

const stretchOf = (stretch: number) => Math.min(FILM_STRETCH_RANGE[1], Math.max(FILM_STRETCH_RANGE[0], stretch));

/** A duration in seconds with the film stretch applied (`dur('long2')` = 0.65 s at 1.3x); relative timings are kept. */
export const dur = (name: DurationName, stretch: number = FILM_STRETCH) => (DURATION[name] / 1000) * stretchOf(stretch);

/** Seconds for a raw millisecond value with the film stretch (for timings between two named steps, e.g. 650 ms). */
export const ms = (value: number, stretch: number = FILM_STRETCH) => (value / 1000) * stretchOf(stretch);

// ------------------------------------------------------------------ stagger

/** Seconds between items that arrive one after another (40 ms, inside the 30-50 ms band), before the stretch. */
export const STAGGER = 0.04;
/** The stagger step in seconds with the film stretch applied (0.052 s at 1.3x). */
export const staggerStep = (stretch: number = FILM_STRETCH) => STAGGER * stretchOf(stretch);
/** The start of item `i` in a staggered group: `start + i * staggerStep()`. */
export const staggerAt = (i: number, start = 0, stretch: number = FILM_STRETCH) => start + i * staggerStep(stretch);

// ------------------------------------------------------------------ settle spring

/** The settle spring: critically damped in practice (damping 0.95, under 0.1% overshoot), done in about 0.45 s. */
export const SETTLE = {frequency: 1.6, damping: 0.95};

/** The settle spring from 0 to 1 at `t` seconds after it starts (closed form: any frame alone). For pieces that move on
 *  springs: arrives without a bounce. */
export function settle(t: number, {frequency = SETTLE.frequency, damping = SETTLE.damping}: {frequency?: number; damping?: number} = {}): number {
  if (t <= 0) return 0;
  const w = 2 * Math.PI * frequency;
  if (damping >= 1) return 1 - (1 + w * t) * Math.exp(-w * t);
  const wd = w * Math.sqrt(1 - damping * damping);
  return 1 - Math.exp(-damping * w * t) * (Math.cos(wd * t) + ((damping * w) / wd) * Math.sin(wd * t));
}
