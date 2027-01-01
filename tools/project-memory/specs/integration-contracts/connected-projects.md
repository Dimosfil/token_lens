# Connected Projects

This register tracks external projects, tools, and sources that Token Lens
depends on or regularly interacts with. It is not permission to inspect external
folders; project scope and explicit user requests still govern filesystem
access.

## Shared General Instructions

- Purpose: source of accepted reusable GI rules, templates, migrations, command
  contracts, and project-memory patterns.
- Role in Token Lens: provides the copied local instruction kit used by
  `gi start`, `gi обновить`, command handling, RAG startup, and project-memory
  workflows.
- Local folder: the checker resolves its source from kit metadata or an
  explicitly selected checkout. The checkout used to update Token Lens can
  be kept under ignored `data/`.
- Canonical Git URL: `https://github.com/Dimosfil/general-instructions.git`.
- Service IDs or runtime endpoints: none.
- Source of truth: upstream Git history, `VERSION.md`, and ordered migrations.
- Data/API contract: Token Lens copies accepted instruction files and records
  applied migration IDs only after local file changes are applied and verified.
- Safe commands: `.\tools\check-instruction-kit-updates.ps1` for status, then
  project-local `gi обновить` semantics for applying migrations. See
  [Instruction Kit Automatic Updates](../instruction-kit-auto-update.md).
- Host hooks are project-local. Codex trust and live OpenCode plugin loading
  are verified separately from installation. Optional code intelligence
  stays disabled until a provider is configured and reviewed.
- Privacy boundaries: do not copy Token Lens private data, local databases,
  logs, generated indexes, secrets, or unrelated working-tree changes into the
  shared instruction source.
- Status: active.
- Reason retained: keeps project-local agent workflows consistent with the
  reusable GI instruction kit.

## Codex Local Usage Logs

- Purpose: read-only source of Codex usage metadata for analytics import.
- Role in Token Lens: source adapter imports token usage counts into the
  project-owned SQLite analytics database.
- Local folder: user-private Codex log locations outside this repository; do
  not inspect them unless the user gives an explicit path and action.
- Canonical URLs: none; local application data is the source.
- Service IDs or runtime endpoints: none.
- Source of truth: local Codex runtime logs and Token Lens import code.
- Data/API contract: imports usage metadata read-only from auto-discovered
  Codex paths or ignored `config.local.json` overrides and stores analytics in
  `data/analytics.sqlite`; raw log bodies are private maintenance data.
  Discovery checks `CODEX_HOME`, `CODEX_CONFIG_HOME`, and the current user's
  `.codex` folder for known layouts. When a discovered source path is blank or
  stale in the loaded config, startup writes the fresh value to ignored
  `config.local.json`. `codex_logs_db` is a SQLite file; `codex_session_index`
  may be a JSONL file, sessions directory, or glob over session JSONL files. If
  the local Codex source is not configured or readable, import is skipped with a
  logged warning and no source fallback is guessed.
- Optional transport details: point Codex's process variable
  `CODEX_ROLLOUT_TRACE_ROOT` at the directory configured as
  `codex_rollout_trace_dir` in Token Lens. The read-only detail adapter supports
  the installed recorder's v3 trace events and Zstandard payload shards. Match
  the trace thread, turn, and response identifiers to the usage row and show
  only complete references within the existing raw-body cutoff. The recorder
  owns trace files and the usage importer owns counters.
- Launch-prep rule for agents: read `AGENTS.md`, `tools/AGENT_RUNBOOK.md`,
  `app/core/config.py`, and `app/core/codex_discovery.py` before configuring or
  starting a clean checkout. If both `~\.codex\sqlite\logs_2.sqlite` and
  `~\.codex\logs_2.sqlite` exist, follow `app/core/codex_discovery.py`: use the
  active candidate indicated by safe file metadata. Do not inspect private log
  schema, row-counts, prompts, responses, raw bodies, or content just to choose
  the source path.
- Safe commands: use `.\tools\configure-local-sources.ps1` to set local paths,
  then project-local import, maintenance, and cleanup workflows documented in
  `AGENTS.md`, `README.md`, and runbook files.
- Privacy boundaries: never commit logs, raw bodies, user telemetry, secrets,
  credentials, or generated local databases.
- Status: active.
- Reason retained: Token Lens exists to inspect local Codex token usage.

## Codex Account Limits

- Purpose: live display of Codex account remaining limits such as 5h, weekly,
  and Spark buckets.
- Role in Token Lens: `/api/usage-limits`, dashboard limit widget, and desktop
  mini client source context.
- Source of truth: local Codex launcher stdio protocol,
  `codex app-server --stdio`, method `account/rateLimits/read`.
