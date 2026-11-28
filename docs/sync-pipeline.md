# The workspace sync

How Loop keeps a workspace up to date with its code, its Google Sheet and its market. This document describes the
code as it is (checked against `backend/app` and `frontend/app`); the short contract for agents is in `AGENTS.md`.

## In one picture

```
 Settings → Pipelines → Sync                   each component: Off · Manual only · Every hour · Every day ·
                                                                Weekdays · Once a week (· Custom cron)
 ┌────────────────────┬───────────────────────────────────────────────────────────────────────────────────┐
 │ Code and branches  │ for each tracked repository: clone or fetch, pull the product branch, index,      │
 │                    │ list branches                                                                     │
 │ Release notes      │ for each tracked repository: fetch, then queue its daily release                  │
 │ Feature discovery  │ for each tracked repository: fetch, Sheet in, discover, Sheet out                 │
 │ Google Sheet sync  │ for each tracked repository: Sheet in, Sheet out (no fetch, no AI)                │
 │ Market watch       │ once for the workspace: competitor and industry news                              │
 ├────────────────────┼───────────────────────────────────────────────────────────────────────────────────┤
 │ Sales sync         │ only when added: once, as its own run: HubSpot deals, then members' meetings      │
 │ Storage cleanup    │ only when added: once, as its own run: delete server copies already in Drive      │
 └────────────────────┴───────────────────────────────────────────────────────────────────────────────────┘
 "Sync everything now" (pipeline id `daily-sync`) runs the jobs in its list that are Included and not Off,
 always in this order. With no saved list, the list is the first five, all Included.
```

- Each component is its own pipeline with its own schedule, last run and **Sync now** button.
- A component that reads code fetches its repository first when it runs on its own (Release notes, Feature discovery),
  so no component waits for another. Google Sheet sync reads no code and does not fetch; Market watch has no
  repository. Inside Sync everything, Code and branches brings the code in for the jobs after it.
- One failing component, or one failing repository inside a component, never stops the others.
- Sales sync and Storage cleanup are pipelines of their own too.

## What starts a sync, when and where

