"""Opportunity radar: free public feeds -> relevance -> scored opportunities -> controlled experiments."""

from __future__ import annotations

import re

from defusedxml import ElementTree
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit, settings
from ..core.db import utcnow
from ..core.events import emit
from ..core.queue import PermanentError, job
from ..core.safety import clean_text, fetch_public, looks_like_injection
from ..models import FeedSource, Opportunity, Signal

DEFAULT_FEEDS = [("Google Trends Thailand", "https://trends.google.com/trending/rss?geo=TH")]


def parse_feed(raw: bytes) -> list[dict]:
    root = ElementTree.fromstring(raw, forbid_dtd=True)
    local = lambda t: t.rsplit("}", 1)[-1]  # noqa: E731
    out = []
    for item in (e for e in root.iter() if local(e.tag) in ("item", "entry")):
        f: dict[str, str] = {}
        for child in item:
            name = local(child.tag)
            f.setdefault(name, (child.get("href") if name == "link" and child.get("href") else child.text) or "")
        title = clean_text(f.get("title"), 200)
        if title:
            link = clean_text(f.get("link"), 500)
            out.append({"title": title, "url": link if link.startswith(("http://", "https://")) else "",
                        "summary": clean_text(f.get("description") or f.get("summary"), 500),
                        "guid": clean_text(f.get("guid") or f.get("id") or link or title, 300),
                        "traffic": int(re.sub(r"\D", "", f["approx_traffic"]) or 0) if f.get("approx_traffic") else None})
    return out[:200]


def relevance(text: str, keywords: list[str]) -> tuple[int, list[str]]:
    t = text.lower()
    hits = [k for k in keywords if k.strip() and (re.search(rf"\b{re.escape(k.lower())}\b", t) if k.isascii() else k.lower() in t)]
    return min(100, 40 * len(hits)), hits


@job("radar.scan", "Scan opportunity feeds", "สแกนหาโอกาสใหม่", timeout=300)
def scan_job(ctx):
    if ctx.demo:
        raise PermanentError("the demo dataset has no live feeds")
    with ctx.session(readonly=True) as s:
        feeds, keywords = s.scalars(select(FeedSource).where(FeedSource.enabled.is_(True))).all(), settings.get(s, "radar_keywords")
    new, failed = 0, 0
    for f in feeds:
        ctx.check()
        try:
            items = parse_feed(fetch_public(f.url))
        except Exception as e:  # noqa: BLE001 - recorded on the feed; the others still run
            failed += 1
            with ctx.session() as s:
                s.get(FeedSource, f.id).last_error = f"{type(e).__name__}: {e}"[:300]
            continue
        with ctx.session() as s:
            seen = set(s.scalars(select(Signal.guid).where(Signal.source_id == f.id)))
            for it in items:
                if it["guid"] in seen:
                    continue
                seen.add(it["guid"])
                text = f"{it['title']} {it['summary']}"
                rel, hits = relevance(text, keywords)
                s.add(Signal(source_id=f.id, relevance=rel, matched=hits, flagged=looks_like_injection(text), **it))
                new += 1
            row = s.get(FeedSource, f.id)
            row.last_ok_at, row.last_error = utcnow(), ""
            emit(s, "radar")
    if feeds and failed == len(feeds):
        raise RuntimeError("no feed could be read")
    return {"feeds": len(feeds), "new": new, "failed": failed}


WEIGHTS = {"demand": 0.25, "ease": 0.15, "fit": 0.2, "return": 0.25, "speed": 0.15}


def score(o: Opportunity) -> tuple[int, dict]:
    """0-100. Confidence scales the result, so an exciting guess ranks below a modest proven idea."""
    monthly = o.est_monthly_revenue / 100
    ret = min(100, 100 * monthly / (monthly + 5000 + o.est_cost / 100)) if monthly else 0
    parts = {"demand": o.demand, "ease": 100 - o.competition, "fit": o.fit, "return": round(ret), "speed": round(max(0, 100 - o.est_hours * 1.25))}
    raw = sum(parts[k] * w for k, w in WEIGHTS.items())
    return round(raw * (0.5 + o.confidence / 200)), parts


def save(s: Session, data: dict, o: Opportunity | None = None) -> Opportunity:
    if o is None:
        o = Opportunity(title="", engine="general", demand=50, competition=50, fit=50, est_monthly_revenue=0, est_cost=0, est_hours=0, confidence=30)
        s.add(o)
    for k, v in data.items():
        if v is not None:
            setattr(o, k, clean_text(v, 1000) if isinstance(v, str) else v)
    if not o.title:
        raise ValueError("title is required")
    o.score, o.score_parts = score(o)
    s.flush()
    if data.get("signal_id"):
        s.get(Signal, data["signal_id"]).status = "promoted"
    audit.record(s, "owner", "opportunity.saved", f"opportunity:{o.id}", score=o.score)
    emit(s, "radar")
    return o
