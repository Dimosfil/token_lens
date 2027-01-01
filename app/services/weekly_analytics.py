"""Summaries of local Codex usage between weekly allowance observations."""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from statistics import median
import time

from app.storage import weekly_queries as queries
from app.storage.connection import connect, connect_readonly


MONTH = 30 * 24 * 3600
QUALITY = {
    "partial": "Неполный интервал",
    "gap": "Пропуск замеров",
    "reset_unknown": "Неизвестная граница сброса",
    "pending": "Ожидается импорт",
    "estimated": "Оценочные данные",
    "idle": "Нет локальных вызовов",
    "switch": "Смена режима",
}


def set_solo_mode(db_path: str, enabled: bool) -> dict:
    with closing(connect(db_path)) as con, con:
        # Serialize the read followed by a conditional append across tabs.
        con.execute("begin immediate")
        return queries.record_solo_change(con, enabled, int(time.time()))


def _average(rows: list[dict]) -> float | None:
    points = sum(row["points"] for row in rows)
    return sum(row["total_tokens"] for row in rows) / points if points else None


def _change(rows: list[dict], coverage: dict, end: int) -> tuple[float | None, str | None]:
    # Compare rolling 30-day periods ending at the selected cutoff. All
    # non-date filters also apply to the earlier comparison period.
    if coverage["start_ts"] is None or coverage["start_ts"] > end - 2 * MONTH:
        return None, "Для сравнения нужна история за 60 дней"
    if coverage["end_ts"] + 2 * coverage["cadence"] < end:
        return None, "Нет замеров на конец выбранного периода"
    previous = _average([r for r in rows if end - 2 * MONTH < r["end_ts"] <= end - MONTH])
    current = _average([r for r in rows if end - MONTH < r["end_ts"] <= end])
    if not previous or current is None:
        return None, "Недостаточно подходящих замеров в одном из двух периодов"
    return (current / previous - 1) * 100, None


def _chart(rows: list[dict]) -> list[dict]:
    weeks = defaultdict(list)
    for row in rows:
        if row["reset_ts"] is not None:
            weeks[row["reset_ts"]].append(row)
    return [
        {"reset_ts": ts, "average": _average(week), "count": len(week)}
        for ts, week in sorted(weeks.items())
    ]


def _status(coverage: dict, now: int) -> str:
    if coverage["last_live"] is None:
        return "Ожидание первого замера"
    if now - coverage["last_live"] > 2 * coverage["cadence"]:
        return "Последний замер устарел"
    return "Сбор активен"


def _page(con, rows: list[dict], cursor: int | None, limit: int) -> tuple[list[dict], int | None]:
    candidates = rows if cursor is None else [row for row in rows if row["end_ts"] < cursor]
    page = candidates[:limit]
    details = queries.model_details(con, [row["end_ts"] for row in page])
    for row in page:
        row["models"] = details[row["end_ts"]]
        reason = QUALITY.get(row["quality"], "Непроверенный замер")
        row["quality"] = [] if row["eligible"] else [reason]
        if row["has_estimates"] and QUALITY["estimated"] not in row["quality"]:
            row["quality"].append(QUALITY["estimated"])
    return page, page[-1]["end_ts"] if len(candidates) > limit else None


def report(db_path: str, *, start_ts: int | None = None, end_ts: int | None = None,
           model: str = "", mode: str = "", origin: str = "", limit: int = 25,
           cursor: int | None = None, collector_enabled: bool = True) -> dict:
    now = int(time.time())
    start = start_ts if start_ts is not None else 0
    end = min(now, end_ts) if end_ts is not None else now
    if mode not in ("", "solo", "shared", "mixed", "unknown") or origin not in ("", "live", "history"):
        raise ValueError("Invalid mode or origin")
    if start < 0 or start > end or (cursor is not None and cursor < 0):
        raise ValueError("Invalid date range or cursor")
    with closing(connect_readonly(db_path)) as con:
        con.execute("begin")  # One consistent snapshot during backfill and live collection.
        coverage = queries.coverage(con)
        coverage["status"] = _status(coverage, now) if collector_enabled else "Сбор отключён"
        all_rows = queries.intervals(con, min(start, end - 2 * MONTH), end, mode, origin, model)
        for row in all_rows:
            row["has_estimates"] = bool(row["has_estimates"])
            row["eligible"] = (row["quality"] == "ok" and not row["has_estimates"]
                               and row["tokens_per_point"] is not None)
        change, reason = _change([r for r in all_rows if r["eligible"]], coverage, end)
        rows = [r for r in all_rows if r["end_ts"] >= start]
        valid = [r for r in rows if r["eligible"]]
        summary = {
            "average": _average(valid),
            "median": median(r["tokens_per_point"] for r in valid) if valid else None,
            "change_percent": change, "change_reason": reason,
            "count": len(rows), "eligible_count": len(valid),
            "solo_count": sum(r["mode"] == "solo" for r in valid),
            "points": sum(r["points"] for r in valid),
        }
        page, next_cursor = _page(con, rows, cursor, limit)
        return {
            "solo": queries.solo_state(con), "coverage": coverage, "models": queries.model_names(con),
            "summary": summary, "chart": _chart(valid), "intervals": page, "next_cursor": next_cursor,
        }
