"""Publishing queue. The invariant: a post reaches exactly the account it was queued for, at most once."""

from __future__ import annotations

import json
import shutil
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..connectors.base import Ambiguous, NotSupported, Post, connector_for
from ..connectors.platforms import CAN_PUBLISH
from ..core import approvals, audit
from ..core.alerts import raise_alert
from ..core.db import utcnow
from ..core.queue import PermanentError, enqueue, job
from ..core.safety import check_url, safe_filename
from ..core.workflows import trigger
from ..models import Account, Asset, ContentItem, ContentMetric, Publication
from .accounts import ref, token_key
from .content import check_quality


def queue_post(s: Session, content_id: int, account_ids: list[int], when: datetime | None = None, always_ask: bool = False) -> list[Publication]:
    c = s.get(ContentItem, content_id)
    if not c:
        raise ValueError("content not found")
    if c.status == "rendering":
        raise ValueError("wait for the render to finish")
    c.quality = check_quality(s, c)
    if not c.quality["passed"]:
        bad = [x["code"] for x in c.quality["checks"] if x["blocking"] and not x["ok"]]
        raise ValueError(f"the quality gate has open issues: {', '.join(bad)}")
    if not c.video_asset_id and not c.thumb_asset_id:
        raise ValueError("render or attach a video first")
    out = []
    for aid in dict.fromkeys(account_ids):
        a = s.get(Account, aid)
        if not a or a.status != "active":
            raise ValueError("account is missing or not active")
        if not a.can_publish:
            raise ValueError(f"publishing is turned off for {a.name}")
        if s.scalar(select(Publication.id).where(Publication.content_id == c.id, Publication.account_id == a.id,
                                                 Publication.status.not_in(("failed", "cancelled")))):
            raise ValueError(f"already queued or published on {a.name}")
        meta = c.meta["platforms"][a.platform]
        api = a.mode == "api" and a.platform in CAN_PUBLISH and not a.is_demo
        p = Publication(content_id=c.id, account_id=a.id, expected_account_ref=ref(a), title=meta["title"] or c.title,
                        caption=meta["caption"], tags=c.meta["tags"], scheduled_at=when or utcnow(),
                        mode="api" if api else "assisted")
        s.add(p)
        s.flush()
        if api and a.auto_publish and not always_ask:
            _schedule(s, p)
        else:
            approvals.request(
                s, "publication.publish", f"Publish '{c.title}' to {a.name} ({a.platform})",
                f"เผยแพร่ '{c.title}' ไปยัง {a.name} ({a.platform})",
                {"publication_id": p.id, "account_ref": p.expected_account_ref, "title": p.title, "caption": p.caption},
                by=s.info.get("actor", "system"), risk="high" if api else "low")
        audit.record(s, "owner", "publication.queued", f"publication:{p.id}", account=ref(a), content=c.id)
        out.append(p)
    return out


def _schedule(s: Session, p: Publication) -> None:
    p.status = "scheduled"
    enqueue(s, "publication.publish", {"publication_id": p.id}, dedupe=f"publish:{p.id}", priority=80,
            run_at=max(p.scheduled_at, utcnow()))


def _rejected(s: Session, payload: dict) -> None:
    p = s.get(Publication, payload["publication_id"])
    if p and p.status == "awaiting_approval":
        p.status = "cancelled"


@approvals.executor("publication.publish", on_reject=_rejected)
def _approved(s: Session, payload: dict) -> None:
    p = s.get(Publication, payload["publication_id"])
    if not p or p.status != "awaiting_approval":
        raise ValueError("this publication is no longer waiting")
    if (p.expected_account_ref, p.title, p.caption) != (payload["account_ref"], payload["title"], payload["caption"]):
        raise ValueError("the post changed after approval was requested")
    _schedule(s, p)


def _guard(s: Session, p: Publication) -> Account:
    a = s.get(Account, p.account_id)
    if a is None or ref(a) != p.expected_account_ref:
        raise PermanentError("the destination no longer matches the account this post was queued for")
    if a.status != "active" or not a.can_publish:
        raise PermanentError("publishing is turned off for this account")
    return a


@job("publication.publish", "Publish a post", "เผยแพร่โพสต์", max_attempts=1, safe_to_repeat=False, timeout=3600)
def publish_job(ctx):
    pid = ctx.payload["publication_id"]
    with ctx.session() as s:
        p = s.get(Publication, pid)
        if p is None or p.status != "scheduled":
            raise PermanentError("this publication is not scheduled")
        a = _guard(s, p)
        c = s.get(ContentItem, p.content_id)
        video = s.get(Asset, c.video_asset_id) if c.video_asset_id else None
        thumb = s.get(Asset, c.thumb_asset_id) if c.thumb_asset_id else None
        p.status = "publishing"  # committed before any request: a crash from here on is never auto-repeated
    root = ctx.config.media_dir
    post = Post(p.title, p.caption, p.tags, root / video.path if video else None, root / thumb.path if thumb else None,
                c.language)
    if p.mode == "assisted":
        return _package(ctx, p, a, post)
    con = connector_for(a.platform)
    try:
        ctx.progress(10, "checking the account")
        who = con.identity(ctx.secrets, a, token_key(a))
        if who["id"] != a.platform_account_id:
            raise PermanentError(f"connected login is '{who['name']}', not '{a.name}'. Nothing was published")
        ctx.progress(20, "uploading")
        res = con.publish(ctx.secrets, a, token_key(a), post)
    except NotSupported:
        return _package(ctx, p, a, post)
    except Ambiguous as e:
        with ctx.session() as s:
            row = s.get(Publication, pid)
            row.status, row.error = "needs_check", str(e)
            raise_alert(s, "publish_unknown", f"Check {a.name}: a post may or may not be live",
                        f"ตรวจสอบ {a.name}: โพสต์อาจขึ้นแล้วหรือยังไม่ขึ้น", severity="critical", detail=str(e), key=str(pid))
        return {"status": "needs_check"}
    except Exception as e:
        with ctx.session() as s:
            row = s.get(Publication, pid)
            row.status, row.error = "failed", f"{type(e).__name__}: {e}"[:500]
        raise
    with ctx.session() as s:
        mark_published(s, s.get(Publication, pid), res["url"], res["id"], actor="system")
        if res.get("visibility") not in (None, "public"):  # "published" must not hide a video nobody can see
            raise_alert(s, "publish_not_public", f"{a.name}: the video was uploaded but is {res['visibility']}",
                        f"{a.name}: อัปโหลดแล้ว แต่วิดีโอยังไม่เป็นสาธารณะ ({res['visibility']})", detail=res["url"], key=str(pid))
    return res


