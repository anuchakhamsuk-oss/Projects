"""Approval queue. The payload is frozen and hashed when requested; exactly that payload is executed."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Approval
from . import audit
from .db import utcnow
from .events import emit

EXECUTORS: dict[str, tuple[Callable, Callable | None]] = {}


def executor(kind: str, on_reject: Callable | None = None):
    def deco(fn):
        EXECUTORS[kind] = (fn, on_reject)
        return fn

    return deco


def _hash(kind: str, payload: dict) -> str:
    return hashlib.sha256(json.dumps([kind, payload], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def request(s: Session, kind: str, en: str, th: str, payload: dict, *, by: str = "system", risk: str = "medium",
            days: int = 14) -> Approval:
    if kind not in EXECUTORS:
        raise KeyError(kind)
    h = _hash(kind, payload)
    row = s.scalar(select(Approval).where(Approval.payload_hash == h, Approval.status == "pending"))
    if row:
        return row
    row = Approval(kind=kind, title={"en": en, "th": th}, payload=payload, payload_hash=h, risk=risk,
                   requested_by=by, expires_at=utcnow() + timedelta(days=days))
    s.add(row)
    s.flush()
    audit.record(s, by, "approval.requested", f"approval:{row.id}", kind=kind, title=en)
    emit(s, "approvals")
    return row


def decide(s: Session, approval_id: int, approve: bool, note: str = "") -> Approval:
    row = s.get(Approval, approval_id)
    if row is None:
        raise LookupError("approval not found")
    if row.status != "pending":
        raise ValueError(f"already {row.status}")
    if row.expires_at and row.expires_at < utcnow():
        raise ValueError("this request has expired")
    if row.payload_hash != _hash(row.kind, row.payload):
        raise ValueError("the request was modified after it was made")
    run, reject = EXECUTORS[row.kind]
    row.decided_at, row.note = utcnow(), note[:500]
    if approve:
        run(s, row.payload)
        row.status = "approved"
    else:
        if reject:
            reject(s, row.payload)
        row.status = "rejected"
    audit.record(s, "owner", f"approval.{row.status}", f"approval:{row.id}", kind=row.kind, note=note)
    emit(s, "approvals")
    return row


def expire(s: Session) -> int:
    rows = s.scalars(select(Approval).where(Approval.status == "pending", Approval.expires_at < utcnow())).all()
    for r in rows:
        reject = EXECUTORS.get(r.kind, (None, None))[1]
        if reject:
            reject(s, r.payload)
        r.status, r.decided_at = "expired", utcnow()
    return len(rows)
