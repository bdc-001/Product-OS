/**
 * Brand moments built from the logo's own shapes: the staged `brand-mark.svg` is read and each of its shapes draws
 * in; the wordmark for the background (`brand-wordmark-light.svg` or `brand-wordmark.svg` on light,
 * `brand-wordmark-dark.svg` on dark, when staged; else `brand-logo-light.svg` / `brand-logo-dark.svg`) wipes in
 * beside it. Nothing here draws a logo of its own.
 */
import React, {useEffect, useRef, useState} from 'react';
import {continueRender, delayRender, interpolate, useCurrentFrame} from 'remotion';
import {asset, useAssets} from '../runtime';
import {checkAttr, useMeasure} from './check';
import {clamp, glide, onFill, progress, settle, slug, typeStyle, usePalette, useSpring} from './core';
import {MaskSlide} from './type';

type SvgDoc = {view: [number, number, number, number]; root: Element} | null;

const TAGS = new Set(['svg', 'g', 'path', 'circle', 'rect', 'ellipse', 'polygon', 'polyline', 'line', 'text', 'tspan', 'defs', 'lineargradient', 'radialgradient',
  'stop', 'clippath', 'mask', 'use', 'image', 'title']);
const SHAPES = new Set(['path', 'circle', 'rect', 'ellipse', 'polygon', 'polyline', 'line']);
const RENAME: Record<string, string> = {class: 'className', 'xlink:href': 'xlinkHref', 'xml:space': 'xmlSpace', 'xmlns:xlink': 'xmlnsXlink'};
const TAGCASE: Record<string, string> = {lineargradient: 'linearGradient', radialgradient: 'radialGradient', clippath: 'clipPath'};

const svgCache = new Map<string, Promise<SvgDoc>>();
function loadSvg(name: string): Promise<SvgDoc> {
  let promise = svgCache.get(name);
  if (!promise) {
    // the wait is closed by the loading itself, never by an effect a discarded render would skip
    const handle = delayRender(`Loading ${name}`);
    promise = window.fetch(asset(name)).then((r) => (r.ok ? r.text() : '')).then((text): SvgDoc => {
      if (!text) return null;
      const root = new DOMParser().parseFromString(text, 'image/svg+xml').documentElement;
      if (!root || root.nodeName.toLowerCase() !== 'svg') return null;
      const vb = (root.getAttribute('viewBox') || '').split(/[\s,]+/).map(Number);
      const w = parseFloat(root.getAttribute('width') || '') || 100;
      const h = parseFloat(root.getAttribute('height') || '') || 100;
      return {view: vb.length === 4 && vb.every(Number.isFinite) ? [vb[0], vb[1], vb[2], vb[3]] : [0, 0, w, h], root};
    }).catch((): SvgDoc => null).finally(() => continueRender(handle));
    svgCache.set(name, promise);
  }
  return promise;
}

/** Reads a staged SVG (same-origin, from the render's media folder) into a parsed document; null while loading or if missing. */
function useSvg(name: string | null): SvgDoc {
  const [doc, setDoc] = useState<SvgDoc>(null);
  const [promise] = useState(() => (name ? loadSvg(name) : null));
  useEffect(() => {
    if (!promise) return;
    let live = true;
    promise.then((d) => { if (live && d) setDoc(d); });
    return () => { live = false; };
  }, [promise]);
  return doc;
}

