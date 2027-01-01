from __future__ import annotations

import threading
import time
from http.server import ThreadingHTTPServer
import logging
import os
import socket

from app.api.handlers import AnalyticsHandler
from app.core.config import load_config
from app.core.logging_config import configure_logging
from app.services.codex_limit_history import collect_codex_limit_history
from app.services.weekly_collector import IMPORTS
from app.services.data_refresh import auto_import_loop, run_import
from app.services.analytics_service import prepare_database


LOGGER = logging.getLogger("token_lens.server")


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False
    analytics_db: str | None = None

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _run_initial_import_once() -> None:
    try:
        run_import()
    except Exception:
        LOGGER.exception("initial import failed")


def _delayed_auto_import_loop(
    interval: int,
    sleep=time.sleep,
    loop=auto_import_loop,
) -> None:
    sleep(interval)
    loop(interval)


def _delayed_initial_import_once() -> None:
    time.sleep(2)
    _run_initial_import_once()


def start_import_thread(interval: int) -> threading.Thread | None:
    if interval > 0:
        thread = threading.Thread(target=_delayed_auto_import_loop, args=(interval,), daemon=True)
        thread.start()
        return thread
    if interval == 0:
        thread = threading.Thread(target=_delayed_initial_import_once, daemon=True)
        thread.start()
        return thread
    LOGGER.info("automatic imports disabled auto_import_seconds=%s", interval)
    return None


def main():
    config = load_config()
    log_path = configure_logging(config)
    prepare_database(config["analytics_db"])

    interval = int(config.get("auto_import_seconds", 30))
    httpd = ExclusiveThreadingHTTPServer((config["host"], int(config["port"])), AnalyticsHandler)
    httpd.analytics_db = config["analytics_db"]
    LOGGER.info(
        "server starting pid=%s parent_pid=%s host=%s port=%s analytics_db=%s "
        "auto_import_seconds=%s log_file=%s",
        os.getpid(),
        os.getppid(),
        config["host"],
        config["port"],
        config["analytics_db"],
        interval,
        log_path,
    )

    httpd.weekly_enabled = (config.get("codex_rate_limits_enabled") is not False
                            and config.get("codex_weekly_analytics_enabled", True))
    if httpd.weekly_enabled:
        IMPORTS.attach(config["analytics_db"])
    start_import_thread(interval)
    stop_limit_history = threading.Event()
    if config.get("codex_rate_limits_enabled") is not False:
        threading.Thread(
            target=collect_codex_limit_history,
            args=(config, stop_limit_history),
            name="codex-limit-history",
            daemon=True,
        ).start()

    print(f"Token Lens: http://{config['host']}:{config['port']}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("server interrupted")
    except Exception:
        LOGGER.exception("server crashed")
        raise
    finally:
        stop_limit_history.set()
        IMPORTS.event.set()
        LOGGER.info("server stopping")
        httpd.server_close()


if __name__ == "__main__":
    main()
