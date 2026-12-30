"""Command line: serve, supervise, stop, status, backup, restore, doctor, reset-password, mcp."""

from __future__ import annotations

import argparse
import getpass
import logging
import logging.handlers
import os
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from . import __version__
from .config import config

BACKOFF = [2, 5, 15, 30, 60]


class SingleInstance:
    """OS file lock: released by the operating system even when the process is killed."""

    def __init__(self, name: str):
        self.path, self.f = config.data_dir / name, None

    def acquire(self) -> bool:
        self.f = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.f.close()
            self.f = None
            return False

    def release(self) -> None:
        if self.f:
            self.f.close()
            self.f = None


def stop_flag() -> Path:
    return config.data_dir / "stop.request"


def setup_logging(name: str) -> None:
    h = logging.handlers.RotatingFileHandler(config.log_dir / f"{name}.log", maxBytes=5_000_000, backupCount=4, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)
    if sys.stderr:  # pythonw has no console
        root.addHandler(logging.StreamHandler())
    # These log full request URLs, which can carry private data.
    for noisy in ("httpx", "httpcore", "apscheduler", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def serve() -> int:
    config.ensure_dirs()
    setup_logging("backend")
    lock = SingleInstance("backend.lock")
    if not lock.acquire():
        logging.error("another backend is already using %s", config.data_dir)
        return 3
    import uvicorn

    from .app import create_app

    stop_flag().unlink(missing_ok=True)
    server = uvicorn.Server(uvicorn.Config(create_app(config), host=config.host, port=config.port, log_config=None, access_log=False,
                                           timeout_graceful_shutdown=5, server_header=False))

    def watch() -> None:
        while not server.should_exit:
            if stop_flag().exists():
                logging.info("stop requested")
                server.should_exit = True
            time.sleep(0.5)

    threading.Thread(target=watch, daemon=True).start()
    try:
        server.run()
        return 0 if server.started else 4
    finally:
        lock.release()


def supervise() -> int:
    """Restarts the backend after a crash. A clean exit or a stop request ends supervision."""
    config.ensure_dirs()
    setup_logging("supervisor")
    lock = SingleInstance("supervisor.lock")
    if not lock.acquire():
        logging.info("a supervisor is already running")
        return 0
    stop_flag().unlink(missing_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    crashes = 0
    while True:
        started = time.monotonic()
        code = subprocess.Popen([sys.executable, "-m", "revenue_os", "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **flags).wait()
        if code == 0 or stop_flag().exists():
            logging.info("backend stopped")
            return 0
        crashes = 1 if time.monotonic() - started > 300 else crashes + 1
        wait = BACKOFF[min(crashes, len(BACKOFF)) - 1]
        logging.error("backend exited with code %s; restarting in %ss (crash %s)", code, wait, crashes)
        for _ in range(wait * 2):
            if stop_flag().exists():
                return 0
            time.sleep(0.5)


def healthy() -> bool:
    try:
        r = httpx.get(f"http://127.0.0.1:{config.port}/api/health", timeout=3, trust_env=False)
        return r.is_success and r.json().get("app") == "revenue-os"
    except (httpx.HTTPError, ValueError):
        return False


def running(name: str) -> bool:
    lock = SingleInstance(name)
    free = lock.acquire()
    lock.release()
    return not free


def stop() -> int:
    config.ensure_dirs()
    if not running("backend.lock") and not running("supervisor.lock"):
        print("Revenue OS is not running")
        return 0
    stop_flag().write_text("stop")
    end = time.monotonic() + 45
    while time.monotonic() < end:
        if not running("backend.lock") and not running("supervisor.lock"):
            stop_flag().unlink(missing_ok=True)
            print("Revenue OS stopped")
            return 0
        time.sleep(0.5)
    print("Revenue OS did not stop within 45 seconds", file=sys.stderr)
    return 1


def restore(path: str) -> int:
    from .core.maintenance import apply_pending_restore, stage_restore

    config.ensure_dirs()
    if running("backend.lock"):
        print("Stop Revenue OS first", file=sys.stderr)
        return 1
    stage_restore(config, Path(path))
    apply_pending_restore(config)
    print("Database restored. The previous one was saved in the backups folder")
    return 0


def reset_password() -> int:
    from .core import audit, auth
    from .core.db import Database

    if not config.db_path.exists():
        print("There is no database yet", file=sys.stderr)
        return 1
    pw = getpass.getpass("New password (10 characters or more): ")
    if pw != getpass.getpass("Repeat it: "):
        print("The passwords are different", file=sys.stderr)
        return 1
    db = Database(config.db_path)
    with db.session() as s:
        auth.set_password(s, pw)
        audit.record(s, "local-admin", "auth.password_reset")
    print("Password changed")
    return 0


def doctor() -> int:
    from .business.media import capabilities
    from .core.secrets import open_store

    config.ensure_dirs()
    cap = capabilities(config.ffmpeg)
    store = open_store(config.data_dir, config.secret_backend)
    try:
        store.set("doctor", "ok")
        secret_ok = store.get("doctor") == "ok"
        store.delete("doctor")
    except Exception as e:  # noqa: BLE001 - reported to the user
        secret_ok = False
        print(f"secret store error: {e}")
    rows = [("Revenue OS", __version__, True), ("Python", platform.python_version(), sys.version_info >= (3, 11)), ("Data folder", str(config.data_dir), True),
            ("Dashboard built", str((Path(__file__).parent / "web" / "index.html").exists()), (Path(__file__).parent / "web" / "index.html").exists()),
            ("FFmpeg", f"encoder: {cap['encoder']}" if cap["ffmpeg"] else "not found (videos cannot be rendered)", bool(cap["encoder"]) and cap["ass"]),
            ("Secret store", store.name, secret_ok), ("Backend", "running" if healthy() else "not running", True)]
    for name, value, good in rows:
        print(f"[{'ok' if good else '!!'}] {name}: {value}")
    return 0 if all(r[2] for r in rows if r[0] != "FFmpeg") else 1


def main() -> int:
    p = argparse.ArgumentParser(prog="revenue-os")
    p.add_argument("command", choices=["serve", "supervise", "stop", "status", "backup", "restore", "doctor", "reset-password", "mcp", "version"])
    p.add_argument("file", nargs="?", help="backup file for restore, assistant name for mcp")
    a = p.parse_args()
    match a.command:
        case "serve":
            return serve()
        case "supervise":
            return supervise()
        case "stop":
            return stop()
        case "status":
            ok = healthy()
            print("running" if ok else "not running")
            return 0 if ok else 1
        case "backup":
            from .core.maintenance import make_backup

            if not config.db_path.exists():
                print("There is no database yet", file=sys.stderr)
                return 1
            print(make_backup(config, "manual"))
            return 0
        case "restore":
            if not a.file:
                p.error("restore needs a backup file")
            return restore(a.file)
        case "mcp":
            from .mcp_server import run

            if not a.file:
                p.error("mcp needs the assistant name shown in Settings > Connections")
            return run(a.file)
        case "doctor":
            return doctor()
        case "reset-password":
            return reset_password()
        case _:
            print(__version__)
            return 0


if __name__ == "__main__":
    sys.exit(main())
