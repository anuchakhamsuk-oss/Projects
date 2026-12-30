"""Business events -> durable follow-up jobs, enqueued in the same transaction as the change."""

from __future__ import annotations

from sqlalchemy.orm import Session

from . import queue
from .events import emit

RULES: dict[str, list[tuple[str, str]]] = {
    # event: [(job kind, dedupe template)]
    "content.scripted": [("content.quality", "quality:{content_id}")],
    "order.paid": [("digital.prepare_delivery", "deliver:{order_id}")],
    "account.connected": [("accounts.health", "health:{account_id}")],
    "publication.published": [("workflow.after_publish", "after-publish:{publication_id}")],
    "metrics.imported": [("decisions.run", "decisions")],
}


def trigger(s: Session, event: str, **data) -> None:
    emit(s, event.split(".")[0], event=event, **data)
    for kind, dedupe in RULES.get(event, []):
        queue.enqueue(s, kind, data, dedupe=dedupe.format(**data) if data else dedupe)
