/**
 * Style presets: ten looks the kit can already do well, each built only from the workspace's design system (its
 * colours and fonts). They are presets, never a limit: a film may use one, take pieces from several, or build its own
 * look. When the transcript names a preset (`style`), the composition root tunes every kit component's palette for it
 * (dark presets turn surfaces dark and ink light) and StyleStage draws its ground; with a custom look (any other
 * `style`) the design system is used as it is and every piece here still works.
 *
 * Everything is deterministic (no Math.random, no CSS animations): seeded randomness and frame-driven motion only.
 * "3D" is CSS 3D (perspective, preserve-3d) so frames render the same in any order without WebGL.
 */
import React, {createContext, useContext, useMemo, useRef} from 'react';
import {AbsoluteFill, interpolate, random, useCurrentFrame} from 'remotion';
import {BrandProvider, useCheck, type Brand} from '../runtime';
import {checkAttr, useMeasure} from './check';
import {clamp, dropShadow, glide, hexA, contrast, progress, settle, slug, typeStyle, usePalette, useSpring, type TypeRole} from './core';

export type StyleId = 'dark-keynote' | 'blueprint' | 'whiteboard' | 'isometric' | 'halftone-dossier' | 'paper-popup' |
  'living-screencast' | 'flat-vector' | 'cgi-motion' | 'explainer-3d';
export const STYLE_IDS: StyleId[] = ['dark-keynote', 'blueprint', 'whiteboard', 'isometric', 'halftone-dossier', 'paper-popup',
  'living-screencast', 'flat-vector', 'cgi-motion', 'explainer-3d'];

// --- colour helpers -----------------------------------------------------------------------------------------------

