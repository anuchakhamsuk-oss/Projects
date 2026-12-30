"""Account registry, identity checks and health."""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..connectors.base import NotSupported, connector_for
from ..core import audit
from ..core.alerts import raise_alert, resolve
from ..core.db import utcnow
from ..core.queue import PermanentError, job
from ..core.safety import clean_text
from ..core.workflows import trigger
from ..models import Account, AccountMetric, Publication

PLATFORMS = {
    "youtube": {"name": "YouTube", "id_label": "Channel ID", "id_re": r"UC[\w-]{22}", "api": True},
    "facebook": {"name": "Facebook Page", "id_label": "Page ID", "id_re": r"\d{5,20}", "api": True},
    "instagram": {"name": "Instagram", "id_label": "Professional account ID", "id_re": r"\d{5,20}", "api": True},
    "pinterest": {"name": "Pinterest", "id_label": "Account ID or username", "id_re": r"[\w.-]{3,64}", "api": True},
    "tiktok": {"name": "TikTok", "id_label": "Username or open_id", "id_re": r"[\w.@-]{2,64}", "api": False},
    "linkedin": {"name": "LinkedIn", "id_label": "Organization or member ID", "id_re": r"[\w:.-]{2,80}", "api": False},
    "shopee": {"name": "Shopee", "id_label": "Shop ID", "id_re": r"\d{3,15}", "api": False},
}

DEFAULT_STRATEGY = {"topics": [], "formats": ["problem-solution"], "posting_hours": [19], "weekly_target": 3,
                    "audience": "", "topic_weights": {}, "format_weights": {}}


def ref(a: Account) -> str:
    return f"{a.platform}:{a.platform_account_id}"


def register(s: Session, data: dict, actor: str = "owner") -> tuple[Account, bool]:
    """Creates or updates by (platform, platform account id). Many accounts may share one e-mail."""
    platform = str(data.get("platform", "")).strip().lower()
    pid = str(data.get("platform_account_id", "")).strip()
    if platform not in PLATFORMS:
        raise ValueError(f"unknown platform '{platform}'")
    if not re.fullmatch(PLATFORMS[platform]["id_re"], pid):
        raise ValueError(f"'{pid}' is not a valid {PLATFORMS[platform]['name']} {PLATFORMS[platform]['id_label']}")
    name = clean_text(data.get("name"), 120)
    if not name:
        raise ValueError("name is required")
    row = s.scalar(select(Account).where(Account.platform == platform, Account.platform_account_id == pid))
    created = row is None
    if created:
        row = Account(platform=platform, platform_account_id=pid, name=name, strategy=dict(DEFAULT_STRATEGY))
        s.add(row)
    row.name = name
    for f in ("handle", "owner_email", "niche", "language", "notes"):
        if data.get(f):
            setattr(row, f, clean_text(data[f], 300))
    s.flush()
    audit.record(s, actor, "account.created" if created else "account.updated", ref(row), name=name)
    return row, created


def update(s: Session, a: Account, data: dict) -> Account:
    for f in ("name", "handle", "owner_email", "niche", "language", "notes", "status", "can_read", "allocation"):
        if data.get(f) is not None:
            setattr(a, f, data[f])
    if data.get("strategy") is not None:
        st = {**DEFAULT_STRATEGY, **(a.strategy or {}), **data["strategy"]}
        st["posting_hours"] = sorted({int(h) for h in st["posting_hours"] if 0 <= int(h) <= 23}) or [19]
        a.strategy = st
    # Publishing rights are explicit owner decisions and are audited individually.
    for f in ("can_publish", "auto_publish"):
        if data.get(f) is not None and data[f] != getattr(a, f):
            if f == "auto_publish" and data[f] and a.mode != "api":
                raise ValueError("automatic publishing needs a connected account")
            setattr(a, f, data[f])
            audit.record(s, "owner", f"account.{f}", ref(a), value=data[f])
    audit.record(s, "owner", "account.updated", ref(a), fields=sorted(k for k, v in data.items() if v is not None))
    return a


def token_key(a: Account) -> str:
    return f"oauth:{'demo:' if a.is_demo else ''}{a.platform}:{a.platform_account_id}"