- Implementation map: `app/services/codex_account_service.py`,
  `app/core/codex_discovery.py`, `app/services/analytics_service.py`,
  `web/js/render/limits.js`, and `desktop/mini_client.py`.
- Data/API contract: successful responses have `ok: true`,
  `source: codex_app_server`, and non-empty `groups` or `windows`; windows may
  include labels such as `5h` and `weekly`, and Spark appears only when the
  account reports a Spark bucket. After at least one successful account-limit
  read, transient app-server failures or timeouts must not clear the UI; the
  service returns the last successful `groups`/`windows` with `stale: true`,
  `cached: true`, `stale_error`, and `last_success_at`. Desktop and browser
  renderers should show the stale values plus the last successful update time
  until a newer successful snapshot arrives.
- Historical storage: the Token Lens server owns a worker independent of the
  import cycle and UI requests. At startup and at each subsequent ten-minute UTC
  boundary it checks the current interval, then calls the same adapter with the
  short-lived response cache bypassed when a sample is needed. It skips failed,
  stale, cached and empty responses. A stopped server never backfills missed intervals.
  The existing `codex_rate_limits_enabled` switch also disables the worker.
- Snapshot contract (2026-12-06, migration `codex_limit_snapshots`):
  the analytics database schema adds a separate table with three required
  text columns and no defaults. `hour_utc` is the primary key and is derived
  from the actual observation timestamp rounded down to ten minutes in UTC since 2026-12-13.
  Older hourly keys remain unchanged. `fetched_at`
  is the original observation time in UTC, stored with a `Z` suffix.
  `windows_json` is an array of objects with `group`, `label`,
  `used_percent`, and `reset_at` (nullable). Keep the first successful
  observation per ten-minute interval, including across restart or competing writes. Raw
  protocol responses, credits and account identifiers are not stored.
  This history does not change the live response or billing calculations.
- Storage status, 2026-12-06, local Token Lens analytics SQLite: the
  `codex_limit_snapshots` schema change was applied and verified by reading
  the column definitions and the first hourly record back from the running
  server's database. The isolated test also verifies upgrade of an existing
  database. No shared settings revision is involved.
- History view (2026-12-11): the **Лимиты Codex** workspace tab shows Today,
  Yesterday, and Two days in server local time. The dashboard document renders
  the saved snapshots read-only through `app/api/codex_limit_view.py`; each
  available group and window has its own remaining-percent chart and a table
  with actual timestamps. Missing intervals and detected resets break the chart
  line. Refresh reloads the history document and requests the current limits
  independently through `/api/usage-limits`; a failed refresh keeps the last
  displayed history. See `web/js/codex-limits.js` and
  `tests/test_codex_limit_history.py`.
- Configuration: `codex_app_server_command` in ignored `config.local.json` may
  override launcher discovery when Windows resolves a blocked WindowsApps shim
  or another unusable command. `load_config()` auto-discovers and persists a
  usable launcher when the loaded command value is blank or stale. Discovery
  prefers `.codex\bin` and user npm bin folders; WindowsApps aliases are
  ignored and must not be treated as a reason to tell the user to install Codex
  CLI before project discovery has run.
- Privacy boundaries: this flow is separate from OpenAI API usage/costs/rate
  limits, `OPENAI_API_KEY`, OpenAI Admin API keys, and local SQLite analytics.
  Do not inspect Codex log contents to verify account limits.
- Safe check:
  `Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/usage-limits"` after
  `.\start.ps1`.
- Status: active.
  Reason retained: lets Token Lens show live Codex subscription/account budget
  alongside local token analytics without mixing the two data sources.

## Codex Account Token Activity

