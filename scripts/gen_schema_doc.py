"""Regenerate docs/database-schema.md and docs/database-tables.csv from the SQLAlchemy models.

    backend/.venv/bin/python scripts/gen_schema_doc.py

Columns, types, defaults and constraints come from `backend/app/models.py`; purposes and column notes
are written below. A new table must be added to GROUPS and PURPOSE (the script refuses to run otherwise).
"""

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, Integer, String, Text  # noqa: E402

import app.models  # noqa: E402,F401
from app.database import Base  # noqa: E402

DOC = ROOT / "docs" / "database-schema.md"
CSV = ROOT / "docs" / "database-tables.csv"

GROUPS = [
    ("Accounts and workspaces", "Who can sign in and which workspace (tenant) they work in, and the internal DB console log. These tables are platform-wide: they have no `workspace_id`.",
     ["users", "workspaces", "memberships", "workspace_roles", "auth_sessions", "auth_tokens", "password_history", "sso_identities", "platform_settings", "db_query_log"]),
    ("Workspace configuration", "Per-workspace settings: integrations, the product repository, the team directory, pipeline schedules and the audit log.",
     ["connections", "repositories", "people", "pipeline_configs", "audit_events"]),
    ("Jobs, usage and storage", "Background work, what it cost, and the generated files that reached Google Drive.",
     ["runs", "llm_usage", "usage_daily", "stored_files"]),
    ("Personal: Jira, Cliq and briefings", "Each member's own data, synced with their own Jira and Cliq accounts. Every table has `owner_user_id`, and a member only ever sees their own rows.",
     ["jira_issues", "issue_changes", "cliq_chats", "cliq_messages", "correlations", "pm_insights", "standups", "evaluations", "hidden_cards", "user_preferences"]),
    ("Codebase", "The indexed product repository: snapshots of a branch, its modules and questions asked about it.",
     ["codebase_snapshots", "codebase_modules", "codebase_asks", "code_indexes", "repository_projects", "git_stashes"]),
    ("Releases and comms", "Daily release notes (release jobs) and the generated communication packs.",
     ["release_jobs", "release_packs"]),
    ("Product marketing", "Features found by discovery, the campaigns produced for them, and presenter videos.",
     ["marketing_features", "marketing_scans", "marketing_scan_failures", "marketing_campaigns", "avatar_videos", "brand_files", "design_system_versions", "market_topics", "workspace_launch_areas", "brand_voices"]),
    ("Sales", "Opportunities the sales team works (manual or pulled from HubSpot), their contacts, tasks and logged interactions, and the Sales settings.",
     ["sales_deals", "sales_contacts", "sales_tasks", "sales_interactions", "sales_config", "sales_sources", "sales_recovery",
      "sales_meeting_checks", "sales_uploads", "sales_deleted_deals", "sales_provider_usage", "sales_assessments",
      "sales_people", "sales_beliefs", "sales_facts", "sales_digests", "sales_issues", "sales_plans", "sales_outcomes",
      "sales_suppressions", "sales_attention_reviews", "sales_knowledge_roots", "sales_knowledge_files",
      "sales_knowledge_chunks", "sales_folders", "sales_assets", "sales_checks", "sales_improve_items", "sales_reminders"]),
    ("Market watch", "Competitors, what they ship and charge, industry and compliance sources, and the feature parity grid.",
     ["competitors", "competitor_signals", "pricing_snapshots", "market_watches", "market_signals", "parity_capabilities"]),
    ("Documents and planning", "PRDs, notes, the document library and quarterly roadmaps.",
     ["prds", "daily_notes", "library_documents", "roadmaps"]),
    ("Prototypes", "Interactive prototypes: their files and the chat that edits them.",
     ["prototypes", "prototype_files", "prototype_messages"]),
    ("Copilot", "Each user's assistant conversation, the Jira change plans it proposes, and an audit of what it ran.",
     ["copilot_messages", "copilot_plans", "copilot_audit"]),
]