def assess(s: Session, a: Account) -> tuple[str, dict]:
    """Health from evidence we hold; the live identity check is added by the job below."""
    issues = []
    last_pub = s.scalar(select(func.max(Publication.published_at)).where(Publication.account_id == a.id))
    last_metric = s.scalar(select(func.max(AccountMetric.day)).where(AccountMetric.account_id == a.id))
    fails = s.scalar(select(func.count(Publication.id)).where(
        Publication.account_id == a.id, Publication.status.in_(("failed", "needs_check")),
        Publication.created_at > utcnow() - timedelta(days=14)))
    if last_metric is None:
        issues.append("no_metrics")
    elif (utcnow().date() - last_metric).days > 14:
        issues.append("stale_metrics")
    if last_pub is None:
        issues.append("never_published")
    elif utcnow() - last_pub > timedelta(days=21):
        issues.append("inactive")
    if fails:
        issues.append("recent_failures")
    state = "attention" if set(issues) & {"stale_metrics", "inactive", "recent_failures"} else \
        "unknown" if last_metric is None and last_pub is None else "healthy"
    return state, {"issues": issues, "last_published": last_pub.isoformat() if last_pub else None,
                   "last_metric_day": last_metric.isoformat() if last_metric else None, "recent_failures": fails}


@job("accounts.health", "Check account health", "ตรวจสุขภาพบัญชี")
def health_job(ctx):
    with ctx.session(readonly=True) as s:
        q = select(Account).where(Account.status == "active")
        if ctx.payload.get("account_id"):
            q = q.where(Account.id == ctx.payload["account_id"])
        rows = s.scalars(q).all()
    out = {}
    for i, a in enumerate(rows):
        ctx.progress(int(100 * i / max(1, len(rows))), a.name)
        live = None
        if a.mode == "api" and not ctx.demo:
            try:
                live = connector_for(a.platform).identity(ctx.secrets, a, token_key(a))
            except NotSupported:
                pass
            except Exception as e:  # noqa: BLE001 - recorded as the health result
                live = {"error": f"{type(e).__name__}: {e}"[:300]}
        with ctx.session() as s:
            row = s.get(Account, a.id)
            state, detail = assess(s, row)
            if live is not None:
                if live.get("error"):
                    state, detail["connection"] = "broken", live["error"]
                    raise_alert(s, "account_broken", f"{row.name}: connection problem", f"{row.name}: การเชื่อมต่อมีปัญหา",
                                detail=live["error"], key=ref(row))
                elif live["id"] != row.platform_account_id:
                    state, detail["connection"] = "broken", "the connected login belongs to a different account"
                    row.can_publish = row.auto_publish = False
                    audit.record(s, "system", "account.identity_mismatch", ref(row), found=live["id"])
                    raise_alert(s, "account_broken", f"{row.name}: wrong account connected",
                                f"{row.name}: เชื่อมต่อผิดบัญชี", severity="critical", key=ref(row))
                else:
                    detail["connection"], row.verified_at = "ok", utcnow()
                    resolve(s, "account_broken", ref(row))
            row.health, row.health_detail, row.health_checked_at = state, detail, utcnow()
            out[ref(row)] = state
    return {"accounts": out}


@job("accounts.sync_metrics", "Fetch account metrics", "ดึงสถิติบัญชี")
def sync_metrics_job(ctx):
    if ctx.demo:
        raise PermanentError("demo accounts are never sent to outside services")
    with ctx.session(readonly=True) as s:
        rows = s.scalars(select(Account).where(Account.status == "active", Account.mode == "api",
                                               Account.can_read.is_(True))).all()
    done, errors = 0, {}
    for a in rows:
        ctx.check()
        try:
            m = connector_for(a.platform).account_metrics(ctx.secrets, a, token_key(a))
        except NotSupported:
            continue
        except Exception as e:  # noqa: BLE001 - one account must not block the others
            errors[ref(a)] = f"{type(e).__name__}: {e}"[:200]
            continue
        with ctx.session() as s:
            save_metric(s, a.id, utcnow().astimezone(ctx.rt.tz).date(), m, "api")
        done += 1
    if done:
        with ctx.session() as s:
            trigger(s, "metrics.imported")
    if errors and not done:
        raise RuntimeError(f"all accounts failed: {errors}")
    return {"updated": done, "errors": errors}


METRIC_FIELDS = ("followers", "views", "engagements", "impressions", "ctr_pct", "avg_view_pct", "watch_minutes")


def save_metric(s: Session, account_id: int, day, values: dict, source: str) -> AccountMetric:
    row = s.scalar(select(AccountMetric).where(AccountMetric.account_id == account_id, AccountMetric.day == day))
    if row is None:
        row = AccountMetric(account_id=account_id, day=day)
        s.add(row)
    for f in METRIC_FIELDS:
        if values.get(f) is not None:
            setattr(row, f, values[f])
    row.source = source
    s.flush()
    return row
