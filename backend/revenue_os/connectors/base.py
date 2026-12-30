"""Connector contract. A connector talks only to a platform's official API with the owner's OAuth grant."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx


class NotSupported(Exception):
    """The platform does not offer this through an API we can use; the assisted workflow applies."""


class NotConnected(Exception):
    pass


class Rejected(Exception):
    """The platform definitely refused: nothing was published."""


class Ambiguous(Exception):
    """We do not know whether the post went live. Never retried automatically."""


@dataclass
class Post:
    title: str
    caption: str
    tags: list[str]
    video: Path | None
    image: Path | None
    language: str


# Replaced in tests by a client with a mock transport.
def http() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(60, read=300))


def load_token(secrets, key: str) -> dict:
    raw = secrets.get(key)
    if not raw:
        raise NotConnected("this account is not connected")
    return json.loads(raw)


def store_token(secrets, key: str, tok: dict) -> None:
    if "expires_in" in tok:
        tok["expires_at"] = time.time() + float(tok.pop("expires_in"))
    secrets.set(key, json.dumps(tok))


def ok(r: httpx.Response) -> dict:
    """JSON body, or Rejected with the platform's message (never the request, which holds the token)."""
    if r.is_success:
        return r.json() if r.content else {}
    try:
        err = r.json().get("error", r.json())
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
    except Exception:  # noqa: BLE001 - non-JSON error body
        msg = r.text
    raise Rejected(f"HTTP {r.status_code}: {msg[:300]}")


class Connector:
    platform = ""

    def access(self, secrets, key: str) -> str:
        tok = load_token(secrets, key)
        if tok.get("expires_at", time.time() + 999) < time.time() + 60:
            from ..business.oauth import refresh

            tok = refresh(secrets, self.platform, key, tok)
        return tok["access_token"]

    def identity(self, secrets, account, key: str) -> dict:
        raise NotSupported

    def account_metrics(self, secrets, account, key: str) -> dict:
        raise NotSupported

    def publish(self, secrets, account, key: str, post: Post) -> dict:
        raise NotSupported

    def content_metrics(self, secrets, account, key: str, external_id: str) -> dict:
        raise NotSupported


REGISTRY: dict[str, Connector] = {}


def connector_for(platform: str) -> Connector:
    from . import platforms  # noqa: F401 - registers the connectors

    return REGISTRY.get(platform) or Connector()
