"""Business endpoints. Amounts are integer satang."""

from __future__ import annotations

import csv
import io
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import func, select

from ..business import accounts, commerce, content, crm, finance, imports, media, oauth, publishing, radar, writer
from ..config import config
from ..core import audit, queue, settings
from ..core.db import to_dict, utcnow
from ..core.safety import check_url, clean_text, inside, looks_like_injection
from ..engines import decisions, experiments, planner
from ..models import (
    Account,
    AccountMetric,
    AffiliateLink,
    AffiliateProduct,
    Asset,
    ContentItem,
    ContentMetric,
    Decision,
    DigitalOrder,
    DigitalProduct,
    Experiment,
    FeedSource,
    Lead,
    LeadActivity,
    Opportunity,
    Parameter,
    Project,
    Proposal,
    Publication,
    Service,
    ShopOrder,
    ShopProduct,
    Signal,
    TimeEntry,
    Transaction,
)
from .deps import DB, found, real_only

router = APIRouter(prefix="/api")
Engine = Literal["agency", "affiliate", "youtube", "social", "digital", "ecommerce", "radar", "general"]
Money = Field(gt=0, le=100_000_000_00)
MAX_UPLOAD = 4 * 1024**3


# ---------------------------------------------------------------- overview and finance

@router.get("/overview")
def overview(s: DB, days: int = 30):
    days = max(7, min(days, 366))
    return {"finance": finance.overview(s, days), "actions": planner.next_actions(s), "pipeline": crm.pipeline(s),
            "accounts": s.scalar(select(func.count(Account.id)).where(Account.status == "active")),
            "published": s.scalar(select(func.count(Publication.id)).where(Publication.status == "published", Publication.published_at > utcnow() - timedelta(days=days))),
            "has_data": s.scalar(select(Transaction.id).limit(1)) is not None}


@router.get("/finance")
def finance_view(s: DB, days: int = 30):
    return finance.overview(s, max(7, min(days, 366)))


@router.get("/transactions")
def transactions(s: DB, kind: str = "", engine: str = "", limit: int = 200):
    q = select(Transaction).order_by(Transaction.day.desc(), Transaction.id.desc()).limit(min(limit, 1000))
    if kind:
        q = q.where(Transaction.kind == kind)
    if engine:
        q = q.where(Transaction.engine == engine)
    return [to_dict(t) for t in s.scalars(q)]


class TransactionIn(BaseModel):
    kind: Literal["revenue", "expense"]
    amount: int = Money
    engine: Engine = "general"
    day: date | None = None
    category: str = Field("other", max_length=60)
    description: str = Field("", max_length=300)
    account_id: int | None = None


@router.post("/transactions")
def transaction_add(body: TransactionIn, s: DB):
    if body.account_id:
        found(s.get(Account, body.account_id), "account")
    t, _ = finance.post(s, **body.model_dump())
    audit.record(s, "owner", "transaction.added", f"transaction:{t.id}", kind=t.kind, amount=t.amount)
    return to_dict(t)


class Reason(BaseModel):
    reason: str = Field("", max_length=300)


@router.post("/transactions/{tid}/void")
def transaction_void(tid: int, body: Reason, s: DB):
    t = found(s.get(Transaction, tid), "transaction")
    if t.source not in ("manual", "import"):
        raise HTTPException(409, "this row comes from an order or project; correct it there")
    finance.void(s, t, body.reason)
    return to_dict(t)


class TimeIn(BaseModel):
    minutes: int = Field(gt=0, le=1440)
    engine: Engine
    day: date | None = None
    account_id: int | None = None
    note: str = Field("", max_length=300)


@router.post("/time")
def time_add(body: TimeIn, s: DB):
    t = TimeEntry(**{**body.model_dump(), "day": body.day or finance.today(), "note": clean_text(body.note)})
    s.add(t)
    s.flush()
    return to_dict(t)


@router.get("/time")
def time_list(s: DB):
    return [to_dict(t) for t in s.scalars(select(TimeEntry).order_by(TimeEntry.day.desc(), TimeEntry.id.desc()).limit(100))]


# ---------------------------------------------------------------- accounts

def account_out(a: Account) -> dict:
    return {**to_dict(a), "can_api_publish": a.platform in publishing.CAN_PUBLISH, "can_connect": a.platform in oauth.PROVIDERS}


@router.get("/platforms")
def platforms():
    return [{"key": k, **{x: v[x] for x in ("name", "id_label", "api")}, "publishes": k in publishing.CAN_PUBLISH} for k, v in accounts.PLATFORMS.items()]


@router.get("/accounts")
def account_list(s: DB, days: int = 30):
    since = finance.today() - timedelta(days=max(7, min(days, 366)) - 1)
    money = {r["key"]: r for r in finance.by_account(s, since, finance.today())}
    pubs = dict(s.execute(select(Publication.account_id, func.count(Publication.id)).where(
        Publication.status == "published", Publication.published_at > utcnow() - timedelta(days=days)).group_by(Publication.account_id)).all())
    metrics: dict[int, list[AccountMetric]] = {}
    for m in s.scalars(select(AccountMetric).where(AccountMetric.day >= since).order_by(AccountMetric.day)):
        metrics.setdefault(m.account_id, []).append(m)
    out = []
    for a in s.scalars(select(Account).where(Account.status != "archived").order_by(Account.platform, Account.name)):
        rows, m = metrics.get(a.id, []), money.get(a.id, {})
        f = [r.followers for r in rows if r.followers is not None]
        mins = m.get("minutes", 0)
        out.append({**account_out(a), "followers": f[-1] if f else None, "follower_change": f[-1] - f[0] if len(f) > 1 else None,
                    "views": sum(r.views or 0 for r in rows if r.source != "api") or None, "published": pubs.get(a.id, 0), "revenue": m.get("revenue", 0), "profit": m.get("profit", 0),
                    "minutes": mins, "profit_per_hour": round(m["profit"] * 60 / mins) if mins and m else None})
    ranked = sorted((x for x in out if x["profit_per_hour"] is not None), key=lambda x: -x["profit_per_hour"])
    for i, x in enumerate(ranked, 1):
        x["rank"] = i
    return out