function rgb(hex: string): [number, number, number] | null {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(hex || '').trim());
  if (!m) return null;
  const h = m[1].length === 3 ? m[1].split('').map((c) => c + c).join('') : m[1];
  const n = parseInt(h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** `a` mixed toward `b` by t (0 = a, 1 = b); hex in, hex out. */
export function mix(a: string, b: string, t: number): string {
  const x = rgb(a), y = rgb(b);
  if (!x || !y) return a;
  const c = x.map((v, i) => Math.round(v + (y[i] - v) * Math.max(0, Math.min(1, t))));
  return '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('').toUpperCase();
}

/** `fg` lightened (on dark) or darkened (on light) until it reaches `target` contrast on `bg`. */
export function readableOn(fg: string, bg: string, target = 4.5): string {
  let out = fg;
  const toward = contrast(bg, '#FFFFFF') > contrast(bg, '#000000') ? '#FFFFFF' : '#000000';
  for (let i = 0; i < 12 && contrast(out, bg) < target; i++) out = mix(out, toward, 0.18);
  return out;
}

// --- the styles ---------------------------------------------------------------------------------------------------

export type Texture = 'none' | 'grain' | 'grid' | 'iso-grid' | 'halftone' | 'paper' | 'board' | 'floor' | 'lights';
export type StyleSpec = {id: StyleId; name: string; dark: boolean; texture: Texture; depth: 'flat' | 'shadow' | '3d';
  stroke: 'none' | 'hairline' | 'marker' | 'technical'; radius?: number};

export const STYLES: Record<StyleId, StyleSpec> = {
  'dark-keynote': {id: 'dark-keynote', name: 'Dark keynote', dark: true, texture: 'grain', depth: 'shadow', stroke: 'hairline'},
  blueprint: {id: 'blueprint', name: 'Blueprint', dark: true, texture: 'grid', depth: 'flat', stroke: 'technical', radius: 4},
  whiteboard: {id: 'whiteboard', name: 'Whiteboard', dark: false, texture: 'board', depth: 'flat', stroke: 'marker'},
  isometric: {id: 'isometric', name: 'Isometric infographic', dark: false, texture: 'iso-grid', depth: '3d', stroke: 'none'},
  'halftone-dossier': {id: 'halftone-dossier', name: 'Halftone dossier', dark: false, texture: 'halftone', depth: 'shadow', stroke: 'technical', radius: 2},
  'paper-popup': {id: 'paper-popup', name: 'Paper pop-up', dark: false, texture: 'paper', depth: '3d', stroke: 'none'},
  'living-screencast': {id: 'living-screencast', name: 'Living screencast', dark: false, texture: 'none', depth: 'shadow', stroke: 'hairline'},
  'flat-vector': {id: 'flat-vector', name: 'Flat vector', dark: false, texture: 'none', depth: 'flat', stroke: 'none'},
  'cgi-motion': {id: 'cgi-motion', name: 'CGI motion', dark: true, texture: 'lights', depth: '3d', stroke: 'none'},
  'explainer-3d': {id: 'explainer-3d', name: 'Explainer 3D', dark: false, texture: 'floor', depth: '3d', stroke: 'none'},
};

export function isStyle(id: unknown): id is StyleId {
  return typeof id === 'string' && (STYLE_IDS as string[]).includes(id);
}

/**
 * The design system re-tuned for a style: grounds and surfaces for the style, ink that reads on them, the brand colour
 * kept (lifted only when it would not read). Used by the composition root, so every kit component follows the style.
 */
/** How coloured a colour is (max - min channel, 0-255): greys and slates are under ~24. */
function chroma(hex: string): number {
  const c = rgb(hex);
  return c ? Math.max(...c) - Math.min(...c) : 0;
}

/**
 * A dark stage that is the brand's own: the design system's `dark_ground` when it names one; else its deep colour when
 * that is a real hued dark (not the text colour, not a grey); else a near-black of the primary hue (a navy-black for a
 * blue brand). Never the ink colour: a film staged on body-text slate reads grey.
 */
export function darkGround(b: Brand): string {
  const primary = b.primary || '#3A5BD9';
  if (b.dark_ground && rgb(b.dark_ground)) return b.dark_ground;
  const deep = b.deep || '';
  const sameAsInk = !!deep && !!b.ink && deep.toUpperCase() === String(b.ink).toUpperCase();
  if (deep && rgb(deep) && !sameAsInk && chroma(deep) >= 24 && contrast(deep, '#FFFFFF') >= 12) return deep;
  return mix(primary, '#000000', 0.86);
}

export function styleBrand(brand: Brand, id?: string): Brand {
  if (!isStyle(id)) return brand;
  const b = brand || {};
  const primary = b.primary || '#3A5BD9';
  const deep = b.deep || '#16192B';
  const ink = b.ink || deep;
  const bg = b.background || '#FFFFFF';
  const accent = b.accent || primary;
  // panels on a dark ground: one step up in the ground's own hue (never ground + white: that reads grey)
  const step = (ground: string, t = 0.12) => mix(mix(ground, primary, t), '#FFFFFF', 0.03);
  const dark = (ground: string, surface: string) => {
    const text = mix('#FFFFFF', primary, 0.04);
    const p = readableOn(primary, surface, 3.2);
    return {...b, background: ground, surface, ink: text, muted: readableOn(mix(text, ground, 0.38), surface, 4.6),
      primary: p, accent: readableOn(accent, ground, 3), soft: hexA(p, 0.18), soft2: hexA(p, 0.3), line: hexA(mix('#FFFFFF', primary, 0.35), 0.18), ground,
      success: readableOn(b.success || '#1E9E5A', surface, 3.2), warning: readableOn(b.warning || '#E8A317', surface, 3.2),
      danger: readableOn(b.danger || '#D93636', surface, 3.2)};
  };
  switch (id) {
    case 'dark-keynote': {
      const ground = darkGround(b);
      return dark(ground, step(ground));
    }
    case 'cgi-motion': {
      const ground = mix(darkGround(b), '#000000', 0.35);
      return dark(ground, step(ground, 0.16));
    }
    case 'blueprint': {
      const ground = mix(mix(primary, deep, 0.55), '#000000', 0.25);
      return {...dark(ground, mix(ground, '#FFFFFF', 0.08)), primary: '#FFFFFF', accent: readableOn(accent, ground, 3), radius: 4};
    }
    case 'whiteboard':
      return {...b, background: mix('#FFFFFF', bg, 0.5), surface: '#FFFFFF', line: hexA(ink, 0.12)};
    case 'halftone-dossier': {
      const paper = mix('#FFFFFF', b.warning || '#E8A317', 0.08);
      return {...b, background: paper, surface: mix(paper, '#FFFFFF', 0.55), line: hexA(ink, 0.22), radius: 2};
    }
    case 'paper-popup': {
      const paper = mix('#FFFFFF', b.warning || '#E8A317', 0.05);
      return {...b, background: mix(paper, primary, 0.06), surface: paper};
    }
    case 'isometric':
    case 'explainer-3d':
      return {...b, background: mix('#FFFFFF', primary, 0.05), surface: '#FFFFFF'};
    case 'flat-vector':
      return {...b, background: mix('#FFFFFF', primary, 0.09), surface: '#FFFFFF'};
    case 'living-screencast':
      return {...b, background: mix(b.surface || '#F4F5F8', ink, 0.04), surface: '#FFFFFF'};
    default:
      return b;
  }
}

const StyleContext = createContext<StyleId | null>(null);
/** Set by the composition root from the film's `style`. */
export const StyleProvider = StyleContext.Provider;
/** The film's style spec (or null when the film has none: the plain design system). */
export function useFilmStyle(): StyleSpec | null {
  const id = useContext(StyleContext);
  return id ? STYLES[id] : null;
}

// --- textures ---------------------------------------------------------------------------------------------------

/** Film grain: seeded fractal noise that changes every 2 frames (subtle, never flickers). */
export const Grain: React.FC<{amount?: number}> = ({amount = 0.07}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  if (!p.fx.gradients) return null;  // a flat brand stays flat
  const seed = Math.floor(f / 2) % 24;
  return (
    <AbsoluteFill style={{pointerEvents: 'none', mixBlendMode: 'overlay', opacity: amount}}>
      <svg width="100%" height="100%">
        <filter id={`grain-${seed}`}><feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves={2} seed={seed} stitchTiles="stitch" /><feColorMatrix type="saturate" values="0" /></filter>
        <rect width="100%" height="100%" filter={`url(#grain-${seed})`} />
      </svg>
    </AbsoluteFill>
  );
};

/** Darkened corners. */
export const Vignette: React.FC<{amount?: number}> = ({amount = 0.55}) => {
  const p = usePalette();
  return p.fx.gradients ? <AbsoluteFill style={{pointerEvents: 'none', background: `radial-gradient(ellipse at 50% 45%, transparent 48%, rgba(0,0,0,${amount}) 100%)`}} /> : null;
};

/** A technical grid (blueprint): minor and major lines, optional registration marks in the corners. */
export const GridLines: React.FC<{step?: number; color?: string; major?: number; marks?: boolean}> = ({step = 40, color, major = 5, marks = true}) => {
  const p = usePalette();
  const c = color || p.line;
  const id = `grid-${step}-${major}`;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width="100%" height="100%">
        <defs>
          <pattern id={`${id}-m`} width={step} height={step} patternUnits="userSpaceOnUse"><path d={`M ${step} 0 L 0 0 0 ${step}`} fill="none" stroke={c} strokeWidth={1} opacity={0.55} /></pattern>
          <pattern id={id} width={step * major} height={step * major} patternUnits="userSpaceOnUse">
            <rect width={step * major} height={step * major} fill={`url(#${id}-m)`} />
            <path d={`M ${step * major} 0 L 0 0 0 ${step * major}`} fill="none" stroke={c} strokeWidth={2} />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill={`url(#${id})`} />
        {marks ? [[80, 80], [1840, 80], [80, 1000], [1840, 1000]].map(([x, y], i) => (
          <g key={i} stroke={c} strokeWidth={2} opacity={1.6} fill="none"><circle cx={x} cy={y} r={14} /><path d={`M ${x - 24} ${y} H ${x + 24} M ${x} ${y - 24} V ${y + 24}`} /></g>
        )) : null}
      </svg>
    </AbsoluteFill>
  );
};

