from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from app.api.responses import send_json
from app.services import analytics_service, weekly_analytics
from app.services import diagnostics as diagnostics_service
from app.services.data_refresh import refresh_dashboard, request_background_import, run_import
from app.services.opencode_ingest import ingest_event
from app.static_server import serve_static


LOGGER = logging.getLogger("token_lens.api")


def first(query: dict, key: str, default: str = "") -> str:
    return query.get(key, [default])[0]


def parse_limit(query: dict, default: int = 100, maximum: int = 500) -> int:
    try:
        limit = int(first(query, "limit", str(default)))
    except ValueError:
        limit = default
    return min(max(limit, 1), maximum)


def parse_ts(query: dict, key: str) -> int | None:
    value = first(query, key)
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def read_json_body(handler: BaseHTTPRequestHandler, max_bytes: int = 2_000_000) -> dict | None:
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError:
        length = 0
    if length <= 0 or length > max_bytes:
        return None
    body = handler.rfile.read(length)
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


class AnalyticsHandler(BaseHTTPRequestHandler):
    server_version = "TokenLens/0.1"

    def do_GET(self):
        self._response_status = None
        try:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/"):
                self.handle_api(parsed.path, parse_qs(parsed.query))
                return
            serve_static(self, parsed.path)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            LOGGER.info("client disconnected method=GET path=%s", self.path)
        except Exception:
            diagnostics_service.record_event(
                "http",
                f"GET {urlparse(self.path).path}",
                code="api_exception",
                message="Unhandled API request exception",
                details={"method": "GET", "path": urlparse(self.path).path},
            )
            LOGGER.exception("request failed method=GET path=%s", self.path)
            raise
        finally:
            self._resolve_successful_request()

    def do_POST(self):
        self._response_status = None
        try:
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            start_ts = parse_ts(query, "start_ts")
            end_ts = parse_ts(query, "end_ts")
            time_mode = first(query, "time_mode")
            if parsed.path == "/api/codex-solo-mode":
                payload = read_json_body(self, max_bytes=1024)
                if (self.headers.get_content_type() != "application/json" or payload is None
                        or set(payload) != {"enabled"} or type(payload["enabled"]) is not bool):
                    self.send_error(400, "JSON object with boolean enabled is required")
                    return
                send_json(self, weekly_analytics.set_solo_mode(self.server.analytics_db, payload["enabled"]))
                return
            if parsed.path == "/api/import":
                if first(query, "background") == "1":
                    send_json(self, request_background_import())
                    return
                stats = run_import()
                send_json(self, stats.__dict__)
                return
            if parsed.path == "/api/refresh":
                payload = refresh_dashboard(lambda: analytics_service.dashboard(
                    first(query, "model"),
                    first(query, "range"),
                    first(query, "bucket", "day"),
                    first(query, "task_mode"),
                    start_ts,
                    end_ts,
                    first(query, "source"),
                    time_mode,
                ))
                send_json(self, payload)
                return
            if parsed.path == "/api/ingest/opencode":
                payload = read_json_body(self)
                if payload is None:
                    self.send_error(400, "valid JSON object body is required")
                    return
                send_json(self, ingest_event(payload))
                return
            self.send_error(404)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            LOGGER.info("client disconnected method=POST path=%s", self.path)
        except Exception:
            diagnostics_service.record_event(
                "http",
                f"POST {urlparse(self.path).path}",
                code="api_exception",
                message="Unhandled API request exception",
                details={"method": "POST", "path": urlparse(self.path).path},
            )
            LOGGER.exception("request failed method=POST path=%s", self.path)
            raise
        finally:
            self._resolve_successful_request()

    def _resolve_successful_request(self):
        # send_response invokes log_request before headers/body are written.
        # Diagnostic writes may wait for the import transaction; resolve only
        # after the complete response has been sent to the client.
        if self._response_status is not None and 200 <= self._response_status < 400:
            diagnostics_service.resolve_events("http", f"{self.command} {urlparse(self.path).path}")

    def handle_api(self, path: str, query: dict):
        range_key = first(query, "range")
        bucket = first(query, "bucket", "day")
        start_ts = parse_ts(query, "start_ts")
        end_ts = parse_ts(query, "end_ts")
        time_mode = first(query, "time_mode")
        if path == "/api/dashboard":
            send_json(self, analytics_service.dashboard(
                first(query, "model"),
                range_key,
                bucket,
                first(query, "task_mode"),
                start_ts,
                end_ts,
                first(query, "source"),
                time_mode,
            ))
        elif path == "/api/summary":
            send_json(self, analytics_service.summary(range_key, start_ts, end_ts, first(query, "source")))
        elif path == "/api/state":
            send_json(self, analytics_service.data_state(include_raw=first(query, "include_raw", "1") != "0"))
        elif path == "/api/usage-limits":
            snapshot = analytics_service.usage_limits()
            send_json(self, snapshot)
            analytics_service.record_usage_limits_status(snapshot)
        elif path == "/api/codex-limit-analytics":
            cursor = parse_ts(query, "cursor")
            if any(key in query and value is None for key, value in (
                ("start_ts", start_ts), ("end_ts", end_ts), ("cursor", cursor)
            )):
                self.send_error(400, "Expected integer timestamps")
                return
            try:
                report = weekly_analytics.report(
                    self.server.analytics_db, start_ts=start_ts, end_ts=end_ts,
                    model=first(query, "model"), mode=first(query, "mode"), origin=first(query, "origin"),
                    collector_enabled=getattr(self.server, "weekly_enabled", True),
                    limit=parse_limit(query, 25), cursor=cursor,
                )
            except ValueError as exc:
                self.send_error(400, str(exc))
                return
            send_json(self, report)
        elif path == "/api/import-status":
            send_json(self, analytics_service.background_import_status())
        elif path == "/api/diagnostics":
            try:
                window_days = max(1, min(int(first(query, "window_days", "7")), 90))
            except ValueError:
                window_days = 7
            send_json(self, analytics_service.diagnostics(window_days, parse_limit(query, 50, 200)))
        elif path == "/api/daily":
            send_json(self, analytics_service.daily(range_key, bucket, start_ts, end_ts, first(query, "source"), time_mode))
        elif path == "/api/turns":
            limit = parse_limit(query)
            model = first(query, "model")
            send_json(self, analytics_service.turns(limit, model, range_key, start_ts, end_ts, first(query, "source")))
        elif path == "/api/tasks":
            limit = parse_limit(query)
            send_json(self, analytics_service.tasks(limit, range_key, start_ts, end_ts, first(query, "source")))
        elif path == "/api/bucket-tasks":
            period = first(query, "period")
            if not period:
                self.send_error(400, "period is required")
                return
            send_json(self, analytics_service.bucket_tasks(period, bucket, range_key, start_ts, end_ts, first(query, "source"), time_mode))
        elif path == "/api/task-detail":
            thread_id = first(query, "thread_id")
            turn_id = first(query, "turn_id")
            if not thread_id or not turn_id:
                self.send_error(400, "thread_id and turn_id are required")
                return
            send_json(self, analytics_service.task_detail(thread_id, turn_id))
        elif path == "/api/models":
            send_json(self, analytics_service.models(range_key, start_ts, end_ts, first(query, "source")))
        else:
            self.send_error(404)

    def log_message(self, format, *args):
        LOGGER.debug(
            "http client=%s request=%s",
            self.address_string(),
            format % args,
        )

    def log_request(self, code="-", size="-"):
        try:
            status_code = int(code)
        except (TypeError, ValueError):
            status_code = 0
        self._response_status = status_code
        level = logging.INFO if status_code >= 400 else logging.DEBUG
        LOGGER.log(
            level,
            "http client=%s method=%s path=%s status=%s size=%s",
            self.address_string(),
            self.command,
            self.path,
            code,
            size,
        )
        if status_code >= 400:
            operation = f"{self.command} {urlparse(self.path).path}"
            diagnostics_service.record_event(
                "http",
                operation,
                severity="error" if status_code >= 500 else "warning",
                code=f"http_{status_code}",
                message=f"HTTP request returned status {status_code}",
                details={"method": self.command, "path": urlparse(self.path).path, "status": status_code},
            )

    def log_error(self, format, *args):
        LOGGER.warning(
            "http error client=%s request=%s",
            self.address_string(),
            format % args,
        )