function styleObject(text: string): React.CSSProperties {
  const out: Record<string, string> = {};
  for (const part of text.split(';')) {
    const [k, ...v] = part.split(':');
    if (k && v.length && !/url\s*\(\s*['"]?(?!#)/i.test(v.join(':'))) out[k.trim().replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v.join(':').trim();
  }
  return out as React.CSSProperties;
}

/**
 * The SVG's elements as React elements (shape tags, gradients and text only; no scripts, event handlers or outside
 * references). `animate(i, props)` may change the props of the i-th drawable shape (paths, circles, text, ...).
 */
function toReact(node: Element, animate: (i: number, tag: string, props: Record<string, any>) => Record<string, any>, counter = {i: 0}, key = '0'): React.ReactNode {
  const tag = node.nodeName.toLowerCase();
  if (!TAGS.has(tag)) return null;
  const props: Record<string, any> = {key};
  for (const attr of Array.from(node.attributes)) {
    const name = attr.name.toLowerCase();
    const value = attr.value;
    if (name.startsWith('on')) continue;
    if ((name === 'href' || name === 'xlink:href') && !(value.startsWith('#') || /^data:image\/(png|jpe?g|gif|webp);/i.test(value))) continue;
    if (name === 'style') { props.style = styleObject(value); continue; }
    if (/url\s*\(\s*['"]?(?!#)/i.test(value)) continue;
    props[RENAME[name] || name.replace(/[-:]([a-z])/g, (_, c) => c.toUpperCase())] = value;
  }
  const children: React.ReactNode[] = [];
  node.childNodes.forEach((child, j) => {
    if (child.nodeType === 3) children.push(child.textContent);
    else if (child.nodeType === 1) children.push(toReact(child as Element, animate, counter, `${key}.${j}`));
  });
  const drawable = SHAPES.has(tag) || tag === 'text' || tag === 'image';
  const inDefs = !!node.closest('defs, clipPath, clippath, mask');
  const final = drawable && !inDefs ? animate(counter.i++, tag, props) : props;
  return React.createElement(TAGCASE[tag] || tag, final, ...children);
}

/** Paint attributes set on the SVG root (inherited by its shapes). */
function rootPaint(root: Element): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [attr, prop] of [['fill', 'fill'], ['stroke', 'stroke'], ['stroke-width', 'strokeWidth'], ['font-family', 'fontFamily'], ['font-weight', 'fontWeight']]) {
    const v = root.getAttribute(attr);
    if (v && !/url\s*\(/i.test(v)) out[prop] = v;
  }
  return out;
}

/** Draws a parsed SVG at `height` px; each shape strokes on then fills from `at`, `stagger` frames apart. */
const DrawnSvg: React.FC<{doc: NonNullable<SvgDoc>; height: number; at: number; stagger?: number; frames?: number}> = ({doc, height, at, stagger = 3, frames = 18}) => {
  const f = useCurrentFrame();
  const [vx, vy, vw, vh] = doc.view;
  const sw = Math.max(vw, vh) * 0.012;
  const counter = {i: 0};
  const animate = (i: number, tag: string, props: Record<string, any>) => {
    const start = at + i * stagger;
    const draw = progress(f, start, frames, glide);
    const fill = progress(f, start + frames * 0.55, frames * 0.6, settle);
    if (fill >= 1) return props;
    if (tag === 'text' || tag === 'image') return {...props, opacity: fill, transform: `translate(0 ${(1 - fill) * vh * 0.08})`};
    const paint = props.fill && props.fill !== 'none' ? props.fill : props.stroke || 'currentColor';
    return {...props, pathLength: 1, stroke: props.stroke && props.stroke !== 'none' ? props.stroke : paint, strokeWidth: props.strokeWidth || sw,
      strokeDasharray: 1, strokeDashoffset: 1 - draw, strokeOpacity: props.stroke && props.stroke !== 'none' ? 1 : 1 - fill * fill,
      fillOpacity: fill * Number(props.fillOpacity ?? 1)};
  };
  return (
    <svg width={(height * vw) / vh} height={height} viewBox={`${vx} ${vy} ${vw} ${vh}`} style={{overflow: 'visible', display: 'block'}}>
      <g {...rootPaint(doc.root)}>{(Array.from(doc.root.childNodes) as ChildNode[]).filter((c) => c.nodeType === 1).map((c, i) => toReact(c as Element, animate, counter, String(i)))}</g>
    </svg>
  );
};

/** The whole logo SVG drawn flat (no per-shape animation). */
const FlatSvg: React.FC<{doc: NonNullable<SvgDoc>; height: number}> = ({doc, height}) => {
  const [vx, vy, vw, vh] = doc.view;
  return (
    <svg width={(height * vw) / vh} height={height} viewBox={`${vx} ${vy} ${vw} ${vh}`} style={{overflow: 'visible', display: 'block'}}>
      <g {...rootPaint(doc.root)}>{(Array.from(doc.root.childNodes) as ChildNode[]).filter((c) => c.nodeType === 1).map((c, i) => toReact(c as Element, (_i, _t, p) => p, {i: 0}, String(i)))}</g>
    </svg>
  );
};

/**
 * The logo arriving: the mark springs in while its own shapes draw on (stroke, then fill), then the wordmark wipes
 * in beside it as the lockup centres. `on` = the background it sits on (picks brand-logo-dark.svg for 'dark').
 * `lockup` (default: when a wordmark for that background is staged) = mark + wordmark; otherwise the mark draws in and the full
 * logo file wipes in after it (when the logo already contains the mark). `size` = the mark's height in px.
 * Pair with an impact on `at` and a soft swoosh on the wordmark (`at` + 14).
 */
export const LogoReveal: React.FC<{at?: number; size?: number; on?: 'light' | 'dark'; lockup?: boolean; style?: React.CSSProperties}> = ({at = 0, size = 180, on = 'light', lockup, style}) => {
  const f = useCurrentFrame();
  const names = new Set(useAssets().map((a) => a.name));
  const wordmark = (on === 'dark' ? ['brand-wordmark-dark.svg'] : ['brand-wordmark-light.svg', 'brand-wordmark.svg']).find((n) => names.has(n));
  const hasWordmark = !!wordmark;
  const logoName = wordmark || (on === 'dark' ? 'brand-logo-dark.svg' : 'brand-logo-light.svg');
  const useLockup = lockup ?? hasWordmark;
  const mark = useSvg(names.has('brand-mark.svg') ? 'brand-mark.svg' : null);
  const word = useSvg(names.has(logoName) ? logoName : null);
  const s = useSpring(at, 200, 16);
  const wipeAt = at + 14;
  const wipe = progress(f, wipeAt, 18, settle);
  const wordH = size * 0.62;
  const wordW = word ? (wordH * word.view[2]) / word.view[3] : 0;
  const gap = size * 0.28;
  if (useLockup || !word) {
    // the mark starts centred and slides left as the wordmark opens beside it
    const shift = word ? ((wordW + gap) / 2) * (1 - wipe) : 0;
    return (
      <div style={{display: 'flex', alignItems: 'center', gap, opacity: f < at ? 0 : 1, ...style}}>
        <div style={{transform: `translateX(${shift}px) scale(${0.6 + 0.4 * s})`}}>{mark ? <DrawnSvg doc={mark} height={size} at={at} /> : null}</div>
        {word ? <div style={{clipPath: `inset(-10% ${(1 - wipe) * 100}% -10% 0)`, transform: `translateX(${(1 - wipe) * -40 + shift}px)`}}><FlatSvg doc={word} height={wordH} /></div> : null}
      </div>
    );
  }
  // mark first; it glides to where the full logo's own mark sits (its left end, at the logo's height), then the full
  // logo takes its place, so two marks are never seen at once
  const logoH = wordH * 1.2;
  const logoW = word ? (logoH * word.view[2]) / word.view[3] : 0;
  const markW = mark ? (logoH * mark.view[2]) / mark.view[3] : 0;
  const move = progress(f, wipeAt, 14, glide);
  const swap = progress(f, wipeAt + 12, 8, glide);
  const toX = -(logoW - markW) / 2;
  const toScale = logoH / size;
  return (
    <div style={{position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', height: size, opacity: f < at ? 0 : 1, ...style}}>
      {mark && swap < 1 ? <div style={{position: 'absolute', transform: `translateX(${toX * move}px) scale(${(0.6 + 0.4 * s) * (1 + (toScale - 1) * move)})`}}><DrawnSvg doc={mark} height={size} at={at} /></div> : null}
      {/* the words wipe open right of the glided mark; the logo's own mark shows only once the separate one is gone */}
      <div style={{clipPath: mark ? `inset(-10% ${(1 - move) * (logoW - markW)}px -10% ${swap < 1 ? markW : 0}px)` : `inset(-10% ${(1 - wipe) * 100}% -10% 0)`}}>
        <FlatSvg doc={word} height={logoH} />
      </div>
    </div>
  );
};

/**
 * The closing card: LogoReveal, then the line (a TYPE.title promise) sliding up, a rule drawing across, and up to
 * three small details (a URL, an availability note). Centred in the frame; `on` = the background it sits on.
 */
export const EndCard: React.FC<{at?: number; line: string; details?: string[]; on?: 'light' | 'dark'; size?: number; lockup?: boolean}> = ({at = 0, line, details = [], on = 'light', size = 160, lockup}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const lineRef = useRef<HTMLDivElement>(null);
  const fg = on === 'dark' ? onFill(p.deep, p.ink) : p.ink;
  const lineAt = at + 26;
  const rule = interpolate(f, [lineAt + 8, lineAt + 30], [0, 1], {...clamp, easing: glide});
  useMeasure(lineRef, 'text', `EndCard:${slug(line)}`, line, f >= lineAt);
  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 40}}>
      <LogoReveal at={at} size={size} on={on} lockup={lockup} />
      <MaskSlide at={lineAt}><div ref={lineRef} {...checkAttr} style={{...typeStyle(p, 'title'), color: fg, textAlign: 'center', maxWidth: 1400}}>{line}</div></MaskSlide>
      <div style={{width: 220 * rule, height: 4, borderRadius: 2, background: p.primary}} />
      {details.length ? (
        <div style={{display: 'flex', gap: 48, flexWrap: 'wrap', justifyContent: 'center'}}>
          {details.slice(0, 3).map((d, i) => <Detail key={i} text={d} at={lineAt + 24 + i * 6} color={on === 'dark' ? fg : p.muted} />)}
        </div>
      ) : null}
    </div>
  );
};

const Detail: React.FC<{text: string; at: number; color: string}> = ({text, at, color}) => {
  const f = useCurrentFrame();
  const p = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  const k = progress(f, at, 12);
  useMeasure(ref, 'text', `EndDetail:${slug(text)}`, text, f >= at);
  return <div ref={ref} {...checkAttr} style={{...typeStyle(p, 'label'), fontWeight: 500, color, opacity: k, transform: `translateY(${(1 - k) * 14}px)`, whiteSpace: 'nowrap'}}>{text}</div>;
};