class AccountIn(BaseModel):
    platform: str
    platform_account_id: str = Field(max_length=100)
    name: str = Field(max_length=120)
    handle: str = ""
    owner_email: str = ""
    niche: str = ""
    language: Literal["th", "en"] = "th"


@router.post("/accounts")
def account_add(body: AccountIn, s: DB):
    a, created = accounts.register(s, body.model_dump())
    if not created:
        raise HTTPException(409, "this account is already registered")
    return account_out(a)


class Strategy(BaseModel):
    topics: list[str] | None = Field(None, max_length=30)
    formats: list[str] | None = Field(None, max_length=10)
    posting_hours: list[int] | None = Field(None, max_length=6)
    weekly_target: int | None = Field(None, ge=0, le=50)
    audience: str | None = Field(None, max_length=120)
    board_id: str | None = Field(None, max_length=60)


class AccountPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    handle: str | None = Field(None, max_length=120)
    owner_email: str | None = Field(None, max_length=160)
    niche: str | None = Field(None, max_length=120)
    language: Literal["th", "en"] | None = None
    notes: str | None = Field(None, max_length=1000)
    status: Literal["active", "paused", "archived"] | None = None
    can_read: bool | None = None
    can_publish: bool | None = None
    auto_publish: bool | None = None
    allocation: float | None = Field(None, ge=0.25, le=2)
    strategy: Strategy | None = None


@router.patch("/accounts/{aid}")
def account_patch(aid: int, body: AccountPatch, s: DB):
    data = body.model_dump(exclude_none=True)
    if data.get("strategy", {}).get("formats") and set(data["strategy"]["formats"]) - set(writer.FORMATS):
        raise HTTPException(422, "unknown format")
    return account_out(accounts.update(s, found(s.get(Account, aid), "account"), data))


@router.get("/accounts/{aid}/metrics")
def account_metrics(aid: int, s: DB, days: int = 90):
    found(s.get(Account, aid), "account")
    return [to_dict(m) for m in s.scalars(select(AccountMetric).where(AccountMetric.account_id == aid, AccountMetric.day >= finance.today() - timedelta(days=days)).order_by(AccountMetric.day))]


class MetricIn(BaseModel):
    day: date | None = None
    followers: int | None = Field(None, ge=0)
    views: int | None = Field(None, ge=0)
    engagements: int | None = Field(None, ge=0)
    impressions: int | None = Field(None, ge=0)
    ctr_pct: float | None = Field(None, ge=0, le=100)
    avg_view_pct: float | None = Field(None, ge=0, le=300)
    watch_minutes: int | None = Field(None, ge=0)


@router.post("/accounts/{aid}/metrics")
def account_metric_add(aid: int, body: MetricIn, s: DB):
    found(s.get(Account, aid), "account")
    return to_dict(accounts.save_metric(s, aid, body.day or finance.today(), body.model_dump(exclude={"day"}), "manual"))


@router.post("/accounts/{aid}/connect", dependencies=[Depends(real_only)])
def account_connect(aid: int, request: Request, s: DB):
    return {"url": oauth.begin(request.app.state.secrets, found(s.get(Account, aid), "account"))}


@router.post("/accounts/{aid}/disconnect", dependencies=[Depends(real_only)])
def account_disconnect(aid: int, request: Request, s: DB):
    oauth.disconnect(s, request.app.state.secrets, found(s.get(Account, aid), "account"))
    return {"ok": True}


oauth_public = APIRouter(prefix="/api")


@oauth_public.get("/oauth/callback", response_class=HTMLResponse)
def oauth_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    """Reached by a redirect from the platform; the single-use `state` value proves we started it."""
    from html import escape

    try:
        if error or not code:
            raise ValueError("access was not granted")
        name = oauth.complete(request.app.state.db, request.app.state.secrets, state, code)
        title, msg, code_ = "เชื่อมต่อแล้ว / Connected", name, 200
    except Exception as e:  # noqa: BLE001 - always show the owner a readable page
        title, msg, code_ = "เชื่อมต่อไม่สำเร็จ / Not connected", str(e), 400
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>{title}</title><body style='background:#0d1316;color:#eef2f0;"
                        f"font:18px system-ui;padding:12vh 10vw'><h1>{title}</h1><p>{escape(msg)}</p><p>ปิดหน้านี้ได้เลย / You can close this page.", code_)


# ---------------------------------------------------------------- growth

@router.get("/growth")
def growth(s: DB, days: int = 90):
    since = finance.today() - timedelta(days=max(14, min(days, 366)))
    series: dict[int, list] = {}
    for m in s.scalars(select(AccountMetric).where(AccountMetric.day >= since).order_by(AccountMetric.day)):
        series.setdefault(m.account_id, []).append({"day": m.day.isoformat(), "followers": m.followers, "views": m.views if m.source != "api" else None, "ctr_pct": m.ctr_pct, "avg_view_pct": m.avg_view_pct})
    latest = {}
    for m in s.scalars(select(ContentMetric).order_by(ContentMetric.day)):
        latest[m.publication_id] = m
    posts, slots = [], {}
    for p, c, a in s.execute(select(Publication, ContentItem, Account).join(ContentItem, ContentItem.id == Publication.content_id).join(
            Account, Account.id == Publication.account_id).where(Publication.status == "published", Publication.published_at > utcnow() - timedelta(days=days))):
        m = latest.get(p.id)
        posts.append({"id": p.id, "title": c.title, "topic": c.topic, "format": c.format, "account": a.name, "account_id": a.id, "platform": a.platform, "url": p.url,
                      "published_at": p.published_at.isoformat(), "views": m.views if m else None, "likes": m.likes if m else None, "comments": m.comments if m else None,
                      "shares": m.shares if m else None, "ctr_pct": m.ctr_pct if m else None, "avg_view_pct": m.avg_view_pct if m else None, "as_of": m.day.isoformat() if m else None})
    tz = ZoneInfo(config.timezone)
    for o in decisions.observations(s, days):
        slots.setdefault((o["at"].astimezone(tz).weekday(), o["hour"]), []).append(o["views"])
    return {"accounts": [{"id": a.id, "name": a.name, "platform": a.platform, "series": series.get(a.id, [])} for a in s.scalars(select(Account).where(Account.status == "active"))],
            "posts": sorted(posts, key=lambda x: -(x["views"] or -1)),
            "slots": [{"weekday": k[0], "hour": k[1], "posts": len(v), "avg_views": round(sum(v) / len(v))} for k, v in slots.items()]}


