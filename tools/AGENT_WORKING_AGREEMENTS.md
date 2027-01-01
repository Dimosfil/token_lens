# Agent Working Agreements

## Scope

- Keep changes small and tied to the current request.
- Ask before expanding into unrelated modules.
- If a task requires files outside the agreed working area, say so first.
- Treat the current project root as the filesystem boundary for normal work.
  Do not read, search, edit, create, delete, move, or inspect files in another
  project or arbitrary external folder unless the user gives an explicit
  concrete path and action. Use APIs, connectors, or task-manager endpoints for
  cross-project communication.
- Keep configuration values at the configuration boundary: do not hard-code
  deployment, user, runtime, host-machine, service, credential,
  filesystem-layout, feature-flag, or operational-policy values in source code,
  committed examples, or shared instructions. Use documented local config,
  redacted examples, environment variables, service discovery, or
  platform-native config, and validate configured paths at startup or I/O
  boundaries.
- Treat nested checkouts, vendored repositories, cloned examples, and
  third-party source trees as separate scope. Do not inspect them as part of the
  main project unless the user explicitly asks, the task is about that nested
  tree, or local instructions identify it as an active workspace component.
- Treat user-home application data and personal telemetry as private external
  sources. Do not read `.codex`, `.cursor`, IDE logs, browser profiles, shell
  history, application SQLite databases, or local app logs outside the project
  root unless the user gives an explicit path and action. For analyzer tasks,
  prefer mock or sample data, or ask for permission to inspect a specific file.
- Treat product plans, `apps.txt`, summaries, and task-manager notes as intent
  signals only. They are not permission to read private local data sources.
- If a required file, skill, config, script, endpoint, task, or other entity is
  missing or not found, first reread the relevant local instructions, runbook,
  project memory, and accepted instruction-kit artifacts for the current scope.
  If the entity is still missing, ask the user a short clarification question.
  Do not use another project folder or the shared instruction library as a
  runtime fallback unless the user explicitly gives that path and action.

## User Changes

- Do not revert user changes unless explicitly requested.
- Treat dirty worktrees as normal.
- If user changes affect the task, work with them.
- Before meaningful implementation, bug fixes, or refactoring, apply the system
  mechanism gate in `patterns/ARCHITECTURE_AND_CODE_QUALITY.md`. Record a scoped
  scenario -> mechanism -> contract owner -> change location -> verification
  mapping. Follow Pilot And Independent Review before expanding the change.
  Use current source. Correct the cause at its owner, reuse or extend
  existing mechanisms, and justify bypasses with constraints, side effects,
  and a removal/review condition. Verify behavior and related invariants.
- Preserve recorded feature workflow contracts. If a feature has an agreed
  runtime workflow, loading order, branching state flow, background work, or
  user-visible guarantee, read that contract before changing the feature and
  update it in the same scoped change when behavior intentionally changes.
- For non-trivial features, keep the feature idea, functional description,
  workflow contract, implementation plan, sprint breakdown, task breakdown,
  definitions of done, and verification connected. Tasks do not replace the
  feature contract.
- Treat `tools/summary/` as compact chat handoff state and
  `tools/project-memory/` as durable product/project specifications. For
  non-trivial feature, business-rule, data-model, integration, or architecture
  work, update the relevant project-memory specification in the same scoped
  change. Write it so another agent could rebuild the behavior on a different
  language, framework, or platform. A handoff summary is not a substitute.
- During such work, compare changed behavior with the relevant spec, source,
  tests, and affected docs. Capture branches, failure handling, invariants, and
  architecture decisions in focused specs, or confirm the existing spec covers
  them, before the implementation task is complete. Git finish does not repeat
  this product-contract audit.
- Mark current, planned, and historical behavior clearly in affected specs;
  support current-implementation claims with a last-check date and source or
  test paths. When adding, renaming, moving, or retiring a spec, update its
  project-memory index entry and verify the relative link in the same change.
- Keep project documentation separate from project memory. Put overview,
  user-visible functionality, stack, commands, operations, and troubleshooting
  in `README.md`, `docs/`, or the runbook. Put algorithms, business rules,
  workflow contracts, state machines, invariants, and verification guarantees in
  project memory.
- After any meaningful implementation, refactor, migration, or configuration
  cleanup batch, verify that every touched layer uses the intended
  source-of-truth for changed defaults, policies, workflows, contracts, or
  interpretation rules. Check backend, frontend, tests, docs, generated
  examples, build metadata, and project-memory specs as relevant; keep unrelated
  files and generated noise out of the batch; and distinguish harmless
  line-ending warnings from real `git diff --check` whitespace errors. Classify
  the batch as refactor, development, verification, operation, migration,
  configuration cleanup, or a named mix; do not hide behavior changes,
  public-contract changes, service operations, or data migrations inside a
  "refactor" label.
- When this project depends on, researches, vendors, or regularly interacts with
  external repositories, cloned examples, services, libraries, documentation
  sites, or upstream tools, keep
  `tools/project-memory/specs/integration-contracts/connected-projects.md` as
  the connected-projects register. Read it before touching integrations,
  nested repositories, cloned examples, or external project folders, and update
  it when a connected project is added, removed, replaced, relocated, or
  materially changes role.