| Trigger | What runs | Code |
|---|---|---|
| A component's schedule (cron in the workspace time zone) | That component | `pipelines/scheduler.py` (`tick`, `due_configs`, `fire`) |
| **Sync now** on a component (Settings → Pipelines → Sync, or the pipeline's page) | That component | `POST /api/pipelines/{id}/run` |
| **Sync everything now** (Settings → Pipelines → Sync; Home lists it with the other pipelines and a Run button) | The jobs in its list that are Included and not Off, in Loop's order ([Sync everything](#sync-everything)) | `POST /api/pipelines/daily-sync/run` → task `refresh`, `services/refresh.py::refresh_platform` |
| **Update now** in the top bar (`frontend/app/pulse.tsx`) | The same Sync everything run, started directly: it skips Sync everything's Off switch and its readiness check (only the AI models check in `jobs.enqueue` applies) | `POST /api/refresh` (`api/routers/platform.py`) |
| Scheduler maintenance | Storage cleanup, when no `storage-cleanup` run of any status exists in the last 23 hours, unless it is Off | `scheduler._daily_storage_cleanup` |
| Command line | Any one pipeline, in that process | `python -m app run <pipeline> --workspace <slug>` |

- **Where:** the scheduler runs in the API process, or in a standalone worker (`pipelines/worker.py`), whenever
  `RUN_SCHEDULER` is on (the default). Only one process schedules: the leader holds a Postgres advisory lock. A run is
  a row in `runs`; a worker (the API's inline worker or a worker container) claims it, holds a lease and sends
  heartbeats.
- **When:** each schedule is a 5-field cron in the workspace's time zone (Settings → General). The scheduler looks for
  due rows every 30 seconds, reads only due rows (`pipeline_configs.next_fire_at`) and fires each one once.
  Maintenance (Launches text, Storage cleanup, code indexes, missed-schedule alerts) runs every 10 minutes; retention
  every 23 hours.
- **One at a time:** one active run per kind (`uq_runs_one_active_per_kind`); a second start returns the active run.
- **Off / Manual only:** Off = `pipeline_configs.enabled = false` (never runs; Sync now answers 409 `<name> is turned off
  for this workspace.`; Sync everything skips it). Manual only = enabled, `schedule_enabled = false`. **Included**
  is a separate switch: it decides only whether Sync everything runs the job ([Sync everything](#sync-everything)).
- **Sync everything has no schedule.** `PATCH` refuses one (400) and the scheduler never fires it (`SYNC_RUNNERS`). It
  has its own Off switch; Run now then answers 409 "Sync everything is turned off for this workspace."
- **Storage cleanup has no cron in the UI** (Settings shows Off or "Every day (automatic)"). The daily start is
  hard-coded in scheduler maintenance; the catalog flag `auto_daily` only tells the UI to show it that way. The API
  itself does not refuse a schedule on it.
- **Marketing-only workspaces:** schedules of hidden pipelines are kept but never fired.
- **Default times.** A component's schedule starts as the catalog time when an admin turns it on:

  | Pipeline | Default cron |
  |---|---|
  | `codebase`, `market-watch`, `sales-sync` | `0 8 * * *` |
  | `release-notes` | `15 8 * * *` |
  | `feature-discovery` | `30 8 * * *` |
  | `sheet-sync` | `45 8 * * *` |
  | `daily-sync`, `storage-cleanup` | none |

- **New workspaces** start with every component on **Manual only**; an admin picks the frequencies. Sync everything runs
  the five components, all included, until someone changes its list (existing workspaces too).
- **Existing workspaces** (migration 0049): a workspace whose Daily sync was enabled **and** scheduled got that time on
  every component, spaced as the Daily sync ran them: code and market watch at the start, releases +15 min, discovery
  +30 min, the Sheet +45 min. The offset is not added when the cron's minute or hour is not a plain number, or when it
  would cross midnight. A component that already had its own schedule kept it. Daily sync's own schedule was turned off.
- **Workspace seeds:** `SCHEDULED_PIPELINES` names the components to schedule (catalog times). An older seed's
  `"daily-sync"` means all five (`workspace_seed._scheduled`).

## The components

Each component loops over `repos.work_targets(db)` (every tracked repository, Settings → Repositories → Tracked)
inside `repos.use_repository(repo)`, so every service reads "the current repository". A workspace with no repository
rows at all gets one pass on the local checkout (`repository:0`). Market watch runs once.

### 1. Code and branches (`codebase`, task `index`)

- **Inputs:** the repository's remote (its credential, `repos.git_auth`), its product branch.
- **Steps:** clone if it was never synced (`repos.fetch`) → pull and index the product branch under the checkout lock
  (`codebase.update_index`) → fetch and list recent branches (`list_recent_branches`). `services/refresh.py::sync_code`.
  The run reports the steps `codebase` and `branches`.
- **Outputs:** the server-managed mirror under `/srv/data/workspaces/ws-<id>/repos/<rid>/`, the code index (codebase
  snapshot), the branch list.
- **Used by:** Codebase questions, release notes, feature research for campaigns.
- **Shares its kind:** a Codebase-page re-index is also kind `index`, so Sync now then returns that run. Repository
  syncs from Settings and `code_index.daily_refresh` (`repo-sync` runs) carry `pipeline_id = "codebase"`, so they show
  as Code and branches runs.

### 2. Release notes (`release-notes`, task `release-detect`)

- **Inputs:** the default branch's history under the repository's mainline paths (`mainline_path_scopes`).
- **Steps:** fetch → `release_worker.detect_and_enqueue(repository=…)`: one daily `ReleaseJob` (`release/<date>` in the
  workspace zone) with the changes merged since the previous one (the first release covers the last day; at most 200
  commits) → its job extracts features, captures screenshots, writes the notes, the PDF and the Google Doc.
- **Outputs:** `release_jobs` rows; notes on the Releases page; files in Drive when Drive is set up. The run's result
  adds `queued`, `jobs` and a message ("No product changes since the last release." or "Today's release already exists,
  or nothing merged since the last one.").
- **Once a day:** **Sync now** on this component forces a release of whatever merged since the last one. Every other
  start (its schedule, a Retry, the CLI, and **Sync everything**, even when started by hand) makes at most one release
  a day.

### 3. Feature discovery (`feature-discovery`, task `marketing-discovery`)

- **Inputs:** the changes released since the last scan (`MarketingScan` per repository), the workspace profile (buyers,
  launch rules), AI models.
- **Steps:** fetch → pull the repository's Sheet tab → fill missing release dates (`fill_release_dates`) → assess each
  new change window (`assess_release_batch`, exact evidence quote, sellability; release merges and mainline commits) →
  hide features that are not sellable → push the tab. `marketing_manager.sync_released_features`.
- **One at a time:** discovery holds an exclusive lock; a second run fails with "Marketing discovery is still running in
  another worker; …".
- **A blocked remote:** on its own run the repository fails ("Remote fetch blocked; local release history may be
  stale."); inside Sync everything it is only a note on the step.
- **Outputs:** `marketing_features` rows (Launches), the discovery audit (`marketing/discovery/*.json`, one folder for
  the workspace), the Sheet tab.
- **Budgets:** 40 windows or 20 minutes per run; windows left over are a warning and are read next run; a change with
  more than 60 windows waits for an admin (Launches → More actions → Discovery windows to review, shown only when there
  are some).
- **Failed windows:** retried after new ones; after `MAX_WINDOW_FAILURES` (3) they wait for an admin's Retry. A Retry
  gives the window one more try; another failure sends it back to review.
- **Sheet:** discovery always syncs its own tab around it, even when the Google Sheet sync component is Off or not
  included in Sync everything.

### 4. Google Sheet sync (`sheet-sync`, task `sheet-sync`)

- **Inputs:** the repository's Sheet tab (Settings → Connections → Google, `sheet_id`). Needs no AI models and no
  fetch.
- **Steps:** pull (`gsheets.pull_into`, three-way merge against each feature's `sheet_baseline`) → push
  (`gsheets.push_from`). `services/refresh.py::sheet_pass`.
- **Outputs:** Launches take edits made in the Sheet; the tab shows Launches.
- **Rules:** never writes after a failed read; without a Sheet it does nothing ("No Google Sheet is set up").
- **Why a component of its own:** people edit the Sheet during the day; an hourly Sheet sync keeps both sides close
  without running discovery (and its AI cost) every hour.

### 5. Market watch (`market-watch`, task `competitive_refresh`)

- **Inputs:** the workspace's competitors, watches and market topics (Settings → Market watch).
- **Steps:** `competitive.refresh_all(include_ai=False)`: competitor news, changelogs, blogs, pricing pages, G2 and the
  industry, compliance and integration watches; relevance is rule based (`news_relevance`). Watches in the "ai"
  category (the AI radar) are skipped.
- **AI models:** it makes no AI call, but the pipeline requires AI models (`llm`), so it is refused without them.
- **Outputs:** `competitor_signals`, `market_signals`, pricing snapshots (Market watch page). Its own run reports the
  step `competitive`; inside Sync everything the step is `competitors`.

## Sync everything

**Sync everything** (pipeline `daily-sync`, task `refresh`, `refresh.refresh_platform`) runs the jobs in a list, in a
fixed order. Each workspace keeps its own list in Settings → Pipelines → Sync. Sync everything has no schedule of its
own, and it still needs AI models.

### Which jobs can join, and their order

Only these seven jobs can be in the list. Loop always runs them in this order. People cannot change the order.

| # | Job | How Sync everything runs it |
|---|---|---|
| 1 | Code and branches (`codebase`) | For each tracked repository |
| 2 | Release notes (`release-notes`) | For each tracked repository |
| 3 | Feature discovery (`feature-discovery`) | For each tracked repository, with its Sheet tab before and after |
| 4 | Google Sheet sync (`sheet-sync`) | For each tracked repository, only when discovery does not run (for example, it is not included) |
| 5 | Market watch (`market-watch`) | Once for the workspace, inside the Sync everything run |
| 6 | Sales sync (`sales-sync`) | Once for the workspace, as its own run |
| 7 | Storage cleanup (`storage-cleanup`) | Once for the workspace, as its own run |

Why this order:

- Code and branches goes first, because release notes and discovery read the code it brings in.
- Discovery reads the repository's Sheet tab before it starts and writes the tab when it ends. So the separate Google
  Sheet sync runs only when discovery does not run.
- Market watch, Sales sync and Storage cleanup use no code. They run once for the workspace, after the repository jobs.
- Storage cleanup goes last, because it is the only job that deletes.

Jobs that run per member (Jira, Cliq, briefing, roadmap, Fireflies, Google Calendar) and pipelines that people start
from a page (PRDs, prototypes, films, avatar videos, notes, library) can never join.

### Add, Remove and Included

- **Add pipeline** puts a job into the list, with **Included** on. It offers the jobs that can join, that this
  workspace shows and that are not in the list yet (Sales sync only while the Sales section is on).
- **Remove** takes a job out of the list.
- **Included** (on or off) keeps the job in the list. It decides only whether Sync everything runs the job.
- None of these changes the job's own setting (Off, Manual only or a schedule). A job that is removed or not included
  still runs on its own schedule and with **Sync now**. Off is stronger: an Off job never runs, so Sync everything
  skips it even when it is Included.
- **Defaults:** a workspace with no saved list (new and existing workspaces, until someone changes the list) runs the
  five components, all included. Sales sync and Storage cleanup are not in the list until someone adds them.

### What a run does

The repository jobs report one row per tracked repository (`repository:<id>`), with these steps in this order:

1. `codebase` and `branches`: Code and branches (or skipped, with its reason).
2. `fetch`: only when Code and branches does not run but release notes or discovery do. They then fetch the
   repository themselves, so they do not read an old copy.
3. `releases`: Release notes (or skipped, with its reason).
4. One of:
   - `marketing`: Feature discovery, with its Sheet tab;
   - `sheet`: Google Sheet sync, when discovery does not run and Sheet sync does;
   - `marketing` skipped with discovery's reason, when neither runs.

Then once for the workspace:

- `competitors`: Market watch, inside this run.
- `sales-sync`, then `storage-cleanup`: each starts its job as its own run (see below). These rows show only when
  the job is in the list.

**Skipped jobs.** A job runs only when it is in the list, Included, not Off and available. Otherwise its row is
skipped with a reason:

- "Not included in Sync everything (Settings → Pipelines → Sync)." (`NOT_INCLUDED`)
- "Off in Settings → Pipelines → Sync." (`OFF`)
- "The Sales section is off for this workspace." (`SALES_OFF`)
- "Not available in this workspace." (another job this workspace does not show)

When no repository job runs, one `repositories` row replaces the repository rows: "No repository is tracked. Turn one
on in Settings → Repositories." when there is none; otherwise `NOT_INCLUDED` when every repository job is not
included, else `OFF`. `competitors` carries market watch's reason. When discovery is skipped but Sheet sync runs, only
the `sheet` row is written, so discovery's skip reason does not show.

Jira, Cliq and roadmap are always listed as skipped: "Runs per member on its own schedule, not in the daily sync." (a
marketing-only workspace shows its own text). Skipped rows never fail the run.

### Sales sync and Storage cleanup start their own runs

Sync everything does not do their work inside its own run. It starts each one as a run of its own pipeline:

- The run has `trigger = "chained"` and `parent_run_id` = the Sync everything run. The run detail
  (`GET /api/runs/{id}`) lists it in `children` (Retries are children too: `jobs.retry_run` sets `parent_run_id` to the
  run it retries).
- The run uses the job's own saved settings and guards, as when the job starts on its own (for example Storage
  cleanup's `retention_days`, default 30 and 0 = keep everything, and `dry_run`; one active run per kind).
- Sync everything does not wait for the run. Its row is `done` (ok) with the note "Started as run #N." (and `run_id`).
- When the job is already running, Sync everything does not start a second run. Its row says "Already running as
  run #N.".
- When the start is refused (for example, the job was set to Off or the Sales section was turned off after the run
  began), the row is skipped with that reason. Any other error fails the row.
- A chained Storage cleanup is a `storage-cleanup` run, so it counts as that day's cleanup. Scheduler maintenance
  then does not sweep a second time.

### The result

- The run's result has `ok`, `error`, `warnings`, `repositories` (one entry per repository), `steps` and `sync_jobs`
  (the ids of the jobs this Sync everything planned to run when it started). With warnings only, `error` starts with
  "Completed with warnings.".
- The run is ok when every step that was not skipped passed: every repository passed (or passed with warnings),
  market watch succeeded, and Sales sync and Storage cleanup started or were already running. A chained run shows its
  own result on its own run.

### Where the list is kept, and the API

- **Storage:** `pipeline_configs.settings["sync_jobs"]` on the `daily-sync` row, as `{"<pipeline id>": true|false}`.
  A key that is there means the job is in the list; its value is Included. With no saved list, the defaults apply.
  Only the two routes below write it.
- `GET /api/pipelines` adds `sync_everything`:
  - `jobs`: the list in run order, `[{"id", "included"}]`, Included or not, only pipelines this workspace shows;
  - `addable`: the jobs that can join, that this workspace shows and that are not in the list, in run order;
  - `order`: all seven job ids in run order.

  `sync_components` stays for older clients: it is the ids in `sync_everything.jobs`. Each pipeline item adds
  `auto_daily`, and the `daily-sync` item's `chain` is the Included job ids in run order.
- `PUT /api/pipelines/daily-sync/jobs/{pipeline_id}` with `{"included": true|false}` (a JSON boolean) sets Included.
  It adds the job when it is not in the list yet (Add pipeline sends `true`). It answers 200
  `{"sync_everything": …}` (same shape as above). Errors: 404 "This pipeline cannot run in Sync everything." (the job
  cannot join, or is unknown); 409 `<name> cannot join Sync everything here. Turn on the Sales section first.` (the
  job is not shown in this workspace); 422 for a bad body; 403 without `pipelines.configure`.
- `DELETE /api/pipelines/daily-sync/jobs/{pipeline_id}` removes the job and answers 200 `{"sync_everything": …}`.
  Removing a job that is not in the list changes nothing and also answers 200. A job that cannot join gets 404. It
  does not check whether the job is shown, so Sales sync can be removed while the Sales section is off.
- Both routes need `P.PIPELINES_CONFIG` (`pipelines.configure`). A change writes an audit row `pipeline.sync_job` with
  the before and after; a request that changes nothing writes none.

### Other pipeline routes the sync uses

- `PATCH /api/pipelines/{id}` (enabled, schedule, settings; audit `pipeline.updated`): 422 "Use a 5-field cron
  schedule, e.g. `0 9 * * 1-5`."; 400 "Each sync component has its own schedule (Settings → Pipelines → Sync)." for a
  schedule on Sync everything; 400 for pipelines that people start from a page. Turning a schedule on clears
  `last_fired_at`.
- `POST /api/pipelines/{id}/run` answers 202 with the run, or 409 `{message, readiness}` when it cannot start. Its
  `params` (which override saved settings) are used only for holders of `pipelines.configure`.

## What the sync does not cover

Sales sync and Storage cleanup keep their own settings. Sync everything also starts them, but only when a workspace
adds them to its list.

| Part | How it runs instead |
|---|---|
| Content generation (posts, carousels, articles, one-pagers, films) | Started by a person (Launches → Create, or Content on a launch); pipeline `campaigns` |
| Drive outputs | Uploaded by the run that made the file (campaigns, release notes). Drive is optional: without a folder the files stay in Loop |
| Launches table text and product areas | Scheduler maintenance (`scheduler._launch_text`) |
| Code indexes for Codebase questions on other branches | Repository sync (`repo-sync`) and `code_index.daily_refresh` |
| Source-index eviction, retention | Daily scheduler maintenance |
| Storage cleanup (`storage-cleanup`) | Scheduler maintenance once a day, unless it is Off; also Sync everything, when it is in the list |
| Sales (HubSpot, Fireflies, Google Calendar) | The Sales sync (`sales-sync`), its own schedule, no AI; also Sync everything, when it is in the list |
| Jira, Cliq, roadmap, briefing, Fireflies, Google Calendar | Per member, with their own keys; run kind `<task>:u<id>` (`refresh-jira:u<id>`, `refresh-cliq:u<id>`, `briefing:u<id>`, `refresh-roadmap:u<id>`, `fireflies-sync:u<id>`, `calendar-sync:u<id>`); never in Sync everything |

## Per repository (AC-4585)

- Every repository component runs once per tracked repository and reports one row per repository
  (`steps["repository:<id>"]`: passed, passed with warnings, or failed, with its own steps).
- A run is ok when every repository passed (or passed with warnings); a failed repository names itself in the run's error.
- `MarketingScan`, `MarketingScanFailure`, features and release jobs carry `repository_id`, so each repository keeps its
  own history and baseline. A newly tracked repository starts from its newest change (`_unscanned`).

## Failure handling

- **Inside a run:** each step and each repository is caught on its own (`_each_repository`, `_repository_pass`); the
  others still run. The run's result lists every step; `summarize_steps` decides passed / warning / failed.
- **Attempts:** a scheduled run gets 3 attempts; Run now, chained runs and the CLI get 1. A failure from an outside
  service (`service`) gets up to 3 attempts whatever started the run. A `setup` failure is never retried.
- **Retry delays** (`jobs._requeue`):
  - outside service failed: 1 minute, then 2 minutes;
  - any other retryable failure of a scheduled run: 20 seconds × the attempt;
  - the worker died and the lease expired: 30 seconds × the attempt.
- A run that ends with failed steps is not retried; the next scheduled run tries again. **Retry** on a failed run
  starts a copy (`jobs.retry_run`).
- **Partial runs:** whatever finished is kept (features, release jobs, Sheet rows). Discovery records each window it
  read; failed windows are retried as described above. A failed Sheet read stops that tab's write.
- **Where errors show:**
  - Settings → Pipelines → Sync: each row's last status; the run drawer with every step and repository.
  - Run history (Settings → Pipelines → Run history).
  - Failure alerts to the webhook (`ALERT_WEBHOOK_URL`, https only) for the watched pipelines (`ALERT_PIPELINES`, by
    default every component, Sync everything and campaigns), with a link to the run. A `platform` failure (our own
    bug) alerts for every pipeline.
  - A missed schedule: when the first scheduled run of the day of a watched sync job (by default the five components)
    is more than 60 minutes late (`MISSED_GRACE`) and no run of it exists, one alert `<pipeline> did not run`
    (`alerts.check_missed_sync`). Misses older than 6 hours (`MISSED_WINDOW`), or from before the schedule last
    changed, are not reported; each miss is sent once. A recorded `skipped` run counts as a run. A Sync everything run
    counts as a run of a component only when that component was in it.

## Code map

| What | Where |
|---|---|
| Components (the five defaults), the jobs that can join Sync everything in run order, a workspace's list | `pipelines/registry.py` (`SYNC_COMPONENTS`, `SYNC_JOBS`, `SYNC_REPOSITORY_JOBS`, `sync_jobs(db)`, `SYNC_RUNNERS`, `CATALOG`, `Pipeline.auto_daily`, `PERSONAL_PIPELINES`, `personal_kind`) |
| Component runners | `services/refresh.py` (`sync_code`, `sync_releases`, `sync_sheet`, `sheet_pass`) |
| Sync everything run | `services/refresh.py` (`refresh_platform`, `sync_plan`; skip reasons `NOT_INCLUDED`, `OFF`) |
| Tasks | `pipelines/tasks.py` (`index`, `release-detect`, `marketing-discovery`, `sheet-sync`, `competitive_refresh`, `refresh`, `sales-sync`, `storage-cleanup`) |
| Scheduling | `pipelines/scheduler.py` (`tick`, `due_configs`, `fire`; Storage cleanup: `_daily_storage_cleanup`), `pipeline_configs` |
| Runs, attempts, retries | `services/jobs.py` (`enqueue`, `_requeue`, `retry_run`) |
| Missed-schedule and failure alerts | `services/alerts.py` (`check_missed_sync`) |
| API | `api/routers/pipelines.py` (`GET /api/pipelines` → `sync_everything`, `sync_components`; `PUT` and `DELETE /api/pipelines/daily-sync/jobs/{pipeline_id}`; `PATCH /api/pipelines/{id}`, `POST …/run`); `api/routers/platform.py` (`POST /api/refresh`) |
| Settings UI | `frontend/app/workspace/[workspace]/settings/pipelines/sync-panel.tsx` |
| Migration | `alembic/versions/0049_sync_components.py` (the Sync everything list needs none: it is a key in the `daily-sync` row's settings) |
| Tests | `tests/test_sync_components.py`, `tests/test_sync_jobs.py`, `tests/test_migrations.py::test_a_scheduled_daily_sync_becomes_component_schedules` |

Each pipeline's catalog `steps` are the step names its run reports, in run order (the pipeline page lists them;
`tests/test_sync_components.py` keeps them in step with the runners).

## Running a component by hand

```bash
python -m app run codebase --workspace <slug>
python -m app run release-notes --workspace <slug>
python -m app run feature-discovery --workspace <slug>
python -m app run sheet-sync --workspace <slug>
python -m app run market-watch --workspace <slug>
python -m app run daily-sync --workspace <slug>     # Sync everything
```

- The run happens in that process (one attempt, also with `--trigger schedule`). `--trigger` takes `manual` or
  `schedule`.
- When a run of that kind is already active, the command waits for it.
- It prints a JSON summary (`--summary-file` also writes it) and exits 0 when the run passed, 1 when it failed or
  timed out (`--timeout`, default 180 minutes), 2 when it could not start.