class PostMetricIn(BaseModel):
    day: date | None = None
    views: int = Field(ge=0)
    likes: int | None = Field(None, ge=0)
    comments: int | None = Field(None, ge=0)
    shares: int | None = Field(None, ge=0)
    clicks: int | None = Field(None, ge=0)
    ctr_pct: float | None = Field(None, ge=0, le=100)
    avg_view_pct: float | None = Field(None, ge=0, le=300)


@router.post("/publications/{pid}/metrics")
def post_metric_add(pid: int, body: PostMetricIn, s: DB):
    found(s.get(Publication, pid), "post")
    return to_dict(publishing.save_content_metric(s, pid, body.day or finance.today(), body.model_dump(exclude={"day"}), "manual"))


# ---------------------------------------------------------------- content

def content_out(c: ContentItem) -> dict:
    return to_dict(c)


@router.get("/content/options")
def content_options(s: DB):
    return {"formats": [{"key": k, "en": v["en"], "th": v["th"]} for k, v in writer.FORMATS.items()], "aspects": list(media.SIZES), "themes": [{"key": k, "colors": v} for k, v in media.THEMES.items()],
            "commands": list(settings.get(s, "external_commands"))}


@router.get("/content")
def content_list(s: DB, status: str = "", limit: int = 120):
    q = select(ContentItem).order_by(ContentItem.id.desc()).limit(min(limit, 500))
    q = q.where(ContentItem.status.in_(status.split(","))) if status else q.where(ContentItem.status != "archived")
    counts = dict(s.execute(select(ContentItem.status, func.count(ContentItem.id)).group_by(ContentItem.status)).all())
    return {"items": [content_out(c) for c in s.scalars(q)], "counts": counts}


class Brief(BaseModel):
    points: list[str] | None = Field(None, max_length=12)
    problem: str | None = Field(None, max_length=240)
    result: str | None = Field(None, max_length=240)
    caution: str | None = Field(None, max_length=240)
    audience: str | None = Field(None, max_length=60)
    hook: str | None = Field(None, max_length=200)
    cta: str | None = Field(None, max_length=200)
    keywords: list[str] | None = Field(None, max_length=15)


class ContentIn(BaseModel):
    topic: str = Field(min_length=1, max_length=120)
    title: str = Field("", max_length=100)
    format: str = "problem-solution"
    engine: Engine = "youtube"
    language: Literal["th", "en"] = "th"
    aspect: str = "9:16"
    target_seconds: int = 45
    brief: Brief = Brief()
    affiliate_product_id: int | None = None


@router.post("/content")
def content_add(body: ContentIn, s: DB):
    return content_out(content.create(s, body.model_dump()))


@router.get("/content/{cid}")
def content_get(cid: int, s: DB):
    c = found(s.get(ContentItem, cid), "content")
    pubs = s.execute(select(Publication, Account.name, Account.platform).join(Account, Account.id == Publication.account_id).where(Publication.content_id == cid)).all()
    return {**content_out(c), "publications": [{**to_dict(p), "account_name": n, "platform": pl} for p, n, pl in pubs]}


class Section(BaseModel):
    kind: str = Field(max_length=20)
    text: str = Field(min_length=1, max_length=400)


class ContentPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=100)
    script: list[Section] | None = Field(None, min_length=1, max_length=20)
    brief: Brief | None = None
    status: Literal["archived"] | None = None


@router.patch("/content/{cid}")
def content_patch(cid: int, body: ContentPatch, s: DB):
    c = found(s.get(ContentItem, cid), "content")
    if c.status == "rendering":
        raise HTTPException(409, "wait for the render to finish")
    if body.status:
        c.status = body.status
        return content_out(c)
    if body.brief is not None:
        c.brief = {**{k: v for k, v in c.brief.items() if k == "affiliate"}, **body.brief.model_dump(exclude_none=True)}
    if body.title:
        c.title = clean_text(body.title, 100)
    script = writer.time_script([{"kind": x.kind, "text": clean_text(x.text, 400)} for x in body.script], c.target_seconds) if body.script else None
    if script or body.brief is not None or body.title:
        content.write(s, c, script or (None if body.brief is not None else [dict(x) for x in c.script]), c.title)
    return content_out(c)


class RenderIn(BaseModel):
    theme: str = "ink"
    background_id: int | None = None
    voice: bool = True


@router.post("/content/{cid}/render")
def content_render(cid: int, body: RenderIn, s: DB):
    j = content.request_render(s, found(s.get(ContentItem, cid), "content"), body.theme, body.background_id, body.voice)
    return {"job_id": j.id}


class RepurposeIn(BaseModel):
    aspect: str
    engine: Engine = "social"
    target_seconds: int = Field(30, ge=10, le=900)


@router.post("/content/{cid}/repurpose")
def content_repurpose(cid: int, body: RepurposeIn, s: DB):
    if body.aspect not in media.SIZES:
        raise HTTPException(422, "unknown aspect ratio")
    return content_out(content.repurpose(s, found(s.get(ContentItem, cid), "content"), body.aspect, body.engine, body.target_seconds))


@router.get("/content/{cid}/ai-brief")
def content_ai_brief(cid: int, s: DB):
    c = found(s.get(ContentItem, cid), "content")
    return {"prompt": writer.ai_brief(topic=c.topic, fmt=c.format, language=c.language, seconds=c.target_seconds, brief=c.brief), "local_ai": writer.local_ai_available()}


class AiReply(BaseModel):
    text: str = Field(max_length=30_000)


