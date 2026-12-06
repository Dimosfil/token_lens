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