def _package(ctx, p: Publication, a: Account, post: Post) -> dict:
    """Assisted publishing: everything needed is in one folder, and the owner presses the button."""
    folder = ctx.config.outbox_dir / safe_filename(f"{p.id}-{a.platform}-{a.name}")
    folder.mkdir(parents=True, exist_ok=True)
    for f in (post.video, post.image):
        if f:
            shutil.copy2(f, folder / f"{'video' if f == post.video else 'cover'}{f.suffix}")
    (folder / "caption.txt").write_text(f"{post.title}\n\n{post.caption}\n", encoding="utf-8")
    (folder / "post.json").write_text(json.dumps({
        "publish_to": {"platform": a.platform, "name": a.name, "handle": a.handle, "account_id": a.platform_account_id},
        "scheduled_at": p.scheduled_at.isoformat(), "tags": post.tags}, ensure_ascii=False, indent=2), encoding="utf-8")
    with ctx.session() as s:
        row = s.get(Publication, p.id)
        row.status, row.mode, row.package_path = "assisted_ready", "assisted", str(folder)
        trigger(s, "content.updated", content_id=p.content_id)
    return {"status": "assisted_ready", "folder": str(folder)}


def mark_published(s: Session, p: Publication, url: str, external_id: str = "", actor: str = "owner") -> None:
    if p.status not in ("publishing", "assisted_ready", "needs_check", "scheduled"):
        raise ValueError(f"cannot mark a post that is {p.status}")
    p.status, p.url, p.external_id = "published", check_url(url, resolve=False) if url else "", external_id
    p.published_at, p.error = utcnow(), ""
    audit.record(s, actor, "publication.published", f"publication:{p.id}", account=p.expected_account_ref, url=url)
    trigger(s, "publication.published", publication_id=p.id)


def cancel_post(s: Session, p: Publication) -> None:
    if p.status not in ("awaiting_approval", "scheduled", "assisted_ready", "needs_check"):
        raise ValueError(f"cannot cancel a post that is {p.status}")
    s.execute(update(Publication).where(Publication.id == p.id).values(status="cancelled"))
    p.status = "cancelled"
    audit.record(s, "owner", "publication.cancelled", f"publication:{p.id}")


@job("workflow.after_publish", "Follow up on a published post", "ติดตามผลหลังเผยแพร่")
def after_publish_job(ctx):
    """Resolves the matching alert and starts a metric row so the post shows up as 'waiting for numbers'."""
    from ..core.alerts import resolve

    with ctx.session() as s:
        p = s.get(Publication, ctx.payload["publication_id"])
        resolve(s, "publish_unknown", str(p.id))
    return {"publication": p.id}


CONTENT_FIELDS = ("views", "likes", "comments", "shares", "clicks", "impressions", "ctr_pct", "avg_view_pct")


def save_content_metric(s: Session, publication_id: int, day, values: dict, source: str) -> ContentMetric:
    row = s.scalar(select(ContentMetric).where(ContentMetric.publication_id == publication_id, ContentMetric.day == day))
    if row is None:
        row = ContentMetric(publication_id=publication_id, day=day)
        s.add(row)
    for f in CONTENT_FIELDS:
        if values.get(f) is not None:
            setattr(row, f, values[f])
    row.source = source
    s.flush()
    return row


@job("publication.sync_metrics", "Fetch post statistics", "ดึงสถิติโพสต์")
def sync_job(ctx):
    if ctx.demo:
        raise PermanentError("demo posts are never sent to outside services")
    with ctx.session(readonly=True) as s:
        rows = s.execute(select(Publication, Account).join(Account, Account.id == Publication.account_id).where(
            Publication.status == "published", Publication.external_id != "", Account.mode == "api",
            Account.can_read.is_(True)).order_by(Publication.published_at.desc()).limit(200)).all()
    n, errors = 0, {}
    for p, a in rows:
        ctx.check()
        try:
            m = connector_for(a.platform).content_metrics(ctx.secrets, a, token_key(a), p.external_id)
        except NotSupported:
            continue
        except Exception as e:  # noqa: BLE001 - one post must not block the others
            errors[p.id] = str(e)[:200]
            continue
        with ctx.session() as s:
            save_content_metric(s, p.id, utcnow().astimezone(ctx.rt.tz).date(), m, "api")
        n += 1
    if n:
        with ctx.session() as s:
            trigger(s, "metrics.imported")
    return {"updated": n, "errors": errors}
