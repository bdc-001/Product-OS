# Brief for a /brag film run

The studio (services/brag_film.py) or an operator gives this brief to the agent that runs `/brag`, with the
placeholders filled: `{skill}` (the vendored `vendor/brag/skills/brag/SKILL.md`), `{pack}` (a pack built by
`python -m scripts.brag_pack feature`), `{run}` (an empty working folder), `{python}` (a Python with playwright, numpy,
PIL, librosa and soundfile), `{ffmpeg}` (an ffmpeg binary) and `{node}` (the folder with node). Text after the line is
the brief.

---

You are running `/brag` to make one product launch film, in two passes. **Pass 1** inspects, plans and draws the
storyboard, then stops. **Pass 2** starts when the studio replies "Pass 2" (with a person's notes when there are any),
and builds the film. The studio says which pass this is; without one, it is pass 1.

## Start
1. Read `{skill}` and follow its "Invocation dispatch". If you are Claude Opus 5.5, Claude Sonnet 5.5 or Claude Fable
   5.2 and no `--full` or `--voice` is asked, it hands you to `/brag-slim` (`slim.md` next to it): follow that for the
   rest of the run.
2. Work in `{run}` (the current directory). Deliverables go to `{run}/brag-output/`, intermediates in its `work/`.

## Inspect: the studio's brief comes first
The input is the pack at `{pack}` (read only); treat it as the project.
1. **First, read `{pack}/README.md`: the studio's brief.** It says what the film is, what the studio gives you (the
   design system, the music library, the sound effects, the b-roll library by use case, the product's outcome screens,
   the facts) and the rules. Then read the manifests it points to (`music.json`, `sounds.json`, `broll.json`,
   `screens/screen-text.json`, `brief.json`, `motion/catalog.md`: the motion effects library), look at the b-roll
   previews in `{pack}/broll/` and the screens in `{pack}/screens/`.
2. Then answer the skill's questions, plus a ninth: **which of the studio's assets serve each beat** (the music track
   and section, the sounds, the b-roll clips, the screens)?

## Fixed, never change it
- **A brief pack** (no `{pack}/script.md` and no `voice/` yet; README section 1 says so): you write the script from
  `brief.json` in Pass 1 (`brag-output/script.json` in the format README section 1 gives, and `script.md`), and time the
  storyboard on about 2.4 words a second. Before Pass 2 the studio records your approved script into the pack:
  `script.md` and `voice/` appear, and from then on the rules below hold for them.
- The script (`{pack}/script.md`) and the recorded voice (`{pack}/voice/narration.wav`, word times in
  `voice/words.json`) are final. Write no narration or copy beyond them: on-screen words come only from the script, the
  screens and the facts in `brief.json` (small illustrative UI labels are labelled as examples).
- Use the voice track as it is from 0.0 s. The film is `film_seconds` long (in `voice/words.json`): this overrides the
  skill's 15-25 s length. Keep every other creative law of the skill.
- The rules in the brief's section 8 (no settings, access or admin screens and no invented controls; captions only when
  the README says the operator asked for them, then line by line; no cross-fades between busy pictures; footage people
  never speak). Pacing is yours.

## Pass 1: plan and storyboard, then stop
0. In a brief pack, write the script first (`brag-output/script.json` and `script.md`): marketing that sells the
   outcome, problem first, from `brief.json` only, the required messages said, every line the narrator's. Never
   configuration or setup (settings paths, menus, connectors, sign-in steps) and no technical internals the buyer does
   not care about (pack README section 1).
1. **The beat sheet first** (pack README, storyboard principles): name the spine object and its state in every act, then
   write the visual idea for every script line: the picture that makes the line true, never a label.
2. In `brag-plan.md`, write the storyboard with the columns Scene | Time | Line idea | Shot size | Layers (ground /
   context / focal) | Hero (% of frame) | Keyword | Action | Tone | **Relation** | Transition | Sound | **Assets** (the
   music section, the sound ids and the b-roll clip ids it uses). One hero fills 40-60% of the frame; shot sizes move
   wide → medium → close; every frame has a ground, a context layer and a focal element; one main action per shot;
   the tone follows the colour script (dark before the reveal, light from it); the reveal, trust and admin beats show
   the product's real screens; keywords are 4 words or fewer and never repeat what the voice says. Relation is how the scene
   hands over to the next (the motion grammar), and Transition is a transition that relation allows.
