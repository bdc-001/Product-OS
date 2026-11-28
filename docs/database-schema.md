# Database schema

Every table in the Loop database: what it holds, who writes and reads it, and its columns.

- **Engine:** PostgreSQL in Docker (`db` service); SQLite for local tests.
- **Source of truth:** `backend/app/models.py` (SQLAlchemy). Migrations are in `backend/alembic/versions/`.
- **Tables:** 92 application tables, plus `alembic_version` (the applied migration).
- **Regenerate:** `backend/.venv/bin/python scripts/gen_schema_doc.py` (also writes `docs/database-tables.csv`).

## How to read this document

- **Workspaces are tenants.** Every table except `users`, `workspaces` and `memberships` has a `workspace_id`.
  The ORM adds `workspace_id = <current workspace>` to every query on these tables (subqueries and counts included),
  so code never filters by workspace by hand. Deleting a workspace deletes its rows (`ON DELETE CASCADE`).
- **References between tables.** Child rows have real foreign keys and are deleted with their parent (prototype files,
  snapshot modules, standup evaluations, Cliq correlations). Other references (`feature_id`, `pack_id`, ...) are plain
  integers, shown as `→ table.column` in the *Keys* column.
- **Ownership.** `created_by_user_id` / `user_id` record the signed-in user (or whoever started the job); empty for
  background work and rows from before these columns.
- **Timestamps** are naive UTC. Exceptions: `usage_daily.day` and the standup briefing windows use the workspace timezone.
- **JSON columns** are `jsonb` on Postgres (key order is not kept). `{}` and `[]` are the defaults.
- **Files are not in the database.** Generated files live under `/srv/data/workspaces/<slug>/`; rows store their paths
  and Google Drive IDs, and `stored_files` lists those that reached Drive.
- **Secrets** are only in `connections.secrets`, encrypted per workspace.
- **Retention** (daily, `RETENTION_*`): operational and copied data expires (see each table); business data and the audit log stay.

## Tables at a glance

