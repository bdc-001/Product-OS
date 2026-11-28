/**
 * Draws an fx `Node` tree into plain HTML, one frame at a time (for /brag runs and previews). Elements are reused by key
 * from frame to frame, so a film page calls `render(stage, scene(t))` for every frame it captures.
 *
 *   import {render} from './fx.js'      // or the global StudioFx.render
 *   render(document.getElementById('stage'), StudioFx.glitchSlices({from, to, p, env}))
 *   await StudioFx.ready(document.getElementById('stage'))   // images decoded and videos seeked before the capture
 */
import type {Node, Style} from './core';

const UNITLESS = new Set(['opacity', 'zIndex', 'fontWeight', 'lineHeight', 'flex', 'flexGrow', 'flexShrink', 'order', 'zoom']);

function applyStyle(el: HTMLElement | SVGElement, style: Style | undefined, previous: Style | undefined) {
  const s = (el as HTMLElement).style;
  if (previous) {
    for (const k of Object.keys(previous)) {
      if (!style || style[k] === undefined) (s as any)[k] = '';
    }
  }
  if (!style) return;
  for (const [k, v] of Object.entries(style)) {
    if (v === undefined) continue;
    const value = typeof v === 'number' && !UNITLESS.has(k) ? `${v}px` : String(v);
    if ((s as any)[k] !== value) (s as any)[k] = value;
  }
}

type Mounted = {el: HTMLElement; node: Node};
const STATE = new WeakMap<HTMLElement, Map<string, Mounted>>();

function create(node: Node): HTMLElement {
  const tag = node.tag || 'div';
  if (tag === 'svg') {
    const holder = document.createElement('div');
    holder.dataset.fx = 'svg';
    return holder;
  }
  return document.createElement(tag);
}

function update(el: HTMLElement, node: Node, prev: Node | undefined) {
  applyStyle(el, node.style, prev?.style);
  if (!el.style.position) el.style.position = 'absolute';
  if (node.text !== undefined) setText(el, node.text, Boolean(node.children?.length));
  if (node.svg !== undefined && (!prev || prev.svg !== node.svg)) el.innerHTML = node.svg; // trusted: built by fx only
  if (node.tag === 'img' && node.src && (el as HTMLImageElement).getAttribute('src') !== node.src) (el as HTMLImageElement).src = node.src;
  if (node.tag === 'video' && node.src) {
    const v = el as HTMLVideoElement;
    if (v.getAttribute('src') !== node.src) {
      v.muted = true;
      v.preload = 'auto';
      v.playsInline = true;
      v.src = node.src;
    }
    const want = node.time ?? 0;
    if (Math.abs(v.currentTime - want) > 1 / 120) {
      try {
        v.currentTime = want;
      } catch {
        /* not loaded yet: ready() waits */
      }
    }
  }
  if (node.tag === 'canvas' && node.draw) {
    const c = el as HTMLCanvasElement;
    const w = Math.max(1, Math.round(c.clientWidth || parseFloat(String(node.style?.width)) || 1920));
    const h = Math.max(1, Math.round(c.clientHeight || parseFloat(String(node.style?.height)) || 1080));
    if (c.width !== w) c.width = w;
    if (c.height !== h) c.height = h;
    const ctx = c.getContext('2d')!;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, w, h);
    node.draw(ctx, w, h);
  }
  renderChildren(el, node.children || []);
}

/** Text of an element: its whole content when it has no children, else a leading text node kept beside them. */
function setText(el: HTMLElement, value: string, hasChildren: boolean) {
  if (!hasChildren) {
    if (el.textContent !== value) el.textContent = value;
    return;
  }
  const first = el.firstChild;
  if (first && first.nodeType === 3) {
    if (first.nodeValue !== value) first.nodeValue = value;
  } else {
    el.insertBefore(document.createTextNode(value), first);
  }
}

function renderChildren(parent: HTMLElement, children: Node[]) {
  const before = STATE.get(parent) || new Map<string, Mounted>();
  const after = new Map<string, Mounted>();
  for (const [key, mounted] of before) {
    if (!children.some((n) => `${n.tag || 'div'}:${n.key}` === key)) mounted.el.remove();
  }
  children.forEach((node, index) => {
    const key = `${node.tag || 'div'}:${node.key}`;
    const mounted: Mounted = before.get(key) || {el: create(node), node: undefined as unknown as Node};
    const at = parent.children[index] || null;
    if (at !== mounted.el) parent.insertBefore(mounted.el, at);
    update(mounted.el, node, mounted.node);
    mounted.node = node;
    after.set(key, mounted);
  });
  STATE.set(parent, after);
}

/** Draws `node` as the only content of `stage` (the stage keeps its own size and position). */
export function render(stage: HTMLElement, node: Node): void {
  if (getComputedStyle(stage).position === 'static') stage.style.position = 'relative';
  renderChildren(stage, [node]);
}

/** Resolves when every image in `stage` is decoded and every video has seeked to its frame (call before a capture). */
export async function ready(stage: HTMLElement): Promise<void> {
  const waits: Promise<unknown>[] = [];
  stage.querySelectorAll('img').forEach((img) => {
    if (!img.complete) waits.push(new Promise((r) => img.addEventListener('load', r, {once: true})));
    else if ((img as any).decode) waits.push((img as HTMLImageElement).decode().catch(() => undefined));
  });
  stage.querySelectorAll('video').forEach((v) => {
    const video = v as HTMLVideoElement;
    if (video.readyState < 2 || video.seeking) {
      waits.push(new Promise((r) => {
        const done = () => r(undefined);
        video.addEventListener('seeked', done, {once: true});
        video.addEventListener('loadeddata', done, {once: true});
        setTimeout(done, 3000);
      }));
    }
  });
  if ((document as any).fonts?.ready) waits.push((document as any).fonts.ready);
  await Promise.all(waits);
}