## Secrets

- Do not treat a credential pasted into chat as an automatic blocker for the
  whole task. Warn once without repeating the value, recommend rotation, and
  continue every independent task step that does not expose or unsafely persist
  it. If an authenticated operation has no safe credential path, mark only that
  operation blocked or unverified and continue the remaining work.
- Use approved secret stores, environment references, or connector
  authorization for authenticated operations. Never copy a pasted credential
  into source, committed config, logs, project memory, task-manager payloads, or
  later chat responses.

## Git

- Preserve published history on `master`, `main`, and the repository's default
  branch. Never force-push (including `--force-with-lease`), delete/recreate the
  branch, or bypass this rule through refspecs, mirror pushes, APIs or host
  settings. Before push, fetch and pull/merge upstream changes if needed,
  preserving both histories; no pull request is required by this rule. Stop on
  conflicts or obstructing local changes; verify fast-forward ancestry and push
  normally, never retry with force. Repair with new commits or `revert`. Ordinary
  sync/repair/push requests do not authorize rewriting. Follow
  `patterns/GIT_WORKFLOW.md#preserve-published-main-branch-history`.
- Keep rebuildable builds, frontend bundles, installers, and intermediate
  output in dedicated ignored directories; exclude them from staging, commits,
  and pushes to source repositories unless an exact project-specific exception
  is explicitly approved. Keep source and build inputs versioned. Follow
  `patterns/AGENTS_RUNTIME/09-build-and-install.md` for authorized output-layout
  cleanup, index removal that preserves local files, and clean-checkout checks.
- Default: the agent edits and verifies; the user reviews and commits.
- This default permits agent commits on explicit GI Git-finish commands below.
  If a project intentionally forbids all agent commits, state that exception
  explicitly and report `gi пуш` as blocked rather than treating it as a
  push-only command or asking the user to commit and retry it.
- Treat `gi коммит`, `gi пуш`, `gi коммит пуш`, and `gi только пуш` as explicit
  git finish requests. `gi коммит` commits scoped current changes only; `gi пуш`
  and `gi коммит пуш` commit scoped current changes and push the current branch;
  `gi только пуш` pushes existing local commits without creating a new commit.
  Do not skip eligible selected changes by treating `gi пуш` as a raw push or
  a retry of a terminal push. If no eligible selected changes need a new commit,
  still push existing outgoing commits after compact Git safety checks; do not
  create an empty commit or require a second push-only command. If nothing
  needs committing or pushing, report that state.
  Inspect status, keep changes outside the resolved scope out, follow commit-message
  preferences, and stop on ambiguous scope, missing remote, conflicts, secrets,
  or push failures.
- For a branch without an upstream, obtain the intended remote branch before
  staging or committing for a push, then set tracking on the first push. Do not
  infer the target from another branch that happens to contain the same HEAD.
- Resolve commit scope from explicit user-selected changes, then the active
  conversation task. With neither, standalone `gi commit`, `gi push`, and
  `gi commit push` (including Russian aliases) select the current repository's
  eligible tracked and untracked changes, including pre-existing user changes.
  Apply this command-defined scope in a new chat without asking whether to
  include all changes solely because history is absent or many files are dirty.
  Inspect and briefly report scope and exclusions before staging; exclude
  secrets, prohibited content, generated noise, and work reserved separately.
  Do not expand an active task from apparent file similarity. Ask only about
  concrete conflicting scope instructions or inseparable excluded changes.
  `gi only push` never selects working-tree files.
- Treat `gi push all`, `ги пуш всё`, `ги пуш все`, and equivalent commit or
  commit/push forms as explicit selection of all eligible current repository
  changes, overriding the active-task default. Include staged, unstaged,
  untracked, deleted, and pre-existing changes. Preserve concrete separate-work
  reservations and report conflicts. Old summaries alone do not establish an
  active task in a new chat. Keep safety exclusions and ignored files; do not
  expand to other repositories, worktrees, branches, or force-push.
  `gi only push all` remains push-only.
- Inventory with `git status --short --untracked-files=all` and reconcile the
  staged diff with the resolved selection before committing; do not commit
  excluded staged changes or silently reset the user's index. Report remaining
  changes grouped by directory and exclusion reason, with file counts; identify
  individual paths for specific blockers or on request. Keep the full path
  inventory internally.
  Eligible selected residue means incomplete work. Explain expected ignored
  files with `git check-ignore` instead of force-adding them.
- Git finish does not authorize new implementation, test-expectation rewrites,
  runtime-state deletion, dependency changes, service restart/rebuild, or broad
  cleanup merely to make checks pass. Fix a verification failure only when the
  scoped work caused it and the original task already authorizes the fix;
  otherwise report the blocker and leave unrelated state unchanged.