/** An isometric dot grid (30° lattice). */
export const IsoGrid: React.FC<{step?: number; color?: string}> = ({step = 48, color}) => {
  const p = usePalette();
  const h = step * Math.sqrt(3) / 2;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width="100%" height="100%">
        <defs><pattern id={`iso-${step}`} width={step} height={h * 2} patternUnits="userSpaceOnUse">
          {[[0, 0], [step, 0], [step / 2, h], [0, h * 2], [step, h * 2]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r={2.2} fill={color || hexA(p.ink, 0.18)} />)}
        </pattern></defs>
        <rect width="100%" height="100%" fill={`url(#iso-${step})`} />
      </svg>
    </AbsoluteFill>
  );
};

/** A halftone dot screen over an area (dots grow from `from` to `to` across it), in one colour. */
export const Halftone: React.FC<{width?: number | string; height?: number | string; color?: string; dot?: number; angle?: number; from?: number; to?: number;
  style?: React.CSSProperties}> = ({width = '100%', height = '100%', color, dot = 14, angle = 45, from = 0.1, to = 0.9, style}) => {
  const p = usePalette();
  const id = useMemo(() => `ht-${dot}-${angle}-${Math.round(from * 10)}-${Math.round(to * 10)}`, [dot, angle, from, to]);
  return (
    <svg width={width} height={height} style={{display: 'block', ...style}}>
      <defs>
        <pattern id={`${id}-p`} width={dot} height={dot} patternUnits="userSpaceOnUse" patternTransform={`rotate(${angle})`}><circle cx={dot / 2} cy={dot / 2} r={dot * 0.46} fill={color || p.ink} /></pattern>
        <linearGradient id={`${id}-g`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#fff" stopOpacity={from} /><stop offset="1" stopColor="#fff" stopOpacity={to} /></linearGradient>
        <mask id={`${id}-m`}><rect width="100%" height="100%" fill={`url(#${id}-g)`} /></mask>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id}-p)`} mask={`url(#${id}-m)`} />
    </svg>
  );
};

/** Paper fibre: a faint warm noise for paper styles (static, seeded). */
const PaperFibre: React.FC<{amount?: number}> = ({amount = 0.08}) => (
  <AbsoluteFill style={{pointerEvents: 'none', opacity: amount, mixBlendMode: 'multiply'}}>
    <svg width="100%" height="100%"><filter id="fibre"><feTurbulence type="fractalNoise" baseFrequency="0.035 0.6" numOctaves={3} seed={7} /><feColorMatrix type="saturate" values="0" /></filter>
      <rect width="100%" height="100%" filter="url(#fibre)" /></svg>
  </AbsoluteFill>
);

/** A perspective floor grid receding to a horizon (explainer 3D). */
export const FloorGrid: React.FC<{horizon?: number; color?: string; tilt?: number}> = ({horizon = 640, color, tilt = 70}) => {
  const p = usePalette();
  return (
    <div style={{position: 'absolute', left: -1000, right: -1000, top: horizon, height: 1400, transformOrigin: '50% 0', transform: `perspective(900px) rotateX(${tilt}deg)`,
      backgroundImage: `linear-gradient(${hexA(p.ink, 0.12)} 2px, transparent 2px), linear-gradient(90deg, ${hexA(p.ink, 0.12)} 2px, transparent 2px)`, backgroundSize: '120px 120px',
      maskImage: 'linear-gradient(to bottom, rgba(0,0,0,0.9), transparent 85%)', WebkitMaskImage: 'linear-gradient(to bottom, rgba(0,0,0,0.9), transparent 85%)', pointerEvents: 'none'}} />
  );
};

/** Soft coloured light pools (CGI motion, dark keynote): large blurred orbs that drift slowly with the frame. */
export const LightPools: React.FC<{intensity?: number}> = ({intensity = 1}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  if (!p.fx.gradients) return null;
  const pools = [
    {x: 30 + Math.sin(f / 90) * 4, y: 35 + Math.cos(f / 110) * 3, r: 900, c: p.primary, a: 0.32},
    {x: 76 + Math.cos(f / 80) * 4, y: 70 + Math.sin(f / 95) * 3, r: 760, c: p.accent, a: 0.22},
  ];
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {pools.map((o, i) => (
        <div key={i} style={{position: 'absolute', left: `${o.x}%`, top: `${o.y}%`, width: o.r, height: o.r, marginLeft: -o.r / 2, marginTop: -o.r / 2, borderRadius: '50%',
          background: `radial-gradient(circle, ${hexA(o.c, o.a * intensity)} 0%, transparent 68%)`}} />
      ))}
    </AbsoluteFill>
  );
};

/**
 * Flat stage depth for brands without gradients (a keynote that stays flat): large hairline rings in the brand colour,
 * hard-edged, drifting and turning slowly with the frame, so the stage has depth and never sits still. `travel` shifts
 * them (parallax: pass the shot's camera travel × a depth under 1).
 */
export const StageRings: React.FC<{at?: [number, number]; size?: number; opacity?: number; travel?: [number, number]}> = ({at = [50, 46], size = 1500, opacity = 1, travel = [0, 0]}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const c = p.fx.accentUi ? p.accent : p.primary;
  const cx = (at[0] / 100) * 1920 + travel[0], cy = (at[1] / 100) * 1080 + travel[1];
  const breathe = 1 + Math.sin(f / 70) * 0.015;
  const turn = f * 0.12;
  const rings = [{r: size * 0.5, w: 2, a: 0.2}, {r: size * 0.36, w: 1.5, a: 0.14}, {r: size * 0.68, w: 1.5, a: 0.09}];
  return (
    <AbsoluteFill style={{pointerEvents: 'none', opacity}}>
      <svg width="100%" height="100%" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
        <g transform={`translate(${cx} ${cy}) scale(${breathe})`}>
          {rings.map((g, i) => <circle key={i} r={g.r} fill="none" stroke={c} strokeOpacity={g.a} strokeWidth={g.w} />)}
          {/* one arc segment travelling round the middle ring: the stage's slow pulse */}
          <circle r={size * 0.5} fill="none" stroke={c} strokeOpacity={0.45} strokeWidth={2.5} strokeDasharray={`${size * 0.32} ${size * 6}`}
            transform={`rotate(${turn - 90})`} strokeLinecap="round" />
        </g>
      </svg>
    </AbsoluteFill>
  );
};

