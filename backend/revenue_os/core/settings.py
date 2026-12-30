"""Typed access to the settings table, with defaults in one place."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import Setting

DEFAULTS: dict = {
    "owner_password": None,  # scrypt hash record
    "emergency_stop": False,
    "queue_paused": False,
    "spend_limit_month": 0,  # satang, all categories together; paid APIs are 0 THB by default
    "revenue_targets": [1_000_000, 3_000_000, 10_000_000, 30_000_000],  # satang per month
    "hourly_cost": 0,  # satang; what one hour of the owner's time is worth, for opportunity cost
    "backup_keep": 14,
    "tmp_keep_days": 3,
    "log_keep_days": 30,
    "brand_name": "",
    "seller_details": "",
    "oauth_clients": {},  # platform -> client_id; client secrets live in the secret store
    "external_commands": {},  # name -> argv template for existing video tools (owner edits only)
    "assistants": {},  # name -> level and date; tokens live in the secret store
    "radar_keywords": ["ai", "automation", "ระบบอัตโนมัติ", "ธุรกิจ", "ออนไลน์", "shopee", "tiktok", "ร้านอาหาร"],
    "engine_autonomy": True,  # False: every decision-engine change waits for approval
}


def get(s: Session, key: str):
    if key not in DEFAULTS:
        raise KeyError(key)
    row = s.get(Setting, key)
    return DEFAULTS[key] if row is None else row.value


def put(s: Session, key: str, value) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    row = s.get(Setting, key)
    if row is None:
        s.add(Setting(key=key, value=value))
    else:
        row.value = value
    s.flush()