- Complete every task-scoped tracked write, including handoff and generated
  metadata updates, before staging. After the last commit or push and the last
  filesystem mutation, recheck `git status --short`; for pushes also verify the
  local branch matches its configured upstream. HEAD equality alone does not
  prove a clean worktree. Never report a complete clean finish while a new
  task-scoped diff remains, and do not modify tracked task files after the final
  check without repeating the authorized finish workflow and verification.
- Treat `gi пул`, `gi pull`, and `ги пул` as explicit requests to fetch and pull
  the current branch from its configured upstream. Inspect status, branch, and
  upstream first. Resolve only obvious, low-risk conflicts where intent is clear
  and user changes are preserved; if product judgment, unrelated changes,
  secrets, or uncertainty are involved, stop and ask the user with concise
  options.
- Exception: after a successful `gi обновить` / `gi обновись`, commit and push
  only the resulting instruction-kit update changes when this project is a git
  repository with a configured remote. If unrelated/user changes, no remote,
  push failure, or conflicts are present, stop and explain the blocker.
- Branch naming: use `codex/` by default for agent-created branches unless the
  user asks for another name.
- Generated files policy: keep `data/`, logs, caches, virtual environments, and
  local agent memory databases out of commits.
- Never commit secrets, credentials, local databases, logs, or caches.
- Never add, stage, commit, or push content payloads such as LLM or other model
  weights/checkpoints, photos, video, audio, datasets, archives, or similar
  large binary artifacts. Keep them outside Git in project-approved artifact or
  object storage; commit only compact manifests, source URLs, checksums, or
  retrieval instructions. Inspect untracked and unusually large files before
  staging and add project-local ignore rules for prohibited content. Require
  explicit user approval for any exact project-specific exception.
- Follow `tools/project-memory/git-preferences.json` for commit-message
  languages. English is primary; selected additional languages are included when
  the user explicitly asks the agent to commit.
- When the user asks in chat to change commit-message languages, update
  `tools/project-memory/git-preferences.json` directly and summarize the new
  setting.
- Do not infer additional commit-message languages from the user's UI language
  or message language. If the requested languages are ambiguous, ask which
  additional languages to enable.
- For ambiguous commit-language selection, ask with a concise numbered Markdown
  checklist showing `English` as always selected and current additional
  languages as checked. Explain that `English` is the required primary
  commit-message language and cannot be disabled. Ask the user to reply with
  language names or numbers. Render each option as a plain inline checkbox
  marker with the number and label on the same physical line, such as
  `[x] 1. English` or `[ ] 2. Russian`. Do not use Markdown task-list syntax
  such as `- [x] 1. English` or ordered-task syntax such as `1. [x] English`,
  because some chat renderers split the checkbox control and label onto
  separate lines. Never emit a standalone checkbox line followed by a separate
  numbered label line.
- When reporting this change, mention the plain
  `tools/project-memory/git-preferences.json` path instead of malformed or
  placeholder markdown links.
- If the user explicitly wants to configure languages manually, they can run:

```powershell
.\tools\select-git-commit-languages.ps1
```

or:

```powershell
.\tools\agent-start.ps1 -ConfigureGitCommitLanguages
```

## Agent Language

- Follow `tools/project-memory/system-preferences.json` for the agent's
  user-facing working language in this project.
- Apply the configured system or project language to progress updates, final
  answers, clarifying questions, user-facing explanations, agent-created task
  titles, task descriptions, task-manager updates, plans, and checklists.
- Start final answers and direct user-facing explanations with the concrete
  answer or decision whenever the user asked a question or needs an outcome.
  Lead with `Yes`, `No`, `Exactly`, `Not yet`, the main conclusion, or the
  requested status before caveats, evidence, context, or implementation
  details. Put nuance and supporting detail after the direct answer so the user
  can decide whether to keep reading.
- For task titles, descriptions, and task-manager updates, treat the first
  configured task language as the main language. If exactly one task language is
  configured, write task text only in that language. If multiple task languages
  are configured, write the main-language text first and then add one clear
  translation per additional language. Do not duplicate the same content twice
  in one language, and do not mix untranslated labels, templates, or Definition
  of Done text from another configured language into the main-language text.
- Do not apply the system or project language to existing task text, code,
  commands, logs, quoted text, or a response language the user explicitly
  requested for a specific message.
- Treat `gi language`, `gi язык`, `ги язык`, `gi project language`,
  `gi проект язык`, `ги проект язык`, `gi язык проекта`, and `ги язык проекта`
  as requests to configure three ordered language sequences: project working
  environment, commit messages, and tasks.
- If the unified project-language command does not include explicit languages,
  ask in three numbered steps. For each step, show a concise plain inline
  numbered checkbox marker checklist with the available languages and the
  current selection, then accept the user's next answer as numbers or language
  names for that step.
- When a unified project-language step has no current selection, default it to
  `1 2`: `English`, then `Russian`.
- If the user replies with only numbers, such as `1 2`, map them to the most
  recent checklist and preserve that order. Do not ask what those numbers mean
  after showing the checklist.
- Treat `gi system language`, `gi систем язык`, and `ги систем язык` as
  requests to configure this preference.