/** A flat perspective floor: crisp hairlines receding to a horizon, fading in steps (no gradient, no blur). */
export const FlatFloor: React.FC<{horizon?: number; color?: string; drift?: number}> = ({horizon = 760, color, drift}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const c = color || (p.fx.accentUi ? p.accent : p.primary);
  const shift = ((drift ?? f * 0.6) % 120 + 120) % 120;
  const rows = Array.from({length: 9}, (_, i) => i);
  const cols = Array.from({length: 25}, (_, i) => i - 12);
  const H = 1080 - horizon;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width="100%" height="100%" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
        <line x1={0} x2={1920} y1={horizon} y2={horizon} stroke={c} strokeOpacity={0.16} strokeWidth={1.5} />
        {rows.map((i) => {
          const t = ((i * 120 + shift) / (9 * 120)) ** 2;  // rows bunch toward the horizon
          return <line key={`r${i}`} x1={0} x2={1920} y1={horizon + t * H} y2={horizon + t * H} stroke={c} strokeOpacity={0.05 + 0.12 * t} strokeWidth={1.5} />;
        })}
        {cols.map((k) => <line key={`c${k}`} x1={960 + k * 40} y1={horizon} x2={960 + k * 420} y2={1080} stroke={c} strokeOpacity={0.08} strokeWidth={1.5} />)}
      </svg>
    </AbsoluteFill>
  );
};

/**
 * A solid colour field that takes the frame (the reveal's blue field, a colour-wipe): it grows from `from` (a box in
 * composition px, or the frame's centre) to the whole frame over `frames`, flat, in the brand colour by default.
 */
export const ColourField: React.FC<{at?: number; frames?: number; color?: string; from?: {x: number; y: number; w: number; h: number}; radius?: number;
  children?: React.ReactNode}> = ({at = 0, frames = 14, color, from, radius, children}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const plain = useContext(PlainBrandContext);  // the brand's own colour, not the one a dark style lifted for text
  const k = progress(f, at, frames, settle);
  const b = from || {x: 960, y: 540, w: 0, h: 0};
  const x = b.x * (1 - k), y = b.y * (1 - k), w = b.w + (1920 - b.w) * k, h = b.h + (1080 - b.h) * k;
  const r = (radius ?? p.radius) * (1 - k);
  if (f < at) return null;
  return (
    <div style={{position: 'absolute', left: x, top: y, width: w, height: h, borderRadius: r, background: color || plain?.primary || p.primary, overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: -x, top: -y, width: 1920, height: 1080}}>{children}</div>
    </div>
  );
};

/**
 * The style's ground: put it first in every scene. `tone` 'problem' dims and desaturates it a little (acts 1-2),
 * 'product' (default) is the full look. `spot` places the keynote light pool (0-100 %).
 */
const ShellGround = createContext(false);
/** True when the film shell draws each scene's ground from the palette: StyleStage then paints no background of its own. */
export const ShellGroundProvider = ShellGround.Provider;

/** Styles whose stage is dark throughout (a film in one of them stays dark in the product acts too). */
export const DARK_STYLES = new Set<string>(['dark-keynote', 'blueprint', 'cgi-motion']);

/**
 * The palette a scene is drawn with: the brand's dark ground for the problem acts (1-2), and for every act when the film's
 * style is a dark one; otherwise the film's own style (or the plain design system) on its canvas. The film shell wraps
 * each scene in it, so every kit piece follows, and draws the ground itself.
 */
export function sceneBrand(brand: Brand, style: string | undefined, act: number | undefined): {brand: Brand; style: StyleId | null} {
  const dark = (act ?? 5) <= 2 || (!!style && DARK_STYLES.has(style));
  if (dark) {
    const id: StyleId = style && DARK_STYLES.has(style) && isStyle(style) ? style : 'dark-keynote';
    return {brand: styleBrand(brand, id), style: id};
  }
  return isStyle(style) ? {brand: styleBrand(brand, style), style} : {brand, style: null};
}

export const StyleStage: React.FC<{tone?: 'problem' | 'product'; spot?: [number, number]; children?: React.ReactNode}> = ({tone = 'product', spot = [50, 42], children}) => {
  const style = useFilmStyle();
  const p = usePalette();
  const shellGround = useContext(ShellGround);
  const dim = tone === 'problem';
  const texture = style?.texture || 'none';
  return (
    <AbsoluteFill style={{background: shellGround ? 'transparent' : p.background, overflow: 'hidden'}}>
      {style?.id === 'dark-keynote' && p.fx.gradients ? (
        <AbsoluteFill style={{background: `radial-gradient(ellipse 60% 55% at ${spot[0]}% ${spot[1]}%, ${hexA(p.primary, dim ? 0.1 : 0.22)} 0%, transparent 70%)`}} />
      ) : null}
      {/* a flat brand keeps the keynote's depth with hard-edged pieces: rings round the spot, a hairline floor */}
      {style?.id === 'dark-keynote' && !p.fx.gradients ? <><StageRings at={spot} opacity={dim ? 0.55 : 1} /><FlatFloor /></> : null}
      {texture === 'lights' ? <LightPools intensity={dim ? 0.5 : 1} /> : null}
      {texture === 'grid' ? <GridLines /> : null}
      {texture === 'iso-grid' ? <IsoGrid /> : null}
      {texture === 'floor' ? <FloorGrid /> : null}
      {texture === 'board' && p.fx.gradients ? <AbsoluteFill style={{background: `radial-gradient(ellipse at 30% 20%, ${hexA(p.ink, 0.03)}, transparent 60%), radial-gradient(ellipse at 80% 85%, ${hexA(p.ink, 0.04)}, transparent 55%)`}} /> : null}
      {texture === 'halftone' ? <><Halftone color={hexA(p.ink, 0.07)} dot={10} from={0.05} to={0.5} style={{position: 'absolute', inset: 0}} /><PaperFibre amount={0.1} /></> : null}
      {texture === 'paper' ? <PaperFibre amount={0.12} /> : null}
      <AbsoluteFill style={{filter: dim ? 'saturate(0.7) brightness(0.92)' : undefined}}>{children}</AbsoluteFill>
      {style?.dark ? <Vignette amount={style.id === 'blueprint' ? 0.3 : 0.6} /> : null}
      {texture === 'grain' || style?.dark ? <Grain amount={style?.id === 'blueprint' ? 0.04 : 0.07} /> : null}
    </AbsoluteFill>
  );
};

