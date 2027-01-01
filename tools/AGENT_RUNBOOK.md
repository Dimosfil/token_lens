# Agent Runbook

Every command should be copy-pasteable from the project root.

## Install

```powershell
# Uses the system/local Python environment. No dependency manifest is currently present.
```

## Prepare Local Source Config

Run this before a first launch from a new checkout/root, before diagnosing
`0` imported rows, or whenever `config.local.json` is missing:

```powershell
python -c "from app.core.config import load_config; print(load_config())"
```

Expected result:

- `config.local.json` is created or updated when Codex/OpenCode source paths are
  blank or stale.
- Existing readable values in `config.local.json` are preserved.
- The app does not need committed machine-specific paths in `config.json`.

Source-of-truth files for this behavior:

```text
app/core/config.py
app/core/codex_discovery.py
README.md
```

Do not manually choose between multiple Codex SQLite candidates by querying
private log contents. The active-file selection in
`app/core/codex_discovery.py` is the contract:

```text
1. Prefer ~\.codex\sqlite\logs_2.sqlite when it is the active candidate.
2. Use ~\.codex\logs_2.sqlite when safe file metadata shows it is the active
   updated source.
```

Checking path existence and file metadata is enough for configuration. Do not
run schema, row-count, prompt, response, raw-body, or content-inspection queries
against user-private Codex/OpenCode files just to prepare startup.

`load_config()` reads portable `config.json`, overlays readable local values,
and discovers blank or stale sources. Codex discovery checks `CODEX_HOME`,
`CODEX_CONFIG_HOME`, and the current user's `.codex` folder. Session names
come from `sessions` when present and otherwise from `session_index.jsonl`.
OpenCode discovery checks standard user data/config locations for
`opencode.db` and `logs/token-tracker/tokens.jsonl`. Discovered replacements
are saved in ignored `config.local.json`. Both source adapters read their
private input files read-only.

The interactive equivalent is:

```powershell
.\tools\configure-local-sources.ps1
```

Accept the suggested values unless the user explicitly gives a different local
source path.

## Weekly token calibration

For the local report, use the configured server URL. The report reads the
analytics database only. It never replaces a live account-limit check.

```powershell
$report = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/codex-limit-analytics?limit=5'
$report.coverage
$report.summary
$report.solo
python -m unittest tests.test_weekly_intervals tests.test_weekly_api tests.test_codex_limit_history
node --test tests/test_limit_analytics_ui.mjs
```

Check the latest live timestamp and cadence after an import. Verify mode
changes in an isolated database. Do not mark the user's activity solo for
a test. A pending interval needs a successful Codex import starting at or
after its end. Check /api/import-status for delays. To stop the new worker
while retaining ten-minute history, set codex_weekly_analytics_enabled to
false in ignored config.local.json and restart. Keep all four tables.

When diagnosing a gap, compare consecutive weekly observation timestamps,
cadences, reset boundaries and balances with import times. Check the server
log for "Slow Codex limit read", "Limit read skipped", "SQLite busy" and
"Weekly Codex writes resumed". Wait for pending writes before restarting.
Never fill missing timestamps by copying a cached response.

## Verify Codex Account Limits

Use this section for Codex limit reports and verification.

For “дай мне лиммиты за сутки”, “лимиты за сутки” or equivalent requests,
include a time-series chart directly in the reply. A table alone is insufficient.
Use the trailing 24 hours unless the user specifies another interval.
The requested interval describes the chart, not a separate daily quota.

- Use the saved observations in the local Token Lens limit history widget
  (today and yesterday), filtered by timestamp. Check the current reading
  separately via `/api/usage-limits`.
- Label local time, time zone and remaining percentage. Identify each limit
  window separately. Break lines at resets and missing samples. Mark confirmed
  resets and distinguish unexplained increases.
- If history is incomplete, show available points and describe gaps. If there
  are no observations, say so and provide any available current reading.
  Never invent a trend from a single reading.

**Personal usage since the weekly reset**

Always include both estimates below alongside the chart without waiting for
a follow-up. Report the reset and cutoff in local time, team usage, remaining
weekly allowance and local Codex token total. Label personal results as
estimates. The account percentage covers the whole team.