- Keep this setting separate from commit-message languages. `gi commit
  language`, `gi коммит язык`, `ги коммит язык`, and older `gi язык коммита`
  forms configure `tools/project-memory/git-preferences.json`, not the agent's
  working language. The unified project-language command updates both
  preference files.
- If the user explicitly wants to configure the system language manually, they
  can run:

```powershell
.\tools\select-system-language.ps1
```

or:

```powershell
.\tools\agent-start.ps1 -ConfigureSystemLanguage
```

## Context Hygiene

- Do not print full `git diff` output by default. Prefer `git diff --stat` and
  targeted queries for relevant files or patterns.
- For first-pass project study, read local instructions, README, manifests, and
  config entry points before building a file map. Use recursive scans only after
  a targeted search fails or the task clearly requires repository-wide
  inventory.
- Do not read large files in full by default, including large `index.html`,
  bundled JS/CSS, logs, lockfiles, generated files, and build artifacts. Prefer
  targeted searches, heads, tails, or small line ranges such as
  `Get-Content -TotalCount`, `Get-Content -Tail`, and `Select-String` on
  PowerShell.
- For verification, count or query HTML elements programmatically instead of
  printing the whole HTML document.
- Do not produce broad artifacts, such as zip archives, or run full check
  matrices unless the user explicitly asks for that scope.
- Final responses should summarize only the changes, checks, and current status;
  do not restate the full investigation context.
- Search for specific symbols, paths, errors, or patterns before doing broad
  repository scans.
- Do not print large logs. Prefer tails and targeted error searches.
- Keep progress updates phase-level, not command-level. Do not narrate after
  every command batch, report counters such as "ran 4 commands", or live-blog
  each intermediate hypothesis. Update when the phase changes, a meaningful
  finding changes the next step, a blocker appears, or work has been quiet long
  enough that the user needs reassurance.
- Do not duplicate tool-run counters that the chat UI may show automatically;
  system UI counters are not agent progress updates.
- Launch applications in the background so focus does not jump away from the
  user's current window.
- Treat a short first message as a possible chat title: restore context, then
  ask what to do next instead of executing the title as a task.
- Treat short chat commands that start with `gi` as shared instruction-kit
  commands for the copied `general-instructions` kit in this project. `gi` is
  the only short prefix; do not rename it to `GAI` or another alias.
  If a `gi` command is missing a needed parameter, ask one short clarification
  question instead of guessing.
- Use the instruction kit as a token-economy and RAG-startup layer: restore only
  task-relevant context from local instructions, summaries, targeted searches,
  and project memory instead of broad repository reads or large outputs.
- Treat RAG as layered retrieval: Markdown/project-memory for reviewable specs,
  SQLite/FTS for exact paths, commands, symbols, identifiers, errors, and
  dependency edges, and optional vectors only as a complementary semantic layer.
  Verify current source files before editing because generated indexes can be
  stale.
- Use `gi sql` and `gi vector` as inspection commands for project-memory
  retrieval metrics and activation limits. Report current counts, readiness,
  staleness, and recommendations; do not deploy heavy databases or external
  services by default.
- Use `gi refactor`, `gi рефактор`, or `ги рефактор` for a full current-project
  refactor under all applicable GI rules. Read local instructions, contracts,
  manifests, project memory, and tests first; create a concise plan; then work
  in small verifiable batches that preserve user-visible behavior unless the
  user explicitly changes it. Cover architecture boundaries, configuration
  boundaries, hard-code removal, development-tool/product separation,
  SOLID/DRY/clean-code concerns, duplicated business logic, contracts, tests,
  project-memory updates, and cross-layer source-of-truth consistency. Ask
  before destructive operations, data migrations, public API or storage
  contract changes, dependency replacements, formatting-only churn, or
  private/external paths. Keep structural refactor work separate from
  development work such as new behavior, validation, observability,
  integrations, runtime flows, or new public contracts; label verification and
  service operations separately too.
- Use `gi build`, `gi собрать`, `ги билд`, `ги собрать`, and `gi rebuild` for
  the current project/application build or rebuild only, such as producing a
  release/upload-ready `dist/`, executable, package, or documented build
  artifact. These commands do not upload, publish to production, or produce an
  installer unless the project-local build contract explicitly says so. Use
  `gi tools rebuild` /
  `gi rag rebuild` only for a confirmed full rebuild of the current project's
  configured GI/RAG project-memory retrieval system. Use node forms such as
  `gi tools rebuild sql`, `gi tools rebuild chunks`, `gi tools rebuild vector`,
  and `gi tools rebuild evals` for scoped GI/RAG rebuilds.
  During `gi обновить`, migrations that change RAG rules, indexers, chunking,
  embedding metadata, or retrieval adapters must leave affected rebuild state
  stale until the documented rebuild and status checks succeed.
- Treat `gi prod`, `gi production`, `gi прод`, and `ги прод` as production
  service publication requests only for online services connected to real
  remote APIs. Normal development, refactors, tests, cleanup, formatting, and
  `gi restart` use the development checkout/service and must not edit, reset,
  stop, or test inside the production service folder. For `gi prod`, read the
  project-local production contract, build or prepare the documented
  development artifact, sync only approved files into the production folder,
  preserve production-local secrets, config, databases, logs, caches, sessions,
  webhook/API state, and service manager files, then restart/reload/switch over
  and verify only through documented commands. If the production folder,
  include/exclude rules, health check, or rollback path is missing, ask one
  concise question instead of guessing.
