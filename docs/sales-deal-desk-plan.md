# Sales: deal desk, phases 2–6 (AC-4676)

The Sales section's phases 2–6, built on phase 1 (`docs/sales-plan.md`): evidence, deal understanding, outreach plans,
product knowledge and the content library, the interaction check, Improve and team reminders. Sales works per
workspace with no company-specific hardcodes (§3). Phase 2 refresh reads only the starting member's own accounts
(personal connections are theirs alone). **Loop prepares outreach; a person sends it.** No phase sends a customer
message.

Reused from Loop (ticket: "reuse workspace, auth, Drive/Sheet config and content generation"): workspaces, sign-in,
roles and module gates; connections store (HubSpot, Fireflies, Google Calendar, the workspace Google/Drive
connection for product sources); the worker, runs, schedules and failure classes; AI models (BYOK) and usage
metering; content rules (`content_rules.rules_text`: company, buyers, banned words) for every draft; the collateral
design system and PDF renderers for collateral; `stored_files` and storage cleanup; Bark email; pagination and
workspace time zone helpers.

## 1. What Loop has today

| Area | Built | Code |
|---|---|---|
| Section and switch | `workspaces.sales_enabled`, 404 when off, sidebar/palette/Settings hide Sales | `app/sales_mode.py`, `frontend/app/sales-mode.ts` |
| Opportunities | List with search, stage, owner, updated, close-date filters, SQL sort, paging; create (company-collision 409), edit, pause, archive, delete (typed DELETE) | `api/routers/sales.py`, `sales/page.tsx`, `deal-dialogs.tsx` |
| Deal page | Details, contacts, tasks, interactions; HubSpot snapshot | `sales/[id]/page.tsx`, `dialogs.tsx` |
| Tasks | Today (with overdue) / Upcoming / Done, My tasks, search | `sales/tasks/page.tsx` |
| HubSpot | Private-app key; Settings → Sales pipeline/stages; Pull dialog (owner, stage, period filters, 10,000 cap); import ≤25; daily sync refreshes, re-reads moved deals, auto-imports ≤200 | `services/hubspot.py`, `sales_sync.py` |
| Fireflies | Personal key; daily per member, last 14 days, logged once on the one deal matched by contact email or company domain | `services/fireflies.py`, `sales_matching.py` |
| Google Calendar | Personal OAuth (calendar.readonly, signed single-use state); daily per member, 14 days; skipped when Fireflies logged that call ±30 min | `services/google_calendar.py` |
| Pipelines | `sales-sync` (no AI) → `fireflies-sync` / `calendar-sync` per member | `pipelines/registry.py`, `tasks.py` |
| Data | `sales_deals`, `sales_contacts`, `sales_tasks`, `sales_interactions` (`external_id`), `sales_config` | `models.py`, migrations 0025, 0031, 0033 |
| Tests | 30 tests | `tests/test_sales.py`, `tests/test_google_calendar.py` |

## 2. What phases 2–6 add