// --- pieces ---------------------------------------------------------------------------------------------------

/** A perspective container for CSS-3D pieces (Panel3D, IsoBlock, PopUp). */
export const Stage3D: React.FC<{perspective?: number; origin?: string; children: React.ReactNode; style?: React.CSSProperties}> = ({perspective = 1800, origin = '50% 50%', children, style}) => (
  <div style={{position: 'absolute', inset: 0, perspective, perspectiveOrigin: origin, transformStyle: 'preserve-3d', ...style}}>{children}</div>
);

/**
 * A slab in 3D (a card with thickness): rotate (rx, ry, rz in degrees), lift (z px); `depth` px of edge; the edge and
 * shadow follow the palette. Animate its props from the frame in the scene.
 */
export const Panel3D: React.FC<{x: number; y: number; width: number; height: number; rx?: number; ry?: number; rz?: number; z?: number; depth?: number;
  fill?: string; radius?: number; children?: React.ReactNode; shadow?: boolean}> = ({x, y, width, height, rx = 0, ry = 0, rz = 0, z = 0, depth = 18, fill, radius, children, shadow = true}) => {
  const p = usePalette();
  const face = fill || p.surface;
  const edge = mix(face, '#000000', 0.25);
  const r = radius ?? p.radius;
  const layers = Math.max(1, Math.round(depth / 3));
  return (
    <div style={{position: 'absolute', left: x, top: y, width, height, transformStyle: 'preserve-3d', transform: `translateZ(${z}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg)`}}>
      {shadow && dropShadow(p, 'x') ? <div style={{position: 'absolute', inset: 0, borderRadius: r, transform: `translateZ(${-depth - 1}px) translateY(${depth * 1.5}px)`, background: 'rgba(0,0,0,0.28)', filter: 'blur(24px)'}} /> : null}
      {Array.from({length: layers}, (_, i) => (
        <div key={i} style={{position: 'absolute', inset: 0, borderRadius: r, background: edge, transform: `translateZ(${-depth + (i * depth) / layers}px)`}} />
      ))}
      <div style={{position: 'absolute', inset: 0, borderRadius: r, background: face, overflow: 'hidden', boxShadow: `inset 0 1px 0 ${hexA('#FFFFFF', 0.25)}`}}>{children}</div>
    </div>
  );
};

/** The isometric plane: children placed with IsoBlock in plane units (px), viewed at the classic 60°/45° angle. */
export const IsoPlane: React.FC<{x?: number; y?: number; scale?: number; children: React.ReactNode}> = ({x = 960, y = 560, scale = 1, children}) => (
  <div style={{position: 'absolute', left: x, top: y, width: 0, height: 0, transformStyle: 'preserve-3d', transform: `scale(${scale}) rotateX(58deg) rotateZ(-45deg)`}}>{children}</div>
);

/**
 * A cuboid on an IsoPlane: footprint (x, y, w, d), height h (it rises from 0 to h from `at`). Faces are the colour
 * shaded: top full, sides darker. A `label` sits on the top face, facing the viewer.
 */