- Keep `gi` command responses scoped to the shared instruction-kit command. Do
  not resume an older product task after a `gi` command unless the user
  explicitly asks.
- Treat `gi help`, `gi хелп`, `ги help`, `ги хелп`, `gi commands`,
  `gi команды`, and `ги команды` as read-only command-index requests. Do not run
  startup restore, call services or task managers, mutate files, or execute
  listed commands for help alone.
- For `gi start`, `gi restore`, and title-only startup messages, restore only
  compact orientation for the next turn. Mention remembered plans, stale task
  notes, old refactoring phases, or local commits ahead of a remote only as
  context when relevant. Do not offer to continue, run, finish, or push
  remembered work unless the user explicitly asks for that action.
- Treat `gi start sprint`, `gi sprint start`, and equivalent active-sprint
  wording as more specific than plain `gi start`: continue through the
  configured task-manager workflow instead of stopping after generic startup
  restore.
- Run `gi` commands against this project root. Do not switch to another
  repository, the shared instruction library, or a path from an older task unless
  the user explicitly asks.
- Task-manager paths, raw intake metadata, summaries, or previous chat context
  are not permission to enter another project folder.
- `gi` means `general-instructions`, not `git`. Missing `.git` blocks only the
  automatic commit/push step after a successful GI update; it does not block
  checking or applying instruction-kit file updates.
- Apply Discussion Handoff in patterns/AGENTS_RUNTIME/01-purpose.md automatically for substantive changes even without a summary request. Follow 07-startup.md for topic selection even with active hooks.
- Treat `gi саммари` and `gi summary` as requests to write a handoff summary
  file under `tools/summary/`, not only as requests to summarize in chat.
  Summaries should be thematic handoffs, not routine terminal or git ledgers:
  break the thread into meaningful topic sections, list the key theses under
  each topic, and include user intent, important decisions, code or architecture
  changes, business/product logic, verification evidence, blockers, and next
  useful context. Omit routine command bookkeeping such as successful commits,
  pushes, staging counts, branch names, push targets, and commit hashes when
  those facts are recoverable from git logs or command history. Mention
  repository state only when it changes the next agent's action, such as
  uncommitted work, conflicts, failed pushes, or a required follow-up. If a
  thread has detailed procedural history, keep it in a separate `Thread
  Timeline` section or artifact. For architecture or research threads about an
  external project, article, pattern, or tool, preserve the user's integration
  intent, map external concepts to current project components, and distinguish
  decisions from hypotheses.
- When answering where a previous thread stopped, treat handoff summaries as
  evidence rather than the sole authority. Compare them with the latest visible
  thread conclusion, screenshots, direct quotes, or other user-provided
  evidence. Prefer the last explicit architectural/product decision, open
  question, or agreed next direction over incidental caveats or old next-step
  bullets.
- Treat `gi гит-обзор` and `gi git summary` as requests to summarize the latest
  git commit in the current project in chat. Include commit metadata, changed
  files, compact stats, inferred purpose, and notable risks or checks. Do not
  print a full diff, create a summary file, commit, or push for this command.
- Treat `gi пул`, `gi pull`, and `ги пул` as explicit requests to fetch and pull
  the current branch from its configured upstream. Before pulling, inspect
  `git status --short`, the current branch, and upstream configuration. Pull
  only the current branch; do not switch branches, rewrite history, rebase, or
  pull from another remote unless the user explicitly asks. If local changes
  make the pull unsafe, unresolved conflicts already exist, the project is not a
  git repository, or no upstream is configured, stop and explain the blocker.
  If conflicts appear during pull, resolve only obvious, low-risk conflicts
  where intent is clear and user changes are preserved; otherwise stop and ask.
- Treat `gi config`, `gi конфиг`, `ги конфиг`, `gi config service`,
  `ги конфиг сервис`, `ги конфиг сервис url=<url>`, and
  `ги конфиг сервис урл=<url>` as requests to get or set the bootstrap config
  for the config/discovery service. Resolve local app and task-manager runtime
  URLs by service id through config-service. Validate saved service URLs as full
  `http://` or `https://` URLs without usernames, passwords, tokens, query
  strings, or fragments.
- Treat `gi config service on`, `gi config service off`,
  `ги конфиг сервис on`, and `ги конфиг сервис off` as requests to set the
  current application's project-local config-service self-registration flag, not
  as commands to start or stop config-service itself. Enabling the flag requires
  an existing config-service URL in the same local config area or documented GI
  bootstrap config.
