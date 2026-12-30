"""Ledger and analytics. Every total comes from ledger rows; nothing is estimated here."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..config import config
from ..core import audit, settings
from ..core.events import emit
from ..core.safety import clean_text
from ..models import Account, TimeEntry, Transaction

ENGINES = {
    "agency": ("AI Agency", "เอเจนซี AI"), "affiliate": ("Affiliate", "แอฟฟิลิเอต"), "youtube": ("YouTube", "YouTube"),
    "social": ("Social media", "โซเชียลมีเดีย"), "digital": ("Digital products", "สินค้าดิจิทัล"),
    "ecommerce": ("E-commerce", "อีคอมเมิร์ซ"), "radar": ("Opportunities", "โอกาสใหม่"), "general": ("General", "ทั่วไป"),
}


def today() -> date:
    return datetime.now(ZoneInfo(config.timezone)).date()


def post(s: Session, *, kind: str, amount: int, engine: str, day: date | None = None, source: str = "manual",
         external_ref: str | None = None, **kw) -> tuple[Transaction, bool]:
    """Adds a ledger row. The same (source, external_ref) is never counted twice."""
    if kind not in ("revenue", "expense"):
        raise ValueError("kind must be revenue or expense")
    if amount <= 0:
        raise ValueError("amount must be greater than zero")
    if engine not in ENGINES:
        raise ValueError(f"unknown engine '{engine}'")
    if external_ref:
        old = s.scalar(select(Transaction).where(Transaction.source == source, Transaction.external_ref == external_ref))
        if old:
            return old, False
    if "description" in kw:
        kw["description"] = clean_text(kw["description"], 300)
    t = Transaction(kind=kind, amount=amount, engine=engine, day=day or today(), source=source, external_ref=external_ref, **kw)
    s.add(t)
    s.flush()
    emit(s, "finance")
    return t, True


def void(s: Session, t: Transaction, reason: str) -> None:
    t.voided = True
    audit.record(s, "owner", "transaction.voided", f"transaction:{t.id}", amount=t.amount, kind=t.kind, reason=reason)
    emit(s, "finance")


REV = func.coalesce(func.sum(case((Transaction.kind == "revenue", Transaction.amount), else_=0)), 0)
EXP = func.coalesce(func.sum(case((Transaction.kind == "expense", Transaction.amount), else_=0)), 0)


def _window(start: date, end: date):
    return (Transaction.voided.is_(False), Transaction.day >= start, Transaction.day <= end)


def totals(s: Session, start: date, end: date) -> dict:
    r, e = s.execute(select(REV, EXP).where(*_window(start, end))).one()
    minutes = s.scalar(select(func.coalesce(func.sum(TimeEntry.minutes), 0)).where(TimeEntry.day >= start, TimeEntry.day <= end))
    time_cost = round(settings.get(s, "hourly_cost") * minutes / 60)
    return {"revenue": r, "expense": e, "profit": r - e, "margin_pct": round(100 * (r - e) / r, 1) if r else None,
            "minutes": minutes, "time_cost": time_cost, "profit_after_time": r - e - time_cost,
            "profit_per_hour": round((r - e) * 60 / minutes) if minutes else None}


def grouped(s: Session, start: date, end: date, column) -> list[dict]:
    rows = s.execute(select(column, REV, EXP).where(*_window(start, end)).group_by(column)).all()
    return sorted(({"key": k, "revenue": r, "expense": e, "profit": r - e} for k, r, e in rows), key=lambda x: -x["profit"])


def daily(s: Session, start: date, end: date) -> list[dict]:
    have = {d: (r, e) for d, r, e in s.execute(select(Transaction.day, REV, EXP).where(*_window(start, end)).group_by(Transaction.day))}
    out, d = [], start
    while d <= end:
        r, e = have.get(d, (0, 0))
        out.append({"day": d.isoformat(), "revenue": r, "expense": e, "profit": r - e})
        d += timedelta(days=1)
    return out


def monthly(s: Session, months: int = 12) -> list[dict]:
    m = func.strftime("%Y-%m", Transaction.day)
    have = {k: (r, e) for k, r, e in s.execute(select(m, REV, EXP).where(Transaction.voided.is_(False)).group_by(m))}
    y, mo = today().year, today().month
    keys = []
    for _ in range(months):
        keys.append(f"{y}-{mo:02d}")
        y, mo = (y - 1, 12) if mo == 1 else (y, mo - 1)
    return [{"month": k, "revenue": have.get(k, (0, 0))[0], "expense": have.get(k, (0, 0))[1],
             "profit": have.get(k, (0, 0))[0] - have.get(k, (0, 0))[1]} for k in reversed(keys)]


def target_progress(s: Session) -> dict:
    t = today()
    start = t.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    rev = totals(s, start, t)["revenue"]
    goals = sorted(settings.get(s, "revenue_targets"))
    target = next((g for g in goals if g > rev), goals[-1])
    days, elapsed = (nxt - start).days, t.day
    remaining = max(0, target - rev)
    return {"revenue": rev, "targets": goals, "target": target, "pct": round(100 * rev / target, 1) if target else 0,
            "days_left": days - elapsed, "needed_per_day": round(remaining / max(1, days - elapsed)),
            # A straight-line pace, labelled as such in the interface. It is not a forecast.
            "pace_month_end": round(rev / elapsed * days) if elapsed >= 5 and rev else None}


def by_account(s: Session, start: date, end: date) -> list[dict]:
    names = {a.id: a for a in s.scalars(select(Account))}
    mins: dict = defaultdict(int)
    for aid, m in s.execute(select(TimeEntry.account_id, func.sum(TimeEntry.minutes)).where(
            TimeEntry.day >= start, TimeEntry.day <= end).group_by(TimeEntry.account_id)):
        mins[aid] = m
    out = []
    for r in grouped(s, start, end, Transaction.account_id):
        a = names.get(r["key"])
        out.append({**r, "name": a.name if a else None, "platform": a.platform if a else None, "minutes": mins[r["key"]]})
    return out


def overview(s: Session, days: int = 30) -> dict:
    end = today()
    start = end - timedelta(days=days - 1)
    prev_end = start - timedelta(days=1)
    return {"days": days, "current": totals(s, start, end), "previous": totals(s, prev_end - timedelta(days=days - 1), prev_end),
            "daily": daily(s, start, end), "by_engine": grouped(s, start, end, Transaction.engine),
            "by_category": grouped(s, start, end, Transaction.category), "by_account": by_account(s, start, end),
            "monthly": monthly(s), "target": target_progress(s)}
