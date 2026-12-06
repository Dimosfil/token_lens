from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from app.api import handlers
from app.core.types import ImportStats
from app.services import data_refresh
from desktop import mini_client


class BackgroundImportTests(unittest.TestCase):
    def test_limits_response_precedes_diagnostics(self):
        handler = mock.Mock()
        snapshot = {"ok": True, "windows": []}
        calls = mock.Mock()
        with (
            mock.patch.object(handlers.analytics_service, "usage_limits", return_value=snapshot),
            mock.patch.object(handlers, "send_json", calls.send),
            mock.patch.object(handlers.analytics_service, "record_usage_limits_status", calls.record),
        ):
            handlers.AnalyticsHandler.handle_api(handler, "/api/usage-limits", {})
        self.assertEqual(calls.mock_calls, [mock.call.send(handler, snapshot), mock.call.record(snapshot)])

    def test_automatic_import_skips_occupied_lock(self):
        with data_refresh.IMPORT_LOCK, mock.patch.object(data_refresh, "_run_import_locked") as run:
            self.assertFalse(data_refresh.run_scheduled_import(120))
            run.assert_not_called()

    def test_automatic_import_respects_interval_after_manual_completion(self):
        for seconds_ago, expected in ((10, False), (121, True)):
            with (
                self.subTest(seconds_ago=seconds_ago),
                mock.patch.object(data_refresh, "IMPORT_STATE", data_refresh.ImportRunState(
                    status="succeeded",
                    completed_at=(datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat(),
                )),
                mock.patch.object(data_refresh, "_run_import_locked") as run,
            ):
                self.assertEqual(data_refresh.run_scheduled_import(120), expected)
                self.assertEqual(run.call_count, int(expected))
                self.assertFalse(data_refresh.IMPORT_LOCK.locked())

    def test_http_response_does_not_wait_for_diagnostics_write(self):
        entered = threading.Event()
        release = threading.Event()

        def slow_diagnostics(*_args):
            entered.set()
            release.wait(5)

        server = ThreadingHTTPServer(("127.0.0.1", 0), handlers.AnalyticsHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        opener = build_opener(ProxyHandler({}))
        with (
            mock.patch.object(handlers.analytics_service, "data_state", return_value={"version": 1}),
            mock.patch.object(handlers.diagnostics_service, "resolve_events", side_effect=slow_diagnostics),
        ):
            thread.start()
            try:
                with opener.open(f"http://127.0.0.1:{server.server_port}/api/state?include_raw=0", timeout=2) as response:
                    self.assertEqual(json.load(response), {"version": 1})
                self.assertTrue(entered.wait(2))
                self.assertFalse(release.is_set())
            finally:
                release.set()
                server.shutdown()
                server.server_close()
                thread.join(2)

    def test_http_acknowledges_and_coalesces_slow_import(self):
        entered = threading.Event()
        release = threading.Event()

        def slow_import():
            entered.set()
            if not release.wait(5):
                raise RuntimeError("test import was not released")
            return ImportStats(imported=1)

        server = ThreadingHTTPServer(("127.0.0.1", 0), handlers.AnalyticsHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        opener = build_opener(ProxyHandler({}))
        url = f"http://127.0.0.1:{server.server_port}/api/import?background=1"
        with (
            mock.patch.object(data_refresh, "IMPORT_STATE", data_refresh.ImportRunState()),
            mock.patch.object(data_refresh, "source_warnings", return_value=[]),
            mock.patch.object(data_refresh, "import_codex_logs", side_effect=slow_import) as importer,
            mock.patch.object(data_refresh, "import_opencode_sources", return_value=ImportStats()),
            mock.patch.object(data_refresh.diagnostics_service, "resolve_events"),
            mock.patch.object(data_refresh, "LOGGER"),
        ):
            server_thread.start()
            try:
                with opener.open(Request(url, method="POST"), timeout=2) as response:
                    accepted = json.load(response)
                self.assertTrue(accepted["accepted"])
                self.assertEqual(accepted["import_status"]["status"], "queued")
                self.assertTrue(entered.wait(2))
                self.assertEqual(data_refresh.import_status()["status"], "running")
                with opener.open(Request(url, method="POST"), timeout=2) as response:
                    repeated = json.load(response)
                self.assertFalse(repeated["accepted"])
                self.assertEqual(repeated["import_status"]["status"], "running")
                self.assertFalse(release.is_set())
                importer.assert_called_once()
            finally:
                release.set()
                acquired = data_refresh.IMPORT_LOCK.acquire(timeout=3)
                if acquired:
                    data_refresh.IMPORT_LOCK.release()
                server.shutdown()
                server.server_close()
                server_thread.join(2)
            self.assertTrue(acquired, "background import did not release the shared lock")
            self.assertEqual(data_refresh.import_status()["status"], "succeeded")
            self.assertEqual(data_refresh.import_status()["stats"]["imported"], 1)

    def test_background_failure_is_visible_and_releases_lock(self):
        with (
            mock.patch.object(data_refresh, "IMPORT_STATE", data_refresh.ImportRunState()),
            mock.patch.object(data_refresh, "_run_import_locked", side_effect=RuntimeError("failed")),
            mock.patch.object(data_refresh, "LOGGER"),
        ):
            self.assertTrue(data_refresh.request_background_import()["accepted"])
            acquired = data_refresh.IMPORT_LOCK.acquire(timeout=2)
            if acquired:
                data_refresh.IMPORT_LOCK.release()
            self.assertTrue(acquired)
            self.assertEqual(data_refresh.import_status()["status"], "failed")
            self.assertIsNotNone(data_refresh.import_status()["completed_at"])

    def test_thread_start_failure_releases_reservation(self):
        with (
            mock.patch.object(data_refresh, "IMPORT_STATE", data_refresh.ImportRunState()),
            mock.patch.object(data_refresh.threading, "Thread") as thread,
            mock.patch.object(data_refresh, "LOGGER"),
        ):
            thread.return_value.start.side_effect = RuntimeError("cannot start thread")
            with self.assertRaises(RuntimeError):
                data_refresh.request_background_import()
            self.assertFalse(data_refresh.IMPORT_LOCK.locked())
            self.assertEqual(data_refresh.import_status()["status"], "failed")

    def test_background_request_reuses_synchronous_import(self):
        with data_refresh.IMPORT_LOCK, mock.patch.object(data_refresh.threading, "Thread") as thread:
            self.assertFalse(data_refresh.request_background_import()["accepted"])
            thread.assert_not_called()

    def test_synchronous_http_import_contract_is_preserved(self):
        handler = mock.Mock()
        handler.path = "/api/import"
        with (
            mock.patch.object(handlers, "run_import", return_value=ImportStats(imported=2)),
            mock.patch.object(handlers, "request_background_import") as background,
            mock.patch.object(handlers, "send_json") as send,
        ):
            handlers.AnalyticsHandler.do_POST(handler)
        background.assert_not_called()
        self.assertEqual(send.call_args.args[1]["imported"], 2)


class MiniRefreshWorkflowTests(unittest.TestCase):
    def test_import_status_shows_elapsed_time(self):
        started_at = "2026-10-20T08:00:00+00:00"
        for status in ("queued", "running"):
            with self.subTest(status=status), mock.patch.object(
                mini_client.time, "time", return_value=datetime.fromisoformat(started_at).timestamp() + 84,
            ):
                self.assertEqual(
                    mini_client.refresh_status_text({"status": status, "started_at": started_at}),
                    "Updating data · 1:24 elapsed",
                )

    def make_app(self):
        app = mini_client.MiniClientApp.__new__(mini_client.MiniClientApp)
        app.api = mock.Mock()
        app.api.get_json.return_value = {"version": 8, "import_status": {"status": "running"}}
        app.api.post_json.return_value = {"accepted": True, "import_status": {"status": "queued"}}
        app.load_rows = mock.Mock(return_value=[{"thread_id": "sample"}])
        app.load_source_context = mock.Mock(return_value={"source": "codex"})
        app.mark_source_context_refreshed = mock.Mock()
        app.render_rows = mock.Mock()
        app.set_checked_status = mock.Mock()
        app.status_var = mock.Mock()
        app._ui = lambda callback: callback()
        return app

    def test_startup_and_manual_refresh_use_only_lightweight_state(self):
        request = {"source": "codex", "query": {"source": "codex"}}
        for manual in (False, True):
            with self.subTest(manual=manual):
                app = self.make_app()
                app.refresh_once(manual, request)
                app.api.get_json.assert_called_once_with("/api/state", {"include_raw": 0})
                if manual:
                    app.api.post_json.assert_called_once_with("/api/import", {"background": 1})
                    app.set_checked_status.assert_called_once_with({"status": "queued"})
                else:
                    app.api.post_json.assert_not_called()
                app.render_rows.assert_called_once_with(
                    [{"thread_id": "sample"}], 8, {"source": "codex"}, {"status": "running"}, None,
                )

    def test_timeout_keeps_rows_and_checks_connectivity(self):
        for probe_error, expected in (
            (None, "Backend busy · Request timed out; backend is responding; retrying"),
            (TimeoutError("timed out"), "Backend busy · Server responds slowly; retrying"),
            (URLError(TimeoutError("timed out")), "Backend busy · Server responds slowly; retrying"),
            (URLError(ConnectionRefusedError("refused")), "Backend offline"),
        ):
            with self.subTest(probe_error=probe_error):
                app = self.make_app()
                app.api.get_json.side_effect = probe_error
                app.handle_api_error(TimeoutError("timed out"))
                app.api.get_json.assert_called_once_with("/api/state", {"include_raw": 0}, probe=True)
                self.assertTrue(app.status_var.set.call_args.args[0].startswith(expected))
                app.render_rows.assert_not_called()

    def test_import_completion_or_failure_updates_status_without_version_change(self):
        for status, expected in (
            ({"status": "queued"}, "Backend busy · Updating data"),
            ({"status": "running"}, "Backend busy · Updating data"),
            ({"status": "succeeded"}, "Backend online · Checked"),
            ({"status": "failed", "error": "source locked"}, "Backend online · Import error: source locked"),
        ):
            with self.subTest(status=status):
                app = self.make_app()
                app.data_version = 8
                app.api.get_json.return_value = {"version": 8, "import_status": status}
                app.should_refresh_source_context = mock.Mock(return_value=False)
                app.set_checked_status = lambda status, warnings: mini_client.MiniClientApp.set_checked_status(app, status, warnings)
                app.poll_once({"source": "codex"})
                self.assertTrue(app.status_var.set.call_args.args[0].startswith(expected))
                app.render_rows.assert_not_called()

    def test_recovery_health_check_is_lightweight(self):
        api = mock.Mock()
        self.assertTrue(mini_client.wait_for_api(api))
        api.get_json.assert_called_once_with("/api/state", {"include_raw": 0}, probe=True)


if __name__ == "__main__":
    unittest.main()
