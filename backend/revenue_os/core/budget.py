"""Spending limit. Anything that would cost money must call `authorize` first; the default limit is 0 THB."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import config
from ..models import SpendRecord
from . import audit, settings


class BudgetExceeded(Exception):
    pass


def spent_this_month(s: Session) -> int:
    start = datetime.now(ZoneInfo(config.timezone)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return s.scalar(select(func.coalesce(func.sum(SpendRecord.amount), 0)).where(SpendRecord.created_at >= start))


def authorize(s: Session, category: str, amount: int, description: str) -> None:
    if amount <= 0:
        raise ValueError("amount must be positive")
    limit, spent = settings.get(s, "spend_limit_month"), spent_this_month(s)
    if spent + amount > limit:
        raise BudgetExceeded(f"{amount / 100:.2f} THB would exceed the monthly limit ({spent / 100:.2f} of "
                             f"{limit / 100:.2f} THB used)")
    s.add(SpendRecord(category=category, amount=amount, description=description))
    audit.record(s, "system", "spend.authorized", category, amount=amount, description=description)