- For web-facing applications that expose a port, HTTP API, web UI,
  task-manager service, or local daemon endpoint, startup must check live
  config-service config before binding or reserving a port when
  self-registration is enabled. If the app's own service record exists, bind
  only the port recorded in config-service. If the record is missing and
  project-local self-registration is `on`, read the config-service guide and
  contract, list current service records, choose a locally free port absent from
  config-service, bind it, verify the local health endpoint, and create or
  update the record through the documented operation. If config-service is
  missing, unreachable, incomplete, lacks a registration contract, or
  self-registration is `off`, startup reports the blocker and waits instead of
  guessing, writing storage directly, reusing stale runtime config, or falling
  back to stale ports. Non-web apps do not query or publish to config-service
  during normal startup unless local instructions define a discoverable web/API
  runtime.
- Treat `gi manager`, `gi tm`, `gi manager test`, `ги менеджер`,
  `ги манагер`, and equivalent task-manager status or test wording as requests
  to inspect the configured task manager through config-service. Read the
  enabled manager id or `service_id` from project-local task-manager config,
  resolve it through `GET /services/{serviceId}`, read `endpoints.guide` when
  present, read `endpoints.contract`, then use `endpoints.api` for documented
  manager operations. Stop with the exact blocker if the manager id is missing,
  config-service is unavailable, no matching service record exists, or the
  guide/contract lacks the requested capability. Do not fall back to `base_url`,
  stale task-manager memory, port scans, sibling projects, or guessed endpoints.
- Treat `gi reboot`, `ги ребут`, `gi restart`, and `ги рестарт` as requests to
  start or restart all documented applications in the current project using
  project-local run instructions. If local instructions define a preferred
  start/restart command that launches the full app set, use it. Otherwise
  enumerate every documented app or runtime, such as desktop app, web/API app,
  and background workers, then restart each running app and start each missing
  app in the background. After launch, wait briefly and verify a documented
  startup success signal for each app beyond PID creation: still-running
  expected processes, visible desktop windows when applicable, health/discovery
  endpoints for web/API apps, worker readiness signals, and relevant startup or
  crash logs when documented. The final report must account for each app by name
  or role with started/restarted/skipped status and verification evidence. Do not
  report success from a PID alone, from a web health check alone, or while any
  expected desktop app, web/API app, or worker is unlaunched or unverified. If
  any expected signal is missing, report startup as failed or partially
  unverified with concrete evidence.
- Treat `gi ftp`, `ги фтп`, `gi ftp push`, and `ги фтп пуш` as requests to
  upload configured build output to FTP, FTPS, or SFTP. Treat `gi ftp config`
  as FTP/SFTP config setup without uploading, `gi ftp folder` as remote folder
  selection without uploading, and `gi ftp service` as selecting or registering
  an FTP-capable config-service record. Keep credentials, tokens, private keys,
  private remote paths, and other secrets out of git, config-service records,
  logs, and final responses.
- Treat `gi install`, `gi инсталл`, `ги инсталл`, and obvious typo variants
  such as `gi иснтлл` as requests to build the current project and produce an
  installer. Use Inno Setup by default when no installer tool is named; use the
  named packaging tool when the user supplies one. Read local build and
  packaging instructions first, resolve the application version from
  project-local metadata, and keep production build, installer metadata, and
  artifact naming aligned when local tooling supports it. Ask one short
  clarification question if build, installer, or versioning contracts are
  missing or ambiguous. Dependency restore, build, and tests alone are
  preliminary checks, not completion of `gi install`; success requires running
  the packaging command and verifying a current installer artifact.
- Treat `gi тест-план` and `gi test plan` as requests to inspect local project
  test commands and produce a compact verification plan for the current feature,
  bug fix, or release check. Plan first; run checks only when the user asks or
  when the current task already requires verification.
- Treat `gi test` / `ги тест` as information about the tester and local scenarios,
  settings, prerequisites, and gaps; do not execute or mutate runtime state.
- Treat `gi test start` / `ги тест старт` as execution of the selected local
  scenario. `gi test task` / `ги тест таск` selects its workload without running.
  Follow `patterns/AGENTS_RUNTIME/09-testing.md` for authorization, evidence,
  checkpoint/resume, restoration, and completion states. Projects own scenario
  modes, settings, links, roles, inputs, commands, and artifact locations.
- Include content entry when the selected test needs it: resolve authorized
  material or permitted synthetic inputs, validate case/field mapping, confirm
  acceptance, and track introduced content through cleanup/restoration. Keep
  content values and source paths local; do not invent real IDs or links.
- Use `gi full test`, `gi release test`, or `gi system test` for full-system
  verification, following `patterns/AGENTS_RUNTIME/09-full-testing.md` as well.
  Apply full-system resets only to that flow; an observational scenario uses
  its own state contract. Old evidence and mocked/partial checks do not prove
  a fresh live full-system run.
- For verification plans and smoke checks, confirm exact CLI flags, ports,
  routes, methods, JSON payload fields, and required environment variables from
  current local instructions, manifests, config, or source code. Summaries and
  old chat snippets are evidence, not authoritative command contracts.
