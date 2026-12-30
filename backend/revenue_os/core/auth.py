"""Single-owner authentication for the local API."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import AuthSession
from . import settings
from .db import utcnow

LIFETIME = timedelta(days=14)
_N, _R, _P = 2**15, 8, 1


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=128 * 1024 * 1024)


def set_password(s: Session, password: str) -> None:
    if len(password) < 10:
        raise ValueError("password must be at least 10 characters")
    salt = secrets.token_bytes(16)
    settings.put(s, "owner_password",
                 {"salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(_scrypt(password, salt)).decode()})
    s.execute(delete(AuthSession))


def is_configured(s: Session) -> bool:
    return settings.get(s, "owner_password") is not None


def check_password(s: Session, password: str) -> bool:
    rec = settings.get(s, "owner_password")
    if not rec:
        return False
    return hmac.compare_digest(_scrypt(password, base64.b64decode(rec["salt"])), base64.b64decode(rec["hash"]))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(s: Session) -> str:
    s.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    token = secrets.token_urlsafe(32)
    s.add(AuthSession(token_hash=_hash(token), expires_at=utcnow() + LIFETIME))
    return token


def valid_session(s: Session, token: str | None) -> bool:
    if not token:
        return False
    row = s.scalar(select(AuthSession).where(AuthSession.token_hash == _hash(token)))
    return row is not None and row.expires_at > utcnow()


def end_session(s: Session, token: str) -> None:
    s.execute(delete(AuthSession).where(AuthSession.token_hash == _hash(token)))


class LoginThrottle:
    """Five failures, then an exponentially growing wait. In memory: a restart is a local action."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.fails = 0
        self.until = 0.0

    def wait_seconds(self) -> int:
        with self.lock:
            return max(0, int(self.until - time.monotonic() + 0.999))

    def failed(self) -> None:
        with self.lock:
            self.fails += 1
            if self.fails >= 5:
                self.until = time.monotonic() + min(900, 2 ** (self.fails - 4) * 5)

    def ok(self) -> None:
        with self.lock:
            self.fails, self.until = 0, 0.0
