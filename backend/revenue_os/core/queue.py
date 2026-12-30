"""Persistent job queue on SQLite: atomic claims, leases, checkpoints, bounded retries, deduplication."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, text, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..models import Job, JobLog
from .alerts import raise_alert
from .db import utcnow
from .events import emit

LEASE = timedelta(seconds=90)


@dataclass(frozen=True)
class Kind:
    name: str
    fn: Callable
    title_en: str
    title_th: str
    resource: str = "light"
    max_attempts: int = 3
    timeout: int = 1800
    # False: an interrupted run may already have acted on the outside world, so recovery must not repeat it.
    safe_to_repeat: bool = True


KINDS: dict[str, Kind] = {}


def job(name: str, en: str, th: str, **kw):
    def deco(fn):
        if name in KINDS and KINDS[name].fn.__module__ != fn.__module__:
            raise RuntimeError(f"duplicate job kind {name}")
        KINDS[name] = Kind(name, fn, en, th, **kw)
        return fn

    return deco


class PermanentError(Exception):
    """Retrying cannot help: bad input, missing permission, wrong account."""


class Cancelled(Exception):
    pass


def enqueue(s: Session, kind: str, payload: dict | None = None, *, dedupe: str | None = None, priority: int = 50,
            run_at: datetime | None = None, demo: bool | None = None) -> Job:
    """Adds a job in the caller's transaction. With a dedupe key, a live job with that key is returned instead."""
    k = KINDS[kind]
    demo = bool(s.info.get("demo")) if demo is None else demo
    if dedupe:
        dedupe = f"{'demo:' if demo else ''}{dedupe}"
    stmt = insert(Job).values(
        kind=kind, payload=payload or {}, status="queued", dedupe_key=dedupe, priority=priority,
        run_at=run_at or utcnow(), resource=k.resource, max_attempts=k.max_attempts, is_demo=demo, attempts=0,
        checkpoint={}, progress=0, note="", error="", worker="", cancel_requested=False, created_at=utcnow(),
    ).on_conflict_do_nothing()
    s.flush()
    res = s.execute(stmt)
    if res.rowcount:
        row = s.get(Job, res.inserted_primary_key[0])
        emit(s, "jobs", id=row.id, status="queued")
        return row
    return s.scalar(select(Job).where(Job.dedupe_key == dedupe, Job.status.in_(("queued", "running"))))


def claim(s: Session, worker: str, resources: list[str]) -> Job | None:
    marks = ",".join(f":r{i}" for i in range(len(resources)))
    now = utcnow().replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
    lease = (utcnow() + LEASE).replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
    row = s.execute(text(
        f"""UPDATE jobs SET status='running', worker=:w, lease_until=:lease, attempts=attempts+1,
            started_at=:now, finished_at=NULL, error=''
            WHERE id=(SELECT id FROM jobs WHERE status='queued' AND run_at<=:now AND resource IN ({marks})
                      ORDER BY priority DESC, run_at, id LIMIT 1) AND status='queued' RETURNING id"""  # noqa: S608
    ), {"w": worker, "lease": lease, "now": now, **{f"r{i}": r for i, r in enumerate(resources)}}).first()
    if not row:
        return None
    emit(s, "jobs", id=row[0], status="running")
    return s.get(Job, row[0])


def heartbeat(s: Session, job_id: int, worker: str) -> bool:
    """Extends the lease. Returns False when this worker no longer owns the job or it must stop."""
    r = s.execute(update(Job).where(Job.id == job_id, Job.worker == worker, Job.status == "running",
                                    Job.cancel_requested.is_(False)).values(lease_until=utcnow() + LEASE))
    return r.rowcount == 1


def log(s: Session, job_id: int, message: str, level: str = "info") -> None:
    s.add(JobLog(job_id=job_id, message=message[:2000], level=level))


def finish(s: Session, job_id: int, worker: str, result: dict | None) -> bool:
    r = s.execute(update(Job).where(Job.id == job_id, Job.worker == worker, Job.status == "running").values(
        status="succeeded", result=result or {}, progress=100, finished_at=utcnow(), lease_until=None))
    emit(s, "jobs", id=job_id, status="succeeded")
    return r.rowcount == 1


def backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(3600, 15 * 4 ** (attempts - 1)))


def fail(s: Session, j: Job, error: str, *, permanent: bool = False) -> None:
    error = error[:2000]
    j.error, j.lease_until, j.worker = error, None, ""
    if permanent or j.attempts >= j.max_attempts:
        j.status, j.finished_at = "failed", utcnow()
        k = KINDS.get(j.kind)
        raise_alert(s, "job_failed", f"Task failed: {k.title_en if k else j.kind}",
                    f"งานล้มเหลว: {k.title_th if k else j.kind}", detail=f"#{j.id}: {error}", key=j.kind)
        log(s, j.id, f"Gave up after {j.attempts} attempt(s): {error}", "error")
    else:
        delay = backoff(j.attempts)
        j.status, j.run_at = "queued", utcnow() + delay
        log(s, j.id, f"Attempt {j.attempts} failed, retrying in {int(delay.total_seconds())}s: {error}", "warning")
    emit(s, "jobs", id=j.id, status=j.status)


def recover(s: Session, *, startup: bool = False) -> int:
    """Returns jobs whose worker died to the queue. At startup every 'running' job is an orphan:
    a file lock guarantees one backend process per data directory."""
    q = select(Job).where(Job.status == "running")
    if not startup:
        q = q.where(Job.lease_until < utcnow())
    n = 0
    for j in s.scalars(q).all():
        n += 1
        k = KINDS.get(j.kind)
        if j.cancel_requested:
            j.status, j.finished_at, j.lease_until = "cancelled", utcnow(), None
        elif k is None or not k.safe_to_repeat:
            fail(s, j, "Interrupted while acting on an outside service; check the result by hand", permanent=True)
        else:
            log(s, j.id, "Worker stopped unexpectedly; resuming from the last checkpoint", "warning")
            if j.attempts >= j.max_attempts:
                fail(s, j, "Worker stopped repeatedly while running this task", permanent=True)
            else:
                j.status, j.run_at, j.worker, j.lease_until = "queued", utcnow(), "", None
                emit(s, "jobs", id=j.id, status="queued")
    return n


def cancel(s: Session, job_id: int) -> Job | None:
    j = s.get(Job, job_id)
    if j and j.status == "queued":
        j.status, j.finished_at = "cancelled", utcnow()
    elif j and j.status == "running":
        j.cancel_requested = True
    emit(s, "jobs", id=job_id, status="cancelled")
    return j


def retry(s: Session, job_id: int) -> Job | None:
    j = s.get(Job, job_id)
    if j and j.status in ("failed", "cancelled"):
        return enqueue(s, j.kind, j.payload, dedupe=(j.dedupe_key or "").removeprefix("demo:") or None,
                       priority=j.priority, demo=j.is_demo)
    return None
