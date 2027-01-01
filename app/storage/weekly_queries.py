"""Local weekly usage reports. Never reads the account or source logs."""

from __future__ import annotations

import sqlite3


def solo_state(con: sqlite3.Connection) -> dict:
    event = con.execute("select ts, enabled from codex_solo_events order by ts desc limit 1").fetchone()
    return {"enabled": bool(event and event["enabled"]), "changed_at": event["ts"] if event else None}


def record_solo_change(con: sqlite3.Connection, enabled: bool, ts: int) -> dict:
    current = solo_state(con)
    if current["enabled"] == enabled:
        return current
    con.execute(
        """insert into codex_solo_events(ts, enabled) values (?, ?)
           on conflict(ts) do update set enabled = excluded.enabled""",
        (ts, enabled),
    )
    return solo_state(con)


def coverage(con: sqlite3.Connection) -> dict:
    return dict(con.execute("""
        select (select min(ts) from codex_weekly_observations) start_ts,
               (select max(ts) from codex_weekly_observations) end_ts,
               (select max(ts) from codex_weekly_observations where source='live') last_live,
               (select cadence from codex_weekly_observations order by ts desc limit 1) cadence,
               count(*) filter (where quality='gap') gaps,
               count(*) filter (where source='history') history_count
        from codex_weekly_intervals
    """).fetchone())


def model_names(con: sqlite3.Connection) -> list[str]:
    return [row[0] for row in con.execute(
        "select distinct model from codex_weekly_interval_models order by model"
    )]


def intervals(con: sqlite3.Connection, start: int, end: int, mode: str, origin: str, model: str) -> list[dict]:
    # Filter by the entire interval, not a joined row: two efforts of one model
    # still belong to that model, two different models never do.
    conditions = ["end_ts between ? and ?"]
    values = [start, end]
    if mode:
        conditions.append("mode = ?")
        values.append(mode)
    if origin:
        conditions.append("source = ?")
        values.append(origin)
    if model:
        having = "count(distinct model) > 1"
        if model != "__multiple__":
            having = "count(distinct model) = 1 and min(model) = ?"
            values.append(model)
        conditions.append(f"""end_ts in (
            select end_ts from codex_weekly_interval_models group by end_ts having {having}
        )""")
    rows = con.execute(f"""
        select start_ts, end_ts, reset_ts, before_pct as before, after_pct as after,
               points, duration, mode, source as origin, quality, has_estimates,
               total_tokens, tokens_per_point
        from codex_weekly_intervals where {" and ".join(conditions)}
        order by end_ts desc
    """, values)
    return [dict(row) for row in rows]


def model_details(con: sqlite3.Connection, end_times: list[int]) -> dict[int, list[dict]]:
    details = {ts: [] for ts in end_times}
    if details:
        placeholders = ",".join("?" for _ in end_times)
        rows = con.execute(f"""
            select end_ts, model, reasoning_effort, model_calls, total_tokens,
                   non_cached_input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens
            from codex_weekly_interval_models where end_ts in ({placeholders})
            order by end_ts, total_tokens desc, model, reasoning_effort
        """, end_times)
        for row in rows:
            data = dict(row)
            details[data.pop("end_ts")].append(data)
    return details
