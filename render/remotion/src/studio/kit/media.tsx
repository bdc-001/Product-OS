/**
 * Stock footage of real people (the row's b-roll, staged by the pipeline as `broll-<id>.mp4`, listed in `assets` with
 * the seconds each row plays). `focus` (x%, y%) keeps the subject in a cropped frame (a person at the left third:
 * [25, 45]). Always muted; a flat dim (never a gradient or duotone) keeps type over it readable;
 * reported as an opaque layer in check renders so text over it is checked like text over any panel.
 */
import React, {useRef} from 'react';
import {OffthreadVideo, useCurrentFrame, useVideoConfig} from 'remotion';
import {asset} from '../runtime';
import {usePalette} from './core';
import {checkAttr, useMeasure} from './check';

export const BRoll: React.FC<{src: string; from?: number; frame?: {x: number; y: number; w: number; h: number}; radius?: number; dim?: number;
  push?: number; frames?: number; origin?: [number, number]; focus?: [number, number]; style?: React.CSSProperties}> = (
  {src, from = 0, frame, radius, dim = 0, push = 0.06, frames = 150, origin, focus = [50, 50], style}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  useMeasure(ref, 'opaque', `BRoll:${src}`);
  const box = frame || {x: 0, y: 0, w: 1920, h: 1080};
  const t = Math.min(1, Math.max(0, f / Math.max(1, frames)));
  const scale = 1 + push * (0.5 - Math.cos(Math.PI * t) / 2);  // a slow camera push inside the frame
  const o = origin || [box.w * focus[0] / 100, box.h * focus[1] / 100];  // the push aims at the subject
  const ground = (p as any).ground || p.background;
  return (
    <div ref={ref} {...checkAttr} style={{position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, overflow: 'hidden',
      borderRadius: frame ? (radius ?? p.radius) : 0, background: ground, ...style}}>
      <div style={{position: 'absolute', inset: 0, transformOrigin: `${o[0]}px ${o[1]}px`, transform: `scale(${scale})`}}>
        <OffthreadVideo src={asset(src)} trimBefore={Math.max(0, Math.round(from * fps))} muted
          style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `${focus[0]}% ${focus[1]}%`}} />
      </div>
      {dim > 0 ? <div style={{position: 'absolute', inset: 0, background: ground, opacity: Math.min(0.85, dim)}} /> : null}
    </div>
  );
};
