/** Kinetic type and captions, on the TYPE scale and in the design system's fonts. */
import React, {createContext, useContext, useRef} from 'react';
import {useReframe} from './motion';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../runtime';
import {checkAttr, useCaptionReport, useMeasure} from './check';
import {clamp, contrast, hexA, onFill, OnSurface, progress, settle, slug, typeStyle, useClock, useInk, usePalette, useSpring, type Tone, type TypeRole} from './core';
import {useInSafeArea, useSafe} from './stage';

/** Slam in: from `from`× scale down to 1 with weight, on frame `at`. Pair with an impact. */
export const Punch: React.FC<{at: number; from?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, from = 1.6, children, style}) => {
  const f = useCurrentFrame();
  const k = useSpring(at, 320, 20);
  return <div style={{opacity: f < at ? 0 : Math.min(1, k * 3), transform: `scale(${from + (1 - from) * k})`, ...style}}>{children}</div>;
};

/** Rise in from below with a spring (and an optional side offset). */
export const Rise: React.FC<{at: number; dy?: number; dx?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, dy = 40, dx = 0, children, style}) => {
  const f = useCurrentFrame();
  const k = useSpring(at, 240, 20);
  return <div style={{opacity: f < at ? 0 : Math.min(1, k * 2), transform: `translate(${(1 - k) * dx}px, ${(1 - k) * dy}px)`, ...style}}>{children}</div>;
};

/** Content sliding up through a mask (its own box clips it). */
export const MaskSlide: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, children, style}) => {
  const k = useSpring(at, 220, 24);
  return <div style={{overflow: 'hidden', ...style}}><div style={{transform: `translateY(${(1 - k) * 110}%)`}}>{children}</div></div>;
};

/** A card flipping into view around its top edge. */
export const Flip: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, children, style}) => {
  const f = useCurrentFrame();
  const k = useSpring(at, 200, 18);
  return (
    <div style={{perspective: 1400, ...style}}>
      <div style={{transformOrigin: '50% 0%', transform: `rotateX(${(1 - k) * -95}deg)`, opacity: f < at ? 0 : 1}}>{children}</div>
    </div>
  );
};

/** Text that writes itself on, character by character, from `at` at `cps` characters per second (30 fps). */
export function typed(text: string, frame: number, at: number, cps = 40, fps = 30): string {
  return text.slice(0, Math.max(0, Math.min(text.length, Math.floor(((frame - at) / fps) * cps))));
}

/** The frames on which each typed character appears (for key sounds and the check report). */
export function keyFrames(text: string, at: number, cps = 40, fps = 30): number[] {
  const out: number[] = [];
  for (let i = 1; i <= text.length; i++) {
    const fr = at + Math.ceil((i * fps) / cps);
    if (out[out.length - 1] !== fr) out.push(fr);
  }
  return out;
}

const align2flex = (a: string) => (a === 'center' ? 'center' : a === 'right' ? 'flex-end' : 'flex-start');

/**
 * Any static line of text on the type scale (reported in check mode, so use it for your own labels too).
 * enter: 'none' | 'fade' | 'rise' | 'mask', from `at`.
 */