export const IsoBlock: React.FC<{x: number; y: number; w: number; d: number; h: number; color?: string; at?: number; frames?: number; label?: string}> = ({x, y, w, d, h, color, at = 0, frames = 18, label}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const k = progress(f, at, frames, settle);
  const hh = Math.max(1, h * k);
  const c = color || p.primary;
  const face: React.CSSProperties = {position: 'absolute', transformOrigin: '0 0'};
  return (
    <div style={{position: 'absolute', left: x, top: y, width: w, height: d, transformStyle: 'preserve-3d', opacity: f < at ? 0 : 1}}>
      <div style={{...face, width: w, height: d, background: hexA('#000000', 0.18), filter: 'blur(10px)', transform: 'translateZ(0px) translate(10px, 10px)'}} />
      <div style={{...face, width: w, height: d, background: c, transform: `translateZ(${hh}px)`, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        {label ? <div style={{transform: 'rotateZ(45deg) scaleY(1.7)', ...typeStyle(p, 'label'), color: contrast(c, '#FFFFFF') > 3 ? '#FFFFFF' : p.ink, whiteSpace: 'nowrap'}}>{label}</div> : null}
      </div>
      <div style={{...face, width: w, height: hh, background: mix(c, '#000000', 0.18), transform: `translateY(${d}px) rotateX(90deg)`}} />
      <div style={{...face, width: hh, height: d, background: mix(c, '#000000', 0.34), transform: `translateX(${w}px) rotateY(-90deg)`}} />
    </div>
  );
};

/**
 * Paper pop-up: the children stand up from flat (hinged at the bottom edge) with a spring and a shadow that shortens,
 * from `at`. Use inside Stage3D. `fold` adds a paper crease across the middle.
 */
export const PopUp: React.FC<{at: number; x: number; y: number; width: number; height: number; children?: React.ReactNode; fill?: string; fold?: boolean}> = ({at, x, y, width, height, children, fill, fold = true}) => {
  const p = usePalette();
  const s = useSpring(at, 170, 14);
  const angle = interpolate(s, [0, 1], [88, 0]);
  const f = useCurrentFrame();
  return (
    <div style={{position: 'absolute', left: x, top: y, width, height, transformStyle: 'preserve-3d', opacity: f < at ? 0 : 1}}>
      <div style={{position: 'absolute', left: 8, right: 8, bottom: -14, height: 28, borderRadius: '50%', background: 'rgba(0,0,0,0.22)', filter: 'blur(10px)', transform: `scaleY(${1 - s * 0.6 + 0.2})`}} />
      <div style={{position: 'absolute', inset: 0, transformOrigin: '50% 100%', transform: `rotateX(${angle}deg)`, background: fill || p.surface, borderRadius: Math.min(10, p.radius),
        boxShadow: [`0 2px 0 ${mix(fill || p.surface, '#000000', 0.12)}`, dropShadow(p, '0 12px 28px rgba(0,0,0,0.12)')].filter(Boolean).join(', '), overflow: 'hidden'}}>
        {children}
        {fold ? <div style={{position: 'absolute', left: 0, right: 0, top: '50%', height: 2, background: 'linear-gradient(90deg, transparent, rgba(0,0,0,0.08), transparent)'}} /> : null}
      </div>
    </div>
  );
};

/** Deterministic wobble for hand-drawn lines (whiteboard): offsets each point of a polyline a little, seeded. */
function wobble(points: [number, number][], seed: string, amount: number): string {
  return points.map(([x, y], i) => `${i ? 'L' : 'M'} ${x + (random(`${seed}-x-${i}`) - 0.5) * amount} ${y + (random(`${seed}-y-${i}`) - 0.5) * amount}`).join(' ');
}

/**
 * A marker stroke drawing itself through `points` (whiteboard): round caps, a slight hand wobble, drawn from `at`
 * over `frames`. `arrow` adds a hand-drawn arrowhead at the end.
 */
export const MarkerStroke: React.FC<{points: [number, number][]; at: number; frames?: number; color?: string; width?: number; arrow?: boolean; seed?: string}> = ({points, at, frames = 20, color, width = 7, arrow, seed = 'm'}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const k = progress(f, at, frames, glide);
  const d = wobble(points, seed, 4);
  const [x2, y2] = points[points.length - 1];
  const [x1, y1] = points[points.length - 2] || points[0];
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const head = arrow ? `M ${x2 - 28 * Math.cos(ang - 0.45)} ${y2 - 28 * Math.sin(ang - 0.45)} L ${x2} ${y2} L ${x2 - 28 * Math.cos(ang + 0.45)} ${y2 - 28 * Math.sin(ang + 0.45)}` : '';
  return (
    <svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', pointerEvents: 'none'}} width={1} height={1}>
      <path d={d} fill="none" stroke={color || p.ink} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" pathLength={1000} strokeDasharray={1000} strokeDashoffset={1000 * (1 - k)} />
      {arrow && k > 0.96 ? <path d={head} fill="none" stroke={color || p.ink} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" /> : null}
    </svg>
  );
};

/** Text written on the board: revealed left to right like a marker, measured like kit text. */
export const MarkerText: React.FC<{children: string; at: number; frames?: number; role?: TypeRole; size?: number; color?: string; style?: React.CSSProperties}> = ({children, at, frames, role = 'title', size, color, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const len = frames ?? Math.max(10, Math.round(children.length * 1.4));
  const k = progress(f, at, len, (t) => t);
  useMeasure(ref, 'text', `MarkerText:${slug(children)}`, children, f >= at + len * 0.6);
  return (
    <div ref={ref} {...checkAttr} style={{...typeStyle(p, role, size), color: color || p.ink, clipPath: `inset(-20% ${(1 - k) * 100}% -20% -2%)`, whiteSpace: 'nowrap', ...style}}>{children}</div>
  );
};

/** A rubber stamp (halftone dossier): a bordered word in the danger colour that punches in rotated, with ink texture. */
export const Stamp: React.FC<{text: string; at: number; rotate?: number; tone?: 'danger' | 'success' | 'primary'; style?: React.CSSProperties}> = ({text, at, rotate = -8, tone = 'danger', style}) => {
  const p = usePalette();
  const f = useCurrentFrame();
  const ref = useRef<HTMLDivElement>(null);
  const s = useSpring(at, 420, 22);
  const c = tone === 'success' ? p.success : tone === 'primary' ? p.primary : p.danger;
  useMeasure(ref, 'text', `Stamp:${slug(text)}`, text, f >= at + 4);
  return (
    <div style={{display: 'inline-block', opacity: f < at ? 0 : Math.min(1, s * 2), transform: `rotate(${rotate}deg) scale(${interpolate(s, [0, 1], [1.8, 1])})`, ...style}}>
      <div ref={ref} {...checkAttr} style={{...typeStyle(p, 'title', 64), fontWeight: 800, letterSpacing: '0.04em', color: c, border: `6px solid ${c}`, borderRadius: 8, padding: '6px 26px',
        WebkitMaskImage: `radial-gradient(circle at 30% 40%, #000 60%, rgba(0,0,0,0.75) 100%)`, maskImage: `radial-gradient(circle at 30% 40%, #000 60%, rgba(0,0,0,0.75) 100%)`}}>{text}</div>
    </div>
  );
};

/** A redaction bar over a line: it wipes on from `at` and (optionally) lifts away at `liftAt`, revealing what is under. */
export const Redact: React.FC<{at?: number; liftAt?: number; children: React.ReactNode}> = ({at = 0, liftAt, children}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const on = progress(f, at, 8, settle);
  const off = liftAt !== undefined ? progress(f, liftAt, 12, settle) : 0;
  return (
    <span style={{position: 'relative', display: 'inline-block'}}>
      {children}
      <span style={{position: 'absolute', left: -6, right: -6, top: '8%', bottom: '8%', background: p.ink, transformOrigin: off > 0 ? '100% 50%' : '0% 50%', transform: `scaleX(${on * (1 - off)})`}} />
    </span>
  );
};

/** A dark glass card (dark keynote): translucent surface, hairline border, a top highlight. */
export const GlassCard: React.FC<{width?: number | string; height?: number; padding?: number; at?: number; children?: React.ReactNode; style?: React.CSSProperties}> = ({width, height, padding = 40, at, children, style}) => {
  const p = usePalette();
  const f = useCurrentFrame();
  const ref = useRef<HTMLDivElement>(null);
  const k = at === undefined ? 1 : progress(f, at, 16, settle);
  useMeasure(ref, 'opaque', 'GlassCard', '', k > 0.5);
  return (
    <div ref={ref} {...checkAttr} style={{width, height, padding, boxSizing: 'border-box', borderRadius: p.radius, opacity: k, transform: `translateY(${(1 - k) * 30}px)`,
      // glass when the brand allows gradients; otherwise its own flat panel with a 1 px divider
      background: p.fx.gradients ? `linear-gradient(180deg, ${hexA('#FFFFFF', 0.09)}, ${hexA('#FFFFFF', 0.03)})` : p.surface,
      border: `1px solid ${p.fx.gradients ? hexA('#FFFFFF', 0.14) : p.line}`,
      boxShadow: [p.fx.gradients ? `inset 0 1px 0 ${hexA('#FFFFFF', 0.18)}` : '', dropShadow(p, '0 30px 80px rgba(0,0,0,0.45)') || ''].filter(Boolean).join(', ') || undefined, ...style}}>{children}</div>
  );
};

/** A diagonal light sweep across its children at `at` (titles, numbers, the logo). */
export const LightSweep: React.FC<{at: number; frames?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, frames = 26, children, style}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  if (!p.fx.gradients) return <div style={{position: 'relative', display: 'inline-block', ...style}}>{children}</div>;
  const k = interpolate(f, [at, at + frames], [-30, 130], clamp);
  const on = f >= at && f <= at + frames;
  return (
    <div style={{position: 'relative', display: 'inline-block', ...style}}>
      {children}
      {on ? <div style={{position: 'absolute', inset: '-10%', pointerEvents: 'none', mixBlendMode: 'overlay',
        background: `linear-gradient(105deg, transparent ${k - 12}%, rgba(255,255,255,0.65) ${k}%, transparent ${k + 12}%)`}} /> : null}
    </div>
  );
};

/** A soft glow of the brand colour behind its children. */
export const Glow: React.FC<{color?: string; size?: number; children: React.ReactNode; strength?: number}> = ({color, size = 120, children, strength = 0.45}) => {
  const p = usePalette();
  if (!p.fx.gradients) return <div style={{position: 'relative', display: 'inline-block'}}>{children}</div>;
  return (
    <div style={{position: 'relative', display: 'inline-block'}}>
      <div style={{position: 'absolute', inset: -size / 2, borderRadius: '50%', background: `radial-gradient(circle, ${hexA(color || p.primary, strength)} 0%, transparent 65%)`, pointerEvents: 'none'}} />
      <div style={{position: 'relative'}}>{children}</div>
    </div>
  );
};

/** Seeded drifting particles (dust, sparks): deterministic positions per frame. `seed` keeps each field different. */
export const Particles: React.FC<{count?: number; seed?: string; color?: string; size?: [number, number]; speed?: number; area?: [number, number, number, number]}> = ({count = 40, seed = 'p', color, size = [2, 6], speed = 0.6, area = [0, 0, 1920, 1080]}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const [ax, ay, aw, ah] = area;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {Array.from({length: count}, (_, i) => {
        const r = (k: string) => random(`${seed}-${i}-${k}`);
        const s = size[0] + r('s') * (size[1] - size[0]);
        const x = ax + ((r('x') * aw + f * speed * (r('vx') - 0.3) * 2) % aw + aw) % aw;
        const y = ay + ((r('y') * ah - f * speed * (0.4 + r('vy'))) % ah + ah) % ah;
        const tw = 0.4 + 0.6 * Math.abs(Math.sin(f / (18 + r('t') * 30) + r('p') * 6));
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: s, height: s, borderRadius: '50%', background: color || (p.fx.accentUi ? p.accent : p.primary), opacity: 0.25 + 0.5 * tw, filter: s > 4 ? 'blur(1px)' : undefined}} />;
      })}
    </AbsoluteFill>
  );
};

