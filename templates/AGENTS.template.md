# Agent Instructions

Load only task-relevant modules under `patterns/AGENTS_RUNTIME/`. Prefer more
specific project-local instructions, contracts, memory, and runbooks.

## Project

TODO: describe the product, users, and primary runtime surface.

## Goal And Loading Contract

- For Unity work and automatic setup, load `20-unity-projects.md`.
- Derive a bounded goal and observable success criteria from the request and
  project context. Ask only when missing information materially changes scope;
  continue independent authorized work while waiting.
- Before concrete work, select the matching runtime modules.
- For GI commands, pass the exact user command via `-CommandText` to the context
  helper. Use `COMMANDS.md` only for help or command-index requests.
- On the first concrete task, check accepted updates. Equal versions without
  skipped migrations mean `pending migrations: 0`; do not read migrations,
  `CHANGELOG.md`, or `INDEX.md`. Auto-apply pending migrations; absent
  `auto_apply_pending_migrations` means `true`. Skip only for explicit `false`
  (metadata path/key/value) or a concrete blocker; report count. Helper limits
  are not opt-outs. Separate installation and host activation (`07-startup.md`).
  Never inspect `updates/` during startup.
- Treat “do/follow strictly by GI” and equivalents as strict compliance with all
  loaded rules. Report a blocked operation precisely and continue independent
  authorized work.
<!--gi-->
- Verify the full task, report gaps, and agree material complexity first.
- Active GI hooks load rules; successful checks are silent. Review before final.
  Otherwise run `tools/get-gi-context.ps1` before work and `-Phase Complete`
  before final. Apply its rules; load failure blocks completion.
<!--/gi-->
- State-changing GI commands must not run from memory. If the context builder,
  route manifest, resolver, or a mandatory routed file is missing, stop that
  operation and name the missing path.
- Broad or unclear work requires `01-purpose.md`, `03-rule-precedence.md`,
  `06-tool-usage-and-token-economy.md`, and the most relevant task module.
  Cross-topic work requires every matching module.

## Core Safety And Boundaries

- Windows Git must preserve focus and launch without windows. See `05-windows-command-policy.md`.
- Final: `15-final-review.md`.
- Before implementation, bug fixes, or refactoring, load modules 04, 06, and 15.
  Trace the mechanism and fix the cause at its contract owner. Apply the mandatory
  Code-Change Gate (03) for contract approval and SQL checks. Follow
  `patterns/ARCHITECTURE_AND_CODE_QUALITY.md`; align code, tests, docs, and memory.
- Verify the active project root and target identity before writes. Treat this
  root as the normal filesystem boundary; exact external paths and actions need
  explicit authorization. Preserve unrelated dirty changes.
- A pasted credential is not a blocker for unrelated work. Warn once without
  repeating it, recommend rotation, and block only operations that cannot use it
  safely.
- Warn before third-party service launches; load runtime module 09.
- Never commit secrets, private data, model weights, checkpoints, photos, video,
  audio, datasets, archives, or similar large content payloads. Use approved
  artifact storage and commit compact manifests, checksums, sources, or
  retrieval instructions unless the exact exception is explicitly approved.
- Keep rebuildable build output in dedicated ignored directories and out of
  source Git; version build inputs. Follow
  `patterns/AGENTS_RUNTIME/09-build-and-install.md` for authorized cleanup,
  verification, and explicitly approved project exceptions.
- `tools/` is for durable reusable development and agent tooling. Product code,
  tests, docs, outputs, screenshots, exports, downloaded data, build bundles,
  and one-off probes belong in documented project locations.
  `tools/project-memory/` holds compact implementation-driving knowledge and
  evidence references, not bulk artifacts or a replacement for source/tests.
- During meaningful behavior or architecture work, keep scoped code, tests,
  affected docs, and focused project-memory contracts aligned before the
  implementation task is complete.
- For large modular systems, keep a project-local system map, focused module
  passports, and explicit public contracts. Agree on ownership and integration
  edges before independent agents implement both sides; verify assembled
  workflows. Follow `patterns/MODULAR_SERVICE_ENGINEERING.md`.
- Do not revert user changes without an explicit request. Ask before destructive
  operations, broad formatting churn, dependency replacement, data migration,
  public contract changes, or unrelated expansion.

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

## Project Memory And Working Areas

- Source: `TODO`; tests: `TODO`; outputs/evidence/build artifacts: `TODO`.
- Summaries: `tools/summary/`; durable project knowledge:
  `tools/project-memory/`; reusable tooling: `tools/`.
- Put product behavior, business rules, workflow contracts, architecture
  decisions, and verified implementation findings in project memory. Put normal
  documentation in `README.md`, `docs/`, and runbooks.
- Preserve text encodings. On Windows, send non-ASCII API/admin write bodies as
  explicit UTF-8 bytes with `charset=utf-8` or via Node `fetch`, then read back
  and check for replacement characters or mojibake.

## Local Commands

TODO: record install, run, test, build, and log-inspection commands in the
project runbook or package-native configuration instead of expanding this file.