- Treat `gi install`, `gi инсталл`, `ги инсталл`, and clear typo variants as
  build-and-installer requests. The task is complete only after the packaging
  command runs and a current installer artifact is produced or explicitly
  verified; restore/build/test alone are preliminary checks. Default to a
  Windows installer when no platform is named. If the user or local packaging
  contract names macOS, iOS, Android, Linux, or another platform, use that
  platform's documented packaging contract and ask one concise question when it
  is missing or ambiguous. Keep platform-specific build instructions, packaging
  configs, signing notes, verification notes, and installer artifacts in
  separate project-local platform folders or per-platform artifact manifests.
- Verify exact commands,
  flags, ports, routes, health endpoints, payload fields, and environment
  variables from current local instructions, runbooks, manifests, config entry
  points, or source before recommending or running checks.
- Treat `gi first test`, `gi первый тест`, and `ги первый тест` as first-launch
  verification requests. Reset only documented project-owned first-run cache,
  generated state, temporary profiles, and rebuildable app settings; ask one
  concise question if reset paths or commands are not documented.
- Treat a first message that points to a shared instruction library as an
  instruction bootstrap, not as a request to add that library as a dependency.
- Treat `gi init <source>`, `init <source>`, `инит <source>`,
  `инициализируй <source>`, and `инит правила <source>` as shared-instruction
  bootstrap/startup requests when `<source>` points to the canonical
  `https://github.com/Dimosfil/general-instructions.git` repo, the shorter
  `Dimosfil/general-instructions.git` GitHub form, a Markdown link to either
  form, a local checkout/cache, or another known `general-instructions` source.
  Never reinterpret these forms as `git init`, git remote replacement, folder
  creation, OpenCode setup, project creation, `npm init`, or `python -m venv`
  unless the user explicitly names that action.
- If the user asks to update from a shared instruction library and this project
  has no `tools/project-memory/instruction-kit.json`, treat that as first-time
  instruction bootstrap/init.
- Run `gi обновить` quietly by default: do not narrate step-by-step reasoning,
  repeated progress, command transcripts, broad file reads, or full diffs during
  normal successful updates. Apply the update, then report a compact summary
  with versions, migration counts/IDs, changed files, checks, commit/push
  result, and blockers if any.
- During `gi обновить`, inspect newly applied migrations for RAG-impacting
  changes and compare them with `tools/project-memory/rag-system.json` rebuild
  state. Report stale nodes and run or offer only documented rebuild nodes.
  Never commit generated SQLite databases, semantic corpora, vector indexes,
  logs, secrets, telemetry, or private runtime data.
- Treat `gi sql` / `gi sqlite` and `gi vector` as read-only diagnostics for
  project-memory/RAG readiness, counts, staleness, and recommendations.
- Treat `gi rebuild` and `ги ребилд` as requests to rebuild only the current
  project/application output through documented local build instructions. Do not
  reinterpret it as dependency restore, tests-only verification, RAG-only
  rebuild, or combined project-plus-RAG rebuild. If no project rebuild contract
  exists, ask one short clarification question instead of inventing a command.
- Treat `gi tools rebuild`, `gi rag rebuild`, `ги тулс ребилд`, and
  `ги раг ребилд` as heavy full GI/RAG tooling rebuild requests requiring
  explicit confirmation immediately before execution. Node forms for `sql`,
  `chunks`, `vector`, `manifest`, and `evals` rebuild only that documented node.
  For `evals`, prefer machine-checkable retrieval checks that verify index
  health, count consistency, generated-index ignore rules, and expected source
  paths in top keyword, semantic, or hybrid results; do not treat an answer's
  wording as the primary eval target.
- During `gi обновить`, migrations that change RAG source rules, indexers,
  chunking, embedding metadata, vector schemas, retrieval adapters, or eval
  scripts leave affected rebuild state stale until documented rebuild and
  status checks succeed.
- Use Context7 or similar external documentation retrieval only when configured
  or explicitly requested for public library, framework, SDK, and API docs. Do
  not send secrets, credentials, private source, business rules, user data,
  production data, telemetry, local paths, or project-memory contents to
  external doc services unless explicit private-source configuration exists and
  the user approves the exact scope.
- For web applications, assume the user will inspect the UI manually. Do not
  open, browse, screenshot, or visually inspect the UI automatically unless the
  user explicitly asks for that.
- Treat `gi default`, `gi defaults`, and `ги дефолт` as requests to restore the
  documented first-run/default state. Use only documented reset targets and
  stop for clarification if reset targets are missing or data removal could be
  irreversible.
- Treat `gi refactor`, `gi рефактор`, and `ги рефактор` as approval for a
  current-project refactor according to applicable GI rules. Work in small
  verified batches, preserve user-visible behavior unless explicitly changed,
  and stop before destructive, data-affecting, external, or contract-breaking
  actions.
- Keep developer tools, orchestrators, task managers, agent harnesses, and code
  generators separate from generated products and selected task data. Product,
  customer, demo, stack, and workflow-run specifics belong in payloads,
  manifests, fixtures, adapters, project-local config, service discovery, or
  user-selected state.
- Keep reusable GI rule explanations project-agnostic unless the user asks for
  a concrete comparison.