# table -> (purpose, written by, read by)
PURPOSE = {
    "users": ("A person who can sign in (email + password, or Google / Microsoft through authn). One row per email; in local (laptop) mode, one local owner.",
              "Sign-up, accepting an invitation, the first SSO sign-in (`api/routers/native_auth.py`)", "Every request (who is calling), member lists"),
    "workspaces": ("A tenant. Every other table's rows belong to exactly one workspace. Created at sign-up (one per person) or from the internal console.",
                   "Sign-up, the internal console, Settings → General", "Every request (workspace context and settings)"),
    "workspace_roles": ("A workspace's own roles (app/access.py): a name and a level (none, view, edit, manage) per section module. Members hold one as `memberships.role = \"custom:<id>\"`; built-in roles live in code.",
                        "Settings → Members & roles (admins)", "Every request (the member's access is resolved from their role)"),
    "memberships": ("Links a user to a workspace with a role: `owner`, `admin`, a team role (`sales`, `marketing`, `product`), `member` or a custom role (`custom:<id>`). The role decides which sections and modules the user sees and changes (app/access.py).",
                    "Sign-up (owner), accepting an invitation, Settings → Members", "Every request (role checks; cached 30 s in Redis)"),
    "auth_sessions": ("One signed-in browser: the hash of its current refresh token (and the previous one, to catch a replayed token), the workspace it entered, and its idle and absolute limits.",
                      "Sign-in, refresh (rotation), Enter workspace, sign-out; deleted a week after it ends", "Every request (the access token names its session)"),
    "auth_tokens": ("One-time links: confirm an email (24 h), an invitation (7 days) or a password reset (30 min). Only the hash is stored; a link works once.",
                    "Sign-up, invitations (Settings → Members, internal console), Forgot password; deleted a week after it ends", "The link's page (sign-up, accept invitation, reset password)"),
    "password_history": ("Earlier password hashes of a user: the last few cannot be used again.",
                         "Password change and reset", "Password change and reset"),
    "sso_identities": ("A Google or Microsoft account linked to a user (provider + its user id), once the provider confirmed the email.",
                       "The first SSO sign-in", "SSO sign-in"),
    "platform_settings": ("Install-wide settings internal staff change without a deploy. `blocked_email_domains`: extra email domains that cannot sign up (AC-4621), on top of the built-in lists in `app/email_domains.py`.",
                          "Internal console → Sign-up rules (internal admins and owners)", "Sign-up and workspace creation (cached a minute per process)"),
    "connections": ("Credentials and settings for one integration (Jira, Zoho Cliq, OpenAI, Google, Bitbucket, HeyGen, SMTP, ...). Non-secret values are in `config`; secrets are encrypted with the workspace's `data_key`.",
                    "Settings → Connections (admins)", "Every integration client; the workspace settings resolver"),
    "db_query_log": ("Every query run in the internal DB console (read-only, internal admins and owners): who, the SQL, and whether it ran, was blocked or failed. Never pruned.",
                     "Internal console → DB console (`services/db_console.py`)", "DB console history, security review"),
    "repositories": ("The product Git repository the workspace tracks: where to fetch it, which branches matter, which folders are released, and the frontend folder used for screenshots.",
                     "Settings → Repositories (admins); fetch jobs update the `last_fetch_*` and cache columns", "Codebase indexing, release detection, feature discovery, release screenshots"),
    "people": ("Team directory: maps a teammate to their Jira account and Cliq user, so briefings and nudges reach the right person.",
               "Settings → People (admins)", "Briefings, release asks (Cliq DMs), Copilot assignee matching"),
    "pipeline_configs": ("One row per pipeline per workspace: whether it is on, its cron schedule, its saved settings and when it fires next. Seeded when a workspace is created.",
                         "Workspace creation, Settings → Pipelines (admins), the scheduler (`last_fired_at`, `next_fire_at`)", "Scheduler (only due rows), *Run now*, pipeline pages"),
    "audit_events": ("Log of configuration changes: who changed what and when (connections, repositories, members, pipelines). Never pruned.",
                     "Admin actions (`store.audit`)", "Settings → Security → Audit log"),
    "runs": ("Every background job: pipeline runs (Daily sync, Release notes, ...), one-off jobs (campaign generation, artifact builds) and briefing runs (`kind = briefing-run:u<id>`, one per member). Holds progress steps, logs, result and the worker lease. Finished runs are deleted after 90 days.",
             "`jobs.enqueue`, the worker (status, steps, logs, heartbeat), the scheduler, the briefing pipeline", "Pipelines → Runs, every page that shows job progress, briefings (standups and insights point here)"),
    "llm_usage": ("One row per LLM call: which product surface asked, which model, how many tokens, and for which user. Kept 90 days; `usage_daily` keeps the totals.",
                  "The LLM client after each call", "Usage reporting"),
    "usage_daily": ("LLM usage totals per workspace, workspace-local day, surface, model and user. Kept forever for billing and quotas.",
                    "The LLM client after each call (upsert)", "Usage, billing and quota checks"),
    "design_system_versions": ("Every saved version of a workspace's design system (AC-4629); restoring one saves it again as a new version.",
                               "Settings → Content design (save, reset, restore), migration 0050", "Version history in Settings; campaign formats record the version they were made with"),
    "brand_files": ("One row per logo, example page or film reference a workspace uploaded (AC-4640). The files live under `brand/` in the workspace folder.",
                    "Settings → Design system (logos, example pages, film references), seed assets (`seed-workspace`), migration 0038", "One-pager and film design (example pages and film references sent to the AI), logos on every artifact"),
    "brand_voices": ("One voice of the workspace's Brand voices library (AC-4640 K1), picked from a provider's live list.",
                     "Settings → Brand voices, seed assets (`voices.json`), migration 0041", "Launch films (`brand_voices.film_profile`), casting"),
    "workspace_launch_areas": ("One product area of the Launches table (AC-4640), in tie-break order. Miscellaneous is added last in code.",
                               "Settings → Product profile → Product areas, the area generator (`launch-text` run), seeds (`LAUNCH_AREAS`), migration 0040",
                               "Launch text (`launch_text.areas`), the Launches table's area filter"),
    "market_topics": ("One row per topic of a workspace's market (AC-4640): plain words that make a Market watch item relevant.",
                      "Settings → Market watch, seed assets (`market-watch.json`), migration 0039", "Market watch relevance score (`news_relevance.load_market`)"),
    "stored_files": ("One row per generated file that reached Google Drive (campaign asset, artifact PDF, release-note file), written next to the owner's JSON record.",
                     "Uploads (`stored_files.sync_*`), storage cleanup, weekly reconcile", "Storage cleanup (due files), storage usage (`GET /api/workspace/storage`)"),
    "jira_issues": ("A cached copy of a Jira ticket from the configured projects, including comments and change history. Archived tickets are deleted 180 days after archiving unless a PRD cites them.",
                    "Jira sync (`services/ingest.py`)", "Issues page, briefings, PRD and Copilot context, search"),
    "issue_changes": ("Individual field changes on Jira tickets (status, assignee, ...), with a noise flag and an impact level. Kept 180 days.",
                      "Jira sync", "Briefings (what moved), standups"),
    "cliq_chats": ("A Zoho Cliq chat or channel the workspace reads.",
                   "Cliq sync", "Cliq sync, briefing context"),
    "cliq_messages": ("A Cliq message, with whether it looks relevant to product work and which ticket keys it mentions. Kept 90 days.",
                      "Cliq sync", "Briefings, correlations, search"),
    "correlations": ("A link between a Jira ticket and a Cliq message. Level 1 = the message mentions the ticket key (HIGH confidence); level 2 = it contains the ticket's title (MEDIUM). Rebuilt on every briefing run.",
                     "Briefing pipeline (`intelligence.correlate`)", "Briefings (chat evidence per ticket)"),
    "pm_insights": ("Insights produced by a briefing run: blockers, risks, suggested actions, each with sources and a confidence.",
                    "Briefing pipeline", "Overview, briefing pages"),
    "standups": ("One generated briefing: what needs attention, what is at risk, what finished, team signals, actions for today and the week, and the Cliq message that was sent.",
                 "Briefing pipeline; delivery updates `delivered_at` / `delivery_status`", "Overview and Standup pages"),
    "evaluations": ("Automatic quality scores for one standup (0 to 1): signal detection, prioritisation, grounding, actionability, completeness, noise, hallucination.",
                    "Briefing pipeline (`services/evaluate.py`)", "Briefing quality tracking"),
    "hidden_cards": ("Cards a member dismissed on their overview, so they stay hidden across refreshes.",
                     "Hide / unhide on the overview", "Overview"),
    "user_preferences": ("A member's own settings in a workspace: whether their scheduled briefing goes to Cliq and/or email, and how the briefing knows them (name, Cliq ID, mentions).",
                         "Settings → Your briefing", "Briefing delivery, the member's settings (`build_context`)"),
    "codebase_snapshots": ("One indexing pass over a branch of the product repository: the commit, how far it is from the remote, module count and a summary of recent changes. The latest five per repository are kept (plus any a PRD, pack, job or ask cites).",
                           "Codebase pipeline (`services/codebase.py`)", "Codebase page; PRD, release-pack and Copilot context (`snapshot_id`)"),
    "codebase_modules": ("A service or module found in a snapshot, with an LLM summary, docs excerpt, folder tree and capabilities. Deleted with its snapshot.",
                         "Codebase pipeline", "Codebase page, codebase Q&A, discovery and PRD context"),
    "code_indexes": ("One indexed branch of a repository that Codebase questions are answered from: its status (queued, indexing, ready, failed), the commit it read, file counts, and whether Settings keeps it fresh.",
                     "Code index runs (services/code_index.py): after a repository sync, on request, daily refresh", "Codebase page, Settings → Repositories"),
    "repository_projects": ("A named part of a repository (a folder) people can limit Codebase questions to, set in Settings → Repositories.",
                            "Settings → Repositories → Codebase questions", "Codebase page (Part of the product)"),
    "codebase_asks": ("A question asked about the codebase, its plain-language answer (with steps, where, limits) and its cited source files; follow-ups link to the question they continue.",
                      "Codebase page", "Codebase question history"),
    "git_stashes": ("Local changes the app stashed in a local-folder checkout before pulling, so they can be restored.",
                    "Codebase pull (`stash_local_changes`)", "Codebase page (restore)"),
    "release_jobs": ("One release-notes job. Today a *daily* batch of mainline-path changes merged into the default branch (labelled `release/<date>`); older rows are `release/<date>` branch merges. Tracks the job from detection to the approved Google Doc and PDF in Drive.",
                     "Release notes pipeline (`release_worker`), Comms approve / retry", "Comms page, Releases page, storage cleanup"),
    "release_packs": ("A generated communication pack: angle, internal update, release notes, newsletter blocks and artifacts. Release jobs point to their pack (`pack_id`).",
                      "Comms → Generate, release jobs", "Comms page, release PDFs"),
    "sales_deals": ("A sales opportunity shared by the team: company, use case, stage, owner, milestone and notes; optionally linked to one HubSpot deal (snapshot in `hubspot`).",
                    "Sales → Add opportunity, Pull from HubSpot, deal edits", "Sales pages, task queue"),
    "sales_contacts": ("A person on a sales opportunity. Rows with `hubspot_contact_id` follow HubSpot on each pull; others are added by hand.",
                       "Deal page, Pull from HubSpot", "Deal page"),
    "sales_tasks": ("A next step on an opportunity (email, WhatsApp, call or internal) with a due day and owner. Loop never sends it; people mark it done or skipped.",
                    "Deal page", "Sales → Tasks, deal page"),
    "sales_interactions": ("A logged conversation or update (note, call, meeting, email, reply) with when it happened.",
                           "Deal page → Log interaction", "Deal page activity"),
    "sales_config": ("Settings → Sales: the HubSpot pipeline and stages that Pull from HubSpot reads, plus the pipeline list last loaded from HubSpot.",
                     "Settings → Sales", "Pull from HubSpot"),
    "sales_sources": ("One piece of customer evidence for one deal (meeting, transcript, email, CRM activity, upload, note) with its original text, participants and where it was found. `accepted` = evidence; `pending` = a possible match waiting for a person; `rejected`/`retired` are kept as history. One row per deal an item was offered to.",
                      "Daily Fireflies/Calendar syncs, Refresh sources (`sales_recovery`), uploads, logged notes, Confirm/Reject", "Deal page → Sources, Sales → Review, the deal timeline"),
    "sales_recovery": ("The last search of one provider (calendar, fireflies, gmail, hubspot) for one deal: queries, window, accounts, counts, coverage warnings, error and the next allowed time.",
                       "Refresh sources run (`sales-recover:d<id>`)", "Deal page → Sources provider cards"),
    "sales_meeting_checks": ("Calendar → Fireflies: whether a past meeting of a deal has a recording, with a cooldown (6 h for recent meetings, 24 h for older ones) so it is not asked again too soon.",
                             "Refresh sources (Fireflies step)", "Refresh sources"),
    "sales_uploads": ("A file a person added as evidence, its stored original, and how its text was read (text, docx, pdf, vision, speech) or why it failed.",
                      "Deal page → Add evidence, the `sales-extract:up<id>` run", "Deal page → Sources"),
    "sales_deleted_deals": ("A HubSpot deal deleted in Loop: the daily sync does not import it again; pulling it by hand removes the marker.",
                            "Delete opportunity, Pull from HubSpot", "Daily Sales sync"),
    "sales_assessments": ("One version of a deal's understanding (decision, milestone, thesis, commercials, risks, unknowns) written from the accepted evidence (`evidence_hash`, `source_ids`). draft → accepted by a person; stale when the evidence or people changed; superseded by a newer version.",
                          "Prepare deal (`sales-prepare:d<id>`), Accept, evidence and people changes (stale)", "Deal page → Deal understanding"),
    "sales_people": ("Someone on a deal (customer, partner, own team, unknown) with buying role, identity and the evidence they appear in. Fields a person edited (`edited_fields`) are never overwritten by a later understanding.",
                     "Prepare deal, Edit/Add person", "Deal page → Deal understanding"),
    "sales_beliefs": ("Where one person (or the account) stands on one of the eight belief dimensions in one assessment, with cited quotes.",
                      "Prepare deal", "Deal page → Beliefs"),
    "sales_facts": ("A fact or timeline event of one assessment with its source and the exact words it rests on.",
                    "Prepare deal", "Deal page → Facts, Timeline"),
    "sales_digests": ("The verbatim passages chosen from one long source, cached by its text hash (long evidence is read once).",
                      "Prepare deal (history step)", "Prepare deal"),
    "sales_issues": ("A recurring preparation problem of one deal and step (EX ticket) with its count and last attempts; resolved when the step succeeds.",
                     "Prepare deal", "Deal page, GET /api/sales/issues"),
    "sales_plans": ("One outreach batch of a deal (window, budget, batch size, the understanding it was made from, the model's decision brief, steps the rules left out). active until the next batch or a re-plan.",
                    "Prepare deal (plan step), Plan again, Continue", "Deal page → Outreach plan"),
    "sales_outcomes": ("What really happened on a deal, reported by a person (reply, conversation, no response, sent, done, skipped, defer, opt-out, rejected), with its effects applied in code.",
                       "Log outcome, step actions, Continue", "Deal page → Outreach plan, planning"),
    "sales_suppressions": ("A company key, email or phone that must not be contacted; every step to it fails its check. Opt-outs add their company.",
                           "Settings → Sales → Do not contact, opt-out outcomes", "Step readiness"),
    "sales_attention_reviews": ("A Needs attention item someone marked \"Reviewed today\" (hidden for that day while the situation is unchanged).",
                                "Tasks → Needs attention", "Tasks → Needs attention"),
    "sales_knowledge_roots": ("A Google Drive folder or file the workspace's product knowledge is read from (read only, the workspace's service account).",
                              "Settings → Sales → Product knowledge", "Product knowledge refresh"),
    "sales_knowledge_files": ("A Drive file under a knowledge root: its version, whether its text is indexed, or why not (unsupported, too large, failed, removed).",
                              "Product knowledge refresh (`sales-knowledge`)", "Settings → Sales → Product knowledge"),
    "sales_knowledge_chunks": ("A passage of an indexed file (≤4,000 characters, overlapping) with its place (page, tab and rows). Postgres adds a full-text column (`body_tsv`, GIN).",
                               "Product knowledge refresh", "Outreach planning (product_knowledge)"),
    "sales_folders": ("A content library folder: Shared sales content, one per deal, or custom (nested).", "Sales → Content library", "Sales → Content library"),
    "sales_assets": ("A file in the content library (uploaded or generated collateral) with its sharing state. Only approved + external + in-date files may be attached to a customer step.",
                     "Content library, outreach planning (collateral)", "Content library, step attachments and readiness"),
    "sales_checks": ("One interaction check of a deal: what changed in its sources (customer, our own activity, uncertain) and the result (unchanged, activity_only, incomplete, updated, kept, failed).",
                     "Check for news, the Sales interaction checks pipeline", "Deal page → Deal understanding"),
    "sales_improve_items": ("An objection or knowledge gap from one assessment with verbatim proof of the customer's need and of the answer that fell short; shown on Improve while both scores are at least 80 and the assessment is current.",
                            "Prepare deal (understand step)", "Sales → Improve, learning notes"),
    "sales_reminders": ("One team reminder for one person on one day (one per day across email and WhatsApp), reserved before sending: pending, accepted, failed or unknown (resolved by a person).",
                        "Settings → Sales → Team reminders, the Sales team reminders pipeline", "Settings → Sales → Team reminders"),
    "sales_provider_usage": ("Requests each member's Fireflies key made per UTC day and when Fireflies asked to wait (the plan's budget).",
                             "Fireflies requests (`sales_limits.take`/`blocked`)", "Fireflies requests, deal page budget note"),
    "marketing_features": ("A product feature that marketing can talk about. Created by discovery (from merged code) or by hand; synced both ways with the Google Sheet mastersheet. Its content status and stage are stored so the Features table filters and pages in SQL.",
                           "Feature discovery, Marketing page, Google Sheet sync; the `marketing_state` session hook keeps the derived columns current", "Marketing page, campaign generation, Sheet sync"),
    "marketing_scans": ("Records which merges and commits discovery has already read, so each change is assessed once. Rows are never deleted.",
                        "Feature discovery", "Feature discovery (what is still unread)"),
    "marketing_scan_failures": ("Discovery windows that failed: retried after new windows, and after 3 failed runs kept for an admin's Retry. A row is deleted when its window passes.",
                                "Feature discovery (counts failures), Retry on Marketing → Discovery windows to review",
                                "Feature discovery (retry order), Marketing page review list"),
    "marketing_campaigns": ("One campaign produced for a feature: the generated content per format (posts, one-pager, carousel, films), its asset files and the Drive folder.",
                            "Marketing → Create, the campaign worker, Approve & upload, storage cleanup", "Marketing page, Drive upload, storage cleanup"),
    "avatar_videos": ("A HeyGen presenter (talking avatar) video: script, avatar and voice choices, render status and the downloaded result. Separate from campaign films.",
                      "Avatar videos page, HeyGen status polling", "Avatar videos page"),
    "competitors": ("A competitor the workspace tracks, with the pages to watch (changelog, blog, pricing, G2). Added by the team in Market watch, or once by a seed.",
                    "Competitor pack seed, Market watch page", "Market watch refresh"),
    "competitor_signals": ("Something a competitor published (changelog entry, blog post, pricing change, news), summarised and tagged. Unique per competitor and content hash; unstarred signals are kept 365 days.",
                           "Market watch refresh", "Market watch page, parity grid, ticket suggestions"),
    "pricing_snapshots": ("A fetched copy of a competitor's pricing page, flagged when it changed since the last fetch. Unchanged snapshots go after 90 days (each competitor's latest stays).",
                          "Market watch refresh", "Market watch (pricing changes)"),
    "market_watches": ("An industry, compliance or integration source to monitor (regulator pages, partner changelogs, news).",
                       "Competitor pack seed, Market watch page", "Market watch refresh"),
    "market_signals": ("An item found on a market watch source, with whether it affects the roadmap. Unique by content hash; unstarred signals are kept 365 days.",
                       "Market watch refresh", "Market watch page"),
    "parity_capabilities": ("One row of the feature parity grid: a capability and how well each competitor covers it.",
                            "Seed and manual entries on the Market watch page", "Parity grid"),
    "prds": ("A product requirements document (Markdown), optionally generated from tickets and code. Private to the member who created it.",
             "PRD page (generate, edit)", "PRD page, LMS snapshots"),
    "daily_notes": ("Notes: daily notes, meeting notes, decisions and learnings, stored as text and editor blocks, with stored flags for the action/decision/learning filters.",
                    "Notes page", "Notes page, search, Copilot context"),
    "library_documents": ("A document in the library (LMS): uploaded files and saved PRD PDFs, with extracted text for search.",
                          "Library upload, PRD → Save to LMS", "Library page, search"),
    "roadmaps": ("A member's own quarterly roadmap: months and the epics planned in each, from their Jira.",
                 "Roadmap page (generate, edit)", "Roadmap page"),
    "prototypes": ("An interactive prototype built in the studio.",
                   "Prototype studio", "Prototype studio, preview"),
    "prototype_files": ("A source file of a prototype (React/Vite). The preview is built from these files. Deleted with its prototype.",
                        "Prototype studio (AI edits and manual edits)", "Preview build, studio code pane"),
    "prototype_messages": ("The chat that drives a prototype: user requests and assistant replies. Deleted with its prototype.",
                           "Prototype studio", "Prototype studio"),
    "copilot_messages": ("One line of a user's Copilot conversation log. Each user sees only their own lines.",
                         "Copilot (plan, run, undo)", "Copilot rail"),
    "copilot_plans": ("A plan Copilot proposed: its answer plus Jira actions (create, comment, assign, transition) waiting for approval, and their results once run. Visible only to its creator (plans from before creators were recorded are shared).",
                      "Copilot → plan, run, undo", "Copilot"),
    "copilot_audit": ("Audit trail of every Copilot plan that was run against Jira: the exact plan, its hash, who ran it and the results.",
                      "Copilot → run, undo", "Audit and troubleshooting"),
}

