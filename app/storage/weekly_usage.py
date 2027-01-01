"""Persist one weekly observation interval and its response-level breakdown."""
from app.storage.queries import EXACT_CODEX_CALL_SQL
from app.storage.schema import VALID_USAGE_SQL


def latest_usage(con, since, now):
    return con.execute(f"""select 1 from turns where ts>? and ts<=?
                        and source='codex' and {VALID_USAGE_SQL} limit 1""",
                       (since, now)).fetchone() is not None


def watch_import(con):
    """Track only changed closed intervals on this import connection, never log content."""
    touched = set()
    con.create_function("weekly_touch", 1, touched.add)
    for action, ref in (("insert", "new"), ("delete", "old"), ("update", "old"), ("update", "new")):
        con.execute(f"""
            create temp trigger weekly_{action}_{ref} after {action} on main.turns
            when {ref}.source='codex'
            begin
                select weekly_touch(end_ts) from codex_weekly_intervals
                where end_ts=(select min(end_ts) from codex_weekly_intervals where end_ts>={ref}.ts)
                and start_ts<{ref}.ts;
            end
        """)
    return touched


def refresh_imported(con, through, changed):
    ends = set(changed)
    ends.update(r[0] for r in con.execute(
        "select end_ts from codex_weekly_intervals where quality='pending' and end_ts<=?", (through,)))
    if not ends:
        return
    con.execute("begin immediate")
    for end in sorted(ends):
        row = con.execute("select * from codex_weekly_intervals where end_ts=?", (end,)).fetchone()
        if not row:
            continue
        quality = row["quality"]
        if quality in ("idle", "estimated", "ok", "pending", "switch"):
            quality = "pending" if row["source"] == "live" and end > through else "ok"
        write_interval(con, {"ts": row["start_ts"], "remaining": row["before_pct"]},
                       {"ts": end, "remaining": row["after_pct"], "source": row["source"],
                        "reset_ts": row["reset_ts"]}, quality)


def breakdown(con, start, end):
    return con.execute(f"""
        select coalesce(nullif(model,''),'unknown') model_name,
               coalesce(nullif(reasoning_effort,''),'unknown') effort,
               nullif(sum(case when {EXACT_CODEX_CALL_SQL} then 1 else 0 end),0) calls,
               sum(total_tokens) tokens, sum(non_cached_input_tokens) fresh,
               sum(cached_input_tokens) cached, sum(output_tokens) output,
               sum(reasoning_output_tokens) reasoning, count(*) events
        from turns where source='codex' and ts>? and ts<=? and {VALID_USAGE_SQL}
        group by model_name, effort
    """, (start, end)).fetchall()


def interval_mode(con, start, end, source):
    if source == "history":
        return "unknown"
    if con.execute("select 1 from codex_solo_events where ts>? and ts<=? limit 1",
                   (start, end)).fetchone():
        return "mixed"
    row = con.execute("select enabled from codex_solo_events where ts<=? order by ts desc limit 1",
                      (start,)).fetchone()
    return "solo" if row and row[0] else "shared"


def write_interval(con, first, last, quality):
    start, end = first["ts"], last["ts"]
    points = first["remaining"] - last["remaining"]
    source = last["source"]
    mode = interval_mode(con, start, end, source)
    details = breakdown(con, start, end)
    total = sum(d["tokens"] for d in details)
    estimated = any(d["calls"] != d["events"] for d in details)
    if quality == "ok":
        if mode == "mixed":
            quality = "switch"
        elif not details:
            quality = "idle"
        elif estimated:
            quality = "estimated"
    con.execute("""
        insert into codex_weekly_intervals
        (start_ts,end_ts,reset_ts,before_pct,after_pct,points,duration,mode,source,
         quality,total_tokens,tokens_per_point,has_estimates) values (?,?,?,?,?,?,?,?,?,?,?,?,?)
        on conflict(end_ts) do update set
          start_ts=excluded.start_ts,reset_ts=excluded.reset_ts,before_pct=excluded.before_pct,
          after_pct=excluded.after_pct,points=excluded.points,duration=excluded.duration,
          mode=excluded.mode,source=excluded.source,quality=excluded.quality,
          total_tokens=excluded.total_tokens,tokens_per_point=excluded.tokens_per_point,
          has_estimates=excluded.has_estimates
    """, (start, end, last["reset_ts"], first["remaining"], last["remaining"], points,
          end-start, mode, source, quality, total, total/points if details else None, estimated))
    con.execute("delete from codex_weekly_interval_models where end_ts=?", (end,))
    con.executemany("""
        insert into codex_weekly_interval_models
        (end_ts,model,reasoning_effort,model_calls,total_tokens,non_cached_input_tokens,
         cached_input_tokens,output_tokens,reasoning_output_tokens)
        values (?,?,?,?,?,?,?,?,?)
    """, [(end, *tuple(d)[:-1]) for d in details])
