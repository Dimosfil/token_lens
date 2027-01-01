from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path


LOGGER = logging.getLogger(__name__)
MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
EVENT_ID = re.compile(r"evt_[A-Za-z0-9_-]{1,120}")
OWNED_FILE = re.compile(r"evt_[A-Za-z0-9_-]{1,120}(?:\.jsonl|\.[0-9a-f-]{36}\.tmp)")


def add_captured_payloads(detail: dict, directory: str, cutoff_day: str) -> dict:
    try:
        root = Path(directory).resolve() if directory else None
    except (OSError, RuntimeError):
        root = None
    for call in detail.get("calls", []):
        if call.get("source") != "opencode":
            continue
        # Older usage-only events treated tokens.input/output as the payload.
        for field in ("request", "response"):
            if type(call.get(field)) in (int, float):
                call[field] = None
        if root is None:
            continue
        record = _read_capture(root, call, cutoff_day)
        if record:
            for field in ("request", "response"):
                if record.get(field) is not None:
                    call[field] = record[field]
                    call[f"{field}_source"] = "opencode_transport_capture"
    return detail


def _read_capture(root: Path, call: dict, cutoff_day: str) -> dict | None:
    envelope = call.get("event")
    event = envelope.get("event") if isinstance(envelope, dict) else None
    if not isinstance(event, dict) or event.get("type") not in {"session.step.ended", "session.step.failed"}:
        return None
    event_id = event.get("id")
    data = event.get("data")
    timestamp = event.get("created")
    try:
        month = datetime.fromtimestamp(timestamp / 1000, timezone.utc).strftime("%Y-%m")
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    if (
        not isinstance(event_id, str)
        or not EVENT_ID.fullmatch(event_id)
        or call.get("response_id") != f"opencode:{event_id}"
        or not MONTH.fullmatch(month)
        or month < cutoff_day[:7]
        or not isinstance(data, dict)
        or data.get("sessionID") != call.get("thread_id")
        or not data.get("assistantMessageID")
    ):
        return None

    path = root / month / f"{event_id}.jsonl"
    try:
        if path.resolve(strict=True) != path:
            return None
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, RuntimeError, ValueError):
        return None
    if (
        not isinstance(record, dict)
        or record.get("version") != 1
        or record.get("event_id") != event_id
        or record.get("session_id") != call["thread_id"]
        or record.get("assistant_message_id") != data["assistantMessageID"]
    ):
        return None
    return record


def prune_captures(directory: str, cutoff_day: str) -> None:
    if not directory or not Path(directory).is_dir():
        return
    try:
        root = Path(directory).resolve(strict=True)
        for month in root.iterdir():
            if (
                not MONTH.fullmatch(month.name)
                or month.name >= cutoff_day[:7]
                or not month.is_dir()
                or month.resolve(strict=True) != month
            ):
                continue
            for path in month.iterdir():
                if OWNED_FILE.fullmatch(path.name) and path.is_file() and path.resolve(strict=True) == path:
                    path.unlink(missing_ok=True)
            if not any(month.iterdir()):
                month.rmdir()
    except (OSError, RuntimeError):
        LOGGER.warning("OpenCode capture retention could not finish")