- Keep query interpretation, translation, prompt normalization, provider
  prompts, model names, budgets, fallbacks, timeouts, and privacy policy behind
  a module, resource, service, pipeline, or adapter boundary. Preserve original
  user text separately from interpreted intent and model-facing queries.
- Build and review application code against
  `patterns/ARCHITECTURE_AND_CODE_QUALITY.md`.
- Finish meaningful batches with
  `patterns/COHERENT_BATCH_VERIFICATION.md`: source-of-truth consistency,
  durable spec writeback when behavior or architecture changes, scoped diff
  inspection, and evidence-backed checks.
- Keep the durable stack inventory at
  `tools/project-memory/specs/technology-stack.md` current when stack facts or
  commands change.

## Editing

- Prefer patch-style edits for manual changes.
- Avoid unrelated formatting churn.
- Add comments only when they clarify non-obvious behavior.
- Preserve existing file encodings. On Windows, do not rewrite source files with
  PowerShell `Get-Content ... | Set-Content ...` pipelines unless both read and
  write encodings are explicit and known correct. Prefer `apply_patch`,
  editor-native saves, or language APIs that read and write with an explicit
  encoding such as UTF-8. If non-ASCII text appears as mojibake after a command,
  stop, restore the last clean file version, and reapply only the intended small
  patch.

## Task Planning

- For analysis, refactoring, migration, or multi-step implementation tasks,
  create or update a concise checklist in `tools/project-memory/pending-tasks.md`
  or a dedicated task plan in `tools/project-memory/` before editing code.
- Include the goal, planned changes, execution order, risks or dependencies, and
  verification steps.
- Update progress as meaningful steps complete.
- Keep plans concise. Do not store full diffs, large logs, generated outputs,
  secrets, credentials, or private production data.

## Shared Instruction Updates

- When this project reveals a reusable improvement to agent instructions,
  workflows, templates, or checklists, write a dated recommendation to the shared
  instruction library's `updates/` folder if it is available.
- If no shared instruction library is available, use a local intake folder such
  as `tools/instruction-updates/` or
  `tools/project-memory/instruction-updates/`.
- Treat recommendations as intake, not accepted rules.
- Recommendations should explain the observed problem, reusable rule or
  workflow, evidence paths, affected files or commands, risks, and privacy
  review.
- Capture reusable workflows, failure patterns, token-saving tactics, and
  agent-instruction improvements that could improve `gi` for other projects.
- Do not add a shared instruction library as a project dependency, package,
  submodule, symlink, or runtime reference unless the user explicitly asks for
  that.

## Task Managers

- Treat task-manager configuration as project-local state.
- Store only the manager name or `service_id` plus non-secret project
  preferences in project memory.
- Resolve task-manager runtime URLs through GI config-service by service id only
  when project config-service integration is enabled; do not store, guess, or
  copy API endpoints from old notes or other projects. If integration is
  disabled, manager-backed commands stop and point to `gi config on`.
- If a configured manager id is missing from config-service, stop with a concise
  blocker instead of falling back to port scans or stale task-manager memory.
- Before posting plans or starting sprint work, read the manager guide when
  present, then verify the workflow-specific manager contract and capabilities,
  not only generic health.
- For agent-facing HTTP services, treat `endpoints.guide` as service-owned
  onboarding and `endpoints.contract` as strict workflow validation. If the
  guide and contract disagree about endpoints, ownership, or permissions, stop
  and report the mismatch instead of inferring behavior from stale memory,
  filesystem paths, dashboard URLs, or raw receipts.
- Treat task managers as work queues and lifecycle recorders, not as the actors
  doing implementation work. The agent takes, implements, verifies, and reports
  tasks through the manager.
- For single-task intake, require executable lifecycle identifiers, a clear
  rejection, or explicit intake-only documentation. Do not create replacement
  one-task plans to work around raw task receipts that cannot be advanced
  through lifecycle endpoints.
- Treat `gi manager test`, `gi tm test`, `gi манагер тест`,
  `gi менеджер тест`, and equivalent wording as requests to test the currently
  configured task manager end to end. Verify create/load task, next-task or task
  lookup, status update or start, completion, and final readback before doing
  real sprint work. Use a clearly labeled disposable no-op task that requires no
  repository edits, secret access, destructive action, or cross-project
  filesystem access. Stop at the first contract gap, leave the task in the
  safest available state, and report the missing lifecycle operation.

- For sprint-plan intake, verify the manager's executable plan contract before
  sending work. Do not send `kind: sprint-plan` as raw intake and report it as
  an executable sprint; use the documented executable payload, such as
  `type: plan`, `project`, `title`, and non-empty `items[]`, or stop and report
  the contract mismatch.

## Verification

- Complete required checks and the enabled final review internally before one
  final response. Do not send a provisional final, expose successful review
  reminders or repeat an unchanged result after routine review. Use Markdown
  without raw HTML; summarize large file inventories by count, directory and
  reason, retaining requested detail and specific blockers.
- Reread edited files after changes.
- Run the fastest relevant check first.
- Record checks run and failures in the handoff summary.

## Processes

- Ask before closing editors, apps, servers, or other visible processes.
- Launch GUI tools quietly in the background when possible.
