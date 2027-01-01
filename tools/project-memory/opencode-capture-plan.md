# OpenCode Request Capture Plan

- OpenCode V2 transport hooks own capture of serialized HTTP bodies and WebSocket frames. A separately loaded plugin records primary model exchanges. Pixset packaging and configuration stay outside the integration.
- Associate transport observations with matching OpenCode step events for the same session and time interval. Use event and assistant message identifiers when resolving a saved call. Never match different chats or select a body by token counts.
- Write one atomic JSON Lines record per step into the local capture directory. Token Lens reads it through the existing task detail service. Use the existing raw-body retention window for access and expiry. Keep counters, analytics schema, and ingestion independent of captured bodies.
- Verify separate plugin loading, multiple calls in one session, retries, large and streaming bodies, stale files, and the normal task-detail path against isolated data.

Verification on 2026-12-09 covered the isolated OpenCode plugin loader and real HTTP hooks, the generated capture read through Token Lens's HTTP detail endpoint, and the focused plugin and Python tests. The live personal OpenCode profile is outside this verification.
