from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import re
import threading
from typing import Any

from app.core.config import load_config
from app.storage.connection import connect
from app.storage.schema import init_db


DEFAULT_RETENTION_DAYS = 30
DEFAULT_WINDOW_DAYS = 7
MAX_MESSAGE_LENGTH = 500
MAX_DETAIL_LENGTH = 500
_WRITE_LOCK = threading.Lock()
LOGGER = logging.getLogger("token_lens.diagnostics")


def record_event(
    source: str,
    operation: str,
    *,
    severity: str = "error",
    code: str = "",
    message: str,
    details: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> None:
    try:
        _record_event(
            source,
            operation,
            severity=severity,
            code=code,
            message=message,
            details=details,
            db_path=db_path,
        )
    except Exception:
        # Diagnostics must never turn the original API/import failure into a
        # second application failure.
        LOGGER.exception("diagnostic event could not be persisted source=%s operation=%s", source, operation)


def _record_event(
    source: str,
    operation: str,
    *,
    severity: str = "error",
    code: str = "",
    message: str,
    details: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> None:
    """Persist safe, deduplicated operational metadata.

    Callers must pass metadata only. This function deliberately bounds strings
    and serializes only the supplied details dictionary; it never accepts or
    stores request/response bodies.
    """
    source = _safe_text(source, 80) or "unknown"
    operation = _safe_text(operation, 120) or "unknown"
    severity = _normalize_severity(severity)
    code = _safe_code(code)
    message = _safe_text(message, MAX_MESSAGE_LENGTH) or "unspecified failure"
    safe_details = _safe_details(details)
    fingerprint = _fingerprint(source, operation, severity, code, message)
    now = _utc_now()
    path = db_path or str(load_config()["analytics_db"])
    init_db(path)

    with _WRITE_LOCK:
        con = connect(path)
        try:
            updated = con.execute(
                """
                update diagnostics_events
                   set last_seen = ?, occurrence_count = occurrence_count + 1,
                       severity = ?, message = ?, details_json = ?, resolved_at = null
                 where fingerprint = ?
                """,
                [now, severity, message, _encode_details(safe_details), fingerprint],
            ).rowcount
            if not updated:
                con.execute(
                    """
                    insert into diagnostics_events (
                      fingerprint, first_seen, last_seen, occurrence_count,
                      source, operation, severity, code, message, details_json, resolved_at
                    ) values (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, null)
                    """,
                    [
                        fingerprint,
                        now,
                        now,
                        source,
                        operation,
                        severity,
                        code,
                        message,
                        _encode_details(safe_details),
                    ],
                )
            retention_days = _retention_days()
            cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
            con.execute("delete from diagnostics_events where last_seen < ?", [cutoff])
            con.commit()
        finally:
            con.close()


def read_summary(db_path: str | None = None, *, window_days: int = DEFAULT_WINDOW_DAYS, limit: int = 50) -> dict:
    path = db_path or str(load_config()["analytics_db"])
    init_db(path)
    window_days = max(1, min(int(window_days), 90))
    limit = max(1, min(int(limit), 200))
    since = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    con = connect(path)
    try:
        rows = con.execute(
            """
            select source, operation, severity, code, message, details_json,
                   first_seen, last_seen, occurrence_count, resolved_at
              from diagnostics_events
             where last_seen >= ?
             order by case severity when 'critical' then 0 when 'error' then 1
                                      when 'warning' then 2 else 3 end,
                      last_seen desc
             limit ?
            """,
            [since, limit],
        ).fetchall()
        totals = con.execute(
            """
            select count(*) as incidents,
                   coalesce(sum(occurrence_count), 0) as occurrences,
                   coalesce(sum(case when severity in ('critical', 'error') and resolved_at is null then 1 else 0 end), 0) as errors,
                   coalesce(sum(case when severity = 'warning' and resolved_at is null then 1 else 0 end), 0) as warnings
              from diagnostics_events
             where last_seen >= ?
            """,
            [since],
        ).fetchone()
        by_source = con.execute(
            """
            select source, severity, count(*) as incidents,
                   coalesce(sum(occurrence_count), 0) as occurrences
              from diagnostics_events
             where last_seen >= ?
             group by source, severity
             order by incidents desc, source
            """,
            [since],
        ).fetchall()
    finally:
        con.close()

    recent = [_row_to_dict(row) for row in rows]
    error_count = int(totals["errors"] or 0)
    warning_count = int(totals["warnings"] or 0)
    health = "critical" if error_count else "warning" if warning_count else "healthy"
    return {
        "ok": True,
        "generated_at": _utc_now(),
        "window_days": window_days,
        "health": health,
        "totals": {
            "incidents": int(totals["incidents"] or 0),
            "occurrences": int(totals["occurrences"] or 0),
            "errors": error_count,
            "warnings": warning_count,
        },
        "by_source": [dict(row) for row in by_source],
        "recent": recent,
    }


def resolve_events(source: str, operation: str, db_path: str | None = None) -> None:
    try:
        _resolve_events(source, operation, db_path)
    except Exception:
        LOGGER.warning("diagnostic event resolution skipped source=%s operation=%s", source, operation)


def _resolve_events(source: str, operation: str, db_path: str | None = None) -> None:
    path = db_path or str(load_config()["analytics_db"])
    init_db(path)
    source = _safe_text(source, 80) or "unknown"
    operation = _safe_text(operation, 120) or "unknown"
    with _WRITE_LOCK:
        con = connect(path)
        try:
            if source == "http" and " " in operation:
                method, request_path = operation.split(" ", 1)
                con.execute(
                    """
                    update diagnostics_events
                       set resolved_at = ?
                     where source = ? and resolved_at is null
                       and (operation = ? or (operation = 'request' and details_json like ?))
                    """,
                    [_utc_now(), source, operation, f'%"path":"{request_path}"%'],
                )
            else:
                con.execute(
                    "update diagnostics_events set resolved_at = ? where source = ? and operation = ? and resolved_at is null",
                    [_utc_now(), source, operation],
                )
            con.commit()
        finally:
            con.close()


def suggested_action(source: str, operation: str, code: str, message: str) -> str:
    code = str(code or "")
    if code == "codex_app_server_unavailable":
        return "Проверьте локальный Codex launcher и повторите запрос лимитов."
    if code == "codex_rate_limits_stale":
        return "Данные лимитов устарели: перезапустите Codex app-server и обновите страницу."
    if code == "source_import_failed":
        return "Проверьте путь источника, доступ к файлу и повторите импорт."
    if code == "source_warning":
        return "Проверьте предупреждение источника и локальную конфигурацию."
    if source == "http":
        return "Проверьте маршрут и состояние backend endpoint."
    return "Повторите операцию и проверьте подробности события."


def _row_to_dict(row) -> dict:
    details = _decode_details(row["details_json"])
    item = {
        "source": row["source"],
        "operation": row["operation"],
        "severity": row["severity"],
        "code": row["code"] or "",
        "message": row["message"],
        "first_seen": row["first_seen"],
        "last_seen": row["last_seen"],
        "occurrence_count": row["occurrence_count"],
        "resolved_at": row["resolved_at"],
        "resolved": bool(row["resolved_at"]),
        "details": details,
    }
    item["action"] = suggested_action(item["source"], item["operation"], item["code"], item["message"])
    return item


def _fingerprint(source: str, operation: str, severity: str, code: str, message: str) -> str:
    value = "\x1f".join((source, operation, severity, code, _normalize_message(message)))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_message(value: str) -> str:
    return re.sub(r"\d+", "#", value.lower()).strip()


def _safe_text(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _safe_code(value: Any) -> str:
    return re.sub(r"[^a-zA-Z0-9_.:-]", "_", _safe_text(value, 100))


def _normalize_severity(value: Any) -> str:
    return value if value in {"info", "warning", "error", "critical"} else "error"


def _safe_details(details: dict[str, Any] | None) -> dict[str, str | int | float | bool | None]:
    if not isinstance(details, dict):
        return {}
    result = {}
    for key, value in details.items():
        safe_key = re.sub(r"[^a-zA-Z0-9_.:-]", "_", _safe_text(key, 80))
        if any(token in safe_key.lower() for token in ("body", "prompt", "response", "request", "authorization", "secret", "token")):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[safe_key] = _safe_text(value, MAX_DETAIL_LENGTH) if isinstance(value, str) else value
    return result


def _encode_details(details: dict) -> str:
    return json.dumps(details, ensure_ascii=False, separators=(",", ":"))


def _decode_details(value: str | None) -> dict:
    try:
        parsed = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _retention_days() -> int:
    try:
        return max(1, min(int(load_config().get("diagnostics_retention_days", DEFAULT_RETENTION_DAYS)), 365))
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