export const Text: React.FC<{children: string; role?: TypeRole; at?: number; enter?: 'none' | 'fade' | 'rise' | 'mask'; color?: string; weight?: number; size?: number;
  align?: 'left' | 'center' | 'right'; maxWidth?: number | string; style?: React.CSSProperties}> = ({children, role = 'body', at = 0, enter = 'none', color, weight, size, align = 'left', maxWidth, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const text = String(children ?? '');
  const ink = useInk();
  const k = enter === 'none' ? 1 : progress(f, at, 14);
  const visible = enter === 'none' || f >= at;
  useMeasure(ref, 'text', `Text:${slug(text)}`, text, visible);
  const t: React.CSSProperties = {...typeStyle(p, role, size), color: color || ink.ink, textAlign: align, maxWidth, ...(weight ? {fontWeight: weight} : {})};
  const body = <div ref={ref} {...checkAttr} style={{...t, ...(enter === 'mask' ? {transform: `translateY(${(1 - k) * 110}%)`} : {})}}>{text}</div>;
  if (enter === 'mask') return <div style={{overflow: 'hidden', ...style}}>{body}</div>;
  return <div style={{opacity: enter === 'none' ? 1 : k, transform: enter === 'rise' ? `translateY(${(1 - k) * 30}px)` : undefined, ...style}}>{body}</div>;
};

const bare = (w: string) => w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

/** Kinetic headline: words slide up through masks one by one, `step` frames apart; `accent` words take a colour. */
export const Words: React.FC<{text: string; at: number; step?: number; role?: TypeRole; size?: number; color?: string; accent?: string[]; accentColor?: string;
  weight?: number; align?: 'left' | 'center' | 'right'; maxWidth?: number | string; style?: React.CSSProperties}> = ({text, at, step = 4, role = 'headline', size, color, accent = [], accentColor, weight, align = 'left', maxWidth, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const ink = useInk();
  const t = typeStyle(p, role, size);
  const fs = Number(t.fontSize);
  const hot = new Set(accent.map(bare));
  useMeasure(ref, 'text', `Words:${slug(text)}`, text, f >= at);
  return (
    <div ref={ref} {...checkAttr} style={{display: 'flex', flexWrap: 'wrap', justifyContent: align2flex(align), gap: `0 ${fs * 0.24}px`, ...t, ...(weight ? {fontWeight: weight} : {}), maxWidth, ...style}}>
      {text.split(/\s+/).filter(Boolean).map((w, i) => (
        <MaskSlide key={i} at={at + i * step} style={{paddingBottom: fs * 0.08, marginBottom: -fs * 0.08}}>
          <span style={{color: hot.has(bare(w)) ? accentColor || p.primary : color || ink.ink, whiteSpace: 'pre'}}>{w}</span>
        </MaskSlide>
      ))}
    </div>
  );
};

/** Letters punching in one by one (short words: a name, a number). */
export const Letters: React.FC<{text: string; at: number; step?: number; role?: TypeRole; size?: number; color?: string; style?: React.CSSProperties}> = ({text, at, step = 2, role = 'display', size, color, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const ink = useInk();
  useMeasure(ref, 'text', `Letters:${slug(text)}`, text, f >= at);
  return (
    <div ref={ref} {...checkAttr} style={{display: 'flex', ...typeStyle(p, role, size), color: color || ink.ink, ...style}}>
      {text.split('').map((c, i) => <Punch key={i} at={at + i * step} from={2.2}><span style={{whiteSpace: 'pre'}}>{c}</span></Punch>)}
    </div>
  );
};

/**
 * A small uppercase pill that annotates UI ("NEW", "LIVE", "STEP 2"). variant 'soft' (tinted), 'solid' or 'outline';
 * tone picks the design system colour. Place it next to (never over) what it names.
 */
export const Kicker: React.FC<{text: string; at?: number; tone?: Tone; variant?: 'soft' | 'solid' | 'outline'; style?: React.CSSProperties}> = ({text, at = 0, tone = 'primary', variant = 'soft', style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const c = p.tone(tone);
  const k = useSpring(at, 300, 22);
  const ink = useInk();
  const readable = contrast(c, p.background) >= 4.5 ? c : p.ink;
  const softText = ink.ink === p.ink ? readable : ink.ink;
  const look: React.CSSProperties = variant === 'solid' ? {background: c, color: onFill(c, p.ink)}
    : variant === 'outline' ? {background: p.background, color: readable, boxShadow: `inset 0 0 0 3px ${c}`}
      : {background: hexA(c, ink.ink === p.ink ? 0.14 : 0.32), color: softText};
  useMeasure(ref, 'text', `Kicker:${slug(text)}`, text, f >= at);
  return (
    <div style={{display: 'inline-flex', opacity: f < at ? 0 : Math.min(1, k * 2), transform: `translateY(${(1 - k) * 12}px)`, ...style}}>
      <div ref={ref} {...checkAttr} style={{...typeStyle(p, 'small'), fontWeight: 700, letterSpacing: p.fx.upper ? '0.12em' : 0, textTransform: p.fx.upper ? 'uppercase' : 'none', padding: '10px 22px',
        borderRadius: 999, whiteSpace: 'nowrap', ...look}}>{text}</div>
    </div>
  );
};

/** A number counting to a figure from the brief, on the type scale. Pair with a tick or success when it lands. */
export const Counter: React.FC<{to: number; from?: number; at?: number; frames?: number; role?: TypeRole; size?: number; prefix?: string; suffix?: string; decimals?: number;
  color?: string; style?: React.CSSProperties}> = ({to, from = 0, at = 0, frames = 40, role = 'display', size, prefix = '', suffix = '', decimals = 0, color, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const k = progress(f, at, frames);
  const ink = useInk();
  const value = from + (to - from) * k;
  const text = `${prefix}${value.toLocaleString('en-US', {minimumFractionDigits: decimals, maximumFractionDigits: decimals})}${suffix}`;
  useMeasure(ref, 'text', `Counter:${slug(String(to))}`, text, f >= at);
  return (
    <div ref={ref} {...checkAttr} style={{...typeStyle(p, role, size), color: color || ink.ink, fontVariantNumeric: 'tabular-nums', opacity: progress(f, at, 6), whiteSpace: 'nowrap', ...style}}>
      {text}
    </div>
  );
};

type Token = {text: string; frame: number; hot: boolean};
type Chunk = {line: number; label: string; tokens: Token[]; start: number; end: number};

function chunkTokens(tokens: Token[], max: number): Token[][] {
  const out: Token[][] = [];
  let cur: Token[] = [];
  for (const t of tokens) {
    cur.push(t);
    if (cur.length >= max || (cur.length >= 3 && /[.,;:!?…—]$/.test(t.text))) { out.push(cur); cur = []; }
  }
  if (cur.length) out.push(cur);
  // never leave a lone word at the end of a line
  if (out.length > 1 && out[out.length - 1].length === 1 && out[out.length - 2].length < max + 2) out[out.length - 2].push(...out.pop()!);
  return out;
}

/** Builds the caption chunks of a scene (films made before the shell drew captions): character lines labelled; non-English lines as subtitles. */
export function captionChunks(scene: Scene, highlight: string[] = [], maxWords = 7): Chunk[] {
  const words = scene.words || [];
  const lines = scene.lines && scene.lines.length ? scene.lines
    : (words.length ? [{speaker: 'narrator' as const, character: '', text: words.map((w) => w.text).join(' '), language: 'en', subtitle: '', from: words[0].from, to: words[words.length - 1].to}] : []);
  const hot = new Set(highlight.map(bare).filter(Boolean));
  const chunks: Chunk[] = [];
  lines.forEach((line, i) => {
    const foreign = !!line.language && !/^en\b/i.test(line.language) && !!line.subtitle;
    const own = words.filter((w) => (w.line ?? 0) === i);
    let tokens: Token[] = foreign || !own.length
      ? String(foreign ? line.subtitle : line.text).split(/\s+/).filter(Boolean).map((text) => ({text, frame: line.from, hot: false}))
      : own.map((w) => ({text: w.text, frame: w.from, hot: false}));
    const pick = tokens.findIndex((t) => hot.has(bare(t.text)));
    if (pick >= 0) tokens = tokens.map((t, j) => (j === pick ? {...t, hot: true} : t));
    const label = line.speaker && line.speaker !== 'narrator' ? (line.character || line.speaker.replace(/^./, (c) => c.toUpperCase())) : '';
    const parts = chunkTokens(tokens, maxWords);
    parts.forEach((part, j) => chunks.push({line: i, label, tokens: part, start: part[0].frame, end: j + 1 < parts.length ? parts[j + 1][0].frame : line.to + 15}));
  });
  for (let i = 0; i + 1 < chunks.length; i++) chunks[i].end = Math.min(chunks[i].end, chunks[i + 1].start);
  return chunks;
}

/**
 * Word-synced captions at the top centre (inside the safe margins), from the scene's `words` and `lines`: only the
 * current line's phrase is shown, each word appearing as it is spoken. A character's line carries their name; a
 * non-English line shows its English subtitle. In each line the first word in `highlight` is marked in the tone's
 * colour ('problem' = the design system's danger colour, 'product' = primary). `plate` (default) sets the words on
 * the background colour so they read over any picture. Captions are 48 px.
 */
/** True when the film shell draws the captions itself (FilmCaptions): a scene's own Caption then renders nothing. */
const ShellCaptions = createContext(false);
export const ShellCaptionsProvider = ShellCaptions.Provider;

export type CaptionLine = {from: number; to: number; text: string; label?: string; tone?: 'problem' | 'product'; highlight?: string[]};

/**
 * The film's captions, drawn once by the film shell above every scene, line by line: each phrase appears whole on its
 * first word and stays until the next, so the card never blinks at a cut or mid-sentence. The card stays up through the
 * narration (only its width eases from phrase to phrase) and hides only in pauses longer than half a second. A problem
 * word is marked in the text's own colour (bold, underlined); a product word takes the brand colour.
 */
export const FilmCaptions: React.FC<{lines: CaptionLine[]}> = ({lines}) => {
  const f = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const portrait = H > W;  // portrait: below the platform's top bar, and narrower
  const top = portrait ? Math.round(H * 0.11) : 70;
  const maxW = portrait ? W - 120 : 1680;
  const p = usePalette();
  const textRef = useRef<HTMLDivElement>(null);
  const pause = Math.round(fps * 0.8);  // a pause shorter than this keeps the card up and swaps its words
  let i = -1;
  for (let k = 0; k < lines.length; k++) if (lines[k].from <= f) i = k;
  const cur = i >= 0 ? lines[i] : null;
  const next = i + 1 < lines.length ? lines[i + 1] : null;
  const until = cur ? (next && next.from - cur.to <= pause ? next.from : cur.to + 8) : -1;
  const shown = !!cur && f < until;
  // never an opacity fade (a half-transparent card reads as greyed out): a run of phrases pops in with a short scale at
  // full opacity and leaves on a clean cut
  let start = i;
  while (start > 0 && lines[start].from - lines[start - 1].to <= pause) start--;
  const runStart = start >= 0 ? lines[start].from : 0;
  const pop = shown ? interpolate(f - runStart, [0, 5], [0.94, 1], {...clamp, easing: settle}) : 1;
  useMeasure(textRef, 'text', `FilmCaption:${cur ? cur.from : ''}`, cur ? cur.text : '', shown);
  if (!cur || !shown) return null;
  const ts = typeStyle(p, 'caption');
  const fs = Number(ts.fontSize) || 48;
  const est = (t: string) => Math.min(maxW, t.length * fs * 0.5 + 64);
  const prev = i > 0 && cur.from - lines[i - 1].to <= pause ? lines[i - 1] : null;
  const width = prev ? interpolate(f - cur.from, [0, 6], [est(prev.text), est(cur.text)], {...clamp, easing: settle}) : est(cur.text);
  const hot = new Set((cur.highlight || []).map(bare));
  const color = p.tone(cur.tone || 'product');
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, transform: `scale(${pop})`, transformOrigin: '50% 0%', zIndex: 100}}>
      {cur.label ? <div style={{...typeStyle(p, 'small'), fontWeight: 700, color: p.muted, background: p.background, padding: '4px 16px', borderRadius: 999}}>{cur.label}</div> : null}
      <div style={{minWidth: width, maxWidth: maxW, padding: '14px 28px', borderRadius: Math.max(12, p.radius), background: p.background, boxShadow: `0 0 0 2px ${p.line}`,
        display: 'flex', justifyContent: 'center'}}>
        <div ref={textRef} {...checkAttr} style={{...ts, color: p.ink, textAlign: 'center', display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '4px 14px'}}>
          {cur.text.split(/\s+/).map((word, k) => (
            <span key={k} style={hot.has(bare(word)) ? (cur.tone === 'problem'
              ? {fontWeight: 700, textDecoration: 'underline', textDecorationThickness: '4px', textUnderlineOffset: '8px'}
              : {background: color, color: onFill(color, p.ink), padding: '0 12px', margin: '0 -4px', borderRadius: 10}) : {}}>{word}</span>
          ))}
        </div>
      </div>
    </div>
  );
};

export const Caption: React.FC<{scene: Scene; highlight?: string | string[]; tone?: 'problem' | 'product'; plate?: boolean; maxWords?: number; position?: 'top' | 'bottom'}> = ({scene, highlight = [], tone = 'product', plate = true, maxWords = 7, position = 'top'}) => {
  const p = usePalette();
  const {sceneFrame: f, sceneFrom} = useClock();
  const safe = useSafe();
  const inset = useInSafeArea();
  const mx = inset ? 0 : safe.mx;
  const my = inset ? 0 : safe.my;
  const {fps} = useVideoConfig();
  const textRef = useRef<HTMLDivElement>(null);
  const plateRef = useRef<HTMLDivElement>(null);
  const chunks = captionChunks(scene, Array.isArray(highlight) ? highlight : [highlight], maxWords);
  useCaptionReport(chunks.flatMap((c) => c.tokens.map((t) => ({text: t.text, frame: sceneFrom + t.frame}))));
  const shellDraws = useContext(ShellCaptions);  // the film shell draws the captions: a scene's own Caption stays quiet
  const active = !shellDraws && f < scene.frames ? chunks.filter((c) => c.start <= f && f < c.end).pop() : undefined;  // none in the hand-over tail
  const reframe = useReframe();  // the shell may reframe the shot: the caption stays where it is
  const text = active ? active.tokens.filter((t) => t.frame <= f).map((t) => t.text).join(' ') : '';
  useMeasure(textRef, 'text', `Caption:${active ? `${active.line}-${active.start}` : ''}`, text, !!active);
  useMeasure(plateRef, 'opaque', `CaptionPlate:${active ? `${active.line}-${active.start}` : ''}`, '', !!active && plate);
  if (!active) return null;
  const color = p.tone(tone);
  const ink = useInk();
  const fade = interpolate(f, [active.start, active.start + 4, active.end - 4, active.end], [0, 1, 1, 0], clamp);
  const ts = typeStyle(p, 'caption');
  return (
    <div style={{position: 'absolute', left: mx, right: mx, [position]: my, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, opacity: fade, zIndex: 50,
      ...(reframe && reframe.s !== 1 && position === 'top' ? {transformOrigin: `${reframe.ox - mx}px ${reframe.oy - my}px`, transform: `scale(${1 / reframe.s})`} : {})}}>
      {active.label ? <div style={{...typeStyle(p, 'small'), fontWeight: 700, color: plate ? p.muted : ink.muted, letterSpacing: p.fx.upper ? '0.06em' : 0, textTransform: p.fx.upper ? 'uppercase' : 'none',
        ...(plate ? {background: p.background, padding: '4px 16px', borderRadius: 999} : {})}}>{active.label}</div> : null}
      <div ref={plateRef} {...checkAttr} style={{maxWidth: '88%', padding: plate ? '14px 28px' : 0, borderRadius: Math.max(12, p.radius), background: plate ? p.background : 'transparent',
        boxShadow: plate ? `0 0 0 2px ${p.line}` : undefined}}>
        <div ref={textRef} {...checkAttr} style={{...ts, color: plate ? p.ink : ink.ink, textAlign: 'center', display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '4px 14px'}}>
          {active.tokens.filter((t) => t.frame <= f).map((t, i) => {
            const k = interpolate(f - t.frame, [0, Math.max(2, Math.round(fps * 0.12))], [0, 1], {...clamp, easing: settle});
            return (
              <span key={i} style={{opacity: k, transform: `translateY(${(1 - k) * 8}px)`, display: 'inline-block',
                // a problem word is marked in the text's own colour (bold, underlined): status colours such as danger red
                // mean status in a design system, never emphasis; a product word takes the brand colour as a fill
                ...(t.hot ? (tone === 'problem'
                  ? {fontWeight: 700, textDecoration: 'underline', textDecorationThickness: '4px', textUnderlineOffset: '8px'}
                  : {background: color, color: onFill(color, p.ink), padding: '0 12px', margin: '0 -4px', borderRadius: 10}) : {})}}>{t.text}</span>
            );
          })}
        </div>
      </div>
    </div>
  );
};