@router.post("/content/{cid}/ai-reply")
def content_ai_reply(cid: int, body: AiReply, s: DB):
    c = found(s.get(ContentItem, cid), "content")
    d = writer.parse_ai_draft(body.text, c.target_seconds)
    return content_out(content.write(s, c, d["script"], d["title"]))


@router.post("/content/{cid}/local-ai")
def content_local_ai(cid: int, s: DB):
    found(s.get(ContentItem, cid), "content")
    if not writer.local_ai_available():
        raise HTTPException(409, "no local AI server is running")
    return {"job_id": queue.enqueue(s, "content.draft_local_ai", {"content_id": cid}, dedupe=f"draft:{cid}").id}


class ToolIn(BaseModel):
    name: str


@router.post("/content/{cid}/tool", dependencies=[Depends(real_only)])
def content_tool(cid: int, body: ToolIn, s: DB):
    found(s.get(ContentItem, cid), "content")
    if body.name not in settings.get(s, "external_commands"):
        raise HTTPException(404, "this tool is not registered in Settings")
    return {"job_id": queue.enqueue(s, "content.external_command", {"content_id": cid, "name": body.name}, dedupe=f"tool:{cid}").id}


class AttachIn(BaseModel):
    asset_id: int
    role: Literal["video", "voice"] = "video"


@router.post("/content/{cid}/attach")
def content_attach(cid: int, body: AttachIn, s: DB):
    c, a = found(s.get(ContentItem, cid), "content"), found(s.get(Asset, body.asset_id), "file")
    if body.role == "video":
        content.attach_video(s, c, a)
    elif a.kind != "audio":
        raise HTTPException(422, "choose an audio file")
    else:
        c.voice_asset_id = a.id
    return content_out(c)


# ---- assets

@router.get("/assets")
def asset_list(s: DB, kind: str = ""):
    q = select(Asset).order_by(Asset.id.desc()).limit(200)
    return [to_dict(a, "path") for a in s.scalars(q.where(Asset.kind == kind) if kind else q)]


@router.post("/assets")
def asset_upload(request: Request, s: DB, file: UploadFile = File(), rights: bool = Form(False), note: str = Form("")):
    cfg = request.app.state.config
    size = 0
    with tempfile.NamedTemporaryFile(dir=cfg.tmp_dir, delete=False) as tmp:
        path = Path(tmp.name)
        while chunk := file.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD:
                break
            tmp.write(chunk)
    try:
        if size > MAX_UPLOAD:
            raise HTTPException(413, "the file is larger than 4 GB")
        a = media.ingest(s, cfg, path, filename=file.filename or "file", origin="uploaded", rights=rights, note=clean_text(note, 300))
        audit.record(s, "owner", "asset.uploaded", f"asset:{a.id}", filename=a.filename, rights=rights)
        return to_dict(a, "path")
    finally:
        path.unlink(missing_ok=True)


class RightsIn(BaseModel):
    confirmed: bool
    note: str = Field("", max_length=300)


@router.post("/assets/{aid}/rights")
def asset_rights(aid: int, body: RightsIn, s: DB):
    a = found(s.get(Asset, aid), "file")
    a.rights_confirmed, a.rights_note = body.confirmed, clean_text(body.note, 300) or a.rights_note
    audit.record(s, "owner", "asset.rights", f"asset:{a.id}", confirmed=body.confirmed, note=body.note)
    for c in s.scalars(select(ContentItem).where(ContentItem.video_asset_id == a.id)):
        c.quality = content.check_quality(s, c)
    return to_dict(a, "path")


@router.get("/assets/{aid}/file")
def asset_file(aid: int, request: Request, s: DB):
    a = found(s.get(Asset, aid), "file")
    path = inside(request.app.state.config.media_dir, a.path)
    if not path.exists():
        raise HTTPException(404, "the file is missing on disk")
    # Only known media types render in the page; anything else is a download.
    inline = a.kind in ("video", "image", "audio")
    return FileResponse(path, filename=a.filename, content_disposition_type="inline" if inline else "attachment",
                        media_type=None if inline else "application/octet-stream")


# ---- publications

class PublishIn(BaseModel):
    account_ids: list[int] = Field(min_length=1, max_length=50)
    scheduled_at: AwareDatetime | None = None


@router.post("/content/{cid}/publish")
def content_publish(cid: int, body: PublishIn, s: DB):
    return [to_dict(p) for p in publishing.queue_post(s, cid, body.account_ids, body.scheduled_at)]


@router.get("/publications")
def publications(s: DB, status: str = "", limit: int = 100):
    q = select(Publication, Account.name, Account.platform, ContentItem.title).join(Account, Account.id == Publication.account_id).join(
        ContentItem, ContentItem.id == Publication.content_id).order_by(Publication.scheduled_at.desc()).limit(min(limit, 500))
    if status:
        q = q.where(Publication.status.in_(status.split(",")))
    return [{**to_dict(p), "account_name": n, "platform": pl, "content_title": t} for p, n, pl, t in s.execute(q)]


class PublishedIn(BaseModel):
    url: str = Field("", max_length=500)


@router.post("/publications/{pid}/published")
def publication_done(pid: int, body: PublishedIn, s: DB):
    p = found(s.get(Publication, pid), "post")
    publishing.mark_published(s, p, body.url)
    return to_dict(p)


@router.post("/publications/{pid}/cancel")
def publication_cancel(pid: int, s: DB):
    p = found(s.get(Publication, pid), "post")
    publishing.cancel_post(s, p)
    return to_dict(p)


# ---------------------------------------------------------------- CRM

@router.get("/leads")
def leads(s: DB):
    return {"items": [to_dict(x) for x in s.scalars(select(Lead).order_by(Lead.score.desc(), Lead.id.desc()).limit(1000))], "pipeline": crm.pipeline(s)}


