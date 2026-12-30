"""All persistent models. Money is integer satang (1 THB = 100 satang); times are UTC."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .core.db import Base, DemoScoped, utcnow


class Pk:
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)


class Created:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


# ---------------------------------------------------------------- system


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class AuthSession(Base, Pk, Created):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]


class AuditLog(Base, Pk):
    """Append-only and hash-chained: editing or deleting a row breaks verification of every later row."""

    __tablename__ = "audit_log"
    at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    actor: Mapped[str]
    action: Mapped[str] = mapped_column(index=True)
    target: Mapped[str] = mapped_column(default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str]
    hash: Mapped[str]


class Job(Base, Pk, Created):
    __tablename__ = "jobs"
    kind: Mapped[str] = mapped_column(index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="queued")  # queued running succeeded failed cancelled
    priority: Mapped[int] = mapped_column(default=50)  # higher runs first
    resource: Mapped[str] = mapped_column(default="light")  # light cpu gpu
    run_at: Mapped[datetime] = mapped_column(default=utcnow)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    dedupe_key: Mapped[str | None]
    checkpoint: Mapped[dict] = mapped_column(JSON, default=dict)
    progress: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(default="")
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(default="")
    worker: Mapped[str] = mapped_column(default="")
    lease_until: Mapped[datetime | None]
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    is_demo: Mapped[bool] = mapped_column(default=False)  # not DemoScoped: the queue is a system table
    __table_args__ = (
        Index("ix_jobs_claim", "status", "run_at", "priority"),
        # At most one live job per dedupe key, enforced by the database rather than by callers.
        Index("ux_jobs_dedupe_live", "dedupe_key", unique=True,
              sqlite_where=text("dedupe_key IS NOT NULL AND status IN ('queued','running')")),
    )


class JobLog(Base, Pk):
    __tablename__ = "job_logs"
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(default=utcnow)
    level: Mapped[str] = mapped_column(default="info")
    message: Mapped[str]


class Schedule(Base, Pk):
    __tablename__ = "schedules"
    key: Mapped[str] = mapped_column(unique=True)
    title_en: Mapped[str]
    title_th: Mapped[str]
    job_kind: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    cron: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    catch_up: Mapped[bool] = mapped_column(default=False)
    last_fired_at: Mapped[datetime | None]


class Approval(Base, Pk, Created, DemoScoped):
    __tablename__ = "approvals"
    kind: Mapped[str]
    title: Mapped[dict] = mapped_column(JSON)
    payload: Mapped[dict] = mapped_column(JSON)
    payload_hash: Mapped[str]
    risk: Mapped[str] = mapped_column(default="medium")
    status: Mapped[str] = mapped_column(default="pending", index=True)  # pending approved rejected expired failed
    requested_by: Mapped[str]
    expires_at: Mapped[datetime | None]
    decided_at: Mapped[datetime | None]
    note: Mapped[str] = mapped_column(default="")


class SpendRecord(Base, Pk, Created):
    __tablename__ = "spend_records"
    category: Mapped[str] = mapped_column(index=True)
    amount: Mapped[int]
    description: Mapped[str]


class Alert(Base, Pk, Created):
    __tablename__ = "alerts"
    code: Mapped[str] = mapped_column(index=True)
    severity: Mapped[str] = mapped_column(default="warning")  # info warning critical
    title: Mapped[dict] = mapped_column(JSON)
    detail: Mapped[str] = mapped_column(default="")
    dedupe_key: Mapped[str] = mapped_column(index=True)
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    count: Mapped[int] = mapped_column(default=1)
    resolved_at: Mapped[datetime | None]


class ResourceSample(Base, Pk):
    __tablename__ = "resource_samples"
    at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    cpu_pct: Mapped[float]
    ram_pct: Mapped[float]
    disk_free_gb: Mapped[float]
    proc_ram_mb: Mapped[float]
    jobs_running: Mapped[int]


# ---------------------------------------------------------------- accounts


class Account(Base, Pk, Created, DemoScoped):
    __tablename__ = "accounts"
    platform: Mapped[str] = mapped_column(index=True)
    platform_account_id: Mapped[str]  # channel / page / shop id: the identity. Never the e-mail.
    name: Mapped[str]
    handle: Mapped[str] = mapped_column(default="")
    owner_email: Mapped[str] = mapped_column(default="")
    niche: Mapped[str] = mapped_column(default="")
    language: Mapped[str] = mapped_column(default="th")
    status: Mapped[str] = mapped_column(default="active")  # active paused archived
    mode: Mapped[str] = mapped_column(default="assisted")  # assisted | api
    can_read: Mapped[bool] = mapped_column(default=True)
    can_publish: Mapped[bool] = mapped_column(default=False)
    auto_publish: Mapped[bool] = mapped_column(default=False)  # False: every publication needs approval
    verified_at: Mapped[datetime | None]
    health: Mapped[str] = mapped_column(default="unknown")  # unknown healthy attention broken
    health_detail: Mapped[dict] = mapped_column(JSON, default=dict)
    health_checked_at: Mapped[datetime | None]
    strategy: Mapped[dict] = mapped_column(JSON, default=dict)
    allocation: Mapped[float] = mapped_column(default=1.0)
    notes: Mapped[str] = mapped_column(default="")
    __table_args__ = (UniqueConstraint("platform", "platform_account_id", "is_demo"),)


class AccountMetric(Base, Pk, DemoScoped):
    __tablename__ = "account_metrics"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    day: Mapped[date]
    followers: Mapped[int | None]
    views: Mapped[int | None]
    engagements: Mapped[int | None]
    impressions: Mapped[int | None]
    ctr_pct: Mapped[float | None]
    avg_view_pct: Mapped[float | None]
    watch_minutes: Mapped[int | None]
    source: Mapped[str] = mapped_column(default="manual")
    __table_args__ = (UniqueConstraint("account_id", "day"),)


# ---------------------------------------------------------------- content


class ContentItem(Base, Pk, Created, DemoScoped):
    __tablename__ = "content_items"
    title: Mapped[str]
    topic: Mapped[str] = mapped_column(index=True)
    format: Mapped[str] = mapped_column(default="problem-solution")
    engine: Mapped[str] = mapped_column(default="youtube")
    language: Mapped[str] = mapped_column(default="th")
    aspect: Mapped[str] = mapped_column(default="9:16")
    target_seconds: Mapped[int] = mapped_column(default=45)
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    script: Mapped[list] = mapped_column(JSON, default=list)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="idea", index=True)  # idea scripted rendering ready archived
    quality: Mapped[dict] = mapped_column(JSON, default=dict)
    affiliate_product_id: Mapped[int | None] = mapped_column(ForeignKey("affiliate_products.id"))
    source_content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id"))
    video_asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    thumb_asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    voice_asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    minutes_spent: Mapped[int] = mapped_column(default=0)


class Asset(Base, Pk, Created, DemoScoped):
    __tablename__ = "assets"
    kind: Mapped[str]  # video image audio file
    path: Mapped[str]  # relative to the media directory
    filename: Mapped[str]
    sha256: Mapped[str] = mapped_column(index=True)
    bytes: Mapped[int]
    seconds: Mapped[float | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    origin: Mapped[str]  # rendered imported uploaded
    rights_confirmed: Mapped[bool] = mapped_column(default=False)
    rights_note: Mapped[str] = mapped_column(default="")


class Publication(Base, Pk, Created, DemoScoped):
    __tablename__ = "publications"
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    # Snapshot of the destination at queue time. Publishing stops if the account no longer matches it.
    expected_account_ref: Mapped[str]
    title: Mapped[str] = mapped_column(default="")
    caption: Mapped[str] = mapped_column(default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    scheduled_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(default="awaiting_approval", index=True)
    # awaiting_approval scheduled publishing assisted_ready published failed needs_check cancelled
    mode: Mapped[str]
    external_id: Mapped[str] = mapped_column(default="")
    url: Mapped[str] = mapped_column(default="")
    error: Mapped[str] = mapped_column(default="")
    package_path: Mapped[str] = mapped_column(default="")
    published_at: Mapped[datetime | None]
    __table_args__ = (
        Index("ux_publication_once", "content_id", "account_id", unique=True,
              sqlite_where=text("status NOT IN ('failed','cancelled')")),
    )


class ContentMetric(Base, Pk, DemoScoped):
    """Cumulative counters for one publication as of a day."""

    __tablename__ = "content_metrics"
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.id", ondelete="CASCADE"), index=True)
    day: Mapped[date]
    views: Mapped[int] = mapped_column(default=0)
    likes: Mapped[int] = mapped_column(default=0)
    comments: Mapped[int] = mapped_column(default=0)
    shares: Mapped[int] = mapped_column(default=0)
    clicks: Mapped[int] = mapped_column(default=0)
    impressions: Mapped[int | None]
    ctr_pct: Mapped[float | None]
    avg_view_pct: Mapped[float | None]
    source: Mapped[str] = mapped_column(default="manual")
    __table_args__ = (UniqueConstraint("publication_id", "day"),)


# ---------------------------------------------------------------- finance


class Transaction(Base, Pk, Created, DemoScoped):
    __tablename__ = "transactions"
    day: Mapped[date] = mapped_column(index=True)
    kind: Mapped[str]  # revenue expense
    amount: Mapped[int]  # satang, always positive
    engine: Mapped[str] = mapped_column(index=True)
    category: Mapped[str] = mapped_column(default="other")
    description: Mapped[str] = mapped_column(default="")
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id"))
    source: Mapped[str] = mapped_column(default="manual")
    external_ref: Mapped[str | None]
    original_currency: Mapped[str] = mapped_column(default="THB")
    original_amount: Mapped[int | None]
    voided: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (UniqueConstraint("source", "external_ref", "is_demo"),)


class TimeEntry(Base, Pk, Created, DemoScoped):
    __tablename__ = "time_entries"
    day: Mapped[date] = mapped_column(index=True)
    minutes: Mapped[int]
    engine: Mapped[str]
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    note: Mapped[str] = mapped_column(default="")


# ---------------------------------------------------------------- CRM


class Lead(Base, Pk, Created, DemoScoped):
    __tablename__ = "leads"
    business: Mapped[str]
    contact_name: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(default="")
    website: Mapped[str] = mapped_column(default="")
    social: Mapped[str] = mapped_column(default="")
    category: Mapped[str] = mapped_column(default="")
    area: Mapped[str] = mapped_column(default="")
    need: Mapped[str] = mapped_column(default="")
    budget: Mapped[int | None]
    source: Mapped[str] = mapped_column(default="manual")
    source_ref: Mapped[str | None]
    stage: Mapped[str] = mapped_column(default="new", index=True)  # new qualified contacted proposal won lost
    score: Mapped[int] = mapped_column(default=0)
    score_reasons: Mapped[list] = mapped_column(JSON, default=list)
    value: Mapped[int] = mapped_column(default=0)
    do_not_contact: Mapped[bool] = mapped_column(default=False)
    next_action: Mapped[str] = mapped_column(default="")
    next_action_at: Mapped[date | None]
    stage_changed_at: Mapped[datetime] = mapped_column(default=utcnow)
    notes: Mapped[str] = mapped_column(default="")
    __table_args__ = (UniqueConstraint("source", "source_ref", "is_demo"),)


class LeadActivity(Base, Pk, Created, DemoScoped):
    __tablename__ = "lead_activities"
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]  # note call message meeting stage research
    body: Mapped[str]


class Service(Base, Pk, DemoScoped):
    __tablename__ = "services"
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    price: Mapped[int]
    delivery_days: Mapped[int] = mapped_column(default=14)
    deliverables: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(default=True)


class Proposal(Base, Pk, Created, DemoScoped):
    __tablename__ = "proposals"
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    title: Mapped[str]
    language: Mapped[str] = mapped_column(default="th")
    lines: Mapped[list] = mapped_column(JSON)
    total: Mapped[int]
    body: Mapped[str]
    status: Mapped[str] = mapped_column(default="draft")  # draft sent accepted declined
    valid_until: Mapped[date]


class Project(Base, Pk, Created, DemoScoped):
    __tablename__ = "projects"
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("proposals.id"))
    name: Mapped[str]
    value: Mapped[int]
    due: Mapped[date | None]
    status: Mapped[str] = mapped_column(default="active")  # active delivered cancelled
    tasks: Mapped[list] = mapped_column(JSON, default=list)  # [{title, done}]


# ---------------------------------------------------------------- affiliate


class AffiliateProduct(Base, Pk, Created, DemoScoped):
    __tablename__ = "affiliate_products"
    name: Mapped[str]
    network: Mapped[str] = mapped_column(default="shopee")
    url: Mapped[str]
    category: Mapped[str] = mapped_column(default="")
    price: Mapped[int]
    commission_pct: Mapped[float]
    rating: Mapped[float | None]
    sold: Mapped[int | None]
    est_conversion_pct: Mapped[float] = mapped_column(default=2.0)
    refund_pct: Mapped[float] = mapped_column(default=5.0)
    facts: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(default="candidate")  # candidate promoted paused
    __table_args__ = (UniqueConstraint("url", "is_demo"),)


class AffiliateLink(Base, Pk, Created, DemoScoped):
    __tablename__ = "affiliate_links"
    product_id: Mapped[int] = mapped_column(ForeignKey("affiliate_products.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id"))
    code: Mapped[str] = mapped_column(unique=True)  # sub-id to paste into the network's link builder
    url: Mapped[str]


class AffiliateStat(Base, Pk, DemoScoped):
    __tablename__ = "affiliate_stats"
    link_id: Mapped[int] = mapped_column(ForeignKey("affiliate_links.id", ondelete="CASCADE"), index=True)
    day: Mapped[date]
    clicks: Mapped[int] = mapped_column(default=0)
    orders: Mapped[int] = mapped_column(default=0)
    commission: Mapped[int] = mapped_column(default=0)
    __table_args__ = (UniqueConstraint("link_id", "day"),)


# ---------------------------------------------------------------- products & shop


class DigitalProduct(Base, Pk, Created, DemoScoped):
    __tablename__ = "digital_products"
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="template")  # template ebook software asset
    description: Mapped[str] = mapped_column(default="")
    price: Mapped[int]
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    checkout_url: Mapped[str] = mapped_column(default="")
    license_keys: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(default="draft")  # draft live retired


class DigitalOrder(Base, Pk, Created, DemoScoped):
    __tablename__ = "digital_orders"
    product_id: Mapped[int] = mapped_column(ForeignKey("digital_products.id"), index=True)
    order_ref: Mapped[str]
    buyer_name: Mapped[str] = mapped_column(default="")
    buyer_contact: Mapped[str] = mapped_column(default="")
    amount: Mapped[int]
    fee: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="pending")  # pending paid prepared delivered refunded
    license_key: Mapped[str] = mapped_column(default="")
    delivery: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("order_ref", "is_demo"),)


class ShopProduct(Base, Pk, Created, DemoScoped):
    __tablename__ = "shop_products"
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    sku: Mapped[str]
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    price: Mapped[int]
    cost: Mapped[int] = mapped_column(default=0)
    fee_pct: Mapped[float] = mapped_column(default=0)
    stock: Mapped[int] = mapped_column(default=0)
    reorder_point: Mapped[int] = mapped_column(default=5)
    lead_days: Mapped[int] = mapped_column(default=7)
    status: Mapped[str] = mapped_column(default="active")
    __table_args__ = (UniqueConstraint("sku", "is_demo"),)


class ShopOrder(Base, Pk, Created, DemoScoped):
    __tablename__ = "shop_orders"
    order_ref: Mapped[str]
    product_id: Mapped[int] = mapped_column(ForeignKey("shop_products.id"), index=True)
    day: Mapped[date] = mapped_column(index=True)
    qty: Mapped[int] = mapped_column(default=1)
    amount: Mapped[int]
    fees: Mapped[int] = mapped_column(default=0)
    shipping: Mapped[int] = mapped_column(default=0)
    cost: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="to_ship")  # to_ship shipped completed cancelled returned
    __table_args__ = (UniqueConstraint("order_ref", "product_id", "is_demo"),)


# ---------------------------------------------------------------- radar, decisions, experiments


class FeedSource(Base, Pk, Created, DemoScoped):
    __tablename__ = "feed_sources"
    name: Mapped[str]
    url: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    last_ok_at: Mapped[datetime | None]
    last_error: Mapped[str] = mapped_column(default="")


class Signal(Base, Pk, Created, DemoScoped):
    __tablename__ = "signals"
    source_id: Mapped[int] = mapped_column(ForeignKey("feed_sources.id", ondelete="CASCADE"), index=True)
    guid: Mapped[str]
    title: Mapped[str]
    url: Mapped[str] = mapped_column(default="")
    summary: Mapped[str] = mapped_column(default="")
    traffic: Mapped[int | None]
    relevance: Mapped[int] = mapped_column(default=0)
    matched: Mapped[list] = mapped_column(JSON, default=list)
    flagged: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(default="new")  # new promoted dismissed
    __table_args__ = (UniqueConstraint("source_id", "guid"),)


class Opportunity(Base, Pk, Created, DemoScoped):
    __tablename__ = "opportunities"
    title: Mapped[str]
    engine: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    demand: Mapped[int] = mapped_column(default=50)
    competition: Mapped[int] = mapped_column(default=50)
    fit: Mapped[int] = mapped_column(default=50)
    est_monthly_revenue: Mapped[int] = mapped_column(default=0)
    est_cost: Mapped[int] = mapped_column(default=0)
    est_hours: Mapped[float] = mapped_column(default=0)
    confidence: Mapped[int] = mapped_column(default=30)
    evidence: Mapped[str] = mapped_column(default="")
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id"))
    score: Mapped[int] = mapped_column(default=0)
    score_parts: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="open")  # open testing adopted dropped


class Experiment(Base, Pk, Created, DemoScoped):
    __tablename__ = "experiments"
    name: Mapped[str]
    hypothesis: Mapped[str]
    engine: Mapped[str]
    metric: Mapped[str] = mapped_column(default="conversion")
    min_sample: Mapped[int] = mapped_column(default=100)
    max_days: Mapped[int] = mapped_column(default=28)
    budget: Mapped[int] = mapped_column(default=0)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"))
    variants: Mapped[list] = mapped_column(JSON)  # [{name, trials, successes}], first is control
    status: Mapped[str] = mapped_column(default="running")  # running concluded stopped
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    concluded_at: Mapped[datetime | None]


class Parameter(Base, Pk, DemoScoped):
    """The complete list of things the decision engine may change, with hard limits."""

    __tablename__ = "parameters"
    key: Mapped[str]
    title: Mapped[dict] = mapped_column(JSON)
    value: Mapped[float]
    default: Mapped[float]
    minimum: Mapped[float]
    maximum: Mapped[float]
    max_step: Mapped[float]
    auto: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (UniqueConstraint("key", "is_demo"),)


class Decision(Base, Pk, Created, DemoScoped):
    __tablename__ = "decisions"
    rule: Mapped[str] = mapped_column(index=True)
    subject: Mapped[str]  # e.g. account:3
    subject_name: Mapped[str] = mapped_column(default="")
    change: Mapped[dict] = mapped_column(JSON)  # {field, before, after}
    why: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[dict] = mapped_column(JSON)
    expected: Mapped[dict] = mapped_column(JSON)
    rollback_when: Mapped[dict] = mapped_column(JSON)
    baseline: Mapped[float | None]
    status: Mapped[str] = mapped_column(default="applied", index=True)
    # proposed applied confirmed rolled_back rejected
    review_at: Mapped[datetime | None]
    outcome: Mapped[dict] = mapped_column(JSON, default=dict)
    closed_at: Mapped[datetime | None]
