# Raw Log Body Maintenance

- Treat requests to periodically clean or trim old raw log bodies as a
  Token Lens database maintenance task. In `data/analytics.sqlite`, clear only
  `raw_logs.feedback_log_body` for rows outside the current calendar month,
  keep current-month bodies, do not delete `raw_logs` rows, and do not alter
  `turns` or token analytics. After committing the cleanup transaction, run
  `VACUUM` so SQLite returns freed pages to disk, then verify that non-current
  months have zero non-empty bodies and current-month bodies remain.
