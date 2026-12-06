# Diagnostics monitoring contract

## Purpose

Token Lens records operational failures from its local HTTP surface and source
integrations so an operator can distinguish a transient service failure from a
configuration, authentication, or quota problem.

## Safety boundary

Diagnostics retain only safe metadata: source, operation, severity, stable
error code, bounded message, occurrence counters, timestamps, and selected
non-sensitive details. They must not store prompts, responses, request bodies,
credentials, authorization headers, or raw external service payloads.

## Event behavior

- Repeated equivalent failures are deduplicated by a stable fingerprint and
  increment an occurrence counter.
- The diagnostics endpoint is read-only and returns aggregate counts, current
  health, recent incidents, and next actions.
- A successful retry does not erase history; it marks the matching event
  resolved and changes current health back to healthy when no recent open error
  remains.
- Successful HTTP requests resolve matching diagnostics after the response body
  has been sent. Diagnostics writes waiting for an import transaction must not
  delay delivery of an otherwise healthy API response.
- The retention window is configurable at the diagnostics query boundary and
  defaults to the recent 7 days; old event rows are compacted during writes.

## Captured sources

- HTTP responses with status 400 or higher and unhandled API exceptions.
- Codex and OpenCode import failures and source warnings.
- Codex app-server unavailable/stale rate-limit snapshots.

## UI guarantee

The Diagnostics tab shows overall health, event totals by source/severity,
latest incident details, and an operator-oriented action for each incident. It
does not expose raw private source content.