class LeadIn(BaseModel):
    business: str = Field(min_length=1, max_length=160)
    contact_name: str = Field("", max_length=120)
    phone: str = Field("", max_length=40)
    email: str = Field("", max_length=120)
    website: str = Field("", max_length=200)
    social: str = Field("", max_length=200)
    category: str = Field("", max_length=80)
    area: str = Field("", max_length=100)
    need: str = Field("", max_length=1000)
    budget: int | None = Field(None, ge=0)
    source: Literal["manual", "referral", "inbound"] = "manual"
    notes: str = Field("", max_length=1000)


@router.post("/leads")
def lead_add(body: LeadIn, s: DB):
    lead, created = crm.add_lead(s, body.model_dump())
    if not created:
        raise HTTPException(409, f"this contact already exists as '{lead.business}'")
    return to_dict(lead)


class LeadPatch(BaseModel):
    contact_name: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=40)
    email: str | None = Field(None, max_length=120)
    website: str | None = Field(None, max_length=200)
    need: str | None = Field(None, max_length=1000)
    budget: int | None = Field(None, ge=0)
    value: int | None = Field(None, ge=0)
    notes: str | None = Field(None, max_length=1000)
    next_action: str | None = Field(None, max_length=160)
    next_action_at: date | None = None
    do_not_contact: bool | None = None
    stage: str | None = None


@router.patch("/leads/{lid}")
def lead_patch(lid: int, body: LeadPatch, s: DB):
    lead = found(s.get(Lead, lid), "lead")
    data = body.model_dump(exclude_unset=True)
    stage = data.pop("stage", None)
    for k, v in data.items():
        if v is not None or k in ("budget", "next_action_at"):
            setattr(lead, k, clean_text(v, 1000) if isinstance(v, str) else v)
    if stage and stage != lead.stage:
        crm.move(s, lead, stage)
    crm.rescore(lead)
    return to_dict(lead)


@router.get("/leads/{lid}")
def lead_get(lid: int, s: DB):
    lead = found(s.get(Lead, lid), "lead")
    return {**to_dict(lead), "activities": [to_dict(a) for a in s.scalars(select(LeadActivity).where(LeadActivity.lead_id == lid).order_by(LeadActivity.id.desc()))],
            "proposals": [to_dict(p) for p in s.scalars(select(Proposal).where(Proposal.lead_id == lid).order_by(Proposal.id.desc()))],
            "projects": [to_dict(p) for p in s.scalars(select(Project).where(Project.lead_id == lid))]}


class ActivityIn(BaseModel):
    kind: Literal["note", "call", "message", "meeting", "research"]
    body: str = Field(min_length=1, max_length=2000)


@router.post("/leads/{lid}/activities")
def lead_activity(lid: int, body: ActivityIn, s: DB):
    found(s.get(Lead, lid), "lead")
    a = LeadActivity(lead_id=lid, kind=body.kind, body=clean_text(body.body))
    s.add(a)
    s.flush()
    return to_dict(a)


@router.get("/leads/{lid}/outreach")
def lead_outreach(lid: int, s: DB, language: Literal["th", "en"] = "th"):
    return {"text": crm.outreach_draft(s, found(s.get(Lead, lid), "lead"), language)}


@router.post("/leads/{lid}/forget")
def lead_forget(lid: int, s: DB):
    crm.forget(s, found(s.get(Lead, lid), "lead"))
    return {"ok": True}


class DiscoverIn(BaseModel):
    kind: str
    lat: float
    lon: float
    radius_m: int = Field(1500, ge=100, le=10_000)
    area: str = Field("", max_length=100)


@router.post("/leads/discover", dependencies=[Depends(real_only)])
def lead_discover(body: DiscoverIn, s: DB):
    crm.discovery_query(body.kind, body.lat, body.lon, body.radius_m)
    return {"job_id": queue.enqueue(s, "crm.discover", body.model_dump(), dedupe=f"discover:{body.kind}").id}


class ServiceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=600)
    price: int = Money
    delivery_days: int = Field(14, ge=1, le=365)
    deliverables: list[str] = Field(default_factory=list, max_length=20)
    active: bool = True


@router.get("/services")
def services(s: DB):
    return [to_dict(x) for x in s.scalars(select(Service).order_by(Service.id))]


@router.post("/services")
def service_add(body: ServiceIn, s: DB):
    x = Service(**body.model_dump())
    s.add(x)
    s.flush()
    return to_dict(x)


@router.put("/services/{sid}")
def service_put(sid: int, body: ServiceIn, s: DB):
    x = found(s.get(Service, sid), "service")
    for k, v in body.model_dump().items():
        setattr(x, k, v)
    return to_dict(x)


class ProposalIn(BaseModel):
    service_ids: list[int] = Field(min_length=1, max_length=20)
    language: Literal["th", "en"] = "th"
    discount_pct: float = Field(0, ge=0, le=50)
    note: str = Field("", max_length=1000)


@router.post("/leads/{lid}/proposals")
def proposal_add(lid: int, body: ProposalIn, s: DB):
    return to_dict(crm.make_proposal(s, found(s.get(Lead, lid), "lead"), body.service_ids, body.language, body.discount_pct, body.note))


class ProposalPatch(BaseModel):
    body: str | None = Field(None, max_length=20_000)
    status: Literal["sent", "accepted", "declined"] | None = None


@router.patch("/proposals/{pid}")
def proposal_patch(pid: int, body: ProposalPatch, s: DB):
    p = found(s.get(Proposal, pid), "proposal")
    if body.body is not None:
        if p.status != "draft":
            raise HTTPException(409, "only a draft can be edited")
        p.body = body.body
    if body.status:
        crm.proposal_status(s, p, body.status)
    return to_dict(p)


@router.get("/projects")
def projects(s: DB):
    paid = {}
    for ref, amt in s.execute(select(Transaction.external_ref, Transaction.amount).where(Transaction.source == "project", Transaction.voided.is_(False))):
        k = int(ref.split(":")[0])
        paid[k] = paid.get(k, 0) + amt
    return [{**to_dict(p), "paid": paid.get(p.id, 0)} for p in s.scalars(select(Project).order_by(Project.status, Project.due))]


class ProjectPatch(BaseModel):
    status: Literal["active", "delivered", "cancelled"] | None = None
    due: date | None = None
    done: list[bool] | None = None


