"""Entry point: starts the local server, opens the browser, and shuts down cleanly.

Run from the project root with:  python -m backend.main
"""

from __future__ import annotations

import logging
import os
import sys
import webbrowser
from logging.handlers import RotatingFileHandler

from backend import messages, settings, web_server
from backend.job_state import JobState


def _configure_logging() -> None:
    log_file = settings.ensure_data_dirs() / "logs" / "app.log"
    handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _show_error(text: str) -> None:
    """Windowed builds have no console, so a startup failure is shown in a message box."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, settings.APP_TITLE, 0x10)


def main() -> int:
    """Serves until the user closes the app. A restart request starts a fresh server on the same port,
    so the open browser tab reconnects by itself: profiles are read again and the in-memory state is cleared."""
    _configure_logging()
    log = logging.getLogger(__name__)
    previous_port = os.environ.pop("APILAB_REOPEN_PORT", "")
    port = int(previous_port) if previous_port.isascii() and previous_port.isdecimal() else 0
    if not 1024 <= port <= 65535:
        port = 0
    opened = bool(port)
    while True:
        job = JobState()
        try:
            server = web_server.create_server(job, port)
        except OSError:
            if not port:
                raise
            log.warning("could not reuse port %s; opening a fresh page", port)
            server = web_server.create_server(job)
            opened = False
        port = server.server_address[1]
        log.info("listening on 127.0.0.1:%s", port)
        server.scheduler.start()
        if not opened:
            webbrowser.open(f"http://127.0.0.1:{port}/")
            opened = True
        try:
            server.serve_forever()
        finally:
            server.scheduler.stop()
            server.tests.cancel()
            job.request_stop()
            job.join(timeout=10)
            server.server_close()
        if not server.restart_requested:
            return 0
        log.info("restart requested; starting again on port %s", port)


def _finish(code: int) -> None:
    """Ends the process even if a library thread is still alive: the exit button must close the program fully."""
    logging.shutdown()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    os._exit(code)


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        logging.getLogger(__name__).exception("startup failed")
        _show_error(messages.text("startup_failed"))
        raise
    _finish(code)