Use the full interval from the latest weekly reset to the reporting cutoff,
even when the reset falls outside the chart. Verify the reset from history
or the weekly schedule (next reset minus the reported window duration for
a stable cycle). Label inferred times. Use a common cutoff with complete
local coverage and a fresh account observation. Identify any newer live
reading separately. If the boundary is unknown, explain the missing evidence.

For local activity use `/api/summary` and `/api/turns` with `source=codex`,
`range=custom` and inclusive Unix-second `start_ts` and `end_ts`. Check import
freshness. Split ranges returning 500 calls into disjoint smaller ranges
and reconcile count and total tokens against the summary before inferring
inactivity. Treat local calls as the user's activity proxy.

1. **Activity estimate.** Compare consecutive weekly observations with
   local call timestamps. Start at zero used at the reset. For intervals
   with no calls (after the previous sample through the current sample),
   sum the increase in team usage in percentage points and divide by total
   idle hours. Multiply this background rate by all elapsed hours since
   reset. Subtract the result from team usage since reset to estimate the
   user's percentage points of the weekly allowance. Also show the user's
   share of team consumption as 100 × personal points / team points when
   team usage is positive. State the constant-background assumption and
   idle duration. Exclude gaps and unexplained reversals from the rate.
   If coverage is insufficient, there is no idle time or the result falls
   outside zero to team usage, report the estimate as unreliable and why.
2. **Token budget estimate.** Use the user's working assumption of
   5,500,000,000 tokens per month unless updated. Divide by the number of
   calendar days in the reset month and multiply by seven. Show this weekly
   budget and 100 × local `total_tokens` since reset / weekly budget.
   Count cached input once at the same weight as other tokens. This is a
   planning estimate, not a measured Codex charge or a share of team usage.

Keep the two denominators explicit. Never average the estimates. If one
cannot be calculated, keep its label and reason and provide the other
whenever possible. Do not silently substitute the last 24 hours for the
period since reset.

Important distinction:

- Codex 5h/weekly/Spark limits come from `codex app-server --stdio`.
- They do not come from `OPENAI_API_KEY`, OpenAI Admin API, OpenAI usage/costs
  endpoints, or `data\analytics.sqlite`.
- OpenAI API usage/costs/rate limits are a separate future integration.
- Token Lens keeps one reusable `codex app-server --stdio` process by default
  and sends repeated `account/rateLimits/read` requests through it. The process
  stays alive between requests regardless of idle time. After a request timeout,
  pipe failure, process exit or expired token, the next request can start a fresh
  process. Normal server shutdown closes the shared client.

Read these files before changing limit behavior:

```text
app/services/codex_account_service.py
app/core/codex_discovery.py
app/services/analytics_service.py
web/js/render/limits.js
desktop/mini_client.py
```

Start or reuse the local app:

```powershell
.\start.ps1
```

Check the API endpoint with PowerShell-native HTTP:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/usage-limits"
```

Expected successful shape:

```text
ok: true
source: codex_app_server
groups: one or more limit groups
windows: one or more windows
window labels: 5h and/or weekly
Spark: a separate group/window when the account reports it, commonly with a
       display name like GPT-5.3-Codex-Spark
