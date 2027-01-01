# Source Analytics Query Contract

Updated: 2026-09-22

Token Lens stores normalized usage rows from multiple local sources in the
shared `turns` table, but user-facing analytics must treat each source as a
separate domain. Codex and OpenCode must not share task aggregation rules unless
the rule is explicitly source-neutral.

## Codex

Codex source rows describe exact model-response usage records, response usage
events, or fallback post-sampling context estimates. A Codex chat is identified
by `thread_id`.

Codex task lists and bucket detail views must aggregate by `thread_id`, not by
`thread_id + turn_id`. One visible Codex task row means one chat:

- one transcript `token_usage_record` with its own response usage is one model
  call, whether it followed a user message or an agent tool step;
- `usage_events` counts imported usage rows, including fallback estimates;
  `model_calls` counts the exact response-level rows whenever at least one is
  available, even when the same chat or bucket also contains fallback estimates;
- `total_tokens` and diagnostic `log_total_tokens` sum imported usage totals;
- `total_tokens_per_call` divides exact-response token totals by exact calls;
  fallback estimates remain in `total_tokens` but never enter this average;
- reasoning, input, cached-input, output, and cost fields are summed across the
  chat;
- aggregate rows use `turn_id = "chat:{thread_id}"` so task detail can expand
  all imported calls for the chat.

Codex chat names come from Codex session metadata plus the local Codex
`state_5.sqlite` `threads.title` field when available. The state title should
win over first-message-derived names because it matches the Codex sidebar more
closely. When Codex wraps a request with attachment metadata, the visible chat
name must be derived from the `My request:` section (including the legacy
`My request for Codex:` form), not from file paths or the attachment safety
notice. If no usable title exists, UI surfaces may show a stable short
`Chat <thread-id-suffix>` fallback instead of pretending the row has a task
topic.

Codex state `threads.tokens_used` remains diagnostic `state_tokens_used`. It may
validate the final cumulative sum for a completed transcript, but it must never
create calls, replace response-level usage, inflate time buckets, or be divided
into a per-call value.

User-facing tables must label the usage-log values as `Observed total` and
`Observed / call`. Time buckets, task rows, top-session ordering, alerts, and
charts use these observed values. A detail view may show `state_tokens_used`
only with an explicit diagnostic label and no implication that it is account
usage, billable tokens, or session cost. Exact Codex account consumption is not
available from this field; account-limit windows remain a separate app-server
data source.

Configured Codex session transcripts are the primary exact call source. Import
only `token_usage_record.payload.usage` metadata after `session_meta` confirms
the thread. Do not persist prompts, assistant text, tool output, or other
transcript bodies as part of usage import.

`post_sampling_token_usage` rows contain a total/context estimate but no
reliable input, cached-input, output, or reasoning breakdown. Detail API rows
must mark that distinction with `usage_only = true` and
`token_breakdown_available = false`; the UI must render unavailable components
as unknown rather than as real zero values. Archived raw events can supply
request and response payloads for the same thread, turn, and model.

Exact Codex calls can also read a local Rollout Trace v3 by matching thread,
turn, and response IDs. Preserve already captured payloads and fill missing
ones from complete inference request and response references before applying
the transcript fallback. Respect the configured raw-body display cutoff and
leave trace bodies in the local archive. Never infer a provider payload from
thread metadata or token counts.

When an exact Codex transcript filename under the configured session path
contains the selected analytics `thread_id`, the detail service may read that
file on demand and attach user/assistant messages inside exact `task_started`
turn boundaries. Transcript text is response-only private data: it must not be
written to `turns`, `raw_logs`, application logs, project memory, or import
state. Existing captured request/response payloads win over transcript fallback.
Unsafe thread IDs, mismatched session metadata, malformed records, and unknown
record types fail closed without widening the filesystem search.

Raw-only Codex rows are still Codex-specific. They represent chats with recent
raw activity but no usage row and should remain `has_usage = 0`.

## OpenCode

OpenCode source rows describe message or token-tracker usage records. An
OpenCode chat/session is identified by `thread_id`.

OpenCode task lists and bucket detail views also aggregate by `thread_id`, but
they must use OpenCode-specific query paths because OpenCode has no Codex raw
log fallback and does not use Codex invalid-usage filtering. Aggregate rows use
`turn_id = "chat:{thread_id}"` for full-session detail expansion.

OpenCode call detail can read a transport capture from the configured local
archive. Resolve it by the same step event ID, session ID, and assistant
message ID. Ignore missing, expired, malformed, or mismatched captures. A
numeric token count in a legacy OpenCode payload field is unavailable as a
body. Capture bodies stay in the local archive, and detail enrichment does
not alter usage rows.

## Shared Rules

Range filtering, source filtering, bucket labels, and calendar bucket filling
may be shared helpers. Query functions that define task identity, raw fallback,
invalid usage filtering, detail expansion, or source-specific counters must
remain source-specific.

Task, aggregate-bucket, and bucket-detail tables support stable client-side
sorting for every visible column. Separate-task and bucket-detail tables default
to `finished_at` descending so the newest activity remains first. Aggregate
tables default to period descending. User-selected sort state remains active
across automatic data refreshes for the lifetime of the page.
