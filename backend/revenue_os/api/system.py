"""Authentication, jobs, schedules, approvals, alerts, settings, backups and health."""

from __future__ import annotations

import shutil
import sys
from datetime import timedelta
from typing import Literal

import psutil
from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import __version__
from ..business import demo, oauth, writer
from ..business.media import capabilities
from ..core import approvals, audit, auth, budget, maintenance, queue, settings
from ..core.db import to_dict, utcnow
from ..core.events import emit
from ..models import Alert, Approval, AuditLog, Job, JobLog, ResourceSample, Schedule
from .deps import COOKIE, DB, found, real_only

public = APIRouter(prefix="/api")
router = APIRouter(prefix="/api")


@public.get("/health")
def health():
    return {"app": "revenue-os", "ok": True, "version": __version__}


class Password(BaseModel):
    password: str = Field(max_length=200)


def _login(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=int(auth.LIFETIME.total_seconds()), httponly=True, samesite="strict", path="/")


@public.get("/auth/state")
def auth_state(request: Request, s: DB):
    return {"configured": auth.is_configured(s), "signed_in": auth.valid_session(s, request.cookies.get(COOKIE))}


@public.post("/auth/setup")
def auth_setup(body: Password, response: Response, s: DB):
    if auth.is_configured(s):
        raise HTTPException(409, "a password is already set")
    auth.set_password(s, body.password)
    audit.record(s, "owner", "auth.setup")
    _login(response, auth.create_session(s))
    return {"ok": True}


@public.post("/auth/login")
def auth_login(body: Password, request: Request, response: Response):
    throttle: auth.LoginThrottle = request.app.state.throttle
    if wait := throttle.wait_seconds():
        raise HTTPException(429, f"too many attempts; wait {wait} seconds")
    with request.app.state.db.session() as s:
        good = auth.check_password(s, body.password)
        audit.record(s, "owner" if good else "unknown", "auth.login" if good else "auth.failed")
        if good:
            _login(response, auth.create_session(s))
    if not good:
        throttle.failed()
        raise HTTPException(401, "wrong password")
    throttle.ok()
    return {"ok": True}


