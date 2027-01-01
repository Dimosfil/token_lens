# Codex limit history view

Show the hourly remaining account limits in a dedicated Token Lens web tab.
Use Today, Yesterday, and Two days in server local time. Show the latest
live limits above the chart and refresh both parts on request.

| Scenario | Mechanism and owner | Change and verification |
| --- | --- | --- |
| Open the Codex limits tab | Existing workspace tabs and the index page own the web view | Add the tab in `web/index.html`; check navigation, period switching, and mobile layout. |
| Read the hourly history | The Codex history service owns observations from `codex_limit_snapshots` | Read the existing hour index and render the dashboard's history markup; exercise the normal HTML entry point with an isolated database and verify dates, percentages, gaps, and empty periods. |
| Update current limits and history | The dashboard refresh action and existing live limits endpoint | Refresh the history from the dashboard page and the current widget from `/api/usage-limits`; verify independent error states and preserve the selected period. |

The historical view uses the same SQLite snapshots the collector already writes.
Each plotted limit is identified by group and window. Missing hours stay blank,
and the live reading has its own timestamp. Reuse the dashboard document and
the live endpoint so existing callers retain their response contracts.

## Ten-minute sampling, 2026-12-13

1. Align the existing worker and snapshot keys to ten-minute UTC intervals. Preserve hourly rows and verify duplicate prevention and scheduling in isolated SQLite.
2. Update chart continuity and table wording. Verify mixed history, missing intervals and live server output.
