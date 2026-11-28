# Loop

A self-hosted, multi-workspace product and marketing platform: notes, requirements, interactive prototypes, document libraries, release planning, release notes, product marketing and launch films. Each workspace brings its own AI keys, brand and data.

Credentials are never committed; add them through Settings → Connections or a local `.env` (see `.env.example`).

Connect your own tools and repository through **Settings**. Start with notes and documents, then enable the integrations your workflow needs.

## Workspace

| Area | Purpose |
| --- | --- |
| Notes | Capture meetings, decisions, actions, and learnings. |
| PRD | Write and edit requirements, optionally generate a draft from tickets and code, and save PDF snapshots to LMS. |
| Prototype | Create interactive prototypes and refine them in the studio. |
| LMS | Search uploaded documents and saved PRD PDFs; filter by document type and reading status. |
| Jira and chat | Bring configured project tickets and supported chat sources into context. |
| Codebase | Index a branch of your own local Git checkout. |
| Roadmap, Comms, and Artifacts | Plan work and prepare release documents. |
| Marketing | Discover candidate features and manually start campaign production. |
| Copilot | Use workspace context to draft answers and proposed actions. Jira writes require approval. |

Settings has its own navigation for general configuration, repository and branch, integrations, models, content and storage, mail, and security.

## Quick start

Requires Python 3.11+ and Node.js 20.9+.

```bash
git clone https://github.com/bdc-001/Product-OS.git
cd Product-OS
cp .env.example .env
```

Start the API:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, start the UI:

```bash
cd frontend
npm install
npm run dev
```