OWNER_NOTE = "User who created it (`users.id`); empty for rows made by background work or before this column."
NOTES = {
    ("users", "password_hash"): "argon2id hash; empty for SSO-only accounts and the local owner.",
    ("users", "last_seen_at"): "Updated at most every 5 minutes.",
    ("workspaces", "slug"): "URL-safe name, at most 60 characters. Also the data folder name: `/srv/data/workspaces/<slug>/`.",
    ("workspaces", "kind"): "`organization` or `personal`.",
    ("workspaces", "allowed_email_domains"): "Invitations and joins accept only these email domains; empty = any.",
    ("workspaces", "personal_user_id"): "Owner of a personal workspace (one per user).",
    ("workspaces", "profile"): "Product profile and preferences (product name, market watch settings, prototype kit, ...).",
    ("workspaces", "data_key"): "The workspace's own encryption key, itself encrypted with `APP_ENCRYPTION_KEY`. Decrypts `connections.secrets`.",
    ("workspaces", "config_version"): "Bumped on every settings change; invalidates the cached workspace settings.",
    ("memberships", "role"): "`owner`, `admin`, `sales`, `marketing`, `product`, `member` or `custom:<id>` (a `workspace_roles` row).",
    ("connections", "provider"): "Integration ID, e.g. `jira`, `cliq`, `llm`, `google`, `bitbucket`, `heygen`, `smtp`.",
    ("connections", "config"): "Non-secret settings (base URL, project keys, model routes, ...).",
    ("connections", "secrets"): "Encrypted JSON of tokens and keys. Never returned by the API.",
    ("connections", "secret_hints"): "Masked hints shown in Settings (e.g. last 4 characters).",
    ("workspaces", "invited_owner_email"): "Set when the internal console creates the workspace: this person becomes owner on first visit (nobody else becomes owner by being first).",
    ("workspaces", "marketing_only"): "Marketing-only mode (app/marketing_mode.py): product-management modules hidden and their API answers 404. Only internal staff change it, from the internal console; nothing is deleted.",
    ("connections", "user_id"): "0 = shared by the workspace. Jira, Cliq and SMTP are personal: one row per member (users.id), used only for that member.",
    ("connections", "status"): "`untested`, `incomplete` (required values missing), `connected`, or an error after a failed test.",
    ("repositories", "connection_id"): "The Bitbucket/GitHub/GitLab connection used to fetch (no database foreign key).",
    ("repositories", "mode"): "`managed` (the app keeps its own mirror) or `local` (a folder on the machine; not allowed in production).",
    ("repositories", "product_branch"): "Branch indexed for code context; empty means the default branch.",
    ("repositories", "release_pattern"): "Release branch naming, e.g. `release/YYYY-MM-DD` (older release model).",
    ("repositories", "path_scopes"): "Folders that belong to the product; changes elsewhere are ignored.",
    ("repositories", "mainline_path_scopes"): "Folders released by merging straight into the default branch (e.g. `apps/web/`). Every default-branch commit touching them is released.",
    ("repositories", "ui_path"): "Frontend folder used for release screenshots.",
    ("repositories", "branches_cache"): "Last fetched branch list.",
    ("people", "role"): "`dev`, `qa`, `pm`, `notes_pm` or `other`.",
    ("people", "aliases"): "Other names the person goes by in tickets and chats.",
    ("pipeline_configs", "pipeline_id"): "Pipeline ID from the registry, e.g. `daily-sync`, `release-notes`, `storage-cleanup`.",
    ("pipeline_configs", "enabled"): "Off = the pipeline cannot run in this workspace.",
    ("pipeline_configs", "schedule"): "Cron expression, in the workspace timezone.",
    ("pipeline_configs", "settings"): "Saved settings for the pipeline (validated against its settings schema). Only admins override them, also through *Run now*.",
    ("pipeline_configs", "last_fired_at"): "When the scheduler last started it (prevents double starts).",
    ("pipeline_configs", "next_fire_at"): "Next fire time (UTC). Cleared automatically when the schedule, switches, last fire or workspace timezone change; the scheduler recomputes it.",
    ("audit_events", "actor"): "Email of the user who made the change.",
    ("audit_events", "actor_user_id"): "`users.id` of that user.",
    ("audit_events", "action"): "e.g. `connection.saved`, `repository.saved`, `pipeline.updated`, `member.role`, `member.removed`.",
    ("runs", "kind"): "Job kind (usually the task name; `briefing-run` for briefing runs). At most one queued or running run per kind per workspace.",
    ("runs", "pipeline_id"): "The pipeline that started it, if any.",
    ("runs", "params"): "Task parameters: the pipeline's saved settings merged with admin overrides.",
    ("runs", "trigger"): "`manual`, `schedule`, `maintenance` or `recovery`.",
    ("runs", "started_by"): "User email, `schedule` or `system`.",
    ("runs", "created_by_user_id"): "User who started it; the worker runs the job (and records its LLM usage) as this user.",
    ("runs", "parent_run_id"): "Set when a pipeline step runs as its own child run.",
    ("runs", "status"): "`queued` → `running` → `completed`, `failed` or `cancelled`.",
    ("runs", "steps"): "Per-step progress shown in the UI; each step stores its `seq` (order).",
    ("runs", "logs"): "Log lines; ends with the traceback frames on failure.",
    ("runs", "result"): "Task result. Briefing runs keep their window and counts here.",
    ("runs", "cost"): "LLM and provider cost summary.",
    ("runs", "error"): "Redacted error text (no tokens or keys).",
    ("runs", "lease_owner"): "Worker that holds the run. The lease expires if the worker dies, so another worker can recover it.",
    ("runs", "cancel_requested"): "Set by *Cancel*; the worker stops at the next checkpoint.",
    ("llm_usage", "surface"): "Product area that made the call, e.g. `marketing`, `prototype`, `copilot`.",
    ("llm_usage", "user_id"): "User the call was made for (the signed-in user, or whoever started the job).",
    ("usage_daily", "day"): "`YYYY-MM-DD` in the workspace timezone.",
    ("usage_daily", "user_id"): "`users.id`, or 0 for background work.",
    ("brand_files", "kind"): "`logo-dark`, `logo-light`, `mark`, `wordmark`, `icon` (favicon), `reference-brief` (example page), `reference-film`, `template-cover`, `template-page` (A4 page backgrounds) or `font` (a workspace font file).",
    ("design_system_versions", "version"): "1, 2, 3 … per workspace; the profile's `collateral_design.version` is the current one, and outputs record it.",
    ("design_system_versions", "system"): "The saved design system (`collateral_design.DesignSystem`); empty = a reset to Loop's default.",
    ("brand_files", "path"): "Server path (relative to the workspace folder).",
    ("brand_files", "position"): "Order of example pages and film references (the AI gets them in this order).",
    ("brand_voices", "role"): "Film role this voice is pinned to: `narrator` (required for films), `example`, `agent`, `customer`, or empty.",
    ("brand_voices", "description"): "Gender, age, accent and tone, in plain words; casting reads it.",
    ("marketing_features", "area_id"): "The launch's product area (workspace_launch_areas); NULL once its table text is written = Miscellaneous.",
    ("workspaces", "market_news_region"): "Market watch's Google News edition (2 letters); empty = the market country, else US.",
    ("workspaces", "market_country"): "The country the workspace sells in (ISO 3166 code, services/market.COUNTRIES); empty = neutral.",
    ("workspaces", "market_languages"): "The market's languages, main first (ISO 639 codes); empty = the country's.",
    ("workspaces", "market_currency"): "The market's currency (3-letter code); empty = the country's.",
    ("workspaces", "market_phone_code"): "The phone code shown in films (e.g. +44); empty = the country's.",
    ("workspaces", "market_id_document"): "The personal ID document films name; empty = the country's.",
    ("workspace_launch_areas", "source"): "`seed`, `generated` (by the agent, from the code) or `person`.",
    ("workspace_launch_areas", "covers"): "What belongs in the area; the agent sorts launches by it.",
    ("market_topics", "core"): "A core topic can show an item on its own; others only add to its score.",
    ("market_topics", "words"): "Plain words or phrases (plurals and hyphens match; a trailing `*` matches any ending). Never regular expressions.",
    ("market_topics", "core_with"): "Words that make a non-core topic count as core when they are also in the item.",
    ("stored_files", "owner_type"): "`campaign`, `artifact` or `release_job`.",
    ("stored_files", "owner_ref"): "Campaign id, artifact file stem or release job id.",
    ("stored_files", "path"): "Server path (relative to the workspace folder).",
    ("stored_files", "uploaded_at"): "When it reached Drive; cleanup counts the retention from here.",
    ("stored_files", "local_deleted_at"): "When storage cleanup removed the server copy (the app then opens the Drive file).",
    ("jira_issues", "issue_key"): "e.g. `ACT-1234`.",
    ("jira_issues", "status_category"): "Jira status category (To Do, In Progress, Done).",
    ("jira_issues", "changelog_json"): "Raw Jira change history (the source `issue_changes` is built from).",
    ("jira_issues", "archived_at"): "Set when the ticket left the synced set (closed or moved).",
    ("issue_changes", "noisy"): "Change judged unimportant (e.g. label shuffles).",
    ("issue_changes", "impact"): "`low`, `medium` or `high`.",
    ("cliq_messages", "relevant"): "Message looks related to product work.",
    ("cliq_messages", "ticket_keys"): "Jira keys mentioned in the message.",
    ("correlations", "level"): "1 = ticket key mentioned, 2 = ticket title found in the message.",
    ("pm_insights", "run_id"): "The briefing run (`runs.id`).",
    ("pm_insights", "type"): "`blocker`, `risk` or `action`.",
    ("standups", "run_id"): "The briefing run (`runs.id`).",
    ("standups", "window_start"): "Briefing window in workspace wall-clock time (not UTC).",
    ("standups", "window_end"): "Briefing window in workspace wall-clock time (not UTC).",
    ("standups", "raw_markdown"): "The briefing as Markdown.",
    ("standups", "delivery_status"): "`pending`, `sent`, `emailed`, `failed` or `skipped_unconfigured` (Cliq / email delivery).",
    ("hidden_cards", "card_key"): "Stable key of the dismissed card (usually built from the ticket key).",
    ("codebase_snapshots", "ahead"): "Commits the local branch is ahead of the remote.",
    ("codebase_snapshots", "behind"): "Commits the local branch is behind the remote.",
    ("codebase_snapshots", "live_summary"): "Summary of changes not yet on the base branch.",
    ("codebase_modules", "kind"): "`service` or `monorepo`.",
    ("codebase_asks", "citations"): "Files and lines the answer is based on.",
    ("release_jobs", "branch"): "Label of the release: `release/<date>` (daily batches use the same label).",
    ("release_jobs", "sha"): "Last commit included.",
    ("release_jobs", "base_sha"): "Commit the previous release ended at.",
    ("release_jobs", "pdf_path"): "Server path of the approved PDF (removed by storage cleanup once in Drive).",
    ("release_jobs", "drive_file_id"): "Google Drive file of the published PDF.",
    ("release_jobs", "extraction"): "Features extracted from the code changes, screenshots, Google Doc ID and upload timestamps.",
    ("release_jobs", "status"): "`detected` → `indexing` → `extracting` → `capturing` → `writing` → `doc_draft` → `pending_review` → `publishing` → `pdf_done`; `error:<stage>` on failure; `skipped`.",
    ("release_jobs", "triggered_by"): "`auto` (daily sync / schedule) or the user who forced it.",
    ("release_jobs", "source"): "`daily` (batch of default-branch changes) or `branch` (older `release/<date>` merge).",
    ("release_jobs", "commits"): "Daily batches: the commits included, oldest first (`sha`, `subject`, `merged_at`, `products`).",
    ("release_packs", "kind"): "`pack` (Comms) or `release_notes` (release jobs).",
    ("marketing_features", "identity"): "Normalised name, unique per workspace (prevents duplicates from discovery).",
    ("marketing_features", "status"): "e.g. `candidate` (found by discovery), `draft`, `dismissed`.",
    ("marketing_features", "source"): "`manual`, `codebase` (found by discovery) or `sheet`.",
    ("marketing_features", "evidence"): "Code and ticket evidence with quotes that discovery checked.",
    ("marketing_features", "decision"): "PMM decision and suggested formats.",
    ("marketing_features", "revision"): "Bumped on each edit; campaigns record the revision they were made from.",
    ("marketing_features", "sheet_status"): "Status column of the Google Sheet mastersheet.",
    ("marketing_features", "content_status"): "Derived: per format, the best campaign state (status, campaign, stale, assets).",
    ("marketing_features", "stage"): "Derived: `needs_attention`, `in_production`, `review`, `needs_evidence`, `not_selected`, `completed`, `in_progress` or `not_started` (empty = not computed yet).",
    ("marketing_features", "is_actionable"): "Derived: shown in the Active tab.",
    ("marketing_features", "can_start"): "Derived: some content type can still be created (Ready tab).",
    ("marketing_features", "needs_attention"): "Derived: a campaign or format failed or needs evidence.",
    ("marketing_scans", "fingerprint"): "Hash of what was read; prefixes `pmm-release-v2:` (release merges) and `pmm-mainline-v1:` (default-branch commits), plus one baseline row.",
    ("marketing_scans", "source_sha"): "Commit that was read.",
    ("marketing_campaigns", "run_key"): "Idempotency key: the same request never creates two campaigns.",
    ("marketing_campaigns", "feature_snapshot"): "Copy of the feature at generation time.",
    ("marketing_campaigns", "status"): "`queued` → `planning` → `generating` → `rendering` → `uploading` → `completed`; also `partial`, `failed`, `skipped`, `cancelled`.",
    ("marketing_campaigns", "content"): "Generated content per format; films awaiting review are flagged here.",
    ("marketing_campaigns", "assets"): "Files produced, with Drive IDs, `uploaded_at` and `local_deleted_at` (mirrored in `stored_files`).",
    ("marketing_campaigns", "drive_folder_id"): "Campaign folder in Google Drive.",
    ("avatar_videos", "status"): "`draft` → `submitted` → `processing` / `rendering` → `completed` or `failed`.",
    ("avatar_videos", "heygen_video_id"): "HeyGen job ID used to poll the render.",
    ("competitors", "slug"): "Stable ID, unique per workspace.",
    ("competitor_signals", "source"): "`changelog`, `blog`, `pricing`, `g2`, `news` or `manual`.",
    ("competitor_signals", "tag"): "`feature_parity`, `pricing`, `positioning` or `shipping`.",
    ("competitor_signals", "ask_eng"): "Suggested question for engineering.",
    ("competitor_signals", "content_hash"): "Deduplicates the same item across refreshes (unique per competitor when set).",
    ("market_watches", "category"): "`industry`, `compliance` or `integration`.",
    ("market_signals", "affects_roadmap"): "`yes`, `no` or `watch`.",
    ("market_signals", "content_hash"): "Deduplicates the same item (unique per workspace when set).",
    ("parity_capabilities", "source"): "`seed`, `roadmap` or `manual`.",
    ("parity_capabilities", "coverage"): "`{competitor_slug: \"strong\" | \"partial\" | \"gap\" | \"unknown\"}`.",
    ("prds", "issue_keys"): "Jira tickets the PRD covers.",
    ("prds", "sources"): "Tickets, code and documents used to draft it.",
    ("daily_notes", "day"): "`YYYY-MM-DD`.",
    ("daily_notes", "kind"): "e.g. `daily`, `prd`, `actionable`.",
    ("daily_notes", "blocks"): "Editor blocks (rich content).",
    ("daily_notes", "has_actionable"): "Stored filter flag (empty = not computed yet).",
    ("daily_notes", "has_decision"): "Stored filter flag (empty = not computed yet).",
    ("daily_notes", "has_learning"): "Stored filter flag (empty = not computed yet).",
    ("library_documents", "file_id"): "Stored file name in the workspace's library folder.",
    ("library_documents", "text"): "Extracted text, used for search.",
    ("library_documents", "status"): "Reading status: `to_read`, `reading` or `done`.",
    ("roadmaps", "epics"): "Epics with their months and status.",
    ("prototypes", "status"): "`draft` → `generating` → `ready`, or `error`.",
    ("prototype_files", "path"): "File path inside the prototype, e.g. `src/App.tsx`.",
    ("prototype_messages", "role"): "`user` or `assistant`.",
    ("copilot_messages", "user_id"): "Whose conversation it belongs to (empty for lines from before per-user logs).",
    ("copilot_messages", "role"): "`user` or `assistant`.",
    ("copilot_plans", "actions"): "Proposed Jira actions (create, comment, assign, transition).",
    ("copilot_plans", "status"): "`preview` until approved and run.",
    ("copilot_plans", "plan_hash"): "Hash of the previewed plan; a run must match it.",
    ("copilot_plans", "results"): "Outcome of each action after the run.",
    ("copilot_audit", "plan_json"): "Exact plan that was executed.",
}

