"""Runtime configuration. Everything comes from environment variables or the data directory."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RevenueOS"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "revenue-os"


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("REVENUE_OS_DATA_DIR") or default_data_dir()))
    host: str = "127.0.0.1"  # loopback only, on purpose: not configurable from the environment
    port: int = field(default_factory=lambda: _int("REVENUE_OS_PORT", 8765))
    workers: int = field(default_factory=lambda: max(1, min(8, _int("REVENUE_OS_WORKERS", 3))))
    cpu_limit_pct: int = field(default_factory=lambda: _int("REVENUE_OS_CPU_LIMIT", 85))
    ram_limit_pct: int = field(default_factory=lambda: _int("REVENUE_OS_RAM_LIMIT", 88))
    ffmpeg: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_FFMPEG", "ffmpeg"))
    ffprobe: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_FFPROBE", "ffprobe"))
    llama_url: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_LLAMA_URL", ""))
    timezone: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_TZ", "Asia/Bangkok"))
    secret_backend: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_SECRET_BACKEND", "auto"))
    dev_origin: str = field(default_factory=lambda: os.environ.get("REVENUE_OS_DEV_ORIGIN", ""))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "revenue_os.db"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "inbox"

    @property
    def outbox_dir(self) -> Path:
        return self.data_dir / "outbox"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.media_dir, self.inbox_dir, self.outbox_dir,
                  self.backup_dir, self.tmp_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            self.data_dir.chmod(0o700)


config = Config()
