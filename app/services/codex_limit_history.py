from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import logging
from threading import Event
import time

from app.services.codex_account_service import read_usage_limits
from app.storage.connection import connect, connect_readonly
from app.storage.repositories import has_codex_limit_snapshot, insert_codex_limit_snapshot


LOGGER = logging.getLogger("token_lens.codex_limit_history")
SECONDS_PER_HOUR = 60 * 60


def _utc_text(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _hour_key(value: datetime) -> str:
    return _utc_text(value.replace(minute=0, second=0, microsecond=0))


def capture_codex_limits(config: dict, started_at: datetime) -> bool:
    db_path = config["analytics_db"]
    with closing(connect_readonly(db_path)) as con:
        if has_codex_limit_snapshot(con, _hour_key(started_at)):
            return False

    snapshot = read_usage_limits({**config, "codex_rate_limits_cache_seconds": 0})
    windows = snapshot.get("windows")
    if (
        snapshot.get("source") != "codex_app_server"
        or not snapshot.get("ok")
        or snapshot.get("stale")
        or snapshot.get("cached")
        or not windows
    ):
        return False

    fetched_at = datetime.fromisoformat(snapshot["fetched_at"])
    if fetched_at.utcoffset() is None:
        raise ValueError("Codex limit snapshot has no time zone")
    fetched_at = fetched_at.astimezone(timezone.utc)
    measurements = [
        {
            "group": window["display_name"],
            "label": window["label"],
            "used_percent": window["used_percent"],
            "reset_at": window["reset_at"],
        }
        for window in windows
    ]
    with closing(connect(db_path)) as con, con:
        return insert_codex_limit_snapshot(
            con, _hour_key(fetched_at), _utc_text(fetched_at),
            json.dumps(measurements, ensure_ascii=False, separators=(",", ":")),
        )


def collect_codex_limit_history(config: dict, stop: Event) -> None:
    while not stop.is_set():
        started = time.time()
        try:
            capture_codex_limits(config, datetime.fromtimestamp(started, timezone.utc))
        except Exception:
            LOGGER.exception("Could not save an hourly Codex limit snapshot")

        next_hour = (int(started) // SECONDS_PER_HOUR + 1) * SECONDS_PER_HOUR
        stop.wait(max(0, next_hour - time.time()))
