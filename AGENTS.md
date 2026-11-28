# Workspace sync

The contract for the workspace sync (formerly one "Daily sync" job). General guidance for coding agents is in `CLAUDE.md`; the full reference is `docs/sync-pipeline.md`; product docs are in `README.md`.

## What it does

The sync is five components, each its own pipeline with its own schedule (Settings → Pipelines → Sync: Off, Manual only, every hour, every day, weekdays, once a week, or a custom cron in the workspace time zone). The scheduler inside the API fires each due component (`RUN_SCHEDULER=true`; one leader through a Postgres advisory lock). For **each tracked repository** (Settings → Repositories → Tracked):

1. **Code and branches** (`codebase`): pulls and indexes the repository's product branch (its server-managed mirror under `/srv/data`) and fetches the origin branches;
2. **Release notes** (`release-notes`): fetches, then queues the repository's daily release: one release job for the changes merged into `main` under its tracked paths since its previous one;
3. **Feature discovery** (`feature-discovery`): fetches, then runs Product Marketing discovery into Launches and the repository's tab of the Google Sheet (sellable buyer-facing features only; campaign production stays manual);
4. **Google Sheet sync** (`sheet-sync`): takes edits made in the repository's tab, then writes Launches back (no AI).

Once for the workspace:

5. **Market watch** (`market-watch`): refreshes competitor news, pricing pages and the industry, compliance and integration watches.

Each component fetches its repository itself, so none waits for another. Migration 0049 gave a workspace whose Daily sync was scheduled the same start on each component.

**Sync everything** (pipeline `daily-sync`) runs the workspace's own list of jobs. It has no schedule of its own (the API refuses one, the scheduler never fires it), and it still needs AI models.

- **Which jobs, in which order:** only seven jobs can be in the list, and Loop always runs them in this order: the five components above, then **Sales sync** (`sales-sync`) and **Storage cleanup** (`storage-cleanup`). Code and branches goes first, because release notes and discovery read the code it brings in. Discovery reads the Sheet tab before it starts and writes it when it ends, so the separate Google Sheet sync runs only when discovery does not run. Market watch, Sales sync and Storage cleanup use no code. Storage cleanup goes last, because it is the only job that deletes. Per-member jobs and pipelines that people start from a page can never join.
- **The list** (Settings → Pipelines → Sync): **Add pipeline** adds a job, **Remove** takes it out, and the **Included** switch turns it on or off for Sync everything only. None of these changes the job's own Off, Manual only or schedule. With no saved list (new and existing workspaces), the list is the five components, all included; Sales sync and Storage cleanup join only when someone adds them.
- **What runs:** a job runs when it is in the list, Included, not Off and available (Sales sync needs the Sales section on). When Code and branches does not run but release notes or discovery do, they fetch the repository first (step `fetch`). Market watch runs inside the Sync everything run. Sales sync and Storage cleanup start as their own runs (`trigger = "chained"`, `parent_run_id` = the Sync everything run) with their own saved settings and guards. Sync everything does not wait for them, and it reports a job that is already running instead of starting it again. A chained Storage cleanup counts as that day's cleanup, so scheduler maintenance does not sweep twice.

The sync never calls Jira or Cliq. A Sync everything run lists `jira`, `cliq` and `roadmap` as **skipped** (they run per member, or are off in marketing-only mode), and each job that does not run as skipped with its reason (for example "Not included in Sync everything (Settings → Pipelines → Sync).", "Off in Settings → Pipelines → Sync." or "The Sales section is off for this workspace."; `codebase`/`branches` carry Code and branches' reason, `releases` Release notes', `marketing` Feature discovery's, one `repositories` row replaces them when no repository job runs, and a `sheet` row appears only when the Sheet runs alone); skipped steps never fail the run. Rows for Sales sync and Storage cleanup appear only when they are in the list. A workspace in marketing-only mode (`workspaces.marketing_only`, `backend/app/marketing_mode.py`) needs only the repository, the AI model and the Google service account.

## Outcome

- Each repository gets its own result in every repository component and in Sync everything: **passed**, **passed with warnings** or **failed** (with its steps and error), shown per repository on the run page. One repository's failure never stops the others.
- A Sync everything run is `ok` when every repository passed (or passed with warnings), `competitors` (market watch) succeeded, and the `sales-sync` and `storage-cleanup` steps started their run ("Started as run #N.") or found it already running ("Already running as run #N."); it fails, naming the failed repositories and steps, when any of them failed. Skipped steps never count. A chained run shows its own result on that run (the run detail lists it in `children`), not in the Sync everything outcome. The result lists the jobs the run ran in `sync_jobs`.
- Discovery that stops at its per-run budget (40 windows or 20 minutes) or leaves windows for the next run is a **warning** ("Completed with warnings"); those windows are retried next time.
- A failed Google Sheet read or write fails the run.
- Large changes (more than 60 evidence windows) wait for an admin in Launches → More actions → Discovery windows to review.

## Running it by hand

From the API container (`docker compose exec api …` on the dev server and in production) or `backend/` locally:

```bash
python -m app run daily-sync --workspace acme        # Sync everything
python -m app run feature-discovery --workspace acme  # one component
```

It prints a JSON summary (run id, status, per-step results) and exits non-zero if the run failed. `python -m app pipelines --workspace acme` lists every pipeline with its readiness. The run is recorded in the workspace's run history (Settings → Pipelines → Run history). Admins can also click Run now in the app. A second start while one is active returns the active run instead of starting another.

## Credentials

All keys live in the workspace's encrypted connections (Settings → Connections and Repositories), encrypted with `APP_ENCRYPTION_KEY`. Never print or commit secrets. If the Google Sheet answers 403, share it with the Drive service-account email as Editor. If the git remote is unreachable, the step records `remote_blocked` and keeps the local branches.

## Rules for anyone (or any agent) running or changing it

- Never send Cliq or email from the sync, or post to social channels. Release notes are filed in Google Drive automatically when a release job finishes (no approval step, PM decision Nov 2026).
- Never write Jira; Copilot is the only Jira write path, and only after Approve.
- Never delete data: dismissed features stay dismissed, never deleted; discovery history (`marketing_scans`) is never re-scanned or dropped.
- Never change connections or credentials from the job.
- Retry failed HTTP and git steps once or twice with backoff, then record the error and move on.

## Validation

From `backend/`:

```bash
.venv/bin/python -m pytest tests/test_refresh_jobs.py tests/test_release_asks.py tests/test_marketing_mode.py -q
```
