"""Worker threads, resource governor and scheduler. Runs inside the backend, independent of any dashboard."""

from __future__ import annotations

import logging
import subprocess
import threading
import time
import traceback
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psutil
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select

from ..config import Config
from ..models import Job, ResourceSample, Schedule
from . import queue, settings
from .alerts import raise_alert, resolve
from .db import Database, utcnow
from .events import publish

logger = logging.getLogger("revenue_os.worker")


class JobContext:
    """What a job handler gets. Database access is through short transactions only."""

    def __init__(self, runtime: Runtime, j: Job, worker: str):
        self.rt, self.db, self.config, self.secrets = runtime, runtime.db, runtime.config, runtime.secrets
        self.id, self.kind, self.payload, self.demo, self.worker = j.id, j.kind, j.payload, j.is_demo, worker
        self.attempt, self.checkpoint = j.attempts, dict(j.checkpoint or {})
        self.stop = threading.Event()
        self.deadline = time.monotonic() + queue.KINDS[j.kind].timeout

    @contextmanager
    def session(self, readonly: bool = False):
        with self.db.session(demo=self.demo, readonly=readonly) as s:
            yield s

    def check(self) -> None:
        if self.stop.is_set():
            raise queue.Cancelled
        if time.monotonic() > self.deadline:
            raise TimeoutError("task exceeded its time limit")

    def progress(self, pct: int, note: str = "") -> None:
        self.check()
        with self.db.session() as s:
            j = s.get(Job, self.id)
            j.progress, j.note = max(0, min(99, pct)), note[:200]
        publish("jobs", id=self.id, status="running", progress=pct)

    def save(self, **values) -> None:
        """Merge into the checkpoint. A retry or a restart resumes with these values."""
        self.checkpoint.update(values)
        with self.db.session() as s:
            s.get(Job, self.id).checkpoint = dict(self.checkpoint)

    def log(self, message: str, level: str = "info") -> None:
        with self.db.session() as s:
            queue.log(s, self.id, message, level)

    def run(self, argv: list[str], *, cwd=None) -> str:
        """Runs a program without a shell, at low priority, and stops it when the job is cancelled."""
        flags = {}
        if hasattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS"):
            flags["creationflags"] = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
        log_path = self.config.tmp_dir / f"job-{self.id}-{uuid.uuid4().hex[:6]}.log"
        try:
            with open(log_path, "wb") as out:
                p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                     cwd=cwd, **flags)
                if not flags:
                    try:
                        psutil.Process(p.pid).nice(10)
                    except psutil.Error:
                        pass
                try:
                    while p.poll() is None:
                        self.check()
                        time.sleep(0.1)
                except BaseException:
                    self._kill_tree(p)
                    raise
            tail = log_path.read_bytes()[-4000:].decode("utf-8", "replace")
            if p.returncode != 0:
                raise RuntimeError(f"{argv[0]} exited with {p.returncode}: {tail[-900:]}")
            return tail
        finally:
            log_path.unlink(missing_ok=True)

    @staticmethod
    def _kill_tree(p: subprocess.Popen) -> None:
        try:
            for child in psutil.Process(p.pid).children(recursive=True):
                child.kill()
        except psutil.Error:
            pass
        p.kill()
        p.wait(10)