| # | Feature | Before | Phase |
|---|---|---|---|
| 1 | Evidence store per deal: accepted / pending / retired sources with scope, provenance, original text | Only `sales_interactions` text; ambiguous meetings are dropped | 2 |
| 2 | Review of uncertain matches (confirm / reject a possible source) | None | 2 |
| 3 | Gmail recovery (read only, contact/company/title queries) | None | 2 |
| 4 | Per-deal recovery: Calendar 365 days back + 90 ahead, Calendar→Fireflies by meeting, HubSpot activities (notes, calls, meetings, emails) | Workspace-wide 14-day syncs only | 2 |
| 5 | Evidence upload (txt, md, docx, pdf, images, audio/video) with extraction and retry | None | 2 |
| 6 | "Prepare deal" run: ordered steps, resume, retry, stop, per-step status, issue log (EX tickets) | None | 3 |
| 7 | AI deal understanding: people (customer vs own team), 8 belief dimensions per stakeholder, timeline, thesis, risk, milestone, facts with verbatim quotes | None | 3 |
| 8 | Large-evidence digest (passage selection) | None | 3 |
| 9 | Outreach plan: batches of ≤5 external steps, 120-day window, touch budget, sender roles, drafts, conditions, dependencies, branches, evidence | Manual tasks only | 4 |
| 10 | Readiness checks, review snapshot, report sent / skipped / no reply, continuation, holds, opt-out, suppression list, global pause | None | 4 |
| 11 | Tasks: Needs attention, On hold, Done today, "Reviewed today", assignment precedence, cross-deal coordination | Three plain views | 4 |
| 12 | Product knowledge index from Drive roots, lexical retrieval into plans | None | 5 |
| 13 | Content library (folders, assets, approval, external sharing, review date) and attachments | None | 5 |
| 14 | Collateral PDFs | None (Loop has the design system and PDF renderers) | 5 |
| 15 | Interaction check (change detection; keep plan when nothing changed) | None | 6 |
| 16 | Improve (objections and knowledge gaps, both scores ≥80, verbatim proof) | None | 6 |
| 17 | Team reminders (email, WhatsApp) with preview, one-per-day, cooldowns | None | 6 |
| 18 | Account and stakeholder web research | None | 6 (optional) |
| 19 | HubSpot webhooks service | Daily sync + Pull cover it | Not planned |

## 3. Rules for the port (every phase)

1. **Relational data, not JSON blobs.** A simpler design would keep each deal as one JSON record (with a 256 KB overflow to a
   bucket). Loop uses real tables with foreign keys (`ON DELETE CASCADE`), `WorkspaceScoped`, composite
   `(workspace_id, …)` indexes and pagination. Large text (transcripts) goes to workspace files, not rows.
2. **Server-side work.** Work never advances from browser ticks: Loop uses its worker: each preparation is a `runs`
   row (`sales-prepare:d<deal id>`, one active per kind by `uq_runs_one_active_per_kind`), with heartbeat leases,
   `RunCancelled` for Stop, step results and `app/failures.py` classes (setup / service / platform). Closing the tab
   never stops work; Stop does.
3. **Optimistic concurrency.** `sales_deals.revision` (integer). Every plan or action write sends the revision it read;
   a mismatch answers 409 "changed by someone else". A run checks the revision before it saves a step.
