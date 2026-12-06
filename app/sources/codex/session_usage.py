from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from app.sources.codex.parser import compact_json, estimate_cost


USAGE_EVENT_TYPE = "codex.session_token_usage"


def iter_session_usage_rows(
    path: Path,
    thread_names: dict[str, str],
    thread_metadata: dict[str, dict],
    prices: dict,
):
    """Yield one normalized row per transcript model-response usage record."""
    contexts: dict[str, dict] = {}
    verified_session_ids: set[str] = set()

    try:
        transcript = path.open("r", encoding="utf-8")
    except (OSError, UnicodeError):
        return

    with transcript:
        for line in transcript:
            row = _decode_row(line)
            if row is None:
                continue
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            row_type = row.get("type")

            if row_type == "session_meta":
                session_id = _first_text(payload, ("id", "thread_id", "session_id", "conversation_id"))
                if session_id:
                    verified_session_ids.add(session_id)
                continue

            if row_type == "turn_context":
                turn_id = _first_text(payload, ("turn_id", "root_turn_id"))
                if turn_id:
                    contexts[turn_id] = {
                        "model": _first_text(payload, ("model",)),
                        "reasoning_effort": _first_text(payload, ("effort", "reasoning_effort")),
                    }
                continue

            if row_type != "token_usage_record":
                continue

            normalized = _normalize_usage_record(
                row,
                payload,
                contexts,
                verified_session_ids,
                thread_names,
                thread_metadata,
                prices,
            )
            if normalized is not None:
                yield normalized


def _normalize_usage_record(
    row: dict,
    payload: dict,
    contexts: dict[str, dict],
    verified_session_ids: set[str],
    thread_names: dict[str, str],
    thread_metadata: dict[str, dict],
    prices: dict,
) -> dict | None:
    thread_id = _first_text(payload, ("thread_id", "session_id"))
    turn_id = _first_text(payload, ("turn_id", "root_turn_id"))
    response_id = _first_text(payload, ("response_id",))
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    timestamp = _parse_timestamp(row.get("timestamp"))
    if (
        not thread_id
        or thread_id not in verified_session_ids
        or not turn_id
        or timestamp is None
        or not usage
    ):
        return None

    input_tokens = _int_value(usage.get("input_tokens"))
    cached_input_tokens = _int_value(usage.get("cached_input_tokens"))
    output_tokens = _int_value(usage.get("output_tokens"))
    reasoning_output_tokens = _int_value(usage.get("reasoning_output_tokens"))
    total_tokens = _int_value(usage.get("total_tokens")) or input_tokens + output_tokens
    if total_tokens <= 0 or total_tokens < input_tokens + output_tokens:
        return None

    ordinal = _int_value(row.get("ordinal"))
    stable_response_id = response_id or f"codex-session-usage:{thread_id}:{turn_id}:{ordinal}:{timestamp}"
    context = contexts.get(turn_id, {})
    metadata = thread_metadata.get(thread_id, {})
    model = context.get("model") or metadata.get("model") or "unknown"
    dt = datetime.fromtimestamp(timestamp, timezone.utc)
    normalized = {
        "source_log_id": _stable_source_log_id(stable_response_id),
        "source": "codex",
        "response_id": stable_response_id,
        "status": "completed",
        "ts": timestamp,
        "ts_iso": dt.isoformat(),
        "day": dt.date().isoformat(),
        "thread_id": thread_id,
        "thread_name": thread_names.get(thread_id),
        "turn_id": turn_id,
        "submission_id": _first_text(payload, ("root_turn_id",)),
        "model": model,
        "reasoning_effort": context.get("reasoning_effort") or metadata.get("reasoning_effort"),
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_input_tokens,
        "non_cached_input_tokens": max(input_tokens - cached_input_tokens, 0),
        "output_tokens": output_tokens,
        "reasoning_output_tokens": reasoning_output_tokens,
        "total_tokens": total_tokens,
        "request_json": None,
        "response_json": None,
        "event_json": compact_json({
            "type": USAGE_EVENT_TYPE,
            "response_id": response_id,
            "turn_id": turn_id,
            "usage": {
                "input_tokens": input_tokens,
                "cached_input_tokens": cached_input_tokens,
                "output_tokens": output_tokens,
                "reasoning_output_tokens": reasoning_output_tokens,
                "total_tokens": total_tokens,
            },
        }),
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    normalized["estimated_cost"] = estimate_cost(normalized, prices)
    return normalized


def _decode_row(line: str) -> dict | None:
    try:
        row = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None
    return row if isinstance(row, dict) else None


def _parse_timestamp(value) -> int | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return int(datetime.fromisoformat(text).timestamp())
    except ValueError:
        return None


def _first_text(value: dict, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        item = value.get(key)
        if isinstance(item, str) and item.strip():
            return item.strip()
    return None


def _int_value(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _stable_source_log_id(response_id: str) -> int:
    digest = hashlib.blake2b(
        f"codex-session-usage:{response_id}".encode("utf-8"),
        digest_size=8,
    ).digest()
    value = int.from_bytes(digest, "big") & ((1 << 63) - 1)
    return -max(value, 1)