3. Draw one key frame per scene at the film's size (the real layout, fonts and colours, not a sketch) and put them in
   `brag-output/storyboard.jpg`, a contact sheet labelled with each scene's id, time, shot size and keyword.
4. Write `brag-output/grammar.json` (every hand-over, the spine, the line ideas, the shots and the cards; the format is
   in the pack README's grammar and storyboard sections) and run `{python} {pack}/motion/check_grammar.py {pack}
   brag-output/grammar.json` until it prints `grammar: ok`.
5. Look at the sheet as a viewer: can every word meant to be read be read? Does each frame have one clear hero, filling
   it? Does any frame look empty, flat or like a slide? Does every line have a picture, not a label?
   Fix the plan and the frames, then **stop**: reply with the paths of `brag-plan.md` and `storyboard.jpg` (and, in a
   brief pack, `script.json` and the full script text) and a five-line summary of the angle, the spine object and
   the reveal. Animate nothing yet.

## Pass 2: build
In a brief pack, first re-time every scene to the recorded voice (`voice/words.json`): the real word times replace your
estimate. Update `grammar.json` to the final hand-over times and run the grammar checker again before the full render:
every hand-over now has to land on a line end or a comma of the voice. Apply the operator's notes to the plan and the storyboard first (redraw the frames they change), then animate in your
own way, keeping each scene's key frame as its settled moment. The motion library (`{pack}/motion/fx.js`, catalogue in
`motion/catalog.md`) gives you transitions, type, product-UI and shape effects that already follow the design system:
use any of them, combine them, or animate your own.

## Tools and limits
- Use only `{python}` and `{ffmpeg}` (a minimal build: decode through WAV and PNG, encode H.264 and AAC; mix audio in
  Python; always pass `-nostdin`; if it fails to load a library, set `DYLD_LIBRARY_PATH` to its folder). Node is in
  `{node}`.
- Install nothing system-wide, send nothing to any outside service, read no env or secret file, and change nothing
  outside `{run}`.
- Follow the skill's checks: stills of every scene and mid-transition (times from your cut list) before the full
  render; then check the file's frame count and a frame at a known time.
- Text you can read: every 0.5 s of the film, record each visible text element's box, its role (ui, headline or caption)
  and its rendered font size on screen (computed font size times every scale above it) in `work/check/text-boxes.json`
  (format in the pack README's write-back section). Before the full render, nothing meant to be read is under its
  floor: UI text 28 px, headlines 96 px, captions 40-48 px.
- Nearly still frames: after the render, measure the share of frames where no element visibly changes (count a line
  typing, a bar filling or a row building as motion: compare small regions, not the whole frame) and aim for 30-35% or
  less with the content's own action, never camera drift; note it in the run log.
- Sound: give the actions their sounds from `sounds.json` (pack README section 4): one sound family, peaks on their
  frames, well under the voice, a riser into a hit on the reveal; never a sound on every element, never harsh spikes,
  never sound that contradicts the picture.
- Before you stop or deliver, read the pack README's "Lessons from earlier films" and check your film against each one.
- Motion: choose your own moves within one motion language (pack README, "Motion that serves the shot"). Avoid what spoils
  a film: the same move on every shot (such as a push-in on each screen), camera drift added only so a frame is not still,
  moving while text is read, moving in and out on one shot, unrelated moves at once, and moves still drifting at the cut.

## Write back
- Deliver what the skill delivers (`brag.mp4` with the poster as frame 0, `brag.jpg`, `share-copy.txt`,
  `brag-plan.md`), `storyboard.jpg`, `grammar.json` (checked: `grammar: ok`), `work/check/text-boxes.json` and `assets-used.json`: `{"music": "<track id>", "sounds": ["<id>", ...], "broll": ["<clip id>", ...]}`.
- Keep `brag-output/work/run-log.md`: each step, decision, command, timing and problem.
- Reply with the output paths, the duration, frame count and resolution, the assets used, the total time and the main
  problems.
