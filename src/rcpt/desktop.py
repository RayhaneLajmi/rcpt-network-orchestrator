"""`rcpt` desktop launcher: runs the web app on a private loopback port inside a native window.

Uses pywebview when installed (pip install "rcpt[desktop]"); otherwise opens the default browser.
The server only listens on 127.0.0.1, and sign-in is still required.

Also the entry point of the packaged RCPT.exe (see rcpt.spec). When packaged, all data lives in RCPT_HOME
(~/.rcpt by default), not next to the .exe, so the .exe can run from Downloads, a USB stick or Program Files.
"""
from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

FROZEN = getattr(sys, "frozen", False)


def _prepare_frozen_environment() -> None:
    """Packaged .exe: keep the database, config.json and logs in RCPT_HOME. Must run before rcpt.web is imported,
    because the database URL and config path are read at import time."""
    from rcpt.paths import rcpt_home

    home = rcpt_home()
    home.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("RCPT_DB_URL", "sqlite:///" + (home / "rcpt.db").as_posix())
    os.chdir(home)  # config.json is resolved relative to the working directory
    logging.basicConfig(filename=str(home / "desktop.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # pythonw-style GUI exe: no console, so send stray prints/tracebacks to the log instead of None.
    if sys.stdout is None or sys.stderr is None:
        log_file = open(home / "desktop.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115 (lives for the process)
        sys.stdout = sys.stdout or log_file
        sys.stderr = sys.stderr or log_file


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_up(url: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=1):
                return True
        except Exception:
            time.sleep(0.15)
    return False


def _fatal(message: str) -> None:
    """Report a startup failure. Under pythonw.exe sys.stderr is None, so also show a Windows dialog."""
    if sys.stderr is not None:
        print(message, file=sys.stderr)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "RCPT", 0x10)  # MB_ICONERROR
        except Exception:
            pass


def main() -> None:
    if FROZEN:
        _prepare_frozen_environment()

    import uvicorn
    from rcpt.web.app import create_app  # imported (not passed as a string) so the packaged .exe bundles it

    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    # log_config=None: under pythonw.exe there is no stdout/stderr for uvicorn's default logger to write to.
    config = uvicorn.Config(create_app, factory=True, host="127.0.0.1", port=port, log_config=None)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    if not _wait_until_up(url):
        where = "the log file desktop.log in your .rcpt folder" if FROZEN else "running `python -m rcpt.desktop` from a terminal"
        _fatal("RCPT could not start its local server.\n\nCheck that the database file is not locked by another program, "
               f"then try again. For details see {where}.")
        server.should_exit = True
        sys.exit(1)

    opened_window = False
    try:
        import webview  # type: ignore

        webview.create_window("RCPT — Network Orchestrator", url, width=1360, height=860, min_size=(960, 640))
        webview.start()
        opened_window = True
    except Exception:  # pywebview missing, or no WebView2/GTK/Qt backend on this machine
        logging.getLogger("rcpt.desktop").exception("Native window unavailable; falling back to the browser")

    if not opened_window:
        webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass

    server.should_exit = True
    thread.join(timeout=5)


def run() -> None:
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # packaged .exe has no console: make sure a crash is visible and logged
        logging.getLogger("rcpt.desktop").exception("RCPT crashed")
        _fatal(f"RCPT stopped unexpectedly:\n\n{exc}")
        sys.exit(1)


if __name__ == "__main__":
    run()
