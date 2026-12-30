"""Tamper-evident audit log."""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog
from .db import utcnow
from .safety import redact

GENESIS = "0" * 64


def _digest(prev: str, at: str, actor: str, action: str, target: str, detail: dict) -> str:
    body = json.dumps([prev, at, actor, action, target, detail], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def record(s: Session, actor: str, action: str, target: str = "", **detail) -> None:
    """Runs inside the caller's write transaction, so the entry exists exactly when the change does."""
    if actor == "owner":  # an AI assistant working through the API signs with its own name
        actor = s.info.get("actor", actor)
    detail = redact(json.loads(json.dumps(detail, default=str)))
    s.flush()
    prev = s.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)) or GENESIS
    at = utcnow()
    s.add(AuditLog(at=at, actor=actor, action=action, target=target, detail=detail, prev_hash=prev,
                   hash=_digest(prev, at.isoformat(), actor, action, target, detail)))
    s.flush()


def verify(s: Session) -> dict:
    prev, n = GENESIS, 0
    for row in s.scalars(select(AuditLog).order_by(AuditLog.id)).yield_per(500):
        if row.prev_hash != prev or row.hash != _digest(prev, row.at.isoformat(), row.actor, row.action,
                                                        row.target, row.detail):
            return {"ok": False, "checked": n, "broken_at": row.id}
        prev, n = row.hash, n + 1
    return {"ok": True, "checked": n, "broken_at": None}