Open [Product OS](http://localhost:3000). The [API health endpoint](http://127.0.0.1:8000/api/health) reports backend availability.

## Configure your workspace

Use the in-app Settings pages or the variables documented in [`.env.example`](.env.example). Settings stores a local overlay and encrypted secret values under `data/`; it does not rewrite `.env`.

| Connection | Configuration |
| --- | --- |
| Jira (personal) | Each member connects their own: base URL, account credentials and project keys. Their board, briefing and roadmap come from it and stay private to them. |
| Repository | Add the remote in Settings → Repositories with a Bitbucket/GitHub/GitLab connection; the app keeps its own mirror. Or, on a self-hosted install, point `CODEBASE_PATH` at a local checkout. |
| Chat (personal) | Each member connects their own Zoho Cliq (OAuth credentials and regional endpoints); their chats stay private to them. |
| AI | Provider endpoint, API key, and model routes. Generation requires a compatible configured provider. |
| Google Drive / Sheets | Your service account, destination folders, and spreadsheet ID. Grant the service account access to those resources. |
| Mail (personal) | Each member's own SMTP mailbox; their briefing is emailed from it. |
| Locale | Set `TIMEZONE` and the schedules appropriate for your workspace. |

Jira project keys, repository paths, Drive domains, and spreadsheet IDs have no personal defaults. Existing installations retain explicit environment and workspace settings.

### Seed a workspace (`seed-workspace`)

A seed file (`backend/scripts/<name>_seed.py`, for example `acme_seed.py`) holds a workspace's settings without secrets: the product profile, Google Drive/Sheet/Doc IDs, AI providers and model routes, the repository, the team roster, the timezone, marketing-only mode and the schedules. `seed-workspace` applies it to a workspace that already exists. It never creates the workspace.

1. Create the workspace from the internal console (**Internal console → Create workspace**: address `acme`, owner email, Marketing-only on). This creates the workspace and emails the owner an invitation.
2. Back up the Product Marketing Google Sheet (File → Make a copy) and note its row count.
3. Run the seed. Check the dry run first:

   ```bash
   # Local install, from backend/
   python -m app seed-workspace --workspace acme --seed scripts/acme_seed.py --dry-run
   python -m app seed-workspace --workspace acme --seed scripts/acme_seed.py

   # Docker / hosted, from the repository root (the API image contains backend/scripts/)
   docker compose exec api python -m app seed-workspace --workspace acme --seed scripts/acme_seed.py --dry-run
   docker compose exec api python -m app seed-workspace --workspace acme --seed scripts/acme_seed.py
   ```

4. Enter the secrets in the workspace's Settings (never in a seed file): the Google service-account JSON (Connections → Google), the OpenAI and Anthropic API keys (Connections → AI models), and the Bitbucket credential for the repository (Settings → Repositories).
5. Share the Drive root folder, the artifacts folder, the Sheet and the release-note template Doc with the service-account email as Editor.
6. Run the Codebase pipeline, then the Daily sync. The sync reads the Sheet into the app before it writes, so the existing features come back. Check that the Sheet's row count matches the backup.

What the command does:

- It fills only unset values (missing, empty or still the built-in default). Running it again prints `"status": "unchanged"`, and it never undoes an admin's edit. `--overwrite` makes the seed's values win, and also turns off schedules that the seed does not list.
- It refuses a seed that contains a secret field, an unknown field or pipeline, or a model route without a provider. Nothing is written when it refuses.
- It skips Jira, Cliq and SMTP: they are personal connections, so each member connects their own.
- It adds the repository only when the workspace has none, and it never changes an existing one. It never turns marketing-only mode off.
- It prints and audits (`workspace.seeded`) the names of what changed, never the values.

The Sheet is protected on its own as well: a push never writes over Sheet rows that it cannot match to a feature (a row with no feature name, or a second row with the same name), and an app with no features never writes over a Sheet that has rows. The sync stops with a message that names the rows to fix.

### Extending Product OS

Current connectors support Jira, Zoho Cliq, local Git, and Google Drive/Sheets. This is not yet a drop-in plugin marketplace: adding another tracker or chat provider requires a backend adapter and its settings/UI wiring.

- Configuration and validation: `backend/app/config.py`, `backend/app/services/workspace.py`.
- Integration and workflow implementations: `backend/app/services/`.
- HTTP routes: `backend/app/api/routers/`.
- Shared UI primitives and styling: `frontend/app/ui/`, `frontend/app/theme.ts`.

Some prototype templates, discovery rules, and assistant workflows still contain product-specific assumptions. Review and adapt these before using those workflows with another product. The generic document editor and library do not require an indexed repository.

## How key workflows behave

### Release tracking and git

- **Products that merge straight into `main`.** Every merged PR or push that changes a folder listed under Settings → Repositories → *Products released when merged into the default branch* (for example `apps/web/`) counts as released.
- **Feature discovery** reads each of those changes once, tracked in `marketing_scans`. A `release/<date>` merge (the older model) is still read once as a release, never twice.
- **Daily release notes:** the daily sync creates one release a day (labelled `release/<date>`) covering every change under those folders merged since the previous one. It extracts features, captures screenshots and drafts a Google Doc for approval in Comms; approving files the PDF in Drive.
  - No release is created on a day with no such changes.
  - *Run now* on the Release notes pipeline releases whatever merged since the last release, even later the same day.
  - The Releases page lists each daily release with its changes, plus an *Upcoming release* of what the next daily sync will cover.
- **Triggers:** Daily sync (scheduled) and manual runs use the same pipeline. A Bitbucket webhook is planned.
- **Git access:** HTTPS with an API token, saved on the Bitbucket/GitHub/GitLab connection in Settings → Connections; `GIT_HTTPS_TOKEN` in `.env` is only a fallback. Every fetch goes through one login path.

### Logging and errors

- Logs go to the console. Set the level with `LOG_LEVEL`.
- A run's log ends with the last traceback frames, so the cause is visible under Pipelines → Runs.
- Errors shown in the UI or stored on runs name the failed step and cause. Tokens, keys and credentials in URLs are always removed.

### Prototype preview

- The prototype is built with `vite build` into static files and served by the API. This works wherever the app is reached, with no dev-server ports.
- While it builds, the preview shows "Building preview…" and refreshes itself. A failed build shows the error and a **Try again** button.
- The preview runs in a sandbox, on a signed link: prototype code can't use your session or call the app's API.
- The build itself is sandboxed: Node's permission model allows reading only the prototype and kit, there are no app secrets, and it always uses the app's own Vite config. Tailwind `@plugin`/`@config` aren't allowed.

### Sign-in and workspaces

- People sign in with email and password, or with Google or Microsoft (through an OAuth gateway, `AUTHN_BASE_URL`). Domains in `SSO_ONLY_DOMAINS` use Google or Microsoft only. A new team signs up with a work email (personal addresses such as Gmail are refused) and gets one workspace; everyone else joins by invitation. After signing in they type their workspace's address (for example `acme`); it opens only if they belong to it, and they are asked again at every sign-in.
- Sessions live in httpOnly cookies: 15-minute access tokens renewed by a rotating refresh token (7 days, at most 30, ended after 4 hours without use). Settings → Security has *Sign out of all devices*. Emails (confirm, invitation, password reset, password changed) go through Bark, an email-sending HTTP service (`BARK_URL`); without it they are written to a local outbox file.
- There is no workspace switcher. To open another workspace, sign out, sign in again and enter its address. A link to another workspace opens the current one with a note that says how.
- Every page address has the form `https://<host>/workspace/<workspace>/<page>`, for example `https://loop.example.com/workspace/acme/marketing`. Older links (`/acme/marketing`, `/marketing`) still work: they redirect to the new form.
- The app has a light and a dark theme (Account menu → Appearance: light, dark or match the system). Every page is checked for readable text in both, on desktop and phone widths.
- Jira, Cliq and email are personal: every member connects their own in Settings → Connections ("Your connections"). Their board, Cliq chats, briefing, roadmap, PRDs and release asks are built from them and nobody else in the workspace sees them. Everything else (AI models, Google, repositories, voice and video) is shared.
- Admins set the Jira sync, Cliq sync and Weekly briefing schedules; each schedule runs once for every member who has connected Jira. Members choose their own briefing delivery (Cliq or email) in Settings → Your briefing.

### Internal workspace

- On a fresh install, run `python -m app bootstrap-internal --email <you>` to create the workspace `internal` (or `INTERNAL_WORKSPACE_SLUG`) and invite its first owner; then invite your staff from Settings → Members. Their role there is their internal role.
- Internal staff can type any workspace's address on the Enter page (or click Open in the console) and work there with their internal role. This support access is recorded in the internal audit log.
- The Internal console (`/internal/console`) lists every workspace and user with usage and storage. Internal admins and owners can create a workspace (the workspace plus an owner invitation) and use the read-only DB console once `READONLY_DATABASE_URL` is set.

### Scale

- Every list loads 20 items at a time with **Load more**; search and filters run on the server.
- Signed-in sessions are cached in Redis for 30 seconds (the compose stack includes Redis). If Redis is down the app keeps working from the database.
- **Retention:** features, campaigns, PRDs, notes, prototypes, documents, releases and the audit log are kept. Operational and copied data expires: job history and per-call AI usage after 90 days (daily usage totals are kept), Cliq messages after 90 days, archived Jira tickets and their history after 180 days, unstarred competitor signals after a year, and old codebase snapshots beyond the latest five. Set the `RETENTION_*` variables to change this (`0` keeps data forever).
- Search over tickets, chat, notes, documents and signals is indexed.
- **Per user:** each person's Copilot conversations are private to them, and new notes, PRDs, prototypes, campaigns, videos, runs and AI usage record who created them.
- The database schema is documented in [docs/database-schema.md](docs/database-schema.md) (regenerate with `scripts/gen_schema_doc.py`).

### Data integrity

- **Google Sheet sync merges both sides:** an edit made in the sheet and one made in the app are both kept. If both changed the same cell, the app wins. The sheet is never written after a failed read.
- **One active run per pipeline:** duplicates are blocked by the database, and a second start returns the run already in progress. Cancelling stops a run cleanly.
- Release notes recognise branches already sent, and campaigns reuse finished formats on retry.

### Security

- **No injection:** SQL is parameterised, git never treats an input as an option, and repository URLs must be `https://` or SSH (no local paths or `file://`).
- **Server-side fetches** (competitor pages, provider downloads) only reach public addresses. Every redirect is re-checked and responses are size-capped.
- **Stored tokens** are only sent to their own provider's host. Changing a connection's site URL drops its stored token, and the Zoho sign-in link works only once.
- **AI-written HTML** is rendered to PDF with JavaScript off and no network access.
- **Uploads, images and page sizes** are capped. Pages send browser security headers, and stored or returned error text is redacted.
- **Sign-in:** passwords are hashed with argon2id (10 to 128 characters, common passwords refused, the last 5 cannot be reused). Sign-in is rate limited and an email is locked for 15 minutes after 10 failures. Every change needs the `X-Requested-With: productos` header (CSRF). A replayed refresh token ends its session.
- **Workspaces and roles:** each workspace sees only its own data, counts and search totals included. Owners change roles, demotions apply on the next request, and removed members lose access at once. Only admins can change pipeline settings, including through *Run now*.
- **Repositories:** with sign-in on, only repositories listed in `TRUSTED_REPO_PREFIXES` may use the server's `GIT_HTTPS_TOKEN` or have their frontend run for release screenshots.

## Data and approvals

Local data includes SQLite records, uploaded documents, generated artifacts, indexes, and prototype files. Back up the local data directory before moving or upgrading an installation.

Do not commit `.env`, workspace data, tokens, service-account files, generated private artifacts, or a connected product repository. Encrypted secrets do not replace host access controls. The development server is intended for local use; review authentication and deployment controls before exposing it to a network.

Copilot proposes Jira writes for approval. Campaign production starts manually. Saving a PRD PDF stores a snapshot in the local LMS library; it does not upload it to Google Drive. Changed documents produce a new snapshot, while saving identical content reuses the existing PDF.

### Storage cleanup

The **Storage cleanup** pipeline (Pipelines → Automation) deletes server copies of generated files once they are safely in Google Drive. It runs once a day.

- **Deleted:** a file with its own Drive record that was uploaded at least 30 days ago, and whose Drive copy still exists and isn't in the trash. Covers campaign deliverables (PDF, PNG, MP4), feature artifact PDFs, and published release-note PDFs and screenshots. A film's render folder goes with its uploaded film.
- **Never deleted:** anything that didn't reach Drive (Drive not configured, failed upload, videos awaiting review, files that aren't the uploaded deliverable), working files (`.json`, `.md`, `.txt`, `.html`), and files of campaigns that are still running.
- **Safety checks:** if Drive can't be reached, nothing is deleted. Uploads recorded before this feature count from the first cleanup run.
- **After cleanup:** the app opens the Drive copy in place of the server file. Each deletion is recorded on its row (`local_deleted_at`).
- **Settings:** retention days (`0` turns cleanup off) and a dry run that only lists what would be deleted.