# Integer columns that point at another table without a database foreign key.
LOGICAL_REFS = {
    ("repositories", "connection_id"): "connections.id",
    ("pm_insights", "run_id"): "runs.id",
    ("standups", "run_id"): "runs.id",
    ("codebase_snapshots", "repository_id"): "repositories.id",
    ("release_jobs", "repository_id"): "repositories.id",
    ("release_jobs", "pack_id"): "release_packs.id",
    ("marketing_campaigns", "feature_id"): "marketing_features.id",
    ("avatar_videos", "feature_id"): "marketing_features.id",
    ("competitor_signals", "competitor_id"): "competitors.id",
    ("pricing_snapshots", "competitor_id"): "competitors.id",
    ("market_signals", "watch_id"): "market_watches.id",
    ("copilot_messages", "plan_id"): "copilot_plans.id",
    ("copilot_audit", "plan_id"): "copilot_plans.id",
    ("llm_usage", "run_id"): "runs.id",
    ("runs", "parent_run_id"): "runs.id",
}


def type_name(col) -> str:
    t = col.type
    if isinstance(t, String) and not isinstance(t, Text):
        return f"varchar({t.length})" if t.length else "varchar"
    for cls, name in ((Text, "text"), (BigInteger, "bigint"), (Integer, "integer"), (Boolean, "boolean"), (DateTime, "timestamp"),
                      (Float, "float"), (JSON, "jsonb")):
        if isinstance(t, cls):
            return name
    return str(t).lower()


