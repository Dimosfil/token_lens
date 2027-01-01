from __future__ import annotations

import json
import os
import logging
import time

from app.core.config import load_config, validate_codex_source_config
from app.core.types import ImportStats
from app.sources.base import UsageSource
from app.sources.codex.adapter import CodexUsageSource
from app.sources.codex.parser import MODEL_RE, first_match, parse_response_create_request, parse_response_event, parse_usage_row
from app.sources.codex.session_usage import iter_session_usage_rows
from app.sources.opencode.capture import prune_captures
from app.sources.opencode.parser import parse_opencode_db_message, parse_opencode_jsonl_record
from app.sources.opencode.reader import iter_messages_after, jsonl_file_size, max_message_rowid, read_jsonl_after
from app.services.raw_log_retention import apply_raw_log_retention, retention_cutoff_day
from app.storage.connection import connect
from app.storage.repositories import (
    get_opencode_import_state,
    get_codex_import_state,
    get_codex_session_import_state,
    backfill_turn_request_payloads,
    backfill_raw_log_display_fields,
    backfill_turn_thread_names,
    insert_raw_log,
    latest_raw_log_id,
    latest_turn_source_log_id,
    set_latest_raw_log_id,
    set_codex_import_state,
    set_codex_session_import_state,
    set_opencode_import_state,
    upsert_codex_threads,
    upsert_turn,
)
from app.storage.schema import init_db
from app.storage.weekly_usage import watch_import
from app.services.weekly_collector import IMPORTS


LOGGER = logging.getLogger("token_lens.import")
OPENCODE_DB_ROWID_LOOKBACK = 100


def import_codex_session_usage(
    source: UsageSource,
    target,
    thread_names: dict[str, str],
    thread_metadata: dict[str, dict],
    prices: dict,
    stats: ImportStats,
) -> None:
    session_usage_files = getattr(source, "session_usage_files", None)
    if not session_usage_files:
        return

    previous_state = get_codex_session_import_state(target)
    for path in session_usage_files():
        try:
            resolved_path = path.resolve(strict=True)
            file_stat = resolved_path.stat()
        except OSError:
            continue
        state_key = str(resolved_path)
        fingerprint = (int(file_stat.st_size), int(file_stat.st_mtime_ns))
        if previous_state.get(state_key) == fingerprint:
            continue

        exact_turns: set[tuple[str, str]] = set()
        for row in iter_session_usage_rows(
            resolved_path,
            thread_names,
            thread_metadata,
            prices,
        ):
            stats.scanned += 1
            upsert_turn(target, row)
            exact_turns.add((row["thread_id"], row["turn_id"]))
            stats.imported += 1

        for thread_id, turn_id in exact_turns:
            target.execute(
                """
                delete from turns
                where source = 'codex'
                  and thread_id = ?
                  and turn_id = ?
                  and (
                    response_id like 'codex-estimate:%'
                    or response_id like 'codex-usage:%'
                  )
                """,
                [thread_id, turn_id],
            )
        set_codex_session_import_state(
            target,
            state_key,
            fingerprint[0],
            fingerprint[1],
        )


def repair_codex_usage_rows(target, thread_names: dict[str, str], prices: dict) -> int:
    candidates = target.execute(
        """
        select turns.source_log_id,
               turns.response_id,
               raw_logs.ts,
               coalesce(raw_logs.thread_id, turns.thread_id) as thread_id,
               raw_logs.feedback_log_body
        from turns
        join raw_logs on raw_logs.source_log_id = turns.source_log_id
        where turns.source = 'codex'
          and length(raw_logs.feedback_log_body) > 0
          and (
            turns.response_id like 'codex-usage:%'
            or turns.response_id like 'codex-estimate:%'
            or turns.total_tokens <= 0
          )
        """
    ).fetchall()

    invalid_response_ids: list[str] = []
    for row in candidates:
        parsed = parse_usage_row(
            row["source_log_id"],
            row["ts"],
            row["thread_id"],
            row["feedback_log_body"] or "",
            thread_names,
            prices,
        )
        if not parsed and row["response_id"]:
            invalid_response_ids.append(row["response_id"])

    if not invalid_response_ids:
        return 0

    placeholders = ", ".join("?" for _ in invalid_response_ids)
    target.execute(
        f"delete from turns where source = 'codex' and response_id in ({placeholders})",
        invalid_response_ids,
    )
    return len(invalid_response_ids)


def archive_raw_logs(
    source: UsageSource,
    target,
    thread_names: dict[str, str] | None = None,
    raw_body_cutoff_day: str | None = None,
) -> int:
    iter_rows_after = getattr(source, "iter_rows_after", None)
    if not iter_rows_after:
        return 0

    archived = 0
    thread_names = thread_names or {}
    last_id = latest_raw_log_id(target)
    if last_id == 0:
        latest_source_id = getattr(source, "latest_log_id", lambda: 0)()
        if latest_source_id:
            set_latest_raw_log_id(target, latest_source_id)
            return 0

    for item in iter_rows_after(last_id):
        row = dict(item)
        thread_id = row.get("thread_id")
        body = row.get("feedback_log_body") or ""
        row["thread_name"] = thread_names.get(thread_id)
        row["model"] = first_match(MODEL_RE, body)
        if insert_raw_log(target, row, raw_body_cutoff_day=raw_body_cutoff_day):
            archived += 1
    return archived