## Development

### Checks

Run these checks before you push (a CI service can run the same commands): the backend tests, the frontend tests and build, and a build of both Docker images.

```bash
# Backend tests (Python 3.13; Node 22 for the prototype preview tests)
cd backend
.venv/bin/python -m playwright install chromium   # once: the rendering and PDF tests need it
.venv/bin/python -m pytest -q
```

```bash
# Frontend tests and build (Node 22), from the repository root
cd frontend
npm ci
npm test
npm run build
```

Without Chromium, the rendering and PDF tests (`@pytest.mark.requires_browser`) skip with the reason; set `REQUIRE_BROWSER=1` in CI so they always run there. Tests never call Jira, Cliq, Google, Bitbucket or a model, and need no secrets.

Optional local automation and server helpers live in `scripts/`. Review their schedules, paths, and agent instructions for your environment before installing them. They are not required for interactive use.

### Build and deploy

`make build` builds the api and web images (`backend/Dockerfile`, `frontend/Dockerfile`); `make push` builds them and pushes them to the registry set in the `Makefile` (`GCP_PROJECT`, `GCP_REGION`, `GCP_REPO`); `make jenkins-build REGISTRIES="<registry>" IMAGE_TAG=<tag>` builds both and pushes them to every registry listed, for any CI. Each image carries its commit in the label `git.commit`. Deploy with `docker compose up -d` on the server; before you do, make sure no pipeline run is active (Settings → Pipelines → Runs) and take a database backup when there are new migrations. See the [runbook](docs/runbook.md).

## Documentation

- [Design system](docs/design-system/README.md): Loop brand, tokens, components and patterns
- [Prototype editing](docs/prototype-editing.md)
- [Product marketing](docs/product-marketing.md)
- [Database schema](docs/database-schema.md)
- [Runbook: release, deploy, roll back, operate](docs/runbook.md)

## License

MIT: see `LICENSE`. Bundled third-party pieces keep their own licences: the Brag skill (`backend/vendor/brag/`, MIT), the sound effects (`backend/app/static/film/sfx/`, CC0) and the film music (`backend/assets/film-music/`: each track's licence is in its `manifest.json`; check it covers your use).