def default_text(col) -> str:
    if col.primary_key:
        return "auto"
    d = col.default
    if d is None:
        return ""
    arg = d.arg
    if callable(arg):
        name = getattr(arg, "__name__", "")
        if "utcnow" in name:
            return "now (UTC)"
        if name == "dict":
            return "`{}`"
        if name == "list":
            return "`[]`"
        return {"workspace_id": "current workspace", "owner_user_id": "current user"}.get(col.name, "computed")
    if isinstance(arg, bool):
        return f"`{str(arg).lower()}`"
    if isinstance(arg, str):
        return f"`\"{arg}\"`" if arg else "`\"\"`"
    return f"`{arg}`"


def keys_text(table, col) -> str:
    parts = []
    if col.primary_key:
        parts.append("PK")
    for fk in col.foreign_keys:
        ondelete = f", {fk.ondelete.lower()}" if fk.ondelete else ""
        parts.append(f"FK → `{fk.column.table.name}.{fk.column.name}`{ondelete}")
    ref = LOGICAL_REFS.get((table.name, col.name))
    if ref:
        parts.append(f"→ `{ref}`")
    if col.unique:
        parts.append("unique")
    if col.index and not col.primary_key:
        parts.append("indexed")
    return ", ".join(parts)


def esc(text: str) -> str:
    return text.replace("|", "\\|")


