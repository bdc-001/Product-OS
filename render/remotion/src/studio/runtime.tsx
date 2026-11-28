/**
 * The few helpers model-written films may import (`@studio/runtime`). Everything else in a film is drawn by the
 * film's own code. No network: files come from the render's staged media folder (staticFile).
 */
import React, {createContext, useContext, useEffect, useState, type RefObject} from 'react';
import {continueRender, delayRender, staticFile} from 'remotion';
import {Lottie, type LottieAnimationData} from '@remotion/lottie';

export type Word = {text: string; from: number; to: number; line?: number};
/** A spoken line of the transcript row: the narrator or a character (a non-English line carries its English subtitle). */
export type Line = {speaker: 'narrator' | 'agent' | 'customer'; character: string; text: string; language: string; subtitle: string; from: number; to: number};
/** One transcript row. Frames in lines, words and sfx are relative to the row's start. */
export type Scene = {id: string; from: number; frames: number; visual: string; onScreen: string; lines: Line[]; words: Word[];
  sfx: {at: number; note: string}[]; screens: string[]; narration: string;
  /** How this row hands over to the next (the film shell renders it; kit/transitions.tsx). */
  into?: {kind: string; frames: number; note?: string};
  /** The music's beats inside this shot (frames from its start): content may land on them. */
  beats?: number[];
  /** The film's first shot only: the headline fully on screen at frame 0 (the thumbnail). */
  thumbnail?: string};
export type Asset = {name: string; kind: string; notes?: string; seconds?: number | null; width?: number | null; height?: number | null; screen_id?: string};
export type Brand = Record<string, any>;
export type FilmProps = {scenes: Scene[]; brand: Brand; assets: Asset[]; title: string; product: string; width: number; height: number; fps: number; durationInFrames: number;
  /** Check mode: kit components report their boxes and schedules as `__FILMCHECK__` console lines (render-film.mjs check). */
  check?: boolean;
  /** The film's style (kit/styles.tsx STYLE_IDS); the composition root tunes the design system for it. */
  style?: string;
  /** The film's motion personality (kit catalogue `motion`). */
  motion?: string;
  /** The film's captions, line by line (absolute frames); the film shell draws them above every scene. */
  captions?: {from: number; to: number; text: string; label?: string; tone?: 'problem' | 'product'; highlight?: string[]}[]};

const BrandContext = createContext<Brand>({});
export const BrandProvider = BrandContext.Provider;
export function useBrand(): Brand {
  return useContext(BrandContext);
}

/**
 * What the composition root knows, for the kit: check mode, the absolute frame being rendered, the root element
 * (boxes are measured relative to it, in composition px) and the staged assets. Provided by src/studio/index.tsx.
 */
export type Studio = {check: boolean; frame: number; root: RefObject<HTMLDivElement | null> | null; assets: Asset[]};
const StudioContext = createContext<Studio>({check: false, frame: 0, root: null, assets: []});
export const StudioProvider = StudioContext.Provider;
export function useStudio(): Studio {
  return useContext(StudioContext);
}
/** Whether this render is a check render (props.check === true). */
export function useCheck(): boolean {
  return useContext(StudioContext).check;
}
/** The staged assets (logos, fonts, screenshots, photos) of this render. */
export function useAssets(): Asset[] {
  return useContext(StudioContext).assets;
}

/**
 * Which transcript row a component is in: the film shell wraps each scene in <SceneProvider value={{id, from, frames}}>.
 * `frames` = the row's own length; a scene keeps rendering a few frames past it under the next scene's hand-over;
 * `enter` = the frames of its own entrance (the previous row's hand-over).
 */
export type SceneInfo = {id: string; from: number; frames?: number; enter?: number};
const SceneContext = createContext<SceneInfo | null>(null);
export const SceneProvider = SceneContext.Provider;
/** The current scene's id and absolute start frame ({id: '', from: 0} outside a SceneProvider). */
export function useSceneInfo(): SceneInfo {
  return useContext(SceneContext) || {id: '', from: 0};
}
/** True when a SceneProvider wraps this component. */
export function useHasScene(): boolean {
  return useContext(SceneContext) !== null;
}

