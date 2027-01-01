import tempfile
import unittest
import json
from datetime import datetime, timezone
from unittest.mock import patch, Mock
from pathlib import Path

from app.services.codex_limit_intervals import reconcile
from app.storage.connection import connect
from app.storage.schema import init_db
from app.storage.weekly_usage import refresh_imported, watch_import
from app.services import weekly_collector as worker
from app.services.codex_limit_history import capture_codex_limits, LimitSample
from app.services.codex_rate_limits import normalize_rate_limits


class WeeklyIntervals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "test.sqlite")
        init_db(self.db)
        self.con = connect(self.db)
        self.addCleanup(self.con.close)
        worker.IMPORTS.attach(self.db)
        self.addCleanup(worker.IMPORTS.attach, None)

    def sample(self, ts, used):
        windows = [{"group":"Codex", "label":"weekly", "used_percent":used,
                    "reset_at":"1970-01-02T00:00:00Z"}]
        worker.record_live(self.con, ts, windows, 30)

    def test_import_correction_and_late_delete(self):
        for ts in (30,60,90):
            self.sample(ts, ts//30)
        def result():
            return tuple(self.con.execute("select quality,total_tokens from codex_weekly_intervals "
                                          "where end_ts=90").fetchone())
        self.assertEqual(result(), ("pending",0))
        watch = watch_import(self.con)
        with self.con:
            self.usage(75, 120)
        self.assertEqual(watch,{90})
        with self.con:
            refresh_imported(self.con, 100, watch)
        self.assertEqual(result(), ("ok",120))
        watch.clear()
        with self.con:
            self.con.execute("delete from turns where ts=75")
        with self.con:
            refresh_imported(self.con, 101, watch)
        self.assertEqual(result(), ("idle",0))

    def test_gap_restart_consistency(self):
        worker.IMPORTS.notify(self.db, 3000, set())
        for ts in (60,600,630,660,1230,1260):
            self.usage(ts, 50)
        for ts, used in [(30,15),(60,16),(600,17),(630,18),(660,19),
                         (1200,19),(1230,20),(1260,21)]:
            self.sample(ts,used)
        def states():
            return [r[0] for r in self.con.execute(
                "select quality from codex_weekly_intervals order by end_ts")]
        expected = ["partial","gap","partial","ok","gap","ok"]
        self.assertEqual(states(), expected)
        worker.restore(self.db)
        self.assertEqual(states(), expected)

    def test_brief_delay_with_unchanged_weekly_balance_keeps_original_boundary(self):
        worker.IMPORTS.notify(self.db, 3000, set())
        self.usage(75, 120)
        self.usage(160, 180)
        for ts, used in [(30,2),(60,3),(90,3),(143,3),(173,4),(226,5),(256,6)]:
            self.sample(ts, used)
        def result():
            return list(map(tuple, self.con.execute(
                "select start_ts,end_ts,quality,total_tokens from codex_weekly_intervals order by end_ts")))
        expected = [(30,60,"partial",0), (60,173,"ok",300),
                    (173,226,"gap",0), (226,256,"partial",0)]
        self.assertEqual(result(), expected)
        worker.restore(self.db)
        self.assertEqual(result(), expected)

    def test_idle_transition_cannot_hide_missed_active_polls(self):
        worker.IMPORTS.notify(self.db, 3000, set())
        self.usage(380, 50)
        self.usage(940, 70)
        self.usage(990, 80)
        for ts, used, cadence in [(30,1,30),(60,2,30),(390,3,600),
                                  (950,4,30),(980,5,30),(1010,6,600)]:
            worker.record_live(self.con, ts, [{"group":"Codex","label":"weekly",
                "used_percent":used,"reset_at":"1970-01-02T00:00:00Z"}], cadence)
        for _ in range(2):
            self.assertEqual([r[0] for r in self.con.execute(
                "select quality from codex_weekly_intervals order by end_ts")],
                ["partial","gap","partial","idle","ok"])
            worker.restore(self.db)

    def test_history_without_live_uses_actual_time_and_keeps_unknown_mode(self):
        for i in range(3):
            window = {"group":"Codex","label":"weekly","used_percent":i,
                      "reset_at":"1970-01-02T00:00:00Z"}
            self.con.execute("insert into codex_limit_snapshots values (?,?,?)",
                             (f"1970-01-01T0{i}:00:00Z",f"1970-01-01T0{i}:03:00Z",json.dumps([window])))
        self.usage(3750,200)
        self.usage(3800,70)
        self.con.commit()
        for _ in range(2):
            worker.restore(self.db)
        self.assertEqual(tuple(self.con.execute(
            "select mode,total_tokens,quality from codex_weekly_intervals where end_ts=7380").fetchone()),
            ("unknown",70,"ok"))
        self.sample(7380, 3)
        self.assertEqual(self.con.execute(
            "select source from codex_weekly_observations where ts=7380").fetchone()[0], "live")
        self.assertEqual(self.con.execute("select count(*) from codex_weekly_intervals").fetchone()[0],1)

    def test_fast_capture_with_unnamed_spark_and_bad_windows(self):
        def bucket(value):
            return {"secondary":{"usedPercent":value,"windowDurationMins":10080,"resetsAt":86400}}
        for i, value in enumerate((None,-1,101,5,6)):
            payload = normalize_rate_limits({"rateLimitsByLimitId":{
                "codex_bengalfox":bucket(90),"codex":bucket(value)}})
            now = datetime.fromtimestamp(30*i, timezone.utc)
            payload["fetched_at"] = now.isoformat()
            with patch("app.services.codex_limit_history.read_usage_limits",return_value=payload):
                capture_codex_limits({"analytics_db":self.db},now,cadence=30)
        self.assertEqual([r[0] for r in self.con.execute(
            "select remaining from codex_weekly_observations order by ts")], [95,94])
        self.assertEqual(self.con.execute("select count(*) from codex_limit_snapshots").fetchone()[0],1)

    def test_worker_wakes_on_import_then_returns_to_idle(self):
        stop, capture = Mock(), Mock()
        stop.is_set.side_effect = [False,False,False,True]
        self.usage(1010,100)
        self.con.commit()
        with patch.object(worker, "time") as clock, patch.object(worker.IMPORTS.event, "wait"):
            clock.time.side_effect = [1000,1000,1011,1011,1311,1311]
            worker.run_collector({"analytics_db":self.db},stop,capture)
        self.assertEqual([c.args[1] for c in capture.return_value.save.call_args_list],[600,30,600])

    def test_locked_import_does_not_discard_or_delay_next_poll(self):
        def sample(ts, used):
            windows = [{"group":"Codex","label":"weekly","used_percent":used,
                        "reset_at":"1970-01-02T00:00:00Z"}]
            return LimitSample(datetime.fromtimestamp(ts, timezone.utc), windows)

        self.usage(100, 8)
        self.con.commit()
        self.con.execute("begin immediate")
        stop, fetch = Mock(), Mock()
        stop.is_set.side_effect = [False,False,False,True]
        fetch.side_effect = [sample(120,1),sample(150,2)]
        delays = []
        def wait(seconds):
            delays.append(seconds)
            if len(delays) == 2:
                self.con.commit()
        with patch.object(worker, "time") as clock, patch.object(worker.IMPORTS.event, "wait", wait):
            clock.time.side_effect = [120,120,150,150,152,152]
            worker.run_collector({"analytics_db":self.db},stop,fetch)
        self.assertEqual(delays, [2,2,28])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(list(map(tuple, self.con.execute(
            "select ts,remaining from codex_weekly_observations order by ts"))), [(120,99),(150,98)])
        self.assertEqual(self.con.execute("select count(*) from codex_limit_snapshots").fetchone()[0],1)
        self.assertEqual(self.con.execute("select count(*) from codex_weekly_intervals").fetchone()[0],1)

    def test_stale_poll_retries_once_without_moving_regular_schedule(self):
        stop, fetch = Mock(), Mock()
        stop.is_set.side_effect = [False,False,False,True]
        fetch.side_effect = [None,None,Mock()]
        with patch.object(worker, "time") as clock, patch.object(worker.IMPORTS.event, "wait") as wait:
            clock.time.side_effect = [600,600,600,605,605,1200,1200]
            worker.run_collector({"analytics_db":self.db},stop,fetch)
        self.assertEqual([c.args[0] for c in wait.call_args_list], [5,595,600])

    def usage(self, ts, tokens, source="codex", model="A"):
        self.con.execute("""insert into turns
            (response_id,ts,ts_iso,day,thread_id,turn_id,model,source,total_tokens,
             input_tokens,non_cached_input_tokens,imported_at)
            values (?,?,'','','t','t',?,?,?,?,?,'')""",
            (f"{source}-{ts}", ts, model, source, tokens, tokens, tokens))

    def test_missing_samples_and_expired_reset(self):
        self.con.executemany("insert into codex_weekly_observations values (?,?,700,'live',30)",
                             [(30,85),(60,84),(600,84),(630,83),(660,82),(700,80)])
        self.usage(130,100)
        self.usage(625,10)
        self.con.execute("update turns set response_id='codex-estimate:x' where ts=625")
        reconcile(self.con, self.con.execute("select * from codex_weekly_observations order by ts"),
                  through=720)
        rows = self.con.execute("select start_ts,end_ts,total_tokens,quality,has_estimates "
                                "from codex_weekly_intervals order by end_ts")
        self.assertEqual(list(map(tuple, rows)), [(30,60,0,"partial",0),(600,630,10,"gap",1),
                                                 (630,660,0,"idle",0)])

    def test_pilot(self):
        self.con.execute("insert into codex_solo_events values (1,1)")
        self.con.executemany("insert into codex_weekly_observations values (?,?,?,'live',30)",
                             [(30,85,200),(60,84,200),(90,84,200),(120,82,200),
                              (150,81,300),(180,80,300)])
        self.usage(60, 1)
        self.usage(90, 400000)
        self.usage(120, 200000, model="B")
        self.usage(115, 200000, "opencode")
        for _ in range(2):
            with self.con:
                reconcile(self.con, self.con.execute("select * from codex_weekly_observations order by ts"),
                          through=180)
        rows = self.con.execute("select * from codex_weekly_intervals order by end_ts").fetchall()
        self.assertEqual([(r["quality"], r["total_tokens"]) for r in rows],
                         [("partial",1),("ok",600000),("partial",0)])
        self.assertEqual((rows[1]["mode"], rows[1]["tokens_per_point"]), ("solo",300000))
        self.assertEqual(self.con.execute(
            "select count(*) from codex_weekly_interval_models where end_ts=120").fetchone()[0], 2)