/** A glossy orb (CGI motion): a sphere lit from the top left, in a colour, with a specular highlight and a floor shadow. */
export const Orb: React.FC<{x: number; y: number; size: number; color?: string; float?: number}> = ({x, y, size, color, float = 10}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const c = color || p.primary;
  const dy = Math.sin(f / 26) * float;
  return (
    <div style={{position: 'absolute', left: x - size / 2, top: y - size / 2}}>
      <div style={{position: 'absolute', left: size * 0.1, top: size * 1.02, width: size * 0.8, height: size * 0.16, borderRadius: '50%', background: 'rgba(0,0,0,0.45)', filter: 'blur(14px)', transform: `scale(${1 - dy / 120})`}} />
      <div style={{width: size, height: size, borderRadius: '50%', transform: `translateY(${dy}px)`,
        background: `radial-gradient(circle at 32% 28%, ${mix(c, '#FFFFFF', 0.75)} 0%, ${c} 38%, ${mix(c, '#000000', 0.55)} 100%)`,
        boxShadow: `inset -${size * 0.08}px -${size * 0.1}px ${size * 0.2}px rgba(0,0,0,0.35), 0 0 ${size * 0.5}px ${hexA(c, 0.35)}`}}>
        <div style={{position: 'absolute', left: '22%', top: '16%', width: '24%', height: '14%', borderRadius: '50%', background: 'rgba(255,255,255,0.75)', filter: 'blur(4px)', transform: `translateY(${dy}px)`}} />
      </div>
    </div>
  );
};

