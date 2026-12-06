# Instruction Kit Update 2026-12-06

Update the Token Lens GI kit from `2026.07.04.1` to `2026.12.04.2`.

- [x] Confirm the project, installed version, accepted source and pending migrations.
- [x] Apply the migration changes while preserving project commands, settings and existing work.
- [x] Verify file delivery, command routing, update checks and relevant RAG configuration.
- [x] Record and recheck the installed version after verification. The checker reports zero pending migrations.

Installation checks cover all 228 command aliases, Work and Complete context,
PowerShell and JSON parsing, the OpenCode plugin syntax, the disabled code
intelligence adapter, and Git whitespace checks. The upstream bootstrap and
task-review regressions passed. The upstream routing suite stopped at its own
entrypoint size check. The installed Token Lens entrypoint meets the budget.

The existing RAG index has stale and missing files. Its rebuild reads the Git
index, so it would omit new untracked rules in this update. Leave rebuild
markers unchanged until all affected files are tracked and checked. Vector
retrieval remains disabled. Host hook trust and live activation are pending
verification. Existing unrelated changes block automatic commit and push.

## Follow-up to 2026.12.06.1

- [x] Find the accepted update and compare the affected files with the installed kit.
- [x] Update source verification and test successful refresh, failed fetch, and unreadable version handling.
- [x] Record the migration and verify that no migrations remain pending.

The checker refreshed the configured repository with the consumer specified in
`GENERAL_INSTRUCTIONS_HOME`. In isolated checks, failed fetch with a stale cache
and an invalid version both reported an unknown pending count. No RAG indexer,
data source or host hook definition changed. Existing product work remains local.