class Runtime:
    def __init__(self, config: Config, db: Database, secrets):
        self.config, self.db, self.secrets = config, db, secrets
        self.shutdown = threading.Event()
        self.threads: list[threading.Thread] = []
        self.active: dict[int, JobContext] = {}
        self.lock = threading.Lock()
        self.heavy = threading.Semaphore(1)  # one CPU- or GPU-heavy job at a time: 16 GB RAM, one encoder
        self.started_at = utcnow()
        self.tz = ZoneInfo(config.timezone)
        self.scheduler: BackgroundScheduler | None = None
        self.load = {"cpu": 0.0, "ram": 0.0}
        self.throttled = False

    # ---- lifecycle

    def start(self) -> None:
        with self.db.session() as s:
            n = queue.recover(s, startup=True)
        if n:
            logger.warning("recovered %s interrupted job(s)", n)
        for i in range(self.config.workers):
            # The first thread never takes heavy work, so approvals and publishing are not blocked by a render.
            t = threading.Thread(target=self._loop, args=(i, i == 0 and self.config.workers > 1),
                                 name=f"worker-{i}", daemon=True)
            t.start()
            self.threads.append(t)
        t = threading.Thread(target=self._monitor, name="monitor", daemon=True)
        t.start()
        self.threads.append(t)
        self.scheduler = BackgroundScheduler(timezone=self.tz)
        self.reload_schedules(catch_up=True)
        self.scheduler.start()

    def stop(self, timeout: float = 20) -> None:
        self.shutdown.set()
        if self.scheduler and self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        end = time.monotonic() + timeout
        for t in self.threads:
            t.join(max(0.1, end - time.monotonic()))

    # ---- workers

    def _loop(self, index: int, light_only: bool) -> None:
        worker = f"w{index}-{uuid.uuid4().hex[:8]}"
        while not self.shutdown.is_set():
            heavy = False
            try:
                kinds = ["light"]
                if not light_only and not self.throttled and self.heavy.acquire(blocking=False):
                    heavy = True
                    kinds += ["cpu", "gpu"]
                j = None
                with self.db.session(readonly=True) as s:
                    blocked = settings.get(s, "emergency_stop") or settings.get(s, "queue_paused")
                    due = not blocked and s.scalar(select(func.count(Job.id)).where(
                        Job.status == "queued", Job.run_at <= utcnow(), Job.resource.in_(kinds)))
                if due:
                    with self.db.session() as s:
                        j = queue.claim(s, worker, kinds)
                if j is None:
                    self.shutdown.wait(0.5)
                    continue
                if j.resource == "light" and heavy:
                    self.heavy.release()
                    heavy = False
                self._execute(j, worker)
            except Exception:  # noqa: BLE001 - the loop must outlive any single failure
                logger.exception("worker loop error")
                self.shutdown.wait(2)
            finally:
                if heavy:
                    self.heavy.release()

    def _execute(self, j: Job, worker: str) -> None:
        k = queue.KINDS.get(j.kind)
        ctx = JobContext(self, j, worker) if k else None
        if k is None:
            with self.db.session() as s:
                queue.fail(s, s.get(Job, j.id), f"unknown task kind {j.kind}", permanent=True)
            return
        with self.lock:
            self.active[j.id] = ctx
        try:
            result = k.fn(ctx)
            with self.db.session() as s:
                queue.finish(s, j.id, worker, result)
        except queue.Cancelled:
            with self.db.session() as s:
                row = s.get(Job, j.id)
                if self.shutdown.is_set() and not row.cancel_requested and k.safe_to_repeat:
                    row.status, row.run_at, row.worker, row.lease_until = "queued", utcnow(), "", None
                    row.attempts -= 1  # a clean shutdown is not a failure
                    queue.log(s, j.id, "Paused by shutdown; will resume")
                else:
                    row.status, row.finished_at, row.lease_until = "cancelled", utcnow(), None
                    queue.log(s, j.id, "Stopped")
            publish("jobs", id=j.id, status="cancelled")
        except Exception as e:  # noqa: BLE001 - any handler error becomes a recorded job failure
            logger.warning("job %s (%s) failed: %s\n%s", j.id, j.kind, e, traceback.format_exc())
            with self.db.session() as s:
                queue.fail(s, s.get(Job, j.id), f"{type(e).__name__}: {e}",
                           permanent=isinstance(e, queue.PermanentError) or not k.safe_to_repeat)
        finally:
            with self.lock:
                self.active.pop(j.id, None)

    def stop_active(self) -> None:
        with self.lock:
            for ctx in self.active.values():
                ctx.stop.set()

    # ---- monitor: heartbeats, lost leases, resource limits

    def _monitor(self) -> None:
        psutil.cpu_percent()
        proc, last_sample, last_beat, high_since = psutil.Process(), 0.0, 0.0, None
        while not self.shutdown.wait(1):
            try:
                now = time.monotonic()
                self.load = {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent}
                over = self.load["ram"] > self.config.ram_limit_pct or self.load["cpu"] > self.config.cpu_limit_pct
                high_since = (high_since or now) if over else None
                with self.lock:
                    ours = any(queue.KINDS[k].resource != "light" for k in self._active_kinds())
                # Other programs are busy: hold back new heavy work. Our own render is allowed to use the CPU.
                self.throttled = bool(high_since and now - high_since > 10 and not ours)
                if now - last_beat >= 3:
                    last_beat = now
                    self._beat()
                if now - last_sample >= 60:
                    last_sample = now
                    self._sample(proc)
            except Exception:  # noqa: BLE001
                logger.exception("monitor error")
        self.stop_active()

    def _active_kinds(self) -> list[str]:
        return [c.kind for c in self.active.values()]

    def _beat(self) -> None:
        with self.lock:
            items = list(self.active.items())
        with self.db.session(readonly=True) as s:
            halted = settings.get(s, "emergency_stop")
            lost = s.scalar(select(func.count(Job.id)).where(Job.status == "running", Job.lease_until < utcnow()))
        if halted:
            self.stop_active()
        if items or lost:
            with self.db.session() as s:
                for jid, ctx in items:
                    if not queue.heartbeat(s, jid, ctx.worker):
                        ctx.stop.set()
                queue.recover(s)

    def _sample(self, proc: psutil.Process) -> None:
        free = psutil.disk_usage(str(self.config.data_dir)).free / 1e9
        with self.db.session() as s:
            s.add(ResourceSample(cpu_pct=self.load["cpu"], ram_pct=self.load["ram"], disk_free_gb=round(free, 2),
                                 proc_ram_mb=round(proc.memory_info().rss / 1e6, 1), jobs_running=len(self.active)))
            if free < 10:
                raise_alert(s, "disk_low", "Disk space is low", "พื้นที่ดิสก์เหลือน้อย",
                            severity="critical" if free < 3 else "warning", detail=f"{free:.1f} GB free")
            else:
                resolve(s, "disk_low")
        publish("system", **self.load)

    # ---- schedules

    def reload_schedules(self, catch_up: bool = False) -> None:
        if not self.scheduler:
            return
        self.scheduler.remove_all_jobs()
        with self.db.session(readonly=True) as s:
            rows = s.scalars(select(Schedule).where(Schedule.enabled.is_(True))).all()
        for r in rows:
            trig = CronTrigger.from_crontab(r.cron, timezone=self.tz)
            self.scheduler.add_job(self.fire, trig, args=[r.key], id=r.key, coalesce=True, misfire_grace_time=300,
                                   max_instances=1)
            if catch_up and r.catch_up and r.last_fired_at:
                due = trig.get_next_fire_time(None, r.last_fired_at.astimezone(self.tz) + timedelta(seconds=1))
                if due and due < datetime.now(self.tz):
                    self.fire(r.key)  # the computer was off at the scheduled time: run it once now

    def next_run(self, key: str) -> str | None:
        j = self.scheduler.get_job(key) if self.scheduler else None
        t = getattr(j, "next_run_time", None)
        return t.isoformat() if t else None

    def fire(self, key: str) -> None:
        with self.db.session() as s:
            if settings.get(s, "emergency_stop"):
                return
            r = s.scalar(select(Schedule).where(Schedule.key == key))
            if r and r.enabled:
                r.last_fired_at = utcnow()
                queue.enqueue(s, r.job_kind, r.payload, dedupe=f"schedule:{key}", priority=40, demo=False)
