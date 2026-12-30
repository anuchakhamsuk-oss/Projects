"""UI notifications. Emitted only after commit, so a dashboard never hears about work that rolled back.

This bus is for display. Business workflows are durable jobs enqueued in the same transaction instead.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from sqlalchemy import event
from sqlalchemy.orm import Session

_lock = threading.Lock()
_listeners: set[Callable[[dict], None]] = set()


def subscribe(fn: Callable[[dict], None]) -> Callable[[], None]:
    with _lock:
        _listeners.add(fn)

    def off() -> None:
        with _lock:
            _listeners.discard(fn)

    return off


def publish(topic: str, **data) -> None:
    with _lock:
        targets = list(_listeners)
    for fn in targets:
        fn({"topic": topic, **data})


def emit(s: Session, topic: str, **data) -> None:
    s.info.setdefault("events", []).append((topic, data))


@event.listens_for(Session, "after_commit")
def _flush(session: Session) -> None:
    for topic, data in session.info.pop("events", []):
        publish(topic, **data)


@event.listens_for(Session, "after_rollback")
def _drop(session: Session) -> None:
    session.info.pop("events", None)