def table_section(table) -> list[str]:
    purpose, writers, readers = PURPOSE[table.name]
    scoped = "workspace_id" in table.columns
    lines = [f"### `{table.name}`", "", purpose, "",
             f"- **Written by:** {writers}",
             f"- **Read by:** {readers}",
             f"- **Scope:** {'per workspace (filtered automatically by `workspace_id`)' if scoped else 'platform-wide (no `workspace_id`)'}",
             "",
             "| Column | Type | Null | Default | Keys | Notes |",
             "| --- | --- | --- | --- | --- | --- |"]
    for col in sorted(table.columns, key=lambda c: (not c.primary_key, c.name == "workspace_id")):
        note = NOTES.get((table.name, col.name), "")
        if col.name == "workspace_id" and not note:
            note = "Owning workspace; rows are deleted with it."
        if col.name == "created_by_user_id" and not note:
            note = OWNER_NOTE
        if col.name == "owner_user_id" and not note:
            note = "The member this personal row belongs to (users.id); only they can read or change it."
        lines.append(f"| `{col.name}` | {type_name(col)} | {'yes' if col.nullable else 'no'} | {default_text(col)} | {keys_text(table, col)} | {esc(note)} |")
    extras = []
    for con in table.constraints:
        if con.__class__.__name__ == "UniqueConstraint" and len(con.columns) > 1:
            extras.append(f"- Unique together: `{', '.join(c.name for c in con.columns)}` (`{con.name}`)")
    for idx in sorted(table.indexes, key=lambda i: i.name or ""):
        if len(idx.columns) > 1 or (idx.name or "").startswith("uq_"):
            where = idx.dialect_options["postgresql"].get("where")
            kind = "Unique index" if idx.unique else "Index"
            cond = f" where `{where}`" if where is not None else ""
            extras.append(f"- {kind} `{idx.name}` on `{', '.join(c.name for c in idx.columns)}`{cond}")
    if extras:
        lines += ["", "**Constraints**", ""] + extras
    lines += ["", "[Back to the table list](#tables-at-a-glance)", ""]
    return lines


