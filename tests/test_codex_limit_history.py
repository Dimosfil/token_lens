from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from app.services import codex_limit_history as history
from app.storage.connection import connect, connect_readonly
from app.storage.schema import init_db


class CodexLimitHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = str(Path(temp.name) / "analytics.sqlite")
        init_db(self.db)
        self.config = {"analytics_db": self.db, "codex_rate_limits_cache_seconds": 3}
        self.now = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
        self.windows = [
            {"display_name": "Codex", "label": "5h", "used_percent": 42, "reset_at": None},
            {"display_name": "Spark", "label": "5h", "used_percent": 17, "reset_at": None},
        ]
        self.snapshot = {
            "ok": True, "source": "codex_app_server", "fetched_at": "2026-12-06T09:00:04+00:00",
            "windows": self.windows,
        }

    def rows(self):
        con = connect_readonly(self.db)
        try:
            return con.execute("select * from codex_limit_snapshots order by hour_utc").fetchall()
        finally:
            con.close()

    def test_records_fresh_windows_once_per_hour(self):
        second = {**self.snapshot, "fetched_at": "2026-12-06T10:00:02+00:00"}
        with patch.object(history, "read_usage_limits", side_effect=[self.snapshot, second]) as read:
            self.assertTrue(history.capture_codex_limits(self.config, self.now))
            self.assertFalse(history.capture_codex_limits(self.config, self.now.replace(minute=50)))
            self.assertTrue(history.capture_codex_limits(self.config, self.now.replace(hour=10)))
            self.assertEqual(read.call_count, 2)
            self.assertTrue(all(call.args[0]["codex_rate_limits_cache_seconds"] == 0 for call in read.call_args_list))

        first_row, second_row = self.rows()
        self.assertEqual(first_row["hour_utc"], "2026-12-06T09:00:00Z")
        self.assertEqual(first_row["fetched_at"], "2026-12-06T09:00:04Z")
        self.assertEqual(second_row["hour_utc"], "2026-12-06T10:00:00Z")
        self.assertEqual(json.loads(first_row["windows_json"]), [
            {"group": "Codex", "label": "5h", "used_percent": 42, "reset_at": None},
            {"group": "Spark", "label": "5h", "used_percent": 17, "reset_at": None},
        ])

    def test_skips_failed_stale_cached_and_empty_reads(self):
        for overrides in ({"ok": False}, {"stale": True}, {"cached": True}, {"windows": []}):
            with self.subTest(overrides=overrides):
                with patch.object(history, "read_usage_limits", return_value={**self.snapshot, **overrides}):
                    self.assertFalse(history.capture_codex_limits(self.config, self.now))
        self.assertEqual(self.rows(), [])

    def test_observation_crossing_hour_boundary_uses_actual_fetch_time(self):
        with patch.object(history, "read_usage_limits", return_value=self.snapshot):
            before_boundary = self.now.replace(hour=8, minute=59)
            self.assertTrue(history.capture_codex_limits(self.config, before_boundary))
            self.assertFalse(history.capture_codex_limits(self.config, before_boundary))
            self.assertFalse(history.capture_codex_limits(self.config, self.now))
        self.assertEqual([row["hour_utc"] for row in self.rows()], ["2026-12-06T09:00:00Z"])

    def test_schema_upgrade_preserves_existing_analytics(self):
        con = connect(self.db)
        try:
            with con:
                con.execute("drop table codex_limit_snapshots")
                con.execute(
                    """
                    insert into diagnostics_events (fingerprint, first_seen, last_seen, source, operation, message)
                    values ('existing', 'first', 'last', 'codex', 'earlier read', 'prior event')
                    """
                )
            init_db(self.db)
            self.assertEqual(self.rows(), [])
            self.assertEqual(con.execute("select fingerprint from diagnostics_events").fetchone()[0], "existing")
        finally:
            con.close()

    def test_worker_starts_immediately_and_waits_until_utc_hour_boundary(self):
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        with patch.object(history.time, "time", side_effect=[3665, 3670]), patch.object(
            history, "capture_codex_limits"
        ) as capture:
            history.collect_codex_limit_history(self.config, stop)
        capture.assert_called_once_with(self.config, datetime.fromtimestamp(3665, timezone.utc))
        stop.wait.assert_called_once_with(3530)
