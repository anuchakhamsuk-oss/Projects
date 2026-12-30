"""Content pipeline: idea -> script -> quality gate -> render or import -> ready."""

from __future__ import annotations

import re
import shutil
import time
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit, settings
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import PermanentError, enqueue, job
from ..core.safety import clean_text, looks_like_injection
from ..core.workflows import trigger
from ..models import AffiliateLink, AffiliateProduct, Asset, ContentItem, Publication
from . import media, writer

CLAIMS = [re.compile(p, re.I) for p in (
    r"รวยเร็ว|รวยแน่|การันตี(ผล|รายได้|กำไร)|รับประกันรายได้|หายขาด|ไม่มีความเสี่ยง|กำไร\s*100\s*%",
    r"guaranteed (income|profit|results?)|get rich quick|risk[- ]free (profit|income)|cures? (cancer|diabetes)|100% profit",
)]


def shingles(text: str, n: int = 5) -> set[str]:
    t = re.sub(r"[\s\W_]+", "", text.lower())
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))}


def similarity(a: str, b: str) -> float:
    x, y = shingles(a), shingles(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def script_text(c: ContentItem, own_only: bool = False) -> str:
    boiler = {"cta", "disclosure"} if own_only else set()
    return "\n".join(s["text"] for s in c.script if s["kind"] not in boiler)


def create(s: Session, data: dict) -> ContentItem:
    fmt = data.get("format") or "problem-solution"
    if fmt not in writer.FORMATS:
        raise ValueError("unknown format")
    topic = clean_text(data.get("topic"), 120)
    if not topic:
        raise ValueError("topic is required")
    brief = {k: v for k, v in (data.get("brief") or {}).items() if v}
    c = ContentItem(topic=topic, title=clean_text(data.get("title"), 100), format=fmt,
                    engine=data.get("engine") or "youtube", language=data.get("language") or "th",
                    aspect=data.get("aspect") or "9:16", target_seconds=int(data.get("target_seconds") or 45), brief=brief,
                    affiliate_product_id=data.get("affiliate_product_id"), source_content_id=data.get("source_content_id"))
    if c.aspect not in media.SIZES:
        raise ValueError("unknown aspect ratio")
    if not 10 <= c.target_seconds <= 900:
        raise ValueError("length must be 10 to 900 seconds")
    if c.affiliate_product_id:
        p = s.get(AffiliateProduct, c.affiliate_product_id)
        if not p:
            raise ValueError("affiliate product not found")
        c.brief = {**brief, "affiliate": True, "points": brief.get("points") or p.facts}
    s.add(c)
    s.flush()
    audit.record(s, "owner", "content.created", f"content:{c.id}", topic=topic)
    return write(s, c)


def affiliate_url(s: Session, c: ContentItem) -> str:
    if not c.affiliate_product_id:
        return ""
    link = s.scalar(select(AffiliateLink).where(AffiliateLink.product_id == c.affiliate_product_id)
                    .order_by((AffiliateLink.content_id == c.id).desc(), AffiliateLink.id.desc()).limit(1))
    return link.url if link else ""


def must_be_free(s: Session, c: ContentItem) -> None:
    """What was approved is what gets posted: nothing may change between the request and the post."""
    if c.status == "rendering":
        raise ValueError("wait for the render to finish")
    if s.scalar(select(Publication.id).where(Publication.content_id == c.id, Publication.status.in_(
            ("awaiting_approval", "scheduled", "publishing"))).limit(1)):
        raise ValueError("a post of this video is waiting or scheduled; cancel it before changing the video")


def write(s: Session, c: ContentItem, script: list[dict] | None = None, title: str = "") -> ContentItem:
    must_be_free(s, c)
    variant = s.query(ContentItem).filter(ContentItem.topic == c.topic, ContentItem.id < c.id).count()
    c.script = script or writer.write_script(topic=c.topic, fmt=c.format, language=c.language, seconds=c.target_seconds,
                                             brief=c.brief, variant=variant)
    c.title = title or c.title or c.script[0]["text"][:100]
    c.meta = {**(c.meta or {}), **writer.write_metadata(title=c.title, topic=c.topic, language=c.language, script=c.script,
                                                        brief=c.brief, link=affiliate_url(s, c))}
    c.status = "ready" if c.video_asset_id else "scripted"
    c.quality = check_quality(s, c)
    trigger(s, "content.scripted", content_id=c.id)
    return c


def check_quality(s: Session, c: ContentItem) -> dict:
    text = script_text(c)
    everything = text + "\n" + "\n".join(v["caption"] for v in (c.meta or {}).get("platforms", {}).values()) + "\n" + c.title
    checks = []

    def add(code: str, passed: bool, blocking: bool, detail: str = "") -> None:
        checks.append({"code": code, "ok": passed, "blocking": blocking, "detail": detail})

    gaps = writer.GAP.findall(everything)
    add("no_gaps", not gaps, True, ", ".join(dict.fromkeys(gaps))[:200])
    hit = next((m.group(0) for p in CLAIMS if (m := p.search(everything))), "")
    add("no_misleading_claims", not hit, True, hit)
    add("no_injected_text", not looks_like_injection(everything), True)
    if c.affiliate_product_id:
        says = "คอมมิชชัน" in text or "commission" in text.lower()
        add("affiliate_disclosed", says, True)
    best, twin = 0.0, None
    mine = script_text(c, own_only=True)
    for other in s.scalars(select(ContentItem).where(ContentItem.id != c.id, ContentItem.status != "archived",
                                                     ContentItem.language == c.language)
                           .order_by(ContentItem.id.desc()).limit(300)):
        if other.id == c.source_content_id or other.source_content_id == c.id or not other.script:
            continue
        sim = similarity(mine, script_text(other, own_only=True))
        if sim > best:
            best, twin = sim, other.id
    add("original", best < 0.6, True, f"{best:.0%} similar to #{twin}" if twin and best >= 0.3 else "")
    chars = len(re.sub(r"\s", "", text)) / max(1, sum(x["seconds"] for x in c.script))
    limit = 17 if c.language == "th" else 20
    add("readable_pace", chars <= limit, False, f"{chars:.1f} characters per second")
    if c.video_asset_id:
        a = s.get(Asset, c.video_asset_id)
        add("media_rights", a.rights_confirmed, True, a.rights_note)
    return {"checks": checks, "passed": all(x["ok"] for x in checks if x["blocking"]), "at": utcnow().isoformat()}


@job("content.quality", "Check content quality", "ตรวจคุณภาพคอนเทนต์")
def quality_job(ctx):
    with ctx.session() as s:
        c = s.get(ContentItem, ctx.payload["content_id"])
        if c is None:
            raise PermanentError("content no longer exists")
        c.quality = check_quality(s, c)
        emit(s, "content", id=c.id)
        return {"passed": c.quality["passed"]}


@job("content.draft_local_ai", "Draft with local AI", "ร่างบทด้วย AI ในเครื่อง", resource="gpu", max_attempts=2)
def draft_job(ctx):
    with ctx.session(readonly=True) as s:
        c = s.get(ContentItem, ctx.payload["content_id"])
    ctx.progress(10)
    d = writer.local_ai_draft(writer.ai_brief(topic=c.topic, fmt=c.format, language=c.language, seconds=c.target_seconds,
                                              brief=c.brief), c.target_seconds)
    with ctx.session() as s:
        write(s, s.get(ContentItem, c.id), d["script"], d["title"])
    return {"sections": len(d["script"])}


def request_render(s: Session, c: ContentItem, theme: str = "ink", background_id: int | None = None, voice: bool = True):
    if theme not in media.THEMES:
        raise ValueError("unknown theme")
    must_be_free(s, c)
    c.quality = check_quality(s, c)
    if not next(x for x in c.quality["checks"] if x["code"] == "no_gaps")["ok"]:
        raise ValueError("fill in the missing facts before rendering")
    if background_id:
        a = s.get(Asset, background_id)
        if not a or a.kind not in ("image", "video"):
            raise ValueError("background must be an image or a video")
        if not a.rights_confirmed:
            raise ValueError("confirm the usage rights of the background first")
    c.status = "rendering"
    return enqueue(s, "content.render", {"content_id": c.id, "theme": theme, "background_id": background_id, "voice": voice},
                   dedupe=f"render:{c.id}")


@job("content.render", "Render video", "ผลิตวิดีโอ", resource="gpu", timeout=3600)
def render_job(ctx):
    started = time.monotonic()
    with ctx.session(readonly=True) as s:
        c = s.get(ContentItem, ctx.payload["content_id"])
        if c is None:
            raise PermanentError("content no longer exists")
        brand = settings.get(s, "brand_name")
        voice_a = s.get(Asset, c.voice_asset_id) if c.voice_asset_id else None
        bg_a = s.get(Asset, ctx.payload["background_id"]) if ctx.payload.get("background_id") else None
    cfg = ctx.config
    if not media.capabilities(cfg.ffmpeg)["encoder"]:
        _render_failed(ctx, c.id)
        raise PermanentError("FFmpeg is not installed or cannot encode H.264")
    work = cfg.tmp_dir / f"render-{ctx.id}-{uuid.uuid4().hex[:6]}"
    work.mkdir(parents=True)
    try:
        ctx.progress(5, "voice")
        sections = [dict(x) for x in c.script]
        voice = cfg.media_dir / voice_a.path if voice_a else None
        if voice is None and ctx.payload.get("voice"):
            voice = media.speak("\n".join(x["text"] for x in sections), c.language, work)
        if voice:
            secs = media.probe(cfg, voice)["seconds"] or c.target_seconds
            writer.time_script(sections, max(6, secs + 0.6))
        ctx.progress(15, "video")
        out = work / "video.mp4"
        # A finished encode survives a crash: the checkpoint points at the stored asset.
        if not ctx.checkpoint.get("video_asset"):
            ctx.run(media.video_args(cfg, sections, c.aspect, ctx.payload.get("theme", "ink"), work, out, brand=brand,
                                     voice=voice, background=cfg.media_dir / bg_a.path if bg_a else None))
            with ctx.session() as s:
                a = media.ingest(s, cfg, out, filename=f"content-{c.id}.mp4", origin="rendered", rights=True,
                                 note="Rendered by Revenue OS from the owner's script")
                vid = a.id
            ctx.save(video_asset=vid)
        ctx.progress(85, "thumbnail")
        png = work / "thumb.png"
        ctx.run(media.thumbnail_args(cfg, c.title, "16:9" if c.aspect == "16:9" else c.aspect,
                                     ctx.payload.get("theme", "ink"), work, png, brand))
        with ctx.session() as s:
            t = media.ingest(s, cfg, png, filename=f"content-{c.id}.png", origin="rendered", rights=True)
            row = s.get(ContentItem, c.id)
            row.video_asset_id, row.thumb_asset_id = ctx.checkpoint["video_asset"], t.id
            row.status, row.quality = "ready", check_quality(s, row)
            emit(s, "content", id=c.id)
        return {"video_asset": ctx.checkpoint["video_asset"], "seconds": round(time.monotonic() - started, 1),
                "encoder": media.capabilities(cfg.ffmpeg)["encoder"], "voice": bool(voice)}
    except Exception:
        _render_failed(ctx, c.id)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _render_failed(ctx, content_id: int) -> None:
    with ctx.session() as s:
        row = s.get(ContentItem, content_id)
        if row and row.status == "rendering":
            row.status = "ready" if row.video_asset_id else "scripted"


def repurpose(s: Session, c: ContentItem, aspect: str, engine: str, seconds: int, language: str | None = None) -> ContentItem:
    """A platform-specific cut: same facts, new length and shape. Linked, so it is not flagged as a duplicate."""
    script = [dict(x) for x in c.script]
    middle = [x for x in script if x["kind"] in ("point", "step")]
    keep = max(2, min(len(middle), round(seconds / 9)))
    drop = {id(x) for x in middle[keep:]}
    script = writer.time_script([x for x in script if id(x) not in drop], seconds)
    n = ContentItem(topic=c.topic, title=c.title, format=c.format, engine=engine, language=language or c.language, aspect=aspect,
                    target_seconds=seconds, brief=c.brief, affiliate_product_id=c.affiliate_product_id, source_content_id=c.id)
    s.add(n)
    s.flush()
    return write(s, n, script, c.title)


def attach_video(s: Session, c: ContentItem, asset: Asset) -> None:
    if asset.kind != "video":
        raise ValueError("choose a video file")
    must_be_free(s, c)
    c.video_asset_id, c.status = asset.id, "ready"
    c.quality = check_quality(s, c)
    emit(s, "content", id=c.id)


# ---- existing video tools

@job("content.scan_inbox", "Import finished videos", "นำเข้าวิดีโอที่ผลิตเสร็จแล้ว", resource="light")
def scan_inbox_job(ctx):
    """Files dropped in <data>/inbox by any existing workflow become library assets. A name starting with
    'content-<id>' also attaches the video to that content item. Rights must still be confirmed by the owner."""
    done, waiting, rejected = [], 0, []
    bad = ctx.config.inbox_dir / "rejected"
    for f in sorted(ctx.config.inbox_dir.iterdir()):
        ctx.check()
        if not f.is_file() or f.name.startswith(".") or f.is_symlink():
            continue
        if time.time() - f.stat().st_mtime < 10:
            waiting += 1  # probably still being written
            continue
        if media.kind_of(f.name) == "file":
            continue
        try:
            with ctx.session() as s:
                a = media.ingest(s, ctx.config, f, filename=f.name, origin="imported", rights=False,
                                 note="Imported from the inbox folder")
                m = re.match(r"content-(\d+)\b", f.name)
                c = s.get(ContentItem, int(m.group(1))) if m else None
                if c and a.kind == "video":
                    attach_video(s, c, a)
                audit.record(s, "system", "asset.imported", f"asset:{a.id}", filename=a.filename)
                emit(s, "content", id=c.id if c else None)
                done.append(a.id)
        except ValueError as e:
            bad.mkdir(exist_ok=True)
            shutil.move(str(f), str(bad / f"{uuid.uuid4().hex[:6]}-{f.name}"))
            rejected.append(f"{f.name}: {e}"[:200])
    return {"imported": done, "still_writing": waiting, "rejected": rejected}


@job("content.external_command", "Run an existing video tool", "เรียกเครื่องมือวิดีโอเดิม", resource="gpu", timeout=7200, max_attempts=1)
def external_command_job(ctx):
    """Runs a command the owner registered in Settings. Placeholders are whole arguments, and no shell is used,
    so content text can never become part of a command line."""
    with ctx.session(readonly=True) as s:
        argv = settings.get(s, "external_commands").get(ctx.payload["name"])
        c = s.get(ContentItem, ctx.payload["content_id"])
    if not argv or c is None:
        raise PermanentError("command or content not found")
    work = ctx.config.tmp_dir / f"tool-{ctx.id}"
    work.mkdir(parents=True, exist_ok=True)
    script, out = work / "script.txt", work / f"content-{c.id}.mp4"
    script.write_text(script_text(c), encoding="utf-8")
    table = {"{script}": str(script), "{output}": str(out), "{title}": c.title.lstrip("-"), "{id}": str(c.id)}
    try:
        ctx.progress(10, ctx.payload["name"])
        ctx.run([table.get(a, a) for a in argv], cwd=work)
        if not out.exists():
            raise PermanentError("the tool finished but did not write {output}")
        with ctx.session() as s:
            a = media.ingest(s, ctx.config, Path(out), filename=out.name, origin="imported", rights=True,
                             note=f"Produced by the owner's tool: {ctx.payload['name']}")
            attach_video(s, s.get(ContentItem, c.id), a)
            return {"asset": a.id}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def used_in_publications(s: Session, c: ContentItem) -> bool:
    return s.scalar(select(Publication.id).where(Publication.content_id == c.id).limit(1)) is not None
