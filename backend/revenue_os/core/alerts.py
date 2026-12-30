from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Alert
from .db import utcnow
from .events import emit


def raise_alert(s: Session, code: str, en: str, th: str, *, severity="warning", detail="", key="") -> Alert:
    key = f"{code}:{key}"
    row = s.scalar(select(Alert).where(Alert.dedupe_key == key, Alert.resolved_at.is_(None)))
    if row:
        row.last_seen_at, row.count, row.detail, row.severity = utcnow(), row.count + 1, detail[:1000], severity
    else:
        row = Alert(code=code, severity=severity, title={"en": en, "th": th}, detail=detail[:1000], dedupe_key=key)
        s.add(row)
        s.flush()
    emit(s, "alerts")
    return row


def resolve(s: Session, code: str, key: str = "") -> None:
    row = s.scalar(select(Alert).where(Alert.dedupe_key == f"{code}:{key}", Alert.resolved_at.is_(None)))
    if row:
        row.resolved_at = utcnow()
        emit(s, "alerts")
