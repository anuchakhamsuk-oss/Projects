"""Backups, restore, cleanup and other housekeeping jobs."""

from __future__ import annotations

import os
import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select

from ..config import Config
from ..models import Alert, Asset, Job, ResourceSample
from . import approvals, audit, settings
from .alerts import raise_alert, resolve
from .db import utcnow
from .queue import job


def check_database(path: Path) -> None:
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as c:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if ok != "ok":
        raise ValueError(f"integrity check failed: {ok}")
    if not {"jobs", "transactions", "alembic_version"} <= tables:
        raise ValueError("this file is not a Revenue OS backup")


def make_backup(config: Config, label: str = "auto") -> Path:
    """Online, consistent copy; verified before it is given its final name."""
    config.ensure_dirs()
    out = config.backup_dir / f"revenue_os-{datetime.now():%Y%m%d-%H%M%S-%f}-{label}.db"
    tmp = out.with_suffix(".partial")
    with closing(sqlite3.connect(config.db_path, timeout=30)) as src, closing(sqlite3.connect(tmp)) as dst:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
    check_database(tmp)
    os.replace(tmp, out)
    return out


def list_backups(config: Config) -> list[dict]:
    files = sorted(config.backup_dir.glob("revenue_os-*.db"), reverse=True)
    return [{"name": f.name, "bytes": f.stat().st_size,
             "created_at": datetime.fromtimestamp(f.stat().st_mtime).astimezone().isoformat()} for f in files]


def stage_restore(config: Config, source: Path) -> None:
    """The live database is never overwritten while open: the swap happens at the next start."""
    check_database(source)
    tmp = config.data_dir / "restore.partial"
    shutil.copy2(source, tmp)
    os.replace(tmp, config.data_dir / "restore.pending")


def apply_pending_restore(config: Config) -> bool:
    pending = config.data_dir / "restore.pending"
    if not pending.exists():
        return False
    check_database(pending)
    if config.db_path.exists():
        make_backup(config, "before-restore")
    for suffix in ("-wal", "-shm"):
        Path(str(config.db_path) + suffix).unlink(missing_ok=True)
    os.replace(pending, config.db_path)
    return True


@job("system.backup", "Back up the database", "สำรองฐานข้อมูล", resource="light")
def backup_job(ctx):
    try:
        path = make_backup(ctx.config)
    except Exception as e:
        with ctx.session() as s:
            raise_alert(s, "backup_failed", "Database backup failed", "สำรองฐานข้อมูลไม่สำเร็จ",
                        severity="critical", detail=str(e))
        raise
    with ctx.session() as s:
        keep = max(3, settings.get(s, "backup_keep"))
        autos = sorted(ctx.config.backup_dir.glob("revenue_os-*-auto.db"), reverse=True)
        for old in autos[keep:]:
            old.unlink(missing_ok=True)
        resolve(s, "backup_failed")
        audit.record(s, "system", "backup.created", path.name)
    return {"file": path.name, "bytes": path.stat().st_size}


@job("system.cleanup", "Clean up temporary files", "ลบไฟล์ชั่วคราว")
def cleanup_job(ctx):
    freed = 0
    with ctx.session() as s:
        tmp_days, log_days = settings.get(s, "tmp_keep_days"), settings.get(s, "log_keep_days")
        cut = utcnow() - timedelta(days=log_days)
        jobs = s.execute(delete(Job).where(Job.status.in_(("succeeded", "cancelled")), Job.finished_at < cut)).rowcount
        s.execute(delete(ResourceSample).where(ResourceSample.at < cut))
        s.execute(delete(Alert).where(Alert.resolved_at < cut))
        expired = approvals.expire(s)
    limit = time.time() - tmp_days * 86400
    for base, cutoff in ((ctx.config.tmp_dir, limit), (ctx.config.log_dir, time.time() - log_days * 86400)):
        for f in base.rglob("*"):
            if f.is_file() and f.stat().st_mtime < cutoff:
                freed += f.stat().st_size
                f.unlink(missing_ok=True)
    return {"freed_bytes": freed, "old_jobs": jobs, "expired_approvals": expired}


@job("system.audit_verify", "Verify the audit log", "ตรวจสอบบันทึกการใช้งาน")
def audit_verify_job(ctx):
    with ctx.session(readonly=True) as s:
        result = audit.verify(s)
    with ctx.session() as s:
        if result["ok"]:
            resolve(s, "audit_broken")
        else:
            raise_alert(s, "audit_broken", "The audit log has been altered", "บันทึกการใช้งานถูกแก้ไข",
                        severity="critical", detail=f"first bad entry: {result['broken_at']}")
    return result


@job("system.media_check", "Check media files", "ตรวจไฟล์สื่อ")
def media_check_job(ctx):
    missing = []
    with ctx.session() as s:
        for a in s.scalars(select(Asset)):
            if not (ctx.config.media_dir / a.path).exists():
                missing.append(a.id)
        if missing:
            raise_alert(s, "media_missing", "Some media files are missing", "ไฟล์สื่อบางไฟล์หายไป",
                        detail=f"asset ids: {missing[:20]}")
        else:
            resolve(s, "media_missing")
    return {"missing": missing}
