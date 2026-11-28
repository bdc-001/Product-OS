/**
 * Hand-overs between transcript rows, rendered by the film shell (never by a scene): the outgoing scene plays on for the
 * transition's frames under the incoming one, and both are wrapped (Exit / Enter) so the cut is designed: a push, a whip,
 * a zoom-through, a mask or morph growing from the element the last shot ended on, a colour wipe; never an opacity
 * cross-fade (two busy scenes ghosting). A row's `into` names one (free text is mapped to the nearest kind; anything
 * else is a cut).
 */
import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {clamp, expoOut, glide, usePalette} from './core';
import type {Box as Rect} from './motion';

/** The element a shot hands over through (composition px), optionally with its own colour (`fill`). */
export type HandoverBox = Rect & {fill?: string};

export type HandoverKind = 'cut' | 'push' | 'push-up' | 'whip' | 'zoom-through' | 'mask-wipe' | 'morph' | 'colour-wipe';
export type Handover = {kind: HandoverKind; frames: number; note?: string};

/** Frames each kind overlaps the two scenes (at 30 fps). */
export const HANDOVER_FRAMES: Record<HandoverKind, number> = {
  cut: 0, whip: 10, push: 12, 'push-up': 12, 'zoom-through': 16, 'mask-wipe': 14, morph: 16, 'colour-wipe': 16,
};

const W = 1920, H = 1080;
const centre = (b?: HandoverBox | null): [number, number] => (b ? [b.x + b.w / 2, b.y + b.h / 2] : [W / 2, H / 2]);

/** The outgoing scene during its tail (`frames` = the scene's own length; the tail is the frames after it). */
export const Exit: React.FC<{handover?: Handover | null; frames: number; box?: HandoverBox | null; children: React.ReactNode}> = ({handover, frames, box, children}) => {
  const f = useCurrentFrame();
  if (!handover || handover.kind === 'cut' || f < frames) return <>{children}</>;
  const t = interpolate(f - frames, [0, Math.max(1, handover.frames)], [0, 1], clamp);
  const [cx, cy] = centre(box);
  let style: React.CSSProperties = {};
  switch (handover.kind) {
    case 'push': style = {transform: `translateX(${-W * 0.35 * expoOut(t)}px)`}; break;
    case 'push-up': style = {transform: `translateY(${-H * 0.35 * expoOut(t)}px)`}; break;
    case 'whip': style = {transform: `translateX(${-W * glide(t)}px)`}; break;
    // the camera dives in over the first half (eased in and out); the incoming scene takes over, opaque, at the midpoint
    case 'zoom-through': style = {transformOrigin: `${cx}px ${cy}px`, transform: `scale(${1 + 3 * glide(Math.min(1, t * 2))})`}; break;
    default: break;  // mask-wipe, morph, colour-wipe: the incoming scene covers this one
  }
  return <div style={{position: 'absolute', inset: 0, ...style}}>{children}</div>;
};

/** The incoming scene during its first frames. `box` = where the outgoing scene's hand-over element ended. */
export const Enter: React.FC<{handover?: Handover | null; box?: HandoverBox | null; children: React.ReactNode}> = ({handover, box, children}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  if (!handover || handover.kind === 'cut' || f >= handover.frames) return <>{children}</>;
  const n = Math.max(1, handover.frames);
  const t = interpolate(f, [0, n], [0, 1], clamp);
  const [cx, cy] = centre(box);
  const wrap = (style: React.CSSProperties, extra?: React.ReactNode) => (
    <div style={{position: 'absolute', inset: 0}}><div style={{position: 'absolute', inset: 0, ...style}}>{children}</div>{extra}</div>
  );
  switch (handover.kind) {
    case 'push': return wrap({transform: `translateX(${W * (1 - expoOut(t))}px)`});
    case 'push-up': return wrap({transform: `translateY(${H * (1 - expoOut(t))}px)`});
    case 'whip': return wrap({transform: `translateX(${W * (1 - expoOut(t))}px)`});
    // no cross-fade: nothing of the incoming scene shows until the midpoint, then it is there, opaque, settling in
    case 'zoom-through': return t < 0.5 ? null : wrap({transformOrigin: `${cx}px ${cy}px`, transform: `scale(${1.2 - 0.2 * glide((t - 0.5) * 2)})`});
    case 'mask-wipe': case 'morph': {
      const b = box || {x: cx - 60, y: cy - 40, w: 120, h: 80};
      const k = glide(t);  // eased in and out: the shape never jumps through sizes
      const x = b.x * (1 - k), y = b.y * (1 - k), w = b.w + (W - b.w) * k, h = b.h + (H - b.h) * k;
      const r = (handover.kind === 'morph' ? p.radius * 2 : Math.max(b.w, b.h)) * (1 - k);
      const clip = `inset(${y}px ${W - x - w}px ${H - y - h}px ${x}px round ${r}px)`;
      // the growing shape starts as the element itself (its `fill`: a colour or a palette key such as 'ink' or
      // 'surface') and opens onto the next shot as it grows: the same object, never an empty hole
      const raw = box?.fill;
      const fill = raw ? ((p as any)[raw] && typeof (p as any)[raw] === 'string' ? (p as any)[raw] : raw) : null;
      const veil = fill ? <div style={{position: 'absolute', inset: 0, clipPath: clip, background: fill, opacity: interpolate(t, [0.15, 0.6], [1, 0], clamp)}} /> : null;
      return wrap({clipPath: clip}, veil);
    }
    case 'colour-wipe': {
      // a flat brand-colour panel sweeps across: it covers the outgoing frame, then uncovers the incoming one
      const a = expoOut(interpolate(t, [0, 0.5], [0, 1], clamp));
      const b = expoOut(interpolate(t, [0.5, 1], [0, 1], clamp));
      const panel = <div style={{position: 'absolute', top: 0, bottom: 0, left: W * b, width: W * (a - b), background: p.primary}} />;
      return wrap({opacity: t >= 0.5 ? 1 : 0}, panel);
    }
    default: return <>{children}</>;
  }
};