@router.patch("/projects/{pid}")
def project_patch(pid: int, body: ProjectPatch, s: DB):
    p = found(s.get(Project, pid), "project")
    if body.done is not None:
        if len(body.done) != len(p.tasks):
            raise HTTPException(422, "send one value for each task")
        p.tasks = [{**t, "done": d} for t, d in zip(p.tasks, body.done, strict=True)]
    if body.status == "delivered" and not all(t["done"] for t in p.tasks):
        raise HTTPException(409, "finish every task first")
    p.status, p.due = body.status or p.status, body.due or p.due
    return to_dict(p)


class PaymentIn(BaseModel):
    amount: int = Money
    reference: str = Field(min_length=1, max_length=60)


@router.post("/projects/{pid}/payments")
def project_payment(pid: int, body: PaymentIn, s: DB):
    crm.record_payment(s, found(s.get(Project, pid), "project"), body.amount, body.reference)
    return {"ok": True}


# ---------------------------------------------------------------- affiliate

@router.get("/affiliate/products")
def affiliate_products(s: DB):
    return commerce.affiliate_rank(s)


class AffiliateIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    network: str = Field("shopee", max_length=40)
    url: str = Field(max_length=1000)
    category: str = Field("", max_length=80)
    price: int = Money
    commission_pct: float = Field(gt=0, le=90)
    rating: float | None = Field(None, ge=0, le=5)
    sold: int | None = Field(None, ge=0)
    est_conversion_pct: float = Field(2, gt=0, le=50)
    refund_pct: float = Field(5, ge=0, le=90)
    facts: list[str] = Field(default_factory=list, max_length=10)


@router.post("/affiliate/products")
def affiliate_add(body: AffiliateIn, s: DB):
    check_url(body.url, resolve=False)
    if s.scalar(select(AffiliateProduct).where(AffiliateProduct.url == body.url)):
        raise HTTPException(409, "this product is already in the list")
    p = AffiliateProduct(**{**body.model_dump(), "name": clean_text(body.name, 160), "facts": [clean_text(f, 240) for f in body.facts if f.strip()]})
    s.add(p)
    s.flush()
    return to_dict(p)


class AffiliatePatch(BaseModel):
    status: Literal["candidate", "promoted", "paused"] | None = None
    facts: list[str] | None = Field(None, max_length=10)


@router.patch("/affiliate/products/{pid}")
def affiliate_patch(pid: int, body: AffiliatePatch, s: DB):
    p = found(s.get(AffiliateProduct, pid), "product")
    if body.status:
        p.status = body.status
    if body.facts is not None:
        p.facts = [clean_text(f, 240) for f in body.facts if f.strip()]
    return to_dict(p)


class LinkIn(BaseModel):
    product_id: int
    account_id: int | None = None
    content_id: int | None = None
    url: str = Field("", max_length=1000)


@router.get("/affiliate/links")
def affiliate_links(s: DB):
    from ..models import AffiliateStat

    st = {k: (c, o, m) for k, c, o, m in s.execute(select(AffiliateStat.link_id, func.sum(AffiliateStat.clicks), func.sum(AffiliateStat.orders), func.sum(AffiliateStat.commission)).group_by(AffiliateStat.link_id))}
    rows = s.execute(select(AffiliateLink, AffiliateProduct.name, Account.name).join(AffiliateProduct, AffiliateProduct.id == AffiliateLink.product_id).outerjoin(Account, Account.id == AffiliateLink.account_id).order_by(AffiliateLink.id.desc()).limit(300))
    return [{**to_dict(x), "product": pn, "account": an, "clicks": st.get(x.id, (0, 0, 0))[0], "orders": st.get(x.id, (0, 0, 0))[1], "commission": st.get(x.id, (0, 0, 0))[2]} for x, pn, an in rows]


@router.post("/affiliate/links")
def affiliate_link_add(body: LinkIn, s: DB):
    p = found(s.get(AffiliateProduct, body.product_id), "product")
    if body.account_id:
        found(s.get(Account, body.account_id), "account")
    if body.content_id:
        found(s.get(ContentItem, body.content_id), "content")
    return to_dict(commerce.make_link(s, p, body.account_id, body.content_id, body.url))


class AffStatIn(BaseModel):
    day: date | None = None
    clicks: int = Field(ge=0)
    orders: int = Field(0, ge=0)
    commission: int = Field(0, ge=0)


@router.post("/affiliate/links/{lid}/stats")
def affiliate_stat(lid: int, body: AffStatIn, s: DB):
    commerce.save_affiliate_stat(s, found(s.get(AffiliateLink, lid), "link"), body.day or finance.today(), body.clicks, body.orders, body.commission)
    return {"ok": True}


# ---------------------------------------------------------------- digital products

@router.get("/digital")
def digital(s: DB):
    sales = {k: (n, a) for k, n, a in s.execute(select(DigitalOrder.product_id, func.count(DigitalOrder.id), func.sum(DigitalOrder.amount - DigitalOrder.fee)).where(
        DigitalOrder.status.in_(("paid", "prepared", "delivered"))).group_by(DigitalOrder.product_id))}
    names = dict(s.execute(select(DigitalProduct.id, DigitalProduct.name)).all())
    return {"products": [{**to_dict(p), "sales": sales.get(p.id, (0, 0))[0], "net": sales.get(p.id, (0, 0))[1]} for p in s.scalars(select(DigitalProduct).order_by(DigitalProduct.id.desc()))],
            "orders": [{**to_dict(o), "product": names[o.product_id]} for o in s.scalars(select(DigitalOrder).order_by(DigitalOrder.id.desc()).limit(200))]}


class DigitalIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["template", "ebook", "software", "asset"] = "template"
    description: str = Field("", max_length=2000)
    price: int = Field(ge=0, le=100_000_000_00)
    asset_id: int | None = None
    checkout_url: str = Field("", max_length=500)
    license_keys: bool = False
    status: Literal["draft", "live", "retired"] = "draft"