@router.post("/auth/logout")
def auth_logout(request: Request, response: Response, s: DB):
    auth.end_session(s, request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


class ChangePassword(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


@router.post("/auth/password")
def auth_change(body: ChangePassword, response: Response, s: DB):
    if not auth.check_password(s, body.current):
        raise HTTPException(403, "the current password is wrong")
    auth.set_password(s, body.new)
    audit.record(s, "owner", "auth.password_changed")
    _login(response, auth.create_session(s))
    return {"ok": True}


# ---- jobs

def job_out(j: Job) -> dict:
    k = queue.KINDS.get(j.kind)
    return {**to_dict(j, "checkpoint", "lease_until"), "title": {"en": k.title_en, "th": k.title_th} if k else {"en": j.kind, "th": j.kind}}


@router.get("/jobs")
def jobs(s: DB, status: str = "", limit: int = 60):
    q = select(Job).order_by(Job.id.desc()).limit(min(limit, 300))
    if status:
        q = q.where(Job.status.in_(status.split(",")))
    counts = dict(s.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
    day = utcnow() - timedelta(days=1)
    recent = dict(s.execute(select(Job.status, func.count(Job.id)).where(Job.finished_at > day).group_by(Job.status)).all())
    return {"items": [job_out(j) for j in s.scalars(q)], "counts": counts, "last_24h": recent,
            "paused": settings.get(s, "queue_paused"), "stopped": settings.get(s, "emergency_stop")}


@router.get("/jobs/kinds")
def job_kinds():
    manual = {"system.backup", "system.cleanup", "system.audit_verify", "system.media_check", "accounts.health", "accounts.sync_metrics",
              "publication.sync_metrics", "content.scan_inbox", "radar.scan", "decisions.run", "experiments.evaluate", "planner.week"}
    return [{"kind": k.name, "title": {"en": k.title_en, "th": k.title_th}} for k in queue.KINDS.values() if k.name in manual]


@router.post("/jobs/run/{kind}")
def job_run(kind: str, s: DB):
    if kind not in {k["kind"] for k in job_kinds()}:
        raise HTTPException(404, "this task cannot be started by hand")
    j = queue.enqueue(s, kind, {}, dedupe=f"manual:{kind}", priority=70)
    audit.record(s, "owner", "job.started", kind, job=j.id)
    return job_out(j)


@router.get("/jobs/{job_id}")
def job_detail(job_id: int, s: DB):
    j = found(s.get(Job, job_id), "task")
    logs = s.scalars(select(JobLog).where(JobLog.job_id == j.id).order_by(JobLog.id)).all()
    return {**job_out(j), "logs": [to_dict(x) for x in logs]}


@router.post("/jobs/{job_id}/cancel")
def job_cancel(job_id: int, s: DB):
    j = found(queue.cancel(s, job_id), "task")
    audit.record(s, "owner", "job.cancelled", f"job:{job_id}")
    return job_out(j)


@router.post("/jobs/{job_id}/retry")
def job_retry(job_id: int, s: DB):
    old = found(s.get(Job, job_id), "task")
    if not queue.KINDS[old.kind].safe_to_repeat:
        raise HTTPException(409, "publishing tasks are not repeated; queue the post again from Content")
    j = queue.retry(s, job_id)
    if not j:
        raise HTTPException(409, "only a failed or cancelled task can be retried")
    audit.record(s, "owner", "job.retried", f"job:{job_id}")
    return job_out(j)


class Control(BaseModel):
    action: Literal["pause", "resume", "stop", "clear_stop"]


@router.post("/control")
def control(body: Control, request: Request, s: DB):
    key, val = {"pause": ("queue_paused", True), "resume": ("queue_paused", False),
                "stop": ("emergency_stop", True), "clear_stop": ("emergency_stop", False)}[body.action]
    settings.put(s, key, val)
    audit.record(s, "owner", f"control.{body.action}")
    emit(s, "jobs")
    if body.action == "stop":
        request.app.state.runtime.stop_active()
    return {"paused": settings.get(s, "queue_paused"), "stopped": settings.get(s, "emergency_stop")}


# ---- schedules

@router.get("/schedules")
def schedules(request: Request, s: DB):
    rt = request.app.state.runtime
    return [{**to_dict(r), "next_run_at": rt.next_run(r.key)} for r in s.scalars(select(Schedule).order_by(Schedule.id))]


class SchedulePatch(BaseModel):
    enabled: bool | None = None
    cron: str | None = Field(None, max_length=60)


@router.patch("/schedules/{key}")
def schedule_patch(key: str, body: SchedulePatch, request: Request):
    with request.app.state.db.session() as s:
        r = found(s.scalar(select(Schedule).where(Schedule.key == key)), "schedule")
        if body.cron is not None:
            try:
                CronTrigger.from_crontab(body.cron)
            except ValueError as e:
                raise HTTPException(422, "not a valid schedule (five fields, like '0 7 * * *')") from e
            r.cron = body.cron
        if body.enabled is not None:
            r.enabled = body.enabled
        audit.record(s, "owner", "schedule.updated", key, **body.model_dump(exclude_none=True))
    request.app.state.runtime.reload_schedules()
    return {"ok": True}


# ---- approvals and alerts

@router.get("/approvals")
def approval_list(s: DB, status: str = "pending"):
    q = select(Approval).order_by(Approval.id.desc()).limit(200)
    if status != "all":
        q = q.where(Approval.status == status)
    return [to_dict(a, "payload_hash") for a in s.scalars(q)]


class Decide(BaseModel):
    approve: bool
    note: str = Field("", max_length=500)


@router.post("/approvals/{approval_id}")
def approval_decide(approval_id: int, body: Decide, s: DB):
    return to_dict(approvals.decide(s, approval_id, body.approve, body.note), "payload_hash")


@router.get("/alerts")
def alert_list(s: DB):
    return [to_dict(a, "dedupe_key") for a in s.scalars(select(Alert).where(Alert.resolved_at.is_(None)).order_by(Alert.last_seen_at.desc()).limit(100))]


@router.post("/alerts/{alert_id}/resolve")
def alert_resolve(alert_id: int, s: DB):
    a = found(s.get(Alert, alert_id), "alert")
    a.resolved_at = utcnow()
    emit(s, "alerts")
    return {"ok": True}


# ---- system health, audit, backups

@router.get("/system")
def system(request: Request, s: DB):
    cfg, rt = request.app.state.config, request.app.state.runtime
    vm, disk = psutil.virtual_memory(), psutil.disk_usage(str(cfg.data_dir))
    samples = s.scalars(select(ResourceSample).where(ResourceSample.at > utcnow() - timedelta(hours=24)).order_by(ResourceSample.id)).all()
    step = max(1, len(samples) // 240)
    media = sum(f.stat().st_size for f in cfg.media_dir.rglob("*") if f.is_file())
    return {
        "version": __version__, "python": sys.version.split()[0], "platform": sys.platform, "started_at": rt.started_at.isoformat(),
        "cpu_pct": rt.load["cpu"], "ram_pct": vm.percent, "ram_total_gb": round(vm.total / 1e9, 1),
        "disk_free_gb": round(disk.free / 1e9, 1), "disk_total_gb": round(disk.total / 1e9, 1), "process_ram_mb": round(psutil.Process().memory_info().rss / 1e6),
        "limits": {"cpu_pct": cfg.cpu_limit_pct, "ram_pct": cfg.ram_limit_pct, "workers": cfg.workers, "heavy_jobs": 1}, "throttled": rt.throttled,
        "threads_alive": sum(t.is_alive() for t in rt.threads), "threads_total": len(rt.threads),
        "database_mb": round(cfg.db_path.stat().st_size / 1e6, 1), "media_mb": round(media / 1e6, 1), "data_dir": str(cfg.data_dir),
        "inbox_dir": str(cfg.inbox_dir), "outbox_dir": str(cfg.outbox_dir), "ffmpeg": capabilities(cfg.ffmpeg), "local_ai": writer.local_ai_available(),
        "secret_store": request.app.state.secrets.name, "samples": [to_dict(x, "id") for x in samples[::step]]}


@router.get("/audit")
def audit_list(s: DB, before: int | None = None, action: str = ""):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(100)
    if before:
        q = q.where(AuditLog.id < before)
    if action:
        q = q.where(AuditLog.action.startswith(action, autoescape=True))
    return [to_dict(a, "prev_hash") for a in s.scalars(q)]


@router.get("/audit/verify")
def audit_verify(s: DB):
    return audit.verify(s)


@router.get("/backups")
def backups(request: Request):
    cfg = request.app.state.config
    return {"items": maintenance.list_backups(cfg), "restore_pending": (cfg.data_dir / "restore.pending").exists()}


class Restore(BaseModel):
    name: str
    password: str = Field(max_length=200)


@router.post("/backups/restore", dependencies=[Depends(real_only)])
def backup_restore(body: Restore, request: Request, s: DB):
    cfg = request.app.state.config
    if body.name not in {b["name"] for b in maintenance.list_backups(cfg)}:
        raise HTTPException(404, "backup not found")
    if not auth.check_password(s, body.password):
        raise HTTPException(403, "wrong password")
    maintenance.stage_restore(cfg, cfg.backup_dir / body.name)
    audit.record(s, "owner", "backup.restore_staged", body.name)
    return {"ok": True, "restart_required": True}


# ---- settings

EDITABLE = {"spend_limit_month", "revenue_targets", "hourly_cost", "backup_keep", "tmp_keep_days", "log_keep_days", "brand_name", "seller_details", "radar_keywords", "engine_autonomy"}


@router.get("/settings")
def settings_get(request: Request, s: DB):
    clients = settings.get(s, "oauth_clients")
    return {**{k: settings.get(s, k) for k in sorted(EDITABLE)}, "external_commands": settings.get(s, "external_commands"), "spent_this_month": budget.spent_this_month(s),
            "secret_store": request.app.state.secrets.name, "redirect_uri": oauth.redirect_uri(),
            "oauth": [{"platform": p, "configured": p in clients, "client_id": clients.get(p, "")} for p in oauth.PROVIDERS]}


class SettingsPatch(BaseModel):
    spend_limit_month: int | None = Field(None, ge=0, le=100_000_000)
    revenue_targets: list[int] | None = Field(None, min_length=1, max_length=8)
    hourly_cost: int | None = Field(None, ge=0, le=10_000_000)
    backup_keep: int | None = Field(None, ge=3, le=200)
    tmp_keep_days: int | None = Field(None, ge=1, le=60)
    log_keep_days: int | None = Field(None, ge=7, le=365)
    brand_name: str | None = Field(None, max_length=80)
    seller_details: str | None = Field(None, max_length=500)
    radar_keywords: list[str] | None = Field(None, max_length=60)
    engine_autonomy: bool | None = None
    password: str | None = Field(None, max_length=200)


@router.patch("/settings")
def settings_patch(body: SettingsPatch, s: DB):
    data = body.model_dump(exclude_none=True, exclude={"password"})
    if data.get("spend_limit_month", 0) > settings.get(s, "spend_limit_month") and not auth.check_password(s, body.password or ""):
        raise HTTPException(403, "enter your password to raise the spending limit")
    if any(t <= 0 for t in data.get("revenue_targets", [])):
        raise HTTPException(422, "targets must be greater than zero")
    for k, v in data.items():
        settings.put(s, k, v)
    audit.record(s, "owner", "settings.updated", detail=data)
    return {"ok": True}


class Command(BaseModel):
    name: str = Field(pattern=r"^[\w -]{1,40}$")
    argv: list[str] = Field(max_length=40)
    password: str = Field(max_length=200)


@router.put("/settings/commands")
def command_put(body: Command, s: DB):
    """Registers a program Revenue OS may run, so it always asks for the password."""
    if not auth.check_password(s, body.password):
        raise HTTPException(403, "wrong password")
    cmds = dict(settings.get(s, "external_commands"))
    if body.argv:
        if not shutil.which(body.argv[0]):
            raise HTTPException(422, f"program not found: {body.argv[0]}")
        if "{output}" not in body.argv:
            raise HTTPException(422, "the command needs an {output} argument")
        cmds[body.name] = body.argv
    else:
        cmds.pop(body.name, None)
    settings.put(s, "external_commands", cmds)
    audit.record(s, "owner", "settings.command", body.name, argv=body.argv)
    return cmds


class OAuthClient(BaseModel):
    platform: str
    client_id: str = Field(min_length=3, max_length=300)
    client_secret: str = Field(min_length=3, max_length=500)


@router.put("/settings/oauth", dependencies=[Depends(real_only)])
def oauth_client(body: OAuthClient, request: Request, s: DB):
    oauth.set_client(s, request.app.state.secrets, body.platform, body.client_id, body.client_secret)
    return {"ok": True}


# ---- demo dataset

@router.post("/demo/{action}")
def demo_data(action: Literal["seed", "clear"], request: Request):
    with request.app.state.db.session(demo=True) as s:
        if action == "seed":
            return demo.seed(s)
        demo.clear(s)
    return {"ok": True}
