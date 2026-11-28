/**
 * Check mode (props.check === true): kit components report what they put on screen as `__FILMCHECK__` console
 * lines, collected by `render-film.mjs <work> check`. Nothing here runs in a normal render.
 *   text:    {kind:"text", frame, scene, id, text, x, y, w, h, fontSize, order}
 *   opaque:  {kind:"opaque", frame, scene, id, x, y, w, h, order}
 *   events:  {kind:"events", scene, events:[{type:"click"|"key", frame}]}
 *   caption: {kind:"caption", scene, words:[{text, frame}]}
 * Boxes are in composition px relative to the composition root, after transforms, cut to clipping ancestors
 * (overflow hidden); a text box is the box of its glyphs (a DOM Range over the element's contents). `order` is the element's index in document (paint) order among measured elements of the frame.
 * Elements that are hidden (opacity under 0.1 for text, 0.5 for opaque layers, or fully clipped) are not reported.
 */
import {useEffect, useLayoutEffect, type RefObject} from 'react';
import {continueRender, delayRender} from 'remotion';
import {fontsReady, report, useSceneInfo, useStudio} from '../runtime';
import {useClock} from './core';

const ATTR = 'data-filmcheck';

function visibleBox(el: HTMLElement, root: HTMLElement, minOpacity: number, tight: boolean) {
  const rootRect = root.getBoundingClientRect();
  const k = root.offsetWidth ? rootRect.width / root.offsetWidth : 1;
  const rect = el.getBoundingClientRect();
  if (rect.width < 1 || rect.height < 1) return null;
  // text: the box of the glyphs themselves (a block's width is not where its words are)
  let box: DOMRect = rect;
  if (tight) {
    const range = document.createRange();
    range.selectNodeContents(el);
    const r = range.getBoundingClientRect();
    if (r.width >= 1 && r.height >= 1) box = r;
  }
  let x0 = box.left, y0 = box.top, x1 = box.right, y1 = box.bottom;
  let opacity = 1;
  for (let node: HTMLElement | null = el; node && node !== root; node = node.parentElement) {
    const cs = getComputedStyle(node);
    if (cs.display === 'none' || cs.visibility === 'hidden') return null;
    opacity *= Number(cs.opacity || 1);
    if (node !== el && (cs.overflow === 'hidden' || cs.overflowX === 'hidden' || cs.overflowY === 'hidden')) {
      const r = node.getBoundingClientRect();
      x0 = Math.max(x0, r.left); y0 = Math.max(y0, r.top); x1 = Math.min(x1, r.right); y1 = Math.min(y1, r.bottom);
    }
    // a crop (clip-path: inset(...)) hides what lies outside it, like overflow
    const clip = cs.clipPath || '';
    if (clip.startsWith('inset(')) {
      const n = clip.slice(6).split('round')[0].replace(')', '').trim().split(/\s+/).map((v) => parseFloat(v) || 0);
      const top = n[0] ?? 0, right = n[1] ?? top, bottom = n[2] ?? top, left = n[3] ?? right;
      const r = node.getBoundingClientRect();
      const sx = node.offsetWidth ? r.width / node.offsetWidth : 1, sy = node.offsetHeight ? r.height / node.offsetHeight : 1;
      x0 = Math.max(x0, r.left + left * sx); y0 = Math.max(y0, r.top + top * sy); x1 = Math.min(x1, r.right - right * sx); y1 = Math.min(y1, r.bottom - bottom * sy);
    }
  }
  if (opacity < minOpacity || x1 - x0 < 1 || y1 - y0 < 1) return null;
  // the element's scale: the smaller of the two ratios (a rotated box is taller and wider than its text; for slight
  // tilts the smaller ratio is the true scale, so tilted text is not read as larger than it is)
  const sx = el.offsetWidth ? rect.width / el.offsetWidth : Infinity;
  const sy = el.offsetHeight ? rect.height / el.offsetHeight : Infinity;
  const scale = Number.isFinite(Math.min(sx, sy)) ? Math.min(sx, sy) : 1;
  const order = Array.prototype.indexOf.call(root.querySelectorAll(`[${ATTR}]`), el);
  const round = (v: number) => Math.round(v * 10) / 10;
  return {x: round((x0 - rootRect.left) / k), y: round((y0 - rootRect.top) / k), w: round((x1 - x0) / k), h: round((y1 - y0) / k),
    scale: scale / k, order};
}

/**
 * Measures `ref` after layout (and after the brand fonts load) and reports it: a text box (with its effective font
 * size) or an opaque layer. `visible` false skips the frame (not yet on screen). Put {...checkAttr} on the element.
 */
export function useMeasure(ref: RefObject<HTMLElement | null>, kind: 'text' | 'opaque', id: string, text = '', visible = true): void {
  const {check, root} = useStudio();
  const {abs} = useClock();
  const info = useSceneInfo();
  const scene = info.id;
  // past the row's own end the scene is only the backdrop of the next row's hand-over, and during its own entrance the
  // shell's hand-over is moving it into place: neither is measured
  const tail = (!!info.frames && abs - info.from >= info.frames) || (!!info.enter && abs - info.from < info.enter);
  useLayoutEffect(() => {
    if (!check || !visible || tail) return;
    const handle = delayRender(`check ${id}`);
    let live = true;
    fontsReady().then(() => {
      const el = ref.current;
      const base = root?.current;
      if (!live || !el || !base) return;
      const box = visibleBox(el, base, kind === 'text' ? 0.1 : 0.5, kind === 'text');
      if (!box) return;
      const {scale, ...rect} = box;
      if (kind === 'text') {
        const size = parseFloat(getComputedStyle(el).fontSize) || 0;
        report({kind, frame: abs, scene, id, text, ...rect, fontSize: Math.round(size * scale * 10) / 10, order: rect.order});
      } else {
        report({kind, frame: abs, scene, id, ...rect, order: rect.order});
      }
    }).catch(() => null).finally(() => continueRender(handle));
    return () => { live = false; };
  });
}

/** Spread on every measured element so `order` can be computed. */
export const checkAttr = {[ATTR]: ''} as Record<string, string>;

/** Reports a schedule of clicks and key presses (absolute frames) once per render in check mode. */
export function useEvents(events: {type: 'click' | 'key'; frame: number}[]): void {
  const {check} = useStudio();
  const scene = useSceneInfo().id;
  const key = JSON.stringify(events);
  useEffect(() => {
    if (check && events.length) report({kind: 'events', scene, events});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [check, scene, key]);
}

/** Reports when each caption word appears (absolute frames). */
export function useCaptionReport(words: {text: string; frame: number}[]): void {
  const {check} = useStudio();
  const scene = useSceneInfo().id;
  const key = JSON.stringify(words);
  useEffect(() => {
    if (check && words.length) report({kind: 'caption', scene, words});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [check, scene, key]);
}