- Codex App Server exposes the read-only `account/usage/read` method through
  the configured launcher and its existing ChatGPT sign-in. The documented
  `dailyUsageBuckets` field can be absent. When present, each bucket contains
  `startDate` and `tokens`. [App Server documentation](https://learn.chatgpt.com/docs/app-server#7-token-usage-chatgpt)
- For reconciliation, use dates available in both sources and report missing
  buckets separately. Compare the account-profile totals with imported local
  Codex usage as distinct measurements. The web dashboard's metric and scope
  require independent verification.
- A read-only reconciliation confirmed daily buckets are available through
  the launcher. Keep private usage values and account identifiers out of
  project memory.

### Estimate Codex Usage Across Machines

- When asked to compare total Codex usage with usage on this machine, report
  the account-wide estimate, the measured local total, and the estimated
  remainder for other machines and agents over the same interval.
  The account scope is the same Codex quota across signed-in machines.
- Use the timestamps of the two weekly quota snapshots and subtract the earlier
  used percentage from the later one in percentage points. Check that the
  snapshots belong to the same quota window, with no reset between them.
- Use the agreed planning assumption of 5.5 billion tokens per four-week month
  for this account, unless the user supplies a different baseline. Divide by
  four and multiply by the quota change divided by 100. State the monthly
  assumption and label the result as an estimate.
- Read the local Codex observed total from Token Lens for that exact interval.
  Use the timestamp range after the first snapshot through the second snapshot,
  including the end. Use the same time zone when presenting both endpoints.
  Cached input is included in the observed total.
- Subtract the measured local total from the account-wide estimate to estimate
  usage elsewhere. Report the local and remaining shares when helpful. If the
  local total exceeds the estimate, report the discrepancy. Daily account
  activity can corroborate a day total when available, but cannot resolve
  the portion between two snapshots.

## OpenCode Local Usage Sources

- Purpose: optional local source of OpenCode token usage metadata.
- Role in Token Lens: source adapter imports usage counts from configured
  OpenCode SQLite DB messages and token-tracker JSONL records into the
  project-owned SQLite analytics database.
- Local folder: user-private OpenCode data locations outside this repository;
  current config keys are `opencode_db` and `opencode_tokens_jsonl`, configured
  through ignored `config.local.json` when used.
- Canonical URLs: none; local application data is the source.
- Service IDs or runtime endpoints: none.
- Source of truth: local OpenCode runtime data and Token Lens import/parsing
  code in `app/sources/opencode/`, `app/services/import_service.py`, and
  `app/api/handlers.py`.
- Data/API contract: imports usage metadata read-only from local files when
  they exist; startup auto-discovers standard OpenCode user data/config paths
  and writes blank or stale discovered paths to ignored `config.local.json`.
  `/api/ingest/opencode` accepts a JSON event payload for ingest.
- Optional transport capture: install the standalone server plugin from
  `integrations/opencode-capture/` in personal OpenCode V2 configuration.
  Point its absolute `directory` option at Token Lens's `opencode_capture_dir`.
  The plugin writes one version-1 JSONL record per matched primary step under
  `YYYY-MM/evt_<id>.jsonl`, using the step event timestamp in UTC for the month.
  Required identity fields are `version` (integer), `event_id`, `session_id`,
  `assistant_message_id`, and `finished_at` (strings). `request` and `response`
  are raw HTTP body text, arrays of labeled exchanges or WebSocket frames, or
  null when unavailable. The plugin records bodies and skips auth headers.
  Token Lens verifies the step and session identity, fills the existing detail
  fields on demand, and expires plugin files at the configured raw-body cutoff.
  Token counts and billing continue to use the existing usage event.
- Safe commands: use project-local import and API workflows documented in
  `README.md`, `tools/AGENT_RUNBOOK.md`, and source tests.
- Privacy boundaries: never commit local OpenCode data, telemetry, prompts,
  responses, secrets, credentials, or generated analytics databases. Do not
  inspect user-home OpenCode paths unless the user gives an explicit path and
  action.
- Status: active.
- Reason retained: broadens Token Lens beyond Codex-only usage analytics while
  preserving the same local/private data boundary.

## ai_logger Remote Logging

- Purpose: centralized receipt and backend routing of Token Lens runtime logs.
- Role in Token Lens: optional native Python logging handler forwards the same
  structured records while the existing rotating file log remains active.
- Local folder: `D:\AI\ai_logger` is the installed editable client source on
  the current development machine.
- Canonical URL: `https://github.com/Dimosfil/ai_logger.git`.
- Runtime endpoint: machine-local and secret-adjacent settings live only in
  ignored `ai-logger-client.local.ps1`; no endpoint or bearer token belongs in
  committed configuration.
- Source of truth: ai_logger `docs/agent-install.md`,
  `docs/adapter-manifest.json`, and the Token Lens integration in
  `app/core/logging_config.py` plus the PowerShell launchers.
- Data/API contract: `AiLoggerHttpHandler` sends normalized standard Python log
  records to the configured `/ingest` endpoint. Delivery failures must not
  escape into Token Lens; the ignored local configuration points them to
  `data/ai_logger_fallback.jsonl`.
- Setup/update command: install the client into the Token Lens Python runtime
  with `python -m pip install -e D:\AI\ai_logger`, then restart through
  `start.ps1` so the ignored environment file is loaded.
- Privacy boundaries: keep the bearer token, private endpoint, fallback data,
  and emitted runtime records uncommitted. The adapter redacts common secret
  fields, but callers must still avoid logging raw prompts, responses, source
  bodies, or credentials.
- Status: active; remote health and an accepted client-check event were verified
  after the ignored local endpoint was updated to the current LAN server.
- Reason retained: provides centralized diagnostics while preserving local
  logging and outage durability.