def _digital(s, p: DigitalProduct, body: DigitalIn) -> dict:
    if body.checkout_url:
        check_url(body.checkout_url, resolve=False)
    if body.asset_id:
        a = found(s.get(Asset, body.asset_id), "file")
        if not a.rights_confirmed:
            raise HTTPException(409, "confirm that you own the rights to this file first")
    if body.status == "live" and not body.asset_id:
        raise HTTPException(409, "attach the file customers will receive before going live")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    s.add(p)
    s.flush()
    return to_dict(p)


@router.post("/digital/products")
def digital_add(body: DigitalIn, s: DB):
    return _digital(s, DigitalProduct(), body)


@router.put("/digital/products/{pid}")
def digital_put(pid: int, body: DigitalIn, s: DB):
    return _digital(s, found(s.get(DigitalProduct, pid), "product"), body)


class DigitalOrderIn(BaseModel):
    product_id: int
    order_ref: str = Field(min_length=1, max_length=80)
    amount: int | None = Field(None, ge=0)
    fee: int = Field(0, ge=0)
    buyer_name: str = Field("", max_length=120)
    buyer_contact: str = Field("", max_length=160)
    paid: bool = False


@router.post("/digital/orders")
def digital_order_add(body: DigitalOrderIn, s: DB):
    o, created = commerce.digital_order(s, body.model_dump())
    if not created:
        raise HTTPException(409, "an order with this reference already exists")
    return to_dict(o)


@router.post("/digital/orders/{oid}/{action}")
def digital_order_do(oid: int, action: Literal["paid", "delivered", "refund"], s: DB):
    o = found(s.get(DigitalOrder, oid), "order")
    if action == "paid":
        commerce.mark_paid(s, o)
    elif action == "refund":
        commerce.refund(s, o)
    elif o.status != "prepared":
        raise HTTPException(409, "prepare the delivery first")
    else:
        o.status = "delivered"
        audit.record(s, "owner", "order.delivered", f"digital:{o.id}")
    return to_dict(o)


# ---------------------------------------------------------------- shop

@router.get("/shop")
def shop(s: DB):
    names = dict(s.execute(select(ShopProduct.id, ShopProduct.name)).all())
    return {"products": commerce.shop_products(s), "orders": [{**to_dict(o), "product": names[o.product_id]} for o in s.scalars(select(ShopOrder).order_by(ShopOrder.day.desc(), ShopOrder.id.desc()).limit(200))]}


class ShopProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=5000)
    price: int = Money
    cost: int = Field(0, ge=0)
    fee_pct: float = Field(0, ge=0, le=60)
    stock: int = Field(0, ge=0)
    reorder_point: int = Field(5, ge=0)
    lead_days: int = Field(7, ge=0, le=180)
    account_id: int | None = None
    status: Literal["active", "paused"] = "active"


@router.post("/shop/products")
def shop_product_add(body: ShopProductIn, s: DB):
    if s.scalar(select(ShopProduct).where(ShopProduct.sku == body.sku)):
        raise HTTPException(409, "this SKU already exists")
    p = ShopProduct(**body.model_dump())
    s.add(p)
    s.flush()
    commerce.stock_check(s, p)
    return to_dict(p)


@router.put("/shop/products/{pid}")
def shop_product_put(pid: int, body: ShopProductIn, s: DB):
    p = found(s.get(ShopProduct, pid), "product")
    if p.stock != body.stock:
        audit.record(s, "owner", "stock.adjusted", f"sku:{p.sku}", before=p.stock, after=body.stock)
    for k, v in body.model_dump(exclude={"sku"}).items():
        setattr(p, k, v)
    commerce.stock_check(s, p)
    return to_dict(p)


class ShopOrderIn(BaseModel):
    sku: str
    order_ref: str = Field(min_length=1, max_length=80)
    day: date | None = None
    qty: int = Field(1, ge=1, le=10_000)
    amount: int | None = Field(None, ge=0)
    fees: int | None = Field(None, ge=0)
    shipping: int = Field(0, ge=0)


@router.post("/shop/orders")
def shop_order_add(body: ShopOrderIn, s: DB):
    o, created = commerce.shop_order(s, body.model_dump())
    if not created:
        raise HTTPException(409, "this order already exists")
    return to_dict(o)


class ShopStatus(BaseModel):
    status: Literal["shipped", "completed", "cancelled", "returned"]


@router.post("/shop/orders/{oid}/status")
def shop_order_status(oid: int, body: ShopStatus, s: DB):
    o = found(s.get(ShopOrder, oid), "order")
    commerce._advance(s, o, s.get(ShopProduct, o.product_id), body.status)
    return to_dict(o)


class ReplyIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    sku: str = ""
    order_ref: str = ""


@router.post("/shop/reply")
def shop_reply(body: ReplyIn, s: DB):
    return {**commerce.reply_draft(s, body.message, body.sku, body.order_ref), "suspicious": looks_like_injection(body.message)}


# ---------------------------------------------------------------- radar

@router.get("/radar")
def radar_view(s: DB):
    names = dict(s.execute(select(FeedSource.id, FeedSource.name)).all())
    return {"opportunities": [to_dict(o) for o in s.scalars(select(Opportunity).where(Opportunity.status != "dropped").order_by(Opportunity.score.desc()))],
            "signals": [{**to_dict(x), "source": names.get(x.source_id)} for x in s.scalars(select(Signal).where(Signal.status == "new").order_by(Signal.relevance.desc(), Signal.id.desc()).limit(120))],
            "feeds": [to_dict(f) for f in s.scalars(select(FeedSource))]}


class OpportunityIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    engine: Engine = "general"
    description: str = Field("", max_length=1000)
    demand: int = Field(50, ge=0, le=100)
    competition: int = Field(50, ge=0, le=100)
    fit: int = Field(50, ge=0, le=100)
    est_monthly_revenue: int = Field(0, ge=0)
    est_cost: int = Field(0, ge=0)
    est_hours: float = Field(0, ge=0, le=10_000)
    confidence: int = Field(30, ge=0, le=100)
    evidence: str = Field("", max_length=1000)
    signal_id: int | None = None


