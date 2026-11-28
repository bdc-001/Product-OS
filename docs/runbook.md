# Runbook: Loop

How to release, run and fix the hosted app. Production runs on **Docker** (docker compose on a host, like the dev
server). Values in `[DevOps: …]` come from the DevOps team (host, folder, registry, backups); replace them once known.
Commands below run in the folder that holds the production `docker-compose.yml` (`[DevOps: host and folder]`).

## 1. What runs

| Part | Image | What it does |
| --- | --- | --- |
| **api** | `backend/Dockerfile` | FastAPI on port 8000. At start it applies database migrations (`python -m app migrate`), then serves the API. With `RUN_WORKER=inline` it also runs the background jobs (4 slots), and with `RUN_SCHEDULER=true` the schedules (Daily sync 08:00 IST). Contains Chromium, Node and ffmpeg for PDFs and videos. |
| **web** | `frontend/Dockerfile` | Next.js on port 3000. No state. Forwards `/api/*` to the api (`BACKEND_URL`). |
| **Postgres 17** | managed, or the compose `db` service (volume `pgdata`) | All data (`productos` database). |
| **Redis 7** | managed, or the compose `redis` service | Required in production (`REDIS_URL`): sign-in rate limits and the account lock (they fail closed, so sign-in answers 503 while Redis is down; signed-in sessions keep renewing) and the 30-second session cache. |
| **Disk `/srv/data`** | the Docker volume `appdata` mounted in the api container ([DevOps: volume or host path]) | The repository mirrors and code indexes, generated files (PDFs, videos, images). Needs about 15 GB or more. |

Rules: **exactly one api container** (the inline worker and scheduler must not run twice on the same disk): never
scale the api; `docker compose up` stops the old api container before it starts the new one. Web may run more than one.

Health check: `GET /api/healthz` (no sign-in; answers 200 when the database is reachable).

## 2. Configuration

The app reads **environment variables**. On the production host they come from the `.env` file next to
`docker-compose.yml` ([DevOps: or another secret store]): docker compose reads it and passes each variable that is
listed under `api → environment` (or `web → environment`) in `docker-compose.yml` to the container. **A variable that
is not listed there never reaches the app**: add it to the list first. Inside the container no `.env` file is read:
with `ENVIRONMENT=production` the app ignores any `.env` file it finds and logs "… is ignored; settings come from
environment variables only" at start. The host's `.env` holds secrets: readable by the deploying user only, never in git.

