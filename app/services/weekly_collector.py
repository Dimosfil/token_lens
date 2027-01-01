"""Scheduling and recovery for the single Codex account collector."""
from collections import deque
from contextlib import closing
from datetime import datetime
from itertools import islice
import json
import logging
import sqlite3
from threading import Event, Lock
import time

from app.services.codex_limit_intervals import has_gap, intervals, reconcile
from app.storage.connection import connect, connect_readonly
from app.storage.weekly_usage import refresh_imported, latest_usage, write_interval

LOGGER = logging.getLogger(__name__)
ACTIVE_SECONDS = 30
IDLE_SECONDS = 600
INACTIVE_AFTER = 300
WRITE_RETRY_SECONDS = 2
READ_RETRY_SECONDS = 5


class ImportSignal:
    """Wake only the collector attached to this local server's database."""
    def __init__(self):
        self.event = Event()
        self.lock = Lock()
        self.path = None
        self.through = 0
        self.changed = set()

    def attach(self, path):
        with self.lock:
            self.path = path
            self.through = 0
            self.changed.clear()
            self.event.clear()

    def notify(self, path, through, changed):
        with self.lock:
            if self.path == path:
                self.through = max(through, self.through)
                self.changed.update(changed)
                self.event.set()

    def drain(self):
        with self.lock:
            changed, self.changed = self.changed, set()
            self.event.clear()
            return self.through, changed


IMPORTS = ImportSignal()


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(dt.timestamp()) if dt.utcoffset() is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def observation(ts, measurements, source, cadence):
    if not isinstance(measurements, list):
        return None
    matches = [w for w in measurements if isinstance(w, dict)
               and w.get("group") == "Codex" and w.get("label") == "weekly"]
    if len(matches) != 1:
        return None
    window = matches[0]
    used = window.get("used_percent")
    if type(used) is not int or not 0 <= used <= 100:
        return None
    return ts, 100-used, timestamp(window.get("reset_at")), source, cadence


def record_live(con, ts, measurements, cadence):
    sample = observation(ts, measurements, "live", cadence)
    if not sample:
        return
    with con:
        con.execute("""insert into codex_weekly_observations
                       (ts,remaining,reset_ts,source,cadence) values (?,?,?,?,?)
                       on conflict(ts) do update set remaining=excluded.remaining,
                       reset_ts=excluded.reset_ts, source='live', cadence=excluded.cadence
                       where source='history'""", sample)
        con.execute("delete from codex_weekly_interval_models where end_ts in "
                    "(select end_ts from codex_weekly_intervals where end_ts=? and source='history')", (ts,))
        con.execute("delete from codex_weekly_intervals where end_ts=? and source='history'", (ts,))
        # Check the preceding sample as well: a drop across a long gap does
        # not establish a reliable starting point for the next measurement.
        anchor = con.execute("""select max(end_ts) from codex_weekly_intervals
                                where source='live'""").fetchone()[0]
        if anchor:
            preceding = con.execute("""select ts,cadence from codex_weekly_observations
                                       where source='live' and ts<=? order by ts desc limit 2""",
                                    (anchor,)).fetchall()
            anchored = len(preceding) == 2 and not has_gap(preceding[1], preceding[0])
        else:
            anchored = False
        rows = con.execute("""select * from codex_weekly_observations
                              where ts>=? and source='live' order by ts""", (anchor or 0,))
        reconcile(con, rows, anchored=anchored, through=IMPORTS.through)


def restore(path):
    """Rebuild from the pre-cutover archive and replay live data after a crash."""
    with closing(connect(path)) as con:
        cutoff = con.execute("select min(ts) from codex_weekly_observations where source='live'").fetchone()[0]
        if con.execute("select 1 from codex_limit_snapshots limit 1").fetchone():
            cadence = 3600
            batch = []
            for slot, fetched, raw in con.execute(
                    "select hour_utc,fetched_at,windows_json from codex_limit_snapshots order by hour_utc"):
                ts = timestamp(fetched)
                key = timestamp(slot)
                if ts is None or key is None or (cutoff is not None and ts >= cutoff):
                    continue
                if key % 3600:
                    cadence = IDLE_SECONDS
                try:
                    sample = observation(ts, json.loads(raw), "history", cadence)
                except (TypeError, ValueError):
                    continue
                if sample:
                    batch.append(sample)
            with con:
                con.executemany("""insert or ignore into codex_weekly_observations
                                   (ts,remaining,reset_ts,source,cadence) values (?,?,?,?,?)""", batch)
        # Re-evaluate the exact boundaries with current turns. Keep previously
        # confirmed live measurements when restarting before the first import.
        confirmed = con.execute("""select max(end_ts) from codex_weekly_intervals
                                   where source='live' and quality in ('ok','idle','estimated')""").fetchone()[0]
        through = max(confirmed or 0, IMPORTS.through)
        rows = con.execute("select * from codex_weekly_observations order by ts")
        drops = intervals(rows)
        while chunk := list(islice(drops, 32)):
            with con:
                con.execute("begin immediate")
                for first, last, quality in chunk:
                    if last["source"] == "live" and last["ts"] > through and quality == "ok":
                        quality = "pending"
                    write_interval(con, first, last, quality)
        return True


def poll_period(path, now):
    with closing(connect_readonly(path)) as con:
        active = latest_usage(con, now-INACTIVE_AFTER, now)
    return ACTIVE_SECONDS if active else IDLE_SECONDS


def flush_samples(path, pending):
    """Keep the original fetch times. Only dequeue after committing both series."""
    if not pending:
        return
    with closing(connect(path)) as con:
        con.execute("pragma busy_timeout=250")
        while pending:
            sample, cadence = pending[0]
            sample.save(con, cadence)
            pending.popleft()


def run_collector(config, stop, fetch):
    path = config["analytics_db"]
    restored = False
    due = 0
    period = IDLE_SECONDS
    changed = set()
    pending = deque()
    retrying_read = False
    blocked = False
    while not stop.is_set():
        through, updated = IMPORTS.drain()
        changed.update(updated)
        now = time.time()
        try:
            new_period = poll_period(path, int(now))
            if new_period < period:
                due = now
            period = new_period
        except sqlite3.Error:
            LOGGER.exception("Cannot check Codex activity, retaining previous cadence")
        if now >= due:
            due = (int(now)//period + 1)*period
            try:
                sample = fetch(config)
            except Exception:
                LOGGER.exception("Could not read Codex limits")
                sample = None
            if sample is not None:
                pending.append((sample, period))
            if sample is None and not retrying_read:
                retrying_read = True
                due = min(due, time.time()+READ_RETRY_SECONDS)
            else:
                retrying_read = False
        try:
            flush_samples(path, pending)
            if blocked:
                LOGGER.info("Weekly Codex writes resumed")
                blocked = False
            if not restored:
                restored = restore(path)
            if through:
                with closing(connect(path)) as con, con:
                    con.execute("pragma busy_timeout=250")
                    refresh_imported(con, through, changed)
                changed.clear()
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                if not blocked:
                    LOGGER.warning("SQLite busy, deferring weekly writes (queued=%d)", len(pending))
                blocked = True
            else:
                LOGGER.exception("Weekly Codex database error (queued=%d)", len(pending))
        except Exception:
            LOGGER.exception("Weekly Codex analytics update failed")
        delay = max(0, due-time.time())
        if blocked or pending:
            delay = min(delay, WRITE_RETRY_SECONDS)
        IMPORTS.event.wait(delay)