@router.post("/opportunities")
def opportunity_add(body: OpportunityIn, s: DB):
    if body.signal_id:
        found(s.get(Signal, body.signal_id), "signal")
    return to_dict(radar.save(s, body.model_dump()))


class OpportunityPatch(BaseModel):
    status: Literal["open", "testing", "adopted", "dropped"]


@router.put("/opportunities/{oid}")
def opportunity_put(oid: int, body: OpportunityIn, s: DB):
    return to_dict(radar.save(s, body.model_dump(exclude={"signal_id"}), found(s.get(Opportunity, oid), "opportunity")))


@router.patch("/opportunities/{oid}")
def opportunity_patch(oid: int, body: OpportunityPatch, s: DB):
    o = found(s.get(Opportunity, oid), "opportunity")
    o.status = body.status
    return to_dict(o)


@router.post("/signals/{sid}/dismiss")
def signal_dismiss(sid: int, s: DB):
    found(s.get(Signal, sid), "signal").status = "dismissed"
    return {"ok": True}


class FeedIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(max_length=500)


@router.post("/feeds", dependencies=[Depends(real_only)])
def feed_add(body: FeedIn, s: DB):
    f = FeedSource(name=clean_text(body.name, 80), url=check_url(body.url, resolve=False))
    s.add(f)
    s.flush()
    return to_dict(f)


@router.delete("/feeds/{fid}")
def feed_delete(fid: int, s: DB):
    s.delete(found(s.get(FeedSource, fid), "feed"))
    return {"ok": True}


# ---------------------------------------------------------------- decisions and experiments

@router.get("/decisions")
def decision_list(s: DB):
    last = s.scalar(select(queue.Job).where(queue.Job.kind == "decisions.run", queue.Job.status == "succeeded", queue.Job.is_demo == s.info["demo"]).order_by(queue.Job.id.desc()).limit(1))
    return {"items": [to_dict(d) for d in s.scalars(select(Decision).order_by(Decision.id.desc()).limit(200))], "last_run": {"at": last.finished_at.isoformat(), **last.result} if last else None,
            "parameters": [to_dict(p) for p in s.scalars(select(Parameter).order_by(Parameter.id))], "autonomy": settings.get(s, "engine_autonomy")}


@router.post("/decisions/run")
def decision_run(s: DB):
    return {"job_id": queue.enqueue(s, "decisions.run", {}, dedupe="decisions", priority=70).id}


@router.post("/decisions/{did}/rollback")
def decision_rollback(did: int, body: Reason, s: DB):
    d = found(s.get(Decision, did), "decision")
    decisions.roll_back(s, d, "owner", clean_text(body.reason, 300) or "undone by the owner")
    return to_dict(d)


class ParamIn(BaseModel):
    value: float


@router.put("/parameters/{key}")
def parameter_put(key: str, body: ParamIn, s: DB):
    p = found(s.scalar(select(Parameter).where(Parameter.key == key)), "parameter")
    if not p.minimum <= body.value <= p.maximum:
        raise HTTPException(422, f"must be between {p.minimum:g} and {p.maximum:g}")
    audit.record(s, "owner", "parameter.updated", key, before=p.value, after=body.value)
    p.value = body.value
    return to_dict(p)


@router.get("/experiments")
def experiment_list(s: DB):
    return [to_dict(e) for e in s.scalars(select(Experiment).order_by(Experiment.id.desc()))]


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    hypothesis: str = Field(min_length=1, max_length=500)
    engine: Engine
    metric: str = Field("conversion", max_length=60)
    variants: list[str] = Field(min_length=2, max_length=4)
    min_sample: int = Field(100, ge=30, le=1_000_000)
    base_rate_pct: float | None = Field(None, gt=0, lt=100)
    min_lift_pct: float | None = Field(None, gt=0, le=500)
    max_days: int = Field(28, ge=1, le=180)
    budget: int = Field(0, ge=0)
    opportunity_id: int | None = None


@router.post("/experiments")
def experiment_add(body: ExperimentIn, s: DB):
    return to_dict(experiments.create(s, body.model_dump()))


class ResultIn(BaseModel):
    variant: int = Field(ge=0)
    trials: int = Field(ge=0)
    successes: int = Field(ge=0)


@router.post("/experiments/{eid}/results")
def experiment_result(eid: int, body: ResultIn, s: DB):
    e = found(s.get(Experiment, eid), "experiment")
    experiments.record(s, e, body.variant, body.trials, body.successes)
    return to_dict(e)


@router.post("/experiments/{eid}/stop")
def experiment_stop(eid: int, s: DB):
    e = found(s.get(Experiment, eid), "experiment")
    experiments.stop(s, e)
    return to_dict(e)


# ---------------------------------------------------------------- imports

@router.get("/imports")
def import_kinds():
    return [{"kind": k, "required": r, "optional": o} for k, (_, r, o) in imports.KINDS.items()]


@router.get("/imports/{kind}/template")
def import_template(kind: str):
    _, req, opt = imports.KINDS.get(kind) or found(None, "import type")
    buf = io.StringIO()
    csv.writer(buf).writerow([*req, *opt])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})


@router.post("/imports/{kind}")
def import_run(kind: str, request: Request, s: DB, file: UploadFile = File(), preview: bool = True):
    if kind not in imports.KINDS:
        raise HTTPException(404, "import type not found")
    raw = file.file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise HTTPException(413, "the file is larger than 20 MB")
    out = imports.run(s, kind, raw, preview)
    if preview:
        s.rollback()
    return out


@router.get("/export/transactions")
def export_transactions(s: DB):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "kind", "amount", "engine", "category", "description", "source", "voided"])
    for t in s.scalars(select(Transaction).order_by(Transaction.day, Transaction.id)):
        # A leading apostrophe stops spreadsheets from running text as a formula.
        cells = [f"'{c}" if c[:1] in "=+-@\t\r" else c for c in (t.category, t.description)]
        w.writerow([t.day, t.kind, f"{t.amount / 100:.2f}", t.engine, *cells, t.source, t.voided])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="transactions-{datetime.now():%Y%m%d}.csv"'})
