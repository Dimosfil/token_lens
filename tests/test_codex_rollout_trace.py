from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.sources.codex.rollout_trace import RECORD_HEADER, add_rollout_trace_payloads, zstd


THREAD = "00000000-0000-7000-8000-000000000001"
TURN = "00000000-0000-7000-8000-000000000002"
STAMP = int(datetime(2026, 12, 10, tzinfo=timezone.utc).timestamp() * 1000)


def reference(number, kind, shard=1, **metadata):
    return {"raw_payload_id": f"raw_payload:{number}", "kind": {"type": kind}, "shard": shard, **metadata}


def call(response_id, **overrides):
    return {
        "source": "codex", "thread_id": THREAD, "turn_id": TURN,
        "response_id": response_id, "request": None, "response": None, **overrides,
    }


@unittest.skipIf(zstd is None, "Rollout Trace requires Python zstd support")
class CodexRolloutTraceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / f"trace-00000000-0000-4000-8000-000000000003-{THREAD}"
        (self.bundle / "payloads").mkdir(parents=True)
        self.write_json(self.bundle / "manifest.json", {
            "schema_version": 3, "rollout_id": THREAD, "root_thread_id": THREAD,
            "raw_event_log": "trace.jsonl", "payloads_dir": "payloads",
        })

    def write_json(self, path, value):
        path.write_text(json.dumps(value) + "\n", encoding="utf-8")

    def write_events(self, entries):
        path = self.bundle / "trace.jsonl"
        with path.open("w", encoding="utf-8") as file:
            for kind, inference_id, payload, turn_id in entries:
                row = {
                    "schema_version": 3, "rollout_id": THREAD, "thread_id": THREAD,
                    "codex_turn_id": turn_id, "wall_time_unix_ms": STAMP,
                    "payload": {"type": kind, "inference_call_id": inference_id, **payload},
                }
                file.write(json.dumps(row) + "\n")
        os.utime(path, (STAMP / 1000, STAMP / 1000))

    def write_shard(self, number, bodies):
        with zstd.open(self.bundle / "payloads" / f"{number:06d}.zst", "wb") as file:
            for payload_number, body in bodies.items():
                identifier = f"raw_payload:{payload_number}".encode("ascii")
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                file.write(RECORD_HEADER.pack(len(identifier), len(data)) + identifier + data)

    def test_links_exact_responses_and_reconstructs_fragmented_payloads(self):
        first = reference(1, "inference_request", parts=[reference(3, "content_value", 2)])
        self.write_events([
            ("inference_started", "a", {"request_payload": first}, TURN),
            ("inference_completed", "a", {"response_id": "resp_first", "response_payload": reference(2, "inference_response")}, TURN),
            ("inference_started", "b", {"request_payload": reference(4, "inference_request")}, TURN),
            ("inference_completed", "b", {"response_id": "resp_second", "response_payload": reference(5, "inference_response")}, TURN),
            ("inference_completed", "b", {"response_id": "resp_wrong_turn"}, "other-turn"),
        ])
        self.write_shard(1, {
            1: ['{"input": [', ']}'], 2: {"text": "Первый ответ"},
            4: {"input": "second"}, 5: {"text": "second"},
        })
        self.write_shard(2, {3: "Первый запрос"})
        first_call = call("resp_first")
        second_call = call("resp_second", request={"input": "already archived"})
        unrelated = call("resp_wrong_turn")
        detail = {"calls": [second_call, unrelated, first_call]}

        add_rollout_trace_payloads(detail, str(self.root), "2026-12-01")

        self.assertEqual(first_call["request"], {"input": ["Первый запрос"]})
        self.assertEqual(first_call["response"], {"text": "Первый ответ"})
        self.assertEqual(first_call["request_source"], "codex_rollout_trace")
        self.assertEqual(second_call["request"], {"input": "already archived"})
        self.assertEqual(second_call["response"], {"text": "second"})
        self.assertIsNone(unrelated["request"])

    def test_skips_omitted_and_expired_payloads(self):
        request = reference(1, "inference_request", capture={"status": "truncated"})
        self.write_events([
            ("inference_started", "a", {"request_payload": request}, TURN),
            ("inference_completed", "a", {"response_id": "resp_first", "response_payload": reference(2, "inference_response")}, TURN),
        ])
        self.write_shard(1, {1: {"input": "truncated"}, 2: {"text": "available"}})
        expired = call("resp_first")
        add_rollout_trace_payloads({"calls": [expired]}, str(self.root), "2027-01-01")
        self.assertIsNone(expired["response"])

        visible = call("resp_first")
        add_rollout_trace_payloads({"calls": [visible]}, str(self.root), "2026-12-01")
        self.assertIsNone(visible["request"])
        self.assertEqual(visible["response"], {"text": "available"})