4. **No company, country or model in code.** The vendor belief dimension is "Our company" (labelled with the
   workspace's company name). Times use the workspace zone (`time_window.tz()`); the 10:00 due time is the
   workspace's own (Settings → Sales). "Internal people" are `sales_sync.team_domains`. PDFs use the collateral design
   system. Sender role labels and owners are Settings → Sales data. Guard tests (`test_no_company_names.py`) cover
   all new files.
5. **AI is the workspace's own.** A new **Sales** row in AI models → Routing (`route_key_for("sales_*")`, empty = Default).
   Every AI step requires `llm`; `sales-sync` stays AI-free. Model output is validated in code: source ids exist,
   quotes are verbatim substrings, enums, word limits; one repair call with the problems, then the step fails. Source
   text is sent as untrusted evidence, never instructions.
6. **Evidence is conservative.** A shared domain, a calendar invite, an empty search or a provider failure never
   proves anything. Possible matches wait for a person. Coverage (what was searched, what failed) is stored and shown.
7. **Security.** Read-only provider scopes; secrets only in connections; `error_detail` on every user-visible error;
   uploads checked by bytes and capped; extracted HTML stripped; no URL fetched without `fetch_public`.
8. **Permissions.** View on `sales.opportunities` reads; `sales.manage` prepares, edits plans, reports outcomes;
   `sales.admin` sets Settings → Sales, suppressions, global pause, knowledge roots, reminders, deletes.
9. **Each phase ships alone**, with its migration, `test_migrations.py` data test, `gen_schema_doc.py`, CLAUDE.md
   and this doc updated, and the full backend and frontend test suites green.

Migration numbers: `main` is at 0053; the uncommitted film work uses 0054–0057. Sales migrations take the next free
number at the time each phase merges.

## 4. Phases

### Phase 2 — Evidence store and recovery

**Goal.** Every deal has one trustworthy list of customer evidence, with uncertain matches waiting for review.

Data:
- `sales_sources`: deal_id, provider (`calendar`, `fireflies`, `gmail`, `hubspot`, `upload`, `note`), external_id
  (unique per deal), kind (transcript, email, meeting, crm_activity, document, note), title, occurred_at,
  participants (JSON), direction (inbound / outbound / unknown), status (`accepted`, `pending`, `rejected`,
  `retired`), match_reason, confirmed_by_user_id, retired_reason, text_path (workspace file) + text_chars +
  text_hash, created_by_user_id. Index `(workspace_id, deal_id, status, occurred_at)`.
- `sales_recovery`: deal_id, provider, status, searched (queries, window, counts), coverage (complete, warnings),
  last_run_id, next_check_at, finished_at.
- `sales_meeting_checks`: deal_id, meeting_key (iCalUID|start), fingerprint, status (found / not_found /
  unavailable), next_check_at (6 h if the meeting ended <24 h ago, else 24 h).
- `sales_interactions` stays the visible timeline; an accepted source writes one interaction (linked by
  `external_id`), so the existing deal page keeps working.
- Migration moves existing Fireflies/Calendar interactions into `sales_sources` as `accepted`.

Recovery (per deal, inside a `sales-recover:d<id>` run, also step 1–4 of Phase 3's run):
- **Calendar**: the member's Google grant; 365 days back to 90 ahead; keep events by attendee email, company, contact
  name; practice/internal-only meetings to review; cancelled events retire their sources. An invite is a meeting
  record, never conversation evidence.
- **Fireflies by meeting**: only for past, non-cancelled Calendar meetings with an outside attendee; match within
  [start − 30 min, end] by participant email or equal normalised title (≥6 chars); ≤8 meetings per pass; cooldown
  table above; full transcript stored once. Keep the existing 14-day sync as the daily discovery path.
- **Gmail** (new personal OAuth scope `gmail.readonly`, see decision D1): up to 3 queries (participants ≤20 emails +
  names; company/deal names/phones; meeting titles ≤4), 30 results each, deduplicated, plain text ≤40,000 chars,
  attachments ignored, SENT = outbound.
- **HubSpot activities**: notes, calls, meetings, emails associated with the deal only (text ≤80,000 chars).
- **Scope rule** (`sales_matching` grows): accepted only when a participant email is one of the deal's contacts, or a
  person confirmed it; a company/domain-only or multi-deal match is `pending`. New clues (emails, names, titles)
  from one provider re-search an earlier provider at most twice per run.
- **Uploads**: txt, md, docx, pdf (text layer, ≤40 pages), png/jpg/webp (vision model), mp3/m4a/wav/mp4/webm (the
  workspace's speech-to-text connection). ≤20 MB; images/pdf/docx ≤8 MB; txt/md ≤200 KB; text ≤200,000 chars. The
  original file is kept, extraction can be retried without upload.
- **Also in this phase:** Opportunities grid/rows switch (saved per member); CRM metadata panel on the deal (deal,
  owner, contacts, last sync); deletion tombstone (`sales_deleted_deals`: a deleted HubSpot deal is not re-imported by
  the daily sync until someone pulls it again); Fireflies request budget (Settings → Sales: plan free 50/day, pro
  500/day, business paced at 48/min; 429 backoff; the next eligible time is shown, never reset to look healthy).

API: `GET /sales/deals/{id}/sources?status=&provider=` (paged), `POST /sales/sources/{id}/confirm|reject`,
`POST /sales/deals/{id}/recover {providers?}`, `POST /sales/deals/{id}/uploads`, `POST /sales/uploads/{id}/retry`,
`GET /sales/deals/{id}/recovery` (per-provider status, coverage, queries).

UI: deal page tab **Sources** (accepted / to review / retired, original text viewer, Confirm / Not this deal);
"Refresh sources" button with provider cards (last sync, searched, found, warnings); Upload evidence dialog; Settings →
Connections → Personal gets Gmail.

**Done when:**
- [ ] A deal's Calendar, Fireflies, Gmail and HubSpot evidence is recovered by one "Refresh sources" run that survives a
      closed browser and can be stopped.
- [ ] A meeting or email that fits two deals, or only a company domain, is `pending` and visible in "To review"; it
      never reaches AI until confirmed.
- [ ] Running the refresh twice adds nothing new (external_id unique); a cancelled meeting retires its source.
- [ ] Each provider card shows queries, window, counts and failures; a failed provider never blocks the others.
- [ ] All 15 upload types extract or fail with a clear reason; oversize/forged files are refused by their bytes.
- [ ] Existing Fireflies/Calendar interactions are migrated; the daily `sales-sync` still needs no AI.
- [ ] Tests: matching and scope (two deals, shared domain, internal attendees), cooldowns, dedupe, Gmail parsing
      (HTML-only, multipart), upload limits, tenancy, permissions; Postgres migration test.

### Phase 3 — Deal understanding

**Goal.** One click turns a deal's evidence into a checked, versioned assessment a salesperson can trust.

Data:
- `sales_assessments` (versioned per deal): thesis, milestone, risk, commercials, relationship_state, model,
  evidence_hash, status (`draft`, `accepted`, `stale`), created_at.
- `sales_people`: deal_id, name, affiliation (customer / partner / own team / unknown), role, buying_role, identity
  (`unconfirmed`, `owner-confirmed`, `source-verified`), email, phone, linkedin, priorities, concerns, restrictions,
  relationship_owner, evidence ids; contacts link by email. Person edits by people are never overwritten by AI.
- `sales_beliefs`: assessment_id, person_id, dimension (Problem, Solution, Our company, Quality, Deployment, Business
  case, Organisational alignment, Urgency), state (strong / partial / weak / unknown / not applicable), confidence,
  missing, contradiction, intervention, evidence ids.
- `sales_facts` / `sales_timeline`: text, category (explicit evidence, user context, external, inference, unknown,
  conflicting), source_id + verbatim quote, date.
- `sales_issues`: deal_id, step, fingerprint (message with times, ids and long numbers masked), ticket `EX-xxxx`,
  occurrences, attempts (last 20), retryable, state open/resolved. A later success of the step resolves it.

Run `sales-prepare:d<id>` (steps, each saved; resume skips unchanged steps by input signature):
`recover` (Phase 2) → `history` (evidence digest: whole text under 120,000 chars, else 60,000-char slices with
≤12 selected passages each, cached by hash) → `understand` (assessment only) → `analyze` (Phase 4 plan).
Steps `history` onward need at least one accepted conversation source (meeting transcript, email, upload or note);
HubSpot alone or invites alone stop with the setup message "Add a conversation first". Retries: 3 attempts
(0, 10 s, 30 s) for service failures; setup failures are not retried.

API: `POST /sales/deals/{id}/prepare {mode: all|resume|customer|plan}`, `POST .../prepare/stop`,
`GET /sales/deals/{id}/assessment`, `PATCH /sales/people/{id}`, `POST /sales/assessments/{id}/accept`,
`GET /sales/issues` (paged, admin).
Also: Pull from HubSpot selects up to 100 deals and imports them in a background run (25 per call today), with
"Import & prepare" that queues a preparation per new deal (one at a time per workspace, fair order).

UI: deal header "Prepare deal" with four stages (Recover context, Understand, Deal details, Prepare outreach) and
live step status; **Deal details** tab (milestone, thesis, risk, commercials, people split customer / own team,
belief grid per person, timeline with source links that open the quoted passage); Settings → Sales → Issues.

**Done when:**
- [ ] Prepare runs on the worker, resumes after a restart, Stop prevents any later write, two clicks never start two runs.
- [ ] Every fact, belief (not unknown), person and timeline row cites an accepted source of this deal; every quote is
      found verbatim in that source, else the output is repaired once, then the step fails with an issue ticket.
- [ ] Own-team people never appear as buyers; a named person is never marked an authorised buyer without evidence.
- [ ] A 500,000-character transcript set completes through the digest path; a resumed run reuses saved digests.
- [ ] Without AI models the button shows the setup notice (409 `ai_not_configured`); the run never starts.
- [ ] Manual edits to people survive a re-run; new evidence marks the assessment `stale`.
- [ ] Tests: validation (bad id, invented quote, missing dimension), digest slicing, resume signatures, issue
      fingerprint and resolve, stop fencing, revision conflict; live-model test kept opt-in.

### Phase 4 — Outreach plans and Tasks

**Goal.** A deal has a short, evidence-backed plan of the next steps; the team works it from Tasks and reports what
really happened.

Data:
- `sales_config` gains plan defaults: horizon_days (7–180, default 120), max_touches (1–24, default 24),
  batch_size (5), due_time (workspace local), sender roles (Salesperson, Founder, Marketing: the ticket's names as defaults; a workspace may relabel them and names the people),
  marketing email / WhatsApp, marketing_permission, founder_enabled, global_pause, signature.
- `sales_plans`: deal_id, version, batch_number, start/end date, decision brief (JSON), reason, assessment_id,
  status (active / superseded).
- `sales_tasks` becomes the action table (keeps its rows): + plan_id, kind (external / internal), channel, sender_role,
  sender, recipient (name, email, phone), cc, subject, body, cta, purpose, topic_type, content_approach, day,
  trigger (planned / no_response / after_reply / internal), conditions, do_not_send, dependencies, branches,
  confirmed flags, evidence ids, attachment ids, approval snapshot (version, by, at), hold_reason, reported text,
  status (`draft`, `reviewed`, `held`, `superseded`, `done`, `sent`, `skipped`). Manual tasks stay valid.
- `sales_outcomes`: deal_id, task_id, type (reply, conversation, no_response, sent, complete, skipped, defer,
  opt_out, rejected), note, occurred_at (≤60 s in the future), review_date, created_by.
- `sales_suppressions`: value (account key, email or phone), reason, created_by.
- `sales_attention_reviews`: task/deal fingerprint, reviewed_on, by (the "Reviewed today" acknowledgement).

Rules:
- ≤5 external steps per batch (Marketing counts); personal budget = max_touches − reported non-Marketing sends in the
  window; past or out-of-window days are dropped; paused / stopped / won / lost deals get internal work only.
- A batch review task follows 3 days after the last external step; at the window end an internal "park, qualify or
  close" decision. Silence never closes a deal and a batch never extends itself.
- Continue: all current-batch external steps reported sent or skipped and "no reply" confirmed, in one
  revision-checked save; a reply goes to the interaction flow instead.
- Outcomes: defer needs a review date (pauses); opt-out / rejected stop the deal and opt-out adds a suppression; a reply
  or conversation adds a source, marks the assessment stale and holds pending steps.
- Readiness (blocks "Mark reviewed" and "Copy"): global pause, paused, archived, suppressed, empty message, missing
  or unconfirmed recipient, bad email / E.164 number, unconfirmed conditions or dependencies, stale plan, future or
  passed date, trigger not met, missing Marketing sender or permission, founder disabled, "attached" in text with no
  eligible attachment, coordination warning not confirmed.
- Coordination: other open deals with the same account key or a shared contact; same-day touches to the same
  account or recipient warn (≤3 warnings).
- The model's draft never fills `to` with an address that is not a known person's; cc is always empty; no
  "attached/enclosed" without an attachment; a hold note is added instead.
- Tasks buckets: Today (≤ today), Needs attention (failed run, stale plan, finished batch, ended window, pending
  review, unprepared), Upcoming (7 days), On hold, Done today. Priority: customer request, overdue internal,
  customer response, milestone support, others. Assignment: action owner email → unique owner name → role
  (Founder/Marketing stay unassigned) → deal owner email → HubSpot owner → deal owner name.

API: `GET/PUT /sales/deals/{id}/plan-settings`, `POST /sales/deals/{id}/plan {mode: replace|next_batch|replan}`,
`PATCH /sales/tasks/{id}` (edit copy, recipient, confirmations; with revision), `POST /sales/tasks/{id}/events
{review|snooze|skip|copied|reported_sent|complete}`, `POST /sales/deals/{id}/outcomes`,
`POST /sales/deals/{id}/continue {updates, confirm_no_reply}`, `GET/POST/DELETE /sales/suppressions`,
`GET /sales/tasks?view=today|attention|upcoming|hold|done_today&mine=&role=&owner=&q=` (paged).

UI: **Outreach plan** tab (batch steps with date, sender, channel, recipient, draft, CTA, conditions, do-not-send,
evidence; edit, review, copy, report sent / skipped; history of done and superseded steps with original text;
Continue dialog); Tasks page with the five buckets, filters, expandable rows and "Reviewed today" (undo); Settings →
Sales → Outreach (defaults, roles, signature, global pause, suppressions).
WhatsApp steps open a `wa.me` hand-off link with the draft (the person sends it; opening is logged, never "sent").

**Done when:**
- [ ] A prepared deal gets a plan with ≤5 external steps inside its window and budget; a re-run with no change keeps it.
- [ ] Every readiness reason above blocks review/copy with its message; "send" does not exist anywhere.
- [ ] Reporting sent keeps the exact text; superseded and done steps stay visible and read-only.
- [ ] Continue refuses an unaccounted batch, a stopped deal, an ended window and a stale revision.
- [ ] Opt-out stops the deal and suppresses the account on every other deal; global pause blocks all readiness.
- [ ] Tasks buckets, priority and assignment match the rules at 150 deals, in the workspace zone, paged in SQL.
- [ ] Existing manual tasks keep working unchanged.
- [ ] Tests: scheduling (window, leap day, zone boundary, budget, roles), readiness matrix, continuation, outcomes,
      coordination, buckets and assignment, revision conflicts.

### Phase 5 — Product knowledge and content library

**Goal.** Plans use the company's real product material, and only approved files are ever attached.

Data:
- `sales_knowledge_roots` (Settings → Sales: Drive folder or file ids with a category), `sales_knowledge_files`
  (drive id, version, mime, status: indexed / unsupported / too_large / failed / removed, error), and
  `sales_knowledge_chunks` (file, version, ordinal, locator, body ≤4,000 chars, stride 3,800, `tsvector` + GIN on
  Postgres; FTS5 or LIKE on SQLite tests).
- `sales_folders` (deal folders derived, shared, custom, nested) and `sales_assets` (title, file, deal, owner, status
  draft / approved, sharing internal / external, review_date, version, revision); files in workspace storage,
  mirrored in `stored_files` when uploaded to Drive (cleanup rules apply).

Work:
- `sales-knowledge` run (admin "Refresh product sources"; optional schedule): crawl roots with the workspace's Google
  connection (folders, shortcuts, Docs incl. tabs, Slides with notes, Sheets 200×26 windows, PDF text with model
  OCR for pages under 30 characters, txt/md/csv), ≤32 MB per file, cursors saved, a changed file replaces its chunks
  only when complete, unseen files removed only after a clean crawl.
- Retrieval: ≤32 terms from the assessment (company, use case, thesis, risk, milestone, roles, concerns, beliefs) +
  the workspace's own synonym list (data, not code); body hit +1, title hit +3; top 36 passages plus the 2 newest per
  category; passed to `analyze` as product evidence (never as customer evidence).
- Library: upload PDF / DOCX / TXT / MD ≤10 MB into a folder; approve, set sharing and review date; download with
  safe file names and `no-store`. Plan attachments only from eligible assets (approved, external, review date ≥ today).
- Collateral the plan proposes is rendered as a draft internal PDF with the collateral design system.

**Done when:**
- [ ] A refresh of a 30-file, 45-page-per-file root finishes across worker restarts and reports every unsupported,
      oversize or failed file.
- [ ] A plan's product claims cite library passages; a passage never counts as customer evidence.
- [ ] An attachment that is draft, internal or past its review date fails readiness.
- [ ] Generated collateral uses the workspace design system; no colour or font in code.
- [ ] Tests: crawl paging and resume, versions, removal rule, ranking, eligibility, upload checks, download headers.

### Phase 6 — Interaction check, Improve, team reminders

**Goal.** Deals stay current without noise, the team learns from real objections, and people get one useful nudge a day.

- **Interaction check** (`sales-check:d<id>`; manual button, and an optional daily schedule in Settings → Pipelines,
  new in Loop): Calendar, Fireflies, Gmail; compare a hash of each accepted source; classify changes
  (customer, own outbound, uncertain); no customer change = keep the plan (states `unchanged`, `activity_only`,
  `incomplete`); a customer change re-runs understand → plan (`kept`, `updated`, `failed`). New outbound email clears
  review confirmations of pending steps.
- **Improve** page (Sales group): gaps from the latest assessments; shown only when both scores ≥80, unresolved, later
  evidence checked, need and answer proof are verbatim quotes (≥12 chars) from customer sources; hidden when newer
  evidence arrives or the deal is archived; "Create learning note" / "Create collateral" (idempotent per deal,
  assessment and item) → draft internal PDF in the library.
- **Team reminders** (Settings → Sales → Reminders, admin): recipients (≤30, owner, email, WhatsApp, preferred
  channel, snooze 0/24/72/168 h); digest of due and attention items (≤12, deep links, workspace name in the subject);
  rules: weekdays and work hours in the workspace zone, one per person per day across channels, same work twice in
  72 h waits, WhatsApp escalation after 2+ days overdue, uncertain deliveries held until resolved. Email through
  Bark (template `sales-reminder`), WhatsApp through a new workspace connection (Meta Cloud API: phone number id,
  token, approved template, language). Sent by the scheduler , with preview and manual
  send kept.
- **Optional research** (only with a provider that offers web search): account brief (≤500 words, ≤3 cited sources)
  and stakeholder matching (grounded LinkedIn `/in/` link only when the source shows it; ambiguous stays ambiguous).
- **Export**: admins download the workspace's Sales data as JSON (deals, contacts, sources metadata, assessments,
  plans, tasks, outcomes; no secrets, no file bytes), audited.

**Done when:**
- [ ] A check with no new customer evidence never changes the plan; a new reply updates it once.
- [ ] Improve shows nothing below 80/80 or without verbatim proof; generation twice returns one asset.
- [ ] A recipient gets at most one reminder a day, none on weekends or outside hours, none while a delivery is uncertain.
- [ ] No reminder ever goes to a customer contact.
- [ ] Tests: change classification, Improve thresholds (79 out, 80 in), reminder policy matrix, idempotency, Meta
      payload, redaction.

## 5. Decisions needed

| # | Question | Recommendation |
|---|---|---|
| D1 | **Agreed: option A.** Gmail read access. `gmail.readonly` is a Google *restricted* scope: a public app needs Google verification and a yearly security assessment (CASA). | Let each workspace use **its own Google OAuth client** (an Internal app in their Google Workspace needs no verification). Keep Loop's platform client for Calendar. Start the CASA process only if many customers ask. |
| D2 | Phase order | 2 → 3 → 4 → 5 → 6 (all in AC-4676). Ship each phase to dev for review; merge per phase. |
| D3 | AI model group | **Agreed**: a new **Sales** row in Settings → Connections → AI models → Routing, next to Default, Prototypes, Docs and Marketing (`ROUTE_KEYS` + `route_key_for("sales_*")`); empty = Default. No new provider or connection. |
| D4 | Sender roles | Salesperson, Founder, Marketing (the ticket's names) as defaults; a workspace may relabel them. |
| D5 | Reminder email | **Agreed**: Bark (Loop's mail service), template `sales-reminder`. |

## 6. Size

| Phase | Backend | Frontend | Estimate |
|---|---|---|---|
| 2 | 3 tables, Gmail client + OAuth, recovery engine, uploads/extraction | Sources tab, review, upload, provider cards | Large |
| 3 | 5 tables, run engine, digest, assessment + validation, issue log | Prepare control, Deal details tab | Large |
| 4 | 4 tables + task columns, scheduler, readiness, outcomes, buckets | Plan tab, Tasks rebuild, Outreach settings | Largest |
| 5 | 5 tables, Drive crawler + readers, FTS, library | Library page, Knowledge settings | Large |
| 6 | Check engine, Improve, reminders + WhatsApp connection | Improve page, Reminders settings | Medium |