```

If the response is unavailable:

- `codex command not found`: set or repair the local Codex launcher path.
- `[WinError 5] Access denied`: Windows likely resolved a blocked WindowsApps
  shim or another unusable launcher.
- `timed out`: the launcher started but did not answer the stdio protocol in
  time.

Preferred fix for launcher resolution is an ignored local config override:

```json
{
  "codex_app_server_command": "C:\\Users\\Fil-Dom\\.codex\\bin\\codex.cmd"
}
```

Use the actual current user's path when different. Prefer Codex-owned helper
locations such as `.codex\bin` or user npm bin folders over WindowsApps shims.
Do not solve this with `OPENAI_API_KEY`, OpenAI Admin API keys, broad antivirus
exclusions, System32 exclusions, or SQLite log inspection.

Do not report "codex is not installed" or tell the user to install OpenAI Codex
CLI until the project discovery path has been checked:

```powershell
python -c "from app.core.config import load_config; print(load_config().get('codex_app_server_command'))"
```

If that prints a real file outside WindowsApps, use it. If it prints nothing,
check whether `%USERPROFILE%\.codex\bin\codex.cmd` exists and add that path to
ignored `config.local.json`. WindowsApps aliases are treated as unusable even if
`where codex` or PATH discovery finds them.

## Run

```powershell
.\start.ps1
```

Starts the documented Token Lens app set:

- web/API server: `python run_server.py`, PID in `data\server.pid`;
- desktop mini client: `python desktop\mini_client.py`, PID in
  `data\mini_client.pid`.

Both launchers check Python before stopping existing processes. They search
the user Codex bin directory and PATH, skipping Windows Store aliases.
The server prefers python.exe with SQLite and falls back to pythonw.exe.
The mini prefers pythonw.exe with Tk. A candidate must run the probe and
report an existing sys.executable so child processes can start.

Use `.\start.ps1 -Restart` for `gi reboot` / `gi restart`. Use
`.\start.ps1 -NoMini` only when deliberately running the web/API server without
the desktop mini client.

Use `.\start-mini.ps1` to start or reuse only the desktop mini client, and
`.\start-mini.ps1 -Restart` to restart only that mini client. The hidden
double-click launcher is `start-mini.vbs`.

The desktop mini client should open as a single GUI window. `start.ps1` uses
`pythonw.exe` when available so an extra Python console window is not expected.

The full launcher validates the lightweight API state route
`/api/state?include_raw=0`, groups PyManager parent/child processes as one app
tree, repairs stale PID files, and requires a verified Mini window before it
reports success. Startup timeouts come from `launcher_api_timeout_seconds` and
`launcher_mini_timeout_seconds` in project config. If a component started by the
current invocation fails verification, the launcher rolls back only the new
processes from that invocation and prints bounded tails from the relevant error
logs. Existing healthy components reused by a non-restart launch are preserved.

For `gi reboot` / `gi restart`, report each documented app separately:
web/API server and desktop mini client. Include whether each app was started,
restarted, or skipped, plus verification evidence such as live process/PID,
health endpoint for the web/API server, mini-client window or process signal,
and relevant startup or crash-log findings. Do not report reboot success from a
web health check alone when the mini client is expected.

## Test

Use `gi test` for tester information, `gi test start` for a selected local
scenario, and `gi full test` for live full-system verification. Check the
available tests under `tests/` and use the relevant product behavior contract
under `tools/project-memory/specs/` for the expected results. The command
below checks Python compilation. See [Smoke Check](#smoke-check) for the
runtime check.

```powershell
python -m compileall app
```

## Build

```powershell
# No separate build step is currently defined.
```

## Smoke Check

```powershell
.\start.ps1
# Open manually when requested: http://127.0.0.1:8765
```

Expected result:

```text
Token Lens starts on http://127.0.0.1:8765, writes data/server.pid, starts the
desktop mini client, and writes data/mini_client.pid.
```

## Logs

```powershell
# Runtime events, import phase timings, CPU diagnostics, and errors:
Get-Content data\token-lens.log -Tail 100

# Startup process discovery and lifecycle decisions:
Get-Content data\launcher.log -Tail 100

# Captured process output and uncaught stderr:
Get-Content data\server.out.log -Tail 100
Get-Content data\server.err.log -Tail 100
```

Runtime lines include PID/thread context. Import lines include a process-scoped
`run_id`, per-source wall/CPU timings, row counts, and final one-core-equivalent
CPU utilization. Logs must not include prompt/response bodies or arbitrary
private source content.

Optional remote forwarding uses the locally installed `ai_logger` package and
ignored `ai-logger-client.local.ps1`. The normal launchers load that file before
starting Python. Keep `AI_LOGGER_SERVER_TOKEN` only in the ignored local file;
configure `AI_LOGGER_FALLBACK_JSONL_PATH` under `data/` so a remote outage does
not discard records or interrupt Token Lens.

## Environment Notes

- Current local app data lives under `data/`.
- The README documents Codex local logs as an external read-only source; do not
  inspect private local app data unless the user explicitly requests the
  concrete path and action.
