from __future__ import annotations

from .connection import connect


VALID_USAGE_SQL = """
not (
  source = 'codex'
  and (
    total_tokens <= 0
    or total_tokens < input_tokens + output_tokens
    or (
      input_tokens = 0
      and cached_input_tokens = 0
      and output_tokens = 0
      and reasoning_output_tokens = 0
    )
  )
)
"""


SCHEMA = """
create table if not exists turns (
  source_log_id integer primary key,
  source text not null default 'codex',
  response_id text unique,
  status text not null default 'completed',
  ts integer not null,
  ts_iso text not null,
  day text not null,
  thread_id text not null,
  thread_name text,
  turn_id text not null,
  submission_id text,
  model text not null,
  reasoning_effort text,
  input_tokens integer not null default 0,
  cached_input_tokens integer not null default 0,
  non_cached_input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  reasoning_output_tokens integer not null default 0,
  total_tokens integer not null default 0,
  estimated_cost real not null default 0,
  request_json text,
  response_json text,
  event_json text,
  imported_at text not null
);

create index if not exists idx_turns_ts on turns(ts);
create index if not exists idx_turns_day on turns(day);
create index if not exists idx_turns_model on turns(model);
create index if not exists idx_turns_thread on turns(thread_id);

create table if not exists raw_logs (
  source_log_id integer primary key,
  ts integer not null,
  ts_iso text not null,
  day text not null,
  thread_id text,
  thread_name text,
  model text,
  feedback_log_body text not null,
  archived_at text not null
);

create index if not exists idx_raw_logs_ts on raw_logs(ts);
create index if not exists idx_raw_logs_thread on raw_logs(thread_id);
create index if not exists idx_raw_logs_thread_source on raw_logs(thread_id, source_log_id);

create table if not exists raw_log_archive_state (
  id integer primary key check (id = 1),
  last_source_log_id integer not null default 0,
  updated_at text not null
);

create table if not exists raw_log_retention_state (
  id integer primary key check (id = 1),
  last_cutoff_day text not null,
  updated_at text not null
);

create table if not exists codex_import_state (
  id integer primary key check (id = 1),
  last_scanned_source_log_id integer not null default 0,
  updated_at text not null
);

create table if not exists codex_session_import_state (
  session_path text primary key,
  file_size integer not null default 0,
  file_mtime_ns integer not null default 0,
  updated_at text not null
);

create table if not exists codex_threads (
  thread_id text primary key,
  thread_name text,
  preview text,
  tokens_used integer not null default 0,
  model text,
  reasoning_effort text,
  cwd text,
  updated_at integer,
  recency_at integer,
  imported_at text not null
);

create index if not exists idx_codex_threads_recency on codex_threads(recency_at);

create table if not exists opencode_import_state (
  id integer primary key check (id = 1),
  last_rowid integer not null default 0,
  last_jsonl_offset integer not null default 0,
  last_jsonl_size integer not null default 0,
  updated_at text not null
);

create table if not exists diagnostics_events (
  id integer primary key autoincrement,
  fingerprint text not null,
  first_seen text not null,
  last_seen text not null,
  occurrence_count integer not null default 1,
  source text not null,
  operation text not null,
  severity text not null default 'error',
  code text,
  message text not null,
  details_json text,
  resolved_at text
);

create unique index if not exists idx_diagnostics_fingerprint on diagnostics_events(fingerprint);
create index if not exists idx_diagnostics_last_seen on diagnostics_events(last_seen);
create index if not exists idx_diagnostics_source on diagnostics_events(source, severity);

create table if not exists codex_limit_snapshots (
  hour_utc text not null primary key,
  fetched_at text not null,
  windows_json text not null
);

create table if not exists codex_weekly_observations (
  ts integer primary key,
  remaining integer not null check(remaining between 0 and 100),
  reset_ts integer,
  source text not null,
  cadence integer not null
);
create table if not exists codex_solo_events (
  ts integer primary key,
  enabled integer not null check(enabled in (0,1))
);
create table if not exists codex_weekly_intervals (
  start_ts integer not null,
  end_ts integer primary key,
  reset_ts integer,
  before_pct integer not null,
  after_pct integer not null,
  points integer not null check(points > 0),
  duration integer not null,
  mode text not null,
  source text not null,
  quality text not null,
  total_tokens integer not null,
  tokens_per_point real,
  has_estimates integer not null default 0
);
create table if not exists codex_weekly_interval_models (
  end_ts integer not null references codex_weekly_intervals(end_ts),
  model text not null,
  reasoning_effort text not null,
  model_calls integer,
  total_tokens integer not null,
  non_cached_input_tokens integer not null,
  cached_input_tokens integer not null,
  output_tokens integer not null,
  reasoning_output_tokens integer not null,
  primary key(end_ts, model, reasoning_effort)
);
"""


def init_db(db_path: str) -> None:
    con = connect(db_path)
    try:
        con.executescript(SCHEMA)
        columns = {row["name"] for row in con.execute("pragma table_info(turns)").fetchall()}
        if "response_id" not in columns:
            con.execute("alter table turns add column response_id text")
            con.execute("create unique index if not exists idx_turns_response_id on turns(response_id)")
        if "source" not in columns:
            con.execute("alter table turns add column source text not null default 'codex'")
            con.execute(
                "update turns set source = 'opencode' where source_log_id < 0 or response_id like 'opencode:%'"
            )
        if "status" not in columns:
            con.execute("alter table turns add column status text not null default 'completed'")
        for detail_column in ("request_json", "response_json", "event_json"):
            if detail_column not in columns:
                con.execute(f"alter table turns add column {detail_column} text")
        con.execute("create index if not exists idx_turns_source on turns(source)")
        con.execute("create index if not exists idx_turns_source_thread on turns(source, thread_id)")
        con.execute("create index if not exists idx_turns_source_ts on turns(source, ts)")
        con.execute(
            f"create index if not exists idx_turns_usage_state on turns(ts, total_tokens) where {VALID_USAGE_SQL}"
        )
        raw_columns = {row["name"] for row in con.execute("pragma table_info(raw_logs)").fetchall()}
        if "thread_name" not in raw_columns:
            con.execute("alter table raw_logs add column thread_name text")
        if "model" not in raw_columns:
            con.execute("alter table raw_logs add column model text")
        con.execute(
            """
            create table if not exists codex_threads (
              thread_id text primary key,
              thread_name text,
              preview text,
              tokens_used integer not null default 0,
              model text,
              reasoning_effort text,
              cwd text,
              updated_at integer,
              recency_at integer,
              imported_at text not null
            )
            """
        )
        con.execute("create index if not exists idx_codex_threads_recency on codex_threads(recency_at)")
        diagnostics_columns = {row["name"] for row in con.execute("pragma table_info(diagnostics_events)").fetchall()}
        if diagnostics_columns and "resolved_at" not in diagnostics_columns:
            con.execute("alter table diagnostics_events add column resolved_at text")
        con.execute("create index if not exists idx_diagnostics_open on diagnostics_events(resolved_at, last_seen)")
        con.commit()
    finally:
        con.close()
