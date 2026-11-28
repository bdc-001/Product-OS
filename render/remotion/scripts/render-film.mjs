/**
 * Renders a model-written launch film (backend/app/services/film_studio.py).
 *   node scripts/render-film.mjs <work dir> stills --frames=12,40,...   → <work>/stills/frame-N.png
 *   node scripts/render-film.mjs <work dir> video                       → <work>/film-raw.mp4 (no audio; mixed later)
 *        rendered at FILM_RENDER_SCALE × the composition (default 2: 3840x2160 from 1920x1080), CRF 17, x264 medium
 *   node scripts/render-film.mjs <work dir> check --frames=12,17,...    → <work>/check/report.json + check/frame-N.png
 *        renders the frames with props.check = true: the kit logs `__FILMCHECK__{json}` records (text boxes, opaque
 *        layers, click/key events, caption schedule), collected here and deduped; each frame is also saved as a
 *        small PNG (1/10 scale: 192x108 landscape, 108x192 portrait) for blank-frame and long-hold detection.
 * The film files (<work>/film/: Film.tsx, the pipeline's shell; shared.tsx and scene-<id>.tsx, model-written) were
 * checked before they get here (allowed imports only, no network, no dynamic code). The page it runs in is also locked: a Content-Security-Policy allows only the render's own files.
 */
import {bundle} from '@remotion/bundler';
import {openBrowser, renderMedia, renderStill, selectComposition} from '@remotion/renderer';
import {mkdir, readFile, rm, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [directory, mode] = process.argv.slice(2);
if (!directory || !['stills', 'video', 'check'].includes(mode)) throw new Error('Expected a work directory and stills|video|check');
const folder = path.resolve(directory);
const film = path.join(folder, 'film', 'Film.tsx');
const props = JSON.parse(await readFile(path.join(folder, 'film', 'props.json'), 'utf8'));
const inputProps = mode === 'check' ? {...props, check: true} : props;
const CHECK_PREFIX = '__FILMCHECK__';
const browserExecutable = process.env.REMOTION_BROWSER_EXECUTABLE || undefined;
const outDir = path.join(folder, `bundle-${mode}`);
const CSP = "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; " +
  "img-src 'self' data: blob:; media-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; frame-src 'none'; object-src 'none'";

const serveUrl = await bundle({
  entryPoint: path.join(root, 'src/studio/index.tsx'),
  publicDir: path.join(folder, 'media'),
  outDir,
  webpackOverride: (config) => ({
    ...config,
    resolve: {
      ...config.resolve,
      alias: {...(config.resolve?.alias || {}), '@film': film, '@studio/runtime': path.join(root, 'src/studio/runtime.tsx'), '@studio/kit': path.join(root, 'src/studio/kit/index.ts')},
      modules: [path.join(root, 'node_modules'), 'node_modules'],
    },
  }),
});
const index = path.join(outDir, 'index.html');
const html = await readFile(index, 'utf8');
await writeFile(index, html.replace(/<head>/i, `<head><meta http-equiv="Content-Security-Policy" content="${CSP}">`));
function requestedFrames(composition) {
  const arg = process.argv.find((a) => a.startsWith('--frames='));
  const frames = arg ? arg.slice('--frames='.length).split(',').filter(Boolean).map(Number) : [0];
  for (const frame of frames) {
    if (!Number.isInteger(frame) || frame < 0 || frame >= composition.durationInFrames) throw new Error(`Invalid frame ${frame}`);
  }
  return [...new Set(frames)];
}

let browser = null;
try {
  const composition = await selectComposition({serveUrl, id: 'StudioFilm', inputProps, browserExecutable, timeoutInMilliseconds: 60000});
  if (mode === 'stills') {
    const out = path.join(folder, 'stills');
    await mkdir(out, {recursive: true});
    const frames = requestedFrames(composition);
    browser = await openBrowser('chrome', {browserExecutable});
    for (const frame of frames) {
      try {
        await renderStill({composition, serveUrl, inputProps, browserExecutable, puppeteerInstance: browser, frame, imageFormat: 'png', output: path.join(out, `frame-${frame}.png`)});
      } catch (error) {
        console.error(`FILM_FRAME_FAILED ${frame}: ${String(error && error.message || error).split('\n')[0]}`);
        throw error;
      }
    }
    console.log(`Rendered ${frames.length} stills.`);
  } else if (mode === 'check') {
    const out = path.join(folder, 'check');
    await rm(out, {recursive: true, force: true});
    await mkdir(out, {recursive: true});
    const frames = requestedFrames(composition);
    const seen = new Set();
    const records = [];
    const onBrowserLog = (log) => {
      const text = String(log && log.text || '');
      const at = text.indexOf(CHECK_PREFIX);
      if (at < 0) return;
      const json = text.slice(at + CHECK_PREFIX.length);
      if (seen.has(json)) return;
      seen.add(json);
      try { records.push(JSON.parse(json)); } catch { /* a cut-off line: skip it */ }
    };
    // Remotion echoes page console lines to stdout; the records go to report.json only
    const echo = console.log;
    console.log = (...args) => { if (!args.some((a) => String(a).includes(CHECK_PREFIX))) echo(...args); };
    browser = await openBrowser('chrome', {browserExecutable, logLevel: 'warn'});
    // a few pages at once; each still is small (1/10 scale), the page work is the layout and the measurements
    const queue = [...frames];
    const lanes = Math.max(1, Math.min(Number(process.env.REMOTION_CONCURRENCY) || 4, queue.length));
    await Promise.all(Array.from({length: lanes}, async () => {
      while (queue.length) {
        const frame = queue.shift();
        try {
          await renderStill({composition, serveUrl, inputProps, browserExecutable, puppeteerInstance: browser, frame, imageFormat: 'png', scale: 0.1,
            onBrowserLog, logLevel: 'warn', output: path.join(out, `frame-${frame}.png`)});
        } catch (error) {
          queue.length = 0;
          console.error(`FILM_FRAME_FAILED ${frame}: ${String(error && error.message || error).split('\n')[0]}`);
          throw error;
        }
      }
    }));
    await writeFile(path.join(out, 'report.json'), JSON.stringify(records));
    console.log(`Checked ${frames.length} frames (${records.length} records).`);
  } else {
    const scale = Number(process.env.FILM_RENDER_SCALE) || 2;
    await renderMedia({composition, serveUrl, inputProps, browserExecutable, codec: 'h264', crf: 17, x264Preset: 'medium', pixelFormat: 'yuv420p',
      imageFormat: 'png', muted: true, scale, concurrency: Number(process.env.REMOTION_CONCURRENCY) || 4,
      outputLocation: path.join(folder, 'film-raw.mp4')});
    console.log(`Rendered the film at ${composition.width * scale}x${composition.height * scale}.`);
  }
} finally {
  if (browser) await browser.close({silent: true}).catch(() => null);
  await rm(outDir, {recursive: true, force: true});
}