| Where | Variables |
| --- | --- |
| Secret (host `.env`) | `APP_ENCRYPTION_KEY`, `AUTH_TOKEN_SECRETS` (signs sessions), `AWS_KEY` + `AWS_SECRET` (read the shared AWS secret; `BARK_API_KEY` comes from it), `DATABASE_URL`, `READONLY_DATABASE_URL`, `GIT_HTTPS_TOKEN`, `REDIS_URL` (if it has a password), `ALERT_WEBHOOK_URL` (failure alerts, section 12) |
| Plain value (host `.env`) | `ENVIRONMENT=production`, `AUTH_MODE=native`, `AUTH_COOKIE_SECURE=true`, `PUBLIC_APP_URL`, `BARK_URL`, `BARK_TENANT=productos`, `BARK_SERVICE_NAME=productos`, `BARK_FROM_EMAIL`, `AUTHN_BASE_URL`, `SECRETS_SOURCE=aws`, `AWS_SECRET_ID=prod`, `AWS_SECRET_REGION=us-east-1`, `MICROSOFT_TRUSTED_TENANTS`, `TRUSTED_REPO_PREFIXES`, `RUN_WORKER=inline`, `RUN_SCHEDULER=true`, `RELEASE_SHOTS_ENABLED=false` (not listed in `docker-compose.yml` yet: add it under `api → environment`), `RETENTION_*` (optional) |
| web container | `BACKEND_URL` (with the repository's compose file `http://api:8000`) |
| web image, at build time | `NEXT_PUBLIC_AUTH_MODE=native` (not a secret). It is built into the image. |

**`ENVIRONMENT=production` is required in production.** Without it the app skips the production safety checks: it
would start without `APP_ENCRYPTION_KEY`, `AUTH_TOKEN_SECRETS`, Bark or Postgres, and it would still read a `.env` file.

**Sign-in (AUTH_MODE=native).** Make `AUTH_TOKEN_SECRETS` with
`python3 -c "import secrets;print('k1:'+secrets.token_urlsafe(48))"`. To rotate it, put the new key first and keep the
old one after a comma for a day (`k2:<new>,k1:<old>`), then remove the old one. Removing a key signs everyone out.
**Server settings in the internal console.** Internal owners and admins change some server settings at Console → Server settings, without a deploy: the Google Calendar OAuth client, `MICROSOFT_TRUSTED_TENANTS`, `ALERT_WEBHOOK_URL`, `ALERT_PIPELINES`, `ALERT_COOLDOWN_MINUTES`, the `RETENTION_*` values and `BARK_FROM_EMAIL`. A console value wins over the environment value below; "Use server value" removes it again. Every server reads a change within a minute. Secrets are stored encrypted (under `APP_ENCRYPTION_KEY`) and only internal owners and admins change them. The environment values below still work as before and are the fallback.

**Secrets from AWS (`SECRETS_SOURCE=aws`).** The API can read a few keys from the shared AWS Secrets
Manager secret at start (`app/config.py` `AwsSecretSource`): `AWS_SECRET_KEYS` maps settings to secret keys (default
`bark_api_key=POST_CALL_INTERNAL_SECRET_KEY`). Never set `BARK_API_KEY` in an env file. A non-empty env value wins
(emergency override); if AWS cannot be read in production, the API does not start. Bark (`BARK_URL`) is an
email-sending HTTP service and authn (`AUTHN_BASE_URL`) an OAuth gateway; both are optional.
Bark sends the emails with the templates `productos-verify-email`, `productos-invite`, `productos-password-reset` and
`productos-password-changed-notice` (and `productos-sales-team-reminder` for Settings → Sales → Team reminders), which your Bark set must hold for the service `productos`. Tenants are
dynamic: an invitation names its workspace's address as the tenant; the other emails use `BARK_TENANT`. Google and Microsoft sign-in need authn to allow the return
address `<PUBLIC_APP_URL>/api/auth/sso/callback/google` (and `/microsoft`). Without authn, addresses in
`SSO_ONLY_DOMAINS` cannot sign in (they are SSO only).
Microsoft never marks an email as verified, so Microsoft sign-in by email works only for the tenants in
`MICROSOFT_TRUSTED_TENANTS` (`<tenant id>=example.com|example.org`), each for its own domains. Any other Microsoft
account can join only through an invitation link; after that it signs in by its tenant id and object id.

Optional (leave empty unless the case applies):

| Variable | When to set it |
| --- | --- |
| `GOOGLE_OAUTH_CLIENT_ID` + `GOOGLE_OAUTH_CLIENT_SECRET` (secret) (not listed in `docker-compose.yml` yet: add both under `api → environment`) | To offer Google Calendar to salespeople (Settings → Integrations → Personal → Sales). Setup below. Without them the integration shows "Not available on this server yet". **Also settable in the internal console (Console → Server settings), no deploy needed.** |
| `INTERNAL_WORKSPACE_SLUG` | Only if the operators' workspace is not called `internal`. The web image must then be built with `NEXT_PUBLIC_INTERNAL_WORKSPACE_SLUG=<same value>`; `frontend/Dockerfile` has no build argument for it yet, so add one first. Both sides must agree, or staff support access breaks. |

**Google Calendar OAuth client (one per server).** Each salesperson connects their own Google account; the app
reads their primary calendar (read only) and logs meetings with prospects on the matching Sales opportunity.

1. Google Cloud console (a project your organisation owns) → APIs & Services → Library → enable **Google Calendar API**.
2. APIs & Services → OAuth consent screen: user type **Internal** if every salesperson is in your Google
   Workspace (no Google review needed), otherwise **External**. App name "Loop", support email, authorized domain of
   `PUBLIC_APP_URL` (for example `example.com`). Scopes: `openid`, `email`,
   `https://www.googleapis.com/auth/calendar.readonly`. An External app in "Testing" works only for the listed test
   users and its grants expire after 7 days; publishing it with the calendar scope (a sensitive scope) needs Google's
   verification.
3. APIs & Services → Credentials → Create credentials → OAuth client ID → **Web application**. Authorized redirect
   URI: `<PUBLIC_APP_URL>/api/connections/google_calendar/callback` (for example
   `https://loop.example.com/api/connections/google_calendar/callback`), exactly, https. No JavaScript origins needed.
4. Either (no deploy) an internal owner enters both in Console → Server settings → Google Calendar app and clicks
   Test; or add `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` under `api → environment` in
   `docker-compose.yml`, put their values in the host's `.env`, and restart the api. The secret is sent only to `oauth2.googleapis.com`, never logged
   and never returned by the API.
5. Check: as any member, Settings → Integrations → Personal → Google Calendar → Connect with Google, then Test
   connection (reads one event). The Daily sync's `calendar` step starts one Google Calendar sync per connected member.

If a member's grant stops working (they removed access in their Google account, or a password change revoked it),
their connection shows "Needs attention" and they are left out of the daily sync until they click Reconnect with Google.

The AI, Google and Bitbucket keys are **not** environment variables: admins enter them in the app (Settings →
Connections and Repositories), and the app stores them encrypted with `APP_ENCRYPTION_KEY`.

**`APP_ENCRYPTION_KEY` must never be lost or changed.** Without it every stored key becomes unreadable (the app does
not crash; it acts as if no keys were entered). Keep a copy in the company password vault. Rotation: a new key can be
put first (`APP_ENCRYPTION_KEY=<new>,<old>`), but the old key cannot be removed yet.

## 3. Release a new version

There is no automatic deploy. **Merging to `main` deploys nothing.** A release changes what
runs only when the new images are started on the production host ([DevOps: by hand on the host, or a pipeline in the
`deployments` repo]).

### 3.1 Before you build

1. Merge the change to `main` and pull it locally.
2. Run the tests:
   ```bash
   cd backend && .venv/bin/python -m pytest -q
   cd ../frontend && npm test && npm run build
   ```
3. Choose one tag for both images, for example the date and a counter: `2026-11-12-1`. **Never reuse a tag.**

### 3.2 Build and push the images

From the repository root, on your machine:

```bash
TAG=2026-11-12-1
REGISTRY=[DevOps: registry path]

docker build -f backend/Dockerfile -t $REGISTRY/loop-api:$TAG .
docker build -f frontend/Dockerfile \
  --build-arg NEXT_PUBLIC_AUTH_MODE=native \
  -t $REGISTRY/loop-web:$TAG .

docker login [DevOps: registry host]
docker push $REGISTRY/loop-api:$TAG
docker push $REGISTRY/loop-web:$TAG
```

- On an Apple Silicon Mac, add `--platform linux/amd64` to both builds.
- The api image is large (Chromium, Node, ffmpeg): keep about 10 GB of free disk for the build.
- If the host builds the images itself from a checkout of the release (as the dev server does), skip the push: see 3.4.
- Check the api image before you push: `docker run --rm --entrypoint sh $REGISTRY/loop-api:$TAG -c "python -c 'import app.main' && ls /ms-playwright"`.

### 3.3 Before you deploy

1. **No job may be running**, because the api restart stops it. Check in the app (Settings → Pipelines → Runs), or in
   the database:
   ```sql
   select id, kind, status from runs where status in ('queued', 'running');
   select id, status from marketing_campaigns where status in ('queued', 'planning', 'generating', 'rendering', 'uploading');
   ```
   Both must return no rows. Do not deploy while the Daily sync is due to run (its schedule is in Settings → Pipelines).
2. **Back up the database.** Migrations run when the new api starts and only go forward. With the compose `db`
   service: `docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/db-<TAG>.dump`
   (check that the file is not empty); [DevOps: managed Postgres: its on-demand backup].
3. **Launch films: the AppArmor profile is loaded on the host** (section 13). Without it Docker refuses to start the
   new api: `sudo aa-status | grep loop-film-sandbox`.

### 3.4 Deploy

On the production host, in the compose folder:

1. Bring the files of the release: `docker-compose.yml` and `deploy/` (the film sandbox's seccomp file, section 13)
   from the same commit as the images.
2. Start the new version, one of:
   - **Images from the registry:** set the new `TAG` where the compose file names the images ([DevOps: an `image:` line
     or an override file; the repository's `docker-compose.yml` builds from source and names no registry image]), then
     ```bash
     docker compose pull api web
     docker compose up -d api web
     ```
   - **Build on the host** from a checkout of the release (as the dev server does):
     `docker compose up -d --build api web`
3. Watch the start: `docker compose ps` shows api and web `Up`, and
   `docker compose logs -f api` shows `Running upgrade` (migrations, if any) and then `Application startup complete`.

### 3.5 Check after the deploy

1. `curl -s https://[domain]/api/healthz` answers `{"ok": true}`.
2. `https://[domain]/sign-in` opens; sign in and open the workspace.
3. The api log shows `Application startup complete` and no errors: `docker compose logs api --since 10m`.
4. Settings → Pipelines shows the pipelines as Ready.
5. Launch films: the sandbox checks in section 13 pass.

## 4. Roll back

1. Start the **previous tag** of both images again (or build the previous commit on the host) with the compose file of
   that release: `docker compose up -d api web`.
2. If the bad release ran a database migration that the old version cannot use, restore the backup from step 3.3
   [DevOps: restore procedure]. Migrations are not undone automatically.

## 5. Restart

Check first that no job is running (step 3.3, item 1). Then:

```bash
docker compose restart api
```

A job that was running when its container stopped is marked failed ("This run stopped because its worker went away");
retrying it is safe.

## 6. Run commands inside the app

Open a shell in the api container: `docker compose exec api sh`, then:

| Command | What it does |
| --- | --- |
| `python -m app pipelines --workspace acme` | Lists the pipelines and what each still needs. |
| `python -m app run daily-sync --workspace acme` | Runs the Daily sync now and waits; prints a JSON summary. |
| `python -m app seed-workspace --workspace acme --seed scripts/acme_seed.py --dry-run` | Shows what the seed would set; drop `--dry-run` to apply. Safe to repeat. |
| `python -m app migrate` | Applies database migrations (also done at every api start). |
| `python -m app bootstrap-internal --email you@example.com` | Fresh start only: creates the internal workspace if it is missing and emails its first owner an invitation. Prints whether the email was sent, never the link. |

## 7. First-time setup of a workspace

1. Create the workspace: internal workspace → Internal console → Create workspace (address `acme`, owner email,
   **Marketing-only** on). This creates the workspace and emails the owner an invitation (valid 7 days).
2. Apply the seed (section 6). It sets the profile, the Google IDs, the AI model routes, the repository and the Daily
   sync schedule, without secrets.
3. Enter the keys in Settings → Connections: the Google service-account JSON, the OpenAI and Anthropic API keys, and a
   Bitbucket connection with a read-only token. Link that connection to the repository in Settings → Repositories and
   click Test.
4. Share with the service-account email: the Drive root and artifacts folders (both in a **Shared Drive**) as Editor,
   the Product Marketing Sheet as Editor, and the release-note template Doc as at least Viewer.
5. Run the Codebase pipeline (builds the mirror and index), then the Daily sync. Check the Sheet's row count against a
   copy made beforehand.

## 8. Daily operations

| Task | Where |
| --- | --- |
| Check the Daily sync | Settings → Pipelines → Daily sync → Runs. "Completed with warnings" is normal when discovery paused at its budget. |
| Approve release notes | Comms → the day's release job → Approve & Publish (uploads the PDF to Drive). |
| Large changes and failed discovery windows | Features → More actions → Discovery windows to review (shown only when something waits) → Scan it (large change) or Retry (failed window). |
| App and Sheet disagree | Features page → the Sheet sync error banner → Reset sync (admins; then choose whether the app or the Sheet wins). |
| Approve campaign videos | Open the campaign, play each video, approve it; only approved videos go to Drive and to the Sheet's Video column. |

## 9. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `/api/healthz` answers 503 | The database is not reachable | Check the database and `DATABASE_URL`. |
| The api does not start: a message about `APP_ENCRYPTION_KEY`, `AUTH_TOKEN_SECRETS`, `AUTH_MODE` or Postgres | A required production setting is missing | Set it in the host's `.env` (and list it under `api → environment` in `docker-compose.yml`), then `docker compose up -d api`. |
| Every saved key seems missing | `APP_ENCRYPTION_KEY` changed | Put the original key back (never change it). |
| Sheet sync 403 | The Sheet is not shared with the service account | Share it as Editor. |
| Sheet sync stops: "rows the app cannot match" | Sheet rows with no feature name, or two rows with the same name | Fix those rows in the Sheet, then sync again. |
| Release notes: Drive 404 on the template | The template Doc is not shared with the service account | Share it (Viewer is enough). |
| Release notes: "problem retrieving the image" | An old image link that Google Docs cannot read | Regenerate the release job (images are made public only while Docs inserts them). |
| A release job stops at "extracting" | The AI could not read the release | Comms → the job → Retry from failed stage. |
| A job failed: "worker went away" | The api container restarted during the job | Retry it. |
| Codebase or branches: `remote_blocked` or git fails | The Bitbucket credential, or outbound access | Test the repository in Settings → Repositories; ask DevOps about outbound access to `bitbucket.org`. |
| Git over SSH: "We have moved our SSH host" | Bitbucket SSH moved to `ssh.bitbucket.org` (12 Nov 2026) | Use the new host, or the https remote with a token. |
| OpenAI 400 "Unsupported value: temperature" | An old version with a newer OpenAI model | Upgrade; reasoning models get no temperature. |
| A long AI step times out | Very long generation | Upgrade (long Anthropic calls stream); retry the format. |

## 10. Backups

- **Database:** [DevOps: automatic backups and retention, how to restore]. Take an extra backup before every deploy
  (step 3.3).
- **Disk `/srv/data`:** the `appdata` volume: [DevOps: snapshot schedule]. Finished files are also in Google Drive; the git mirror and index
  can be rebuilt by the Codebase pipeline.

## 12. Failure alerts (Zoho Cliq)

**Decision (12 Nov 2026, AC-4475 item 8):** failed runs are reported to a Zoho Cliq channel through a Cliq
**Webhook Token** (`zapikey`), not through OAuth. A webhook token has no expiry and needs no sign-in or refresh, so the
alert does not break the way the old laptop job's Cliq OAuth login did. It stops working only if the token is disabled
or deleted, or if the account that owns it is deactivated.

- **Endpoint** (use your Cliq data center's host, e.g. `cliq.zoho.com`, `cliq.zoho.in`, `cliq.zoho.eu`):
  `https://cliq.zoho.com/api/v2/channelsbyname/looppipelinefailurealert/message?zapikey=<webhook token>`
- **Channel:** `looppipelinefailurealert` (private). Optional: add `&bot_unique_name=<bot>` to post as a bot; the bot
  must be a member of the channel.
- **Message:** `POST` with JSON `{"text": "…"}`. Limits: 5 tokens per user, 50 requests per minute per user.
- **Setting:** `ALERT_WEBHOOK_URL` = the full URL above. It contains the token, so it is a **secret**: the `.env`
  file next to `docker-compose.yml` on the production host, the dev server and laptops (`docker-compose.yml` passes it
  to the api under `api → environment`). Never put it in git, tickets, documents or chat.
- **Owner:** the token belongs to the Cliq user who generated it (Bots & Tools → Webhook Tokens, after 2FA). If that
  user leaves, generate a new token from another account (preferably a shared one) and replace the Secret.
- **Check after a deploy or a token change:** `docker compose exec api python -m app alert-test` must post a test
  message.
- **What is sent:** a failed run of `ALERT_PIPELINES` (default `daily-sync,release-notes,feature-discovery,campaigns`;
  kinds such as `artifact` also work), including runs whose worker went away; and, once per day, a Daily sync that was
  due more than 60 minutes ago but never started. One alert per workspace and pipeline per `ALERT_COOLDOWN_MINUTES`
  (default 30). "Completed with warnings" sends nothing. A failed send never changes the run, and the URL is never
  logged.

Sources: [Webhook Tokens](https://www.zoho.com/cliq/help/platform/webhook-tokens.html),
[REST API v2, Post message in a channel](https://www.zoho.com/cliq/help/restapi/v2/).

## 13. Launch films: the film agent's sandbox

Every launch film is made by the Brag agent (`services/brag_film.py`, `services/brag_runner.py`). Its commands run
from workspace text, so with sign-in on (any `AUTH_MODE` but `local`) they always run in the OS sandbox
(`BRAG_ISOLATION=sandbox`, `failIfUnavailable`): writes only in the run folder, network only to the workspace's
Anthropic host. Without a working sandbox every film fails at its first step ("Something went wrong on our side"; the
api log says `Sandbox required but unavailable`).

- **Image:** `bubblewrap` and `socat` (installed in `backend/Dockerfile`).
- **The api container** must let bubblewrap create user, mount, pid and net namespaces and mount its own `/proc`
  (`docker-compose.yml`, `api → security_opt`):
  - `seccomp=./deploy/brag-seccomp.json`: Docker's default profile ([moby/profiles](https://github.com/moby/profiles/blob/main/seccomp/default.json))
    with one added rule that allows `clone`, `clone3`, `unshare`, `setns`, `mount`, `umount2`, `pivot_root` and the new
    mount calls. Refresh it from upstream when Docker's default changes, keeping that first rule.
  - `apparmor=loop-film-sandbox` (`FILM_SANDBOX_APPARMOR` names another): Docker's `docker-default` profile refuses
    every mount, and on Ubuntu 23.10+ (`kernel.apparmor_restrict_unprivileged_userns=1`) the host's own `bwrap` profile
    attaches to `/usr/bin/bwrap` inside the container and drops every capability in nested namespaces
    (`unpriv_bwrap`), so Claude's `apply-seccomp` fails (`write /proc/self/setgroups … Permission denied`) and every
    agent command with it. `deploy/loop-film-sandbox.apparmor` allows namespaces and mounts and executes everything
    in itself (`ix`), so no host profile takes over. Load it on every host **before** the api starts (Docker refuses
    to start a container whose profile is not loaded):
    `sudo cp deploy/loop-film-sandbox.apparmor /etc/apparmor.d/loop-film-sandbox && sudo apparmor_parser -r -W /etc/apparmor.d/loop-film-sandbox`
    (files in `/etc/apparmor.d` load again at boot).
  - `systempaths=unconfined`: Docker masks parts of `/proc`, and bubblewrap cannot mount a new `/proc` over them.
  - The container still runs as the non-root `app` user with no added capabilities.
- **Production (Docker):** on every host that runs the api, load the AppArmor profile first (above), keep
  `deploy/brag-seccomp.json` at the same path next to `docker-compose.yml`, then rebuild and start the api with the
  repository's compose file. A host that starts the api another way (`docker run`, its own compose file) passes the
  same three options to the api container only: `--security-opt seccomp=<repo>/deploy/brag-seccomp.json`,
  `--security-opt apparmor=loop-film-sandbox`, `--security-opt systempaths=unconfined`. The web container needs none.
- **Host requirements:** user namespaces allowed (`sysctl user.max_user_namespaces` above 0), Docker 20.10 or newer with
  Compose v2 (for `systempaths=unconfined`), and AppArmor (Ubuntu or Debian; a host without AppArmor skips the profile,
  a host with SELinux enforcing is untested). Rollback: start the previous api image with the previous compose file;
  the loaded profile can stay.
- **Check after a deploy** (in the api container; prints `sandbox: ok` and only the `lo` interface; `/sys/class/net`
  is the container's, not the sandbox's, so read `/proc/net/dev`):
  `bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --unshare-all --die-with-parent sh -c 'echo sandbox: ok; tail -n +3 /proc/net/dev | cut -d: -f1'`
- Each blocked layer has its own message: `No permissions to create a new namespace` = seccomp; `Failed to make /
  slave: Permission denied` = AppArmor `docker-default`; `Can't mount proc on /proc` = masked `/proc`;
  `apply-seccomp: write /proc/self/setgroups … Permission denied` in the film's `work/run-log.md` = the host's
  `unpriv_bwrap` (check that the api runs under `loop-film-sandbox`: `cat /proc/1/attr/current` in the container).
- **Nested check** (the agent's commands need it): inside the bwrap command above, run
  `python -c "import os; os.unshare(os.CLONE_NEWUSER); open('/proc/self/setgroups','w').write('deny'); print('nested: ok')"`.
