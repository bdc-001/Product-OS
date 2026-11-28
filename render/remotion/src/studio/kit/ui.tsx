/**
 * UI primitives themed by the design system, to rebuild a real screenshot as live UI (same layout, labels and
 * values), plus the pointer, cast portraits and real screenshots. Sizes are on the TYPE scale (nothing under 32 px).
 */
import React, {useRef} from 'react';
import {Img, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {asset} from '../runtime';
import {checkAttr, useEvents, useMeasure} from './check';
import {dropShadow, clamp, glide, hexA, onFill, OnSurface, progress, settle, slug, typeStyle, useClock, useInk, usePalette, useSpring, type Tone} from './core';
import {keyFrames, typed} from './type';

/** Spring entrance shared by the primitives (`at` undefined = already there). */
function useEnter(at?: number) {
  const f = useCurrentFrame();
  const k = useSpring(at ?? -1000, 240, 22);
  return {k: at === undefined ? 1 : k, on: at === undefined || f >= at};
}

/**
 * An app window: a title bar (title and optional right-side text) and a body. chrome 'app' (title bar), 'browser'
 * (dots and an address pill), 'none' (just the panel). Opaque in check mode.
 */
export const Window: React.FC<{width: number; height?: number; title?: string; aside?: string; chrome?: 'app' | 'browser' | 'none'; at?: number; padding?: number;
  children?: React.ReactNode; style?: React.CSSProperties}> = ({width, height, title, aside, chrome = 'app', at, padding = 40, children, style}) => {
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  const titleRef = useRef<HTMLDivElement>(null);
  useMeasure(ref, 'opaque', `Window:${slug(title || '')}`, '', on);
  useMeasure(titleRef, 'text', `WindowTitle:${slug(title || '')}`, title || '', on && !!title && chrome !== 'none');
  const bar = chrome === 'none' ? null : (
    <div style={{height: 76, display: 'flex', alignItems: 'center', gap: 18, padding: '0 28px', borderBottom: `2px solid ${p.line}`, background: p.surface, flexShrink: 0}}>
      {chrome === 'browser' ? [0, 1, 2].map((i) => <span key={i} style={{width: 16, height: 16, borderRadius: 8, background: p.line}} />) : null}
      {title ? <div ref={titleRef} {...checkAttr} style={{...typeStyle(p, 'small'), fontWeight: 700, color: p.ink, whiteSpace: 'nowrap',
        ...(chrome === 'browser' ? {flex: 1, textAlign: 'center', background: p.background, borderRadius: 999, padding: '4px 20px', fontWeight: 500, color: p.muted} : {})}}>{title}</div> : null}
      {aside && chrome === 'app' ? <div style={{marginLeft: 'auto', ...typeStyle(p, 'small'), color: p.muted, whiteSpace: 'nowrap'}}>{aside}</div> : null}
    </div>
  );
  return (
    <div ref={ref} {...checkAttr} style={{width, height, display: 'flex', flexDirection: 'column', borderRadius: p.radius + 4, overflow: 'hidden', background: p.background,
      boxShadow: [`0 0 0 2px ${p.line}`, dropShadow(p, `0 24px 60px ${hexA(p.ink, 0.12)}`)].filter(Boolean).join(', '), opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateY(${(1 - k) * 40}px) scale(${0.97 + 0.03 * k})`, ...style}}>
      {bar}
      <div style={{flex: 1, padding, display: 'flex', flexDirection: 'column', gap: 24, minHeight: 0}}><OnSurface fill={p.background}>{children}</OnSurface></div>
    </div>
  );
};

/** A filled card (a panel inside a rebuilt screen, a stat tile). tone 'surface' | 'background' | 'primary'. Opaque. */
export const Card: React.FC<{width?: number | string; height?: number; tone?: 'surface' | 'background' | 'primary'; at?: number; padding?: number; children?: React.ReactNode; style?: React.CSSProperties}> = ({width, height, tone = 'surface', at, padding = 32, children, style}) => {
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  useMeasure(ref, 'opaque', `Card`, '', on);
  const bg = tone === 'primary' ? p.primary : tone === 'background' ? p.background : p.surface;
  return (
    <div ref={ref} {...checkAttr} style={{width, height, padding, borderRadius: p.radius, background: bg, color: tone === 'primary' ? onFill(bg, p.ink) : p.ink,
      boxShadow: tone === 'background' ? `0 0 0 2px ${p.line}` : undefined, opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateY(${(1 - k) * 24}px)`, boxSizing: 'border-box', ...style}}>
      <OnSurface fill={bg}>{children}</OnSurface>
    </div>
  );
};

/**
 * A labelled input whose value types in with a caret from `at` (`cps` characters per second). The caret shows from
 * `focusAt` (default `at` - 10) and stops blinking while typing. Reports one "key" event per frame a character lands.
 */
export const Field: React.FC<{label?: string; value: string; at: number; cps?: number; focusAt?: number; placeholder?: string; width?: number | string; multiline?: boolean;
  style?: React.CSSProperties}> = ({label, value, at, cps = 24, focusAt, placeholder = '', width = '100%', multiline = false, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const {fps} = useVideoConfig();
  const {offset} = useClock();
  const valueRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLDivElement>(null);
  const shown = typed(value, f, at, cps, fps);
  const focus = f >= (focusAt ?? at - 10);
  const typing = shown.length > 0 && shown.length < value.length;
  const caret = focus && (typing || Math.floor(f / 15) % 2 === 0) && (shown.length < value.length || f < at + (value.length / cps) * fps + 45);
  useEvents(keyFrames(value, at, cps, fps).map((fr) => ({type: 'key' as const, frame: fr + offset})));
  useMeasure(valueRef, 'text', `Field:${slug(label || value)}`, shown || placeholder, !!(shown || placeholder));
  useMeasure(labelRef, 'text', `FieldLabel:${slug(label || '')}`, label || '', !!label);
  return (
    <div style={{width, display: 'flex', flexDirection: 'column', gap: 12, ...style}}>
      {label ? <div ref={labelRef} {...checkAttr} style={{...typeStyle(p, 'small'), fontWeight: 600, color: p.muted}}>{label}</div> : null}
      <div style={{padding: '18px 24px', borderRadius: Math.max(10, p.radius - 4), background: p.background, minHeight: multiline ? 150 : undefined,
        boxShadow: `inset 0 0 0 ${focus ? 3 : 2}px ${focus ? p.primary : p.line}${focus ? `, 0 0 0 6px ${hexA(p.primary, 0.14)}` : ''}`}}>
        <div ref={valueRef} {...checkAttr} style={{...typeStyle(p, 'body'), color: shown ? p.ink : p.muted, whiteSpace: multiline ? 'pre-wrap' : 'nowrap', overflow: 'hidden'}}>
          {shown || placeholder || ' '}
          <span style={{display: 'inline-block', width: 3, height: '1.05em', marginLeft: 3, verticalAlign: 'text-bottom', background: p.primary, opacity: caret ? 1 : 0}} />
        </div>
      </div>
    </div>
  );
};

/**
 * A button that changes state over time: idle → hover (`hoverAt`) → press (`pressAt`, a short squeeze) → loading
 * (`loadingAt`, spinner) → done (`doneAt`, success colour, a tick and `doneLabel`). Leave out the states it skips.
 * Opaque. Pair the press with a click (and a Cursor click on the same frame).
 */
export const Button: React.FC<{label: string; at?: number; hoverAt?: number; pressAt?: number; loadingAt?: number; doneAt?: number; doneLabel?: string; loadingLabel?: string;
  variant?: 'primary' | 'secondary'; size?: 'md' | 'lg'; style?: React.CSSProperties}> = ({label, at, hoverAt, pressAt, loadingAt, doneAt, doneLabel, loadingLabel, variant = 'primary', size = 'md', style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);
  const {k, on} = useEnter(at);
  const past = (x?: number) => x !== undefined && f >= x;
  const state = past(doneAt) ? 'done' : past(loadingAt) ? 'loading' : past(pressAt) ? 'press' : past(hoverAt) ? 'hover' : 'idle';
  const base = variant === 'primary' ? p.primary : p.background;
  const fill = state === 'done' ? p.success : base;
  const fg = variant === 'primary' || state === 'done' ? onFill(fill, p.ink) : p.ink;
  const squeeze = pressAt !== undefined ? interpolate(f - pressAt, [0, 3, 9], [1, 0.94, 1], clamp) : 1;
  const lift = hoverAt !== undefined && state !== 'idle' ? progress(f, hoverAt, 8) : 0;
  const text = state === 'done' ? doneLabel || label : state === 'loading' ? loadingLabel || label : label;
  useMeasure(ref, 'opaque', `Button:${slug(label)}`, '', on);
  useMeasure(textRef, 'text', `Button:${slug(label)}`, text, on);
  const spin = state === 'loading' ? (f - (loadingAt || 0)) * 18 : 0;
  const tick = state === 'done' ? progress(f, doneAt!, 10) : 0;
  const t = typeStyle(p, size === 'lg' ? 'lead' : 'label');
  return (
    <div ref={ref} {...checkAttr} style={{display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 16, padding: size === 'lg' ? '26px 52px' : '18px 36px',
      borderRadius: Math.max(12, p.radius), background: fill, color: fg, ...t, fontWeight: 700, whiteSpace: 'nowrap',
      boxShadow: variant === 'secondary' && state !== 'done' ? `inset 0 0 0 2px ${p.line}` : dropShadow(p, `0 ${6 + 8 * lift}px ${18 + 14 * lift}px ${hexA(fill, 0.28 + 0.12 * lift)}`),
      filter: state === 'hover' || state === 'press' ? 'brightness(0.94)' : undefined,
      opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateY(${-3 * lift}px) scale(${squeeze * (0.92 + 0.08 * k)})`, ...style}}>
      {state === 'loading' ? (
        <svg width="0.9em" height="0.9em" viewBox="0 0 24 24" style={{transform: `rotate(${spin}deg)`}}>
          <circle cx="12" cy="12" r="9" fill="none" stroke={hexA(fg === '#FFFFFF' ? '#FFFFFF' : p.ink, 0.3)} strokeWidth="3" />
          <path d="M12 3 a9 9 0 0 1 9 9" fill="none" stroke={fg} strokeWidth="3" strokeLinecap="round" />
        </svg>
      ) : null}
      {state === 'done' ? (
        <svg width="0.9em" height="0.9em" viewBox="0 0 24 24"><path d="M4 12.5 L10 18 L20 6" pathLength={1} fill="none" stroke={fg} strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"
          strokeDasharray={1} strokeDashoffset={1 - tick} /></svg>
      ) : null}
      <span ref={textRef} {...checkAttr}>{text}</span>
    </div>
  );
};

/** A switch that turns on at `at` (and off again at `offAt`), with an optional label. Pair with a soft click. */
export const Toggle: React.FC<{at: number; offAt?: number; label?: string; style?: React.CSSProperties}> = ({at, offAt, label, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const labelRef = useRef<HTMLDivElement>(null);
  const ink = useInk();
  const k = offAt !== undefined && f >= offAt ? 1 - progress(f, offAt, 10) : progress(f, at, 10);
  useMeasure(labelRef, 'text', `Toggle:${slug(label || '')}`, label || '', !!label);
  const W = 96, H = 54, d = 42;
  return (
    <div style={{display: 'flex', alignItems: 'center', gap: 24, ...style}}>
      <div style={{width: W, height: H, borderRadius: H / 2, background: k > 0.5 ? p.primary : p.line, position: 'relative', flexShrink: 0,
        boxShadow: `inset 0 0 0 2px ${hexA(p.ink, 0.06)}`}}>
        <div style={{position: 'absolute', top: (H - d) / 2, left: (H - d) / 2 + (W - H) * k, width: d, height: d, borderRadius: d / 2, background: '#FFFFFF',
          boxShadow: dropShadow(p, `0 3px 8px ${hexA(p.ink, 0.25)}`)}} />
      </div>
      {label ? <div ref={labelRef} {...checkAttr} style={{...typeStyle(p, 'label'), color: ink.ink}}>{label}</div> : null}
    </div>
  );
};

/** A status pill (tone colour fill, readable text). */
export const Badge: React.FC<{text: string; tone?: Tone; at?: number; style?: React.CSSProperties}> = ({text, tone = 'neutral', at, style}) => {
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  const c = tone === 'neutral' ? p.surface : p.tone(tone);
  useMeasure(ref, 'text', `Badge:${slug(text)}`, text, on);
  return (
    <div ref={ref} {...checkAttr} style={{display: 'inline-flex', alignItems: 'center', ...typeStyle(p, 'small'), fontWeight: 700, padding: '6px 18px', borderRadius: 999,
      background: c, color: tone === 'neutral' ? p.ink : onFill(c, p.ink), boxShadow: tone === 'neutral' ? `inset 0 0 0 2px ${p.line}` : undefined, whiteSpace: 'nowrap',
      opacity: on ? Math.min(1, k * 2) : 0, transform: `scale(${0.8 + 0.2 * k})`, ...style}}>{text}</div>
  );
};

/**
 * One row of a list or table: a leading avatar (initials) or dot, a title, a meta line, a trailing badge or value.
 * `selectAt` highlights it (a hover/selection fill and a primary bar).
 */
export const ListRow: React.FC<{title: string; meta?: string; initials?: string; value?: string; badge?: {text: string; tone?: Tone}; at?: number; selectAt?: number;
  style?: React.CSSProperties}> = ({title, meta, initials, value, badge, at, selectAt, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const titleRef = useRef<HTMLDivElement>(null);
  const metaRef = useRef<HTMLDivElement>(null);
  const valueRef = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  const ink = useInk();
  const sel = selectAt === undefined ? 0 : progress(f, selectAt, 8);
  useMeasure(titleRef, 'text', `ListRow:${slug(title)}`, title, on);
  useMeasure(metaRef, 'text', `ListRowMeta:${slug(title)}`, meta || '', on && !!meta);
  useMeasure(valueRef, 'text', `ListRowValue:${slug(title)}`, value || '', on && !!value);
  return (
    <div style={{display: 'flex', alignItems: 'center', gap: 24, padding: '18px 24px', borderRadius: Math.max(10, p.radius - 4), position: 'relative',
      background: sel ? hexA(p.primary, 0.1 * sel) : 'transparent', opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateX(${(1 - k) * 30}px)`, ...style}}>
      <div style={{position: 'absolute', left: 0, top: 14, bottom: 14, width: 6, borderRadius: 3, background: p.primary, opacity: sel}} />
      {initials !== undefined ? (
        <div style={{width: 72, height: 72, borderRadius: 36, background: p.soft2, color: p.ink, display: 'flex', alignItems: 'center', justifyContent: 'center',
          ...typeStyle(p, 'small'), fontWeight: 700, flexShrink: 0}}>{initials}</div>
      ) : null}
      <div style={{display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0, flex: 1}}>
        <div ref={titleRef} {...checkAttr} style={{...typeStyle(p, 'label'), color: ink.ink, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>{title}</div>
        {meta ? <div ref={metaRef} {...checkAttr} style={{...typeStyle(p, 'small'), color: ink.muted, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>{meta}</div> : null}
      </div>
      {value ? <div ref={valueRef} {...checkAttr} style={{...typeStyle(p, 'label'), fontWeight: 700, color: ink.ink, whiteSpace: 'nowrap'}}>{value}</div> : null}
      {badge ? <Badge text={badge.text} tone={badge.tone} /> : null}
    </div>
  );
};

export type ChatMessage = {from: 'user' | 'assistant' | 'tool'; at: number; text?: string; cps?: number; wps?: number; steps?: {label: string; at: number; doneAt?: number}[]};

const ChatText: React.FC<{text: string; id: string; visible: boolean; style: React.CSSProperties}> = ({text, id, visible, style}) => {
  const ref = useRef<HTMLDivElement>(null);
  useMeasure(ref, 'text', id, text, visible && !!text);
  return <div ref={ref} {...checkAttr} style={style}>{text}</div>;
};

/**
 * An assistant conversation: a user message types in (`cps`), tool steps tick one by one (each spins from its `at`
 * and ticks at `doneAt`, default `at` + 20), and the assistant's answer streams in word by word (`wps`). Newest at
 * the bottom; older messages scroll up out of the box. Reports key events for typed messages.
 */
export const ChatThread: React.FC<{messages: ChatMessage[]; width: number | string; height: number; style?: React.CSSProperties}> = ({messages, width, height, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const {fps} = useVideoConfig();
  const {offset} = useClock();
  useEvents(messages.filter((m) => m.from === 'user' && m.text).flatMap((m) => keyFrames(m.text!, m.at, m.cps ?? 30, fps).map((fr) => ({type: 'key' as const, frame: fr + offset}))));
  const body = typeStyle(p, 'body');
  return (
    <div style={{width, height, overflow: 'hidden', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', gap: 22, ...style}}>
      {messages.filter((m) => f >= m.at).map((m, i) => {
        const k = progress(f, m.at, 10);
        const id = `Chat:${i}:${slug(m.text || m.from)}`;
        if (m.from === 'tool') {
          return (
            <div key={i} style={{display: 'flex', flexDirection: 'column', gap: 10, opacity: k, alignSelf: 'flex-start', padding: '6px 0'}}>
              {(m.steps || []).filter((s) => f >= s.at).map((s, j) => {
                const done = f >= (s.doneAt ?? s.at + 20);
                const tk = done ? progress(f, s.doneAt ?? s.at + 20, 8) : 0;
                return (
                  <div key={j} style={{display: 'flex', alignItems: 'center', gap: 16, opacity: progress(f, s.at, 8)}}>
                    <svg width={40} height={40} viewBox="0 0 24 24" style={{flexShrink: 0, transform: done ? undefined : `rotate(${(f - s.at) * 16}deg)`}}>
                      {done ? <>
                        <circle cx="12" cy="12" r="11" fill={p.success} />
                        <path d="M6.5 12.5 L10.5 16 L17.5 8" pathLength={1} fill="none" stroke={onFill(p.success, p.ink)} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" strokeDasharray={1} strokeDashoffset={1 - tk} />
                      </> : <>
                        <circle cx="12" cy="12" r="9" fill="none" stroke={p.line} strokeWidth="3" />
                        <path d="M12 3 a9 9 0 0 1 9 9" fill="none" stroke={p.primary} strokeWidth="3" strokeLinecap="round" />
                      </>}
                    </svg>
                    <ChatText text={s.label} id={`${id}:${j}`} visible style={{...typeStyle(p, 'label'), color: done ? p.ink : p.muted, fontFamily: p.mono, fontWeight: 500}} />
                  </div>
                );
              })}
            </div>
          );
        }
        const user = m.from === 'user';
        const text = user ? typed(m.text || '', f, m.at, m.cps ?? 30, fps)
          : (m.text || '').split(' ').slice(0, Math.max(0, Math.floor(((f - m.at) / fps) * (m.wps ?? 9)))).join(' ');
        const streaming = text.length < (m.text || '').length;
        return (
          <div key={i} style={{alignSelf: user ? 'flex-end' : 'flex-start', maxWidth: '82%', padding: '20px 28px', borderRadius: p.radius + 2,
            ...(user ? {background: p.primary, borderBottomRightRadius: 8} : {background: p.surface, borderBottomLeftRadius: 8}),
            opacity: k, transform: `translateY(${(1 - k) * 20}px)`}}>
            <ChatText text={text || ' '} id={id} visible={!!text} style={{...body, color: user ? onFill(p.primary, p.ink) : p.ink}} />
            {streaming && !user ? <span style={{display: 'inline-block', width: 14, height: 14, borderRadius: 7, background: p.primary, marginTop: 8, opacity: Math.floor(f / 8) % 2 ? 0.4 : 1}} /> : null}
          </div>
        );
      })}
    </div>
  );
};

export type Waypoint = {x: number; y: number; at: number; click?: boolean};

/**
 * A pointer gliding on gentle arcs between waypoints (`at` = the frame it arrives) and clicking where `click` is
 * set: it squeezes and a ring ripples out in the primary colour. Coordinates are px in its parent (the frame when
 * placed at the top level). Reports every click as an event; put a click sound on each.
 */
export const Cursor: React.FC<{path: Waypoint[]; size?: number}> = ({path, size = 52}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const {offset} = useClock();
  useEvents(path.filter((w) => w.click).map((w) => ({type: 'click' as const, frame: w.at + offset})));
  if (!path.length) return null;
  let x = path[0].x;
  let y = path[0].y;
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1];
    const b = path[i];
    if (f >= a.at) {
      const t = interpolate(f, [a.at, Math.max(a.at + 1, b.at)], [0, 1], {...clamp, easing: glide});
      const dx = b.x - a.x, dy = b.y - a.y;
      const bend = 0.12;
      const cx = (a.x + b.x) / 2 - dy * bend, cy = (a.y + b.y) / 2 + dx * bend;
      x = (1 - t) * (1 - t) * a.x + 2 * (1 - t) * t * cx + t * t * b.x;
      y = (1 - t) * (1 - t) * a.y + 2 * (1 - t) * t * cy + t * t * b.y;
    }
  }
  const press = path.filter((w) => w.click).map((w) => f - w.at).filter((d) => d >= 0 && d < 20).pop();
  const down = press !== undefined ? interpolate(press, [0, 3, 8], [1, 0.82, 1], clamp) : 1;
  const appear = interpolate(f, [path[0].at - 8, path[0].at], [0, 1], clamp);
  const ring = press !== undefined ? interpolate(press, [0, 18], [0, 1], {...clamp, easing: settle}) : 0;
  return (
    <div style={{position: 'absolute', left: x, top: y, zIndex: 40, opacity: appear, pointerEvents: 'none'}}>
      {press !== undefined ? (
        <div style={{position: 'absolute', left: -60 * ring, top: -60 * ring, width: 120 * ring, height: 120 * ring, borderRadius: '50%',
          border: `4px solid ${hexA(p.primary, 1 - ring)}`, background: hexA(p.primary, 0.15 * (1 - ring))}} />
      ) : null}
      <svg width={size} height={size} viewBox="0 0 24 24" style={{transform: `scale(${down})`, transformOrigin: '2px 2px', filter: `drop-shadow(0 4px 6px ${hexA(p.ink, 0.3)})`, overflow: 'visible'}}>
        <path d="M3 2l7.5 19 2.6-7.4L21 11z" fill={p.ink} stroke="#FFFFFF" strokeWidth={1.6} strokeLinejoin="round" />
      </svg>
    </div>
  );
};

/**
 * A cast member's portrait (a staged asset) in a rounded frame with a name label (and role). `swapTo` + `swapAt` change
 * the expression (another portrait of the same person) with a quick cross-fade. People appear only through this.
 */
export const PhotoCard: React.FC<{src: string; name: string; role?: string; swapTo?: string; swapAt?: number; width?: number; aspect?: number; at?: number;
  label?: 'below' | 'inside'; style?: React.CSSProperties}> = ({src, name, role, swapTo, swapAt, width = 420, aspect = 4 / 5, at, label = 'below', style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const nameRef = useRef<HTMLDivElement>(null);
  const roleRef = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  const swap = swapTo && swapAt !== undefined ? progress(f, swapAt, 6) : 0;
  const bump = swapTo && swapAt !== undefined ? interpolate(f - swapAt, [0, 4, 12], [1, 1.025, 1], clamp) : 1;
  useMeasure(ref, 'opaque', `PhotoCard:${slug(name)}`, '', on);
  useMeasure(nameRef, 'text', `PhotoName:${slug(name)}`, name, on);
  useMeasure(roleRef, 'text', `PhotoRole:${slug(name)}`, role || '', on && !!role);
  const ink = useInk();
  const h = width / aspect;
  const nameInk = label === 'inside' ? p.ink : ink.ink;
  const roleInk = label === 'inside' ? p.muted : ink.muted;
  const plate = (
    <div style={{display: 'flex', flexDirection: 'column', gap: 2, ...(label === 'inside' ? {position: 'absolute', left: 20, bottom: 20, right: 20, background: p.background,
      padding: '14px 22px', borderRadius: Math.max(10, p.radius - 4)} : {paddingTop: 18})}}>
      <div ref={nameRef} {...checkAttr} style={{...typeStyle(p, 'label'), fontWeight: 700, color: nameInk, whiteSpace: 'nowrap'}}>{name}</div>
      {role ? <div ref={roleRef} {...checkAttr} style={{...typeStyle(p, 'small'), color: roleInk, whiteSpace: 'nowrap'}}>{role}</div> : null}
    </div>
  );
  return (
    <div style={{width, opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateY(${(1 - k) * 40}px)`, ...style}}>
      <div ref={ref} {...checkAttr} style={{position: 'relative', width, height: h, borderRadius: p.radius + 6, overflow: 'hidden', background: p.surface,
        boxShadow: `0 0 0 2px ${p.line}`, transform: `scale(${bump})`}}>
        <Img src={asset(src)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: 1 - swap}} />
        {swapTo ? <Img src={asset(swapTo)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: swap}} /> : null}
        {label === 'inside' ? plate : null}
      </div>
      {label === 'below' ? plate : null}
    </div>
  );
};

export type Crop = [number, number, number, number];

/**
 * A real product screenshot as a flat panel. `crop` = [x, y, w, h] in the image's `natural` size (for 2x captures of
 * a 1440x900 screen, use 1440x900 coordinates). Opaque.
 */
export const ScreenCard: React.FC<{src: string; width: number; crop?: Crop; natural?: [number, number]; at?: number; style?: React.CSSProperties}> = ({src, width, crop, natural = [1440, 900], at, style}) => {
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const {k, on} = useEnter(at);
  const [nw, nh] = natural;
  const [cx, cy, cw, ch] = crop || [0, 0, nw, nh];
  const s = width / cw;
  useMeasure(ref, 'opaque', `ScreenCard:${slug(src)}`, '', on);
  return (
    <div ref={ref} {...checkAttr} style={{position: 'relative', width, height: ch * s, borderRadius: p.radius, overflow: 'hidden', background: p.background,
      boxShadow: [`0 0 0 2px ${p.line}`, dropShadow(p, `0 24px 60px ${hexA(p.ink, 0.12)}`)].filter(Boolean).join(', '), opacity: on ? Math.min(1, k * 1.6) : 0, transform: `translateY(${(1 - k) * 40}px)`, ...style}}>
      <Img src={asset(src)} style={{position: 'absolute', width: nw * s, height: nh * s, left: -cx * s, top: -cy * s}} />
    </div>
  );
};

/** Dims everything outside a rectangle (px in its parent) and rings it: points at one control. Pair with a soft pop. */
export const Spotlight: React.FC<{x: number; y: number; w: number; h: number; at?: number; frames?: number; dim?: number}> = ({x, y, w, h, at = 0, frames = 60, dim = 0.45}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const k = progress(f, at, 12);
  const out = interpolate(f, [at + frames - 10, at + frames], [1, 0], clamp);
  return (
    <div style={{position: 'absolute', inset: 0, pointerEvents: 'none', opacity: k * out, zIndex: 30}}>
      <div style={{position: 'absolute', left: x - 8, top: y - 8, width: w + 16, height: h + 16, borderRadius: p.radius,
        boxShadow: `0 0 0 9999px ${hexA(p.ink, dim)}, 0 0 0 4px ${p.primary}`}} />
    </div>
  );
};
