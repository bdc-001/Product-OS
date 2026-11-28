# Launch film renderer

There are no film templates here. Each launch film is written and directed per workspace by Claude Opus 5.5
(`backend/app/services/film_studio.py`) from that workspace's own materials (Settings → Video materials) and design
system. The model writes the film as one React component; this folder only renders it.

- `src/studio/index.tsx`: the one composition (`StudioFilm`). It hosts the generated film file, aliased as `@film`.
- `src/studio/runtime.tsx`: the few helpers a film may import as `@studio/runtime` (`asset`, `LottieAsset`,
  `useBrand`, `BrandFonts`, `wordProgress`, `SceneProvider`, `useCheck`, `report`).
- `src/studio/kit/`: the building blocks a film may import as `@studio/kit` (camera rig, kinetic type, captions, UI
  primitives, pointer, wipes, data, logo reveal), all in the design system's colours and fonts; `catalog.json` is
  what the model reads. In a check render (`props.check`) they log their text boxes, opaque layers, click/key events
  and caption timings as `__FILMCHECK__{json}` lines. anime.js timelines run only through `useTimeline` (seeked to
  the frame, never free-running).
- `scripts/render-film.mjs <work dir> stills|video|check`: bundles `<work>/film/Film.tsx` with `<work>/media` as the
  public folder, locks the page with a Content-Security-Policy (only the render's own files load), then renders
  stills for review, the silent picture (`FILM_RENDER_SCALE`, default 2 = 3840x2160, CRF 17) or a check
  (`check/report.json` with the deduped records, plus `check/frame-N.png` at 1/10 scale). Sound is mixed
  afterwards by the backend.

Film code is checked before it gets here: allowed imports only (react, remotion, @remotion/lottie, @remotion/paths,
@remotion/shapes, @remotion/motion-blur, @studio/runtime, @studio/kit), no network, no dynamic code.

```bash
npm ci
node scripts/render-film.mjs /path/to/work stills --frames=15,45
node scripts/render-film.mjs /path/to/work check --frames=0,5,10
```