def import_usage_source(
    source: UsageSource,
    analytics_db: str,
    prices: dict,
    raw_body_cutoff_day: str | None = None,
) -> ImportStats:
    started_at = int(time.time())
    init_db(analytics_db)
    thread_names = source.load_thread_names()
    load_thread_metadata = getattr(source, "load_thread_metadata", None)
    thread_metadata = load_thread_metadata() if load_thread_metadata else {}
    stats = ImportStats()

    target = connect(analytics_db)
    try:
        touched = watch_import(target) if IMPORTS.path == analytics_db else set()
        if thread_metadata:
            upsert_codex_threads(target, thread_metadata)
        stats.archived = archive_raw_logs(
            source,
            target,
            thread_names,
            raw_body_cutoff_day=raw_body_cutoff_day,
        )
        repair_codex_usage_rows(target, thread_names, prices)
        backfill_raw_log_display_fields(target, thread_names)
        backfill_turn_thread_names(target, thread_names, "codex")
        iter_rows = source.iter_rows
        iter_rows_after = getattr(source, "iter_rows_after", None)
        max_scanned_source_log_id = 0
        request_payloads: list[dict] = []
        if iter_rows_after:
            last_scanned_id = get_codex_import_state(target)
            if last_scanned_id == 0:
                last_scanned_id = latest_turn_source_log_id(target, "codex")
            max_scanned_source_log_id = last_scanned_id
            iter_rows = lambda: iter_rows_after(last_scanned_id)
        for item in iter_rows():
            stats.scanned += 1
            max_scanned_source_log_id = max(max_scanned_source_log_id, int(item["id"]))
            body = item["feedback_log_body"] or ""
            request_payload = parse_response_create_request(item["id"], item["ts"], item["thread_id"], body)
            if request_payload:
                request_payloads.append(request_payload)
                continue
            parsed = parse_response_event(
                item["id"],
                item["ts"],
                item["thread_id"],
                body,
                thread_names,
                prices,
            ) or parse_usage_row(item["id"], item["ts"], item["thread_id"], body, thread_names, prices)
            if not parsed:
                stats.skipped += 1
                continue
            upsert_turn(target, parsed)
            stats.imported += 1
        if request_payloads:
            backfill_turn_request_payloads(target, request_payloads)
        if iter_rows_after and max_scanned_source_log_id:
            set_codex_import_state(target, max_scanned_source_log_id)
        import_codex_session_usage(
            source,
            target,
            thread_names,
            thread_metadata,
            prices,
            stats,
        )
        target.commit()
        IMPORTS.notify(analytics_db, started_at, touched)
    finally:
        target.close()

    return stats


def import_codex_logs() -> ImportStats:
    config = load_config()
    init_db(config["analytics_db"])
    retention_months = int(config.get("raw_log_body_retention_months", 1))
    retention_batch_size = int(config.get("raw_log_retention_batch_size", 100_000))
    retention = apply_raw_log_retention(
        config["analytics_db"],
        months=retention_months,
        batch_size=retention_batch_size,
    )
    if retention.applied:
        LOGGER.info(
            "raw log retention applied cutoff_day=%s cleared_rows=%s",
            retention.cutoff_day,
            retention.cleared_rows,
        )
    issues = validate_codex_source_config(config)
    if issues:
        LOGGER.warning(
            "codex import skipped because local source config is incomplete: %s",
            "; ".join(issues),
        )
        return ImportStats()
    source = CodexUsageSource(config["codex_logs_db"], config["codex_session_index"])
    prices = config.get("model_prices_per_million", {})
    return import_usage_source(
        source,
        config["analytics_db"],
        prices,
        raw_body_cutoff_day=retention.cutoff_day,
    )


def import_opencode_sources() -> ImportStats:
    config = load_config()
    prune_captures(
        config.get("opencode_capture_dir", ""),
        retention_cutoff_day(int(config.get("raw_log_body_retention_months", 1))),
    )
    analytics_db = config["analytics_db"]
    prices = config.get("model_prices_per_million", {})
    stats = ImportStats()

    opencode_db = config.get("opencode_db", "")
    jsonl_path = config.get("opencode_tokens_jsonl", "")
    db_exists = bool(opencode_db) and os.path.isfile(opencode_db)
    jsonl_exists = bool(jsonl_path) and os.path.isfile(jsonl_path)
    if not db_exists and not jsonl_exists:
        return stats

    init_db(analytics_db)
    target = connect(analytics_db)
    try:
        state = get_opencode_import_state(target)
        last_rowid = state["last_rowid"]
        last_jsonl_offset = state["last_jsonl_offset"]
        last_jsonl_size = state["last_jsonl_size"]

        if db_exists:
            if max_message_rowid(opencode_db) < last_rowid:
                last_rowid = 0
            scan_after_rowid = max(last_rowid - OPENCODE_DB_ROWID_LOOKBACK, 0)
            max_rowid = last_rowid
            for msg in iter_messages_after(opencode_db, scan_after_rowid):
                stats.scanned += 1
                row = parse_opencode_db_message(msg, prices)
                if not row:
                    stats.skipped += 1
                    continue
                upsert_turn(target, row)
                stats.imported += 1
                max_rowid = msg["_rowid"]
            last_rowid = max_rowid

        if jsonl_exists:
            current_size = jsonl_file_size(jsonl_path)
            if current_size < last_jsonl_offset:
                last_jsonl_offset = 0
            new_offset = last_jsonl_offset
            for record, offset in read_jsonl_after(jsonl_path, last_jsonl_offset):
                new_offset = offset
                stats.scanned += 1
                row = parse_opencode_jsonl_record(record, prices)
                if not row:
                    stats.skipped += 1
                    continue
                upsert_turn(target, row)
                stats.imported += 1
            last_jsonl_offset = new_offset
            last_jsonl_size = current_size

        set_opencode_import_state(target, last_rowid, last_jsonl_offset, last_jsonl_size)
        target.commit()
    finally:
        target.close()

    return stats


def main() -> None:
    result = import_codex_logs()
    print(json.dumps(result.__dict__, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
