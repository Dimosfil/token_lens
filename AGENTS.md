# Agent Instructions

## Project

Token Lens is a local analytics app for inspecting token usage by request,
task, model, and day. Its current source adapter reads Codex usage metadata
read-only from local Codex logs and imports usage counts into the project's own
SQLite analytics database.

Primary surface: local Python web app served from `app.server` with static UI in
`web/`.

## Loading Contract

- Start with this file and load only the matching modules. Prefer the local
  runbook, working agreements, and product contracts for Token Lens behavior.
- For a concrete GI command, pass the exact command to
  `tools/get-gi-context.ps1 -CommandText "<command>"`. Read `COMMANDS.md` for
  help alone. For state-changing commands, stop if the route, resolver,
  context builder, or mandatory module is missing. Load the command contract
  even for a short request. Greetings and acknowledgements need no restore.
- `gi start` and `gi restore` resume the requested or latest topic and ask for the
  current task. Use `tools/agent-start.ps1` for the startup wrapper.
- Check accepted GI updates on the first concrete task and apply pending
  migrations after verifying the target. An absent auto-apply policy defaults
  to true. Preserve explicit opt-outs. Follow `07-startup.md` and
  `14-update-intake.md` for recording and host applicability. Equal versions
  with no skipped migrations need no migration or changelog reads.
<!--gi-->
- Before replication or handoff follow Pilot And Independent Review in
  `patterns/ARCHITECTURE_AND_CODE_QUALITY.md`. A pending review is not clearance.
- Verify the full task, report gaps, and agree material complexity first.
- Active GI hooks load rules; successful checks are silent. Review before final.
  Otherwise run `tools/get-gi-context.ps1` before work and `-Phase Complete`
  before final. Apply its rules; load failure blocks completion.
<!--/gi-->
- Select context by task below and reuse rules supplied by a hook or route.
  For changes, read the affected contract and owner. Apply the Code-Change
  Gate, including SQL verification, in module 03 before implementation.
  Apply strict GI compliance when requested and report concrete blockers.

## Agent Launch Preparation

- Before startup, restart, live imports, or diagnosing a zero-row import, read
  `app/core/config.py`, `app/core/codex_discovery.py`, the local-source section
  of `tools/AGENT_RUNBOOK.md`, and `README.md` under Local Source Setup.
- Keep machine paths in ignored `config.local.json`. Preserve readable
  overrides and let `load_config()` discover missing or stale paths. Use file
  metadata to choose active Codex logs. Do not query private source contents
  for configuration. Source adapters open Codex and OpenCode data read-only.
- For `gi restart`, `gi reboot`, `gi docker`, and Russian aliases, load
  `09-runtime-and-defaults.md` and the runbook before process checks, builds,
  starts, or stops. Use `start.ps1` for local startup. Preserve window focus.

## Codex Limit Verification

- For “дай мне лимиты за сутки” and equivalent requests (including “лиммиты”),
  include the 24-hour remaining-limit chart and both personal estimates since
  the last weekly reset in the same reply. Use the idle-activity and token
  budget methods in Verify Codex Account Limits in `tools/AGENT_RUNBOOK.md`.
- Follow Verify Codex Account Limits in `tools/AGENT_RUNBOOK.md`. Live 5h,
  weekly, and Spark limits come from `codex app-server --stdio` via
  `/api/usage-limits`. Verify launcher discovery before suggesting installation.
  Use the documented trusted launcher override if Windows resolves a shim.
  Do not use API keys, Admin APIs, usage/cost endpoints, or SQLite for these limits.

## Project Boundaries

- Verify project and target identity before writes. Work within this repository.
  External paths and private app data require an explicit path and action.
  Check `tools/project-memory/specs/integration-contracts/connected-projects.md`
  before integration work. Use documented APIs for cross-project communication.
- Preserve existing user changes, text encoding, and privacy boundaries. Keep
  machine-specific values and secrets out of committed config and products.
  Follow the Windows Git policy, prefer PowerShell-native HTTP, and prefer
  trusted Codex tools over Windows aliases. Never probe for curl by default.
- Keep raw data, screenshots, logs, generated indexes, and build artifacts out
  of project memory. Preserve RAG/bootstrap infrastructure during cleanup.
  Classify database files before any cleanup. Ask before destructive actions
  and unrelated expansion. Never commit secrets or private data. Model and
  media payloads require a documented, explicitly approved exception.
- For raw-log maintenance, follow `tools/project-memory/specs/raw-log-maintenance.md`.
- `gi test` explains tester coverage. `gi test start` runs a selected scenario.
  `gi full test` uses the documented live contract. Load `09-testing.md` and
  `09-full-testing.md` as routed. Keep exact commands in the local runbook.

## Choose Context By Task

| Situation | Start here |
| --- | --- |
| Resume prior work | `07-startup.md` and the requested or latest topic in `tools/summary/`. |
| Find a contract or business rule | Project README and relevant specifications in `tools/project-memory/`. |
| Implement, fix, or refactor | Affected contract and owner, Code-Change Gate in `03-rule-precedence.md`, and relevant architecture guidance. |
| Author content or manage context | `04-content-and-authoring.md` or `06-tool-usage-and-token-economy.md`. |
| Test, verify, or finish work | Project runbook and applicable sections of `09-testing.md`, `15-verification.md`, and `15-final-review.md`. |
| Operate the project or check a boundary | Select the specific module in Runtime Routing. |

## Runtime Routing

- Purpose, RAG, memory, summaries, connected projects: `01-purpose.md`
- Repository map: `02-repository-map.md`; precedence/scope: `03-rule-precedence.md`
- Authoring, configuration, quality, inventories: `04-content-and-authoring.md`
- Windows shell/networking: `05-windows-command-policy.md`
- Token economy and info/stack/logic/refactor: `06-tool-usage-and-token-economy.md`
- Startup/restore: `07-startup.md`; scope/evidence/cleanup: `07-scope-and-evidence.md`
- Config: `08-config-service.md`; task manager: `08-task-manager.md`; sprints: `08-sprint.md`
- Publication: `09-production.md`; deploy: `09-deploy-gateway.md`; FTP: `09-ftp.md`
- Runtime/restart/defaults: `09-runtime-and-defaults.md`; tester: `09-testing.md`
- Full-system verification: `09-full-testing.md`
- Build/install: `09-build-and-install.md`; memory operations: `09-project-memory-operations.md`
- Private/missing context: `10-private-scope-and-missing-context.md`
- Language: `11-language-preferences.md`; UI: `12-ui-and-focus.md`; progress: `13-progress-updates.md`
- Updates: `14-update-intake.md`; verification: `15-verification.md`; Git: `16-git-policy.md`
- Roles: `17-agent-role-office.md`; product engineering: `18-startup-product-engineering.md`
- Game modding: `19-game-modding.md`

All paths above are under `patterns/AGENTS_RUNTIME/`. The legacy combined 07/08/09
files are compatibility indexes only and contain no operational rules.

## Working Areas

- Python app and desktop: `app/`, `desktop/`. Web UI: `web/`. Tests: `tests/`.
- Commands and runtime guidance: `tools/AGENT_RUNBOOK.md`. Working rules:
  `tools/AGENT_WORKING_AGREEMENTS.md`. Summaries: `tools/summary/`.
- Durable specs and task plans: `tools/project-memory/`. Before multi-step
  implementation, add a focused plan there. Update affected specs and verify
  coherent changes. Keep ordinary documentation in `README.md` and `docs/`.
