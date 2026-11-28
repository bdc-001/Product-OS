/**
 * The motion effects library (`fx`, src/studio/fx) in Remotion: `<FxNode>` draws any effect's Node tree, `useFxTime()`
 * gives the scene's local seconds. The same trees draw in plain HTML for /brag runs (fx/dom.ts), so a frame looks the same
 * in both.
 *
 *   import {fx, FxNode, useFxTime, useFxEnv} from '@studio/kit';
 *   const t = useFxTime(); const env = useFxEnv();
 *   return <FxNode node={fx.typeCaret({text: 'Ask anything', t, env})} />;
 */
import React, {useLayoutEffect, useRef} from 'react';
import {Img, OffthreadVideo, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Brand, Env, Node} from '../fx/core';
import {useBrand} from '../runtime';
import {usePalette} from './core';

export * as fx from '../fx';
/** The fx motion tokens (easings, durations with the film stretch, stagger, settle spring) for scenes: `motionTokens.dur('long2')`. */
export * as motionTokens from '../fx/tokens';

/** Seconds since the scene started. */
export function useFxTime(): number {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return frame / fps;
}

/** The effect environment for this film: its frame size and the design system's palette as an fx Brand. */
export function useFxEnv(extra: Partial<Env> = {}): Env {
  const {width, height} = useVideoConfig();
  const p = usePalette();
  const raw = (useBrand() || {}) as Record<string, any>;
  const effects = raw.effects || {};
  const brand: Brand = {
    primary: p.primary, deep: p.deep, accent: p.accent, ink: p.ink, muted: p.muted, surface: p.surface, background: p.background,
    soft: p.soft, soft2: p.soft2, line: p.line, success: p.success, warning: p.warning, danger: p.danger,
    display: p.display, body: p.body, radius: p.radius, dark_ground: raw.dark_ground ?? effects.dark_ground ?? null, effects,
  };
  return {w: width, h: height, brand, ...extra};
}

/** A footage clip showing second `time` of the clip on this frame (the clip runs at the film's speed). */
const VideoNode: React.FC<{node: Node; style: React.CSSProperties}> = ({node, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const startFrom = Math.max(0, Math.round((node.time ?? 0) * fps) - frame);
  return <OffthreadVideo src={node.src!} muted style={style} startFrom={startFrom} />;
};

const CanvasNode: React.FC<{node: Node}> = ({node}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const frame = useCurrentFrame();
  useLayoutEffect(() => {
    const c = ref.current;
    if (!c || !node.draw) return;
    const w = Math.max(1, Math.round(c.clientWidth || 1920));
    const h = Math.max(1, Math.round(c.clientHeight || 1080));
    if (c.width !== w) c.width = w;
    if (c.height !== h) c.height = h;
    const ctx = c.getContext('2d')!;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, w, h);
    node.draw(ctx, w, h);
  }, [node, frame]);
  return <canvas ref={ref} style={{position: 'absolute', ...(node.style as React.CSSProperties)}} />;
};

/** Draws an fx Node tree. */
export const FxNode: React.FC<{node: Node}> = ({node}) => {
  const style = {position: 'absolute', ...(node.style as React.CSSProperties)} as React.CSSProperties;
  const children = (node.children || []).map((child) => <FxNode key={`${child.tag || 'div'}:${child.key}`} node={child} />);
  switch (node.tag) {
    case 'canvas':
      return <CanvasNode node={node} />;
    case 'img':
      return node.src ? <Img src={node.src} style={style} /> : null;
    case 'video':
      return node.src ? <VideoNode node={node} style={style} /> : null;
    case 'svg':
      return <div style={style} dangerouslySetInnerHTML={{__html: node.svg || ''}} />; // trusted: built by fx only
    case 'span':
      return <span style={style}>{node.text}{children}</span>;
    default:
      return <div style={style}>{node.text}{children}</div>;
  }
};
