# Codex Rollout Trace Integration

- Enable Codex's own recorder with a user-scoped `CODEX_ROLLOUT_TRACE_ROOT` pointing to ignored local data. Record a short new Codex request using the installed Desktop engine and verify the resulting bundle.
- Use Codex's reduced trace to resolve payloads. Match a captured request and response to the existing detail row by thread, turn, and response IDs. Preserve archived payloads and keep transcript fallback for unavailable bodies.
- Keep trace bodies in the local archive. Expose them through the current task-detail fields, with the existing raw-body retention window. Usage import remains the owner of token counters and billing.
- Verify the actual installed trace format, matching and omission behavior, and the task-detail API against the new call. Report activation separately for already running Desktop processes.

Verification on 2026-12-10 covered a new request with the installed Desktop engine, its v3 capture bundle, and the matched request and response from the live Token Lens detail endpoint. The adapter applies the existing display cutoff without deleting recorder files. Windows user environment configuration applies to newly started Codex processes.
