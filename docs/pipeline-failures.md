# Pipeline failures

How Loop handles errors in pipeline runs. Code: `backend/app/failures.py`. Tests: `backend/tests/test_failures.py`.

## The rule

- People see one short, polished message. It says what happened and, for a setup problem, what to fix. A button
  links to the setting that fixes it.
- People never see exception names, tracebacks, file paths, HTTP dumps or database text.
- The team gets the raw error. It is logged with its traceback, kept on the run (`runs.diagnostics`, never returned
  by the API) and posted to the team's chat (`ALERT_WEBHOOK_URL`, a Zoho Cliq channel).
- A pipeline should fail only for a reason the customer can fix (setup). Outside-service failures are retried.
  Anything else is a bug on our side and must reach the team.

## Three categories

| Category | Meaning | What people see | Retried | Team alert |
|---|---|---|---|---|
| `setup` | The workspace must set up or fix something | What to fix, plus a button to the setting | No | Only for watched pipelines (`ALERT_PIPELINES`), marked "Customer setup" |
| `service` | An outside service failed, was slow or was rate limited | "<Service> is not answering right now. Loop tries again automatically; saved work is kept." | Yes, up to 3 attempts in all, with a growing delay | Watched pipelines, when the last attempt fails |
| `platform` | Our side: a bug, the database, the disk | "Something went wrong on our side. Our team has been told and is looking into it; saved work is kept." | No | Always, for every pipeline, with the raw error and a trace. Also when the run completed but a part of it (a campaign, a window, a step) hit a bug |

## Every known scenario

### Setup (the customer fixes it)

| Code | Cause | Message points to |
|---|---|---|
| `ai_not_configured` | No AI provider, no Default model or no key | Settings → Connections → AI models |
| `key_rejected` | A provider answers 401/403 (AI, Cartesia, HeyGen, ElevenLabs, HubSpot, Fireflies, Google Calendar) | That connection |
| `no_credit` | 402, "insufficient_quota", "credit balance", "billing" | That connection |
| `model_unavailable` | The AI provider answers 404 for the chosen model | AI models |
| `model_refused` | The AI provider answers 400/404/422 to the request (a model that does not take this kind of task) | AI models |
| `provider_refused` | Cartesia, HeyGen or ElevenLabs refuse with their own reason (for example, a voice that no longer exists) | That connection; the provider's own words are shown |
| `not_ready` | A pipeline's required connection is missing (`PipelineNotReady`) | Connections |
| `no_brand_voice` | A film needs a voice role that is not set (`NoBrandVoice`) | Settings → Brand voices |
| `sheet_setup` | The Google Sheet tab or format is wrong (`SheetSetupError`, `SheetFormatError`) | Google connection |
| `google_access` | Google Drive, Sheets or Docs answer 403/404 (not shared with the service account) | Google connection |
| `google_credentials` | Google answers 401, or the service-account sign-in fails (`invalid_grant`, `RefreshError`) | Google connection |
| `branch_missing` | The product branch is not on the remote | Settings → Repositories |
| `repo_access` | Git authentication fails or the repository is not found | Settings → Repositories |
| `repo_not_synced` | The checkout does not exist yet, or it is not a git clone | Settings → Repositories |

### Outside service (retried)

| Code | Cause |
|---|---|
| `timeout` | A network timeout (httpx, socket, "timed out") |
| `provider_busy` | 429 or 5xx from an AI provider or another API |
| `google_busy` | 429 or 5xx from Google |
| `repo_unreachable` | The git host cannot be reached |
| `ai_output` | The AI's answer could not be parsed or validated after the client's own retries |
| `service` | Code raised `ServiceUnavailable` |

### Our side (the team fixes it)

| Code | Cause |
|---|---|
| `internal` | Any error no rule knows (a bug) |
| `database` | SQLAlchemy or psycopg errors |
| `disk_full` | No space left on device |
| `encryption_key` | The encryption key is missing on the server |
| `ai_request_too_large` | The AI provider says the request is too long (our prompt is too big) |

### Partial failures inside a run

Some runs keep going when one part fails. Each part gets its own polished message; the run alerts the team if a part
hit a bug.

- Campaigns: one content type can fail while the others finish (`marketing_manager.format_failure`). The campaign
  is `partial`, and Retry runs only the failed types. A Drive upload failure keeps the files in Loop.
- Discovery windows: a failed window is recorded (`MarketingScanFailure`) and retried on the next run
  (`window_failure`). After `MAX_WINDOW_FAILURES` it waits for an admin's review.
- Sync components: one repository or step can fail while the others run. The run says which step failed, by name
  (`refresh.STEP_NAMES`).

## How it is wired

- `failures.classify(exc)` returns a `Failure` (category, code, message, action, retryable, detail). Rules are
  functions registered with `@matcher`; the first one that answers wins. A wrapped error (`raise X from cause`,
  such as the AI client's final error) is judged by its cause when the cause says more.
- `failures.capture(exc, where)` classifies, logs with the traceback and keeps an incident for the current run.
  `errors.describe_error(exc)` is the same, returning only the message.
- `jobs.execute` collects the incidents of the run, stores them in `runs.diagnostics`, sets `runs.error` to the
  polished message and `result.failure` to `Failure.public()` (no detail). It requeues retryable failures.
- A guard (`failures.install_guard`, a `before_flush` listener) rewrites raw-looking text in every error column people
  read (`SAFE_TEXT`, `SAFE_JSON`). This is a safety net for error text built by hand; the raw text is kept as an
  incident.
- `jobs.run_detail` hides error and warning log lines from customers. Loop staff (support access, the internal
  workspace, `AUTH_MODE=local`) see them.
- `services/alerts.py` posts the alert: the cause's category, the message people saw, the run link, the raw errors
  and a short trace. Text is redacted (`error_detail`) and capped at 3,800 characters. One alert per pipeline and
  workspace per `ALERT_COOLDOWN_MINUTES`.
- The run drawer (`settings/pipelines/run-view.tsx`) shows the message, with a button to the setting for setup
  failures.

## Adding a case

1. If the code knows the cause, raise `failures.SetupRequired(message, code=..., action_label=..., action_href=...)`
   or `failures.ServiceUnavailable(who, detail)`.
2. For an error from a library, add a matcher in `failures.py`:

   ```python
   @matcher
   def _my_service(exc):
       if type(exc).__name__ != "MyServiceError":
           return None
       return Failure(SETUP, "my_key_rejected", "My service rejected the key. Check it in Settings → Connections.",
                      "Open My service", connection("my_service"))
   ```

3. Add a test in `tests/test_failures.py` and a row in this document.

Never put `str(exc)` or `type(exc).__name__` into text people read. Use `describe_error(exc)` or `capture(exc).message`.
