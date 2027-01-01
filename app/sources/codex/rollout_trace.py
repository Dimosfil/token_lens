from __future__ import annotations

import json
import re
import struct
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

try:
    from compression import zstd
except ImportError:
    zstd = None


TRACE_SCHEMA = 3
TRACE_DIR = re.compile(r"trace-[0-9a-f-]{36}-[0-9a-f-]{36}")
RECORD_HEADER = struct.Struct("<HQ")
PAYLOAD_ID = re.compile(r"raw_payload:[0-9]+")


def add_rollout_trace_payloads(detail: dict, directory: str, cutoff_day: str) -> dict:
    if not directory or zstd is None:
        return detail
    calls = {
        (call["thread_id"], call["turn_id"], call["response_id"]): call
        for call in detail.get("calls", [])
        if call.get("source") == "codex"
        and str(call.get("response_id") or "").startswith("resp_")
        and (call.get("request") is None or call.get("response") is None)
    }
    if not calls:
        return detail
    cutoff = int(datetime.strptime(cutoff_day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    try:
        root = Path(directory).resolve(strict=True)
        bundles = list(_trace_bundles(root, cutoff, {key[0] for key in calls}))
    except (OSError, RuntimeError):
        return detail

    for bundle, manifest in bundles:
        try:
            references = _capture_references(bundle, manifest, calls, cutoff)
            _fill_calls(bundle, calls, references)
        except (OSError, RuntimeError, ValueError):
            continue
        if all(call.get("request") is not None and call.get("response") is not None for call in calls.values()):
            break
    return detail


def _trace_bundles(root: Path, cutoff: int, thread_ids: set[str]):
    candidates = []
    for bundle in root.iterdir():
        if not TRACE_DIR.fullmatch(bundle.name) or not bundle.is_dir():
            continue
        try:
            manifest_path = bundle / "manifest.json"
            events_path = bundle / "trace.jsonl"
            if manifest_path.resolve(strict=True) != manifest_path or events_path.resolve(strict=True) != events_path:
                continue
            modified = events_path.stat().st_mtime
            if modified * 1000 < cutoff:
                continue
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                not isinstance(manifest, dict)
                or manifest.get("schema_version") != TRACE_SCHEMA
                or not isinstance(manifest.get("rollout_id"), str)
                or not isinstance(manifest.get("root_thread_id"), str)
                or manifest.get("raw_event_log") != "trace.jsonl"
                or manifest.get("payloads_dir") != "payloads"
            ):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        candidates.append((manifest.get("root_thread_id") in thread_ids, modified, bundle, manifest))

    for _, _, bundle, manifest in sorted(candidates, key=lambda item: (item[0], item[1]), reverse=True):
        yield bundle, manifest


def _capture_references(bundle: Path, manifest: dict, calls: dict, cutoff: int) -> dict:
    accepted_turns = {(thread_id, turn_id) for thread_id, turn_id, _ in calls}
    starts = {}
    found = {}
    with (bundle / "trace.jsonl").open(encoding="utf-8") as events:
        for line in events:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict) or event.get("rollout_id") != manifest["rollout_id"]:
                continue
            if event.get("schema_version") != TRACE_SCHEMA:
                continue
            thread_id, turn_id = event.get("thread_id"), event.get("codex_turn_id")
            if not isinstance(thread_id, str) or not isinstance(turn_id, str) or (thread_id, turn_id) not in accepted_turns:
                continue
            payload = event.get("payload")
            if not isinstance(payload, dict) or not isinstance(payload.get("inference_call_id"), str):
                continue
            inference_id = (thread_id, turn_id, payload["inference_call_id"])
            if payload.get("type") == "inference_started":
                starts[inference_id] = payload.get("request_payload")
                continue
            if payload.get("type") != "inference_completed":
                continue
            completed = event.get("wall_time_unix_ms")
            response_id = payload.get("response_id")
            if not isinstance(response_id, str) or not isinstance(completed, (int, float)) or completed < cutoff:
                continue
            key = (thread_id, turn_id, response_id)
            if key in calls and inference_id in starts:
                found[key] = {"request": starts.pop(inference_id), "response": payload.get("response_payload")}
    return found


def _fill_calls(bundle: Path, calls: dict, references: dict) -> None:
    shards = defaultdict(set)
    targets = {}
    for key, fields in references.items():
        for field, ref in fields.items():
            if calls[key].get(field) is not None or not isinstance(ref, dict) or ref.get("kind") != {
                "type": f"inference_{field}"
            }:
                continue
            try:
                locations = list(_payload_locations(ref))
            except (ValueError, RecursionError):
                continue
            for shard, payload_id in locations:
                shards[shard].add(payload_id)
            targets[key, field] = ref

    bodies = _read_shards(bundle, shards)
    for (key, field), ref in targets.items():
        try:
            payload = json.loads(_payload_bytes(ref, bodies))
        except (KeyError, ValueError, RecursionError):
            continue
        if isinstance(payload, dict):
            calls[key][field] = payload
            calls[key][f"{field}_source"] = "codex_rollout_trace"


def _payload_locations(ref: dict):
    if not isinstance(ref, dict):
        raise ValueError("Invalid trace reference")
    payload_id, shard = ref.get("raw_payload_id"), ref.get("shard")
    parts = ref.get("parts", [])
    if (
        not isinstance(payload_id, str)
        or not PAYLOAD_ID.fullmatch(payload_id)
        or type(shard) is not int
        or not 0 < shard <= 999999
        or ref.get("capture", {"status": "complete"}) != {"status": "complete"}
        or not isinstance(parts, list)
    ):
        raise ValueError("Unavailable trace payload")
    yield shard, payload_id
    for part in parts:
        yield from _payload_locations(part)


def _payload_bytes(ref: dict, bodies: dict) -> bytes:
    data = bodies[ref["shard"], ref["raw_payload_id"]]
    parts = ref.get("parts", [])
    if not parts:
        return data
    # A compound record stores textual fragments around its ordered raw parts.
    fragments = json.loads(data)
    if (
        not isinstance(fragments, list)
        or len(fragments) != len(parts) + 1
        or not all(isinstance(fragment, str) for fragment in fragments)
    ):
        raise ValueError("Invalid trace fragments")
    result = bytearray(fragments[0].encode("utf-8"))
    for part, fragment in zip(parts, fragments[1:]):
        result.extend(_payload_bytes(part, bodies))
        result.extend(fragment.encode("utf-8"))
    return bytes(result)


def _read_shards(bundle: Path, shards: dict) -> dict:
    bodies = {}
    for shard, targets in shards.items():
        path = bundle / "payloads" / f"{shard:06d}.zst"
        try:
            if path.resolve(strict=True) != path:
                continue
            with zstd.open(path, "rb") as stream:
                while targets and (header := stream.read(RECORD_HEADER.size)):
                    if len(header) != RECORD_HEADER.size:
                        break
                    id_size, size = RECORD_HEADER.unpack(header)
                    if not 0 < id_size <= 128:
                        break
                    payload_id = stream.read(id_size).decode("ascii")
                    if payload_id not in targets:
                        stream.seek(size, 1)
                        continue
                    body = stream.read(size)
                    if len(body) != size:
                        break
                    bodies[shard, payload_id] = body
                    targets.remove(payload_id)
        except (OSError, EOFError, ValueError, OverflowError, zstd.ZstdError):
            continue
    return bodies