| Area | Table | What it holds |
| --- | --- | --- |
| Accounts and workspaces | [`users`](#users) | A person who can sign in (email + password, or Google / Microsoft through authn). |
|  | [`workspaces`](#workspaces) | A tenant. |
|  | [`memberships`](#memberships) | Links a user to a workspace with a role: `owner`, `admin`, a team role (`sales`, `marketing`, `product`), `member` or a custom role (`custom:<id>`). |
|  | [`workspace_roles`](#workspace_roles) | A workspace's own roles (app/access.py): a name and a level (none, view, edit, manage) per section module. |
|  | [`auth_sessions`](#auth_sessions) | One signed-in browser: the hash of its current refresh token (and the previous one, to catch a replayed token), the workspace it entered, and its idle and absolute limits. |
|  | [`auth_tokens`](#auth_tokens) | One-time links: confirm an email (24 h), an invitation (7 days) or a password reset (30 min). |
|  | [`password_history`](#password_history) | Earlier password hashes of a user: the last few cannot be used again. |
|  | [`sso_identities`](#sso_identities) | A Google or Microsoft account linked to a user (provider + its user id), once the provider confirmed the email. |
|  | [`platform_settings`](#platform_settings) | Install-wide settings internal staff change without a deploy. |
|  | [`db_query_log`](#db_query_log) | Every query run in the internal DB console (read-only, internal admins and owners): who, the SQL, and whether it ran, was blocked or failed. |
| Workspace configuration | [`connections`](#connections) | Credentials and settings for one integration (Jira, Zoho Cliq, OpenAI, Google, Bitbucket, HeyGen, SMTP, ...). |
|  | [`repositories`](#repositories) | The product Git repository the workspace tracks: where to fetch it, which branches matter, which folders are released, and the frontend folder used for screenshots. |
|  | [`people`](#people) | Team directory: maps a teammate to their Jira account and Cliq user, so briefings and nudges reach the right person. |
|  | [`pipeline_configs`](#pipeline_configs) | One row per pipeline per workspace: whether it is on, its cron schedule, its saved settings and when it fires next. |
|  | [`audit_events`](#audit_events) | Log of configuration changes: who changed what and when (connections, repositories, members, pipelines). |
| Jobs, usage and storage | [`runs`](#runs) | Every background job: pipeline runs (Daily sync, Release notes, ...), one-off jobs (campaign generation, artifact builds) and briefing runs (`kind = briefing-run:u<id>`, one per member). |
|  | [`llm_usage`](#llm_usage) | One row per LLM call: which product surface asked, which model, how many tokens, and for which user. |
|  | [`usage_daily`](#usage_daily) | LLM usage totals per workspace, workspace-local day, surface, model and user. |
|  | [`stored_files`](#stored_files) | One row per generated file that reached Google Drive (campaign asset, artifact PDF, release-note file), written next to the owner's JSON record. |
| Personal: Jira, Cliq and briefings | [`jira_issues`](#jira_issues) | A cached copy of a Jira ticket from the configured projects, including comments and change history. |
|  | [`issue_changes`](#issue_changes) | Individual field changes on Jira tickets (status, assignee, ...), with a noise flag and an impact level. |
|  | [`cliq_chats`](#cliq_chats) | A Zoho Cliq chat or channel the workspace reads. |
|  | [`cliq_messages`](#cliq_messages) | A Cliq message, with whether it looks relevant to product work and which ticket keys it mentions. |
|  | [`correlations`](#correlations) | A link between a Jira ticket and a Cliq message. |
|  | [`pm_insights`](#pm_insights) | Insights produced by a briefing run: blockers, risks, suggested actions, each with sources and a confidence. |
|  | [`standups`](#standups) | One generated briefing: what needs attention, what is at risk, what finished, team signals, actions for today and the week, and the Cliq message that was sent. |
|  | [`evaluations`](#evaluations) | Automatic quality scores for one standup (0 to 1): signal detection, prioritisation, grounding, actionability, completeness, noise, hallucination. |
|  | [`hidden_cards`](#hidden_cards) | Cards a member dismissed on their overview, so they stay hidden across refreshes. |
|  | [`user_preferences`](#user_preferences) | A member's own settings in a workspace: whether their scheduled briefing goes to Cliq and/or email, and how the briefing knows them (name, Cliq ID, mentions). |
| Codebase | [`codebase_snapshots`](#codebase_snapshots) | One indexing pass over a branch of the product repository: the commit, how far it is from the remote, module count and a summary of recent changes. |
|  | [`codebase_modules`](#codebase_modules) | A service or module found in a snapshot, with an LLM summary, docs excerpt, folder tree and capabilities. |
|  | [`codebase_asks`](#codebase_asks) | A question asked about the codebase, its plain-language answer (with steps, where, limits) and its cited source files; follow-ups link to the question they continue. |
|  | [`code_indexes`](#code_indexes) | One indexed branch of a repository that Codebase questions are answered from: its status (queued, indexing, ready, failed), the commit it read, file counts, and whether Settings keeps it fresh. |
|  | [`repository_projects`](#repository_projects) | A named part of a repository (a folder) people can limit Codebase questions to, set in Settings → Repositories. |
|  | [`git_stashes`](#git_stashes) | Local changes the app stashed in a local-folder checkout before pulling, so they can be restored. |
| Releases and comms | [`release_jobs`](#release_jobs) | One release-notes job. |
|  | [`release_packs`](#release_packs) | A generated communication pack: angle, internal update, release notes, newsletter blocks and artifacts. |
| Product marketing | [`marketing_features`](#marketing_features) | A product feature that marketing can talk about. |
|  | [`marketing_scans`](#marketing_scans) | Records which merges and commits discovery has already read, so each change is assessed once. |
|  | [`marketing_scan_failures`](#marketing_scan_failures) | Discovery windows that failed: retried after new windows, and after 3 failed runs kept for an admin's Retry. |
|  | [`marketing_campaigns`](#marketing_campaigns) | One campaign produced for a feature: the generated content per format (posts, one-pager, carousel, films), its asset files and the Drive folder. |
|  | [`avatar_videos`](#avatar_videos) | A HeyGen presenter (talking avatar) video: script, avatar and voice choices, render status and the downloaded result. |
|  | [`brand_files`](#brand_files) | One row per logo, example page or film reference a workspace uploaded (AC-4640). |
|  | [`design_system_versions`](#design_system_versions) | Every saved version of a workspace's design system (AC-4629); restoring one saves it again as a new version. |
|  | [`market_topics`](#market_topics) | One row per topic of a workspace's market (AC-4640): plain words that make a Market watch item relevant. |
|  | [`workspace_launch_areas`](#workspace_launch_areas) | One product area of the Launches table (AC-4640), in tie-break order. |
|  | [`brand_voices`](#brand_voices) | One voice of the workspace's Brand voices library (AC-4640 K1), picked from a provider's live list. |
| Sales | [`sales_deals`](#sales_deals) | A sales opportunity shared by the team: company, use case, stage, owner, milestone and notes; optionally linked to one HubSpot deal (snapshot in `hubspot`). |
|  | [`sales_contacts`](#sales_contacts) | A person on a sales opportunity. |
|  | [`sales_tasks`](#sales_tasks) | A next step on an opportunity (email, WhatsApp, call or internal) with a due day and owner. |
|  | [`sales_interactions`](#sales_interactions) | A logged conversation or update (note, call, meeting, email, reply) with when it happened. |
|  | [`sales_config`](#sales_config) | Settings → Sales: the HubSpot pipeline and stages that Pull from HubSpot reads, plus the pipeline list last loaded from HubSpot. |
|  | [`sales_sources`](#sales_sources) | One piece of customer evidence for one deal (meeting, transcript, email, CRM activity, upload, note) with its original text, participants and where it was found. |
|  | [`sales_recovery`](#sales_recovery) | The last search of one provider (calendar, fireflies, gmail, hubspot) for one deal: queries, window, accounts, counts, coverage warnings, error and the next allowed time. |
|  | [`sales_meeting_checks`](#sales_meeting_checks) | Calendar → Fireflies: whether a past meeting of a deal has a recording, with a cooldown (6 h for recent meetings, 24 h for older ones) so it is not asked again too soon. |
|  | [`sales_uploads`](#sales_uploads) | A file a person added as evidence, its stored original, and how its text was read (text, docx, pdf, vision, speech) or why it failed. |
|  | [`sales_deleted_deals`](#sales_deleted_deals) | A HubSpot deal deleted in Loop: the daily sync does not import it again; pulling it by hand removes the marker. |
|  | [`sales_provider_usage`](#sales_provider_usage) | Requests each member's Fireflies key made per UTC day and when Fireflies asked to wait (the plan's budget). |
|  | [`sales_assessments`](#sales_assessments) | One version of a deal's understanding (decision, milestone, thesis, commercials, risks, unknowns) written from the accepted evidence (`evidence_hash`, `source_ids`). |
|  | [`sales_people`](#sales_people) | Someone on a deal (customer, partner, own team, unknown) with buying role, identity and the evidence they appear in. |
|  | [`sales_beliefs`](#sales_beliefs) | Where one person (or the account) stands on one of the eight belief dimensions in one assessment, with cited quotes. |
|  | [`sales_facts`](#sales_facts) | A fact or timeline event of one assessment with its source and the exact words it rests on. |
|  | [`sales_digests`](#sales_digests) | The verbatim passages chosen from one long source, cached by its text hash (long evidence is read once). |
|  | [`sales_issues`](#sales_issues) | A recurring preparation problem of one deal and step (EX ticket) with its count and last attempts; resolved when the step succeeds. |
|  | [`sales_plans`](#sales_plans) | One outreach batch of a deal (window, budget, batch size, the understanding it was made from, the model's decision brief, steps the rules left out). |
|  | [`sales_outcomes`](#sales_outcomes) | What really happened on a deal, reported by a person (reply, conversation, no response, sent, done, skipped, defer, opt-out, rejected), with its effects applied in code. |
|  | [`sales_suppressions`](#sales_suppressions) | A company key, email or phone that must not be contacted; every step to it fails its check. |
|  | [`sales_attention_reviews`](#sales_attention_reviews) | A Needs attention item someone marked "Reviewed today" (hidden for that day while the situation is unchanged). |
|  | [`sales_knowledge_roots`](#sales_knowledge_roots) | A Google Drive folder or file the workspace's product knowledge is read from (read only, the workspace's service account). |
|  | [`sales_knowledge_files`](#sales_knowledge_files) | A Drive file under a knowledge root: its version, whether its text is indexed, or why not (unsupported, too large, failed, removed). |
|  | [`sales_knowledge_chunks`](#sales_knowledge_chunks) | A passage of an indexed file (≤4,000 characters, overlapping) with its place (page, tab and rows). |
|  | [`sales_folders`](#sales_folders) | A content library folder: Shared sales content, one per deal, or custom (nested). |
|  | [`sales_assets`](#sales_assets) | A file in the content library (uploaded or generated collateral) with its sharing state. |
|  | [`sales_checks`](#sales_checks) | One interaction check of a deal: what changed in its sources (customer, our own activity, uncertain) and the result (unchanged, activity_only, incomplete, updated, kept, failed). |
|  | [`sales_improve_items`](#sales_improve_items) | An objection or knowledge gap from one assessment with verbatim proof of the customer's need and of the answer that fell short; shown on Improve while both scores are at least 80 and the assessment is current. |
|  | [`sales_reminders`](#sales_reminders) | One team reminder for one person on one day (one per day across email and WhatsApp), reserved before sending: pending, accepted, failed or unknown (resolved by a person). |
| Market watch | [`competitors`](#competitors) | A competitor the workspace tracks, with the pages to watch (changelog, blog, pricing, G2). |
|  | [`competitor_signals`](#competitor_signals) | Something a competitor published (changelog entry, blog post, pricing change, news), summarised and tagged. |
|  | [`pricing_snapshots`](#pricing_snapshots) | A fetched copy of a competitor's pricing page, flagged when it changed since the last fetch. |
|  | [`market_watches`](#market_watches) | An industry, compliance or integration source to monitor (regulator pages, partner changelogs, news). |
|  | [`market_signals`](#market_signals) | An item found on a market watch source, with whether it affects the roadmap. |
|  | [`parity_capabilities`](#parity_capabilities) | One row of the feature parity grid: a capability and how well each competitor covers it. |
| Documents and planning | [`prds`](#prds) | A product requirements document (Markdown), optionally generated from tickets and code. |
|  | [`daily_notes`](#daily_notes) | Notes: daily notes, meeting notes, decisions and learnings, stored as text and editor blocks, with stored flags for the action/decision/learning filters. |
|  | [`library_documents`](#library_documents) | A document in the library (LMS): uploaded files and saved PRD PDFs, with extracted text for search. |
|  | [`roadmaps`](#roadmaps) | A member's own quarterly roadmap: months and the epics planned in each, from their Jira. |
| Prototypes | [`prototypes`](#prototypes) | An interactive prototype built in the studio. |
|  | [`prototype_files`](#prototype_files) | A source file of a prototype (React/Vite). |
|  | [`prototype_messages`](#prototype_messages) | The chat that drives a prototype: user requests and assistant replies. |
| Copilot | [`copilot_messages`](#copilot_messages) | One line of a user's Copilot conversation log. |
|  | [`copilot_plans`](#copilot_plans) | A plan Copilot proposed: its answer plus Jira actions (create, comment, assign, transition) waiting for approval, and their results once run. |
|  | [`copilot_audit`](#copilot_audit) | Audit trail of every Copilot plan that was run against Jira: the exact plan, its hash, who ran it and the results. |

## How the main tables connect

```text
users ──< memberships >── workspaces ──< every other table (workspace_id)

repositories ──< codebase_snapshots ──< codebase_modules        (cascade)
repositories ──< release_jobs ──> release_packs
marketing_features ──< marketing_campaigns, avatar_videos
runs (briefing-run) ──< standups ──< evaluations                (cascade)
runs (briefing-run) ──< pm_insights
jira_issues ──< correlations >── cliq_messages                  (cascade from the message)
competitors ──< competitor_signals, pricing_snapshots
market_watches ──< market_signals
prototypes ──< prototype_files, prototype_messages              (cascade)
copilot_plans ──< copilot_audit;  users ──< copilot_messages
runs ──< runs (parent_run_id), llm_usage (run_id)
campaigns / artifacts / release_jobs ──< stored_files            (owner_type + owner_ref)
```

`A ──< B` means one A has many B.

## Accounts and workspaces

Who can sign in and which workspace (tenant) they work in, and the internal DB console log. These tables are platform-wide: they have no `workspace_id`.

### `users`

A person who can sign in (email + password, or Google / Microsoft through authn). One row per email; in local (laptop) mode, one local owner.

- **Written by:** Sign-up, accepting an invitation, the first SSO sign-in (`api/routers/native_auth.py`)
- **Read by:** Every request (who is calling), member lists
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `email` | varchar(320) | no | `""` | indexed |  |
| `name` | varchar(200) | no | `""` |  |  |
| `avatar_url` | varchar(1024) | no | `""` |  |  |
| `password_hash` | text | no | `""` |  | argon2id hash; empty for SSO-only accounts and the local owner. |
| `email_verified_at` | timestamp | yes |  |  |  |
| `auth_method` | varchar(16) | no | `""` |  |  |
| `last_login_at` | timestamp | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `last_seen_at` | timestamp | yes |  |  | Updated at most every 5 minutes. |

**Constraints**

- Unique index `uq_users_email_lower` on `` where `email <> ''`

[Back to the table list](#tables-at-a-glance)

### `workspaces`

A tenant. Every other table's rows belong to exactly one workspace. Created at sign-up (one per person) or from the internal console.

- **Written by:** Sign-up, the internal console, Settings → General
- **Read by:** Every request (workspace context and settings)
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `slug` | varchar(80) | no |  | unique | URL-safe name, at most 60 characters. Also the data folder name: `/srv/data/workspaces/<slug>/`. |
| `name` | varchar(200) | no | `""` |  |  |
| `kind` | varchar(32) | no | `"organization"` |  | `organization` or `personal`. |
| `personal_user_id` | integer | yes |  | FK → `users.id`, unique | Owner of a personal workspace (one per user). |
| `timezone` | varchar(64) | no | `"UTC"` |  |  |
| `profile` | jsonb | no | `{}` |  | Product profile and preferences (product name, market watch settings, prototype kit, ...). |
| `data_key` | text | no | `""` |  | The workspace's own encryption key, itself encrypted with `APP_ENCRYPTION_KEY`. Decrypts `connections.secrets`. |
| `config_version` | integer | no | `1` |  | Bumped on every settings change; invalidates the cached workspace settings. |
| `onboarded_at` | timestamp | yes |  |  |  |
| `invited_owner_email` | varchar(320) | no | `""` |  | Set when the internal console creates the workspace: this person becomes owner on first visit (nobody else becomes owner by being first). |
| `marketing_only` | boolean | no | `false` |  | Marketing-only mode (app/marketing_mode.py): product-management modules hidden and their API answers 404. Only internal staff change it, from the internal console; nothing is deleted. |
| `sales_enabled` | boolean | no | `true` |  |  |
| `allowed_email_domains` | jsonb | no | `[]` |  | Invitations and joins accept only these email domains; empty = any. |
| `signup_profile` | jsonb | no | `{}` |  |  |
| `market_ambiguous_names` | jsonb | no | `[]` |  |  |
| `market_news_terms` | jsonb | no | `[]` |  |  |
| `market_news_region` | varchar(2) | no | `""` |  | Market watch's Google News edition (2 letters); empty = the market country, else US. |
| `market_country` | varchar(2) | no | `""` |  | The country the workspace sells in (ISO 3166 code, services/market.COUNTRIES); empty = neutral. |
| `market_languages` | jsonb | no | `[]` |  | The market's languages, main first (ISO 639 codes); empty = the country's. |
| `market_currency` | varchar(3) | no | `""` |  | The market's currency (3-letter code); empty = the country's. |
| `market_phone_code` | varchar(6) | no | `""` |  | The phone code shown in films (e.g. +44); empty = the country's. |
| `market_id_document` | varchar(60) | no | `""` |  | The personal ID document films name; empty = the country's. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |

[Back to the table list](#tables-at-a-glance)

### `memberships`

Links a user to a workspace with a role: `owner`, `admin`, a team role (`sales`, `marketing`, `product`), `member` or a custom role (`custom:<id>`). The role decides which sections and modules the user sees and changes (app/access.py).

- **Written by:** Sign-up (owner), accepting an invitation, Settings → Members
- **Read by:** Every request (role checks; cached 30 s in Redis)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | no |  | FK → `users.id`, cascade, indexed |  |
| `role` | varchar(16) | no | `"member"` |  | `owner`, `admin`, `sales`, `marketing`, `product`, `member` or `custom:<id>` (a `workspace_roles` row). |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no |  | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `user_id, workspace_id` (`uq_membership`)
- Unique index `uq_memberships_one_owner` on `workspace_id` where `role = 'owner'`

[Back to the table list](#tables-at-a-glance)

### `workspace_roles`

A workspace's own roles (app/access.py): a name and a level (none, view, edit, manage) per section module. Members hold one as `memberships.role = "custom:<id>"`; built-in roles live in code.

- **Written by:** Settings → Members & roles (admins)
- **Read by:** Every request (the member's access is resolved from their role)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(60) | no |  |  |  |
| `description` | varchar(300) | no | `""` |  |  |
| `access` | jsonb | no | `{}` |  |  |
| `created_by_user_id` | integer | yes |  |  | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, name` (`uq_workspace_role_name`)

[Back to the table list](#tables-at-a-glance)

### `auth_sessions`

One signed-in browser: the hash of its current refresh token (and the previous one, to catch a replayed token), the workspace it entered, and its idle and absolute limits.

- **Written by:** Sign-in, refresh (rotation), Enter workspace, sign-out; deleted a week after it ends
- **Read by:** Every request (the access token names its session)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | varchar(32) | no | auto | PK |  |
| `user_id` | integer | no |  | FK → `users.id`, cascade |  |
| `refresh_hash` | varchar(64) | no |  | unique |  |
| `previous_refresh_hash` | varchar(64) | no | `""` | indexed |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `last_used_at` | timestamp | no | now (UTC) |  |  |
| `expires_at` | timestamp | no |  |  |  |
| `absolute_expires_at` | timestamp | no |  |  |  |
| `revoked_at` | timestamp | yes |  |  |  |
| `revoked_reason` | varchar(32) | no | `""` |  |  |
| `ip` | varchar(64) | no | `""` |  |  |
| `user_agent` | varchar(300) | no | `""` |  |  |
| `workspace_id` | integer | yes |  | FK → `workspaces.id`, set null | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_auth_sessions_user` on `user_id, revoked_at`

[Back to the table list](#tables-at-a-glance)

### `auth_tokens`

One-time links: confirm an email (24 h), an invitation (7 days) or a password reset (30 min). Only the hash is stored; a link works once.

- **Written by:** Sign-up, invitations (Settings → Members, internal console), Forgot password; deleted a week after it ends
- **Read by:** The link's page (sign-up, accept invitation, reset password)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `kind` | varchar(16) | no |  |  |  |
| `token_hash` | varchar(64) | no |  | unique |  |
| `email` | varchar(320) | no | `""` |  |  |
| `user_id` | integer | yes |  | FK → `users.id`, cascade |  |
| `role` | varchar(16) | no | `""` |  |  |
| `created_by_user_id` | integer | yes |  |  | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `expires_at` | timestamp | no |  |  |  |
| `used_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | yes |  | FK → `workspaces.id`, cascade | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_auth_tokens_kind_email` on `kind, email`

[Back to the table list](#tables-at-a-glance)

### `password_history`

Earlier password hashes of a user: the last few cannot be used again.

- **Written by:** Password change and reset
- **Read by:** Password change and reset
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | no |  | FK → `users.id`, cascade, indexed |  |
| `password_hash` | text | no |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |

[Back to the table list](#tables-at-a-glance)

### `sso_identities`

A Google or Microsoft account linked to a user (provider + its user id), once the provider confirmed the email.

- **Written by:** The first SSO sign-in
- **Read by:** SSO sign-in
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | no |  | FK → `users.id`, cascade, indexed |  |
| `provider` | varchar(32) | no |  |  |  |
| `subject` | varchar(255) | no |  |  |  |
| `email` | varchar(320) | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `last_login_at` | timestamp | yes |  |  |  |

**Constraints**

- Unique together: `provider, subject` (`uq_sso_identity`)

[Back to the table list](#tables-at-a-glance)

### `platform_settings`

Install-wide settings internal staff change without a deploy. `blocked_email_domains`: extra email domains that cannot sign up (AC-4621), on top of the built-in lists in `app/email_domains.py`.

- **Written by:** Internal console → Sign-up rules (internal admins and owners)
- **Read by:** Sign-up and workspace creation (cached a minute per process)
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `key` | varchar(64) | no | auto | PK |  |
| `value` | jsonb | no | `[]` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `updated_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |

[Back to the table list](#tables-at-a-glance)

### `db_query_log`

Every query run in the internal DB console (read-only, internal admins and owners): who, the SQL, and whether it ran, was blocked or failed. Never pruned.

- **Written by:** Internal console → DB console (`services/db_console.py`)
- **Read by:** DB console history, security review
- **Scope:** platform-wide (no `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | no |  | indexed |  |
| `email` | varchar(320) | no | `""` |  |  |
| `sql` | text | no | `""` |  |  |
| `status` | varchar(16) | no | `""` |  |  |
| `row_count` | integer | no | `0` |  |  |
| `duration_ms` | integer | no | `0` |  |  |
| `error` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) | indexed |  |

**Constraints**

- Index `ix_db_query_log_user_created` on `user_id, created_at`

[Back to the table list](#tables-at-a-glance)

## Workspace configuration

Per-workspace settings: integrations, the product repository, the team directory, pipeline schedules and the audit log.

### `connections`

Credentials and settings for one integration (Jira, Zoho Cliq, OpenAI, Google, Bitbucket, HeyGen, SMTP, ...). Non-secret values are in `config`; secrets are encrypted with the workspace's `data_key`.

- **Written by:** Settings → Connections (admins)
- **Read by:** Every integration client; the workspace settings resolver
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `provider` | varchar(48) | no |  | indexed | Integration ID, e.g. `jira`, `cliq`, `llm`, `google`, `bitbucket`, `heygen`, `smtp`. |
| `name` | varchar(80) | no | `"default"` |  |  |
| `user_id` | integer | no | `0` |  | 0 = shared by the workspace. Jira, Cliq and SMTP are personal: one row per member (users.id), used only for that member. |
| `config` | jsonb | no | `{}` |  | Non-secret settings (base URL, project keys, model routes, ...). |
| `secrets` | text | no | `""` |  | Encrypted JSON of tokens and keys. Never returned by the API. |
| `secret_hints` | jsonb | no | `{}` |  | Masked hints shown in Settings (e.g. last 4 characters). |
| `status` | varchar(24) | no | `"untested"` |  | `untested`, `incomplete` (required values missing), `connected`, or an error after a failed test. |
| `last_verified_at` | timestamp | yes |  |  |  |
| `last_error` | text | no | `""` |  |  |
| `updated_by` | varchar(320) | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, provider, name, user_id` (`uq_connection`)

[Back to the table list](#tables-at-a-glance)

### `repositories`

The product Git repository the workspace tracks: where to fetch it, which branches matter, which folders are released, and the frontend folder used for screenshots.

- **Written by:** Settings → Repositories (admins); fetch jobs update the `last_fetch_*` and cache columns
- **Read by:** Codebase indexing, release detection, feature discovery, release screenshots
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(120) | no |  |  |  |
| `provider` | varchar(24) | no | `"bitbucket"` |  |  |
| `remote_url` | varchar(1024) | no | `""` |  |  |
| `connection_id` | integer | yes |  | → `connections.id` | The Bitbucket/GitHub/GitLab connection used to fetch (no database foreign key). |
| `mode` | varchar(16) | no | `"managed"` |  | `managed` (the app keeps its own mirror) or `local` (a folder on the machine; not allowed in production). |
| `local_path` | varchar(1024) | no | `""` |  |  |
| `default_branch` | varchar(200) | no | `"main"` |  |  |
| `product_branch` | varchar(200) | no | `""` |  | Branch indexed for code context; empty means the default branch. |
| `release_pattern` | varchar(200) | no | `"release/YYYY-MM-DD"` |  | Release branch naming, e.g. `release/YYYY-MM-DD` (older release model). |
| `merge_format` | varchar(24) | no | `"any"` |  |  |
| `path_scopes` | jsonb | no | `[]` |  | Folders that belong to the product; changes elsewhere are ignored. |
| `mainline_path_scopes` | jsonb | no | `[]` |  | Folders released by merging straight into the default branch (e.g. `apps/web/`). Every default-branch commit touching them is released. |
| `ui_path` | varchar(512) | no | `""` |  | Frontend folder used for release screenshots. |
| `tracked` | boolean | no | `false` |  |  |
| `sheet_tab_id` | integer | yes |  |  |  |
| `last_fetch_at` | timestamp | yes |  |  |  |
| `last_fetch_status` | varchar(24) | no | `"never"` |  |  |
| `last_fetch_error` | text | no | `""` |  |  |
| `branches_cache` | jsonb | no | `[]` |  | Last fetched branch list. |
| `indexed_branches` | jsonb | no | `[]` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, name` (`uq_repository_name`)

[Back to the table list](#tables-at-a-glance)

### `people`

Team directory: maps a teammate to their Jira account and Cliq user, so briefings and nudges reach the right person.

- **Written by:** Settings → People (admins)
- **Read by:** Briefings, release asks (Cliq DMs), Copilot assignee matching
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(200) | no |  |  |  |
| `short` | varchar(80) | no | `""` |  |  |
| `email` | varchar(320) | no | `""` |  |  |
| `jira_account_id` | varchar(128) | no | `""` |  |  |
| `cliq_user_id` | varchar(128) | no | `""` |  |  |
| `cliq_chat_id` | varchar(128) | no | `""` |  |  |
| `role` | varchar(24) | no | `"dev"` |  | `dev`, `qa`, `pm`, `notes_pm` or `other`. |
| `team` | varchar(80) | no | `""` |  |  |
| `aliases` | jsonb | no | `[]` |  | Other names the person goes by in tickets and chats. |
| `active` | boolean | no | `true` |  |  |
| `notes` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `pipeline_configs`

One row per pipeline per workspace: whether it is on, its cron schedule, its saved settings and when it fires next. Seeded when a workspace is created.

- **Written by:** Workspace creation, Settings → Pipelines (admins), the scheduler (`last_fired_at`, `next_fire_at`)
- **Read by:** Scheduler (only due rows), *Run now*, pipeline pages
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `pipeline_id` | varchar(64) | no |  |  | Pipeline ID from the registry, e.g. `daily-sync`, `release-notes`, `storage-cleanup`. |
| `enabled` | boolean | no | `true` |  | Off = the pipeline cannot run in this workspace. |
| `schedule` | varchar(120) | no | `""` |  | Cron expression, in the workspace timezone. |
| `schedule_enabled` | boolean | no | `false` |  |  |
| `settings` | jsonb | no | `{}` |  | Saved settings for the pipeline (validated against its settings schema). Only admins override them, also through *Run now*. |
| `last_fired_at` | timestamp | yes |  |  | When the scheduler last started it (prevents double starts). |
| `next_fire_at` | timestamp | yes |  | indexed | Next fire time (UTC). Cleared automatically when the schedule, switches, last fire or workspace timezone change; the scheduler recomputes it. |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, pipeline_id` (`uq_pipeline_config`)

[Back to the table list](#tables-at-a-glance)

### `audit_events`

Log of configuration changes: who changed what and when (connections, repositories, members, pipelines). Never pruned.

- **Written by:** Admin actions (`store.audit`)
- **Read by:** Settings → Security → Audit log
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `actor` | varchar(320) | no | `""` |  | Email of the user who made the change. |
| `actor_user_id` | integer | yes |  |  | `users.id` of that user. |
| `action` | varchar(64) | no |  | indexed | e.g. `connection.saved`, `repository.saved`, `pipeline.updated`, `member.role`, `member.removed`. |
| `target` | varchar(256) | no | `""` |  |  |
| `detail` | jsonb | no | `{}` |  |  |
| `created_at` | timestamp | no | now (UTC) | indexed |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_audit_events_ws_created` on `workspace_id, created_at`
- Index `ix_audit_events_ws_target` on `workspace_id, target, created_at`

[Back to the table list](#tables-at-a-glance)

## Jobs, usage and storage

Background work, what it cost, and the generated files that reached Google Drive.

### `runs`

Every background job: pipeline runs (Daily sync, Release notes, ...), one-off jobs (campaign generation, artifact builds) and briefing runs (`kind = briefing-run:u<id>`, one per member). Holds progress steps, logs, result and the worker lease. Finished runs are deleted after 90 days.

- **Written by:** `jobs.enqueue`, the worker (status, steps, logs, heartbeat), the scheduler, the briefing pipeline
- **Read by:** Pipelines → Runs, every page that shows job progress, briefings (standups and insights point here)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who started it; the worker runs the job (and records its LLM usage) as this user. |
| `kind` | varchar(64) | no | `""` | indexed | Job kind (usually the task name; `briefing-run` for briefing runs). At most one queued or running run per kind per workspace. |
| `pipeline_id` | varchar(64) | no | `""` | indexed | The pipeline that started it, if any. |
| `task` | varchar(64) | no | `""` |  |  |
| `params` | jsonb | no | `{}` |  | Task parameters: the pipeline's saved settings merged with admin overrides. |
| `trigger` | varchar(32) | no | `"manual"` |  | `manual`, `schedule`, `maintenance` or `recovery`. |
| `started_by` | varchar(256) | no | `""` |  | User email, `schedule` or `system`. |
| `parent_run_id` | integer | yes |  | → `runs.id`, indexed | Set when a pipeline step runs as its own child run. |
| `status` | varchar(32) | no | `"queued"` | indexed | `queued` → `running` → `completed`, `failed` or `cancelled`. |
| `steps` | jsonb | no | `{}` |  | Per-step progress shown in the UI; each step stores its `seq` (order). |
| `logs` | jsonb | no | `[]` |  | Log lines; ends with the traceback frames on failure. |
| `result` | jsonb | no | `{}` |  | Task result. Briefing runs keep their window and counts here. |
| `cost` | jsonb | no | `{}` |  | LLM and provider cost summary. |
| `error` | text | no | `""` |  | Redacted error text (no tokens or keys). |
| `diagnostics` | jsonb | no | `[]` |  |  |
| `attempts` | integer | no | `0` |  |  |
| `max_attempts` | integer | no | `1` |  |  |
| `cancel_requested` | boolean | no | `false` |  | Set by *Cancel*; the worker stops at the next checkpoint. |
| `lease_owner` | varchar(128) | no | `""` |  | Worker that holds the run. The lease expires if the worker dies, so another worker can recover it. |
| `lease_expires_at` | timestamp | yes |  |  |  |
| `heartbeat_at` | timestamp | yes |  |  |  |
| `worker_pid` | integer | no | `0` |  |  |
| `created_at` | timestamp | no | now (UTC) | indexed |  |
| `started_at` | timestamp | yes |  |  |  |
| `finished_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_runs_claim` on `status, lease_expires_at`
- Index `ix_runs_ws_created` on `workspace_id, created_at`
- Index `ix_runs_ws_pipeline` on `workspace_id, pipeline_id, id`
- Index `ix_runs_ws_status` on `workspace_id, status`
- Unique index `uq_runs_one_active_per_kind` on `workspace_id, kind` where `status IN ('queued', 'running')`

[Back to the table list](#tables-at-a-glance)

### `llm_usage`

One row per LLM call: which product surface asked, which model, how many tokens, and for which user. Kept 90 days; `usage_daily` keeps the totals.

- **Written by:** The LLM client after each call
- **Read by:** Usage reporting
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | yes |  | indexed | User the call was made for (the signed-in user, or whoever started the job). |
| `surface` | varchar(64) | no | `""` | indexed | Product area that made the call, e.g. `marketing`, `prototype`, `copilot`. |
| `model` | varchar(128) | no | `""` |  |  |
| `prompt_tokens` | integer | no | `0` |  |  |
| `completion_tokens` | integer | no | `0` |  |  |
| `total_tokens` | integer | no | `0` |  |  |
| `run_id` | integer | yes |  | → `runs.id`, indexed |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_llm_usage_ws_created` on `workspace_id, created_at`

[Back to the table list](#tables-at-a-glance)

### `usage_daily`

LLM usage totals per workspace, workspace-local day, surface, model and user. Kept forever for billing and quotas.

- **Written by:** The LLM client after each call (upsert)
- **Read by:** Usage, billing and quota checks
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `day` | varchar(10) | no |  |  | `YYYY-MM-DD` in the workspace timezone. |
| `user_id` | integer | no | `0` |  | `users.id`, or 0 for background work. |
| `surface` | varchar(64) | no | `""` |  |  |
| `model` | varchar(128) | no | `""` |  |  |
| `calls` | integer | no | `0` |  |  |
| `prompt_tokens` | integer | no | `0` |  |  |
| `completion_tokens` | integer | no | `0` |  |  |
| `total_tokens` | integer | no | `0` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, day, surface, model, user_id` (`uq_usage_daily`)

[Back to the table list](#tables-at-a-glance)

### `stored_files`

One row per generated file that reached Google Drive (campaign asset, artifact PDF, release-note file), written next to the owner's JSON record.

- **Written by:** Uploads (`stored_files.sync_*`), storage cleanup, weekly reconcile
- **Read by:** Storage cleanup (due files), storage usage (`GET /api/workspace/storage`)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `owner_type` | varchar(24) | no |  |  | `campaign`, `artifact` or `release_job`. |
| `owner_ref` | varchar(200) | no |  |  | Campaign id, artifact file stem or release job id. |
| `name` | varchar(512) | no |  |  |  |
| `path` | varchar(1024) | no | `""` |  | Server path (relative to the workspace folder). |
| `size` | bigint | no | `0` |  |  |
| `drive_file_id` | varchar(160) | no | `""` |  |  |
| `drive_url` | varchar(1024) | no | `""` |  |  |
| `uploaded_at` | timestamp | yes |  |  | When it reached Drive; cleanup counts the retention from here. |
| `local_deleted_at` | timestamp | yes |  |  | When storage cleanup removed the server copy (the app then opens the Drive file). |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_type, owner_ref, name` (`uq_stored_file`)
- Index `ix_stored_files_ws_due` on `workspace_id, local_deleted_at, uploaded_at`

[Back to the table list](#tables-at-a-glance)

## Personal: Jira, Cliq and briefings

Each member's own data, synced with their own Jira and Cliq accounts. Every table has `owner_user_id`, and a member only ever sees their own rows.

### `jira_issues`

A cached copy of a Jira ticket from the configured projects, including comments and change history. Archived tickets are deleted 180 days after archiving unless a PRD cites them.

- **Written by:** Jira sync (`services/ingest.py`)
- **Read by:** Issues page, briefings, PRD and Copilot context, search
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `issue_key` | varchar(32) | no |  | indexed | e.g. `ACT-1234`. |
| `jira_id` | varchar(32) | no | `""` |  |  |
| `summary` | varchar(512) | no | `""` |  |  |
| `description` | text | no | `""` |  |  |
| `status` | varchar(64) | no | `""` |  |  |
| `status_category` | varchar(32) | no | `""` |  | Jira status category (To Do, In Progress, Done). |
| `priority` | varchar(32) | no | `""` |  |  |
| `issue_type` | varchar(64) | no | `""` |  |  |
| `assignee` | varchar(128) | no | `""` |  |  |
| `assignee_id` | varchar(64) | no | `""` |  |  |
| `creator` | varchar(128) | no | `""` |  |  |
| `labels` | varchar(512) | no | `""` |  |  |
| `created_at` | timestamp | yes |  |  |  |
| `updated_at` | timestamp | yes |  | indexed |  |
| `due_date` | timestamp | yes |  |  |  |
| `comments_json` | jsonb | no | `[]` |  |  |
| `changelog_json` | jsonb | no | `[]` |  | Raw Jira change history (the source `issue_changes` is built from). |
| `extra_json` | jsonb | no | `{}` |  |  |
| `url` | varchar(512) | no | `""` |  |  |
| `ingested_at` | timestamp | no | now (UTC) |  |  |
| `archived_at` | timestamp | yes |  | indexed | Set when the ticket left the synced set (closed or moved). |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_user_id, issue_key` (`uq_jira_issue_key`)
- Index `ix_jira_issues_ws_archived_updated` on `workspace_id, owner_user_id, archived_at, updated_at`

[Back to the table list](#tables-at-a-glance)

### `issue_changes`

Individual field changes on Jira tickets (status, assignee, ...), with a noise flag and an impact level. Kept 180 days.

- **Written by:** Jira sync
- **Read by:** Briefings (what moved), standups
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `issue_key` | varchar(32) | no |  | indexed |  |
| `change_type` | varchar(64) | no |  |  |  |
| `field` | varchar(64) | no | `""` |  |  |
| `from_value` | text | no | `""` |  |  |
| `to_value` | text | no | `""` |  |  |
| `author` | varchar(128) | no | `""` |  |  |
| `changed_at` | timestamp | yes |  |  |  |
| `noisy` | boolean | no | `false` |  | Change judged unimportant (e.g. label shuffles). |
| `impact` | varchar(16) | no | `"medium"` |  | `low`, `medium` or `high`. |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `cliq_chats`

A Zoho Cliq chat or channel the workspace reads.

- **Written by:** Cliq sync
- **Read by:** Cliq sync, briefing context
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `chat_id` | varchar(128) | no |  | indexed |  |
| `name` | varchar(256) | no | `""` |  |  |
| `chat_type` | varchar(64) | no | `""` |  |  |
| `last_modified` | timestamp | yes |  |  |  |
| `raw` | jsonb | no | `{}` |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_user_id, chat_id` (`uq_cliq_chat`)

[Back to the table list](#tables-at-a-glance)

### `cliq_messages`

A Cliq message, with whether it looks relevant to product work and which ticket keys it mentions. Kept 90 days.

- **Written by:** Cliq sync
- **Read by:** Briefings, correlations, search
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `chat_id` | varchar(128) | no |  | indexed |  |
| `chat_name` | varchar(256) | no | `""` |  |  |
| `message_id` | varchar(128) | no | `""` |  |  |
| `thread_id` | varchar(128) | no | `""` |  |  |
| `sender` | varchar(128) | no | `""` |  |  |
| `sender_id` | varchar(128) | no | `""` |  |  |
| `message` | text | no | `""` |  |  |
| `timestamp` | timestamp | yes |  | indexed |  |
| `relevant` | boolean | no | `false` |  | Message looks related to product work. |
| `relevance_reasons` | jsonb | no | `[]` |  |  |
| `ticket_keys` | jsonb | no | `[]` |  | Jira keys mentioned in the message. |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_user_id, chat_id, message_id` (`uq_cliq_msg`)
- Index `ix_cliq_messages_ws_timestamp` on `workspace_id, owner_user_id, timestamp`

[Back to the table list](#tables-at-a-glance)

### `correlations`

A link between a Jira ticket and a Cliq message. Level 1 = the message mentions the ticket key (HIGH confidence); level 2 = it contains the ticket's title (MEDIUM). Rebuilt on every briefing run.

- **Written by:** Briefing pipeline (`intelligence.correlate`)
- **Read by:** Briefings (chat evidence per ticket)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `issue_key` | varchar(32) | no |  | indexed |  |
| `message_id` | integer | no |  | FK → `cliq_messages.id`, cascade, indexed |  |
| `level` | integer | no | `1` |  | 1 = ticket key mentioned, 2 = ticket title found in the message. |
| `confidence` | varchar(16) | no | `"HIGH"` |  |  |
| `match_reason` | varchar(256) | no | `""` |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `pm_insights`

Insights produced by a briefing run: blockers, risks, suggested actions, each with sources and a confidence.

- **Written by:** Briefing pipeline
- **Read by:** Overview, briefing pages
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `run_id` | integer | no |  | → `runs.id`, indexed | The briefing run (`runs.id`). |
| `type` | varchar(32) | no |  | indexed | `blocker`, `risk` or `action`. |
| `title` | varchar(256) | no |  |  |  |
| `description` | text | no | `""` |  |  |
| `action` | text | no | `""` |  |  |
| `action_type` | varchar(32) | no | `""` |  |  |
| `confidence` | varchar(16) | no | `"MEDIUM"` |  |  |
| `issue_key` | varchar(32) | no | `""` |  |  |
| `sources` | jsonb | no | `[]` |  |  |
| `why` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `standups`

One generated briefing: what needs attention, what is at risk, what finished, team signals, actions for today and the week, and the Cliq message that was sent.

- **Written by:** Briefing pipeline; delivery updates `delivered_at` / `delivery_status`
- **Read by:** Overview and Standup pages
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `run_id` | integer | no |  | → `runs.id`, indexed | The briefing run (`runs.id`). |
| `window_start` | timestamp | yes |  |  | Briefing window in workspace wall-clock time (not UTC). |
| `window_end` | timestamp | yes |  |  | Briefing window in workspace wall-clock time (not UTC). |
| `needs_attention` | jsonb | no | `[]` |  |  |
| `at_risk` | jsonb | no | `[]` |  |  |
| `completed` | jsonb | no | `[]` |  |  |
| `team_signals` | jsonb | no | `[]` |  |  |
| `todays_actions` | jsonb | no | `[]` |  |  |
| `bugs` | jsonb | no | `[]` |  |  |
| `tasks` | jsonb | no | `[]` |  |  |
| `wallet_requests` | jsonb | no | `[]` |  |  |
| `long_pending` | jsonb | no | `[]` |  |  |
| `week_actions` | jsonb | no | `[]` |  |  |
| `this_week` | jsonb | no | `[]` |  |  |
| `other_actions` | jsonb | no | `[]` |  |  |
| `cliq_briefing` | jsonb | no | `{}` |  |  |
| `dev_load` | jsonb | no | `[]` |  |  |
| `monday_plan` | jsonb | no | `{}` |  |  |
| `raw_markdown` | text | no | `""` |  | The briefing as Markdown. |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `delivered_at` | timestamp | yes |  |  |  |
| `delivery_status` | varchar(32) | no | `"pending"` |  | `pending`, `sent`, `emailed`, `failed` or `skipped_unconfigured` (Cliq / email delivery). |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `evaluations`

Automatic quality scores for one standup (0 to 1): signal detection, prioritisation, grounding, actionability, completeness, noise, hallucination.

- **Written by:** Briefing pipeline (`services/evaluate.py`)
- **Read by:** Briefing quality tracking
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `standup_id` | integer | no |  | FK → `standups.id`, cascade, indexed |  |
| `overall` | float | no | `0` |  |  |
| `signal_detection` | float | no | `0` |  |  |
| `prioritization` | float | no | `0` |  |  |
| `grounding` | float | no | `0` |  |  |
| `actionability` | float | no | `0` |  |  |
| `completeness` | float | no | `0` |  |  |
| `noise` | float | no | `0` |  |  |
| `hallucination` | float | no | `0` |  |  |
| `notes` | jsonb | no | `{}` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `hidden_cards`

Cards a member dismissed on their overview, so they stay hidden across refreshes.

- **Written by:** Hide / unhide on the overview
- **Read by:** Overview
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `card_key` | varchar(256) | no |  | indexed | Stable key of the dismissed card (usually built from the ticket key). |
| `title` | varchar(256) | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_user_id, card_key` (`uq_hidden_card_key`)

[Back to the table list](#tables-at-a-glance)

### `user_preferences`

A member's own settings in a workspace: whether their scheduled briefing goes to Cliq and/or email, and how the briefing knows them (name, Cliq ID, mentions).

- **Written by:** Settings → Your briefing
- **Read by:** Briefing delivery, the member's settings (`build_context`)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `prefs` | jsonb | no | `{}` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, owner_user_id` (`uq_user_preferences`)

[Back to the table list](#tables-at-a-glance)

## Codebase

The indexed product repository: snapshots of a branch, its modules and questions asked about it.

### `codebase_snapshots`

One indexing pass over a branch of the product repository: the commit, how far it is from the remote, module count and a summary of recent changes. The latest five per repository are kept (plus any a PRD, pack, job or ask cites).

- **Written by:** Codebase pipeline (`services/codebase.py`)
- **Read by:** Codebase page; PRD, release-pack and Copilot context (`snapshot_id`)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | yes |  | → `repositories.id`, indexed |  |
| `path` | varchar(512) | no | `""` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `commit_sha` | varchar(64) | no | `""` |  |  |
| `commit_at` | varchar(64) | no | `""` |  |  |
| `commit_message` | varchar(512) | no | `""` |  |  |
| `ahead` | integer | no | `0` |  | Commits the local branch is ahead of the remote. |
| `behind` | integer | no | `0` |  | Commits the local branch is behind the remote. |
| `module_count` | integer | no | `0` |  |  |
| `pulled` | boolean | no | `false` |  |  |
| `pull_error` | text | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `recent_commits` | jsonb | no | `[]` |  |  |
| `live_base` | varchar(128) | no | `""` |  |  |
| `live_summary` | text | no | `""` |  | Summary of changes not yet on the base branch. |
| `live_commits` | jsonb | no | `[]` |  |  |
| `live_files` | jsonb | no | `[]` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `codebase_modules`

A service or module found in a snapshot, with an LLM summary, docs excerpt, folder tree and capabilities. Deleted with its snapshot.

- **Written by:** Codebase pipeline
- **Read by:** Codebase page, codebase Q&A, discovery and PRD context
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `snapshot_id` | integer | no |  | FK → `codebase_snapshots.id`, cascade, indexed |  |
| `name` | varchar(128) | no |  | indexed |  |
| `kind` | varchar(32) | no | `"service"` |  | `service` or `monorepo`. |
| `summary` | text | no | `""` |  |  |
| `docs_excerpt` | text | no | `""` |  |  |
| `tree` | text | no | `""` |  |  |
| `doc_paths` | jsonb | no | `[]` |  |  |
| `capabilities` | jsonb | no | `[]` |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `codebase_asks`

A question asked about the codebase, its plain-language answer (with steps, where, limits) and its cited source files; follow-ups link to the question they continue.

- **Written by:** Codebase page
- **Read by:** Codebase question history
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `question` | text | no | `""` |  |  |
| `answer` | text | no | `""` |  |  |
| `citations` | jsonb | no | `[]` |  | Files and lines the answer is based on. |
| `snapshot_id` | integer | no | `0` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `commit_sha` | varchar(64) | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `repository_id` | integer | yes |  |  |  |
| `project_id` | integer | yes |  |  |  |
| `created_by_user_id` | integer | yes |  |  | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `parent_id` | integer | yes |  |  |  |
| `details` | jsonb | no | `{}` |  |  |
| `feedback` | varchar(8) | no | `""` |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_codebase_asks_ws_repo` on `workspace_id, repository_id, id`

[Back to the table list](#tables-at-a-glance)

### `code_indexes`

One indexed branch of a repository that Codebase questions are answered from: its status (queued, indexing, ready, failed), the commit it read, file counts, and whether Settings keeps it fresh.

- **Written by:** Code index runs (services/code_index.py): after a repository sync, on request, daily refresh
- **Read by:** Codebase page, Settings → Repositories
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | no |  | FK → `repositories.id`, cascade |  |
| `branch` | varchar(200) | no |  |  |  |
| `keep_fresh` | boolean | no | `false` |  |  |
| `status` | varchar(16) | no | `"queued"` |  |  |
| `step` | varchar(120) | no | `""` |  |  |
| `sha` | varchar(64) | no | `""` |  |  |
| `file_count` | integer | no | `0` |  |  |
| `chunk_count` | integer | no | `0` |  |  |
| `module_count` | integer | no | `0` |  |  |
| `error` | text | no | `""` |  |  |
| `run_id` | integer | yes |  |  |  |
| `requested_by_user_id` | integer | yes |  |  |  |
| `indexed_at` | timestamp | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `repository_id, branch` (`uq_code_index_branch`)
- Index `ix_code_indexes_ws_repo` on `workspace_id, repository_id`

[Back to the table list](#tables-at-a-glance)

### `repository_projects`

A named part of a repository (a folder) people can limit Codebase questions to, set in Settings → Repositories.

- **Written by:** Settings → Repositories → Codebase questions
- **Read by:** Codebase page (Part of the product)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | no |  | FK → `repositories.id`, cascade, indexed |  |
| `name` | varchar(80) | no |  |  |  |
| `path` | varchar(300) | no |  |  |  |
| `description` | varchar(400) | no | `""` |  |  |
| `position` | integer | no | `0` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `repository_id, name` (`uq_repository_project_name`)

[Back to the table list](#tables-at-a-glance)

### `git_stashes`

Local changes the app stashed in a local-folder checkout before pulling, so they can be restored.

- **Written by:** Codebase pull (`stash_local_changes`)
- **Read by:** Codebase page (restore)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `label` | varchar(512) | no | `""` |  |  |
| `message` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `restored_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

## Releases and comms

Daily release notes (release jobs) and the generated communication packs.

### `release_jobs`

One release-notes job. Today a *daily* batch of mainline-path changes merged into the default branch (labelled `release/<date>`); older rows are `release/<date>` branch merges. Tracks the job from detection to the approved Google Doc and PDF in Drive.

- **Written by:** Release notes pipeline (`release_worker`), Comms approve / retry
- **Read by:** Comms page, Releases page, storage cleanup
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | yes |  | → `repositories.id`, indexed |  |
| `branch` | varchar(128) | no | `""` |  | Label of the release: `release/<date>` (daily batches use the same label). |
| `sha` | varchar(64) | no | `""` |  | Last commit included. |
| `base_sha` | varchar(64) | no | `""` |  | Commit the previous release ended at. |
| `merged_at` | varchar(64) | no | `""` |  |  |
| `snapshot_id` | integer | no | `0` |  |  |
| `pack_id` | integer | no | `0` | → `release_packs.id` |  |
| `pdf_path` | varchar(512) | no | `""` |  | Server path of the approved PDF (removed by storage cleanup once in Drive). |
| `drive_file_id` | varchar(128) | no | `""` |  | Google Drive file of the published PDF. |
| `drive_link` | varchar(512) | no | `""` |  |  |
| `extraction` | jsonb | no | `{}` |  | Features extracted from the code changes, screenshots, Google Doc ID and upload timestamps. |
| `status` | varchar(64) | no | `"detected"` |  | `detected` → `indexing` → `extracting` → `capturing` → `writing` → `doc_draft` → `pending_review` → `publishing` → `pdf_done`; `error:<stage>` on failure; `skipped`. |
| `error_detail` | text | no | `""` |  |  |
| `triggered_by` | varchar(32) | no | `"auto"` |  | `auto` (daily sync / schedule) or the user who forced it. |
| `source` | varchar(16) | no | `"branch"` |  | `daily` (batch of default-branch changes) or `branch` (older `release/<date>` merge). |
| `commits` | jsonb | no | `[]` |  | Daily batches: the commits included, oldest first (`sha`, `subject`, `merged_at`, `products`). |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, branch, sha` (`uq_release_branch_sha`)

[Back to the table list](#tables-at-a-glance)

### `release_packs`

A generated communication pack: angle, internal update, release notes, newsletter blocks and artifacts. Release jobs point to their pack (`pack_id`).

- **Written by:** Comms → Generate, release jobs
- **Read by:** Comms page, release PDFs
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `title` | varchar(256) | no | `""` |  |  |
| `kind` | varchar(32) | no | `"pack"` |  | `pack` (Comms) or `release_notes` (release jobs). |
| `angle` | text | no | `""` |  |  |
| `internal_update` | text | no | `""` |  |  |
| `release_notes` | text | no | `""` |  |  |
| `newsletter` | jsonb | no | `[]` |  |  |
| `artifacts` | jsonb | no | `[]` |  |  |
| `snapshot_id` | integer | no | `0` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `commit_sha` | varchar(64) | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

## Product marketing

Features found by discovery, the campaigns produced for them, and presenter videos.

### `marketing_features`

A product feature that marketing can talk about. Created by discovery (from merged code) or by hand; synced both ways with the Google Sheet mastersheet. Its content status and stage are stored so the Features table filters and pages in SQL.

- **Written by:** Feature discovery, Marketing page, Google Sheet sync; the `marketing_state` session hook keeps the derived columns current
- **Read by:** Marketing page, campaign generation, Sheet sync
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | no | `0` |  |  |
| `name` | varchar(180) | no |  |  |  |
| `identity` | varchar(180) | no |  |  | Normalised name, unique per workspace (prevents duplicates from discovery). |
| `description` | text | no | `""` |  |  |
| `summary` | varchar(280) | no | `""` |  |  |
| `audience` | varchar(500) | no | `""` |  |  |
| `benefit` | text | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `status` | varchar(32) | no | `"draft"` |  | e.g. `candidate` (found by discovery), `draft`, `dismissed`. |
| `source` | varchar(32) | no | `"manual"` |  | `manual`, `codebase` (found by discovery) or `sheet`. |
| `evidence` | jsonb | no | `[]` |  | Code and ticket evidence with quotes that discovery checked. |
| `decision` | jsonb | no | `{}` |  | PMM decision and suggested formats. |
| `revision` | integer | no | `1` |  | Bumped on each edit; campaigns record the revision they were made from. |
| `module` | varchar(120) | no | `""` |  |  |
| `priority` | varchar(16) | no | `""` |  |  |
| `hook` | text | no | `""` |  |  |
| `start_date` | varchar(32) | no | `""` |  |  |
| `end_date` | varchar(32) | no | `""` |  |  |
| `sheet_status` | varchar(64) | no | `"Not started"` |  | Status column of the Google Sheet mastersheet. |
| `script` | text | no | `""` |  |  |
| `video` | text | no | `""` |  |  |
| `tag` | varchar(64) | no | `"New"` |  |  |
| `area_id` | integer | yes |  | FK → `workspace_launch_areas.id`, set null | The launch's product area (workspace_launch_areas); NULL once its table text is written = Miscellaneous. |
| `plain_summary` | varchar(240) | no | `""` |  |  |
| `display_title` | varchar(120) | no | `""` |  |  |
| `use_case_label` | varchar(48) | no | `""` |  |  |
| `use_case_detail` | text | no | `""` |  |  |
| `industries` | jsonb | no | `[]` |  |  |
| `table_text_revision` | integer | no | `0` |  |  |
| `table_text_source` | varchar(16) | no | `""` |  |  |
| `table_text_areas` | varchar(16) | no | `""` |  |  |
| `sheet_baseline` | jsonb | no | `{}` |  |  |
| `content_status` | jsonb | no | `{}` |  | Derived: per format, the best campaign state (status, campaign, stale, assets). |
| `stage` | varchar(32) | no | `""` |  | Derived: `needs_attention`, `in_production`, `review`, `needs_evidence`, `not_selected`, `completed`, `in_progress` or `not_started` (empty = not computed yet). |
| `is_actionable` | boolean | no | `true` |  | Derived: shown in the Active tab. |
| `can_start` | boolean | no | `false` |  | Derived: some content type can still be created (Ready tab). |
| `needs_attention` | boolean | no | `false` |  | Derived: a campaign or format failed or needs evidence. |
| `released_at` | timestamp | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, repository_id, identity` (`uq_marketing_feature_identity`)
- Index `ix_marketing_features_ws_area` on `workspace_id, area_id`
- Index `ix_marketing_features_ws_repo` on `workspace_id, repository_id`

[Back to the table list](#tables-at-a-glance)

### `marketing_scans`

Records which merges and commits discovery has already read, so each change is assessed once. Rows are never deleted.

- **Written by:** Feature discovery
- **Read by:** Feature discovery (what is still unread)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | no | `0` |  |  |
| `fingerprint` | varchar(64) | no |  |  | Hash of what was read; prefixes `pmm-release-v2:` (release merges) and `pmm-mainline-v1:` (default-branch commits), plus one baseline row. |
| `branch` | varchar(128) | no | `""` |  |  |
| `source_sha` | varchar(64) | no | `""` |  | Commit that was read. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, repository_id, fingerprint` (`uq_marketing_scan_fingerprint`)

[Back to the table list](#tables-at-a-glance)

### `marketing_scan_failures`

Discovery windows that failed: retried after new windows, and after 3 failed runs kept for an admin's Retry. A row is deleted when its window passes.

- **Written by:** Feature discovery (counts failures), Retry on Marketing → Discovery windows to review
- **Read by:** Feature discovery (retry order), Marketing page review list
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `repository_id` | integer | no | `0` |  |  |
| `fingerprint` | varchar(64) | no |  |  |  |
| `marker` | varchar(64) | no | `""` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `source_sha` | varchar(64) | no | `""` |  |  |
| `attempts` | integer | no | `0` |  |  |
| `last_error` | text | no | `""` |  |  |
| `needs_review` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, repository_id, fingerprint` (`uq_marketing_scan_failure_fingerprint`)
- Index `ix_marketing_scan_failures_ws_review` on `workspace_id, needs_review, updated_at`

[Back to the table list](#tables-at-a-glance)

### `marketing_campaigns`

One campaign produced for a feature: the generated content per format (posts, one-pager, carousel, films), its asset files and the Drive folder.

- **Written by:** Marketing → Create, the campaign worker, Approve & upload, storage cleanup
- **Read by:** Marketing page, Drive upload, storage cleanup
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `run_key` | varchar(200) | yes |  |  | Idempotency key: the same request never creates two campaigns. |
| `feature_id` | integer | no |  | → `marketing_features.id`, indexed |  |
| `feature_revision` | integer | no |  |  |  |
| `feature_snapshot` | jsonb | no | `{}` |  | Copy of the feature at generation time. |
| `status` | varchar(32) | no | `"generating"` |  | `queued` → `planning` → `generating` → `rendering` → `uploading` → `completed`; also `partial`, `failed`, `skipped`, `cancelled`. |
| `content` | jsonb | no | `{}` |  | Generated content per format; films awaiting review are flagged here. |
| `assets` | jsonb | no | `[]` |  | Files produced, with Drive IDs, `uploaded_at` and `local_deleted_at` (mirrored in `stored_files`). |
| `drive_folder_id` | varchar(160) | no | `""` |  | Campaign folder in Google Drive. |
| `error` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, run_key` (`uq_marketing_campaign_run_key`)
- Index `ix_marketing_campaigns_ws_feature` on `workspace_id, feature_id`
- Index `ix_marketing_campaigns_ws_status` on `workspace_id, status`

[Back to the table list](#tables-at-a-glance)

### `avatar_videos`

A HeyGen presenter (talking avatar) video: script, avatar and voice choices, render status and the downloaded result. Separate from campaign films.

- **Written by:** Avatar videos page, HeyGen status polling
- **Read by:** Avatar videos page
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `title` | varchar(180) | no | `""` |  |  |
| `feature_id` | integer | yes |  | → `marketing_features.id`, indexed |  |
| `script` | text | no | `""` |  |  |
| `avatar_id` | varchar(120) | no | `""` |  |  |
| `avatar_name` | varchar(180) | no | `""` |  |  |
| `avatar_type` | varchar(32) | no | `""` |  |  |
| `avatar_preview_url` | text | no | `""` |  |  |
| `voice_id` | varchar(120) | no | `""` |  |  |
| `voice_name` | varchar(180) | no | `""` |  |  |
| `options` | jsonb | no | `{}` |  |  |
| `status` | varchar(32) | no | `"draft"` | indexed | `draft` → `submitted` → `processing` / `rendering` → `completed` or `failed`. |
| `heygen_video_id` | varchar(120) | no | `""` | indexed | HeyGen job ID used to poll the render. |
| `attempt` | integer | no | `0` |  |  |
| `revision` | integer | no | `1` |  |  |
| `result` | jsonb | no | `{}` |  |  |
| `assets` | jsonb | no | `[]` |  |  |
| `error` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `submitted_at` | timestamp | yes |  |  |  |
| `checked_at` | timestamp | yes |  |  |  |
| `completed_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `brand_files`

One row per logo, example page or film reference a workspace uploaded (AC-4640). The files live under `brand/` in the workspace folder.

- **Written by:** Settings → Design system (logos, example pages, film references), seed assets (`seed-workspace`), migration 0038
- **Read by:** One-pager and film design (example pages and film references sent to the AI), logos on every artifact
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `kind` | varchar(32) | no |  |  | `logo-dark`, `logo-light`, `mark`, `wordmark`, `icon` (favicon), `reference-brief` (example page), `reference-film`, `template-cover`, `template-page` (A4 page backgrounds) or `font` (a workspace font file). |
| `name` | varchar(200) | no | `""` |  |  |
| `path` | varchar(500) | no |  |  | Server path (relative to the workspace folder). |
| `size` | integer | no | `0` |  |  |
| `mime` | varchar(80) | no | `""` |  |  |
| `position` | integer | no | `0` |  | Order of example pages and film references (the AI gets them in this order). |
| `uploaded_by_user_id` | integer | yes |  |  |  |
| `uploaded_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_brand_files_ws_kind` on `workspace_id, kind, position`

[Back to the table list](#tables-at-a-glance)

### `design_system_versions`

Every saved version of a workspace's design system (AC-4629); restoring one saves it again as a new version.

- **Written by:** Settings → Content design (save, reset, restore), migration 0050
- **Read by:** Version history in Settings; campaign formats record the version they were made with
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `version` | integer | no |  |  | 1, 2, 3 … per workspace; the profile's `collateral_design.version` is the current one, and outputs record it. |
| `system` | jsonb | no | `{}` |  | The saved design system (`collateral_design.DesignSystem`); empty = a reset to Loop's default. |
| `source` | varchar(32) | no | `"custom"` |  |  |
| `file_name` | varchar(200) | no | `""` |  |  |
| `created_by` | varchar(320) | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, version` (`uq_design_system_version`)

[Back to the table list](#tables-at-a-glance)

### `market_topics`

One row per topic of a workspace's market (AC-4640): plain words that make a Market watch item relevant.

- **Written by:** Settings → Market watch, seed assets (`market-watch.json`), migration 0039
- **Read by:** Market watch relevance score (`news_relevance.load_market`)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `label` | varchar(80) | no | `""` |  |  |
| `core` | boolean | no | `false` |  | A core topic can show an item on its own; others only add to its score. |
| `weight` | integer | no | `20` |  |  |
| `words` | jsonb | no | `[]` |  | Plain words or phrases (plurals and hyphens match; a trailing `*` matches any ending). Never regular expressions. |
| `core_with` | jsonb | no | `[]` |  | Words that make a non-core topic count as core when they are also in the item. |
| `position` | integer | no | `0` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_market_topics_ws_position` on `workspace_id, position`

[Back to the table list](#tables-at-a-glance)

### `workspace_launch_areas`

One product area of the Launches table (AC-4640), in tie-break order. Miscellaneous is added last in code.

- **Written by:** Settings → Product profile → Product areas, the area generator (`launch-text` run), seeds (`LAUNCH_AREAS`), migration 0040
- **Read by:** Launch text (`launch_text.areas`), the Launches table's area filter
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(40) | no | `""` |  |  |
| `covers` | varchar(400) | no | `""` |  | What belongs in the area; the agent sorts launches by it. |
| `position` | integer | no | `0` |  |  |
| `source` | varchar(16) | no | `"person"` |  | `seed`, `generated` (by the agent, from the code) or `person`. |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_launch_areas_ws_position` on `workspace_id, position`

[Back to the table list](#tables-at-a-glance)

### `brand_voices`

One voice of the workspace's Brand voices library (AC-4640 K1), picked from a provider's live list.

- **Written by:** Settings → Brand voices, seed assets (`voices.json`), migration 0041
- **Read by:** Launch films (`brand_voices.film_profile`), casting
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `provider` | varchar(24) | no | `"cartesia"` |  |  |
| `voice_id` | varchar(120) | no | `""` |  |  |
| `name` | varchar(60) | no | `""` |  |  |
| `description` | varchar(300) | no | `""` |  | Gender, age, accent and tone, in plain words; casting reads it. |
| `language` | varchar(16) | no | `"en"` |  |  |
| `speed` | float | no | `1.0` |  |  |
| `emotion` | varchar(24) | no | `""` |  |  |
| `role` | varchar(24) | no | `""` |  | Film role this voice is pinned to: `narrator` (required for films), `example`, `agent`, `customer`, or empty. |
| `position` | integer | no | `0` |  |  |
| `created_by_user_id` | integer | yes |  |  | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_brand_voices_ws_position` on `workspace_id, position`

[Back to the table list](#tables-at-a-glance)

## Sales

Opportunities the sales team works (manual or pulled from HubSpot), their contacts, tasks and logged interactions, and the Sales settings.

### `sales_deals`

A sales opportunity shared by the team: company, use case, stage, owner, milestone and notes; optionally linked to one HubSpot deal (snapshot in `hubspot`).

- **Written by:** Sales → Add opportunity, Pull from HubSpot, deal edits
- **Read by:** Sales pages, task queue
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(300) | no |  |  |  |
| `company` | varchar(300) | no |  |  |  |
| `account_key` | varchar(300) | no | `""` | indexed |  |
| `use_case` | varchar(300) | no | `""` |  |  |
| `stage` | varchar(40) | no | `"Discovery"` |  |  |
| `owner_name` | varchar(200) | no | `""` |  |  |
| `owner_email` | varchar(320) | no | `""` |  |  |
| `milestone` | text | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `paused` | boolean | no | `false` |  |  |
| `archived` | boolean | no | `false` |  |  |
| `hubspot_deal_id` | varchar(40) | yes |  |  |  |
| `hubspot` | jsonb | no | `{}` |  |  |
| `revision` | integer | no | `0` |  |  |
| `nurture_stopped` | boolean | no | `false` |  |  |
| `review_date` | varchar(10) | no | `""` |  |  |
| `next_batch_requested` | boolean | no | `false` |  |  |
| `plan_settings` | jsonb | no | `{}` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `updated_by_user_id` | integer | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, hubspot_deal_id` (`uq_sales_deals_hubspot`)
- Index `ix_sales_deals_ws_state` on `workspace_id, archived, paused, updated_at`

[Back to the table list](#tables-at-a-glance)

### `sales_contacts`

A person on a sales opportunity. Rows with `hubspot_contact_id` follow HubSpot on each pull; others are added by hand.

- **Written by:** Deal page, Pull from HubSpot
- **Read by:** Deal page
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `name` | varchar(200) | no |  |  |  |
| `email` | varchar(320) | no | `""` |  |  |
| `phone` | varchar(40) | no | `""` |  |  |
| `role` | varchar(200) | no | `""` |  |  |
| `linkedin` | varchar(500) | no | `""` |  |  |
| `hubspot_contact_id` | varchar(40) | no | `""` |  |  |
| `department` | varchar(200) | no | `""` |  |  |
| `mobile` | varchar(40) | no | `""` |  |  |
| `whatsapp_consent` | boolean | no | `false` |  |  |
| `edited_fields` | jsonb | no | `[]` |  |  |
| `removed_from_crm` | boolean | no | `false` |  |  |
| `updated_by_user_id` | integer | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_contacts_ws_deal` on `workspace_id, deal_id`

[Back to the table list](#tables-at-a-glance)

### `sales_tasks`

A next step on an opportunity (email, WhatsApp, call or internal) with a due day and owner. Loop never sends it; people mark it done or skipped.

- **Written by:** Deal page
- **Read by:** Sales → Tasks, deal page
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `title` | varchar(300) | no |  |  |  |
| `channel` | varchar(20) | no | `"internal"` |  |  |
| `due_date` | varchar(10) | no | `""` |  |  |
| `owner_name` | varchar(200) | no | `""` |  |  |
| `status` | varchar(20) | no | `"open"` |  |  |
| `body` | text | no | `""` |  |  |
| `note` | text | no | `""` |  |  |
| `completed_at` | timestamp | yes |  |  |  |
| `plan_id` | integer | yes |  | FK → `sales_plans.id`, set null |  |
| `origin` | varchar(10) | no | `"person"` |  |  |
| `kind` | varchar(10) | no | `"internal"` |  |  |
| `sender_role` | varchar(20) | no | `""` |  |  |
| `owner_email` | varchar(320) | no | `""` |  |  |
| `recipient_name` | varchar(200) | no | `""` |  |  |
| `recipient_email` | varchar(320) | no | `""` |  |  |
| `recipient_phone` | varchar(40) | no | `""` |  |  |
| `subject` | varchar(300) | no | `""` |  |  |
| `cta` | text | no | `""` |  |  |
| `purpose` | varchar(30) | no | `""` |  |  |
| `topic_type` | varchar(30) | no | `""` |  |  |
| `content_approach` | varchar(10) | no | `""` |  |  |
| `day` | integer | no | `0` |  |  |
| `trigger` | varchar(12) | no | `"planned"` |  |  |
| `reason` | text | no | `""` |  |  |
| `conditions` | text | no | `""` |  |  |
| `do_not_send` | text | no | `""` |  |  |
| `dependencies` | text | no | `""` |  |  |
| `branches` | text | no | `""` |  |  |
| `recipient_confirmed` | boolean | no | `false` |  |  |
| `conditions_confirmed` | boolean | no | `false` |  |  |
| `dependencies_confirmed` | boolean | no | `false` |  |  |
| `evidence` | jsonb | no | `[]` |  |  |
| `attachments` | jsonb | no | `[]` |  |  |
| `coordination` | jsonb | no | `[]` |  |  |
| `approval` | jsonb | no | `{}` |  |  |
| `hold_reason` | varchar(300) | no | `""` |  |  |
| `reported_text` | text | no | `""` |  |  |
| `reported_at` | timestamp | yes |  |  |  |
| `batch_review` | boolean | no | `false` |  |  |
| `ends_sequence` | boolean | no | `false` |  |  |
| `version` | integer | no | `1` |  |  |
| `history` | jsonb | no | `[]` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_tasks_ws_status_due` on `workspace_id, status, due_date`

[Back to the table list](#tables-at-a-glance)

### `sales_interactions`

A logged conversation or update (note, call, meeting, email, reply) with when it happened.

- **Written by:** Deal page → Log interaction
- **Read by:** Deal page activity
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `kind` | varchar(20) | no | `"note"` |  |  |
| `occurred_at` | timestamp | no | now (UTC) |  |  |
| `text` | text | no | `""` |  |  |
| `external_id` | varchar(120) | no | `""` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_interactions_ws_deal` on `workspace_id, deal_id, occurred_at`
- Index `ix_sales_interactions_ws_external` on `workspace_id, external_id`

[Back to the table list](#tables-at-a-glance)

### `sales_config`

Settings → Sales: the HubSpot pipeline and stages that Pull from HubSpot reads, plus the pipeline list last loaded from HubSpot.

- **Written by:** Settings → Sales
- **Read by:** Pull from HubSpot
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `pipeline_id` | varchar(80) | no | `""` |  |  |
| `pipeline_label` | varchar(200) | no | `""` |  |  |
| `stage_ids` | jsonb | no | `[]` |  |  |
| `stage_options` | jsonb | no | `[]` |  |  |
| `pipeline_options` | jsonb | no | `[]` |  |  |
| `portal_id` | varchar(40) | no | `""` |  |  |
| `auto_import` | boolean | no | `true` |  |  |
| `outreach` | jsonb | no | `{}` |  |  |
| `global_pause` | boolean | no | `false` |  |  |
| `reminders` | jsonb | no | `{}` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `sales_sources`

One piece of customer evidence for one deal (meeting, transcript, email, CRM activity, upload, note) with its original text, participants and where it was found. `accepted` = evidence; `pending` = a possible match waiting for a person; `rejected`/`retired` are kept as history. One row per deal an item was offered to.

- **Written by:** Daily Fireflies/Calendar syncs, Refresh sources (`sales_recovery`), uploads, logged notes, Confirm/Reject
- **Read by:** Deal page → Sources, Sales → Review, the deal timeline
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `provider` | varchar(20) | no |  |  |  |
| `external_id` | varchar(160) | no |  |  |  |
| `kind` | varchar(20) | no |  |  |  |
| `title` | varchar(300) | no | `""` |  |  |
| `occurred_at` | timestamp | yes |  |  |  |
| `ends_at` | timestamp | yes |  |  |  |
| `participants` | jsonb | no | `[]` |  |  |
| `direction` | varchar(10) | no | `"unknown"` |  |  |
| `text` | text | no | `""` |  |  |
| `text_hash` | varchar(64) | no | `""` |  |  |
| `status` | varchar(10) | no | `"pending"` |  |  |
| `match_reason` | varchar(40) | no | `""` |  |  |
| `match_detail` | varchar(300) | no | `""` |  |  |
| `status_reason` | varchar(300) | no | `""` |  |  |
| `decided_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `decided_at` | timestamp | yes |  |  |  |
| `found_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `url` | varchar(500) | no | `""` |  |  |
| `meta` | jsonb | no | `{}` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, external_id` (`uq_sales_sources_deal_external`)
- Index `ix_sales_sources_ws_deal_status` on `workspace_id, deal_id, status, occurred_at`
- Index `ix_sales_sources_ws_external` on `workspace_id, external_id`
- Index `ix_sales_sources_ws_status` on `workspace_id, status, updated_at`

[Back to the table list](#tables-at-a-glance)

### `sales_recovery`

The last search of one provider (calendar, fireflies, gmail, hubspot) for one deal: queries, window, accounts, counts, coverage warnings, error and the next allowed time.

- **Written by:** Refresh sources run (`sales-recover:d<id>`)
- **Read by:** Deal page → Sources provider cards
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `provider` | varchar(20) | no |  |  |  |
| `status` | varchar(10) | no | `"done"` |  |  |
| `searched` | jsonb | no | `{}` |  |  |
| `coverage` | jsonb | no | `{}` |  |  |
| `error` | text | no | `""` |  |  |
| `run_id` | integer | yes |  |  |  |
| `next_check_at` | timestamp | yes |  |  |  |
| `finished_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, provider` (`uq_sales_recovery_deal_provider`)
- Index `ix_sales_recovery_waiting` on `status, next_check_at`

[Back to the table list](#tables-at-a-glance)

### `sales_meeting_checks`

Calendar → Fireflies: whether a past meeting of a deal has a recording, with a cooldown (6 h for recent meetings, 24 h for older ones) so it is not asked again too soon.

- **Written by:** Refresh sources (Fireflies step)
- **Read by:** Refresh sources
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `meeting_key` | varchar(200) | no |  |  |  |
| `fingerprint` | varchar(64) | no | `""` |  |  |
| `status` | varchar(12) | no | `"not_found"` |  |  |
| `transcript_id` | varchar(80) | no | `""` |  |  |
| `checked_at` | timestamp | no | now (UTC) |  |  |
| `next_check_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, meeting_key` (`uq_sales_meeting_checks_key`)

[Back to the table list](#tables-at-a-glance)

### `sales_uploads`

A file a person added as evidence, its stored original, and how its text was read (text, docx, pdf, vision, speech) or why it failed.

- **Written by:** Deal page → Add evidence, the `sales-extract:up<id>` run
- **Read by:** Deal page → Sources
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `filename` | varchar(255) | no |  |  |  |
| `file_type` | varchar(10) | no |  |  |  |
| `size` | bigint | no | `0` |  |  |
| `sha256` | varchar(64) | no | `""` |  |  |
| `path` | varchar(500) | no | `""` |  |  |
| `status` | varchar(12) | no | `"queued"` |  |  |
| `method` | varchar(20) | no | `""` |  |  |
| `error` | text | no | `""` |  |  |
| `note` | text | no | `""` |  |  |
| `occurred_at` | timestamp | yes |  |  |  |
| `source_id` | integer | yes |  | FK → `sales_sources.id`, set null |  |
| `attempts` | integer | no | `0` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_uploads_ws_deal` on `workspace_id, deal_id, created_at`

[Back to the table list](#tables-at-a-glance)

### `sales_deleted_deals`

A HubSpot deal deleted in Loop: the daily sync does not import it again; pulling it by hand removes the marker.

- **Written by:** Delete opportunity, Pull from HubSpot
- **Read by:** Daily Sales sync
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `hubspot_deal_id` | varchar(40) | no |  |  |  |
| `name` | varchar(300) | no | `""` |  |  |
| `deleted_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `deleted_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, hubspot_deal_id` (`uq_sales_deleted_deals_hubspot`)

[Back to the table list](#tables-at-a-glance)

### `sales_provider_usage`

Requests each member's Fireflies key made per UTC day and when Fireflies asked to wait (the plan's budget).

- **Written by:** Fireflies requests (`sales_limits.take`/`blocked`)
- **Read by:** Fireflies requests, deal page budget note
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | no |  | FK → `users.id`, cascade |  |
| `provider` | varchar(20) | no |  |  |  |
| `day` | varchar(10) | no |  |  |  |
| `requests` | integer | no | `0` |  |  |
| `blocked_until` | timestamp | yes |  |  |  |
| `strikes` | integer | no | `0` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, user_id, provider, day` (`uq_sales_provider_usage_day`)

[Back to the table list](#tables-at-a-glance)

### `sales_assessments`

One version of a deal's understanding (decision, milestone, thesis, commercials, risks, unknowns) written from the accepted evidence (`evidence_hash`, `source_ids`). draft → accepted by a person; stale when the evidence or people changed; superseded by a newer version.

- **Written by:** Prepare deal (`sales-prepare:d<id>`), Accept, evidence and people changes (stale)
- **Read by:** Deal page → Deal understanding
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `version` | integer | no | `1` |  |  |
| `status` | varchar(12) | no | `"draft"` |  |  |
| `stale_reason` | varchar(300) | no | `""` |  |  |
| `evidence_hash` | varchar(64) | no | `""` |  |  |
| `source_ids` | jsonb | no | `[]` |  |  |
| `relationship_state` | text | no | `""` |  |  |
| `decision` | text | no | `""` |  |  |
| `milestone` | text | no | `""` |  |  |
| `thesis` | text | no | `""` |  |  |
| `commercials` | jsonb | no | `{}` |  |  |
| `risks` | jsonb | no | `[]` |  |  |
| `unknowns` | jsonb | no | `[]` |  |  |
| `model` | varchar(120) | no | `""` |  |  |
| `run_id` | integer | yes |  |  |  |
| `coverage` | jsonb | no | `{}` |  |  |
| `accepted_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `accepted_at` | timestamp | yes |  |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, version` (`uq_sales_assessments_version`)
- Index `ix_sales_assessments_ws_deal` on `workspace_id, deal_id, version`

[Back to the table list](#tables-at-a-glance)

### `sales_people`

Someone on a deal (customer, partner, own team, unknown) with buying role, identity and the evidence they appear in. Fields a person edited (`edited_fields`) are never overwritten by a later understanding.

- **Written by:** Prepare deal, Edit/Add person
- **Read by:** Deal page → Deal understanding
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `person_key` | varchar(320) | no |  |  |  |
| `name` | varchar(200) | no | `""` |  |  |
| `email` | varchar(320) | no | `""` |  |  |
| `phone` | varchar(40) | no | `""` |  |  |
| `linkedin` | varchar(500) | no | `""` |  |  |
| `affiliation` | varchar(12) | no | `"unknown"` |  |  |
| `role` | varchar(200) | no | `""` |  |  |
| `buying_role` | varchar(20) | no | `"unknown"` |  |  |
| `identity` | varchar(16) | no | `"unconfirmed"` |  |  |
| `priorities` | text | no | `""` |  |  |
| `concerns` | text | no | `""` |  |  |
| `restrictions` | text | no | `""` |  |  |
| `relationship_owner` | varchar(200) | no | `""` |  |  |
| `evidence` | jsonb | no | `[]` |  |  |
| `contact_id` | integer | yes |  | FK → `sales_contacts.id`, set null |  |
| `origin` | varchar(10) | no | `"ai"` |  |  |
| `whatsapp_consent` | boolean | no | `false` |  |  |
| `edited_fields` | jsonb | no | `[]` |  |  |
| `current` | boolean | no | `true` |  |  |
| `assessment_id` | integer | yes |  | FK → `sales_assessments.id`, set null |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, person_key` (`uq_sales_people_key`)
- Index `ix_sales_people_ws_deal` on `workspace_id, deal_id`

[Back to the table list](#tables-at-a-glance)

### `sales_beliefs`

Where one person (or the account) stands on one of the eight belief dimensions in one assessment, with cited quotes.

- **Written by:** Prepare deal
- **Read by:** Deal page → Beliefs
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `assessment_id` | integer | no |  | FK → `sales_assessments.id`, cascade, indexed |  |
| `person_id` | integer | yes |  | FK → `sales_people.id`, set null |  |
| `dimension` | varchar(20) | no |  |  |  |
| `state` | varchar(16) | no | `"unknown"` |  |  |
| `confidence` | varchar(8) | no | `"unknown"` |  |  |
| `missing` | text | no | `""` |  |  |
| `contradiction` | text | no | `""` |  |  |
| `intervention` | text | no | `""` |  |  |
| `evidence` | jsonb | no | `[]` |  |  |
| `set_by` | varchar(320) | no | `""` |  |  |
| `reason` | text | no | `""` |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_beliefs_ws_assessment` on `workspace_id, assessment_id`

[Back to the table list](#tables-at-a-glance)

### `sales_facts`

A fact or timeline event of one assessment with its source and the exact words it rests on.

- **Written by:** Prepare deal
- **Read by:** Deal page → Facts, Timeline
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `assessment_id` | integer | no |  | FK → `sales_assessments.id`, cascade, indexed |  |
| `kind` | varchar(10) | no | `"fact"` |  |  |
| `category` | varchar(16) | no | `"explicit"` |  |  |
| `text` | text | no | `""` |  |  |
| `day` | varchar(10) | no | `""` |  |  |
| `source_id` | integer | yes |  | FK → `sales_sources.id`, set null |  |
| `quote` | text | no | `""` |  |  |
| `position` | integer | no | `0` |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_facts_ws_assessment` on `workspace_id, assessment_id, kind`

[Back to the table list](#tables-at-a-glance)

### `sales_digests`

The verbatim passages chosen from one long source, cached by its text hash (long evidence is read once).

- **Written by:** Prepare deal (history step)
- **Read by:** Prepare deal
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `source_id` | integer | no |  | FK → `sales_sources.id`, cascade, indexed |  |
| `text_hash` | varchar(64) | no |  |  |  |
| `passages` | jsonb | no | `[]` |  |  |
| `model` | varchar(120) | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, source_id, text_hash` (`uq_sales_digests_source`)

[Back to the table list](#tables-at-a-glance)

### `sales_issues`

A recurring preparation problem of one deal and step (EX ticket) with its count and last attempts; resolved when the step succeeds.

- **Written by:** Prepare deal
- **Read by:** Deal page, GET /api/sales/issues
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | yes |  | FK → `sales_deals.id`, cascade, indexed |  |
| `step` | varchar(20) | no |  |  |  |
| `fingerprint` | varchar(64) | no |  |  |  |
| `ticket` | varchar(16) | no |  |  |  |
| `message` | text | no | `""` |  |  |
| `category` | varchar(10) | no | `"platform"` |  |  |
| `retryable` | boolean | no | `false` |  |  |
| `state` | varchar(10) | no | `"open"` |  |  |
| `occurrences` | integer | no | `1` |  |  |
| `attempts` | jsonb | no | `[]` |  |  |
| `first_seen` | timestamp | no | now (UTC) |  |  |
| `last_seen` | timestamp | no | now (UTC) |  |  |
| `resolved_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, fingerprint` (`uq_sales_issues_fingerprint`)
- Index `ix_sales_issues_ws_state` on `workspace_id, state, last_seen`

[Back to the table list](#tables-at-a-glance)

### `sales_plans`

One outreach batch of a deal (window, budget, batch size, the understanding it was made from, the model's decision brief, steps the rules left out). active until the next batch or a re-plan.

- **Written by:** Prepare deal (plan step), Plan again, Continue
- **Read by:** Deal page → Outreach plan
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `version` | integer | no | `1` |  |  |
| `batch_number` | integer | no | `1` |  |  |
| `status` | varchar(12) | no | `"active"` |  |  |
| `start_date` | varchar(10) | no | `""` |  |  |
| `end_date` | varchar(10) | no | `""` |  |  |
| `horizon_days` | integer | no | `120` |  |  |
| `max_touches` | integer | no | `24` |  |  |
| `batch_size` | integer | no | `5` |  |  |
| `assessment_id` | integer | yes |  | FK → `sales_assessments.id`, set null |  |
| `decision_brief` | jsonb | no | `{}` |  |  |
| `reason` | text | no | `""` |  |  |
| `omitted` | jsonb | no | `[]` |  |  |
| `settings` | jsonb | no | `{}` |  |  |
| `model` | varchar(120) | no | `""` |  |  |
| `run_id` | integer | yes |  |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, deal_id, version` (`uq_sales_plans_version`)
- Index `ix_sales_plans_ws_deal_status` on `workspace_id, deal_id, status`

[Back to the table list](#tables-at-a-glance)

### `sales_outcomes`

What really happened on a deal, reported by a person (reply, conversation, no response, sent, done, skipped, defer, opt-out, rejected), with its effects applied in code.

- **Written by:** Log outcome, step actions, Continue
- **Read by:** Deal page → Outreach plan, planning
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `task_id` | integer | yes |  | FK → `sales_tasks.id`, set null |  |
| `type` | varchar(14) | no |  |  |  |
| `note` | text | no | `""` |  |  |
| `occurred_at` | timestamp | no | now (UTC) |  |  |
| `review_date` | varchar(10) | no | `""` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_outcomes_ws_deal` on `workspace_id, deal_id, occurred_at`

[Back to the table list](#tables-at-a-glance)

### `sales_suppressions`

A company key, email or phone that must not be contacted; every step to it fails its check. Opt-outs add their company.

- **Written by:** Settings → Sales → Do not contact, opt-out outcomes
- **Read by:** Step readiness
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `value` | varchar(320) | no |  |  |  |
| `kind` | varchar(8) | no |  |  |  |
| `reason` | varchar(300) | no | `""` |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, value` (`uq_sales_suppressions_value`)

[Back to the table list](#tables-at-a-glance)

### `sales_attention_reviews`

A Needs attention item someone marked "Reviewed today" (hidden for that day while the situation is unchanged).

- **Written by:** Tasks → Needs attention
- **Read by:** Tasks → Needs attention
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `key` | varchar(64) | no |  |  |  |
| `day` | varchar(10) | no |  |  |  |
| `user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, key, day` (`uq_sales_attention_reviews_key_day`)

[Back to the table list](#tables-at-a-glance)

### `sales_knowledge_roots`

A Google Drive folder or file the workspace's product knowledge is read from (read only, the workspace's service account).

- **Written by:** Settings → Sales → Product knowledge
- **Read by:** Product knowledge refresh
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `drive_id` | varchar(200) | no |  |  |  |
| `name` | varchar(300) | no | `""` |  |  |
| `category` | varchar(20) | no | `"other"` |  |  |
| `status` | varchar(12) | no | `"new"` |  |  |
| `error` | text | no | `""` |  |  |
| `last_crawl_at` | timestamp | yes |  |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, drive_id` (`uq_sales_knowledge_roots_drive`)

[Back to the table list](#tables-at-a-glance)

### `sales_knowledge_files`

A Drive file under a knowledge root: its version, whether its text is indexed, or why not (unsupported, too large, failed, removed).

- **Written by:** Product knowledge refresh (`sales-knowledge`)
- **Read by:** Settings → Sales → Product knowledge
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `root_id` | integer | no |  | FK → `sales_knowledge_roots.id`, cascade, indexed |  |
| `drive_id` | varchar(200) | no |  |  |  |
| `name` | varchar(500) | no | `""` |  |  |
| `folder_path` | varchar(1000) | no | `""` |  |  |
| `mime_type` | varchar(120) | no | `""` |  |  |
| `url` | varchar(500) | no | `""` |  |  |
| `size` | bigint | no | `0` |  |  |
| `modified_at` | timestamp | yes |  |  |  |
| `version` | varchar(120) | no | `""` |  |  |
| `indexed_version` | varchar(120) | no | `""` |  |  |
| `category` | varchar(20) | no | `"other"` |  |  |
| `status` | varchar(12) | no | `"pending"` |  |  |
| `error` | text | no | `""` |  |  |
| `attempts` | integer | no | `0` |  |  |
| `chunks` | integer | no | `0` |  |  |
| `seen_crawl` | varchar(40) | no | `""` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, drive_id` (`uq_sales_knowledge_files_drive`)
- Index `ix_sales_knowledge_files_ws_status` on `workspace_id, status`

[Back to the table list](#tables-at-a-glance)

### `sales_knowledge_chunks`

A passage of an indexed file (≤4,000 characters, overlapping) with its place (page, tab and rows). Postgres adds a full-text column (`body_tsv`, GIN).

- **Written by:** Product knowledge refresh
- **Read by:** Outreach planning (product_knowledge)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `file_id` | integer | no |  | FK → `sales_knowledge_files.id`, cascade, indexed |  |
| `ordinal` | integer | no | `0` |  |  |
| `locator` | varchar(200) | no | `""` |  |  |
| `body` | text | no | `""` |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_knowledge_chunks_ws_file` on `workspace_id, file_id, ordinal`

[Back to the table list](#tables-at-a-glance)

### `sales_folders`

A content library folder: Shared sales content, one per deal, or custom (nested).

- **Written by:** Sales → Content library
- **Read by:** Sales → Content library
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `parent_id` | integer | yes |  | FK → `sales_folders.id`, cascade |  |
| `name` | varchar(200) | no |  |  |  |
| `kind` | varchar(10) | no | `"custom"` |  |  |
| `deal_id` | integer | yes |  | FK → `sales_deals.id`, set null, indexed |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_folders_ws_parent` on `workspace_id, parent_id`
- Unique index `uq_sales_folders_deal` on `workspace_id, deal_id` where `kind = 'deal' AND deal_id IS NOT NULL`
- Unique index `uq_sales_folders_shared` on `workspace_id` where `kind = 'shared'`

[Back to the table list](#tables-at-a-glance)

### `sales_assets`

A file in the content library (uploaded or generated collateral) with its sharing state. Only approved + external + in-date files may be attached to a customer step.

- **Written by:** Content library, outreach planning (collateral)
- **Read by:** Content library, step attachments and readiness
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `folder_id` | integer | no |  | FK → `sales_folders.id`, restrict, indexed |  |
| `deal_id` | integer | yes |  | FK → `sales_deals.id`, set null |  |
| `title` | varchar(300) | no |  |  |  |
| `description` | text | no | `""` |  |  |
| `filename` | varchar(255) | no |  |  |  |
| `file_type` | varchar(10) | no |  |  |  |
| `size` | bigint | no | `0` |  |  |
| `sha256` | varchar(64) | no | `""` |  |  |
| `path` | varchar(500) | no | `""` |  |  |
| `source` | varchar(10) | no | `"upload"` |  |  |
| `origin_ref` | varchar(120) | yes |  |  |  |
| `status` | varchar(10) | no | `"draft"` |  |  |
| `sharing` | varchar(10) | no | `"internal"` |  |  |
| `review_date` | varchar(10) | no | `""` |  |  |
| `version` | integer | no | `1` |  |  |
| `approved_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `approved_at` | timestamp | yes |  |  |  |
| `created_by_user_id` | integer | yes |  | FK → `users.id`, set null | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, origin_ref` (`uq_sales_assets_origin`)
- Index `ix_sales_assets_ws_folder` on `workspace_id, folder_id, updated_at`

[Back to the table list](#tables-at-a-glance)

### `sales_checks`

One interaction check of a deal: what changed in its sources (customer, our own activity, uncertain) and the result (unchanged, activity_only, incomplete, updated, kept, failed).

- **Written by:** Check for news, the Sales interaction checks pipeline
- **Read by:** Deal page → Deal understanding
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `run_id` | integer | yes |  |  |  |
| `trigger` | varchar(10) | no | `"manual"` |  |  |
| `state` | varchar(14) | no | `"unchanged"` |  |  |
| `changes` | jsonb | no | `{}` |  |  |
| `summary` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_checks_ws_deal` on `workspace_id, deal_id, created_at`

[Back to the table list](#tables-at-a-glance)

### `sales_improve_items`

An objection or knowledge gap from one assessment with verbatim proof of the customer's need and of the answer that fell short; shown on Improve while both scores are at least 80 and the assessment is current.

- **Written by:** Prepare deal (understand step)
- **Read by:** Sales → Improve, learning notes
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `deal_id` | integer | no |  | FK → `sales_deals.id`, cascade, indexed |  |
| `assessment_id` | integer | no |  | FK → `sales_assessments.id`, cascade, indexed |  |
| `position` | integer | no | `0` |  |  |
| `kind` | varchar(14) | no | `"knowledge_gap"` |  |  |
| `topic` | varchar(200) | no | `""` |  |  |
| `customer_concern` | text | no | `""` |  |  |
| `response_observed` | text | no | `""` |  |  |
| `better_approach` | text | no | `""` |  |  |
| `missing_material` | text | no | `""` |  |  |
| `suggested_owner` | varchar(200) | no | `""` |  |  |
| `confidence` | integer | no | `0` |  |  |
| `usefulness` | integer | no | `0` |  |  |
| `need_proof` | jsonb | no | `{}` |  |  |
| `answer_proof` | jsonb | no | `{}` |  |  |
| `learning_title` | varchar(200) | no | `""` |  |  |
| `asset_id` | integer | yes |  | FK → `sales_assets.id`, set null |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_sales_improve_items_ws_assessment` on `workspace_id, assessment_id`

[Back to the table list](#tables-at-a-glance)

### `sales_reminders`

One team reminder for one person on one day (one per day across email and WhatsApp), reserved before sending: pending, accepted, failed or unknown (resolved by a person).

- **Written by:** Settings → Sales → Team reminders, the Sales team reminders pipeline
- **Read by:** Settings → Sales → Team reminders
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `recipient_key` | varchar(64) | no |  |  |  |
| `recipient_name` | varchar(200) | no | `""` |  |  |
| `day` | varchar(10) | no |  |  |  |
| `channel` | varchar(10) | no |  |  |  |
| `status` | varchar(10) | no | `"pending"` |  |  |
| `provider_ref` | varchar(200) | no | `""` |  |  |
| `fingerprint` | varchar(64) | no | `""` |  |  |
| `work_signature` | varchar(64) | no | `""` |  |  |
| `items` | integer | no | `0` |  |  |
| `summary` | text | no | `""` |  |  |
| `error` | text | no | `""` |  |  |
| `trigger` | varchar(10) | no | `"manual"` |  |  |
| `resolved_note` | text | no | `""` |  |  |
| `resolved_by_user_id` | integer | yes |  | FK → `users.id`, set null |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, recipient_key, day` (`uq_sales_reminders_day`)
- Index `ix_sales_reminders_ws_recipient` on `workspace_id, recipient_key, created_at`

[Back to the table list](#tables-at-a-glance)

## Market watch

Competitors, what they ship and charge, industry and compliance sources, and the feature parity grid.

### `competitors`

A competitor the workspace tracks, with the pages to watch (changelog, blog, pricing, G2). Added by the team in Market watch, or once by a seed.

- **Written by:** Competitor pack seed, Market watch page
- **Read by:** Market watch refresh
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `slug` | varchar(64) | no |  | indexed | Stable ID, unique per workspace. |
| `name` | varchar(128) | no | `""` |  |  |
| `aliases` | jsonb | no | `[]` |  |  |
| `website` | varchar(512) | no | `""` |  |  |
| `changelog_url` | varchar(512) | no | `""` |  |  |
| `blog_url` | varchar(512) | no | `""` |  |  |
| `pricing_url` | varchar(512) | no | `""` |  |  |
| `g2_url` | varchar(512) | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `active` | boolean | no | `true` |  |  |
| `last_fetched_at` | timestamp | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, slug` (`uq_competitor_slug`)

[Back to the table list](#tables-at-a-glance)

### `competitor_signals`

Something a competitor published (changelog entry, blog post, pricing change, news), summarised and tagged. Unique per competitor and content hash; unstarred signals are kept 365 days.

- **Written by:** Market watch refresh
- **Read by:** Market watch page, parity grid, ticket suggestions
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `competitor_id` | integer | no | `0` | → `competitors.id`, indexed |  |
| `competitor_name` | varchar(128) | no | `""` |  |  |
| `source` | varchar(64) | no | `""` |  | `changelog`, `blog`, `pricing`, `g2`, `news` or `manual`. |
| `title` | varchar(512) | no | `""` |  |  |
| `summary` | text | no | `""` |  |  |
| `url` | varchar(512) | no | `""` |  |  |
| `tag` | varchar(64) | no | `""` |  | `feature_parity`, `pricing`, `positioning` or `shipping`. |
| `ask_eng` | text | no | `""` |  | Suggested question for engineering. |
| `content_hash` | varchar(64) | no | `""` | indexed | Deduplicates the same item across refreshes (unique per competitor when set). |
| `seen_at` | timestamp | no | now (UTC) | indexed |  |
| `raw_excerpt` | text | no | `""` |  |  |
| `starred` | boolean | no | `false` | indexed |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_competitor_signals_ws_seen` on `workspace_id, seen_at`
- Unique index `uq_competitor_signal_hash` on `workspace_id, competitor_id, content_hash` where `content_hash <> ''`

[Back to the table list](#tables-at-a-glance)

### `pricing_snapshots`

A fetched copy of a competitor's pricing page, flagged when it changed since the last fetch. Unchanged snapshots go after 90 days (each competitor's latest stays).

- **Written by:** Market watch refresh
- **Read by:** Market watch (pricing changes)
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `competitor_id` | integer | no |  | → `competitors.id`, indexed |  |
| `competitor_name` | varchar(128) | no | `""` |  |  |
| `url` | varchar(512) | no | `""` |  |  |
| `content_hash` | varchar(64) | no | `""` |  |  |
| `excerpt` | text | no | `""` |  |  |
| `changed` | boolean | no | `false` |  |  |
| `change_note` | text | no | `""` |  |  |
| `fetched_at` | timestamp | no | now (UTC) | indexed |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_pricing_snapshots_ws_fetched` on `workspace_id, fetched_at`

[Back to the table list](#tables-at-a-glance)

### `market_watches`

An industry, compliance or integration source to monitor (regulator pages, partner changelogs, news).

- **Written by:** Competitor pack seed, Market watch page
- **Read by:** Market watch refresh
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `category` | varchar(32) | no |  | indexed | `industry`, `compliance` or `integration`. |
| `name` | varchar(128) | no | `""` |  |  |
| `url` | varchar(512) | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `active` | boolean | no | `true` |  |  |
| `last_fetched_at` | timestamp | yes |  |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `market_signals`

An item found on a market watch source, with whether it affects the roadmap. Unique by content hash; unstarred signals are kept 365 days.

- **Written by:** Market watch refresh
- **Read by:** Market watch page
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `watch_id` | integer | no | `0` | → `market_watches.id`, indexed |  |
| `category` | varchar(32) | no |  | indexed |  |
| `source_name` | varchar(128) | no | `""` |  |  |
| `title` | varchar(512) | no | `""` |  |  |
| `summary` | text | no | `""` |  |  |
| `url` | varchar(512) | no | `""` |  |  |
| `affects_roadmap` | varchar(16) | no | `"watch"` |  | `yes`, `no` or `watch`. |
| `content_hash` | varchar(64) | no | `""` | indexed | Deduplicates the same item (unique per workspace when set). |
| `seen_at` | timestamp | no | now (UTC) | indexed |  |
| `raw_excerpt` | text | no | `""` |  |  |
| `starred` | boolean | no | `false` | indexed |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_market_signals_ws_seen` on `workspace_id, seen_at`
- Unique index `uq_market_signal_hash` on `workspace_id, content_hash` where `content_hash <> ''`

[Back to the table list](#tables-at-a-glance)

### `parity_capabilities`

One row of the feature parity grid: a capability and how well each competitor covers it.

- **Written by:** Seed and manual entries on the Market watch page
- **Read by:** Parity grid
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `name` | varchar(256) | no |  |  |  |
| `source` | varchar(64) | no | `"seed"` |  | `seed`, `roadmap` or `manual`. |
| `epic_key` | varchar(32) | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `coverage` | jsonb | no | `{}` |  | `{competitor_slug: "strong" \| "partial" \| "gap" \| "unknown"}`. |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, name` (`uq_parity_name`)

[Back to the table list](#tables-at-a-glance)

## Documents and planning

PRDs, notes, the document library and quarterly roadmaps.

### `prds`

A product requirements document (Markdown), optionally generated from tickets and code. Private to the member who created it.

- **Written by:** PRD page (generate, edit)
- **Read by:** PRD page, LMS snapshots
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `title` | varchar(256) | no | `""` |  |  |
| `problem` | text | no | `""` |  |  |
| `service` | varchar(128) | no | `""` |  |  |
| `issue_key` | varchar(32) | no | `""` |  |  |
| `issue_keys` | jsonb | no | `[]` |  | Jira tickets the PRD covers. |
| `markdown` | text | no | `""` |  |  |
| `sources` | jsonb | no | `[]` |  | Tickets, code and documents used to draft it. |
| `snapshot_id` | integer | no | `0` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `commit_sha` | varchar(64) | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `daily_notes`

Notes: daily notes, meeting notes, decisions and learnings, stored as text and editor blocks, with stored flags for the action/decision/learning filters.

- **Written by:** Notes page
- **Read by:** Notes page, search, Copilot context
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `day` | varchar(10) | no |  | indexed | `YYYY-MM-DD`. |
| `title` | varchar(256) | no | `""` |  |  |
| `body` | text | no | `""` |  |  |
| `learning` | text | no | `""` |  |  |
| `kind` | varchar(32) | no | `"daily"` | indexed | e.g. `daily`, `prd`, `actionable`. |
| `blocks` | jsonb | no | `[]` |  | Editor blocks (rich content). |
| `tags` | jsonb | no | `[]` |  |  |
| `has_actionable` | boolean | yes |  |  | Stored filter flag (empty = not computed yet). |
| `has_decision` | boolean | yes |  |  | Stored filter flag (empty = not computed yet). |
| `has_learning` | boolean | yes |  |  | Stored filter flag (empty = not computed yet). |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `library_documents`

A document in the library (LMS): uploaded files and saved PRD PDFs, with extracted text for search.

- **Written by:** Library upload, PRD → Save to LMS
- **Read by:** Library page, search
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `title` | varchar(256) | no | `""` |  |  |
| `filename` | varchar(256) | no | `""` |  |  |
| `file_id` | varchar(64) | no |  |  | Stored file name in the workspace's library folder. |
| `media_type` | varchar(128) | no | `""` |  |  |
| `size` | integer | no | `0` |  |  |
| `text` | text | no | `""` |  | Extracted text, used for search. |
| `pages` | jsonb | no | `[]` |  |  |
| `tags` | jsonb | no | `[]` |  |  |
| `status` | varchar(32) | no | `"to_read"` |  | Reading status: `to_read`, `reading` or `done`. |
| `extraction_note` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `workspace_id, file_id` (`uq_library_file`)

[Back to the table list](#tables-at-a-glance)

### `roadmaps`

A member's own quarterly roadmap: months and the epics planned in each, from their Jira.

- **Written by:** Roadmap page (generate, edit)
- **Read by:** Roadmap page
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `year` | integer | no | `0` |  |  |
| `quarter` | integer | no | `0` |  |  |
| `label` | varchar(32) | no | `""` |  |  |
| `months` | jsonb | no | `[]` |  |  |
| `month_labels` | jsonb | no | `[]` |  |  |
| `epics` | jsonb | no | `[]` |  | Epics with their months and status. |
| `notes` | text | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `owner_user_id` | integer | no | current user | indexed | The member this personal row belongs to (users.id); only they can read or change it. |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

## Prototypes

Interactive prototypes: their files and the chat that edits them.

### `prototypes`

An interactive prototype built in the studio.

- **Written by:** Prototype studio
- **Read by:** Prototype studio, preview
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `title` | varchar(180) | no | `"Untitled prototype"` |  |  |
| `status` | varchar(32) | no | `"draft"` |  | `draft` → `generating` → `ready`, or `error`. |
| `error` | text | no | `""` |  |  |
| `llm_used` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `prototype_files`

A source file of a prototype (React/Vite). The preview is built from these files. Deleted with its prototype.

- **Written by:** Prototype studio (AI edits and manual edits)
- **Read by:** Preview build, studio code pane
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `prototype_id` | integer | no |  | FK → `prototypes.id`, cascade, indexed |  |
| `path` | varchar(256) | no |  |  | File path inside the prototype, e.g. `src/App.tsx`. |
| `content` | text | no | `""` |  |  |
| `updated_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Unique together: `prototype_id, path` (`uq_prototype_path`)

[Back to the table list](#tables-at-a-glance)

### `prototype_messages`

The chat that drives a prototype: user requests and assistant replies. Deleted with its prototype.

- **Written by:** Prototype studio
- **Read by:** Prototype studio
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `prototype_id` | integer | no |  | FK → `prototypes.id`, cascade, indexed |  |
| `role` | varchar(16) | no | `"user"` |  | `user` or `assistant`. |
| `body` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

## Copilot

Each user's assistant conversation, the Jira change plans it proposes, and an audit of what it ran.

### `copilot_messages`

One line of a user's Copilot conversation log. Each user sees only their own lines.

- **Written by:** Copilot (plan, run, undo)
- **Read by:** Copilot rail
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `user_id` | integer | yes |  |  | Whose conversation it belongs to (empty for lines from before per-user logs). |
| `role` | varchar(16) | no | `"user"` |  | `user` or `assistant`. |
| `text` | text | no | `""` |  |  |
| `plan_id` | integer | no | `0` | → `copilot_plans.id` |  |
| `needs_confirm` | boolean | no | `false` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

**Constraints**

- Index `ix_copilot_messages_ws_user` on `workspace_id, user_id, id`

[Back to the table list](#tables-at-a-glance)

### `copilot_plans`

A plan Copilot proposed: its answer plus Jira actions (create, comment, assign, transition) waiting for approval, and their results once run. Visible only to its creator (plans from before creators were recorded are shared).

- **Written by:** Copilot → plan, run, undo
- **Read by:** Copilot
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `parent_plan_id` | integer | no | `0` |  |  |
| `context_json` | jsonb | no | `{}` |  |  |
| `created_by_user_id` | integer | yes |  | indexed | User who created it (`users.id`); empty for rows made by background work or before this column. |
| `thread_id` | integer | no | `0` |  |  |
| `prompt` | text | no | `""` |  |  |
| `notes` | text | no | `""` |  |  |
| `branch` | varchar(128) | no | `""` |  |  |
| `ticket_keys` | jsonb | no | `[]` |  |  |
| `people` | jsonb | no | `[]` |  |  |
| `image_ids` | jsonb | no | `[]` |  |  |
| `answer` | text | no | `""` |  |  |
| `actions` | jsonb | no | `[]` |  | Proposed Jira actions (create, comment, assign, transition). |
| `questions` | jsonb | no | `[]` |  |  |
| `epics` | jsonb | no | `[]` |  |  |
| `citations` | jsonb | no | `[]` |  |  |
| `needs_confirm` | boolean | no | `false` |  |  |
| `status` | varchar(32) | no | `"preview"` |  | `preview` until approved and run. |
| `results` | jsonb | no | `[]` |  | Outcome of each action after the run. |
| `llm_used` | boolean | no | `false` |  |  |
| `plan_hash` | varchar(64) | no | `""` |  | Hash of the previewed plan; a run must match it. |
| `fingerprint` | jsonb | no | `{}` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `ran_at` | timestamp | yes |  |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

### `copilot_audit`

Audit trail of every Copilot plan that was run against Jira: the exact plan, its hash, who ran it and the results.

- **Written by:** Copilot → run, undo
- **Read by:** Audit and troubleshooting
- **Scope:** per workspace (filtered automatically by `workspace_id`)

| Column | Type | Null | Default | Keys | Notes |
| --- | --- | --- | --- | --- | --- |
| `id` | integer | no | auto | PK |  |
| `plan_id` | integer | no | `0` | → `copilot_plans.id`, indexed |  |
| `actor` | varchar(128) | no | `""` |  |  |
| `plan_hash` | varchar(64) | no | `""` |  |  |
| `plan_json` | jsonb | no | `{}` |  | Exact plan that was executed. |
| `results_json` | jsonb | no | `[]` |  |  |
| `status` | varchar(32) | no | `""` |  |  |
| `error` | text | no | `""` |  |  |
| `created_at` | timestamp | no | now (UTC) |  |  |
| `workspace_id` | integer | no | current workspace | FK → `workspaces.id`, cascade, indexed | Owning workspace; rows are deleted with it. |

[Back to the table list](#tables-at-a-glance)

## `alembic_version`

Alembic's bookkeeping table: one row with the migration the database is at.
Run `make migrate` (or `python -m app migrate`) to apply new migrations; the API also migrates on start.

---

*Generated by `scripts/gen_schema_doc.py` from `backend/app/models.py`. Regenerate it in the same change as any model change.*
