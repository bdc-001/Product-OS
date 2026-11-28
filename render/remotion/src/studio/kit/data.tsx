/** Data that draws itself: lines, paths, bars and rings. Only numbers the brief supports. */
import React, {useRef} from 'react';
import {useCurrentFrame} from 'remotion';
import {evolvePath} from '@remotion/paths';
import {checkAttr, useMeasure} from './check';
import {glide, progress, ramp, slug, typeStyle, useInk, usePalette} from './core';

/** A line drawing itself between two points (px in its parent). Pair with a soft swoosh. */
export const DrawLine: React.FC<{x1: number; y1: number; x2: number; y2: number; at: number; frames?: number; color?: string; width?: number}> = ({x1, y1, x2, y2, at, frames = 16, color, width = 4}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const d = `M ${x1} ${y1} L ${x2} ${y2}`;
  const {strokeDasharray, strokeDashoffset} = evolvePath(ramp(f, at, at + frames, glide), d);
  return (
    <svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', pointerEvents: 'none'}} width={1} height={1}>
      <path d={d} stroke={color || p.primary} strokeWidth={width} fill="none" strokeLinecap="round" strokeDasharray={strokeDasharray} strokeDashoffset={strokeDashoffset} />
    </svg>
  );
};

/**
 * Any SVG path drawing itself (an icon, a tick, a trend line): `d` in the `view` box, drawn at `size` [w, h] px.
 * `fillAt` fills it after the stroke.
 */
export const DrawPath: React.FC<{d: string; at: number; frames?: number; color?: string; width?: number; size: [number, number]; view: string; fillAt?: number}> = ({d, at, frames = 22, color, width = 8, size, view, fillAt}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const c = color || p.primary;
  const {strokeDasharray, strokeDashoffset} = evolvePath(ramp(f, at, at + frames), d);
  return (
    <svg width={size[0]} height={size[1]} viewBox={view} style={{overflow: 'visible'}}>
      <path d={d} fill={fillAt === undefined ? 'none' : c} fillOpacity={fillAt === undefined ? 0 : progress(f, fillAt, 10)} stroke={c} strokeWidth={width}
        strokeLinecap="round" strokeLinejoin="round" strokeDasharray={strokeDasharray} strokeDashoffset={strokeDashoffset} />
    </svg>
  );
};

const BarLabel: React.FC<{text: string; id: string; on: boolean; style: React.CSSProperties}> = ({text, id, on, style}) => {
  const ref = useRef<HTMLDivElement>(null);
  useMeasure(ref, 'text', id, text, on && !!text);
  return <div ref={ref} {...checkAttr} style={style}>{text}</div>;
};

/**
 * Bars that grow in turn (`step` frames apart) with their values and labels; `highlight` = the index in primary,
 * the rest in the soft tint. Pair with a tick as each bar lands.
 */
export const Bars: React.FC<{values: number[]; labels?: string[]; at: number; step?: number; width?: number; height?: number; highlight?: number; suffix?: string;
  max?: number; showValues?: boolean; color?: string}> = ({values, labels = [], at, step = 4, width = 1000, height = 460, highlight = -1, suffix = '', max, showValues = true, color}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ink = useInk();
  const top = Math.max(max ?? 0, ...values, 1e-9);
  const gap = Math.max(16, width * 0.04);
  return (
    <div style={{width, display: 'flex', alignItems: 'flex-end', gap}}>
      {values.map((v, i) => {
        const k = progress(f, at + i * step, 18);
        const hot = highlight < 0 || i === highlight;
        return (
          <div key={i} style={{flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12}}>
            {showValues ? <BarLabel text={`${Math.round(v * k).toLocaleString('en-US')}${suffix}`} id={`BarValue:${i}`} on={k > 0.05}
              style={{...typeStyle(p, 'label'), fontWeight: 700, color: ink.ink, opacity: k, fontVariantNumeric: 'tabular-nums'}} /> : null}
            <div style={{width: '100%', height: (v / top) * height * k, borderRadius: Math.min(14, p.radius), background: hot ? color || p.primary : p.soft2}} />
            {labels[i] ? <BarLabel text={labels[i]} id={`BarLabel:${slug(labels[i])}`} on={f >= at} style={{...typeStyle(p, 'small'), color: ink.muted, whiteSpace: 'nowrap'}} /> : null}
          </div>
        );
      })}
    </div>
  );
};

/** A ring drawing itself to `value` (0..1), with an optional centre label. Pair with a riser into a tick. */
export const Ring: React.FC<{at: number; value: number; size?: number; frames?: number; color?: string; track?: string; label?: string; stroke?: number}> = ({at, value, size = 320, frames = 24, color, track, label, stroke = 22}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ink = useInk();
  const r = size / 2 - stroke;
  const c = 2 * Math.PI * r;
  return (
    <div style={{position: 'relative', width: size, height: size}}>
      <svg width={size} height={size} style={{transform: 'rotate(-90deg)'}}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={track || p.soft2} strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color || p.primary} strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c}
          strokeDashoffset={c * (1 - Math.max(0, Math.min(1, value)) * progress(f, at, frames))} />
      </svg>
      {label ? <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <BarLabel text={label} id={`Ring:${slug(label)}`} on={f >= at} style={{...typeStyle(p, size >= 300 ? 'title' : 'label'), color: ink.ink, opacity: progress(f, at + frames / 2, 10)}} />
      </div> : null}
    </div>
  );
};
