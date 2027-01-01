from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from app.services import analytics_service
from app.sources.opencode.capture import prune_captures
from app.sources.opencode.parser import parse_opencode_event
from app.storage.connection import connect
from app.storage.repositories import upsert_turn
from app.storage.schema import init_db


class OpenCodeCaptureTests(unittest.TestCase):
    def test_details_resolve_only_the_exact_session_and_call(self):
        created = int(datetime(2026, 12, 9, tzinfo=timezone.utc).timestamp() * 1000)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            db = root / "analytics.sqlite"
            captures = root / "captures"
            month = captures / "2026-12"
            month.mkdir(parents=True)
            init_db(str(db))
            con = connect(str(db))
            try:
                for index in range(1, 4):
                    event_id = f"evt_call{index}"
                    payload = {
                        "timestamp": created + index * 1000,
                        "event": {
                            "id": event_id,
                            "type": "session.step.ended",
                            "created": created + index * 1000,
                            "data": {
                                "sessionID": "ses_chat",
                                "assistantMessageID": f"msg_call{index}",
                                "tokens": {"input": 10442, "output": 746},
                            },
                            "properties": {"usage": {"input_tokens": 10442, "output_tokens": 746}},
                        },
                    }
                    upsert_turn(con, parse_opencode_event(payload, {}))
                    record = {
                        "version": 1,
                        "event_id": event_id,
                        "session_id": "ses_other" if index == 2 else "ses_chat",
                        "assistant_message_id": f"msg_call{index}",
                        "request": "A" * 2_100_000 if index == 1 else f"Запрос {index}",
                        "response": f"Ответ {index}",
                    }
                    (month / f"{event_id}.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
                con.commit()
            finally:
                con.close()

            config = {"analytics_db": str(db), "opencode_capture_dir": str(captures)}
            with (
                mock.patch.object(analytics_service, "load_config", return_value=config),
                mock.patch.object(analytics_service, "retention_cutoff_day", return_value="2026-12-01"),
            ):
                detail = analytics_service.task_detail("ses_chat", "chat:ses_chat")

            first, wrong, third = detail["calls"]
            self.assertEqual(len(first["request"]), 2_100_000)
            self.assertEqual(first["response"], "Ответ 1")
            self.assertEqual(first["request_source"], "opencode_transport_capture")
            self.assertIsNone(wrong["request"])
            self.assertIsNone(wrong["response"])
            self.assertEqual(third["request"], "Запрос 3")
            self.assertEqual(detail["task"]["input_tokens"], 3 * 10442)
            with (
                mock.patch.object(analytics_service, "load_config", return_value=config),
                mock.patch.object(analytics_service, "retention_cutoff_day", return_value="2027-01-01"),
            ):
                expired = analytics_service.task_detail("ses_chat", "chat:ses_chat")
            self.assertTrue(all(call["request"] is None for call in expired["calls"]))

    def test_retention_removes_only_capture_files_before_cutoff(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("2026-11", "2026-12", "other"):
                (root / name).mkdir()
                (root / name / "evt_saved.jsonl").touch()
            (root / "2026-11" / "notes.txt").touch()
            prune_captures(str(root), "2026-12-01")
            self.assertFalse((root / "2026-11" / "evt_saved.jsonl").exists())
            self.assertTrue((root / "2026-11" / "notes.txt").exists())
            self.assertTrue((root / "2026-12" / "evt_saved.jsonl").exists())
            self.assertTrue((root / "other" / "evt_saved.jsonl").exists())
