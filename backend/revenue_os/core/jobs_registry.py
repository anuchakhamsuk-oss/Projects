"""Importing this module registers every job kind and approval executor, and holds the default schedules."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..business import accounts, commerce, content, crm, publishing, radar  # noqa: F401
from ..engines import decisions, experiments, planner  # noqa: F401
from ..models import FeedSource, Schedule
from . import maintenance  # noqa: F401
from .queue import KINDS

SCHEDULES = [  # key, job, cron, catch up after downtime
    ("backup", "system.backup", "17 3 * * *", True),
    ("cleanup", "system.cleanup", "41 3 * * *", True),
    ("audit", "system.audit_verify", "52 4 * * 0", True),
    ("media", "system.media_check", "8 4 * * 1", False),
    ("health", "accounts.health", "12 */6 * * *", False),
    ("account_metrics", "accounts.sync_metrics", "23 6 * * *", True),
    ("post_metrics", "publication.sync_metrics", "38 6,18 * * *", True),
    ("inbox", "content.scan_inbox", "*/5 * * * *", False),
    ("radar", "radar.scan", "44 */4 * * *", False),
    ("decisions", "decisions.run", "19 7 * * *", True),
    ("experiments", "experiments.evaluate", "26 7 * * *", True),
    ("planner", "planner.week", "33 7 * * 0", True),
]


def install_defaults(s: Session) -> None:
    have = set(s.scalars(select(Schedule.key)))
    for key, kind, cron, catch_up in SCHEDULES:
        if key not in have:
            k = KINDS[kind]
            s.add(Schedule(key=key, title_en=k.title_en, title_th=k.title_th, job_kind=kind, payload={}, cron=cron, catch_up=catch_up))
    if not have:  # first start only, so a feed the owner removes stays removed
        for name, url in radar.DEFAULT_FEEDS:
            s.add(FeedSource(name=name, url=url))
    decisions.ensure_parameters(s)