/** An organic flat blob (flat vector): a seeded closed curve, gently breathing with the frame. */
export const Blob: React.FC<{x: number; y: number; size: number; color?: string; seed?: string; breathe?: number}> = ({x, y, size, color, seed = 'b', breathe = 0.03}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const n = 8;
  const pts = Array.from({length: n}, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    const r = size / 2 * (0.82 + random(`${seed}-${i}`) * 0.3) * (1 + Math.sin(f / 24 + i) * breathe);
    return [size / 2 + Math.cos(a) * r, size / 2 + Math.sin(a) * r];
  });
  const d = pts.map((pt, i) => {
    const nx = pts[(i + 1) % n];
    const mx = (pt[0] + nx[0]) / 2, my = (pt[1] + nx[1]) / 2;
    return `${i ? '' : `M ${(pts[n - 1][0] + pt[0]) / 2} ${(pts[n - 1][1] + pt[1]) / 2} `}Q ${pt[0]} ${pt[1]} ${mx} ${my}`;
  }).join(' ') + ' Z';
  return <svg style={{position: 'absolute', left: x - size / 2, top: y - size / 2, overflow: 'visible'}} width={size} height={size}><path d={d} fill={color || p.soft2} /></svg>;
};

/**
 * A screen camera (living screencast): a clipped window inside the safe area showing `children` (a rebuilt screen,
 * laid out at its own size); `keys` pan and zoom it: {f, x, y, s} = the content point at the window's top-left and the
 * zoom (>= 1 keeps text at or above its size). The window keeps a hairline frame and a soft shadow.
 */
export type ScreenKey = {f: number; x: number; y: number; s?: number};
export function screenCamera(keys: ScreenKey[], f: number): {x: number; y: number; s: number} {
  if (!keys.length) return {x: 0, y: 0, s: 1};
  if (f <= keys[0].f) return {x: keys[0].x, y: keys[0].y, s: keys[0].s ?? 1};
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1], b = keys[i];
    if (f <= b.f) {
      const t = interpolate(f, [a.f, b.f], [0, 1], {...clamp, easing: glide});
      return {x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, s: (a.s ?? 1) + ((b.s ?? 1) - (a.s ?? 1)) * t};
    }
  }
  const l = keys[keys.length - 1];
  return {x: l.x, y: l.y, s: l.s ?? 1};
}
export const ScreenCamera: React.FC<{keys: ScreenKey[]; x?: number; y?: number; width?: number; height?: number; children: React.ReactNode; enterAt?: number}> = ({keys, x = 116, y = 200, width = 1688, height = 814, children, enterAt}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const c = screenCamera(keys, f);
  const k = enterAt === undefined ? 1 : progress(f, enterAt, 16, settle);
  return (
    <div style={{position: 'absolute', left: x, top: y, width, height, overflow: 'hidden', borderRadius: p.radius, background: p.surface,
      boxShadow: [`0 0 0 1px ${p.line}`, dropShadow(p, '0 30px 70px rgba(0,0,0,0.18)')].filter(Boolean).join(', '), opacity: k, transform: `translateY(${(1 - k) * 40}px) scale(${0.97 + 0.03 * k})`}}>
      <div style={{position: 'absolute', left: 0, top: 0, transformOrigin: '0 0', transform: `translate(${-c.x * c.s}px, ${-c.y * c.s}px) scale(${c.s})`}}>{children}</div>
    </div>
  );
};

/** A tilted device in 3D (explainer 3D, CGI motion): a slab with a screen face; children are the screen's content. */
export const Device3D: React.FC<{x: number; y: number; width: number; height: number; ry?: number; rx?: number; at?: number; children?: React.ReactNode}> = ({x, y, width, height, ry = -18, rx = 8, at = 0, children}) => {
  const p = usePalette();
  const s = useSpring(at, 140, 18);
  const f = useCurrentFrame();
  return (
    <Stage3D perspective={2200}>
      <div style={{opacity: f < at ? 0 : 1}}>
        <Panel3D x={x} y={y + (1 - s) * 80} width={width} height={height} ry={ry * s + (1 - s) * (ry - 20)} rx={rx} depth={26} fill={mix(p.ink, '#000000', 0.2)} radius={p.radius + 14}>
          <div style={{position: 'absolute', inset: 14, borderRadius: p.radius + 4, overflow: 'hidden', background: p.surface}}>{children}</div>
        </Panel3D>
      </div>
    </Stage3D>
  );
};

/** Dark keynote: a mirrored, fading copy of the hero under it, like a stage floor. Only on the hero element. */
export const Reflect: React.FC<{gap?: number; strength?: number; children: React.ReactNode}> = ({gap = 12, strength = 0.22, children}) => {
  const check = useCheck();  // the mirror is decoration: check renders leave it out so its copy of the text is not measured
  const p = usePalette();
  if (!p.fx.gradients) return <div style={{position: 'relative', display: 'inline-block'}}>{children}</div>;
  return (
  <div style={{position: 'relative', display: 'inline-block'}}>
    {children}
    {check ? null : <div aria-hidden style={{position: 'absolute', left: 0, right: 0, top: `calc(100% + ${gap}px)`, height: '100%', transform: 'scaleY(-1)', opacity: strength, pointerEvents: 'none',
      WebkitMaskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), transparent 45%)', maskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), transparent 45%)'}}>{children}</div>}
  </div>
  );
};

const PlainBrandContext = createContext<Brand | null>(null);
/** Set by the composition root: the design system as the workspace saved it (before a preset re-tuned it). */
export const PlainBrandProvider = PlainBrandContext.Provider;

/**
 * Rebuilt product screens keep the product's own look in any style: inside ProductSurface the kit reads the design
 * system as saved (a light product stays light on a dark keynote stage). Wrap Window, ScreenCamera content and other
 * rebuilt UI in it; everything around it keeps the film's style.
 */
export const ProductSurface: React.FC<{children: React.ReactNode}> = ({children}) => {
  const plain = useContext(PlainBrandContext);
  return plain ? <BrandProvider value={plain}><StyleContext.Provider value={null}>{children}</StyleContext.Provider></BrandProvider> : <>{children}</>;
};
