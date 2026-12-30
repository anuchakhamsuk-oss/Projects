"""OAuth 2.0 connection manager. The owner supplies their own app credentials for each platform.

A grant is stored only after the platform confirms it belongs to the exact account that was being connected.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets as rnd
import threading
import time
from urllib.parse import urlencode

from ..config import config
from ..connectors import base
from ..connectors.base import Rejected, connector_for, ok
from ..core import audit, settings
from ..core.db import utcnow
from ..core.workflows import trigger
from ..models import Account
from .accounts import ref, token_key

PROVIDERS = {
    "youtube": {
        "auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
        "scopes": "https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.upload",
        "extra": {"access_type": "offline", "prompt": "consent select_account"}, "pkce": True},
    "facebook": {
        "auth": "https://www.facebook.com/v23.0/dialog/oauth",
        "token": "https://graph.facebook.com/v23.0/oauth/access_token",
        "scopes": "pages_show_list,pages_read_engagement,pages_manage_posts,read_insights", "extra": {}, "pkce": False},
    "instagram": {
        "auth": "https://www.facebook.com/v23.0/dialog/oauth",
        "token": "https://graph.facebook.com/v23.0/oauth/access_token",
        "scopes": "pages_show_list,instagram_basic,instagram_manage_insights", "extra": {}, "pkce": False},
    "pinterest": {
        "auth": "https://www.pinterest.com/oauth/", "token": "https://api.pinterest.com/v5/oauth/token",
        "scopes": "user_accounts:read,boards:read,pins:read,pins:write", "extra": {}, "pkce": False, "basic": True},
}

_pending: dict[str, dict] = {}
_lock = threading.Lock()


def redirect_uri() -> str:
    return f"http://127.0.0.1:{config.port}/api/oauth/callback"


def set_client(s, store, platform: str, client_id: str, client_secret: str) -> None:
    if platform not in PROVIDERS:
        raise ValueError("this platform uses the assisted workflow")
    settings.put(s, "oauth_clients", {**settings.get(s, "oauth_clients"), platform: client_id.strip()})
    store.set(f"client:{platform}", json.dumps({"id": client_id.strip(), "secret": client_secret.strip()}))
    audit.record(s, "owner", "oauth.client_set", platform)


def _client(store, platform: str) -> dict:
    raw = store.get(f"client:{platform}")
    if not raw:
        raise ValueError(f"add your {platform} app credentials in Settings first")
    return json.loads(raw)


def begin(store, a: Account) -> str:
    if a.is_demo:
        raise ValueError("demo accounts cannot be connected")
    if a.platform not in PROVIDERS:
        raise ValueError("this platform uses the assisted workflow")
    p, client = PROVIDERS[a.platform], _client(store, a.platform)
    state, verifier = rnd.token_urlsafe(32), rnd.token_urlsafe(48)
    with _lock:
        for k in [k for k, v in _pending.items() if v["at"] < time.time() - 600]:
            del _pending[k]
        _pending[state] = {"account_id": a.id, "platform": a.platform, "verifier": verifier, "at": time.time()}
    q = {"client_id": client["id"], "redirect_uri": redirect_uri(), "response_type": "code", "scope": p["scopes"],
         "state": state, **p["extra"]}
    if p["pkce"]:
        q["code_challenge"] = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        q["code_challenge_method"] = "S256"
    return f"{p['auth']}?{urlencode(q)}"


def _token_request(store, platform: str, data: dict) -> dict:
    p, client, kw = PROVIDERS[platform], _client(store, platform), {}
    if p.get("basic"):
        kw["auth"] = (client["id"], client["secret"])
    else:
        data = {**data, "client_id": client["id"], "client_secret": client["secret"]}
    with base.http() as c:
        return ok(c.post(p["token"], data=data, **kw))


def refresh(store, platform: str, key: str, tok: dict) -> dict:
    if not tok.get("refresh_token"):
        raise Rejected("the connection has expired; connect this account again")
    new = _token_request(store, platform, {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
    merged = {**tok, **new}
    base.store_token(store, key, merged)
    return merged


def _select_page(a: Account, tok: dict) -> dict:
    """A Facebook user grant covers many pages: keep only the token of the one page being connected."""
    url: str | None = "https://graph.facebook.com/v23.0/me/accounts"
    params: dict | None = {"fields": "id,name,access_token,instagram_business_account{id}", "limit": "100"}
    with base.http() as c:
        while url:
            d = ok(c.get(url, params=params, headers={"Authorization": f"Bearer {tok['access_token']}"}))
            for page in d.get("data", []):
                match = page["id"] if a.platform == "facebook" else page.get("instagram_business_account", {}).get("id")
                if match == a.platform_account_id:
                    return {"access_token": page["access_token"]}
            url, params = d.get("paging", {}).get("next"), None
    raise Rejected("this login does not manage the account you are connecting")


def complete(db, store, state: str, code: str) -> str:
    with _lock:
        p = _pending.pop(state, None)
    if not p or p["at"] < time.time() - 600:
        raise ValueError("this sign-in link has expired; start again")
    with db.session(readonly=True) as s:
        a = s.get(Account, p["account_id"])
    if a is None:
        raise ValueError("the account no longer exists")
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri()}
    if PROVIDERS[a.platform]["pkce"]:
        data["code_verifier"] = p["verifier"]
    tok = _token_request(store, a.platform, data)
    if a.platform in ("facebook", "instagram"):
        long = _token_request(store, a.platform, {"grant_type": "fb_exchange_token",
                                                  "fb_exchange_token": tok["access_token"]})
        tok = _select_page(a, long)
    key, trial = token_key(a), f"pending:{state}"
    base.store_token(store, trial, tok)
    try:
        who = connector_for(a.platform).identity(store, a, trial)
        if who["id"] != a.platform_account_id:
            raise Rejected(f"you signed in to '{who['name']}', which is not '{a.name}'. Nothing was connected")
        store.set(key, store.get(trial))
    finally:
        store.delete(trial)
    with db.session() as s:
        row = s.get(Account, a.id)
        row.mode, row.verified_at, row.health = "api", utcnow(), "healthy"
        audit.record(s, "owner", "account.connected", ref(row))
        trigger(s, "account.connected", account_id=row.id)
    return a.name


def disconnect(s, store, a: Account) -> None:
    store.delete(token_key(a))
    a.mode, a.auto_publish, a.verified_at = "assisted", False, None
    audit.record(s, "owner", "account.disconnected", ref(a))
