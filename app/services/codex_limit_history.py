from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import logging
import sqlite3
from threading import Event
import time

from app.services.codex_account_service import read_usage_limits
from app.services.weekly_collector import record_live, run_collector
from app.storage.connection import connect, connect_readonly
from app.storage.repositories import (
    has_codex_limit_snapshot,
    insert_codex_limit_snapshot,
    list_codex_limit_snapshots,
)


LOGGER = logging.getLogger("token_lens.codex_limit_history")
SAMPLE_MINUTES = 10
SAMPLE_INTERVAL = timedelta(minutes=SAMPLE_MINUTES)


def _utc_text(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _slot_key(value: datetime) -> str:
    utc = value.astimezone(timezone.utc)
    minute = utc.minute - utc.minute % SAMPLE_MINUTES
    return _utc_text(utc.replace(minute=minute, second=0, microsecond=0))


@dataclass(frozen=True)
class LimitObservation:
    slot: datetime
    fetched_at: datetime
    remaining_percent: int
    reset_at: str | None


def read_codex_limit_history(
    con: sqlite3.Connection, start: datetime, end: datetime,
) -> dict[tuple[str, str], list[LimitObservation]]:
    start = start.astimezone(timezone.utc)
    end = end.astimezone(timezone.utc)
    series: dict[tuple[str, str], list[LimitObservation]] = {}
    # Legacy rows use the top of the hour even for observations later in that hour.
    first_key = _utc_text(start.replace(minute=0, second=0, microsecond=0))
    for row in list_codex_limit_snapshots(con, first_key, _slot_key(end)):
        try:
            windows = json.loads(row["windows_json"])
            slot = datetime.fromisoformat(row["hour_utc"].replace("Z", "+00:00"))
            fetched_at = datetime.fromisoformat(row["fetched_at"].replace("Z", "+00:00"))
        except ValueError:
            continue
        if not isinstance(windows, list) or slot.tzinfo is None or fetched_at.tzinfo is None:
            continue
        if not start <= fetched_at < end:
            continue

        seen: set[tuple[str, str]] = set()
        for window in windows:
            if not isinstance(window, dict):
                continue
            group, label = window.get("group"), window.get("label")
            used = window.get("used_percent")
            if not isinstance(group, str) or not isinstance(label, str) or type(used) is not int:
                continue
            key = (group, label)
            if not group or not label or not 0 <= used <= 100 or key in seen:
                continue
            seen.add(key)
            reset_at = window.get("reset_at")
            series.setdefault(key, []).append(
                LimitObservation(slot, fetched_at, 100 - used, reset_at if isinstance(reset_at, str) else None)
            )
    return series


@dataclass(frozen=True)
class LimitSample:
    fetched_at: datetime
    measurements: list[dict]

    def save(self, con, cadence):
        with con:
            saved = insert_codex_limit_snapshot(
                con, _slot_key(self.fetched_at), _utc_text(self.fetched_at),
                json.dumps(self.measurements, ensure_ascii=False, separators=(",", ":")),
            )
            if cadence:
                record_live(con, int(self.fetched_at.timestamp()), self.measurements, cadence)
        return saved


def fetch_sample(config: dict) -> LimitSample | None:
    started = time.monotonic()
    snapshot = read_usage_limits({**config, "codex_rate_limits_cache_seconds": 0})
    elapsed = time.monotonic() - started
    windows = snapshot.get("windows")
    if (
        snapshot.get("source") != "codex_app_server"
        or not snapshot.get("ok")
        or snapshot.get("stale")
        or snapshot.get("cached")
        or not windows
    ):
        LOGGER.warning("Limit read skipped after %.1fs (ok=%s stale=%s cached=%s)",
                       elapsed, snapshot.get("ok"), snapshot.get("stale"), snapshot.get("cached"))
        return None
    if elapsed >= 15:
        LOGGER.warning("Slow Codex limit read: %.1fs", elapsed)

    fetched_at = datetime.fromisoformat(snapshot["fetched_at"])
    if fetched_at.utcoffset() is None:
        raise ValueError("Codex limit snapshot has no time zone")
    fetched_at = fetched_at.astimezone(timezone.utc)
    measurements = [
        {
            "group": (window["limit_id"] if window["display_name"] == "Codex"
                      and window.get("limit_id") not in (None, "", "codex") else window["display_name"]),
            "label": window["label"],
            "used_percent": window["used_percent"],
            "reset_at": window["reset_at"],
        }
        for window in windows
        if window.get("label") != "weekly" or window.get("window_duration_mins") in (None, 10080)
    ]
    return LimitSample(fetched_at, measurements) if measurements else None


def capture_codex_limits(config: dict, started_at: datetime, *, cadence=None) -> bool:
    db_path = config["analytics_db"]
    if cadence is None:
        with closing(connect_readonly(db_path)) as con:
            if has_codex_limit_snapshot(con, _slot_key(started_at)):
                return False
    sample = fetch_sample(config)
    if sample is None:
        return False
    with closing(connect(db_path)) as con:
        return sample.save(con, cadence)


def collect_codex_limit_history(config: dict, stop: Event) -> None:
    if config.get("codex_weekly_analytics_enabled", True):
        run_collector(config, stop, fetch_sample)
        return
    while not stop.is_set():
        started = time.time()
        try:
            capture_codex_limits(config, datetime.fromtimestamp(started, timezone.utc))
        except Exception:
            LOGGER.exception("Could not save a Codex limit snapshot")

        seconds = SAMPLE_INTERVAL.total_seconds()
        next_slot = (started // seconds + 1) * seconds
        stop.wait(max(0, next_slot - time.time()))
