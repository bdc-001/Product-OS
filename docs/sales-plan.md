# Sales section: plan

Sales is a deal-desk workflow in Loop, its own section next to Marketing. It reuses Loop's sign-in,
workspaces, roles, design system, connections and pagination. **Loop prepares outreach; a person sends it.**

## Visibility

`workspaces.sales_enabled` (default **on**). Only internal staff turn it off, from the internal
console (`PATCH /api/internal/workspaces/{id}`, audited), like marketing-only mode. When off, the Sales
API answers 404 (`app/sales_mode.py`), and the sidebar, command palette and Settings hide Sales.
Nothing is deleted.

## Settings, kept separate

- **Settings → Connections** groups integrations by area: *Shared* (AI models, Google Drive),
  *Marketing* (voice, video), *Sales* (HubSpot, Fireflies), *Product* (Jira, Cliq, Git). Sales
  connections are hidden when Sales is off.
- **Settings → Sales** holds the Sales configuration: which HubSpot pipeline and stages "Pull from
  HubSpot" reads, and the status of the Sales connections.

## Phases

| Phase | Scope |
|---|---|
| **1 (this release)** | Section, switch, settings. Opportunities (manual + HubSpot pull, with contacts and owner), deal page (details, contacts, interactions, tasks), Tasks (Today / Upcoming / Done). HubSpot private-app connection; Fireflies connection with a working test. |
| 2–6 | The deal desk (AC-4676): evidence store and recovery, deal understanding, outreach plans and Tasks, product knowledge and content library, interaction check / Improve / reminders. Plan, gaps and completion criteria: `docs/sales-deal-desk-plan.md`. |

## Phase 1 data

All tables are `WorkspaceScoped` (shared by the team, not personal).

- `sales_deals`: name, company, account_key, use_case, stage, owner_name, owner_email, milestone,
  notes, paused, archived, hubspot_deal_id (unique per workspace), hubspot (JSON snapshot), created_by_user_id.
- `sales_contacts`: deal_id (cascade), name, email, phone, role, linkedin, hubspot_contact_id.
- `sales_tasks`: deal_id (cascade), title, channel (email, whatsapp, call, internal), due_date, owner_name,
  status (open, done, skipped), body, note, completed_at, created_by_user_id.
- `sales_interactions`: deal_id (cascade), kind (note, call, meeting, email, reply), occurred_at, text,
  created_by_user_id.
- `sales_config`: one row per workspace: HubSpot pipeline id/label, stage ids, stage options.

## Phase 1 API (`/api/sales`, 404 when Sales is off)

| Method & path | Permission | Purpose |
|---|---|---|
| GET `/sales` | signed in | Counts per view, stages, owners, HubSpot/Fireflies status, config summary |
| GET `/sales/deals?view=active\|paused\|archived\|all&q=&stage=&owner=&updated=7\|30\|90&close=this_month\|this_quarter\|overdue\|none&sort=updated\|close_date\|amount\|company&offset=&limit=` | signed in | Paginated deals with next open task, counts, HubSpot amount, close date and last change |
| GET `/sales/deals/facets` (same filters, no sort) | signed in | Stage and owner choices with counts for the deals the other filters leave |
| POST `/sales/deals` | `sales.manage` | Create a deal (409 with `matches` when the company exists, unless `separate`) |
| GET `/sales/deals/{id}` | signed in | Deal with contacts, tasks, interactions |
| PATCH `/sales/deals/{id}` | `sales.manage` | Edit fields, stage, pause, archive |
| DELETE `/sales/deals/{id}` | `sales.admin` | Delete (body `{confirmation: "DELETE"}`) |
| POST `/sales/deals/{id}/contacts`, PATCH/DELETE `/sales/contacts/{id}` | `sales.manage` | Contacts |
| POST `/sales/deals/{id}/tasks`, PATCH/DELETE `/sales/tasks/{id}` | `sales.manage` | Tasks; PATCH `{status: done}` stamps completed_at |
| POST `/sales/deals/{id}/interactions` | `sales.manage` | Log a note, call, meeting or reply |
| GET `/sales/tasks?view=today\|upcoming\|done&mine=1&q=&offset=&limit=` | signed in | Task queue (today includes overdue) |
| GET `/sales/settings`, PUT `/sales/settings` | read / `sales.admin` | Sales configuration |
| GET `/sales/hubspot/schema` | `sales.admin` | Pipelines and stages from HubSpot |
| GET `/sales/hubspot/owners` | `sales.manage` | HubSpot owners for the Pull filter (`mine` = the signed-in member's) |
| POST `/sales/hubspot/preview` `{owner_id?, stage_id?, updated_days?, created_days?, close?, sort?}` | `sales.manage` | Deals in the saved pipeline/stages (or one of them), not yet imported, with amount, close date and last change. `updated_days`/`created_days` (7, 30, 90, 365), `close` (this_month, this_quarter, next_quarter, overdue) and `sort` (updated, close_date, amount, name) narrow the HubSpot search itself, so its 10,000 cap applies to what is left; larger matches are refused and added one stage, owner or period at a time |
| POST `/sales/hubspot/import` `{ids: [...≤25]}` | `sales.manage` | Import or refresh deals with their contacts and owner |

Members (salespeople) get `sales.manage`; admins and owners also get `sales.admin`.

## First-time setup (guided)

1. **Connect HubSpot** in Settings → Integrations (`?provider=hubspot`).
2. **Choose the pipeline and stages** in Settings → Sales. With HubSpot connected and no pipeline saved, the page reads
   the pipelines on open (a lone pipeline is preselected; "Reload from HubSpot" reads them again). After saving, the
   card offers **Pull deals now**, which opens Opportunities with the Pull dialog (`/sales?pull=1`).
3. **Pull deals.** Until steps 1–2 are done, an empty Opportunities list shows this checklist (members see "Ask an
   admin" for the admin steps); once set up, the empty list's main action is Pull from HubSpot.

Opportunities filters (search, stage, owner, last updated, close date) and sort run in SQL. Amount, close date and
HubSpot's last change live in the deal's `hubspot` JSON (`amount`, `close_date`, `last_modified`, written by the import
and the daily sync) and are read with JSON accessors (JSON_EXTRACT on SQLite, `->>` on Postgres); only plain numbers
are cast for the amount sort. "Last updated" is `sales_deals.updated_at`: edits in Loop, and the daily sync when the
stage, name, owner, amount or close date changed in HubSpot.
