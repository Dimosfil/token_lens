import http.client
import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.api.handlers import AnalyticsHandler
from app.api.server import ExclusiveThreadingHTTPServer
from app.services import weekly_analytics
from app.services.codex_limit_intervals import reconcile
from app.storage.connection import connect, connect_readonly
from app.storage.schema import init_db


DAY = 86400
NOW = 1_800_000_000
REPORT = "/api/codex-limit-analytics"
SWITCH = "/api/codex-solo-mode"


class WeeklyApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "analytics.sqlite")
        init_db(self.db)
        for target in ("diagnostics_service", "analytics_service"):
            stub = patch(f"app.api.handlers.{target}")
            self.addCleanup(stub.stop)
            mock = stub.start()
            if target == "analytics_service":
                self.account = mock.usage_limits
        clock = patch.object(weekly_analytics, "time")
        self.clock = clock.start()
        self.clock.time.return_value = NOW
        self.addCleanup(clock.stop)
        self.httpd = ExclusiveThreadingHTTPServer(("127.0.0.1", 0), AnalyticsHandler)
        self.httpd.analytics_db = self.db
        thread = threading.Thread(target=self.httpd.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.httpd.shutdown)

    def request(self, path=REPORT, body=None, expected=200):
        with closing(http.client.HTTPConnection(*self.httpd.server_address, timeout=5)) as client:
            client.request("GET" if body is None else "POST", path,
                           None if body is None else json.dumps(body), {"Content-Type": "application/json"})
            response = client.getresponse()
            data = response.read()
            self.assertEqual(response.status, expected, data)
            self.account.assert_not_called()
            return json.loads(data) if expected == 200 else None

    def seed(self):
        with closing(connect(self.db)) as con, con:
            con.executemany(
                """insert into codex_weekly_observations(ts,remaining,reset_ts,source,cadence)
                   values (?,90,?,?,600)""",
                [(NOW - 60 * DAY, NOW - 53 * DAY, "history"), (NOW, NOW + DAY, "live")],
            )
            samples = [
                (32, 1, "unknown", "history", "ok", [("A", "low", 100)]),
                (4, 1, "solo", "live", "ok", [("A", "low", 100), ("A", "high", 100)]),
                (3, 3, "solo", "live", "ok", [("A", "low", 100), ("B", "high", 200)]),
                (2, 1, "mixed", "live", "switch", [("B", "low", 500)]),
                (1, 1, "shared", "live", "gap", [("B", "low", 900)]),
            ]
            for days, points, mode, source, quality, models in samples:
                ts = NOW - days * DAY
                reset = NOW + DAY if days < 5 else ts + DAY
                total = sum(row[2] for row in models)
                con.execute("""
                    insert into codex_weekly_intervals
                      (start_ts,end_ts,reset_ts,before_pct,after_pct,points,duration,mode,
                       source,quality,total_tokens,tokens_per_point,has_estimates)
                    values (?,?,?,90,?,?,60,?,?,?,?,?,?)
                """, (ts - 60, ts, reset, 90 - points, points, mode, source, quality, total,
                      total / points, int(quality == "gap")))
                con.executemany("""
                    insert into codex_weekly_interval_models
                      (end_ts,model,reasoning_effort,model_calls,total_tokens,non_cached_input_tokens,
                       cached_input_tokens,output_tokens,reasoning_output_tokens)
                    values (?,?,?,1,?,?,50,10,5)
                """, [(ts, name, effort, tokens, tokens - 60) for name, effort, tokens in models])

    def test_summary_before_pagination_and_weighted_weeks(self):
        self.seed()
        result = self.request(REPORT + "?limit=2")
        self.assertEqual(result["models"], ["A", "B"])
        self.assertEqual(result["summary"], {
            "average": 120, "median": 100, "points": 5, "count": 5,
            "eligible_count": 3, "solo_count": 2, "change_percent": 25, "change_reason": None,
        })
        self.assertEqual([r["average"] for r in result["chart"]], [100, 125])
        self.assertEqual(result["coverage"]["history_count"], 1)
        self.assertEqual(result["coverage"]["gaps"], 1)
        self.assertEqual(len(result["intervals"][0]["quality"]), 2)
        self.assertFalse(result["intervals"][1]["eligible"])
        page = self.request(REPORT + "?cursor=" + str(result["next_cursor"]))
        self.assertEqual(page["summary"], result["summary"])
        self.assertEqual(len(page["intervals"]), 3)
        self.assertIsNone(page["next_cursor"])
        self.assertEqual(page["intervals"][0]["models"][0]["model"], "B")

    def test_filter_by_model_not_effort(self):
        self.seed()
        single = self.request(REPORT + "?model=A&mode=solo")
        self.assertEqual(single["summary"]["average"], 200)
        self.assertEqual(len(single["intervals"][0]["models"]), 2)
        self.assertIsNone(single["summary"]["change_percent"])
        multiple = self.request(REPORT + "?model=__multiple__")
        self.assertEqual(multiple["summary"]["points"], 3)
        self.assertEqual(multiple["summary"]["count"], 1)
        history = self.request(REPORT + "?origin=history")
        self.assertEqual(history["intervals"][0]["mode"], "unknown")
        ts = NOW - 4 * DAY
        day = self.request(REPORT + f"?start_ts={ts}&end_ts={ts}")
        self.assertEqual(day["summary"]["count"], 1)

    def test_empty_and_invalid_filters(self):
        result = self.request()
        self.assertIsNone(result["summary"]["average"])
        self.assertIsNone(result["summary"]["median"])
        self.assertTrue(result["summary"]["change_reason"])
        self.assertEqual(result["chart"], [])
        self.assertEqual(result["solo"], {"enabled": False, "changed_at": None})
        self.httpd.weekly_enabled = False
        self.assertEqual(self.request()["coverage"]["status"], "Сбор отключён")
        for query in ("cursor=x", "start_ts=13&end_ts=12", "mode=invalid", "origin=other"):
            self.request(REPORT + "?" + query, expected=400)

    def test_toggle_only_on_valid_change_and_survive_reopen(self):
        for body in ({}, {"enabled": 1}, {"enabled": "true"}, {"enabled": True, "extra": 0}):
            self.request(SWITCH, body, expected=400)
        self.assertIsNone(self.request(SWITCH, {"enabled": False})["changed_at"])
        result = self.request(SWITCH, {"enabled": True})
        self.assertEqual(result, {"enabled": True, "changed_at": NOW})
        self.clock.time.return_value += 8 * DAY
        self.assertEqual(self.request(SWITCH, {"enabled": True}), result)
        self.assertEqual(self.request()["solo"], result)
        self.assertFalse(self.request(SWITCH, {"enabled": False})["enabled"])
        with closing(connect_readonly(self.db)) as con:
            self.assertEqual(con.execute("select count(*) from codex_solo_events").fetchone()[0], 2)

    def test_change_midpoint_then_pending_import_and_confirmation(self):
        self.clock.time.return_value = NOW - 45
        self.request(SWITCH, {"enabled": True})
        self.clock.time.return_value = NOW
        with closing(connect(self.db)) as con:
            with con:
                con.executemany(
                    "insert into codex_weekly_observations values (?,?,?,'live',30)",
                    [(NOW - i * 30, 80 + i, NOW + DAY) for i in range(4)],
                )
                con.executemany("""
                    insert into turns
                      (response_id,ts,ts_iso,day,thread_id,turn_id,model,total_tokens,
                       input_tokens,non_cached_input_tokens,imported_at)
                    values (?,?,'','','t','t','A',300,300,300,'')
                """, [("before", NOW - 30), ("after", NOW)])
                ordered = "select * from codex_weekly_observations order by ts"
                reconcile(con, con.execute(ordered), through=NOW - 30)
            pending = self.request()
            self.assertEqual([r["mode"] for r in pending["intervals"]], ["solo", "mixed", "shared"])
            self.assertEqual(pending["summary"]["eligible_count"], 0)
            with con:
                reconcile(con, con.execute(ordered), through=NOW)
            fresh = self.request()
            self.assertEqual(fresh["summary"]["average"], 300)
            self.assertEqual(fresh["summary"]["solo_count"], 1)
            self.assertEqual(fresh["intervals"][0]["models"][0]["model_calls"], 1)
            self.assertEqual(fresh["coverage"]["status"], "Сбор активен")
            self.clock.time.return_value += DAY
            self.assertEqual(self.request()["coverage"]["status"], "Последний замер устарел")