export const CHECK_PREFIX = '__FILMCHECK__';
/** Writes one check record as a console line (`__FILMCHECK__{json}`); render-film.mjs check collects them. */
export function report(record: Record<string, unknown>): void {
  // eslint-disable-next-line no-console
  console.log(CHECK_PREFIX + JSON.stringify(record));
}

/** The URL of a staged file (logos, fonts, images, animations, screenshots). */
export function asset(name: string): string {
  return staticFile(String(name || '').replace(/^\/+/, ''));
}

/** Which word of a scene is being spoken at a scene-relative frame (-1 before the first). */
export function wordProgress(scene: Scene, frame: number): {index: number; word: Word | null; progress: number} {
  const words = scene.words || [];
  let index = -1;
  for (let i = 0; i < words.length; i++) if (words[i].from <= frame) index = i;
  const word = index >= 0 ? words[index] : null;
  const progress = word ? Math.min(1, Math.max(0, (frame - word.from) / Math.max(1, word.to - word.from))) : 0;
  return {index, word, progress};
}

// Render-time waits (delayRender) are opened and closed by the loading promise itself, never by an effect: when React
// throws a render away (a scene crashed and its error boundary re-rendered), an effect never runs and its wait would
// stall the frame. One promise per file, shared by every component that reads it.
const lottieCache = new Map<string, Promise<LottieAnimationData | null>>();
function loadLottie(name: string): Promise<LottieAnimationData | null> {
  let promise = lottieCache.get(name);
  if (!promise) {
    const handle = delayRender(`Loading ${name}`);
    // Same-origin read of a staged file; films themselves cannot fetch.
    promise = window.fetch(asset(name)).then((r) => r.json()).catch(() => null).finally(() => continueRender(handle));
    lottieCache.set(name, promise);
  }
  return promise;
}

/** Plays a staged Lottie JSON (the file is read from the render's own media folder). */
export function LottieAsset({name, style, loop = false, playbackRate = 1}: {name: string; style?: React.CSSProperties; loop?: boolean; playbackRate?: number}) {
  const [data, setData] = useState<LottieAnimationData | null>(null);
  const [promise] = useState(() => loadLottie(name));
  useEffect(() => {
    let live = true;
    promise.then((json) => { if (live) setData(json); });
    return () => { live = false; };
  }, [promise]);
  if (!data) return null;
  return <Lottie animationData={data} loop={loop} playbackRate={playbackRate} style={style} />;
}

let fontsLoading: Promise<unknown> = Promise.resolve();
/** Resolves when the staged brand fonts are loaded (check-mode measurements wait for it). */
export function fontsReady(): Promise<unknown> {
  return fontsLoading.then(() => (typeof document !== 'undefined' && (document as any).fonts ? (document as any).fonts.ready : null));
}

let fontsStarted = false;
/** A workspace's own font file (AC-4629): its family, weight and style, staged under brand-fonts/. */
export type BrandFont = {family: string; file: string; weight?: string; style?: string};

/** Loads the design system's font files staged with the film (render it once at the root): the workspace's own files
 * with the family, weight and style `fonts` (brand.fonts) gives them, the built-in ones by their file name. The wait is
 * closed by the loading itself (see above), so a render React throws away never leaves it open. */
export function BrandFonts({assets, fonts = []}: {assets: Asset[]; fonts?: BrandFont[]}) {
  useState(() => {
    if (fontsStarted) return null;
    fontsStarted = true;
    const handle = delayRender('Loading fonts');
    const own = new Map((fonts || []).map((f) => [f.file, f]));
    const files = (assets || []).filter((a) => a.kind === 'font');
    fontsLoading = Promise.all(files.map((a) => {
      const spec = own.get(a.name);
      const family = spec ? spec.family : a.name.replace(/\.(ttf|otf|woff2?)$/i, '').replace(/[-_](Regular|Variable|Italic|Bold|Medium)$/i, '');
      const face = new FontFace(family, `url(${asset(a.name)})`, spec ? {weight: spec.weight || 'normal', style: spec.style || 'normal'} : {});
      return face.load().then((f) => { (document as any).fonts.add(f); }).catch(() => null);
    })).finally(() => continueRender(handle));
    return null;
  });
  return null;
}