def first_sentence(text: str) -> str:
    return re.split(r"(?<=\.)\s", text, maxsplit=1)[0]


def main() -> None:
    tables = Base.metadata.tables
    listed = [name for _, _, names in GROUPS for name in names]
    missing, extra = sorted(set(tables) - set(listed)), sorted(set(listed) - set(tables))
    if missing or extra or set(listed) - set(PURPOSE):
        raise SystemExit(f"Update GROUPS/PURPOSE first. Missing: {missing}; unknown: {extra}")

    out = [
        "# Database schema",
        "",
        "Every table in the Loop database: what it holds, who writes and reads it, and its columns.",
        "",
        "- **Engine:** PostgreSQL in Docker (`db` service); SQLite for local tests.",
        "- **Source of truth:** `backend/app/models.py` (SQLAlchemy). Migrations are in `backend/alembic/versions/`.",
        f"- **Tables:** {len(tables)} application tables, plus `alembic_version` (the applied migration).",
        "- **Regenerate:** `backend/.venv/bin/python scripts/gen_schema_doc.py` (also writes `docs/database-tables.csv`).",
        "",
        "## How to read this document",
        "",
        "- **Workspaces are tenants.** Every table except `users`, `workspaces` and `memberships` has a `workspace_id`.",
        "  The ORM adds `workspace_id = <current workspace>` to every query on these tables (subqueries and counts included),",
        "  so code never filters by workspace by hand. Deleting a workspace deletes its rows (`ON DELETE CASCADE`).",
        "- **References between tables.** Child rows have real foreign keys and are deleted with their parent (prototype files,",
        "  snapshot modules, standup evaluations, Cliq correlations). Other references (`feature_id`, `pack_id`, ...) are plain",
        "  integers, shown as `→ table.column` in the *Keys* column.",
        "- **Ownership.** `created_by_user_id` / `user_id` record the signed-in user (or whoever started the job); empty for",
        "  background work and rows from before these columns.",
        "- **Timestamps** are naive UTC. Exceptions: `usage_daily.day` and the standup briefing windows use the workspace timezone.",
        "- **JSON columns** are `jsonb` on Postgres (key order is not kept). `{}` and `[]` are the defaults.",
        "- **Files are not in the database.** Generated files live under `/srv/data/workspaces/<slug>/`; rows store their paths",
        "  and Google Drive IDs, and `stored_files` lists those that reached Drive.",
        "- **Secrets** are only in `connections.secrets`, encrypted per workspace.",
        "- **Retention** (daily, `RETENTION_*`): operational and copied data expires (see each table); business data and the audit log stay.",
        "",
        "## Tables at a glance",
        "",
        "| Area | Table | What it holds |",
        "| --- | --- | --- |",
    ]
    rows = []
    for title, _, names in GROUPS:
        for i, name in enumerate(names):
            summary = first_sentence(PURPOSE[name][0])
            rows.append([title, name, summary.replace("`", "")])
            out.append(f"| {title if i == 0 else ''} | [`{name}`](#{name}) | {esc(summary)} |")
    out += [
        "",
        "## How the main tables connect",
        "",
        "```text",
        "users ──< memberships >── workspaces ──< every other table (workspace_id)",
        "",
        "repositories ──< codebase_snapshots ──< codebase_modules        (cascade)",
        "repositories ──< release_jobs ──> release_packs",
        "marketing_features ──< marketing_campaigns, avatar_videos",
        "runs (briefing-run) ──< standups ──< evaluations                (cascade)",
        "runs (briefing-run) ──< pm_insights",
        "jira_issues ──< correlations >── cliq_messages                  (cascade from the message)",
        "competitors ──< competitor_signals, pricing_snapshots",
        "market_watches ──< market_signals",
        "prototypes ──< prototype_files, prototype_messages              (cascade)",
        "copilot_plans ──< copilot_audit;  users ──< copilot_messages",
        "runs ──< runs (parent_run_id), llm_usage (run_id)",
        "campaigns / artifacts / release_jobs ──< stored_files            (owner_type + owner_ref)",
        "```",
        "",
        "`A ──< B` means one A has many B.",
        "",
    ]
    for title, intro, names in GROUPS:
        out += [f"## {title}", "", intro, ""]
        for name in names:
            out += table_section(tables[name])
    out += [
        "## `alembic_version`",
        "",
        "Alembic's bookkeeping table: one row with the migration the database is at.",
        "Run `make migrate` (or `python -m app migrate`) to apply new migrations; the API also migrates on start.",
        "",
        "---",
        "",
        "*Generated by `scripts/gen_schema_doc.py` from `backend/app/models.py`. Regenerate it in the same change as any model change.*",
        "",
    ]
    DOC.write_text("\n".join(out), encoding="utf-8")
    with CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Area", "Table", "What it holds"])
        writer.writerows(rows)
    print(f"wrote {DOC.relative_to(ROOT)} ({len(out)} lines) and {CSV.relative_to(ROOT)} ({len(rows)} tables)")


if __name__ == "__main__":
    main()
